# -*- coding: utf-8 -*-
"""Proveedor de algoritmos de Processing para GeoAmbiental."""

import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QIcon

from .algorithms.chirps_annual_precipitation import (
    AnnualCHIRPSPrecipitationAlgorithm,
)
from .algorithms.multi_distance_buffer import MultiDistanceBufferAlgorithm


class GeoAmbientalProvider(QgsProcessingProvider):
    """Proveedor de herramientas SIG para monitoreo ambiental y forestal."""

    def tr(self, message):
        """Traduce cadenas del proveedor usando el contexto de QGIS."""
        return QCoreApplication.translate("GeoAmbientalProvider", message)

    def loadAlgorithms(self):
        """Carga los algoritmos disponibles en el proveedor."""
        self.addAlgorithm(MultiDistanceBufferAlgorithm())
        self.addAlgorithm(AnnualCHIRPSPrecipitationAlgorithm())

    def id(self):
        """Identificador único del proveedor en Processing."""
        return "geoambiental"

    def name(self):
        """Nombre visible en la Caja de herramientas de Procesos."""
        return self.tr("GeoAmbiental")

    def longName(self):
        """Nombre descriptivo del proveedor."""
        return self.tr("GeoAmbiental - Monitoreo Ambiental y Forestal")

    def icon(self):
        """Ícono del proveedor."""
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "icons", "geo_ambiental.svg"
        )
        return QIcon(icon_path)
