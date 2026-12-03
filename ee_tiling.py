# -*- coding: utf-8 -*-
"""Generación de grilla de teselas, estimación de uso/cuota y exportación GEE."""

from __future__ import annotations

import dataclasses
import json
import math
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsField,
    QgsFillSymbol,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
)

from .utils.qt_compat import QMETATYPE_DOUBLE, QMETATYPE_INT, QMETATYPE_STRING

CRS_4326 = QgsCoordinateReferenceSystem("EPSG:4326")

COLLECTION_S2 = "COPERNICUS/S2_SR_HARMONIZED"
COLLECTION_L89 = "LANDSAT_8_9_C2_L2"
PERU_DEPARTMENTS_ASSET = "projects/gee-unas/assets/Departamento_Peru"
_DEPT_PROPERTY_CANDIDATES = (
    "NOMBDEP",
    "DEPARTAMEN",
    "DEPARTAMENTO",
    "NOMBRE",
    "NAME_1",
    "ADM1_NAME",
    "NOMB_DEP",
    "DEP",
    "DEPART",
    "DPT",
)

COLLECTION_SPECS: Dict[str, Dict[str, Any]] = {
    COLLECTION_S2: {
        "label": "Sentinel-2 SR Harmonized (10 m)",
        "default_scale": 10,
        "cloud_prop": "CLOUDY_PIXEL_PERCENTAGE",
    },
    COLLECTION_L89: {
        "label": "Landsat 8/9 Collection 2 L2 (30 m)",
        "default_scale": 30,
        "cloud_prop": "CLOUD_COVER",
    },
}

REDUCER_OPTIONS: Dict[str, str] = {
    "median": "Mediana (median)",
    "mean": "Promedio (mean)",
    "mosaic": "Mosaico reciente (mosaic)",
}

AVAILABLE_BANDS_AND_INDICES: List[Tuple[str, str]] = [
    ("Blue", "Banda Azul (Blue)"),
    ("Green", "Banda Verde (Green)"),
    ("Red", "Banda Roja (Red)"),
    ("NIR", "Infrarrojo Cercano (NIR)"),
    ("SWIR1", "Infrarrojo de Onda Corta 1 (SWIR1)"),
    ("SWIR2", "Infrarrojo de Onda Corta 2 (SWIR2)"),
    ("NDVI", "NDVI — Índice de Vegetación Normalizado"),
    ("NDWI", "NDWI — Índice Diferencial de Agua"),
    ("EVI", "EVI — Índice de Vegetación Mejorado"),
    ("NBR", "NBR — Índice Normalizado de Área Quemada"),
    ("NDMI", "NDMI — Índice de Humedad de Vegetación"),
]

OUTPUT_CRS_OPTIONS: List[Tuple[str, str]] = [
    ("EPSG:32717", "EPSG:32717 — WGS 84 / UTM Zona 17S"),
    ("EPSG:32718", "EPSG:32718 — WGS 84 / UTM Zona 18S"),
    ("EPSG:32719", "EPSG:32719 — WGS 84 / UTM Zona 19S"),
    ("EPSG:4326", "EPSG:4326 — WGS 84 Geográfico"),
]

DESTINATION_OPTIONS: List[Tuple[str, str]] = [
    ("drive", "Google Drive"),
    ("gcs", "Google Cloud Storage (GCS)"),
    ("asset", "Earth Engine Asset"),
]

# Departamentos del Perú (nombre visible -> nombre en FAO/GAUL/2015/level1)
PERU_DEPARTMENTS: List[Tuple[str, str]] = [
    ("Amazonas", "Amazonas"),
    ("Áncash", "Ancash"),
    ("Apurímac", "Apurimac"),
    ("Arequipa", "Arequipa"),
    ("Ayacucho", "Ayacucho"),
    ("Cajamarca", "Cajamarca"),
    ("Callao", "Callao"),
    ("Cusco", "Cusco"),
    ("Huancavelica", "Huancavelica"),
    ("Huánuco", "Huanuco"),
    ("Ica", "Ica"),
    ("Junín", "Junin"),
    ("La Libertad", "La Libertad"),
    ("Lambayeque", "Lambayeque"),
    ("Lima", "Lima"),
    ("Loreto", "Loreto"),
    ("Madre de Dios", "Madre de Dios"),
    ("Moquegua", "Moquegua"),
    ("Pasco", "Pasco"),
    ("Piura", "Piura"),
    ("Puno", "Puno"),
    ("San Martín", "San Martin"),
    ("Tacna", "Tacna"),
    ("Tumbes", "Tumbes"),
    ("Ucayali", "Ucayali"),
]

# Contorno nacional aproximado de Perú (fallback offline si aún no se descargó GAUL)
_PERU_FALLBACK_COORDS = [
    (-81.33, -4.60),
    (-80.25, -3.40),
    (-77.80, -3.00),
    (-75.20, -0.04),
    (-70.00, -4.20),
    (-70.60, -7.20),
    (-73.70, -9.50),
    (-68.66, -12.50),
    (-69.05, -15.20),
    (-69.48, -17.30),
    (-70.38, -18.35),
    (-71.85, -17.20),
    (-75.40, -15.40),
    (-77.20, -12.10),
    (-79.10, -8.20),
    (-81.10, -5.80),
    (-81.33, -4.60),
]


@dataclasses.dataclass
class TileSpec:
    """Representa una tesela individual recortada al área de estudio."""

    tile_id: str
    row: int
    col: int
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    area_km2: float
    geojson: Dict[str, Any]


@dataclasses.dataclass
class OrderEstimate:
    """Estimación previa de tamaño, píxeles y riesgo de cuota del pedido."""

    tile_count: int
    total_area_km2: float
    approx_pixels_per_band: int
    approx_total_band_pixels: int
    approx_raw_mb: float
    approx_compressed_mb: float
    estimated_eecu_hours: float
    quota_warning: bool
    quota_warning_message: str


@dataclasses.dataclass
class ExportJobParams:
    """Parámetros completos de un pedido masivo por teselas."""

    collection: str
    start_date: str
    end_date: str
    cloud_threshold: int
    apply_cloud_mask: bool
    reducer: str
    bands: List[str]
    scale: int
    crs: str
    destination: str  # 'drive', 'gcs', 'asset'
    destination_target: str  # carpeta Drive / bucket GCS / ruta Asset
    file_prefix: str
    tile_size_deg: float

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExportJobParams":
        return cls(**data)


def default_cache_dir() -> Path:
    """Directorio de caché local dentro del perfil de QGIS usando `pathlib`."""
    settings_dir = QgsApplication.qgisSettingsDirPath()
    base = Path(settings_dir) if settings_dir else (Path.home() / ".geoambiental")
    path = base / "geoambiental" / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _qgs_geometry_from_geojson(geom_dict: Dict[str, Any]) -> Optional[QgsGeometry]:
    """Convierte un diccionario GeoJSON en `QgsGeometry` sin depender de rutas en disco."""
    gtype = geom_dict.get("type")
    coords = geom_dict.get("coordinates")
    if not gtype or not coords:
        return None

    from qgis.core import QgsPointXY

    if gtype == "Polygon":
        rings = [[QgsPointXY(pt[0], pt[1]) for pt in ring] for ring in coords]
        return QgsGeometry.fromPolygonXY(rings)
    if gtype == "MultiPolygon":
        polys = [
            [[QgsPointXY(pt[0], pt[1]) for pt in ring] for ring in poly]
            for poly in coords
        ]
        return QgsGeometry.fromMultiPolygonXY(polys)
    return None


def _normalize_text(value: str) -> str:
    """Normaliza texto en minúsculas y sin tildes para comparar departamentos."""
    nfkd = unicodedata.normalize("NFKD", str(value or "").strip())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def _extract_department_name(props: Dict[str, Any]) -> str:
    """Extrae el nombre del departamento probando los campos habituales del límite Perú."""
    if not isinstance(props, dict):
        return ""
    lower_map = {str(k).upper(): v for k, v in props.items()}
    for key in _DEPT_PROPERTY_CANDIDATES:
        val = lower_map.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for val in props.values():
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _feature_matches_departments(
    props: Dict[str, Any], target_normalized: set
) -> bool:
    """Comprueba si algún atributo del departamento coincide con los seleccionados."""
    if not target_normalized:
        return True
    dept_name = _extract_department_name(props)
    if _normalize_text(dept_name) in target_normalized:
        return True
    for val in (props or {}).values():
        if isinstance(val, str) and _normalize_text(val) in target_normalized:
            return True
    return False


def load_peru_study_area(
    departments: Optional[Sequence[str]] = None,
    ee_module: Any = None,
    cache_dir: Optional[Path] = None,
    force_refresh: bool = False,
) -> Tuple[QgsGeometry, str]:
    """Obtiene el límite nacional de Perú o departamentos desde `projects/gee-unas/assets/Departamento_Peru`.

    Si `ee_module` está disponible y no existe caché local, descarga la colección
    desde el asset `projects/gee-unas/assets/Departamento_Peru` y la guarda en caché.
    """
    cache_root = cache_dir or default_cache_dir()
    cache_file = cache_root / "peru_departamentos_asset.geojson"

    selected_depts = [d.strip() for d in (departments or []) if d.strip()]
    target_normalized = {_normalize_text(d) for d in selected_depts}

    features_data: Optional[List[Dict[str, Any]]] = None
    if cache_file.exists() and not force_refresh:
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and isinstance(cached.get("features"), list):
                features_data = cached["features"]
        except Exception:
            features_data = None

    if features_data is None and ee_module is not None:
        try:
            fc = ee_module.FeatureCollection(PERU_DEPARTMENTS_ASSET)
            fc_info = fc.map(lambda f: f.simplify(maxError=100)).getInfo()
            if isinstance(fc_info, dict) and isinstance(fc_info.get("features"), list):
                features_data = fc_info["features"]
                cache_root.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(
                    json.dumps(fc_info, ensure_ascii=False),
                    encoding="utf-8",
                )
        except Exception:
            features_data = None

    if features_data:
        geoms = []
        for feat in features_data:
            props = feat.get("properties") or {}
            if not _feature_matches_departments(props, target_normalized):
                continue
            geom = _qgs_geometry_from_geojson(feat.get("geometry") or {})
            if geom is not None and not geom.isEmpty():
                geoms.append(geom)

        if geoms:
            union_geom = QgsGeometry.unaryUnion(geoms)
            label = (
                f"Perú ({', '.join(selected_depts)}) — {PERU_DEPARTMENTS_ASSET}"
                if selected_depts
                else f"Perú (límite nacional — {PERU_DEPARTMENTS_ASSET})"
            )
            return union_geom, label

    if selected_depts:
        raise RuntimeError(
            f"No se pudieron cargar los departamentos ({', '.join(selected_depts)}) desde "
            f"'{PERU_DEPARTMENTS_ASSET}'. Conecta una cuenta GEE con acceso al asset "
            "para descargarlo a caché local o selecciona una capa vectorial en QGIS."
        )

    from qgis.core import QgsPointXY

    fallback_poly = QgsGeometry.fromPolygonXY(
        [[QgsPointXY(x, y) for x, y in _PERU_FALLBACK_COORDS]]
    )
    return fallback_poly, "Perú (polígono de referencia aproximado offline)"


def build_study_area_from_qgis_layer(
    layer: QgsVectorLayer,
    selected_only: bool = False,
) -> QgsGeometry:
    """Extrae y unifica la geometría poligonal de una capa de QGIS en EPSG:4326."""
    if layer is None or not layer.isValid():
        raise ValueError("La capa vectorial seleccionada no es válida.")

    source_crs = layer.crs()
    transform_ctx = QgsProject.instance().transformContext()
    xform = (
        QgsCoordinateTransform(source_crs, CRS_4326, transform_ctx)
        if source_crs.isValid() and source_crs.authid() != "EPSG:4326"
        else None
    )

    iterator = layer.getSelectedFeatures() if selected_only else layer.getFeatures()
    geoms = []
    for feat in iterator:
        geom = feat.geometry()
        if geom is None or geom.isNull() or geom.isEmpty():
            continue
        if xform is not None:
            geom = QgsGeometry(geom)
            geom.transform(xform)
        geoms.append(geom)

    if not geoms:
        msg = (
            "No hay objetos poligonales seleccionados en la capa."
            if selected_only
            else "La capa vectorial no contiene geometrías poligonales válidas."
        )
        raise ValueError(msg)

    union_geom = QgsGeometry.unaryUnion(geoms)
    if union_geom is None or union_geom.isEmpty():
        raise ValueError("No se pudo construir la geometría unificada del área de estudio.")
    return union_geom


def _extract_polygonal_geometry(geom: QgsGeometry) -> Optional[QgsGeometry]:
    """Descarta líneas o puntos residuales tras recortar una celda de grilla."""
    if geom is None or geom.isNull() or geom.isEmpty():
        return None
    from qgis.core import Qgis

    if geom.type() == Qgis.GeometryType.Polygon:
        return geom

    parts = [
        p
        for p in geom.asGeometryCollection()
        if p is not None and not p.isEmpty() and p.type() == Qgis.GeometryType.Polygon
    ]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else QgsGeometry.collectGeometry(parts)


def generate_tiles(
    study_geom_4326: QgsGeometry,
    tile_size_deg: float = 0.5,
) -> List[TileSpec]:
    """Genera una grilla regular en grados recortada al área de estudio."""
    if study_geom_4326 is None or study_geom_4326.isEmpty():
        raise ValueError("El área de estudio está vacía.")
    if tile_size_deg <= 0:
        raise ValueError("El tamaño de tesela debe ser mayor a cero.")

    bbox = study_geom_4326.boundingBox()
    xmin, ymin = bbox.xMinimum(), bbox.yMinimum()
    xmax, ymax = bbox.xMaximum(), bbox.yMaximum()

    n_cols = max(1, math.ceil((xmax - xmin) / tile_size_deg))
    n_rows = max(1, math.ceil((ymax - ymin) / tile_size_deg))

    da = QgsDistanceArea()
    da.setSourceCrs(CRS_4326, QgsProject.instance().transformContext())
    da.setEllipsoid("WGS84")

    tiles: List[TileSpec] = []
    counter = 0

    for row in range(n_rows):
        y1 = ymax - row * tile_size_deg
        y0 = max(ymin, y1 - tile_size_deg)
        for col in range(n_cols):
            x0 = xmin + col * tile_size_deg
            x1 = min(xmax, x0 + tile_size_deg)
            cell_geom = QgsGeometry.fromRect(QgsRectangle(x0, y0, x1, y1))
            if not study_geom_4326.intersects(cell_geom):
                continue

            clipped = _extract_polygonal_geometry(study_geom_4326.intersection(cell_geom))
            if clipped is None or clipped.isEmpty():
                continue

            area_m2 = da.measureArea(clipped)
            area_km2 = area_m2 / 1_000_000.0
            if area_km2 < 0.01:
                continue

            counter += 1
            tile_id = f"T{counter:04d}_R{row + 1:02d}C{col + 1:02d}"
            c_bbox = clipped.boundingBox()
            tiles.append(
                TileSpec(
                    tile_id=tile_id,
                    row=row + 1,
                    col=col + 1,
                    xmin=c_bbox.xMinimum(),
                    ymin=c_bbox.yMinimum(),
                    xmax=c_bbox.xMaximum(),
                    ymax=c_bbox.yMaximum(),
                    area_km2=round(area_km2, 3),
                    geojson=json.loads(clipped.asJson()),
                )
            )

    return tiles


def create_grid_preview_layer(
    tiles: Sequence[TileSpec],
    layer_name: str = "Grilla_Teselas_GEE",
) -> QgsVectorLayer:
    """Crea una capa temporal en QGIS con la grilla de teselas para vista previa."""
    for existing in list(QgsProject.instance().mapLayersByName(layer_name)):
        QgsProject.instance().removeMapLayer(existing.id())

    layer = QgsVectorLayer("MultiPolygon?crs=EPSG:4326", layer_name, "memory")
    pr = layer.dataProvider()
    pr.addAttributes(
        [
            QgsField("tile_id", QMETATYPE_STRING),
            QgsField("row", QMETATYPE_INT),
            QgsField("col", QMETATYPE_INT),
            QgsField("area_km2", QMETATYPE_DOUBLE),
            QgsField("estado", QMETATYPE_STRING),
        ]
    )
    layer.updateFields()

    feats = []
    for tile in tiles:
        geom = _qgs_geometry_from_geojson(tile.geojson)
        if geom is None or geom.isEmpty():
            continue
        feat = QgsFeature(layer.fields())
        feat.setGeometry(geom)
        feat.setAttributes([tile.tile_id, tile.row, tile.col, tile.area_km2, "PENDIENTE"])
        feats.append(feat)

    pr.addFeatures(feats)
    layer.updateExtents()

    symbol = QgsFillSymbol.createSimple(
        {
            "color": "46,125,50,35",
            "outline_color": "#1B5E20",
            "outline_width": "0.5",
        }
    )
    if layer.renderer() is not None:
        layer.renderer().setSymbol(symbol)

    QgsProject.instance().addMapLayer(layer)
    return layer


def estimate_order(
    tiles: Sequence[TileSpec],
    params: ExportJobParams,
) -> OrderEstimate:
    """Calcula estimación de teselas, píxeles, tamaño en disco y riesgo de cuota."""
    tile_count = len(tiles)
    total_area_km2 = sum(t.area_km2 for t in tiles)
    pixel_area_m2 = float(max(1, params.scale)) ** 2
    approx_pixels_per_band = int((total_area_km2 * 1_000_000.0) / pixel_area_m2)
    n_bands = max(1, len(params.bands))
    approx_total_band_pixels = approx_pixels_per_band * n_bands

    # Float32 = 4 bytes/píxel por banda; GeoTIFF DEFLATE suele comprimir ~45%
    approx_raw_mb = (approx_total_band_pixels * 4.0) / (1024.0 * 1024.0)
    approx_compressed_mb = approx_raw_mb * 0.45

    # Heurística orientativa de EECU-horas según volumen de píxeles y colección
    collection_factor = 1.4 if params.collection == COLLECTION_S2 else 0.9
    eecu_seconds = (approx_total_band_pixels / 1_000_000.0) * 0.12 * collection_factor
    estimated_eecu_hours = eecu_seconds / 3600.0

    quota_warning = (
        tile_count >= 50
        or approx_total_band_pixels >= 500_000_000
        or estimated_eecu_hours >= 10.0
    )

    warning_msg = ""
    if quota_warning:
        warning_msg = (
            "Aviso de cuota GEE: el volumen estimado de este pedido es elevado y podría "
            "acercarse o superar la cuota mensual del proyecto. Sugerencias: reducir el "
            "área de estudio, aumentar la escala (resolución en m), acortar el rango de "
            "fechas, ampliar el nivel de cuota del proyecto o usar un proyecto comercial."
        )

    return OrderEstimate(
        tile_count=tile_count,
        total_area_km2=round(total_area_km2, 2),
        approx_pixels_per_band=approx_pixels_per_band,
        approx_total_band_pixels=approx_total_band_pixels,
        approx_raw_mb=round(approx_raw_mb, 1),
        approx_compressed_mb=round(approx_compressed_mb, 1),
        estimated_eecu_hours=round(estimated_eecu_hours, 2),
        quota_warning=quota_warning,
        quota_warning_message=warning_msg,
    )


def _ee_geometry_from_geojson(ee_module: Any, geojson: Dict[str, Any]) -> Any:
    gtype = geojson.get("type")
    coords = geojson.get("coordinates")
    if gtype == "Polygon":
        return ee_module.Geometry.Polygon(coords=coords, proj="EPSG:4326", geodesic=False)
    if gtype == "MultiPolygon":
        return ee_module.Geometry.MultiPolygon(coords=coords, proj="EPSG:4326", geodesic=False)
    return ee_module.Geometry(geojson)


def _mask_and_prepare_s2(img: Any, apply_mask: bool) -> Any:
    if apply_mask:
        qa = img.select("QA60")
        cloud_bit = 1 << 10
        cirrus_bit = 1 << 11
        qa_mask = qa.bitwiseAnd(cloud_bit).eq(0).And(qa.bitwiseAnd(cirrus_bit).eq(0))
        scl = img.select("SCL")
        scl_mask = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
        img = img.updateMask(qa_mask.And(scl_mask))

    optical = img.select(["B2", "B3", "B4", "B8", "B11", "B12"]).multiply(0.0001)
    return optical.rename(["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2"])


def _mask_and_prepare_landsat(img: Any, apply_mask: bool) -> Any:
    if apply_mask:
        qa = img.select("QA_PIXEL")
        dilated = 1 << 1
        cloud = 1 << 3
        shadow = 1 << 4
        mask = (
            qa.bitwiseAnd(dilated)
            .eq(0)
            .And(qa.bitwiseAnd(cloud).eq(0))
            .And(qa.bitwiseAnd(shadow).eq(0))
        )
        img = img.updateMask(mask)

    optical = (
        img.select(["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "SR_B7"])
        .multiply(0.0000275)
        .add(-0.2)
    )
    return optical.rename(["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2"])


def _add_spectral_indices(img: Any) -> Any:
    ndvi = img.normalizedDifference(["NIR", "Red"]).rename("NDVI")
    ndwi = img.normalizedDifference(["Green", "NIR"]).rename("NDWI")
    nbr = img.normalizedDifference(["NIR", "SWIR2"]).rename("NBR")
    ndmi = img.normalizedDifference(["NIR", "SWIR1"]).rename("NDMI")
    evi = img.expression(
        "2.5 * ((NIR - RED) / (NIR + 6 * RED - 7.5 * BLUE + 1))",
        {
            "NIR": img.select("NIR"),
            "RED": img.select("Red"),
            "BLUE": img.select("Blue"),
        },
    ).rename("EVI")
    return img.addBands([ndvi, ndwi, evi, nbr, ndmi])


def build_composite_for_tile(
    ee_module: Any,
    params: ExportJobParams,
    tile_geom_ee: Any,
) -> Any:
    """Construye el compuesto espectral/índices recortado a una tesela."""
    if params.collection == COLLECTION_S2:
        col = (
            ee_module.ImageCollection(COLLECTION_S2)
            .filterBounds(tile_geom_ee)
            .filterDate(params.start_date, params.end_date)
            .filter(
                ee_module.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", params.cloud_threshold)
            )
            .map(lambda img: _mask_and_prepare_s2(img, params.apply_cloud_mask))
        )
    elif params.collection == COLLECTION_L89:
        l8 = ee_module.ImageCollection("LANDSAT/LC08/C02/T1_L2")
        l9 = ee_module.ImageCollection("LANDSAT/LC09/C02/T1_L2")
        col = (
            l8.merge(l9)
            .filterBounds(tile_geom_ee)
            .filterDate(params.start_date, params.end_date)
            .filter(ee_module.Filter.lte("CLOUD_COVER", params.cloud_threshold))
            .map(lambda img: _mask_and_prepare_landsat(img, params.apply_cloud_mask))
        )
    else:
        raise ValueError(f"Colección no soportada: {params.collection}")

    if params.reducer == "mean":
        composite = col.mean()
    elif params.reducer == "mosaic":
        composite = col.mosaic()
    else:
        composite = col.median()

    with_indices = _add_spectral_indices(composite)
    selected = with_indices.select(params.bands)
    return selected.clip(tile_geom_ee).toFloat()


def submit_tile_export(
    ee_module: Any,
    tile: TileSpec,
    params: ExportJobParams,
) -> str:
    """Envía la tarea de exportación de una tesela a Drive, GCS o Asset y retorna `task.id`."""
    tile_geom = _ee_geometry_from_geojson(ee_module, tile.geojson)
    image = build_composite_for_tile(ee_module, params, tile_geom)
    export_name = f"{params.file_prefix}_{tile.tile_id}"

    common = {
        "image": image,
        "description": export_name[:100],
        "region": tile_geom.bounds(),
        "scale": int(params.scale),
        "crs": params.crs,
        "maxPixels": int(1e13),
    }

    dest = params.destination.lower()
    if dest == "drive":
        folder = params.destination_target.strip() or "GeoAmbiental_Teselas"
        task = ee_module.batch.Export.image.toDrive(
            folder=folder,
            fileNamePrefix=export_name,
            fileFormat="GeoTIFF",
            **common,
        )
    elif dest == "gcs":
        bucket = params.destination_target.strip()
        if not bucket:
            raise ValueError("Debe indicar el nombre del Bucket GCS.")
        task = ee_module.batch.Export.image.toCloudStorage(
            bucket=bucket,
            fileNamePrefix=export_name,
            fileFormat="GeoTIFF",
            **common,
        )
    elif dest == "asset":
        asset_root = params.destination_target.strip().rstrip("/")
        if not asset_root:
            raise ValueError("Debe indicar la ruta base del Asset de Earth Engine.")
        task = ee_module.batch.Export.image.toAsset(
            assetId=f"{asset_root}/{export_name}",
            **common,
        )
    else:
        raise ValueError(f"Destino de exportación no soportado: {params.destination}")

    task.start()
    return str(task.id)
