# -*- coding: utf-8 -*-
"""Pruebas unitarias para el algoritmo Precipitación anual acumulada (CHIRPS) y AOI."""

import os
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

from qgis.core import (
    QgsApplication,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingFeedback,
    QgsRasterLayer,
    QgsRectangle,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtWidgets import QMainWindow, QMenu, QToolBar

PROJECT_PARENT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if PROJECT_PARENT not in sys.path:
    sys.path.insert(0, PROJECT_PARENT)

import GeoAmbiental  # noqa: E402
from GeoAmbiental.processing.algorithms.chirps_annual_precipitation import (  # noqa: E402
    AnnualCHIRPSPrecipitationAlgorithm,
    PrecipitationPostProcessor,
)
from GeoAmbiental.processing.provider import GeoAmbientalProvider  # noqa: E402
from GeoAmbiental.utils.aoi_builder import build_aoi, to_ee_geometry  # noqa: E402


class _FakeEEImage:
    """Stub ligero de ee.Image para validar llamadas y escala 5566 m."""

    def __init__(self, calls):
        self.calls = calls

    def sum(self):
        self.calls.append(("sum",))
        return self

    def clip(self, region):
        self.calls.append(("clip", region))
        return self

    def toFloat(self):
        self.calls.append(("toFloat",))
        return self

    def reduceRegion(self, **kwargs):
        self.calls.append(("reduceRegion", kwargs))
        return types.SimpleNamespace(
            getInfo=lambda: {
                "precipitation_min": 850.0,
                "precipitation_max": 2450.0,
                "precipitation_mean": 1868.58,
                "precipitation_stdDev": 310.2,
            }
        )

    def getDownloadURL(self, params):
        self.calls.append(("getDownloadURL", params))
        return "https://earthengine.example.com/chirps.tif"


class _FakeEECollection:
    """Stub ligero de ee.ImageCollection para validar filtro temporal y banda."""

    def __init__(self, calls, count=365):
        self.calls = calls
        self.count = count
        self.img = _FakeEEImage(calls)

    def filterDate(self, start, end):
        self.calls.append(("filterDate", start, end))
        return self

    def filterBounds(self, geom):
        self.calls.append(("filterBounds", geom))
        return self

    def select(self, band):
        self.calls.append(("select", band))
        return self

    def size(self):
        return types.SimpleNamespace(getInfo=lambda: self.count)

    def sum(self):
        return self.img.sum()


def _make_fake_ee(calls, count=365):
    fake_task = MagicMock()

    def _geom(gtype, **kw):
        obj = {"type": gtype, **kw}
        return types.SimpleNamespace(
            type=gtype,
            data=obj,
            bounds=lambda: obj,
            __getitem__=lambda self, k: obj[k],
        )

    return types.SimpleNamespace(
        data=types.SimpleNamespace(_credentials=object()),
        ImageCollection=lambda cid: (calls.append(("ImageCollection", cid)) or _FakeEECollection(calls, count=count)),
        Geometry=types.SimpleNamespace(
            Polygon=lambda **kw: _geom("Polygon", **kw),
            MultiPolygon=lambda **kw: _geom("MultiPolygon", **kw),
            Rectangle=lambda coords: types.SimpleNamespace(bounds=lambda: {"rect": coords}),
        ),
        Reducer=types.SimpleNamespace(
            min=lambda: types.SimpleNamespace(
                combine=lambda **kw: types.SimpleNamespace(
                    combine=lambda **kw2: types.SimpleNamespace(
                        combine=lambda **kw3: "COMBINED_REDUCER"
                    )
                )
            )
        ),
        batch=types.SimpleNamespace(
            Export=types.SimpleNamespace(
                image=types.SimpleNamespace(
                    toDrive=lambda **kw: (calls.append(("toDrive", kw)) or fake_task),
                    toCloudStorage=lambda **kw: (calls.append(("toCloudStorage", kw)) or fake_task),
                )
            )
        ),
    )


class TestCHIRPSAnnualPrecipitation(unittest.TestCase):
    """Pruebas del algoritmo CHIRPS y utilidades AOI / exportación."""

    @classmethod
    def setUpClass(cls):
        cls.qgs = QgsApplication([], True)
        cls.qgs.initQgis()
        cls.provider = GeoAmbientalProvider()
        QgsApplication.processingRegistry().addProvider(cls.provider)

    @classmethod
    def tearDownClass(cls):
        QgsApplication.processingRegistry().removeProvider(cls.provider)
        cls.qgs.exitQgis()

    def _create_polygon_layer(self, crs="EPSG:32718"):
        layer = QgsVectorLayer(f"Polygon?crs={crs}", "cuenca", "memory")
        pr = layer.dataProvider()
        feat = QgsFeature()
        if crs == "EPSG:4326":
            ring = [
                QgsPointXY(-65.0, -15.0),
                QgsPointXY(-64.5, -15.0),
                QgsPointXY(-64.5, -14.5),
                QgsPointXY(-65.0, -14.5),
                QgsPointXY(-65.0, -15.0),
            ]
        else:
            ring = [
                QgsPointXY(500000.0, 8600000.0),
                QgsPointXY(520000.0, 8600000.0),
                QgsPointXY(520000.0, 8620000.0),
                QgsPointXY(500000.0, 8620000.0),
                QgsPointXY(500000.0, 8600000.0),
            ]
        feat.setGeometry(QgsGeometry.fromPolygonXY([ring]))
        pr.addFeatures([feat])
        layer.updateExtents()
        return layer

    def test_parse_year_validation(self):
        self.assertEqual(AnnualCHIRPSPrecipitationAlgorithm.parse_year("2025"), 2025)
        self.assertEqual(AnnualCHIRPSPrecipitationAlgorithm.parse_year(" 1981 "), 1981)
        self.assertEqual(AnnualCHIRPSPrecipitationAlgorithm.parse_year("2026"), 2026)

        for invalid in ["", "   ", "1980", "2027", "abc", "2025.5"]:
            with self.assertRaises(QgsProcessingException):
                AnnualCHIRPSPrecipitationAlgorithm.parse_year(invalid)

    def test_short_help_contains_official_source_and_summary(self):
        alg = AnnualCHIRPSPrecipitationAlgorithm()
        help_text = alg.shortHelpString()
        self.assertIn("UCSB-CHG/CHIRPS/DAILY", help_text)
        self.assertIn("5566 m", help_text)
        self.assertIn("Funk, C.", help_text)
        self.assertIn("10.1038/sdata.2015.66", help_text)
        self.assertIn("https://developers.google.com/earth-engine/datasets/catalog/UCSB-CHG_CHIRPS_DAILY", help_text)

    def test_build_aoi_from_polygon_and_extent(self):
        alg = QgsApplication.processingRegistry().algorithmById(
            "geoambiental:chirpsannualprecipitation"
        )
        self.assertIsNotNone(alg)
        context = QgsProcessingContext()
        feedback = QgsProcessingFeedback()

        # Modo 1: Polígono UTM -> reproyectado a EPSG:4326
        poly_layer = self._create_polygon_layer(crs="EPSG:32718")
        aoi_poly = build_aoi(alg, {"INPUT_LAYER": poly_layer}, context, feedback)
        self.assertTrue(aoi_poly.is_from_layer)
        xmin, ymin, xmax, ymax = aoi_poly.bbox_degrees()
        self.assertTrue(-85.0 < xmin < xmax < -65.0)
        self.assertTrue(-20.0 < ymin < ymax < 0.0)

        # Modo 2: Recuadro de canvas
        extent_str = "-65.0,-64.0,-15.0,-14.0 [EPSG:4326]"
        aoi_ext = build_aoi(alg, {"INPUT_EXTENT": extent_str}, context, feedback)
        self.assertFalse(aoi_ext.is_from_layer)
        self.assertEqual(aoi_ext.bbox_degrees(), (-65.0, -15.0, -64.0, -14.0))

        # Sin ninguno -> QgsProcessingException
        with self.assertRaises(QgsProcessingException):
            build_aoi(alg, {}, context, feedback)

    def test_to_ee_geometry_handles_geometry_collection(self):
        calls = []
        fake_ee = _make_fake_ee(calls)
        poly = QgsGeometry.fromRect(QgsRectangle(-65.0, -15.0, -64.0, -14.0))
        gc_dict = {
            "type": "GeometryCollection",
            "geometries": [
                {"type": "Point", "coordinates": [-64.5, -14.5]},
                {"type": "Polygon", "coordinates": [[[-65, -15], [-64, -15], [-64, -14], [-65, -14], [-65, -15]]]},
            ],
        }
        res = to_ee_geometry(poly, fake_ee, geo_dict=gc_dict)
        self.assertEqual(res.type, "MultiPolygon")

    def test_algorithm_local_export_uses_5566m_and_2025_dates(self):
        calls = []
        fake_ee = _make_fake_ee(calls, count=365)

        fake_resp = MagicMock()
        fake_resp.content = b"II*\x00" + b"\x00" * 200
        fake_resp.raise_for_status = MagicMock()
        fake_requests = types.SimpleNamespace(get=MagicMock(return_value=fake_resp))

        alg = QgsApplication.processingRegistry().algorithmById(
            "geoambiental:chirpsannualprecipitation"
        )
        context = QgsProcessingContext()
        feedback = QgsProcessingFeedback()
        poly_layer = self._create_polygon_layer(crs="EPSG:4326")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_tif = os.path.join(tmpdir, "chirps_2025.tif")
            with patch.dict(sys.modules, {"ee": fake_ee, "requests": fake_requests}):
                result, ok = alg.run(
                    {
                        "INPUT_LAYER": poly_layer,
                        "YEAR": "2025",
                        "CRS": "EPSG:4326",
                        "EXPORT_METHOD": 0,
                        "OUTPUT": out_tif,
                    },
                    context,
                    feedback,
                )

            self.assertTrue(ok)
            self.assertEqual(result["OUTPUT"], out_tif)
            self.assertTrue(os.path.exists(out_tif))

        call_names = [c[0] for c in calls]
        self.assertIn("ImageCollection", call_names)
        self.assertIn("filterDate", call_names)
        self.assertIn("getDownloadURL", call_names)

        ic_call = next(c for c in calls if c[0] == "ImageCollection")
        self.assertEqual(ic_call[1], "UCSB-CHG/CHIRPS/DAILY")

        fd_call = next(c for c in calls if c[0] == "filterDate")
        self.assertEqual((fd_call[1], fd_call[2]), ("2025-01-01", "2026-01-01"))

        dl_call = next(c for c in calls if c[0] == "getDownloadURL")
        self.assertEqual(dl_call[1]["scale"], 5566)

    def test_algorithm_drive_export_from_canvas_extent_uses_5566m(self):
        calls = []
        fake_ee = _make_fake_ee(calls, count=365)

        alg = QgsApplication.processingRegistry().algorithmById(
            "geoambiental:chirpsannualprecipitation"
        )
        context = QgsProcessingContext()
        feedback = QgsProcessingFeedback()

        with patch.dict(sys.modules, {"ee": fake_ee}):
            result, ok = alg.run(
                {
                    "INPUT_EXTENT": "-65.0,-64.0,-15.0,-14.0 [EPSG:4326]",
                    "YEAR": "1981",
                    "CRS": "EPSG:32718",
                    "EXPORT_METHOD": 1,
                    "DRIVE_FOLDER": "Monitoreo_CHIRPS",
                },
                context,
                feedback,
            )

        self.assertTrue(ok)
        self.assertEqual(result, {})
        drive_call = next(c for c in calls if c[0] == "toDrive")
        self.assertEqual(drive_call[1]["scale"], 5566)
        self.assertEqual(drive_call[1]["crs"], "EPSG:32718")
        self.assertEqual(drive_call[1]["folder"], "Monitoreo_CHIRPS")

    def test_post_processor_applies_pseudocolor_renderer(self):
        from osgeo import gdal, osr

        gdal.UseExceptions()
        with tempfile.TemporaryDirectory() as tmpdir:
            tif_path = os.path.join(tmpdir, "test_precip.tif")
            driver = gdal.GetDriverByName("GTiff")
            ds = driver.Create(tif_path, 2, 2, 1, gdal.GDT_Float32)
            ds.SetGeoTransform([-65.0, 0.05, 0.0, -14.0, 0.0, -0.05])
            srs = osr.SpatialReference()
            srs.ImportFromEPSG(4326)
            ds.SetProjection(srs.ExportToWkt())
            band = ds.GetRasterBand(1)
            band.SetNoDataValue(-9999.0)
            band.Fill(1200.0)
            ds.FlushCache()
            ds = None

            rlayer = QgsRasterLayer(tif_path, "test_precip")
            self.assertTrue(rlayer.isValid())

            pp = PrecipitationPostProcessor.create(2025)
            pp.postProcessLayer(rlayer, QgsProcessingContext(), QgsProcessingFeedback())
            self.assertIsInstance(rlayer.renderer(), QgsSingleBandPseudoColorRenderer)
            del rlayer

    def test_plugin_registers_chirps_action(self):
        QgsApplication.processingRegistry().removeProvider(self.provider)
        try:
            win = QMainWindow()
            plugin_menu = QMenu("Complementos", win)
            iface = MagicMock()
            iface.mainWindow.return_value = win
            iface.pluginMenu.return_value = plugin_menu
            iface.addToolBar.side_effect = lambda title: QToolBar(title, win)

            plugin = GeoAmbiental.classFactory(iface)
            with patch("GeoAmbiental.geo_ambiental_plugin.background_gee_initialize"):
                plugin.initGui()

            self.assertIsNotNone(
                QgsApplication.processingRegistry().algorithmById(
                    "geoambiental:chirpsannualprecipitation"
                )
            )
            menu_titles = [a.text() for a in plugin.main_menu.actions() if not a.isSeparator()]
            self.assertIn("Clima y Precipitación (GEE)", menu_titles)
            plugin.unload()
        finally:
            self.__class__.provider = GeoAmbientalProvider()
            QgsApplication.processingRegistry().addProvider(self.__class__.provider)


if __name__ == "__main__":
    unittest.main(verbosity=2)
