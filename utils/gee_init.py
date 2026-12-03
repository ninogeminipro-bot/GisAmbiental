# -*- coding: utf-8 -*-
"""Inicialización centralizada de Google Earth Engine para GeoAmbiental."""

from qgis.core import (
    QgsApplication,
    QgsMessageLog,
    QgsProcessingException,
    QgsSettings,
    QgsTask,
)

from .qt_compat import QGIS_SUCCESS, QGIS_WARNING, QGSTASK_CAN_CANCEL

SETTINGS_KEY_PROJECT = "geoambiental/gee_project"
SETTINGS_KEY_EMAIL = "geoambiental/gee_email"
LOG_TAG = "GeoAmbiental"

_AUTH_HELP_MSG = (
    "No se pudo conectar a Google Earth Engine.\n\n"
    "Posibles causas:\n"
    "  1. Aún no has autenticado con Google. Ve al menú "
    "'Complementos → GeoAmbiental → Gestor de cuentas GEE' (o 'Autenticación GEE') "
    "y completa el proceso.\n"
    "  2. El ID de Proyecto de Google Cloud configurado no es válido o "
    "no tiene la API de Earth Engine habilitada.\n"
    "  3. Tu cuenta aún no tiene acceso aprobado a Earth Engine.\n\n"
    "Detalle técnico: {error}"
)


def _try_initialize_from_account_manager():
    """Intenta inicializar usando la cuenta activa cifrada en el Gestor de cuentas GEE."""
    from ..ee_accounts import GEEAccountManager

    manager = GEEAccountManager()
    active = manager.get_active_account()
    if active is None:
        return False
    manager.initialize_account(active.id)
    return True


def ensure_gee_initialized(feedback=None, force=False):
    """Asegura que Earth Engine esté inicializado en el proceso actual sin bloquear QGIS."""
    try:
        import ee
    except ImportError as exc:
        raise QgsProcessingException(
            "No se encontró el módulo 'earthengine-api'. Ejecuta primero "
            "'Complementos → GeoAmbiental → Instalar dependencias GEE'."
        ) from exc

    if not force and getattr(ee.data, "_credentials", None) is not None:
        return

    if feedback is not None:
        feedback.pushInfo("Inicializando Google Earth Engine...")

    try:
        if _try_initialize_from_account_manager():
            return
    except Exception as exc:
        raise QgsProcessingException(str(exc)) from exc

    settings = QgsSettings()
    project_id = settings.value(SETTINGS_KEY_PROJECT, "", type=str)

    try:
        if project_id:
            ee.Initialize(project=project_id)
        else:
            ee.Initialize()
    except Exception as exc:
        raise QgsProcessingException(_AUTH_HELP_MSG.format(error=str(exc))) from exc


def is_initialized():
    """Devuelve True si Earth Engine ya está inicializado en este proceso."""
    try:
        import ee

        return getattr(ee.data, "_credentials", None) is not None
    except ImportError:
        return False


class GEEInitTask(QgsTask):
    """Tarea en segundo plano para inicializar GEE silenciosamente."""

    def __init__(self, force=False):
        super().__init__("Inicializando Earth Engine (GeoAmbiental)", QGSTASK_CAN_CANCEL)
        self.force = force
        self.exception = None

    def run(self):
        try:
            import ee

            if not self.force and getattr(ee.data, "_credentials", None) is not None:
                return True
            if _try_initialize_from_account_manager():
                return True

            settings = QgsSettings()
            project_id = settings.value(SETTINGS_KEY_PROJECT, "", type=str)
            if project_id:
                ee.Initialize(project=project_id)
            else:
                ee.Initialize()
            return True
        except Exception as exc:
            self.exception = str(exc)
            return False

    def finished(self, result):
        if result:
            QgsMessageLog.logMessage(
                "GEE inicializado silenciosamente en segundo plano.",
                LOG_TAG,
                QGIS_SUCCESS,
            )
        else:
            QgsMessageLog.logMessage(
                f"No se pudo inicializar GEE en segundo plano (puede requerir autenticación): {self.exception}",
                LOG_TAG,
                QGIS_WARNING,
            )


def background_gee_initialize(force=False):
    """Lanza la inicialización silenciosa de GEE sin bloquear la interfaz de QGIS."""
    try:
        task = GEEInitTask(force=force)
        QgsApplication.taskManager().addTask(task)
    except Exception as exc:
        QgsMessageLog.logMessage(
            f"No se pudo lanzar tarea GEE en segundo plano: {exc}",
            LOG_TAG,
            QGIS_WARNING,
        )
