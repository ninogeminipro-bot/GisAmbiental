# -*- coding: utf-8 -*-
"""Empaqueta GeoAmbiental en un archivo ZIP limpio para publicar en plugins.qgis.org."""

import configparser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED_DIRS = {"__pycache__", "tests", "scripts", "dist", "build", ".git", ".vscode", ".idea"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp"}


def read_version() -> str:
    """Lee la versión declarada en `metadata.txt`."""
    parser = configparser.ConfigParser()
    parser.read(ROOT / "metadata.txt", encoding="utf-8")
    return parser.get("general", "version", fallback="0.0.0").strip()


def should_include(path: Path) -> bool:
    """Determina si un archivo debe incluirse en el paquete ZIP oficial."""
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDED_DIRS for part in rel.parts):
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if path.name.startswith("."):
        return False
    return True


def build_plugin_zip() -> Path:
    """Genera `dist/GeoAmbiental-<version>.zip` con la estructura `GeoAmbiental/...`."""
    version = read_version()
    dist_dir = ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dist_dir / f"GeoAmbiental-{version}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(ROOT.rglob("*")):
            if not file_path.is_file() or not should_include(file_path):
                continue
            arcname = Path("GeoAmbiental") / file_path.relative_to(ROOT)
            zf.write(file_path, arcname.as_posix())

    return zip_path


if __name__ == "__main__":
    output_zip = build_plugin_zip()
    size_kb = output_zip.stat().st_size / 1024.0
    print(f"Paquete generado: {output_zip} ({size_kb:.1f} KB)")
