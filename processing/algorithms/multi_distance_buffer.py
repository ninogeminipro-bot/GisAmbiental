# -*- coding: utf-8 -*-
"""Algoritmo de Buffer múltiple por lista de distancias para GeoAmbiental."""

import math
import os
import re

from qgis.core import (
    Qgis,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsUnitTypes,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QIcon

from ...utils.qt_compat import (
    QMETATYPE_DOUBLE,
    QMETATYPE_INT,
    QMETATYPE_STRING,
)


class MultiDistanceBufferAlgorithm(QgsProcessingAlgorithm):
    """Genera zonas de amortiguamiento múltiples según una lista de distancias."""

    INPUT = "INPUT"
    DISTANCES = "DISTANCES"
    DISTANCE_UNIT = "DISTANCE_UNIT"
    RING_TYPE = "RING_TYPE"
    SEGMENTS = "SEGMENTS"
    END_CAP_STYLE = "END_CAP_STYLE"
    JOIN_STYLE = "JOIN_STYLE"
    MITER_LIMIT = "MITER_LIMIT"
    DISSOLVE = "DISSOLVE"
    SEPARATE_DISJOINT = "SEPARATE_DISJOINT"
    OUTPUT = "OUTPUT"

    UNIT_OPTIONS = [
        "Unidades de la capa",
        "Metros",
        "Kilómetros",
        "Pies",
        "Millas",
    ]
    UNIT_MAP = [
        None,
        Qgis.DistanceUnit.Meters,
        Qgis.DistanceUnit.Kilometers,
        Qgis.DistanceUnit.Feet,
        Qgis.DistanceUnit.Miles,
    ]

    RING_TYPE_OPTIONS = [
        "Anillos concéntricos (sin traslape)",
        "Buffers acumulados (completos)",
    ]

    END_CAP_OPTIONS = ["Redondo", "Plano", "Cuadrado"]
    END_CAP_MAP = [
        Qgis.EndCapStyle.Round,
        Qgis.EndCapStyle.Flat,
        Qgis.EndCapStyle.Square,
    ]

    JOIN_OPTIONS = ["Redondo", "Inglete", "Bisel"]
    JOIN_MAP = [
        Qgis.JoinStyle.Round,
        Qgis.JoinStyle.Miter,
        Qgis.JoinStyle.Bevel,
    ]

    def tr(self, string):
        """Traduce cadenas usando el contexto de QGIS."""
        return QCoreApplication.translate("MultiDistanceBufferAlgorithm", string)

    def createInstance(self):
        """Devuelve una nueva instancia del algoritmo."""
        return MultiDistanceBufferAlgorithm()

    def name(self):
        """Nombre interno del algoritmo."""
        return "multidistancebuffer"

    def displayName(self):
        """Nombre visible en la interfaz de Processing."""
        return self.tr("Buffer múltiple (lista de distancias)")

    def group(self):
        """Grupo al que pertenece el algoritmo."""
        return self.tr("Análisis Espacial Ambiental")

    def groupId(self):
        """Identificador del grupo."""
        return "analisis_espacial"

    def icon(self):
        """Ícono del algoritmo."""
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "icons",
            "multi_buffer.svg",
        )
        return QIcon(icon_path)

    def shortHelpString(self):
        """Ayuda mostrada en el panel derecho del diálogo nativo de Processing."""
        return self.tr(
            "Genera múltiples polígonos de área de influencia (buffers) alrededor de los "
            "objetos de entrada usando una lista personalizada de distancias.\n\n"
            "Diseñado para monitoreo ambiental y forestal (fajas marginales, zonas de "
            "amortiguamiento, áreas de influencia en parcelas, concesiones o puntos de muestreo).\n\n"
            "• Lista de distancias: ingrese valores positivos separados por coma o punto y coma "
            "(ejemplo: 15, 25, 30, 40, 50).\n"
            "• Tipo de anillo:\n"
            "  - Anillos concéntricos (sin traslape): cada anillo representa únicamente la franja "
            "entre la distancia anterior y la actual.\n"
            "  - Buffers acumulados: cada buffer cubre desde el objeto de origen hasta la distancia indicada.\n"
            "• Disolver resultado: fusiona los buffers de todos los objetos por cada distancia.\n"
            "• Mantener resultados disjuntos separados (avanzado): divide los polígonos multiparte en partes individuales."
        )

    def initAlgorithm(self, config=None):
        """Define los parámetros siguiendo el diseño nativo de QGIS."""
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT,
                self.tr("Capa de entrada"),
                [QgsProcessing.SourceType.TypeVectorAnyGeometry],
            )
        )

        self.addParameter(
            QgsProcessingParameterString(
                self.DISTANCES,
                self.tr("Lista de distancias (separadas por coma)"),
                defaultValue="15, 25, 30, 40, 50",
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.DISTANCE_UNIT,
                self.tr("Unidades de distancia"),
                options=self.UNIT_OPTIONS,
                defaultValue=0,
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.RING_TYPE,
                self.tr("Tipo de resultado"),
                options=self.RING_TYPE_OPTIONS,
                defaultValue=0,
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.SEGMENTS,
                self.tr("Segmentos"),
                type=QgsProcessingParameterNumber.Type.Integer,
                defaultValue=5,
                minValue=1,
                maxValue=999999,
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.END_CAP_STYLE,
                self.tr("Estilo de terminación"),
                options=self.END_CAP_OPTIONS,
                defaultValue=0,
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.JOIN_STYLE,
                self.tr("Estilo de unión"),
                options=self.JOIN_OPTIONS,
                defaultValue=0,
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.MITER_LIMIT,
                self.tr("Límite de inglete"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=2.0,
                minValue=1.0,
                maxValue=999999.0,
            )
        )

        self.addParameter(
            QgsProcessingParameterBoolean(
                self.DISSOLVE,
                self.tr("Disolver resultado"),
                defaultValue=False,
            )
        )

        separate_param = QgsProcessingParameterBoolean(
            self.SEPARATE_DISJOINT,
            self.tr("Mantener resultados disjuntos separados"),
            defaultValue=False,
        )
        separate_param.setFlags(
            separate_param.flags() | QgsProcessingParameterDefinition.Flag.FlagAdvanced
        )
        self.addParameter(separate_param)

        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT,
                self.tr("Buffer múltiple"),
                QgsProcessing.SourceType.TypeVectorPolygon,
            )
        )

    @staticmethod
    def parse_distances(distances_text):
        """Valida, ordena y depura la lista de distancias ingresada por el usuario."""
        if not distances_text or not distances_text.strip():
            raise QgsProcessingException(
                "Debe ingresar al menos una distancia válida (ejemplo: 15, 25, 30, 40, 50)."
            )

        tokens = [t.strip() for t in re.split(r"[,;]+", distances_text) if t.strip()]
        if not tokens:
            raise QgsProcessingException(
                "La lista de distancias está vacía. Ingrese valores separados por coma."
            )

        parsed = []
        for token in tokens:
            try:
                value = float(token)
            except ValueError as exc:
                raise QgsProcessingException(
                    f"Valor de distancia no numérico: '{token}'. Use punto decimal y comas para separar."
                ) from exc

            if not math.isfinite(value) or value <= 0.0:
                raise QgsProcessingException(
                    f"Todas las distancias deben ser mayores a cero. Valor inválido: '{token}'."
                )
            parsed.append(value)

        unique_sorted = sorted(set(parsed))
        had_duplicates = len(unique_sorted) != len(parsed)
        return unique_sorted, had_duplicates

    @staticmethod
    def _format_distance(value):
        """Formatea un número flotante eliminando ceros decimales innecesarios."""
        if float(value).is_integer():
            return str(int(round(value)))
        return f"{value:g}"

    @staticmethod
    def _unique_field_name(existing_names, base_name):
        """Genera un nombre de campo único evitando colisiones con la capa de entrada."""
        lower_existing = {name.lower() for name in existing_names}
        if base_name.lower() not in lower_existing:
            existing_names.add(base_name)
            return base_name

        idx = 1
        while f"{base_name}_{idx}".lower() in lower_existing:
            idx += 1
        candidate = f"{base_name}_{idx}"
        existing_names.add(candidate)
        return candidate

    @classmethod
    def _build_output_fields(cls, source_fields, dissolve):
        """Construye el esquema de atributos de salida según si se disuelve o no."""
        out_fields = QgsFields()
        existing_names = set()

        if not dissolve:
            for field in source_fields:
                out_fields.append(field)
                existing_names.add(field.name())

        ring_id_name = cls._unique_field_name(existing_names, "ring_id")
        distance_name = cls._unique_field_name(existing_names, "distance")
        range_name = cls._unique_field_name(existing_names, "ring_range")

        out_fields.append(QgsField(ring_id_name, QMETATYPE_INT))
        out_fields.append(QgsField(distance_name, QMETATYPE_DOUBLE))
        out_fields.append(QgsField(range_name, QMETATYPE_STRING))
        return out_fields

    @staticmethod
    def _extract_polygons(geometry):
        """Extrae únicamente geometrías poligonales válidas tras operaciones de diferencia."""
        if geometry is None or geometry.isNull() or geometry.isEmpty():
            return None

        if geometry.type() == Qgis.GeometryType.Polygon:
            return geometry

        parts = []
        for part in geometry.asGeometryCollection():
            if (
                part is not None
                and not part.isNull()
                and not part.isEmpty()
                and part.type() == Qgis.GeometryType.Polygon
            ):
                parts.append(part)

        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return QgsGeometry.collectGeometry(parts)

    @classmethod
    def _write_feature(cls, sink, base_attrs, ring_attrs, geom, separate_disjoint):
        """Escribe uno o más polígonos en el sink respetando la separación de partes."""
        poly_geom = cls._extract_polygons(geom)
        if poly_geom is None or poly_geom.isEmpty():
            return 0

        attrs = base_attrs + ring_attrs
        if separate_disjoint:
            written = 0
            for part in poly_geom.asGeometryCollection():
                if part is None or part.isEmpty():
                    continue
                feat = QgsFeature()
                feat.setGeometry(part)
                feat.setAttributes(attrs)
                sink.addFeature(feat, QgsFeatureSink.Flag.FastInsert)
                written += 1
            return written

        feat = QgsFeature()
        feat.setGeometry(poly_geom)
        feat.setAttributes(attrs)
        sink.addFeature(feat, QgsFeatureSink.Flag.FastInsert)
        return 1

    def _resolve_distance_factor(self, source_crs, unit_index, feedback):
        """Calcula el factor de conversión desde la unidad elegida a unidades del SRC."""
        selected_unit = self.UNIT_MAP[unit_index]

        if source_crs.isGeographic():
            if selected_unit is None:
                feedback.pushWarning(
                    self.tr(
                        "La capa de entrada está en coordenadas geográficas (grados). "
                        "Para análisis ambientales y forestales precisos se recomienda "
                        "reproyectar a un SRC proyectado (ej. UTM en metros)."
                    )
                )
                return 1.0

            feedback.pushWarning(
                self.tr(
                    "La capa de entrada está en coordenadas geográficas (grados). "
                    "La conversión desde unidades lineales a grados es aproximada; "
                    "se recomienda reproyectar la capa a un SRC proyectado (ej. UTM)."
                )
            )
            factor = QgsUnitTypes.fromUnitToUnitFactor(
                selected_unit, Qgis.DistanceUnit.Degrees
            )
            if factor <= 0.0:
                raise QgsProcessingException(
                    "No se pudo convertir la unidad seleccionada a grados."
                )
            return factor

        if selected_unit is None:
            return 1.0

        map_units = source_crs.mapUnits()
        if map_units == Qgis.DistanceUnit.Unknown:
            feedback.pushWarning(
                self.tr(
                    "El SRC de la capa tiene unidades desconocidas; se usarán las "
                    "distancias directamente sin conversión."
                )
            )
            return 1.0

        factor = QgsUnitTypes.fromUnitToUnitFactor(selected_unit, map_units)
        if factor <= 0.0:
            raise QgsProcessingException(
                "No se pudo convertir la unidad de distancia seleccionada a las unidades del SRC de la capa."
            )
        return factor

    def processAlgorithm(self, parameters, context, feedback):
        """Ejecuta el algoritmo de buffer múltiple."""
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(
                self.invalidSourceError(parameters, self.INPUT)
            )

        distances_text = self.parameterAsString(parameters, self.DISTANCES, context)
        distances, had_duplicates = self.parse_distances(distances_text)
        if had_duplicates:
            feedback.pushWarning(
                self.tr(
                    "Se detectaron distancias duplicadas en la lista; se procesarán "
                    f"únicamente valores únicos ordenados: {', '.join(self._format_distance(d) for d in distances)}."
                )
            )

        unit_index = self.parameterAsEnum(parameters, self.DISTANCE_UNIT, context)
        ring_type = self.parameterAsEnum(parameters, self.RING_TYPE, context)
        segments = self.parameterAsInt(parameters, self.SEGMENTS, context)
        end_cap_idx = self.parameterAsEnum(parameters, self.END_CAP_STYLE, context)
        join_idx = self.parameterAsEnum(parameters, self.JOIN_STYLE, context)
        miter_limit = self.parameterAsDouble(parameters, self.MITER_LIMIT, context)
        dissolve = self.parameterAsBoolean(parameters, self.DISSOLVE, context)
        separate_disjoint = self.parameterAsBoolean(
            parameters, self.SEPARATE_DISJOINT, context
        )

        end_cap_style = self.END_CAP_MAP[end_cap_idx]
        join_style = self.JOIN_MAP[join_idx]

        factor = self._resolve_distance_factor(source.sourceCrs(), unit_index, feedback)
        distance_pairs = [(d, d * factor) for d in distances]

        out_fields = self._build_output_fields(source.fields(), dissolve)
        out_wkb = (
            QgsWkbTypes.Type.Polygon
            if separate_disjoint
            else QgsWkbTypes.Type.MultiPolygon
        )

        sink, dest_id = self.parameterAsSink(
            parameters,
            self.OUTPUT,
            context,
            out_fields,
            out_wkb,
            source.sourceCrs(),
        )
        if sink is None:
            raise QgsProcessingException(
                self.invalidSinkError(parameters, self.OUTPUT)
            )

        feature_count = source.featureCount()
        if feature_count == 0:
            feedback.pushInfo(self.tr("La capa de entrada no contiene objetos."))
            return {self.OUTPUT: dest_id}

        ring_ranges = []
        prev_label = "0"
        for orig_dist, _ in distance_pairs:
            cur_label = self._format_distance(orig_dist)
            if ring_type == 0:
                ring_ranges.append(f"{prev_label} - {cur_label}")
                prev_label = cur_label
            else:
                ring_ranges.append(f"0 - {cur_label}")

        is_concentric = ring_type == 0
        skipped_empty = 0

        if dissolve:
            valid_geometries = []
            for feat in source.getFeatures():
                if feedback.isCanceled():
                    return {self.OUTPUT: dest_id}
                geom = feat.geometry()
                if geom is None or geom.isNull() or geom.isEmpty():
                    skipped_empty += 1
                    continue
                valid_geometries.append(geom)

            if not valid_geometries:
                feedback.pushWarning(
                    self.tr("No se encontraron geometrías válidas en la capa de entrada.")
                )
                return {self.OUTPUT: dest_id}

            total_steps = len(distance_pairs) * (len(valid_geometries) + 1)
            step = 0
            prev_union = None

            for ring_idx, ((orig_dist, map_dist), range_label) in enumerate(
                zip(distance_pairs, ring_ranges), start=1
            ):
                if feedback.isCanceled():
                    break

                buffered_geoms = []
                for geom in valid_geometries:
                    if feedback.isCanceled():
                        break
                    buf = geom.buffer(
                        map_dist,
                        segments,
                        end_cap_style,
                        join_style,
                        miter_limit,
                    )
                    if buf is not None and not buf.isNull() and not buf.isEmpty():
                        buffered_geoms.append(buf)
                    step += 1
                    feedback.setProgress(int(step * 100.0 / total_steps))

                if feedback.isCanceled():
                    break

                current_union = QgsGeometry.unaryUnion(buffered_geoms)
                if is_concentric and prev_union is not None:
                    ring_geom = current_union.difference(prev_union)
                else:
                    ring_geom = current_union

                prev_union = current_union
                ring_attrs = [ring_idx, float(orig_dist), range_label]
                self._write_feature(
                    sink, [], ring_attrs, ring_geom, separate_disjoint
                )

                step += 1
                feedback.setProgress(int(step * 100.0 / total_steps))
        else:
            total_steps = feature_count * len(distance_pairs)
            step = 0

            for feat in source.getFeatures():
                if feedback.isCanceled():
                    break

                geom = feat.geometry()
                if geom is None or geom.isNull() or geom.isEmpty():
                    skipped_empty += 1
                    step += len(distance_pairs)
                    feedback.setProgress(int(step * 100.0 / total_steps))
                    continue

                base_attrs = feat.attributes()
                prev_buf = None

                for ring_idx, ((orig_dist, map_dist), range_label) in enumerate(
                    zip(distance_pairs, ring_ranges), start=1
                ):
                    if feedback.isCanceled():
                        break

                    cur_buf = geom.buffer(
                        map_dist,
                        segments,
                        end_cap_style,
                        join_style,
                        miter_limit,
                    )
                    if is_concentric and prev_buf is not None:
                        ring_geom = cur_buf.difference(prev_buf)
                    else:
                        ring_geom = cur_buf

                    prev_buf = cur_buf
                    ring_attrs = [ring_idx, float(orig_dist), range_label]
                    self._write_feature(
                        sink, base_attrs, ring_attrs, ring_geom, separate_disjoint
                    )

                    step += 1
                    feedback.setProgress(int(step * 100.0 / total_steps))

        if skipped_empty > 0:
            feedback.pushInfo(
                self.tr(f"Se omitieron {skipped_empty} objetos sin geometría válida.")
            )

        return {self.OUTPUT: dest_id}
