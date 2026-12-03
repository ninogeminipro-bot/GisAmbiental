# -*- coding: utf-8 -*-
"""Pruebas estáticas de cumplimiento para publicación oficial en plugins.qgis.org."""

import ast
import configparser
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_FILES = sorted(
    p for p in ROOT.rglob("*.py")
    if "__pycache__" not in p.parts
)
PLUGIN_FILES = sorted(
    p for p in PY_FILES
    if "tests" not in p.parts and "scripts" not in p.parts
)


class TestPluginOfficialReadiness(unittest.TestCase):
    """Valida metadatos, licencia, compatibilidad Qt5/Qt6, i18n y contratos de Processing."""

    def test_all_python_files_parse_cleanly(self):
        for py_file in PY_FILES:
            ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

    def test_license_file_exists_at_root(self):
        license_file = ROOT / "LICENSE"
        self.assertTrue(license_file.is_file(), "Falta el archivo obligatorio 'LICENSE' en la raíz.")
        content = license_file.read_text(encoding="utf-8").strip()
        self.assertGreater(len(content), 100)

    def test_metadata_required_keys_and_icon(self):
        meta_path = ROOT / "metadata.txt"
        self.assertTrue(meta_path.is_file(), "Falta 'metadata.txt' en la raíz.")

        parser = configparser.ConfigParser()
        parser.read(meta_path, encoding="utf-8")
        self.assertTrue(parser.has_section("general"))

        required = (
            "name",
            "qgisMinimumVersion",
            "description",
            "version",
            "author",
            "email",
            "about",
            "tracker",
            "repository",
            "homepage",
        )
        for key in required:
            val = parser.get("general", key, fallback="").strip()
            self.assertTrue(val, f"Falta el campo obligatorio '{key}' en metadata.txt.")

        icon_rel = parser.get("general", "icon", fallback="").strip()
        self.assertTrue(icon_rel, "Falta 'icon' en metadata.txt.")
        self.assertTrue((ROOT / icon_rel).is_file(), f"No existe el ícono '{icon_rel}'.")
        self.assertEqual(parser.get("general", "supportsQt6", fallback="").strip().lower(), "true")

    def test_processing_algorithms_implement_contract(self):
        alg_dir = ROOT / "processing" / "algorithms"
        alg_files = [p for p in alg_dir.glob("*.py") if p.name != "__init__.py"]
        self.assertGreater(len(alg_files), 0)

        required_methods = {
            "name",
            "displayName",
            "group",
            "groupId",
            "createInstance",
            "initAlgorithm",
            "processAlgorithm",
            "shortHelpString",
        }
        for path in alg_files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            methods = {
                node.name
                for cls in tree.body if isinstance(cls, ast.ClassDef)
                for node in cls.body if isinstance(node, ast.FunctionDef)
            }
            missing = required_methods - methods
            self.assertEqual(missing, set(), f"{path.name} carece de métodos: {sorted(missing)}")

    def test_no_raw_pyqt_imports_or_os_system(self):
        for py_file in PLUGIN_FILES:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith(("PyQt5", "PyQt6")),
                            f"{py_file.name}: usar qgis.PyQt en lugar de {alias.name}",
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        node.module.startswith(("PyQt5", "PyQt6")),
                        f"{py_file.name}: usar qgis.PyQt en lugar de {node.module}",
                    )
                elif isinstance(node, ast.Attribute):
                    if (
                        isinstance(node.value, ast.Name)
                        and node.value.id == "os"
                        and node.attr == "system"
                    ):
                        self.fail(f"{py_file.name}: prohibido usar os.system.")

    def test_i18n_ts_files_and_qtranslator_present(self):
        plugin_src = (ROOT / "geo_ambiental_plugin.py").read_text(encoding="utf-8")
        self.assertIn("QTranslator", plugin_src)
        self.assertTrue((ROOT / "i18n" / "GeoAmbiental_es.ts").is_file())
        self.assertTrue((ROOT / "i18n" / "GeoAmbiental_en.ts").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
