# -*- coding: utf-8 -*-
"""Descarga local y exportación a la nube de rasters desde Google Earth Engine."""

import math
import os
import shutil
import tempfile
import zipfile
from enum import IntEnum

from qgis.core import QgsMessageLog, QgsProcessingException

from .qt_compat import QGIS_WARNING

EXPORT_METHOD_LABELS = [
    "Descarga directa local (GeoTIFF)",
    "Google Drive",
    "Google Cloud Storage (GCS)",
]

SINGLE_DOWNLOAD_THRESHOLD = 4_000_000
DEFAULT_DRIVE_FOLDER = "GeoAmbiental_GEE"
DEFAULT_MAX_PIXELS = int(1e13)


class ExportMethod(IntEnum):
    """Métodos soportados para exportar rasters GEE."""

    LOCAL = 0
    DRIVE = 1
    GCS = 2


def compute_cell_size(scale_m):
    """Calcula el tamaño de celda en grados adecuado para descargar tiles sin exceder límites de GEE."""
    scale_m = max(1.0, float(scale_m))
    # ~1800 px por lado => ~3.2M px/tile
    deg = (1800.0 * scale_m) / 111_320.0
    return max(0.05, min(20.0, deg))


def build_grid(xmin, ymin, xmax, ymax, cell_deg):
    """Genera celdas rectangulares (x0, y0, x1, y1) cubriendo el bounding box."""
    x_steps = max(1, math.ceil((xmax - xmin) / cell_deg))
    y_steps = max(1, math.ceil((ymax - ymin) / cell_deg))
    cells = []
    for ix in range(x_steps):
        for iy in range(y_steps):
            x0 = xmin + ix * cell_deg
            x1 = min(xmin + (ix + 1) * cell_deg, xmax)
            y0 = ymin + iy * cell_deg
            y1 = min(ymin + (iy + 1) * cell_deg, ymax)
            cells.append((x0, y0, x1, y1))
    return cells


def _save_download_response(content, target_tif_path, work_dir):
    """Guarda el GeoTIFF recibido desde GEE (directo o empaquetado en ZIP)."""
    if not content or len(content) < 100:
        return False

    os.makedirs(os.path.dirname(os.path.abspath(target_tif_path)), exist_ok=True)

    if content[:2] == b"PK":
        zip_path = os.path.join(work_dir, "gee_dl.zip")
        try:
            with open(zip_path, "wb") as handle:
                handle.write(content)
            with zipfile.ZipFile(zip_path, "r") as zf:
                tif_names = [n for n in zf.namelist() if n.lower().endswith(".tif")]
                if not tif_names:
                    return False
                zf.extract(tif_names[0], work_dir)
            extracted = os.path.join(work_dir, tif_names[0])
            shutil.move(extracted, target_tif_path)
            return True
        finally:
            if os.path.exists(zip_path):
                try:
                    os.remove(zip_path)
                except OSError:
                    pass

    with open(target_tif_path, "wb") as handle:
        handle.write(content)
    return True


def _download_single(ee_image, region_ee, scale, crs, out_path, feedback):
    """Descarga un GeoTIFF completo mediante `getDownloadURL` en una sola petición."""
    import requests

    tmp_dir = tempfile.mkdtemp(prefix="geoambiental_dl_")
    try:
        region_param = region_ee.bounds() if hasattr(region_ee, "bounds") else region_ee
        url = ee_image.getDownloadURL(
            {
                "name": os.path.splitext(os.path.basename(out_path))[0],
                "crs": crs,
                "scale": scale,
                "region": region_param,
                "format": "GEO_TIFF",
            }
        )
        resp = requests.get(url, stream=True, timeout=300)
        resp.raise_for_status()
        if _save_download_response(resp.content, out_path, tmp_dir):
            return out_path
        return None
    except Exception as exc:
        if feedback is not None:
            feedback.pushInfo(
                f"Descarga directa no disponible ({type(exc).__name__}: {exc}). "
                "Intentando descarga por grilla..."
            )
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _download_by_grid(ee_image, region_ee, scale, crs, out_path, context, feedback):
    """Descarga por cuadrícula adaptativa y mosaico final con `gdal:merge`."""
    import ee
    import processing as qgis_processing
    import requests

    coords = region_ee.bounds().coordinates().getInfo()[0]
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    xmin, xmax = min(lons), max(lons)
    ymin, ymax = min(lats), max(lats)

    cell_deg = compute_cell_size(scale)
    cells = build_grid(xmin, ymin, xmax, ymax, cell_deg)
    tmp_dir = tempfile.mkdtemp(prefix="geoambiental_grid_")
    tile_paths = []

    try:
        if feedback is not None:
            feedback.pushInfo(
                f"Descarga por grilla: {len(cells)} celda(s) de {cell_deg:.2f}° a {scale} m."
            )

        for idx, (x0, y0, x1, y1) in enumerate(cells):
            if feedback is not None and feedback.isCanceled():
                return None

            cell_geom = ee.Geometry.Rectangle([x0, y0, x1, y1]).bounds()
            tile_path = os.path.join(tmp_dir, f"tile_{idx}.tif")
            downloaded = False
            for _attempt in range(2):
                try:
                    url = ee_image.getDownloadURL(
                        {
                            "scale": scale,
                            "crs": crs,
                            "region": cell_geom,
                            "format": "GEO_TIFF",
                        }
                    )
                    resp = requests.get(url, stream=True, timeout=300)
                    resp.raise_for_status()
                    if _save_download_response(resp.content, tile_path, tmp_dir):
                        downloaded = True
                        break
                except Exception as exc:
                    if feedback is not None:
                        feedback.pushInfo(f"Reintentando tesela {idx} tras error: {exc}")
                    else:
                        QgsMessageLog.logMessage(
                            f"Error descargando tesela {idx}: {exc}",
                            "GeoAmbiental",
                            QGIS_WARNING,
                        )
            if downloaded:
                tile_paths.append(tile_path)

            if feedback is not None:
                feedback.setProgress(35 + int(50 * (idx + 1) / len(cells)))

        if not tile_paths:
            return None

        if len(tile_paths) == 1:
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            shutil.move(tile_paths[0], out_path)
            return out_path

        qgis_processing.run(
            "gdal:merge",
            {
                "INPUT": tile_paths,
                "OUTPUT": out_path,
                "PCT": False,
                "SEPARATE": False,
            },
            context=context,
            feedback=feedback,
        )
        return out_path if os.path.exists(out_path) else None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def export_to_cloud(
    method,
    image,
    description,
    region,
    scale,
    crs,
    drive_folder=DEFAULT_DRIVE_FOLDER,
    gcs_bucket=None,
    feedback=None,
):
    """Inicia una tarea de exportación asíncrona hacia Google Drive o GCS."""
    import ee

    method = ExportMethod(method)
    common = {
        "image": image,
        "description": description,
        "region": region.bounds() if hasattr(region, "bounds") else region,
        "scale": scale,
        "crs": crs,
        "maxPixels": DEFAULT_MAX_PIXELS,
        "fileFormat": "GeoTIFF",
    }

    if method == ExportMethod.DRIVE:
        folder = drive_folder or DEFAULT_DRIVE_FOLDER
        task = ee.batch.Export.image.toDrive(folder=folder, **common)
        task.start()
        if feedback is not None:
            feedback.pushInfo(
                f"Tarea iniciada en Google Drive (carpeta '{folder}', "
                f"archivo '{description}.tif', resolución {scale} m)."
            )
    elif method == ExportMethod.GCS:
        if not gcs_bucket:
            raise QgsProcessingException(
                "Debe indicar el nombre del Bucket GCS para exportar a Google Cloud Storage."
            )
        task = ee.batch.Export.image.toCloudStorage(bucket=gcs_bucket, **common)
        task.start()
        if feedback is not None:
            feedback.pushInfo(
                f"Tarea iniciada en GCS (bucket '{gcs_bucket}', "
                f"archivo '{description}.tif', resolución {scale} m)."
            )
    else:
        raise QgsProcessingException(f"Método de exportación no válido: {method}")

    if feedback is not None:
        feedback.pushInfo(
            "Puedes seguir el estado de la tarea en: https://code.earthengine.google.com/tasks"
        )
    return task


def download_or_export_raster(
    method,
    image,
    region_ee,
    scale,
    crs,
    out_path,
    description,
    feedback,
    context,
    estimated_pixels=None,
    drive_folder=DEFAULT_DRIVE_FOLDER,
    gcs_bucket=None,
):
    """Exporta un raster GEE localmente (GeoTIFF) o a Drive/GCS a la escala exacta indicada."""
    method = ExportMethod(method)
    if method != ExportMethod.LOCAL:
        export_to_cloud(
            method=method,
            image=image,
            description=description,
            region=region_ee,
            scale=scale,
            crs=crs,
            drive_folder=drive_folder,
            gcs_bucket=gcs_bucket,
            feedback=feedback,
        )
        return None

    if not out_path:
        raise QgsProcessingException(
            "Debe especificar un archivo GeoTIFF de salida para la descarga local."
        )

    if estimated_pixels is None or estimated_pixels < SINGLE_DOWNLOAD_THRESHOLD:
        if feedback is not None:
            feedback.pushInfo(f"Descargando GeoTIFF desde GEE a resolución {scale} m...")
        result = _download_single(image, region_ee, scale, crs, out_path, feedback)
        if result is not None:
            return result

    result = _download_by_grid(image, region_ee, scale, crs, out_path, context, feedback)
    if result is not None:
        return result

    raise QgsProcessingException(
        "No se pudo descargar la imagen localmente desde Google Earth Engine. "
        "Si el área es muy extensa, selecciona 'Google Drive' o 'Google Cloud Storage (GCS)' en Método de exportación."
    )
