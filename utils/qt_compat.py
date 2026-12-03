# -*- coding: utf-8 -*-
"""Capa de compatibilidad Qt5 / Qt6 (QGIS 3.x y QGIS 4.x) para GeoAmbiental."""

from qgis.core import (
    Qgis,
    QgsColorRampShader,
    QgsProcessing,
    QgsRasterBandStats,
    QgsTask,
)
from qgis.PyQt.QtCore import QProcess, Qt
from qgis.PyQt.QtWidgets import QFrame


def _resolve_enum(cls, *paths):
    """Resuelve una constante de enum intentando primero Qt6/namespaced y luego Qt5."""
    for path in paths:
        obj = cls
        try:
            for attr in path.split("."):
                obj = getattr(obj, attr)
            return obj
        except AttributeError:
            continue
    raise AttributeError(
        f"No se pudo resolver el enum en {cls.__name__}: {paths}"
    )


try:
    from qgis.PyQt.QtCore import QMetaType

    _QMT = QMetaType.Type
    QMETATYPE_STRING = _QMT.QString
    QMETATYPE_INT = _QMT.Int
    QMETATYPE_LONGLONG = _QMT.LongLong
    QMETATYPE_DOUBLE = _QMT.Double
    QMETATYPE_BOOL = _QMT.Bool
except (ImportError, AttributeError):
    from qgis.PyQt.QtCore import QVariant

    QMETATYPE_STRING = QVariant.String
    QMETATYPE_INT = QVariant.Int
    QMETATYPE_LONGLONG = QVariant.LongLong
    QMETATYPE_DOUBLE = QVariant.Double
    QMETATYPE_BOOL = QVariant.Bool


def dialog_exec(dialog):
    """Ejecuta un QDialog de forma compatible entre PyQt5 y PyQt6."""
    fn = getattr(dialog, "exec", None) or getattr(dialog, "exec_", None)
    if fn is None:
        raise RuntimeError(f"{type(dialog).__name__} no expone exec() ni exec_()")
    return fn()


def qprocess_merged_channels():
    """Devuelve MergedChannels compatible con PyQt5 y PyQt6."""
    enum_ns = getattr(QProcess, "ProcessChannelMode", None)
    if enum_ns is not None and hasattr(enum_ns, "MergedChannels"):
        return enum_ns.MergedChannels
    return getattr(QProcess, "MergedChannels")


ALIGN_CENTER = _resolve_enum(Qt, "AlignmentFlag.AlignCenter", "AlignCenter")
WINDOW_CONTEXT_HELP_HINT = _resolve_enum(
    Qt, "WindowType.WindowContextHelpButtonHint", "WindowContextHelpButtonHint"
)

QGIS_INFO = _resolve_enum(Qgis, "MessageLevel.Info", "Info")
QGIS_SUCCESS = _resolve_enum(Qgis, "MessageLevel.Success", "Success")
QGIS_WARNING = _resolve_enum(Qgis, "MessageLevel.Warning", "Warning")
QGIS_CRITICAL = _resolve_enum(Qgis, "MessageLevel.Critical", "Critical")

QGSTASK_CAN_CANCEL = _resolve_enum(QgsTask, "Flag.CanCancel", "CanCancel")
QFRAME_STYLED_PANEL = _resolve_enum(QFrame, "Shape.StyledPanel", "StyledPanel")

QGSPROC_TYPE_VECTOR_ANY = _resolve_enum(
    QgsProcessing, "SourceType.TypeVectorAnyGeometry", "TypeVectorAnyGeometry"
)
QGSPROC_TYPE_VECTOR_POLYGON = _resolve_enum(
    QgsProcessing, "SourceType.TypeVectorPolygon", "TypeVectorPolygon"
)
QGSCRS_INTERPOLATED = _resolve_enum(
    QgsColorRampShader, "Type.Interpolated", "Interpolated"
)
try:
    QGSRASTER_STATS_MIN = _resolve_enum(Qgis, "RasterBandStatistic.Min")
    QGSRASTER_STATS_MAX = _resolve_enum(Qgis, "RasterBandStatistic.Max")
except AttributeError:
    QGSRASTER_STATS_MIN = _resolve_enum(QgsRasterBandStats, "Stats.Min", "Min")
    QGSRASTER_STATS_MAX = _resolve_enum(QgsRasterBandStats, "Stats.Max", "Max")
