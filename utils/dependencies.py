# -*- coding: utf-8 -*-
"""Registro centralizado y verificación de dependencias GEE para GeoAmbiental."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class Dependency:
    """Describe una dependencia de runtime verificable mediante import."""

    pip_name: str
    import_name: str


# Lista canónica alineada con requirements.txt
RUNTIME_DEPENDENCIES: Tuple[Dependency, ...] = (
    Dependency("earthengine-api", "ee"),
    Dependency("geopandas", "geopandas"),
    Dependency("shapely", "shapely"),
    Dependency("pandas", "pandas"),
    Dependency("numpy", "numpy"),
    Dependency("matplotlib", "matplotlib"),
    Dependency("openpyxl", "openpyxl"),
    Dependency("requests", "requests"),
    Dependency("rasterio", "rasterio"),
)


def check_installed() -> Tuple[List[str], List[str]]:
    """Retorna (instalados, faltantes) según los paquetes de `RUNTIME_DEPENDENCIES`."""
    installed: List[str] = []
    missing: List[str] = []
    for dep in RUNTIME_DEPENDENCIES:
        try:
            __import__(dep.import_name)
            installed.append(dep.pip_name)
        except ImportError:
            missing.append(dep.pip_name)
    return installed, missing
