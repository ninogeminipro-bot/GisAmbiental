# -*- coding: utf-8 -*-
"""Construcción unificada del Área de Interés (AOI) desde capa vectorial o canvas."""

import json
import math

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsProcessingException,
    QgsProject,
    QgsVectorLayer,
)

CRS_4326 = QgsCoordinateReferenceSystem("EPSG:4326")


class AOIResult:
    """Contenedor con la geometría normalizada en EPSG:4326 y metadatos del AOI."""

    __slots__ = (
        "geom_4326",
        "geo_dict",
        "source_crs",
        "aoi_layer",
        "is_from_layer",
    )

    def __init__(self, geom_4326, geo_dict, source_crs, aoi_layer, is_from_layer):
        self.geom_4326 = geom_4326
        self.geo_dict = geo_dict
        self.source_crs = source_crs
        self.aoi_layer = aoi_layer
        self.is_from_layer = is_from_layer

    @property
    def source_crs_authid(self):
        """Retorna el authid del CRS original (ej. 'EPSG:32718')."""
        return self.source_crs.authid() if self.source_crs.isValid() else "EPSG:4326"

    def to_ee_geometry(self, ee_module):
        """Convierte la geometría en EPSG:4326 a `ee.Geometry` sin perder partes."""
        return to_ee_geometry(self.geom_4326, ee_module, self.geo_dict)

    def bbox_degrees(self):
        """Retorna (xmin, ymin, xmax, ymax) del bounding box en EPSG:4326."""
        bb = self.geom_4326.boundingBox()
        return bb.xMinimum(), bb.yMinimum(), bb.xMaximum(), bb.yMaximum()

    def bbox_size_m(self):
        """Retorna (ancho_m, alto_m) aproximados en metros."""
        xmin, ymin, xmax, ymax = self.bbox_degrees()
        lat_mid = (ymin + ymax) / 2.0
        m_per_deg_x = max(1.0, 111_320.0 * abs(math.cos(math.radians(lat_mid))))
        m_per_deg_y = 111_320.0
        return (xmax - xmin) * m_per_deg_x, (ymax - ymin) * m_per_deg_y

    def estimate_pixels(self, scale_m=5566):
        """Estima la cantidad de píxeles del bounding box a la resolución dada."""
        w_m, h_m = self.bbox_size_m()
        w_px = max(1, int(math.ceil(w_m / scale_m)))
        h_px = max(1, int(math.ceil(h_m / scale_m)))
        return w_px * h_px


def build_aoi(
    algorithm,
    parameters,
    context,
    feedback=None,
    layer_param="INPUT_LAYER",
    extent_param="INPUT_EXTENT",
):
    """Construye el AOI desde una capa poligonal (`INPUT_LAYER`) o recuadro (`INPUT_EXTENT`)."""
    source = algorithm.parameterAsSource(parameters, layer_param, context)
    if source is not None:
        return _build_from_source(source, feedback)

    extent = algorithm.parameterAsExtent(parameters, extent_param, context)
    if extent is not None and not extent.isNull() and not extent.isEmpty():
        source_crs = algorithm.parameterAsExtentCrs(parameters, extent_param, context)
        if not source_crs.isValid():
            proj_crs = QgsProject.instance().crs()
            source_crs = proj_crs if proj_crs.isValid() else CRS_4326
        return _build_from_extent(extent, source_crs, feedback)

    raise QgsProcessingException(
        "Debe proporcionar una Capa Vectorial de Polígono (Opción 1) o un "
        "Recuadro en el Canvas (Opción 2) como Área de Interés."
    )


def _build_from_source(source, feedback=None):
    source_crs = source.sourceCrs()
    if feedback is not None:
        feedback.pushInfo(
            f"AOI [Capa Vectorial]: SRC origen = {source_crs.authid() or 'EPSG:4326'} | "
            "reproyectando a EPSG:4326 para GEE..."
        )

    transform_ctx = QgsProject.instance().transformContext()
    needs_transform = source_crs.isValid() and source_crs.authid() != "EPSG:4326"
    xform = (
        QgsCoordinateTransform(source_crs, CRS_4326, transform_ctx)
        if needs_transform
        else None
    )

    geoms_4326 = []
    for feat in source.getFeatures():
        geom = feat.geometry()
        if geom is None or geom.isNull() or geom.isEmpty():
            continue
        if xform is not None:
            geom = QgsGeometry(geom)
            geom.transform(xform)
        geoms_4326.append(geom)

    if not geoms_4326:
        raise QgsProcessingException(
            "La capa vectorial de entrada no contiene geometrías poligonales válidas."
        )

    geom_union = QgsGeometry.unaryUnion(geoms_4326)
    if geom_union is None or geom_union.isEmpty():
        raise QgsProcessingException(
            "No se pudo unificar la geometría del área de interés."
        )

    mem_layer = QgsVectorLayer("MultiPolygon?crs=EPSG:4326", "aoi_layer", "memory")
    feat = QgsFeature()
    feat.setGeometry(geom_union)
    mem_layer.dataProvider().addFeature(feat)
    mem_layer.updateExtents()

    geo_dict = json.loads(geom_union.asJson())
    return AOIResult(
        geom_4326=geom_union,
        geo_dict=geo_dict,
        source_crs=source_crs if source_crs.isValid() else CRS_4326,
        aoi_layer=mem_layer,
        is_from_layer=True,
    )


def _build_from_extent(extent, source_crs, feedback=None):
    if feedback is not None:
        feedback.pushInfo(
            f"AOI [Recuadro Canvas]: SRC = {source_crs.authid()} | "
            f"extensión ({extent.xMinimum():.4f}, {extent.yMinimum():.4f}, "
            f"{extent.xMaximum():.4f}, {extent.yMaximum():.4f})."
        )

    geom = QgsGeometry.fromRect(extent)
    if source_crs.isValid() and source_crs.authid() != "EPSG:4326":
        transform_ctx = QgsProject.instance().transformContext()
        xform = QgsCoordinateTransform(source_crs, CRS_4326, transform_ctx)
        geom = QgsGeometry(geom)
        geom.transform(xform)

    mem_layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "aoi_extent", "memory")
    feat = QgsFeature()
    feat.setGeometry(geom)
    mem_layer.dataProvider().addFeature(feat)
    mem_layer.updateExtents()

    geo_dict = json.loads(geom.asJson())
    return AOIResult(
        geom_4326=geom,
        geo_dict=geo_dict,
        source_crs=source_crs if source_crs.isValid() else CRS_4326,
        aoi_layer=mem_layer,
        is_from_layer=False,
    )


def to_ee_geometry(qgs_geom_4326, ee_module, geo_dict=None):
    """Convierte una `QgsGeometry` en EPSG:4326 a `ee.Geometry` poligonal."""
    if geo_dict is None:
        geo_dict = json.loads(qgs_geom_4326.asJson())

    gtype = geo_dict.get("type")
    if gtype == "Polygon":
        return ee_module.Geometry.Polygon(
            coords=geo_dict["coordinates"],
            proj="EPSG:4326",
            geodesic=False,
            evenOdd=True,
        )

    if gtype == "MultiPolygon":
        return ee_module.Geometry.MultiPolygon(
            coords=geo_dict["coordinates"],
            proj="EPSG:4326",
            geodesic=False,
            evenOdd=True,
        )

    if gtype == "GeometryCollection":
        poly_coords = []
        for sub in geo_dict.get("geometries", []):
            sub_type = sub.get("type")
            if sub_type == "Polygon":
                poly_coords.append(sub["coordinates"])
            elif sub_type == "MultiPolygon":
                poly_coords.extend(sub["coordinates"])
        if not poly_coords:
            raise QgsProcessingException(
                "El área de interés no contiene polígonos válidos tras la conversión."
            )
        return ee_module.Geometry.MultiPolygon(
            coords=poly_coords,
            proj="EPSG:4326",
            geodesic=False,
            evenOdd=True,
        )

    return ee_module.Geometry(geo_dict)


def safe_simplify(geom_4326, tolerance_deg=0.0001, min_area_deg2=1e-8):
    """Simplifica geometrías extensas preservando intactos los AOI pequeños."""
    if geom_4326 is None or geom_4326.isEmpty():
        return geom_4326
    if geom_4326.area() < min_area_deg2:
        return geom_4326
    simplified = geom_4326.simplify(tolerance_deg)
    if simplified is None or simplified.isEmpty():
        return geom_4326
    return simplified
