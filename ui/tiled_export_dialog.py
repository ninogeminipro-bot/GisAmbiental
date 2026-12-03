# -*- coding: utf-8 -*-
"""Diálogo principal de Pedido masivo por teselas (Google Earth Engine) para QGIS."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from qgis.core import QgsApplication, QgsMapLayerProxyModel
from qgis.gui import QgsMapLayerComboBox
from qgis.PyQt.QtCore import QCoreApplication, QDate
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..ee_accounts import GEEAccountError, GEEAccountManager
from ..ee_task_queue import (
    BatchOrder,
    EETaskQueueRunner,
    STATE_CANCELLED,
    STATE_COMPLETED,
    STATE_FAILED,
    STATE_PENDING,
    STATE_READY,
    STATE_RUNNING,
    default_orders_dir,
)
from ..ee_tiling import (
    AVAILABLE_BANDS_AND_INDICES,
    COLLECTION_L89,
    COLLECTION_S2,
    COLLECTION_SPECS,
    DESTINATION_OPTIONS,
    OUTPUT_CRS_OPTIONS,
    PERU_DEPARTMENTS,
    PERU_DEPARTMENTS_ASSET,
    REDUCER_OPTIONS,
    ExportJobParams,
    OrderEstimate,
    TileSpec,
    build_study_area_from_qgis_layer,
    create_grid_preview_layer,
    estimate_order,
    generate_tiles,
    load_peru_study_area,
)
from ..utils.qt_compat import QGIS_CRITICAL, QGIS_INFO, QGIS_SUCCESS, WINDOW_CONTEXT_HELP_HINT
from .gee_accounts_widget import GEEAccountsWidget


class TiledBatchExportDialog(QDialog):
    """Interfaz completa para configurar, previsualizar y monitorear exportaciones por teselas."""

    DEFAULT_SELECTED_BANDS = {"Red", "NIR", "NDVI", "NDWI"}

    def tr(self, message):
        """Traduce cadenas del diálogo usando el contexto del componente."""
        return QCoreApplication.translate("TiledBatchExportDialog", message)

    def __init__(
        self,
        iface=None,
        account_manager: Optional[GEEAccountManager] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.iface = iface
        self.account_manager = account_manager or GEEAccountManager()
        self._preview_tiles: List[TileSpec] = []
        self._preview_estimate: Optional[OrderEstimate] = None
        self._current_order: Optional[BatchOrder] = None
        self._runner: Optional[EETaskQueueRunner] = None
        self._row_by_tile: Dict[str, int] = {}

        self.setWindowTitle(self.tr("GeoAmbiental — Pedido masivo por teselas (GEE)"))
        self.resize(920, 740)
        self.setWindowFlags(self.windowFlags() & ~WINDOW_CONTEXT_HELP_HINT)

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)

        # Selector reutilizable de cuenta GEE (todas las teselas usan esta única cuenta/proyecto)
        self.accounts_widget = GEEAccountsWidget(
            iface=self.iface, manager=self.account_manager, parent=self
        )
        root.addWidget(self.accounts_widget)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.tab_config = QWidget()
        self.tab_monitor = QWidget()
        self.tabs.addTab(self.tab_config, self.tr("1. Configuración y grilla"))
        self.tabs.addTab(self.tab_monitor, self.tr("2. Cola de tareas y monitoreo"))

        self._build_config_tab()
        self._build_monitor_tab()

        footer = QHBoxLayout()
        footer.addStretch()
        self.btn_close = QPushButton(self.tr("Cerrar"))
        self.btn_close.clicked.connect(self.close)
        footer.addWidget(self.btn_close)
        root.addLayout(footer)

    def _build_config_tab(self):
        layout = QVBoxLayout(self.tab_config)

        # ── 1. Área de estudio ───────────────────────────────────────
        aoi_group = QGroupBox("Área de estudio")
        aoi_layout = QVBoxLayout(aoi_group)

        self.rb_peru_all = QRadioButton(
            f"Límite nacional del Perú ({PERU_DEPARTMENTS_ASSET})"
        )
        self.rb_peru_depts = QRadioButton(
            f"Subconjunto de departamentos del Perú ({PERU_DEPARTMENTS_ASSET})"
        )
        self.rb_qgis_layer = QRadioButton("Capa vectorial en QGIS")
        self.rb_peru_all.setChecked(True)

        self.aoi_btn_group = QButtonGroup(self)
        self.aoi_btn_group.addButton(self.rb_peru_all)
        self.aoi_btn_group.addButton(self.rb_peru_depts)
        self.aoi_btn_group.addButton(self.rb_qgis_layer)

        aoi_layout.addWidget(self.rb_peru_all)
        aoi_layout.addWidget(self.rb_peru_depts)

        self.list_depts = QListWidget()
        self.list_depts.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self.list_depts.setMaximumHeight(95)
        for display_name, _gaul_name in PERU_DEPARTMENTS:
            self.list_depts.addItem(QListWidgetItem(display_name))
        self.list_depts.setEnabled(False)
        aoi_layout.addWidget(self.list_depts)

        layer_row = QHBoxLayout()
        layer_row.addWidget(self.rb_qgis_layer)
        self.combo_layer = QgsMapLayerComboBox()
        self.combo_layer.setFilters(QgsMapLayerProxyModel.Filter.PolygonLayer)
        self.combo_layer.setEnabled(False)
        self.chk_selected_only = QCheckBox("Solo seleccionados")
        self.chk_selected_only.setEnabled(False)
        layer_row.addWidget(self.combo_layer, 1)
        layer_row.addWidget(self.chk_selected_only)
        aoi_layout.addLayout(layer_row)

        self.rb_peru_all.toggled.connect(self._on_aoi_mode_changed)
        self.rb_peru_depts.toggled.connect(self._on_aoi_mode_changed)
        self.rb_qgis_layer.toggled.connect(self._on_aoi_mode_changed)

        layout.addWidget(aoi_group)

        # ── 2. Parámetros GEE y teselación ───────────────────────────
        params_row = QHBoxLayout()

        col_group = QGroupBox("Parámetros de colección e imagen")
        col_form = QFormLayout(col_group)

        self.combo_collection = QComboBox()
        for cid, spec in COLLECTION_SPECS.items():
            self.combo_collection.addItem(spec["label"], cid)
        self.combo_collection.currentIndexChanged.connect(self._on_collection_changed)
        col_form.addRow("Colección:", self.combo_collection)

        dates_row = QHBoxLayout()
        self.date_start = QDateEdit()
        self.date_start.setCalendarPopup(True)
        self.date_start.setDisplayFormat("yyyy-MM-dd")
        self.date_start.setDate(QDate(2025, 1, 1))
        self.date_end = QDateEdit()
        self.date_end.setCalendarPopup(True)
        self.date_end.setDisplayFormat("yyyy-MM-dd")
        self.date_end.setDate(QDate(2025, 12, 31))
        dates_row.addWidget(self.date_start)
        dates_row.addWidget(QLabel("a"))
        dates_row.addWidget(self.date_end)
        col_form.addRow("Rango de fechas:", dates_row)

        self.spin_cloud = QSpinBox()
        self.spin_cloud.setRange(0, 100)
        self.spin_cloud.setValue(20)
        self.spin_cloud.setSuffix(" %")
        col_form.addRow("Umbral de nubosidad:", self.spin_cloud)

        self.chk_cloud_mask = QCheckBox("Enmascarar nubes y sombras")
        self.chk_cloud_mask.setChecked(True)
        col_form.addRow("Máscara de nubes:", self.chk_cloud_mask)

        self.combo_reducer = QComboBox()
        for key, label in REDUCER_OPTIONS.items():
            self.combo_reducer.addItem(label, key)
        col_form.addRow("Reductor temporal:", self.combo_reducer)

        params_row.addWidget(col_group, 1)

        out_group = QGroupBox("Teselas, proyección y destino")
        out_form = QFormLayout(out_group)

        self.spin_tile_deg = QDoubleSpinBox()
        self.spin_tile_deg.setRange(0.05, 5.0)
        self.spin_tile_deg.setSingleStep(0.25)
        self.spin_tile_deg.setDecimals(2)
        self.spin_tile_deg.setValue(0.50)
        self.spin_tile_deg.setSuffix(" °")
        out_form.addRow("Tamaño de tesela:", self.spin_tile_deg)

        self.spin_scale = QSpinBox()
        self.spin_scale.setRange(10, 10000)
        self.spin_scale.setValue(10)
        self.spin_scale.setSuffix(" m")
        out_form.addRow("Escala de salida:", self.spin_scale)

        self.combo_crs = QComboBox()
        for authid, label in OUTPUT_CRS_OPTIONS:
            self.combo_crs.addItem(label, authid)
        self.combo_crs.setCurrentIndex(1)  # EPSG:32718 por defecto
        out_form.addRow("CRS de salida:", self.combo_crs)

        self.combo_dest = QComboBox()
        for key, label in DESTINATION_OPTIONS:
            self.combo_dest.addItem(label, key)
        self.combo_dest.currentIndexChanged.connect(self._on_destination_changed)
        out_form.addRow("Destino:", self.combo_dest)

        self.txt_dest_target = QLineEdit("GeoAmbiental_Teselas")
        self.txt_dest_target.setPlaceholderText("Carpeta en Drive / Bucket GCS / Ruta Asset")
        out_form.addRow("Carpeta / Bucket / Asset:", self.txt_dest_target)

        self.txt_prefix = QLineEdit("GeoAmbiental_Mosaico")
        out_form.addRow("Prefijo de archivo:", self.txt_prefix)

        self.spin_concurrent = QSpinBox()
        self.spin_concurrent.setRange(1, 20)
        self.spin_concurrent.setValue(5)
        out_form.addRow("Concurrentes por cuenta:", self.spin_concurrent)

        self.chk_split_accounts = QCheckBox(
            "Dividir teselas entre todas las cuentas GEE guardadas"
        )
        self.chk_split_accounts.setChecked(True)
        out_form.addRow("Distribución de cuentas:", self.chk_split_accounts)

        params_row.addWidget(out_group, 1)
        layout.addLayout(params_row)

        # ── 3. Bandas e índices ──────────────────────────────────────
        bands_group = QGroupBox("Bandas e índices espectrales")
        bands_grid = QGridLayout(bands_group)
        self.band_checks: Dict[str, QCheckBox] = {}
        for idx, (code, label) in enumerate(AVAILABLE_BANDS_AND_INDICES):
            chk = QCheckBox(label)
            chk.setChecked(code in self.DEFAULT_SELECTED_BANDS)
            self.band_checks[code] = chk
            bands_grid.addWidget(chk, idx // 3, idx % 3)
        layout.addWidget(bands_group)

        # ── 4. Estimación y vista previa ─────────────────────────────
        est_group = QGroupBox("Vista previa de grilla y estimación")
        est_layout = QVBoxLayout(est_group)

        btn_row = QHBoxLayout()
        self.btn_preview = QPushButton("Vista previa de grilla y estimación")
        self.btn_submit = QPushButton("Enviar pedido masivo")
        self.btn_submit.setStyleSheet("font-weight: bold;")
        btn_row.addWidget(self.btn_preview)
        btn_row.addWidget(self.btn_submit)
        est_layout.addLayout(btn_row)

        self.lbl_estimate = QLabel(
            "Pulsa 'Vista previa de grilla y estimación' para generar la capa temporal en QGIS."
        )
        self.lbl_estimate.setWordWrap(True)
        est_layout.addWidget(self.lbl_estimate)

        self.lbl_quota_warning = QLabel("")
        self.lbl_quota_warning.setWordWrap(True)
        self.lbl_quota_warning.setStyleSheet(
            "background-color: #FFF3E0; color: #BF360C; border: 1px solid #FF9800; "
            "border-radius: 4px; padding: 6px; font-weight: bold;"
        )
        self.lbl_quota_warning.hide()
        est_layout.addWidget(self.lbl_quota_warning)

        layout.addWidget(est_group)

        self.btn_preview.clicked.connect(self.on_preview_grid)
        self.btn_submit.clicked.connect(self.on_submit_order)

    def _build_monitor_tab(self):
        layout = QVBoxLayout(self.tab_monitor)

        top_row = QHBoxLayout()
        self.lbl_order_info = QLabel("Sin pedido activo.")
        self.lbl_order_info.setWordWrap(True)
        top_row.addWidget(self.lbl_order_info, 1)

        self.btn_load_order = QPushButton("Cargar pedido JSON...")
        self.btn_resume = QPushButton("Reanudar pendientes")
        self.btn_retry_failed = QPushButton("Reintentar fallidas")
        self.btn_cancel_order = QPushButton("Cancelar pedido")
        self.btn_resume.setEnabled(False)
        self.btn_retry_failed.setEnabled(False)
        self.btn_cancel_order.setEnabled(False)

        top_row.addWidget(self.btn_load_order)
        top_row.addWidget(self.btn_resume)
        top_row.addWidget(self.btn_retry_failed)
        top_row.addWidget(self.btn_cancel_order)
        layout.addLayout(top_row)

        self.order_progress_bar = QProgressBar()
        self.order_progress_bar.setRange(0, 100)
        layout.addWidget(self.order_progress_bar)

        self.table_tasks = QTableWidget(0, 8)
        self.table_tasks.setHorizontalHeaderLabels(
            [
                "ID Tesela",
                "Cuenta GEE",
                "ID Tarea GEE",
                "Estado",
                "Progreso (%)",
                "EECU (seg)",
                "Intentos",
                "Detalle / Error",
            ]
        )
        header = self.table_tasks.horizontalHeader()
        for col in range(7):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table_tasks, 1)

        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumHeight(130)
        layout.addWidget(self.txt_log)

        self.btn_load_order.clicked.connect(self.on_load_order_json)
        self.btn_resume.clicked.connect(self.on_resume_order)
        self.btn_retry_failed.clicked.connect(self.on_retry_failed)
        self.btn_cancel_order.clicked.connect(self.on_cancel_order)

    def _on_aoi_mode_changed(self):
        self.list_depts.setEnabled(self.rb_peru_depts.isChecked())
        is_layer = self.rb_qgis_layer.isChecked()
        self.combo_layer.setEnabled(is_layer)
        self.chk_selected_only.setEnabled(is_layer)

    def _on_collection_changed(self):
        cid = self.combo_collection.currentData()
        spec = COLLECTION_SPECS.get(cid)
        if spec:
            self.spin_scale.setValue(int(spec["default_scale"]))

    def _on_destination_changed(self):
        dest = self.combo_dest.currentData()
        if dest == "drive":
            self.txt_dest_target.setPlaceholderText("Nombre de carpeta en Google Drive")
            if not self.txt_dest_target.text().strip():
                self.txt_dest_target.setText("GeoAmbiental_Teselas")
        elif dest == "gcs":
            self.txt_dest_target.setPlaceholderText("Ej: mi-bucket-geoambiental")
        elif dest == "asset":
            self.txt_dest_target.setPlaceholderText("Ej: projects/mi-proyecto/assets/mosaico")

    def _collect_params(self) -> ExportJobParams:
        selected_bands = [
            code for code, chk in self.band_checks.items() if chk.isChecked()
        ]
        if not selected_bands:
            raise ValueError("Selecciona al menos una banda o índice espectral.")

        start_str = self.date_start.date().toString("yyyy-MM-dd")
        end_str = self.date_end.date().addDays(1).toString("yyyy-MM-dd")
        if self.date_end.date() < self.date_start.date():
            raise ValueError("La fecha fin debe ser posterior o igual a la fecha inicio.")

        prefix = self.txt_prefix.text().strip() or "GeoAmbiental_Mosaico"
        dest = str(self.combo_dest.currentData())
        target = self.txt_dest_target.text().strip()
        if dest in {"gcs", "asset"} and not target:
            raise ValueError("Debes indicar el Bucket GCS o ruta de Asset de destino.")

        return ExportJobParams(
            collection=str(self.combo_collection.currentData()),
            start_date=start_str,
            end_date=end_str,
            cloud_threshold=int(self.spin_cloud.value()),
            apply_cloud_mask=self.chk_cloud_mask.isChecked(),
            reducer=str(self.combo_reducer.currentData()),
            bands=selected_bands,
            scale=int(self.spin_scale.value()),
            crs=str(self.combo_crs.currentData()),
            destination=dest,
            destination_target=target,
            file_prefix=prefix,
            tile_size_deg=float(self.spin_tile_deg.value()),
        )

    def _resolve_study_area(self):
        if self.rb_qgis_layer.isChecked():
            layer = self.combo_layer.currentLayer()
            geom = build_study_area_from_qgis_layer(
                layer, selected_only=self.chk_selected_only.isChecked()
            )
            return geom, f"Capa QGIS: {layer.name()}"

        ee_mod = None
        acc_id = self.accounts_widget.current_account_id()
        if acc_id:
            try:
                self.account_manager.initialize_account(acc_id)
                import ee

                ee_mod = ee
            except Exception:
                ee_mod = None

        depts = None
        if self.rb_peru_depts.isChecked():
            depts = [item.text() for item in self.list_depts.selectedItems()]
            if not depts:
                raise ValueError("Selecciona al menos un departamento del Perú.")

        return load_peru_study_area(departments=depts, ee_module=ee_mod)

    def on_preview_grid(self) -> bool:
        try:
            params = self._collect_params()
            study_geom, aoi_label = self._resolve_study_area()
            tiles = generate_tiles(study_geom, tile_size_deg=params.tile_size_deg)
            if not tiles:
                raise ValueError("No se generaron teselas válidas para el área de estudio.")

            preview_layer = create_grid_preview_layer(tiles)
            if self.iface is not None and hasattr(self.iface, "mapCanvas"):
                canvas = self.iface.mapCanvas()
                if canvas is not None:
                    canvas.setExtent(preview_layer.extent())
                    canvas.refresh()

            est = estimate_order(tiles, params)
            self._preview_tiles = tiles
            self._preview_estimate = est

            saved_accounts = self.account_manager.list_accounts()
            if self.chk_split_accounts.isChecked() and len(saved_accounts) > 1:
                dist_label = (
                    f"{est.tile_count} tesela(s) divididas entre {len(saved_accounts)} cuentas GEE "
                    f"(~{max(1, est.tile_count // len(saved_accounts))} por cuenta)"
                )
            else:
                active = self.accounts_widget.current_account()
                dist_label = (
                    f"Cuenta única: {active.alias} ({active.project_id})"
                    if active is not None
                    else "Sin cuenta GEE seleccionada"
                )

            self.lbl_estimate.setText(
                f"<b>Área:</b> {aoi_label} ({est.total_area_km2:,.1f} km²)<br>"
                f"<b>Teselas:</b> {est.tile_count} | <b>Distribución:</b> {dist_label}<br>"
                f"<b>Píxeles aprox.:</b> {est.approx_total_band_pixels:,} ({len(params.bands)} banda(s)) | "
                f"<b>Tamaño salida aprox.:</b> {est.approx_compressed_mb:,.1f} MB comprimido "
                f"({est.approx_raw_mb:,.1f} MB sin comprimir) | "
                f"<b>EECU orientativo:</b> ~{est.estimated_eecu_hours:.2f} h"
            )

            if est.quota_warning:
                self.lbl_quota_warning.setText(est.quota_warning_message)
                self.lbl_quota_warning.show()
            else:
                self.lbl_quota_warning.hide()
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Vista previa de grilla", str(exc))
            return False

    def on_submit_order(self):
        if self._runner is not None:
            QMessageBox.information(
                self,
                "Pedido en ejecución",
                "Ya hay un pedido activo en ejecución. Cancélalo o espera a que termine.",
            )
            return

        acc = self.accounts_widget.current_account()
        if acc is None:
            QMessageBox.warning(
                self,
                "Cuenta GEE requerida",
                "Selecciona o añade una cuenta GEE antes de enviar el pedido.",
            )
            return

        if not self._preview_tiles and not self.on_preview_grid():
            return

        try:
            params = self._collect_params()
            saved_accounts = self.account_manager.list_accounts()
            target_accounts = (
                saved_accounts
                if (self.chk_split_accounts.isChecked() and saved_accounts)
                else [acc]
            )
            if self._preview_estimate and self._preview_estimate.quota_warning:
                scope_msg = (
                    f"dividido entre {len(target_accounts)} cuentas GEE"
                    if len(target_accounts) > 1
                    else f"con la cuenta '{acc.alias}' ({acc.project_id})"
                )
                resp = QMessageBox.question(
                    self,
                    "Confirmar pedido de alto consumo",
                    self._preview_estimate.quota_warning_message
                    + f"\n\n¿Deseas continuar y enviar el pedido {scope_msg}?",
                )
                if resp != QMessageBox.StandardButton.Yes:
                    return

            order = BatchOrder.create(
                account_id=acc.id,
                account_alias=acc.alias,
                project_id=acc.project_id,
                params=params,
                tiles=self._preview_tiles,
                accounts=target_accounts,
            )
            order.save(default_orders_dir())
            self._start_order_runner(order)
        except Exception as exc:
            QMessageBox.critical(self, "Error al crear pedido", str(exc))

    def _populate_table_for_order(self, order: BatchOrder):
        self._current_order = order
        self._row_by_tile.clear()
        self.table_tasks.setRowCount(len(order.tiles))

        for row_idx, tile in enumerate(order.tiles):
            self._row_by_tile[tile.tile_id] = row_idx
            self.table_tasks.setItem(row_idx, 0, QTableWidgetItem(tile.tile_id))
            acc_label = tile.account_alias or order.account_alias
            acc_item = QTableWidgetItem(acc_label)
            if tile.project_id:
                acc_item.setToolTip(f"Proyecto: {tile.project_id}")
            self.table_tasks.setItem(row_idx, 1, acc_item)
            self.table_tasks.setItem(row_idx, 2, QTableWidgetItem(tile.task_id))
            self.table_tasks.setItem(row_idx, 3, QTableWidgetItem(tile.state))
            self.table_tasks.setItem(row_idx, 4, QTableWidgetItem(f"{tile.progress:.0f}%"))
            eecu_txt = f"{tile.eecu_seconds:.2f}" if tile.eecu_seconds is not None else "-"
            self.table_tasks.setItem(row_idx, 5, QTableWidgetItem(eecu_txt))
            self.table_tasks.setItem(row_idx, 6, QTableWidgetItem(str(tile.retries)))
            self.table_tasks.setItem(row_idx, 7, QTableWidgetItem(tile.error_message))
            self._color_row(row_idx, tile.state)

        self.lbl_order_info.setText(
            f"<b>Pedido:</b> {order.order_id} | "
            f"<b>Cuenta:</b> {order.account_alias} | "
            f"<b>Proyecto:</b> {order.project_id}"
        )
        self._refresh_order_buttons(running=False)

    def _color_row(self, row_idx: int, state: str):
        colors = {
            STATE_COMPLETED: QColor("#E8F5E9"),
            STATE_FAILED: QColor("#FFEBEE"),
            STATE_CANCELLED: QColor("#ECEFF1"),
            STATE_RUNNING: QColor("#E3F2FD"),
            STATE_READY: QColor("#FFFDE7"),
            STATE_PENDING: QColor("#FFFFFF"),
        }
        bg = colors.get(state, QColor("#FFFFFF"))
        for col in range(self.table_tasks.columnCount()):
            item = self.table_tasks.item(row_idx, col)
            if item is not None:
                item.setBackground(bg)

    def _start_order_runner(self, order: BatchOrder):
        self._populate_table_for_order(order)
        self.tabs.setCurrentWidget(self.tab_monitor)
        self.order_progress_bar.setValue(0)
        self._append_log(
            f"Iniciando pedido {order.order_id} con cuenta '{order.account_alias}' ({order.project_id})..."
        )

        runner = EETaskQueueRunner(
            order=order,
            account_manager=self.account_manager,
            orders_dir=default_orders_dir(),
            max_concurrent=int(self.spin_concurrent.value()),
        )
        runner.tile_updated.connect(self._on_tile_updated)
        runner.order_progress.connect(self._on_order_progress)
        runner.log_message.connect(self._append_log)
        runner.order_finished.connect(self._on_order_finished)

        self._runner = runner
        self._refresh_order_buttons(running=True)
        QgsApplication.taskManager().addTask(runner)

    def _refresh_order_buttons(self, running: bool):
        has_order = self._current_order is not None
        self.btn_submit.setEnabled(not running)
        self.btn_load_order.setEnabled(not running)
        self.btn_cancel_order.setEnabled(running)

        if not running and has_order:
            summary = self._current_order.summary()["counts"]
            self.btn_resume.setEnabled(summary[STATE_PENDING] > 0)
            self.btn_retry_failed.setEnabled(
                summary[STATE_FAILED] + summary[STATE_CANCELLED] > 0
            )
        else:
            self.btn_resume.setEnabled(False)
            self.btn_retry_failed.setEnabled(False)

    def _on_tile_updated(self, tile_id: str):
        if self._current_order is None or tile_id not in self._row_by_tile:
            return
        tile = next((t for t in self._current_order.tiles if t.tile_id == tile_id), None)
        if tile is None:
            return

        row_idx = self._row_by_tile[tile_id]
        self.table_tasks.item(row_idx, 1).setText(tile.account_alias or self._current_order.account_alias)
        self.table_tasks.item(row_idx, 2).setText(tile.task_id)
        self.table_tasks.item(row_idx, 3).setText(tile.state)
        self.table_tasks.item(row_idx, 4).setText(f"{tile.progress:.0f}%")
        self.table_tasks.item(row_idx, 5).setText(
            f"{tile.eecu_seconds:.2f}" if tile.eecu_seconds is not None else "-"
        )
        self.table_tasks.item(row_idx, 6).setText(str(tile.retries))
        self.table_tasks.item(row_idx, 7).setText(tile.error_message)
        self._color_row(row_idx, tile.state)

    def _on_order_progress(self, done: int, total: int, summary_text: str):
        pct = int(100.0 * done / max(1, total))
        self.order_progress_bar.setValue(pct)
        if self._current_order is not None:
            self.lbl_order_info.setText(
                f"<b>Pedido:</b> {self._current_order.order_id} | "
                f"<b>Cuenta:</b> {self._current_order.account_alias} ({self._current_order.project_id})<br>"
                f"{summary_text}"
            )

    def _on_order_finished(self, ok: bool, message: str):
        self._runner = None
        self._refresh_order_buttons(running=False)
        self._append_log(message)
        if self.iface is not None and hasattr(self.iface, "messageBar"):
            bar = self.iface.messageBar()
            if bar is not None:
                bar.pushMessage(
                    "GeoAmbiental — Pedido GEE",
                    message,
                    level=QGIS_SUCCESS if ok else QGIS_INFO,
                    duration=8,
                )

    def _append_log(self, msg: str):
        self.txt_log.append(msg)

    def on_cancel_order(self):
        if self._runner is not None:
            self._append_log("Solicitando cancelación del pedido y tareas activas...")
            self._runner.request_cancel()
            self.btn_cancel_order.setEnabled(False)

    def on_load_order_json(self):
        orders_dir = str(default_orders_dir())
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar registro de pedido JSON",
            orders_dir,
            "Pedidos JSON (*.json)",
        )
        if not path_str:
            return
        try:
            order = BatchOrder.load(Path(path_str))
            self._populate_table_for_order(order)
            self._append_log(f"Pedido cargado desde: {path_str}")
        except Exception as exc:
            QMessageBox.critical(self, "Error al cargar pedido", str(exc))

    def on_resume_order(self):
        if self._current_order is None or self._runner is not None:
            return
        self._start_order_runner(self._current_order)

    def on_retry_failed(self):
        if self._current_order is None or self._runner is not None:
            return
        reset_count = self._current_order.reset_failed_tiles()
        if reset_count == 0:
            QMessageBox.information(
                self, "Sin teselas fallidas", "No hay teselas fallidas o canceladas para reintentar."
            )
            return
        self._current_order.save(default_orders_dir())
        self._append_log(f"Reintentando {reset_count} tesela(s) fallida(s)/cancelada(s)...")
        self._start_order_runner(self._current_order)
