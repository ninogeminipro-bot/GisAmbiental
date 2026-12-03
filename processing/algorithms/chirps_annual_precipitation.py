# -*- coding: utf-8 -*-
"""Algoritmo de precipitación acumulada anual con CHIRPS Daily (GEE) para GeoAmbiental."""

import math
import os

from qgis.core import (
    QgsColorRampShader,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterCrs,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterExtent,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterRasterDestination,
    QgsProcessingParameterString,
    QgsRasterLayer,
    QgsRasterShader,
    QgsSingleBandPseudoColorRenderer,
)
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QColor, QIcon

from ...utils.aoi_builder import build_aoi, safe_simplify, to_ee_geometry
from ...utils.gee_init import ensure_gee_initialized
from ...utils.gee_raster_export import (
    DEFAULT_DRIVE_FOLDER,
    EXPORT_METHOD_LABELS,
    ExportMethod,
    download_or_export_raster,
)
from ...utils.qt_compat import (
    QGSCRS_INTERPOLATED,
    QGSPROC_TYPE_VECTOR_POLYGON,
    QGSRASTER_STATS_MAX,
    QGSRASTER_STATS_MIN,
)


class PrecipitationPostProcessor(QgsProcessingLayerPostProcessorInterface):
    """Aplica la rampa de color YlGnBu de precipitación al cargar la capa en QGIS."""

    PALETTE = ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"]
    _instances = {}

    def __init__(self, year):
        super().__init__()
        self.year = year

    @classmethod
    def create(cls, year):
        """Retorna una instancia persistente por año para evitar recolección prematura."""
        if year not in cls._instances:
            cls._instances[year] = cls(year)
        return cls._instances[year]

    def postProcessLayer(self, layer, context, feedback):
        """Configura el renderizador pseudocolor sobre el raster cargado."""
        if not isinstance(layer, QgsRasterLayer) or not layer.isValid():
            return

        provider = layer.dataProvider()
        stats = provider.bandStatistics(1, QGSRASTER_STATS_MIN | QGSRASTER_STATS_MAX)
        vmin = 0.0
        vmax = 2000.0
        if stats is not None and math.isfinite(stats.maximumValue) and stats.maximumValue > 0:
            vmin = max(0.0, stats.minimumValue) if math.isfinite(stats.minimumValue) else 0.0
            vmax = stats.maximumValue if stats.maximumValue > vmin else vmin + 100.0

        shader = QgsRasterShader()
        color_ramp = QgsColorRampShader()
        color_ramp.setColorRampType(QGSCRS_INTERPOLATED)

        items = []
        n_stops = len(self.PALETTE)
        for idx, hex_color in enumerate(self.PALETTE):
            val = vmin + (vmax - vmin) * (idx / (n_stops - 1))
            items.append(
                QgsColorRampShader.ColorRampItem(
                    val, QColor(hex_color), f"{val:.0f} mm"
                )
            )
        color_ramp.setColorRampItemList(items)
        shader.setRasterShaderFunction(color_ramp)

        renderer = QgsSingleBandPseudoColorRenderer(provider, 1, shader)
        layer.setRenderer(renderer)
        layer.triggerRepaint()


class AnnualCHIRPSPrecipitationAlgorithm(QgsProcessingAlgorithm):
    """Calcula la precipitación acumulada anual (mm) desde UCSB-CHG/CHIRPS/DAILY a 5566 m."""

    INPUT_LAYER = "INPUT_LAYER"
    INPUT_EXTENT = "INPUT_EXTENT"
    YEAR = "YEAR"
    CRS = "CRS"
    EXPORT_METHOD = "EXPORT_METHOD"
    DRIVE_FOLDER = "DRIVE_FOLDER"
    GCS_BUCKET = "GCS_BUCKET"
    OUTPUT = "OUTPUT"

    COLLECTION_ID = "UCSB-CHG/CHIRPS/DAILY"
    BAND_NAME = "precipitation"
    SPATIAL_SCALE_M = 5566
    YEAR_MIN = 1981
    YEAR_MAX = 2026

    def tr(self, string):
        """Traduce cadenas usando el contexto de QGIS."""
        return QCoreApplication.translate("AnnualCHIRPSPrecipitationAlgorithm", string)

    def createInstance(self):
        """Devuelve una nueva instancia del algoritmo."""
        return AnnualCHIRPSPrecipitationAlgorithm()

    def name(self):
        """Identificador interno del algoritmo."""
        return "chirpsannualprecipitation"

    def displayName(self):
        """Nombre visible en la Caja de herramientas y menú."""
        return self.tr("Precipitación anual acumulada (CHIRPS)")

    def group(self):
        """Grupo en la Caja de herramientas de Procesos."""
        return self.tr("Clima y Precipitación (GEE)")

    def groupId(self):
        """Identificador del grupo."""
        return "clima_gee"

    def icon(self):
        """Ícono del algoritmo."""
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "icons",
            "chirps_precip.svg",
        )
        return QIcon(icon_path)

    def shortHelpString(self):
        """Ayuda oficial con resumen de la fuente CHIRPS y guía de parámetros."""
        return self.tr(
            "Calcula y exporta la precipitación acumulada anual (en milímetros) para un año "
            "específico dentro del rango 1981 - 2026, a una resolución espacial de 5566 m, "
            "a partir de un polígono vectorial o un recuadro dibujado en el canvas.\n\n"
            "PARÁMETROS DE ENTRADA:\n"
            "• Opción 1 (Capa vectorial de polígono): recorta la precipitación según la geometría del polígono.\n"
            "• Opción 2 (Recuadro en el canvas): define el área de estudio mediante una extensión rectangular.\n"
            "• Año de análisis (texto): escriba el año entero entre 1981 y 2026 (ejemplo: 2025).\n"
            "• Resolución espacial de exportación: fija en 5566 m (resolución nominal de CHIRPS).\n\n"
            "FUENTE OFICIAL Y DESCRIPCIÓN DE RESUMEN:\n"
            "• Variable GEE: ee.ImageCollection(\"UCSB-CHG/CHIRPS/DAILY\") — banda \"precipitation\" (mm/día).\n"
            "• Conjunto de datos: CHIRPS Daily: Climate Hazards Group InfraRed Precipitation with Station Data (Version 2.0 Final).\n"
            "• Proveedor: UCSB / CHG (Climate Hazards Center, University of California, Santa Barbara).\n"
            "• Resumen: CHIRPS es un registro cuasi-global de precipitación (50°S–50°N) con más de 30 años "
            "de datos continuos desde 1981. Combina imágenes satelitales infrarrojas de resolución espacial de "
            "0.05° (~5566 m) con observaciones de estaciones meteorológicas in-situ para generar series "
            "temporales reticuladas orientadas al monitoreo climático, hidrológico, ambiental, forestal y de sequías.\n"
            "• Cita oficial: Funk, C., Peterson, P., Landsfeld, M., Pedreros, D., Verdin, J., Shukla, S., "
            "Husak, G., Rowland, J., Harrison, L., Hoell, A., & Michaelsen, J. (2015). "
            "\"The climate hazards infrared precipitation with stations—a new environmental record for "
            "monitoring extremes\". Scientific Data, 2, 150066. DOI: 10.1038/sdata.2015.66.\n"
            "• Catálogo oficial GEE: https://developers.google.com/earth-engine/datasets/catalog/UCSB-CHG_CHIRPS_DAILY"
        )

    def initAlgorithm(self, config=None):
        """Define los parámetros del algoritmo."""
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_LAYER,
                self.tr("Opción 1: Capa vectorial de polígono (área de estudio)"),
                [QGSPROC_TYPE_VECTOR_POLYGON],
                optional=True,
            )
        )

        self.addParameter(
            QgsProcessingParameterExtent(
                self.INPUT_EXTENT,
                self.tr("Opción 2: Recuadro en el canvas (extensión)"),
                optional=True,
            )
        )

        self.addParameter(
            QgsProcessingParameterString(
                self.YEAR,
                self.tr("Año de análisis (rango 1981 - 2026)"),
                defaultValue="2025",
            )
        )

        self.addParameter(
            QgsProcessingParameterCrs(
                self.CRS,
                self.tr("Sistema de referencia de coordenadas (CRS) de salida"),
                defaultValue="EPSG:4326",
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.EXPORT_METHOD,
                self.tr("Método de exportación"),
                options=EXPORT_METHOD_LABELS,
                defaultValue=0,
            )
        )

        drive_param = QgsProcessingParameterString(
            self.DRIVE_FOLDER,
            self.tr("Carpeta en Google Drive (solo si exporta a Drive)"),
            defaultValue=DEFAULT_DRIVE_FOLDER,
            optional=True,
        )
        drive_param.setFlags(
            drive_param.flags() | QgsProcessingParameterDefinition.Flag.FlagAdvanced
        )
        self.addParameter(drive_param)

        gcs_param = QgsProcessingParameterString(
            self.GCS_BUCKET,
            self.tr("Nombre del Bucket GCS (solo si exporta a GCS)"),
            optional=True,
        )
        gcs_param.setFlags(
            gcs_param.flags() | QgsProcessingParameterDefinition.Flag.FlagAdvanced
        )
        self.addParameter(gcs_param)

        self.addParameter(
            QgsProcessingParameterRasterDestination(
                self.OUTPUT,
                self.tr("Precipitación acumulada anual (GeoTIFF 5566 m)"),
                optional=True,
            )
        )

    @classmethod
    def parse_year(cls, year_text):
        """Valida que el año ingresado en texto sea un entero entre 1981 y 2026."""
        if not year_text or not str(year_text).strip():
            raise QgsProcessingException(
                f"Debe escribir un año válido entre {cls.YEAR_MIN} y {cls.YEAR_MAX} (ejemplo: 2025)."
            )

        cleaned = str(year_text).strip()
        try:
            year = int(cleaned)
        except ValueError as exc:
            raise QgsProcessingException(
                f"Año inválido: '{cleaned}'. Escriba un año numérico entero entre {cls.YEAR_MIN} y {cls.YEAR_MAX}."
            ) from exc

        if year < cls.YEAR_MIN or year > cls.YEAR_MAX:
            raise QgsProcessingException(
                f"El año {year} está fuera del rango permitido ({cls.YEAR_MIN} - {cls.YEAR_MAX})."
            )
        return year

    def _log_statistics(self, ee, precip_img, roi_ee, year, feedback):
        """Calcula y registra estadísticas espaciales de precipitación acumulada (mm)."""
        try:
            reducer = (
                ee.Reducer.min()
                .combine(reducer2=ee.Reducer.max(), sharedInputs=True)
                .combine(reducer2=ee.Reducer.mean(), sharedInputs=True)
                .combine(reducer2=ee.Reducer.stdDev(), sharedInputs=True)
            )
            stats = precip_img.reduceRegion(
                reducer=reducer,
                geometry=roi_ee,
                scale=self.SPATIAL_SCALE_M,
                maxPixels=int(1e13),
            ).getInfo()

            if not stats:
                return

            p_min = stats.get(f"{self.BAND_NAME}_min")
            p_max = stats.get(f"{self.BAND_NAME}_max")
            p_mean = stats.get(f"{self.BAND_NAME}_mean")
            p_std = stats.get(f"{self.BAND_NAME}_stdDev")

            feedback.pushInfo(f"--- Estadísticas de precipitación acumulada {year} ---")
            if p_mean is not None:
                feedback.pushInfo(f"  Promedio areal : {p_mean:.2f} mm")
            if p_min is not None and p_max is not None:
                feedback.pushInfo(f"  Mínimo / Máximo: {p_min:.2f} mm / {p_max:.2f} mm")
            if p_std is not None:
                feedback.pushInfo(f"  Desv. estándar : {p_std:.2f} mm")
        except Exception as exc:
            feedback.pushWarning(
                f"No se pudieron calcular las estadísticas resumidas en GEE: {exc}"
            )

    def processAlgorithm(self, parameters, context, feedback):
        """Ejecuta el cálculo y exportación de precipitación acumulada anual CHIRPS."""
        year_text = self.parameterAsString(parameters, self.YEAR, context)
        year = self.parse_year(year_text)

        export_method = ExportMethod(
            self.parameterAsEnum(parameters, self.EXPORT_METHOD, context)
        )
        drive_folder = self.parameterAsString(parameters, self.DRIVE_FOLDER, context)
        gcs_bucket = self.parameterAsString(parameters, self.GCS_BUCKET, context)
        out_tif = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)

        if export_method == ExportMethod.LOCAL and not out_tif:
            raise QgsProcessingException(
                "Debe indicar una ruta de salida GeoTIFF para la descarga local."
            )
        if export_method == ExportMethod.GCS and not gcs_bucket:
            raise QgsProcessingException(
                "Debe especificar el nombre del Bucket GCS para exportar a Google Cloud Storage."
            )

        crs_obj = self.parameterAsCrs(parameters, self.CRS, context)
        out_crs = crs_obj.authid() if crs_obj.isValid() else "EPSG:4326"

        aoi = build_aoi(
            self,
            parameters,
            context,
            feedback=feedback,
            layer_param=self.INPUT_LAYER,
            extent_param=self.INPUT_EXTENT,
        )
        feedback.setProgress(10)

        ensure_gee_initialized(feedback=feedback)
        if feedback.isCanceled():
            return {}

        import ee

        geom_simp = safe_simplify(aoi.geom_4326, tolerance_deg=0.0001)
        roi_ee = to_ee_geometry(geom_simp, ee)

        start_date = f"{year}-01-01"
        end_date = f"{year + 1}-01-01"

        feedback.pushInfo(
            f"Consultando {self.COLLECTION_ID} para el año {year} "
            f"({start_date} a {year}-12-31) con resolución {self.SPATIAL_SCALE_M} m..."
        )

        chirps = (
            ee.ImageCollection(self.COLLECTION_ID)
            .filterDate(start_date, end_date)
            .filterBounds(roi_ee)
            .select(self.BAND_NAME)
        )

        image_count = chirps.size().getInfo()
        if not image_count:
            raise QgsProcessingException(
                f"No hay imágenes disponibles en '{self.COLLECTION_ID}' para el año {year} "
                "en el área de estudio seleccionada."
            )

        feedback.pushInfo(
            f"Imágenes diarias CHIRPS encontradas para {year}: {image_count}"
        )
        feedback.setProgress(25)

        if feedback.isCanceled():
            return {}

        precip_img = chirps.sum().clip(roi_ee).toFloat()
        self._log_statistics(ee, precip_img, roi_ee, year, feedback)
        feedback.setProgress(35)

        if feedback.isCanceled():
            return {}

        description = f"CHIRPS_Precipitacion_Acumulada_{year}_{self.SPATIAL_SCALE_M}m"
        estimated_px = aoi.estimate_pixels(scale_m=self.SPATIAL_SCALE_M)

        result_path = download_or_export_raster(
            method=export_method,
            image=precip_img,
            region_ee=roi_ee,
            scale=self.SPATIAL_SCALE_M,
            crs=out_crs,
            out_path=out_tif,
            description=description,
            feedback=feedback,
            context=context,
            estimated_pixels=estimated_px,
            drive_folder=drive_folder or DEFAULT_DRIVE_FOLDER,
            gcs_bucket=gcs_bucket,
        )

        feedback.setProgress(100)

        if result_path is None:
            return {}

        if context.willLoadLayerOnCompletion(result_path):
            details = context.layerToLoadOnCompletionDetails(result_path)
            details.name = f"Precipitación Acumulada {year} (mm)"
            details.setPostProcessor(PrecipitationPostProcessor.create(year))

        return {self.OUTPUT: result_path}
