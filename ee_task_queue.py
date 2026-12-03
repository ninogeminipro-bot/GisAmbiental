# -*- coding: utf-8 -*-
"""Cola de tareas escalonada, distribución multi-cuenta, JSON y monitoreo en QgsTask."""

from __future__ import annotations

import dataclasses
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from qgis.core import QgsApplication, QgsMessageLog, QgsTask
from qgis.PyQt.QtCore import pyqtSignal

from .ee_accounts import GEEAccount, GEEAccountManager, classify_gee_error
from .ee_tiling import ExportJobParams, TileSpec, submit_tile_export
from .utils.qt_compat import (
    QGIS_CRITICAL,
    QGIS_SUCCESS,
    QGIS_WARNING,
    QGSTASK_CAN_CANCEL,
)

STATE_PENDING = "PENDING"
STATE_READY = "READY"
STATE_RUNNING = "RUNNING"
STATE_COMPLETED = "COMPLETED"
STATE_FAILED = "FAILED"
STATE_CANCELLED = "CANCELLED"

ACTIVE_STATES = {STATE_READY, STATE_RUNNING}
TERMINAL_STATES = {STATE_COMPLETED, STATE_FAILED, STATE_CANCELLED}
TRANSIENT_KEYWORDS = (
    "429",
    "500",
    "503",
    "timeout",
    "timed out",
    "rate",
    "unavailable",
    "internal",
    "connection",
    "temporarily",
)


def default_orders_dir() -> Path:
    """Directorio donde se guardan los registros JSON de pedidos masivos."""
    settings_dir = QgsApplication.qgisSettingsDirPath()
    base = Path(settings_dir) if settings_dir else (Path.home() / ".geoambiental")
    path = base / "geoambiental" / "orders"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclasses.dataclass
class TileTaskRecord:
    """Estado persistente de una tesela dentro de un pedido masivo."""

    tile_id: str
    row: int
    col: int
    area_km2: float
    geojson: Dict[str, Any]
    account_id: str = ""
    account_alias: str = ""
    project_id: str = ""
    state: str = STATE_PENDING
    task_id: str = ""
    progress: float = 0.0
    eecu_seconds: Optional[float] = None
    retries: int = 0
    error_message: str = ""

    def to_tile_spec(self) -> TileSpec:
        """Reconstruye un `TileSpec` para envío o reintento."""
        coords_xs = []
        coords_ys = []
        gtype = self.geojson.get("type")
        coords = self.geojson.get("coordinates") or []
        if gtype == "Polygon" and coords:
            for pt in coords[0]:
                coords_xs.append(pt[0])
                coords_ys.append(pt[1])
        elif gtype == "MultiPolygon" and coords:
            for poly in coords:
                if poly:
                    for pt in poly[0]:
                        coords_xs.append(pt[0])
                        coords_ys.append(pt[1])
        return TileSpec(
            tile_id=self.tile_id,
            row=self.row,
            col=self.col,
            xmin=min(coords_xs) if coords_xs else 0.0,
            ymin=min(coords_ys) if coords_ys else 0.0,
            xmax=max(coords_xs) if coords_xs else 0.0,
            ymax=max(coords_ys) if coords_ys else 0.0,
            area_km2=self.area_km2,
            geojson=self.geojson,
        )

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TileTaskRecord":
        return cls(**data)


@dataclasses.dataclass
class BatchOrder:
    """Registro completo y reanudable de un pedido masivo de exportación."""

    order_id: str
    created_at: str
    updated_at: str
    account_id: str
    account_alias: str
    project_id: str
    params: ExportJobParams
    tiles: List[TileTaskRecord]

    @classmethod
    def create(
        cls,
        account_id: str,
        account_alias: str,
        project_id: str,
        params: ExportJobParams,
        tiles: List[TileSpec],
        accounts: Optional[Sequence[GEEAccount]] = None,
    ) -> "BatchOrder":
        """Crea un pedido dividiendo las teselas equitativamente si se pasan varias cuentas."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        account_pool = [a for a in (accounts or []) if a is not None]

        records = []
        for idx, tile in enumerate(tiles):
            if account_pool:
                assigned = account_pool[idx % len(account_pool)]
                t_acc_id = assigned.id
                t_alias = assigned.alias
                t_proj = assigned.project_id
            else:
                t_acc_id = account_id
                t_alias = account_alias
                t_proj = project_id

            records.append(
                TileTaskRecord(
                    tile_id=tile.tile_id,
                    row=tile.row,
                    col=tile.col,
                    area_km2=tile.area_km2,
                    geojson=tile.geojson,
                    account_id=t_acc_id,
                    account_alias=t_alias,
                    project_id=t_proj,
                )
            )

        if len(account_pool) > 1:
            summary_alias = f"{len(account_pool)} cuentas GEE"
            summary_project = "Múltiples proyectos"
        else:
            summary_alias = account_pool[0].alias if account_pool else account_alias
            summary_project = account_pool[0].project_id if account_pool else project_id
            account_id = account_pool[0].id if account_pool else account_id

        return cls(
            order_id=f"PED_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
            created_at=now,
            updated_at=now,
            account_id=account_id,
            account_alias=summary_alias,
            project_id=summary_project,
            params=params,
            tiles=records,
        )

    def json_path(self, orders_dir: Optional[Path] = None) -> Path:
        root = orders_dir or default_orders_dir()
        return root / f"{self.order_id}.json"

    def save(self, orders_dir: Optional[Path] = None) -> Path:
        """Guarda el pedido de forma atómica en JSON dentro del perfil QGIS."""
        self.updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        path = self.json_path(orders_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 2,
            "order_id": self.order_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "account_id": self.account_id,
            "account_alias": self.account_alias,
            "project_id": self.project_id,
            "params": self.params.to_dict(),
            "tiles": [t.to_dict() for t in self.tiles],
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return path

    @classmethod
    def load(cls, path: Path) -> "BatchOrder":
        """Carga un pedido guardado desde su archivo JSON."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        default_acc_id = str(data.get("account_id", ""))
        default_alias = str(data.get("account_alias", ""))
        default_proj = str(data.get("project_id", ""))

        tiles = []
        for raw_tile in data.get("tiles", []):
            rec = TileTaskRecord.from_dict(raw_tile)
            if not rec.account_id:
                rec.account_id = default_acc_id
            if not rec.account_alias:
                rec.account_alias = default_alias
            if not rec.project_id:
                rec.project_id = default_proj
            tiles.append(rec)

        return cls(
            order_id=str(data["order_id"]),
            created_at=str(data["created_at"]),
            updated_at=str(data.get("updated_at", data["created_at"])),
            account_id=default_acc_id,
            account_alias=default_alias,
            project_id=default_proj,
            params=ExportJobParams.from_dict(data["params"]),
            tiles=tiles,
        )

    def reset_failed_tiles(self) -> int:
        """Restablece solo las teselas fallidas o canceladas para reintentarlas."""
        count = 0
        for tile in self.tiles:
            if tile.state in {STATE_FAILED, STATE_CANCELLED}:
                tile.state = STATE_PENDING
                tile.task_id = ""
                tile.progress = 0.0
                tile.error_message = ""
                count += 1
        return count

    def account_distribution(self) -> Dict[str, int]:
        """Devuelve cuántas teselas fueron asignadas a cada cuenta."""
        dist: Dict[str, int] = {}
        for tile in self.tiles:
            label = tile.account_alias or self.account_alias or "Sin cuenta"
            dist[label] = dist.get(label, 0) + 1
        return dist

    def grouped_account_ids(self) -> List[str]:
        """Lista ordenada de IDs únicos de cuentas presentes en las teselas."""
        seen: List[str] = []
        for tile in self.tiles:
            aid = tile.account_id or self.account_id
            if aid and aid not in seen:
                seen.append(aid)
        if not seen and self.account_id:
            seen.append(self.account_id)
        return seen

    def summary(self) -> Dict[str, Any]:
        counts = {
            STATE_PENDING: 0,
            STATE_READY: 0,
            STATE_RUNNING: 0,
            STATE_COMPLETED: 0,
            STATE_FAILED: 0,
            STATE_CANCELLED: 0,
        }
        eecu_total = 0.0
        for tile in self.tiles:
            counts[tile.state] = counts.get(tile.state, 0) + 1
            if tile.eecu_seconds is not None:
                eecu_total += float(tile.eecu_seconds)
        return {
            "total": len(self.tiles),
            "counts": counts,
            "eecu_seconds": round(eecu_total, 2),
        }


def _is_transient_error(message: str) -> bool:
    low = (message or "").lower()
    return any(k in low for k in TRANSIENT_KEYWORDS)


def _extract_eecu_seconds(status_dict: Dict[str, Any]) -> Optional[float]:
    for key in ("batch_eecu_usage_seconds", "eecu_usage_seconds"):
        val = status_dict.get(key)
        if val is not None:
            try:
                return round(float(val), 3)
            except (TypeError, ValueError):
                pass
    meta = status_dict.get("metadata")
    if isinstance(meta, dict):
        val = meta.get("batchEecuUsageSeconds")
        if val is not None:
            try:
                return round(float(val), 3)
            except (TypeError, ValueError):
                pass
    return None


def _extract_progress_pct(status_dict: Dict[str, Any], state: str) -> float:
    raw = status_dict.get("progress")
    if raw is not None:
        try:
            val = float(raw)
            return round(val * 100.0 if val <= 1.0 else val, 1)
        except (TypeError, ValueError):
            pass
    if state == STATE_COMPLETED:
        return 100.0
    if state == STATE_RUNNING:
        return 50.0
    if state == STATE_READY:
        return 10.0
    return 0.0


class EETaskQueueRunner(QgsTask):
    """Ejecuta y monitorea una cola de tareas GEE distribuidas por cuenta en segundo plano."""

    tile_updated = pyqtSignal(str)
    order_progress = pyqtSignal(int, int, str)
    log_message = pyqtSignal(str)
    order_finished = pyqtSignal(bool, str)

    def __init__(
        self,
        order: BatchOrder,
        account_manager: GEEAccountManager,
        orders_dir: Optional[Path] = None,
        max_concurrent: int = 5,
        max_retries: int = 2,
        poll_interval_sec: float = 8.0,
    ):
        super().__init__(
            f"GeoAmbiental — Pedido GEE ({order.order_id})",
            QGSTASK_CAN_CANCEL,
        )
        self.order = order
        self.account_manager = account_manager
        self.orders_dir = orders_dir or default_orders_dir()
        self.max_concurrent = max(1, int(max_concurrent))
        self.max_retries = max(0, int(max_retries))
        self.poll_interval_sec = max(0.2, float(poll_interval_sec))
        self._cancel_requested = False
        self._current_initialized_account: str = ""
        self.final_message = ""
        self.success = False

    def request_cancel(self) -> None:
        """Solicita la cancelación ordenada del pedido y de sus tareas activas."""
        self._cancel_requested = True
        self.cancel()

    def _sleep_interruptible(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self._cancel_requested or self.isCanceled():
                return
            time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))

    def _switch_to_account(self, account_id: str, force: bool = False):
        """Cambia la sesión GEE en memoria a la cuenta de la tesela sin tocar archivos."""
        if not force and self._current_initialized_account == account_id:
            return
        self.account_manager.initialize_account(account_id)
        self._current_initialized_account = account_id

    def _poll_active_tasks_for_account(self, ee_module: Any, account_id: str) -> None:
        active_tiles = [
            t
            for t in self.order.tiles
            if (t.account_id or self.order.account_id) == account_id
            and t.state in ACTIVE_STATES
            and t.task_id
        ]
        if not active_tiles:
            return

        statuses_by_id: Dict[str, Dict[str, Any]] = {}
        task_ids = [t.task_id for t in active_tiles]
        try:
            res_list = ee_module.data.getTaskStatus(task_ids)
            if isinstance(res_list, list):
                for item in res_list:
                    if isinstance(item, dict) and item.get("id"):
                        statuses_by_id[str(item["id"])] = item
        except Exception:
            for tid in task_ids:
                try:
                    res = ee_module.data.getTaskStatus(tid)
                    if isinstance(res, list) and res:
                        statuses_by_id[tid] = res[0]
                    elif isinstance(res, dict):
                        statuses_by_id[tid] = res
                except Exception as exc:
                    QgsMessageLog.logMessage(
                        f"Error consultando estado de tarea '{tid}': {exc}",
                        "GeoAmbiental",
                        QGIS_WARNING,
                    )

        changed = False
        for tile in active_tiles:
            st = statuses_by_id.get(tile.task_id)
            if not st:
                continue

            new_state = str(st.get("state", tile.state)).upper()
            if new_state == "CANCEL_REQUESTED":
                new_state = STATE_CANCELLED
            new_prog = _extract_progress_pct(st, new_state)
            new_eecu = _extract_eecu_seconds(st)
            err = str(st.get("error_message", "") or "")

            if new_state == STATE_FAILED and tile.retries < self.max_retries and _is_transient_error(err):
                tile.retries += 1
                tile.state = STATE_PENDING
                tile.task_id = ""
                tile.progress = 0.0
                tile.error_message = f"Reintento {tile.retries}/{self.max_retries}: {err}"
                changed = True
                self.log_message.emit(
                    f"[{tile.tile_id} | {tile.account_alias}] Fallo transitorio; reprogramada ({tile.retries}/{self.max_retries})."
                )
                self.tile_updated.emit(tile.tile_id)
                continue

            if (
                new_state != tile.state
                or new_prog != tile.progress
                or new_eecu != tile.eecu_seconds
                or err != tile.error_message
            ):
                tile.state = new_state
                tile.progress = new_prog
                if new_eecu is not None:
                    tile.eecu_seconds = new_eecu
                tile.error_message = err
                changed = True
                self.tile_updated.emit(tile.tile_id)

        if changed:
            self.order.save(self.orders_dir)

    def _cancel_active_tasks(self, ee_module: Any) -> None:
        for account_id in self.order.grouped_account_ids():
            tiles_for_acc = [
                t
                for t in self.order.tiles
                if (t.account_id or self.order.account_id) == account_id
            ]
            active_for_acc = [t for t in tiles_for_acc if t.state in ACTIVE_STATES and t.task_id]
            if active_for_acc:
                try:
                    self._switch_to_account(account_id)
                    for tile in active_for_acc:
                        try:
                            ee_module.data.cancelTask(tile.task_id)
                        except Exception as exc:
                            QgsMessageLog.logMessage(
                                f"No se pudo cancelar tarea '{tile.task_id}': {exc}",
                                "GeoAmbiental",
                                QGIS_WARNING,
                            )
                        tile.state = STATE_CANCELLED
                        tile.error_message = "Cancelado por el usuario."
                        self.tile_updated.emit(tile.tile_id)
                except Exception:
                    for tile in active_for_acc:
                        tile.state = STATE_CANCELLED
                        tile.error_message = "Cancelado por el usuario."
                        self.tile_updated.emit(tile.tile_id)

            for tile in tiles_for_acc:
                if tile.state == STATE_PENDING:
                    tile.state = STATE_CANCELLED
                    tile.error_message = "Cancelado antes de enviar."
                    self.tile_updated.emit(tile.tile_id)

        self.order.save(self.orders_dir)

    def run(self) -> bool:
        try:
            import ee
        except Exception as exc:
            self.final_message = f"No se pudo importar earthengine-api: {exc}"
            QgsMessageLog.logMessage(self.final_message, "GeoAmbiental", QGIS_CRITICAL)
            return False

        account_ids = self.order.grouped_account_ids()
        dist = self.order.account_distribution()
        dist_txt = ", ".join(f"{alias}: {cnt}" for alias, cnt in dist.items())
        self.log_message.emit(
            f"Pedido {self.order.order_id} iniciado ({len(self.order.tiles)} teselas | {dist_txt})."
        )
        self.order.save(self.orders_dir)

        while True:
            if self._cancel_requested or self.isCanceled():
                self._cancel_active_tasks(ee)
                self.final_message = f"Pedido {self.order.order_id} cancelado por el usuario."
                self.success = False
                return False

            for account_id in account_ids:
                if self._cancel_requested or self.isCanceled():
                    break

                acc_tiles = [
                    t
                    for t in self.order.tiles
                    if (t.account_id or self.order.account_id) == account_id
                ]
                has_work = any(
                    t.state in ACTIVE_STATES or t.state == STATE_PENDING
                    for t in acc_tiles
                )
                if not has_work:
                    continue

                try:
                    self._switch_to_account(account_id)
                except Exception as exc:
                    err_msg = str(exc)
                    for tile in acc_tiles:
                        if tile.state == STATE_PENDING or tile.state in ACTIVE_STATES:
                            tile.state = STATE_FAILED
                            tile.error_message = err_msg
                            self.tile_updated.emit(tile.tile_id)
                    self.log_message.emit(
                        f"Error al inicializar cuenta '{account_id}': {err_msg}"
                    )
                    self.order.save(self.orders_dir)
                    continue

                self._poll_active_tasks_for_account(ee, account_id)

                active_count = sum(1 for t in acc_tiles if t.state in ACTIVE_STATES)
                pending_tiles = [t for t in acc_tiles if t.state == STATE_PENDING]

                while active_count < self.max_concurrent and pending_tiles:
                    if self._cancel_requested or self.isCanceled():
                        break

                    tile = pending_tiles.pop(0)
                    submitted = False
                    last_err = ""

                    for attempt in range(self.max_retries + 1):
                        if self._cancel_requested or self.isCanceled():
                            break
                        try:
                            task_id = submit_tile_export(
                                ee, tile.to_tile_spec(), self.order.params
                            )
                            tile.task_id = task_id
                            tile.state = STATE_READY
                            tile.progress = 5.0
                            tile.error_message = ""
                            submitted = True
                            active_count += 1
                            self.log_message.emit(
                                f"[{tile.tile_id} | {tile.account_alias}] Enviada (Tarea GEE: {task_id})."
                            )
                            self.tile_updated.emit(tile.tile_id)
                            self.order.save(self.orders_dir)
                            break
                        except Exception as exc:
                            last_err = classify_gee_error(exc)
                            if attempt < self.max_retries and _is_transient_error(str(exc)):
                                tile.retries += 1
                                self._sleep_interruptible(min(8.0, 1.5 * (2 ** attempt)))
                                continue
                            break

                    if not submitted and not (self._cancel_requested or self.isCanceled()):
                        tile.state = STATE_FAILED
                        tile.error_message = last_err or "Error desconocido al enviar la tarea."
                        self.log_message.emit(
                            f"[{tile.tile_id} | {tile.account_alias}] Error al enviar: {tile.error_message}"
                        )
                        self.tile_updated.emit(tile.tile_id)
                        self.order.save(self.orders_dir)

            summary = self.order.summary()
            done_count = (
                summary["counts"][STATE_COMPLETED]
                + summary["counts"][STATE_FAILED]
                + summary["counts"][STATE_CANCELLED]
            )
            total = max(1, summary["total"])
            pct = int(100.0 * done_count / total)
            self.setProgress(pct)
            self.order_progress.emit(
                done_count,
                summary["total"],
                f"Completadas: {summary['counts'][STATE_COMPLETED]} | "
                f"Activas: {summary['counts'][STATE_READY] + summary['counts'][STATE_RUNNING]} | "
                f"Pendientes: {summary['counts'][STATE_PENDING]} | "
                f"Fallidas: {summary['counts'][STATE_FAILED]}",
            )

            if (
                summary["counts"][STATE_PENDING] == 0
                and summary["counts"][STATE_READY] == 0
                and summary["counts"][STATE_RUNNING] == 0
            ):
                break

            self._sleep_interruptible(self.poll_interval_sec)

        summary = self.order.summary()
        failed = summary["counts"][STATE_FAILED]
        completed = summary["counts"][STATE_COMPLETED]
        eecu_tot = summary["eecu_seconds"]
        self.success = failed == 0
        self.final_message = (
            f"Pedido {self.order.order_id} finalizado: {completed}/{summary['total']} "
            f"completadas, {failed} fallidas. EECU totales: {eecu_tot:.2f} s."
        )
        return self.success

    def finished(self, result: bool) -> None:
        level = QGIS_SUCCESS if result else QGIS_WARNING
        QgsMessageLog.logMessage(self.final_message, "GeoAmbiental", level)
        self.order_finished.emit(bool(result), self.final_message)
