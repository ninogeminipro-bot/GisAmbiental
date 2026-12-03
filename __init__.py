# -*- coding: utf-8 -*-
"""Punto de entrada del plugin GeoAmbiental para QGIS."""


def classFactory(iface):
    """Instancia el plugin GeoAmbiental requerido por QGIS."""
    from .geo_ambiental_plugin import GeoAmbientalPlugin

    return GeoAmbientalPlugin(iface)
