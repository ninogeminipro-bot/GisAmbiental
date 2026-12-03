# -*- coding: utf-8 -*-
"""Pruebas unitarias para Gestor de cuentas GEE, Grilla/Estimación y Cola de tareas."""

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

_TEST_PROFILE_DIR = tempfile.mkdtemp(prefix="geoambiental_test_profile_")
os.environ["QGIS_CUSTOM_CONFIG_PATH"] = _TEST_PROFILE_DIR

from qgis.core import (
    QgsApplication,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsSettings,
    QgsVectorLayer,
)
from qgis.PyQt.QtWidgets import QMainWindow, QMenu, QToolBar

PROJECT_PARENT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if PROJECT_PARENT not in sys.path:
    sys.path.insert(0, PROJECT_PARENT)

import GeoAmbiental  # noqa: E402
from GeoAmbiental.ee_accounts import (  # noqa: E402
    SETTINGS_KEY_ACTIVE_ACCOUNT,
    GEEAccountError,
    GEEAccountManager,
    classify_gee_error,
    inspect_ee_oauth_constants,
)
from GeoAmbiental.ee_task_queue import (  # noqa: E402
    STATE_CANCELLED,
    STATE_COMPLETED,
    STATE_FAILED,
    STATE_PENDING,
    BatchOrder,
    EETaskQueueRunner,
)
from GeoAmbiental.ee_tiling import (  # noqa: E402
    COLLECTION_L89,
    COLLECTION_S2,
    PERU_DEPARTMENTS_ASSET,
    ExportJobParams,
    build_study_area_from_qgis_layer,
    create_grid_preview_layer,
    estimate_order,
    generate_tiles,
    load_peru_study_area,
    submit_tile_export,
)
from GeoAmbiental.ui.gee_accounts_widget import GEEAccountsWidget  # noqa: E402
from GeoAmbiental.ui.tiled_export_dialog import TiledBatchExportDialog  # noqa: E402


class _FakeCreds:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.valid = True
        self.token = "fake-access-token"

    def refresh(self, _req):
        self.valid = True


class TestAccountsAndTiling(unittest.TestCase):
    """Suite de pruebas para Gestor de cuentas y Pedido masivo por teselas."""

    @classmethod
    def setUpClass(cls):
        cls.qgs = QgsApplication([], True)
        cls.qgs.initQgis()
        am = QgsApplication.authManager()
        am.setMasterPassword("test-master-password", True)

    @classmethod
    def tearDownClass(cls):
        cls.qgs.exitQgis()

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.accounts_json = self.tmp_path / "gee_accounts.json"
        self.manager = GEEAccountManager(metadata_path=self.accounts_json)
        QgsSettings().remove(SETTINGS_KEY_ACTIVE_ACCOUNT)

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()
        self.tmpdir.cleanup()

    def _make_fake_ee_for_accounts(self, cred_path: Path, new_token: str = "1//new-token"):
        init_calls = []

        def fake_authenticate(auth_mode=None, force=None, quiet=None):
            cred_path.parent.mkdir(parents=True, exist_ok=True)
            cred_path.write_text(
                json.dumps({"refresh_token": new_token}), encoding="utf-8"
            )

        def fake_initialize(credentials=None, project=None):
            init_calls.append((credentials, project))

        fake_oauth = types.SimpleNamespace(
            TOKEN_URI="https://oauth2.googleapis.com/token",
            CLIENT_ID="test-client-id",
            CLIENT_SECRET="test-client-secret",
            SCOPES=["https://www.googleapis.com/auth/earthengine"],
            get_credentials_path=lambda: str(cred_path),
        )
        fake_ee = types.SimpleNamespace(
            __version__="0.1.400",
            oauth=fake_oauth,
            Authenticate=fake_authenticate,
            Initialize=fake_initialize,
            Number=lambda n: types.SimpleNamespace(getInfo=lambda: n),
        )
        return fake_ee, init_calls

    def test_inspect_oauth_constants_and_error_classification(self):
        fake_ee, _ = self._make_fake_ee_for_accounts(self.tmp_path / "creds")
        info = inspect_ee_oauth_constants(fake_ee)
        self.assertEqual(info["client_id"], "test-client-id")
        self.assertIn("https://www.googleapis.com/auth/earthengine", info["scopes"])

        bad_ee = types.SimpleNamespace(__version__="0.0.1", oauth=types.SimpleNamespace())
        with self.assertRaises(GEEAccountError):
            inspect_ee_oauth_constants(bad_ee)

        self.assertIn("caducado", classify_gee_error(RuntimeError("invalid_grant: Token has been expired or revoked")))
        self.assertIn("no está registrado", classify_gee_error(RuntimeError("Project is not registered in Earth Engine")))
        self.assertIn("Permisos insuficientes", classify_gee_error(RuntimeError("403 PERMISSION_DENIED")))

    def test_authenticate_preserves_existing_global_credentials_and_encrypts_token(self):
        global_cred = self.tmp_path / ".config" / "earthengine" / "credentials"
        global_cred.parent.mkdir(parents=True, exist_ok=True)
        original_content = b'{"refresh_token": "1//GLOBAL-ORIGINAL-DO-NOT-TOUCH"}'
        global_cred.write_bytes(original_content)

        fake_ee, init_calls = self._make_fake_ee_for_accounts(
            global_cred, new_token="1//CUENTA-A-TOKEN"
        )
        fake_google_oauth2 = types.SimpleNamespace(
            credentials=types.SimpleNamespace(Credentials=_FakeCreds)
        )
        fake_google_auth = types.SimpleNamespace(
            transport=types.SimpleNamespace(requests=types.SimpleNamespace(Request=MagicMock()))
        )

        with patch.dict(
            sys.modules,
            {
                "ee": fake_ee,
                "google": types.SimpleNamespace(
                    oauth2=fake_google_oauth2, auth=fake_google_auth
                ),
                "google.oauth2": fake_google_oauth2,
                "google.oauth2.credentials": fake_google_oauth2.credentials,
                "google.auth": fake_google_auth,
                "google.auth.transport": fake_google_auth.transport,
                "google.auth.transport.requests": fake_google_auth.transport.requests,
            },
        ):
            acc = self.manager.authenticate_and_add_account(
                alias="Institucional",
                project_id="proj-ambiental-01",
                email_hint="geo@ejemplo.org",
            )

            # 1. El archivo global del usuario fue restaurado intacto
            self.assertEqual(global_cred.read_bytes(), original_content)

            # 2. El JSON solo contiene metadatos, nunca el token en texto plano
            raw_json = self.accounts_json.read_text(encoding="utf-8")
            self.assertIn("Institucional", raw_json)
            self.assertIn("proj-ambiental-01", raw_json)
            self.assertNotIn("1//CUENTA-A-TOKEN", raw_json)

            # 3. Al inicializar y probar conexión usa Credentials con el token descifrado
            ok, msg = self.manager.test_connection(acc.id)
            self.assertTrue(ok)
            self.assertIn("Institucional", msg)
            self.assertEqual(len(init_calls), 1)
            creds_passed, proj_passed = init_calls[0]
            self.assertEqual(creds_passed.kwargs["refresh_token"], "1//CUENTA-A-TOKEN")
            self.assertEqual(proj_passed, "proj-ambiental-01")

            # 4. Editar proyecto y eliminar cuenta
            updated = self.manager.update_project(acc.id, "proj-ambiental-02")
            self.assertEqual(updated.project_id, "proj-ambiental-02")
            self.manager.delete_account(acc.id)
            self.assertEqual(self.manager.list_accounts(), [])

    def test_authenticate_removes_temp_file_when_none_existed(self):
        global_cred = self.tmp_path / ".config" / "earthengine" / "credentials"
        self.assertFalse(global_cred.exists())
        fake_ee, _ = self._make_fake_ee_for_accounts(global_cred, new_token="1//TEMP-TOK")
        fake_google_oauth2 = types.SimpleNamespace(
            credentials=types.SimpleNamespace(Credentials=_FakeCreds)
        )

        with patch.dict(
            sys.modules,
            {
                "ee": fake_ee,
                "google": types.SimpleNamespace(oauth2=fake_google_oauth2),
                "google.oauth2": fake_google_oauth2,
                "google.oauth2.credentials": fake_google_oauth2.credentials,
            },
        ):
            acc = self.manager.authenticate_and_add_account(
                alias="Temporal",
                project_id="proj-temp",
                email_hint="tmp@ejemplo.org",
            )
            self.assertFalse(global_cred.exists())
            self.manager.delete_account(acc.id)

    def test_peru_departments_cache_grid_and_estimation(self):
        # Simular descarga desde el asset oficial projects/gee-unas/assets/Departamento_Peru
        cache_dir = self.tmp_path / "cache"
        asset_fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"NOMBDEP": "LORETO"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[-76.0, -5.0], [-74.0, -5.0], [-74.0, -3.0], [-76.0, -3.0], [-76.0, -5.0]]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {"NOMBDEP": "SAN MARTIN"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[-77.5, -8.0], [-76.0, -8.0], [-76.0, -6.0], [-77.5, -6.0], [-77.5, -8.0]]],
                    },
                },
            ],
        }
        requested_assets = []

        class _FakeFC:
            def __init__(self, asset_id):
                requested_assets.append(asset_id)

            def map(self, _fn):
                return self

            def getInfo(self):
                return asset_fc

        fake_ee = types.SimpleNamespace(FeatureCollection=lambda aid: _FakeFC(aid))

        geom_san_martin, label = load_peru_study_area(
            departments=["San Martín"], ee_module=fake_ee, cache_dir=cache_dir
        )
        self.assertEqual(requested_assets, [PERU_DEPARTMENTS_ASSET])
        self.assertIn("San Martín", label)
        self.assertIn(PERU_DEPARTMENTS_ASSET, label)
        self.assertTrue((cache_dir / "peru_departamentos_asset.geojson").exists())

        geom_loreto, label_lor = load_peru_study_area(
            departments=["Loreto"], cache_dir=cache_dir
        )
        self.assertIn("Loreto", label_lor)
        tiles = generate_tiles(geom_loreto, tile_size_deg=1.0)
        self.assertEqual(len(tiles), 4)

        preview = create_grid_preview_layer(tiles)
        self.assertEqual(preview.featureCount(), 4)
        self.assertEqual(len(QgsProject.instance().mapLayersByName("Grilla_Teselas_GEE")), 1)

        params = ExportJobParams(
            collection=COLLECTION_S2,
            start_date="2025-01-01",
            end_date="2026-01-01",
            cloud_threshold=20,
            apply_cloud_mask=True,
            reducer="median",
            bands=["Red", "NIR", "NDVI", "NDWI"],
            scale=10,
            crs="EPSG:32718",
            destination="drive",
            destination_target="GeoAmbiental_Peru",
            file_prefix="S2_Loreto",
            tile_size_deg=1.0,
        )
        est = estimate_order(tiles, params)
        self.assertEqual(est.tile_count, 4)
        self.assertGreater(est.approx_total_band_pixels, 100_000_000)
        self.assertTrue(est.quota_warning)
        self.assertIn("cuota", est.quota_warning_message.lower())

        # Fallback nacional Perú offline
        geom_peru, peru_label = load_peru_study_area(cache_dir=self.tmp_path / "empty_cache")
        self.assertIn("Perú", peru_label)
        self.assertFalse(geom_peru.isEmpty())

    def test_build_study_area_from_qgis_layer(self):
        layer = QgsVectorLayer("Polygon?crs=EPSG:32718", "concesion", "memory")
        pr = layer.dataProvider()
        feat = QgsFeature()
        feat.setGeometry(
            QgsGeometry.fromPolygonXY(
                [[
                    QgsPointXY(500000.0, 8600000.0),
                    QgsPointXY(510000.0, 8600000.0),
                    QgsPointXY(510000.0, 8610000.0),
                    QgsPointXY(500000.0, 8610000.0),
                    QgsPointXY(500000.0, 8600000.0),
                ]]
            )
        )
        pr.addFeatures([feat])
        layer.updateExtents()

        geom_4326 = build_study_area_from_qgis_layer(layer)
        self.assertFalse(geom_4326.isEmpty())
        bb = geom_4326.boundingBox()
        self.assertTrue(-80.0 < bb.xMinimum() < bb.xMaximum() < -70.0)

    def test_submit_tile_export_s2_and_landsat(self):
        exported = []

        class _FakeImg:
            def __init__(self, tag):
                self.tag = tag

            def select(self, *_a):
                return self

            def multiply(self, *_a):
                return self

            def add(self, *_a):
                return self

            def rename(self, *_a):
                return self

            def bitwiseAnd(self, *_a):
                return self

            def eq(self, *_a):
                return self

            def neq(self, *_a):
                return self

            def And(self, *_a):
                return self

            def updateMask(self, *_a):
                return self

            def normalizedDifference(self, *_a):
                return self

            def addBands(self, *_a):
                return self

            def clip(self, *_a):
                return self

            def toFloat(self, *_a):
                return self

        class _FakeCol:
            def __init__(self, cid):
                self.cid = cid

            def merge(self, _other):
                return self

            def filterBounds(self, _g):
                return self

            def filterDate(self, *_a):
                return self

            def filter(self, *_a):
                return self

            def map(self, fn):
                fn(_FakeImg(self.cid))
                return self

            def median(self):
                return _FakeImg(self.cid)

            def mean(self):
                return _FakeImg(self.cid)

            def mosaic(self):
                return _FakeImg(self.cid)

        def make_task(kind, **kw):
            exported.append((kind, kw))
            tid = f"TASK_{len(exported)}"
            return types.SimpleNamespace(id=tid, start=lambda: None)

        fake_ee = types.SimpleNamespace(
            ImageCollection=lambda cid: _FakeCol(cid),
            Filter=types.SimpleNamespace(lte=lambda *a: a),
            Geometry=types.SimpleNamespace(
                Polygon=lambda **kw: types.SimpleNamespace(bounds=lambda: kw)
            ),
            batch=types.SimpleNamespace(
                Export=types.SimpleNamespace(
                    image=types.SimpleNamespace(
                        toDrive=lambda **kw: make_task("drive", **kw),
                        toCloudStorage=lambda **kw: make_task("gcs", **kw),
                        toAsset=lambda **kw: make_task("asset", **kw),
                    )
                )
            ),
        )
        # Añadir expression() al _FakeImg
        _FakeImg.expression = lambda self, *_a: self

        tile = generate_tiles(
            QgsGeometry.fromPolygonXY(
                [[
                    QgsPointXY(-75.0, -10.0),
                    QgsPointXY(-74.8, -10.0),
                    QgsPointXY(-74.8, -9.8),
                    QgsPointXY(-75.0, -9.8),
                    QgsPointXY(-75.0, -10.0),
                ]]
            ),
            tile_size_deg=0.5,
        )[0]

        params_s2 = ExportJobParams(
            collection=COLLECTION_S2,
            start_date="2025-01-01",
            end_date="2025-06-01",
            cloud_threshold=20,
            apply_cloud_mask=True,
            reducer="median",
            bands=["NDVI", "NDWI"],
            scale=10,
            crs="EPSG:32718",
            destination="drive",
            destination_target="GeoAmbiental_Drive",
            file_prefix="S2_Test",
            tile_size_deg=0.5,
        )
        tid1 = submit_tile_export(fake_ee, tile, params_s2)
        self.assertEqual(tid1, "TASK_1")
        self.assertEqual(exported[0][0], "drive")
        self.assertEqual(exported[0][1]["crs"], "EPSG:32718")

        params_l89 = ExportJobParams(
            collection=COLLECTION_L89,
            start_date="2025-01-01",
            end_date="2025-06-01",
            cloud_threshold=25,
            apply_cloud_mask=True,
            reducer="mean",
            bands=["NDVI", "NBR"],
            scale=30,
            crs="EPSG:4326",
            destination="asset",
            destination_target="projects/mi-proj/assets/test",
            file_prefix="L89_Test",
            tile_size_deg=0.5,
        )
        tid2 = submit_tile_export(fake_ee, tile, params_l89)
        self.assertEqual(tid2, "TASK_2")
        self.assertEqual(exported[1][0], "asset")
        self.assertTrue(exported[1][1]["assetId"].startswith("projects/mi-proj/assets/test/"))

    def test_task_queue_runner_concurrency_eecu_persistence_and_retry(self):
        acc = self.manager.register_account_with_token(
            alias="Prod", project_id="proj-prod", refresh_token="1//PROD", email="p@e.com"
        )
        tiles = generate_tiles(
            QgsGeometry.fromPolygonXY(
                [[
                    QgsPointXY(-75.0, -10.0),
                    QgsPointXY(-74.0, -10.0),
                    QgsPointXY(-74.0, -9.0),
                    QgsPointXY(-75.0, -9.0),
                    QgsPointXY(-75.0, -10.0),
                ]]
            ),
            tile_size_deg=0.5,
        )
        self.assertEqual(len(tiles), 4)

        params = ExportJobParams(
            collection=COLLECTION_S2,
            start_date="2025-01-01",
            end_date="2025-02-01",
            cloud_threshold=20,
            apply_cloud_mask=True,
            reducer="median",
            bands=["NDVI"],
            scale=10,
            crs="EPSG:32718",
            destination="drive",
            destination_target="Carpeta",
            file_prefix="Test",
            tile_size_deg=0.5,
        )
        orders_dir = self.tmp_path / "orders"
        order = BatchOrder.create(acc.id, acc.alias, acc.project_id, params, tiles)

        submitted_ids = []
        poll_count = {"n": 0}
        init_accounts = []

        def fake_submit(_ee, tile_spec, _params):
            tid = f"GEE_{tile_spec.tile_id}_{len(submitted_ids) + 1}"
            submitted_ids.append(tid)
            return tid

        def fake_get_status(task_ids):
            poll_count["n"] += 1
            results = []
            for tid in task_ids:
                # La primera vez que T0002 falla transitoriamente (429), luego completa
                if "T0002" in tid and tid.endswith("_2"):
                    results.append(
                        {"id": tid, "state": "FAILED", "error_message": "429 Too Many Requests"}
                    )
                else:
                    results.append(
                        {
                            "id": tid,
                            "state": "COMPLETED",
                            "progress": 1.0,
                            "batch_eecu_usage_seconds": 12.5,
                        }
                    )
            return results

        fake_ee = types.SimpleNamespace(
            data=types.SimpleNamespace(
                getTaskStatus=fake_get_status,
                cancelTask=MagicMock(),
            )
        )

        with patch.object(
            self.manager,
            "initialize_account",
            side_effect=lambda aid: (init_accounts.append(aid) or acc),
        ), patch(
            "GeoAmbiental.ee_task_queue.submit_tile_export", side_effect=fake_submit
        ), patch.dict(
            sys.modules, {"ee": fake_ee}
        ):
            runner = EETaskQueueRunner(
                order=order,
                account_manager=self.manager,
                orders_dir=orders_dir,
                max_concurrent=2,
                max_retries=1,
                poll_interval_sec=0.2,
            )
            ok = runner.run()

        self.assertTrue(ok)
        # Todas las teselas usaron únicamente la cuenta seleccionada
        self.assertEqual(init_accounts, [acc.id])
        summary = order.summary()
        self.assertEqual(summary["counts"][STATE_COMPLETED], 4)
        self.assertEqual(summary["eecu_seconds"], 50.0)

        # Persistencia JSON + reset de fallidas
        saved_path = order.json_path(orders_dir)
        self.assertTrue(saved_path.exists())
        reloaded = BatchOrder.load(saved_path)
        self.assertEqual(len(reloaded.tiles), 4)
        reloaded.tiles[0].state = STATE_FAILED
        reloaded.tiles[2].state = STATE_CANCELLED
        self.assertEqual(reloaded.reset_failed_tiles(), 2)
        self.assertEqual(reloaded.tiles[0].state, STATE_PENDING)

    def test_multi_account_distribution_9_tiles_across_3_accounts(self):
        acc1 = self.manager.register_account_with_token("Cuenta_1", "proj-1", "1//T1", "c1@e.com")
        acc2 = self.manager.register_account_with_token("Cuenta_2", "proj-2", "1//T2", "c2@e.com")
        acc3 = self.manager.register_account_with_token("Cuenta_3", "proj-3", "1//T3", "c3@e.com")

        # Polígono 1.5° x 1.5° con teselas de 0.5° => 3 x 3 = 9 teselas exactas
        tiles = generate_tiles(
            QgsGeometry.fromPolygonXY(
                [[
                    QgsPointXY(-75.0, -10.5),
                    QgsPointXY(-73.5, -10.5),
                    QgsPointXY(-73.5, -9.0),
                    QgsPointXY(-75.0, -9.0),
                    QgsPointXY(-75.0, -10.5),
                ]]
            ),
            tile_size_deg=0.5,
        )
        self.assertEqual(len(tiles), 9)

        params = ExportJobParams(
            collection=COLLECTION_S2,
            start_date="2025-01-01",
            end_date="2025-02-01",
            cloud_threshold=20,
            apply_cloud_mask=True,
            reducer="median",
            bands=["NDVI"],
            scale=10,
            crs="EPSG:32718",
            destination="drive",
            destination_target="Carpeta",
            file_prefix="Test9",
            tile_size_deg=0.5,
        )
        orders_dir = self.tmp_path / "orders_multi"
        order = BatchOrder.create(
            acc1.id, acc1.alias, acc1.project_id, params, tiles,
            accounts=[acc1, acc2, acc3],
        )

        # Verificar reparto equitativo: 3 teselas por cuenta
        self.assertEqual(
            order.account_distribution(),
            {"Cuenta_1": 3, "Cuenta_2": 3, "Cuenta_3": 3},
        )

        init_calls = []
        acc_map = {acc1.id: acc1, acc2.id: acc2, acc3.id: acc3}
        submitted = []

        def fake_submit(_ee, tile_spec, _params):
            tid = f"GEE_{tile_spec.tile_id}"
            submitted.append(tid)
            return tid

        def fake_get_status(task_ids):
            return [
                {"id": tid, "state": "COMPLETED", "progress": 1.0, "batch_eecu_usage_seconds": 5.0}
                for tid in task_ids
            ]

        fake_ee = types.SimpleNamespace(
            data=types.SimpleNamespace(getTaskStatus=fake_get_status, cancelTask=MagicMock())
        )

        with patch.object(
            self.manager,
            "initialize_account",
            side_effect=lambda aid: (init_calls.append(aid) or acc_map[aid]),
        ), patch(
            "GeoAmbiental.ee_task_queue.submit_tile_export", side_effect=fake_submit
        ), patch.dict(
            sys.modules, {"ee": fake_ee}
        ):
            runner = EETaskQueueRunner(
                order=order,
                account_manager=self.manager,
                orders_dir=orders_dir,
                max_concurrent=3,
                max_retries=1,
                poll_interval_sec=0.2,
            )
            ok = runner.run()

        self.assertTrue(ok)
        self.assertEqual(order.summary()["counts"][STATE_COMPLETED], 9)
        self.assertEqual(set(init_calls), {acc1.id, acc2.id, acc3.id})

        reloaded = BatchOrder.load(order.json_path(orders_dir))
        self.assertEqual(
            reloaded.account_distribution(),
            {"Cuenta_1": 3, "Cuenta_2": 3, "Cuenta_3": 3},
        )

    def test_ui_widgets_and_plugin_integration(self):
        acc = self.manager.register_account_with_token(
            alias="Bosques", project_id="proj-bosques", refresh_token="1//BOSQUES", email="b@e.com"
        )
        iface = MagicMock()
        msg_bar = MagicMock()
        iface.messageBar.return_value = msg_bar
        iface.mapCanvas.return_value = None

        w = GEEAccountsWidget(iface=iface, manager=self.manager)
        self.assertEqual(w.current_account_id(), acc.id)
        with patch.object(self.manager, "test_connection", return_value=(True, "OK GEE")):
            w.on_test_connection()
        msg_bar.pushMessage.assert_called()

        dlg = TiledBatchExportDialog(iface=iface, account_manager=self.manager)
        self.manager.register_account_with_token(
            alias="Bosques_2", project_id="proj-bosques-2", refresh_token="1//BOSQUES2", email="b2@e.com"
        )
        self.assertTrue(dlg.on_preview_grid())
        self.assertGreater(len(dlg._preview_tiles), 0)
        self.assertIn("Teselas:", dlg.lbl_estimate.text())
        self.assertIn("2 cuentas GEE", dlg.lbl_estimate.text())
        self.assertEqual(dlg.table_tasks.columnCount(), 8)
        dlg.close()
        w.close()

        # Verificar menú del plugin con las nuevas entradas
        win = QMainWindow()
        plugin_menu = QMenu("Complementos", win)
        iface.mainWindow.return_value = win
        iface.pluginMenu.return_value = plugin_menu
        iface.addToolBar.side_effect = lambda title: QToolBar(title, win)

        plugin = GeoAmbiental.classFactory(iface)
        with patch("GeoAmbiental.geo_ambiental_plugin.background_gee_initialize"):
            plugin.initGui()

        titles = [a.text() for a in plugin.main_menu.actions() if not a.isSeparator()]
        self.assertIn("Exportación Masiva (GEE)", titles)
        self.assertIn("Gestor de cuentas GEE", titles)
        plugin.unload()


if __name__ == "__main__":
    unittest.main(verbosity=2)
