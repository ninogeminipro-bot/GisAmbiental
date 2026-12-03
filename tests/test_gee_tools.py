# -*- coding: utf-8 -*-
"""Pruebas unitarias para dependencias GEE, autenticación GEE y ciclo de vida del plugin."""

import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from qgis.core import QgsApplication, QgsProcessingException, QgsSettings
from qgis.PyQt.QtWidgets import QMainWindow, QMenu, QToolBar

PROJECT_PARENT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if PROJECT_PARENT not in sys.path:
    sys.path.insert(0, PROJECT_PARENT)

import GeoAmbiental  # noqa: E402
from GeoAmbiental.gui.gee_auth_dialog import GEEAuthDialog  # noqa: E402
from GeoAmbiental.gui.install_deps_dialog import (  # noqa: E402
    InstallDepsDialog,
    build_pip_command,
)
from GeoAmbiental.utils.dependencies import (  # noqa: E402
    RUNTIME_DEPENDENCIES,
    check_installed,
)
from GeoAmbiental.utils.gee_init import (  # noqa: E402
    SETTINGS_KEY_EMAIL,
    SETTINGS_KEY_PROJECT,
    ensure_gee_initialized,
    is_initialized,
)


class TestGEETools(unittest.TestCase):
    """Pruebas de utilidades, diálogos GEE e integración en el plugin."""

    @classmethod
    def setUpClass(cls):
        cls.qgs = QgsApplication([], True)
        cls.qgs.initQgis()

    @classmethod
    def tearDownClass(cls):
        cls.qgs.exitQgis()

    def setUp(self):
        settings = QgsSettings()
        self._prev_project = settings.value(SETTINGS_KEY_PROJECT, None)
        self._prev_email = settings.value(SETTINGS_KEY_EMAIL, None)

    def tearDown(self):
        settings = QgsSettings()
        if self._prev_project is None:
            settings.remove(SETTINGS_KEY_PROJECT)
        else:
            settings.setValue(SETTINGS_KEY_PROJECT, self._prev_project)

        if self._prev_email is None:
            settings.remove(SETTINGS_KEY_EMAIL)
        else:
            settings.setValue(SETTINGS_KEY_EMAIL, self._prev_email)

    def test_requirements_aligned_with_runtime_dependencies(self):
        req_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "requirements.txt",
        )
        with open(req_path, "r", encoding="utf-8") as handle:
            req_lines = [
                line.strip()
                for line in handle
                if line.strip() and not line.strip().startswith("#")
            ]

        req_names = [line.split(">=")[0].split("==")[0].strip() for line in req_lines]
        dep_names = [dep.pip_name for dep in RUNTIME_DEPENDENCIES]
        self.assertEqual(dep_names, req_names)

        installed, missing = check_installed()
        self.assertEqual(len(installed) + len(missing), len(RUNTIME_DEPENDENCIES))

    def test_build_pip_command(self):
        cmd_target = build_pip_command(["earthengine-api"], target_dir="/tmp/qgis_py")
        self.assertIn("earthengine-api", cmd_target)
        self.assertIn("--target", cmd_target)
        self.assertIn("/tmp/qgis_py", cmd_target)
        self.assertNotIn("--user", cmd_target)

        cmd_user = build_pip_command(["earthengine-api", "rasterio"], target_dir="")
        self.assertIn("--user", cmd_user)
        self.assertIn("rasterio", cmd_user)

    def test_install_deps_dialog_ui_and_finish(self):
        dlg = InstallDepsDialog(
            ["earthengine-api", "rasterio"],
            installed_deps=["requests"],
            auto_start=False,
        )
        self.assertIn("earthengine-api", dlg.info_label.text())
        self.assertIn("requests", dlg.info_label.text())
        self.assertFalse(dlg.close_btn.isEnabled())

        dlg.process_finished(0, 0)
        self.assertTrue(dlg.close_btn.isEnabled())
        self.assertEqual(dlg.close_btn.text(), "Cerrar")
        self.assertIn("REINICIA QGIS", dlg.info_label.text())

        dlg.process_finished(1, 0)
        self.assertIn("errores", dlg.info_label.text())
        dlg.close()

    def test_ensure_gee_initialized_with_mock_ee(self):
        fake_ee = types.SimpleNamespace(
            data=types.SimpleNamespace(_credentials=None),
            Initialize=MagicMock(),
        )
        settings = QgsSettings()
        settings.setValue(SETTINGS_KEY_PROJECT, "mi-proyecto-ambiental")

        with patch.dict(sys.modules, {"ee": fake_ee}):
            self.assertFalse(is_initialized())
            feedback = MagicMock()
            ensure_gee_initialized(feedback=feedback)
            fake_ee.Initialize.assert_called_once_with(project="mi-proyecto-ambiental")
            feedback.pushInfo.assert_called_once()

            fake_ee.data._credentials = object()
            self.assertTrue(is_initialized())

    def test_ensure_gee_initialized_raises_helpful_error(self):
        fake_ee = types.SimpleNamespace(
            data=types.SimpleNamespace(_credentials=None),
            Initialize=MagicMock(side_effect=RuntimeError("No credentials")),
        )
        with patch.dict(sys.modules, {"ee": fake_ee}):
            with self.assertRaises(QgsProcessingException) as ctx:
                ensure_gee_initialized()
            self.assertIn("Autenticación GEE", str(ctx.exception))

    def test_gee_auth_dialog_status_and_save(self):
        settings = QgsSettings()
        settings.setValue(SETTINGS_KEY_PROJECT, "proyecto-forestal-01")
        settings.setValue(SETTINGS_KEY_EMAIL, "monitoreo@gmail.com")

        dlg = GEEAuthDialog()
        self.assertEqual(dlg.txt_project.text(), "proyecto-forestal-01")
        self.assertEqual(dlg.txt_email.text(), "monitoreo@gmail.com")

        dlg.txt_project.setText("nuevo-proyecto-gee")
        dlg.txt_email.setText("bosques@gmail.com")
        dlg._persist_settings()

        self.assertEqual(
            settings.value(SETTINGS_KEY_PROJECT, "", type=str),
            "nuevo-proyecto-gee",
        )
        self.assertEqual(
            settings.value(SETTINGS_KEY_EMAIL, "", type=str),
            "bosques@gmail.com",
        )
        dlg.close()

    def test_plugin_menu_toolbar_and_actions(self):
        win = QMainWindow()
        plugin_menu = QMenu("Complementos", win)
        iface = MagicMock()
        iface.mainWindow.return_value = win
        iface.pluginMenu.return_value = plugin_menu
        iface.addToolBar.side_effect = lambda title: QToolBar(title, win)

        plugin = GeoAmbiental.classFactory(iface)
        with patch("GeoAmbiental.geo_ambiental_plugin.background_gee_initialize"):
            plugin.initGui()

        self.assertIsNotNone(plugin.main_menu)
        self.assertIsNotNone(plugin.toolbar)
        action_texts = [a.text() for a in plugin.main_menu.actions() if not a.isSeparator()]
        self.assertIn("Análisis Espacial Ambiental", action_texts)
        self.assertIn("Autenticación GEE", action_texts)
        self.assertIn("Instalar dependencias GEE", action_texts)
        self.assertIsNotNone(
            QgsApplication.processingRegistry().algorithmById(
                "geoambiental:multidistancebuffer"
            )
        )

        plugin.unload()
        self.assertIsNone(
            QgsApplication.processingRegistry().algorithmById(
                "geoambiental:multidistancebuffer"
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
