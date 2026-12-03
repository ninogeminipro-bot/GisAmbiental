# -*- coding: utf-8 -*-
"""Pruebas unitarias para el plugin GeoAmbiental y Buffer múltiple."""

import math
import os
import sys
import unittest

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsPointXY,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingFeedback,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMetaType

PROJECT_PARENT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_PARENT not in sys.path:
    sys.path.insert(0, PROJECT_PARENT)

from GeoAmbiental.processing.algorithms.multi_distance_buffer import (  # noqa: E402
    MultiDistanceBufferAlgorithm,
)
from GeoAmbiental.processing.provider import GeoAmbientalProvider  # noqa: E402


class TestMultiDistanceBuffer(unittest.TestCase):
    """Pruebas del proveedor y algoritmo Buffer múltiple."""

    @classmethod
    def setUpClass(cls):
        cls.qgs = QgsApplication([], False)
        cls.qgs.initQgis()
        cls.provider = GeoAmbientalProvider()
        QgsApplication.processingRegistry().addProvider(cls.provider)

    @classmethod
    def tearDownClass(cls):
        QgsApplication.processingRegistry().removeProvider(cls.provider)
        cls.qgs.exitQgis()

    def _create_point_layer(self, points, extra_fields=None, crs="EPSG:32718"):
        layer = QgsVectorLayer(f"Point?crs={crs}", "puntos_muestreo", "memory")
        pr = layer.dataProvider()
        fields = [QgsField("codigo", QMetaType.Type.QString)]
        if extra_fields:
            fields.extend(extra_fields)
        pr.addAttributes(fields)
        layer.updateFields()

        feats = []
        for idx, pt in enumerate(points):
            feat = QgsFeature(layer.fields())
            if pt is not None:
                feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*pt)))
            attrs = [f"P-{idx + 1}"]
            if extra_fields:
                attrs.extend([idx + 1 for _ in extra_fields])
            feat.setAttributes(attrs)
            feats.append(feat)
        pr.addFeatures(feats)
        layer.updateExtents()
        return layer

    def _run_alg(self, params):
        alg = QgsApplication.processingRegistry().algorithmById(
            "geoambiental:multidistancebuffer"
        )
        self.assertIsNotNone(alg)
        context = QgsProcessingContext()
        feedback = QgsProcessingFeedback()
        result, ok = alg.run(params, context, feedback)
        self.assertTrue(ok, "La ejecución del algoritmo falló")
        out_layer = context.takeResultLayer(result["OUTPUT"])
        if out_layer is None:
            out_layer = result["OUTPUT"]
        return out_layer

    def test_parse_distances_valid_and_invalid(self):
        distances, dup = MultiDistanceBufferAlgorithm.parse_distances("15, 25, 30, 40, 50")
        self.assertEqual(distances, [15.0, 25.0, 30.0, 40.0, 50.0])
        self.assertFalse(dup)

        distances2, dup2 = MultiDistanceBufferAlgorithm.parse_distances("50; 15; 25; 15")
        self.assertEqual(distances2, [15.0, 25.0, 50.0])
        self.assertTrue(dup2)

        for bad in ["", "   ", "15, abc", "15, -5", "0, 10"]:
            with self.assertRaises(QgsProcessingException):
                MultiDistanceBufferAlgorithm.parse_distances(bad)

    def test_concentric_no_dissolve(self):
        layer = self._create_point_layer([(500000.0, 8600000.0), (501000.0, 8600000.0)])
        out = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25, 30, 40, 50",
                "DISTANCE_UNIT": 0,
                "RING_TYPE": 0,
                "SEGMENTS": 16,
                "END_CAP_STYLE": 0,
                "JOIN_STYLE": 0,
                "MITER_LIMIT": 2.0,
                "DISSOLVE": False,
                "SEPARATE_DISJOINT": False,
                "OUTPUT": "memory:",
            }
        )

        self.assertEqual(out.featureCount(), 10)
        field_names = [f.name() for f in out.fields()]
        self.assertEqual(field_names, ["codigo", "ring_id", "distance", "ring_range"])

        p1_rings = [f for f in out.getFeatures() if f["codigo"] == "P-1"]
        self.assertEqual(len(p1_rings), 5)
        self.assertEqual([f["distance"] for f in p1_rings], [15.0, 25.0, 30.0, 40.0, 50.0])
        self.assertEqual(
            [f["ring_range"] for f in p1_rings],
            ["0 - 15", "15 - 25", "25 - 30", "30 - 40", "40 - 50"],
        )

        # La suma de áreas de los 5 anillos concéntricos debe igualar el área del círculo de radio 50
        total_area = sum(f.geometry().area() for f in p1_rings)
        expected_outer_area = math.pi * (50.0 ** 2)
        self.assertAlmostEqual(total_area, expected_outer_area, delta=expected_outer_area * 0.02)

    def test_concentric_with_dissolve_overlapping_points(self):
        # Dos puntos a 20m de distancia: sus buffers se traslapan desde 15m en adelante
        layer = self._create_point_layer([(500000.0, 8600000.0), (500020.0, 8600000.0)])
        out = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25, 30, 40, 50",
                "DISTANCE_UNIT": 0,
                "RING_TYPE": 0,
                "SEGMENTS": 16,
                "END_CAP_STYLE": 0,
                "JOIN_STYLE": 0,
                "MITER_LIMIT": 2.0,
                "DISSOLVE": True,
                "SEPARATE_DISJOINT": False,
                "OUTPUT": "memory:",
            }
        )

        self.assertEqual(out.featureCount(), 5)
        field_names = [f.name() for f in out.fields()]
        self.assertEqual(field_names, ["ring_id", "distance", "ring_range"])

        feats = list(out.getFeatures())
        # Verificar que los anillos disueltos no se traslapan entre sí
        for i in range(len(feats)):
            for j in range(i + 1, len(feats)):
                inter = feats[i].geometry().intersection(feats[j].geometry())
                self.assertAlmostEqual(inter.area(), 0.0, places=4)

    def test_cumulative_with_and_without_dissolve(self):
        layer = self._create_point_layer([(500000.0, 8600000.0), (500010.0, 8600000.0)])
        out_no_dissolve = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25",
                "DISTANCE_UNIT": 0,
                "RING_TYPE": 1,
                "SEGMENTS": 16,
                "DISSOLVE": False,
                "OUTPUT": "memory:",
            }
        )
        self.assertEqual(out_no_dissolve.featureCount(), 4)
        for feat in out_no_dissolve.getFeatures():
            expected_area = math.pi * (feat["distance"] ** 2)
            self.assertAlmostEqual(
                feat.geometry().area(), expected_area, delta=expected_area * 0.02
            )

        out_dissolve = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25",
                "DISTANCE_UNIT": 0,
                "RING_TYPE": 1,
                "SEGMENTS": 16,
                "DISSOLVE": True,
                "OUTPUT": "memory:",
            }
        )
        self.assertEqual(out_dissolve.featureCount(), 2)

    def test_separate_disjoint_and_unit_conversion(self):
        # Puntos separados 500 m
        layer = self._create_point_layer([(500000.0, 8600000.0), (500500.0, 8600000.0)])
        out = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "0.015, 0.025",
                "DISTANCE_UNIT": 2,  # Kilómetros -> 15 m, 25 m
                "RING_TYPE": 0,
                "SEGMENTS": 16,
                "DISSOLVE": True,
                "SEPARATE_DISJOINT": True,
                "OUTPUT": "memory:",
            }
        )
        # 2 anillos * 2 polígonos disjuntos = 4 entidades individuales
        self.assertEqual(out.featureCount(), 4)
        ring1_areas = [f.geometry().area() for f in out.getFeatures() if f["ring_id"] == 1]
        self.assertEqual(len(ring1_areas), 2)
        expected_15m = math.pi * (15.0 ** 2)
        self.assertAlmostEqual(ring1_areas[0], expected_15m, delta=expected_15m * 0.02)

    def test_field_collision_and_null_geometry(self):
        layer = self._create_point_layer(
            [(500000.0, 8600000.0), None],
            extra_fields=[QgsField("distance", QMetaType.Type.Double)],
        )
        out = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25",
                "DISSOLVE": False,
                "OUTPUT": "memory:",
            }
        )
        self.assertEqual(out.featureCount(), 2)
        field_names = [f.name() for f in out.fields()]
        self.assertIn("distance", field_names)
        self.assertIn("distance_1", field_names)

    def test_empty_layer(self):
        layer = self._create_point_layer([])
        out = self._run_alg(
            {
                "INPUT": layer,
                "DISTANCES": "15, 25, 30",
                "DISSOLVE": True,
                "OUTPUT": "memory:",
            }
        )
        self.assertEqual(out.featureCount(), 0)
        self.assertEqual(out.crs(), QgsCoordinateReferenceSystem("EPSG:32718"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
