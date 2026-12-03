# -*- coding: utf-8 -*-
"""Diálogo de configuración y autenticación con Google Earth Engine (GEE)."""

import os
import traceback

from qgis.core import QgsApplication, QgsMessageLog, QgsSettings, QgsTask
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ..utils.gee_init import (
    LOG_TAG,
    SETTINGS_KEY_EMAIL,
    SETTINGS_KEY_PROJECT,
    background_gee_initialize,
)
from ..utils.qt_compat import (
    ALIGN_CENTER,
    QFRAME_STYLED_PANEL,
    QGIS_CRITICAL,
    QGIS_SUCCESS,
    QGIS_WARNING,
    QGSTASK_CAN_CANCEL,
    WINDOW_CONTEXT_HELP_HINT,
)


class GEEAuthTask(QgsTask):
    """Tarea en segundo plano para autenticar Google Earth Engine sin bloquear QGIS."""

    def __init__(self, project_id, description="Autenticando Google Earth Engine"):
        super().__init__(description, QGSTASK_CAN_CANCEL)
        self.project_id = project_id
        self.exception_msg = None
        self.success = False

    def run(self):
        try:
            import ee

            ee.Authenticate()
            kwargs = {}
            if self.project_id:
                kwargs["project"] = self.project_id
            ee.Initialize(**kwargs)
            self.success = True
            return True
        except Exception as exc:
            self.exception_msg = str(exc)
            QgsMessageLog.logMessage(
                f"Error GEE Auth: {traceback.format_exc()}",
                LOG_TAG,
                QGIS_CRITICAL,
            )
            return False

    def finished(self, result):
        settings = QgsSettings()
        if result and self.success:
            QgsMessageLog.logMessage(
                "Autenticación con GEE completada exitosamente.",
                LOG_TAG,
                QGIS_SUCCESS,
            )
            if self.project_id:
                settings.setValue(SETTINGS_KEY_PROJECT, self.project_id)
            else:
                settings.remove(SETTINGS_KEY_PROJECT)
        else:
            QgsMessageLog.logMessage(
                f"Fallo en autenticación GEE: {self.exception_msg}",
                LOG_TAG,
                QGIS_CRITICAL,
            )


class GEEAuthDialog(QDialog):
    """Diálogo para configurar el proyecto de Google Cloud y autenticar con GEE."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.task = None
        self.setWindowTitle(self.tr("GeoAmbiental — Autenticación GEE"))
        self.resize(520, 330)
        self.setWindowFlags(self.windowFlags() & ~WINDOW_CONTEXT_HELP_HINT)

        layout = QVBoxLayout(self)

        # Banner de estado
        self.status_frame = QFrame()
        self.status_frame.setFrameShape(QFRAME_STYLED_PANEL)
        status_layout = QHBoxLayout(self.status_frame)
        status_layout.setContentsMargins(12, 8, 12, 8)

        self.status_icon = QLabel()
        self.status_icon.setFixedWidth(30)
        self.status_icon.setAlignment(ALIGN_CENTER)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)

        status_layout.addWidget(self.status_icon)
        status_layout.addWidget(self.status_label, 1)
        layout.addWidget(self.status_frame)

        # Grupo de configuración
        config_group = QGroupBox(self.tr("Configuración de Cuenta"))
        config_layout = QVBoxLayout(config_group)

        settings = QgsSettings()
        current_email = settings.value(SETTINGS_KEY_EMAIL, "", type=str)
        current_project = settings.value(SETTINGS_KEY_PROJECT, "", type=str)

        h_email = QHBoxLayout()
        lbl_email = QLabel(self.tr("Correo GMAIL:"))
        lbl_email.setFixedWidth(135)
        self.txt_email = QLineEdit()
        if current_email:
            self.txt_email.setText(current_email)
        self.txt_email.setPlaceholderText(self.tr("Ej: usuario@gmail.com"))
        h_email.addWidget(lbl_email)
        h_email.addWidget(self.txt_email)
        config_layout.addLayout(h_email)

        h_proj = QHBoxLayout()
        lbl_project = QLabel(self.tr("ID del proyecto GEE:"))
        lbl_project.setFixedWidth(135)
        self.txt_project = QLineEdit()
        if current_project:
            self.txt_project.setText(current_project)
        self.txt_project.setPlaceholderText(self.tr("Ej: mi-proyecto-12345"))
        h_proj.addWidget(lbl_project)
        h_proj.addWidget(self.txt_project)
        config_layout.addLayout(h_proj)

        layout.addWidget(config_group)

        # Barra de progreso indeterminada
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        # Botones
        btn_layout = QVBoxLayout()
        self.btn_auth = QPushButton(
            self.tr("Autenticar con Google y verificar conexión")
        )
        self.btn_save = QPushButton(self.tr("Guardar configuración"))
        self.btn_cancel = QPushButton(self.tr("Cerrar"))

        btn_layout.addWidget(self.btn_auth)

        h_btn = QHBoxLayout()
        h_btn.addStretch()
        h_btn.addWidget(self.btn_cancel)
        h_btn.addWidget(self.btn_save)
        btn_layout.addLayout(h_btn)
        layout.addLayout(btn_layout)

        self.btn_auth.clicked.connect(self.start_auth)
        self.btn_save.clicked.connect(self.save_config)
        self.btn_cancel.clicked.connect(self.reject)

        self._update_status()

    def tr(self, message):
        return QCoreApplication.translate("GEEAuthDialog", message)

    @staticmethod
    def _check_gee_status():
        """Verifica si GEE está inicializado o posee credenciales locales en disco."""
        try:
            import ee

            if getattr(ee.data, "_credentials", None) is not None:
                return True
            try:
                cred_path = ee.oauth.get_credentials_path()
                if cred_path and os.path.exists(cred_path):
                    return True
            except Exception as exc:
                QgsMessageLog.logMessage(
                    f"No se pudo verificar credenciales locales de GEE: {exc}",
                    LOG_TAG,
                    QGIS_WARNING,
                )
        except ImportError:
            pass
        return False

    def _update_status(self):
        """Actualiza el banner visual según el estado de autenticación."""
        settings = QgsSettings()
        current_project = settings.value(SETTINGS_KEY_PROJECT, "", type=str)
        current_email = settings.value(SETTINGS_KEY_EMAIL, "", type=str)

        if self._check_gee_status():
            self.status_frame.setStyleSheet(
                "QFrame { background-color: #E8F5E9; border: 1px solid #4CAF50; border-radius: 6px; }"
            )
            self.status_icon.setText("✅")
            self.status_icon.setStyleSheet("font-size: 20px;")

            detail_parts = []
            if current_project:
                detail_parts.append(f"Proyecto: <b>{current_project}</b>")
            if current_email:
                detail_parts.append(f"Cuenta: <b>{current_email}</b>")
            detail = "<br>".join(detail_parts)

            self.status_label.setText(
                "<span style='color:#2E7D32; font-size:13px;'>"
                "<b>Google Earth Engine está autenticado y conectado.</b></span>"
                f"<br>{detail}"
                "<br><span style='color:#555; font-size:11px;'>"
                "Si deseas cambiar el proyecto o la cuenta, modifica los campos y haz clic en "
                "<i>Guardar configuración</i> o <i>Re-autenticar</i>.</span>"
            )
            self.btn_auth.setText(self.tr("Re-autenticar con otra cuenta de Google"))
        else:
            self.status_frame.setStyleSheet(
                "QFrame { background-color: #FFF3E0; border: 1px solid #FF9800; border-radius: 6px; }"
            )
            self.status_icon.setText("⚠️")
            self.status_icon.setStyleSheet("font-size: 20px;")
            self.status_label.setText(
                "<span style='color:#E65100; font-size:13px;'>"
                "<b>Google Earth Engine no está autenticado.</b></span>"
                "<br><span style='color:#555; font-size:11px;'>"
                "Ingresa tu correo y el ID de Proyecto GEE, luego haz clic en "
                "<i>Autenticar con Google</i> para conectar.</span>"
            )
            self.btn_auth.setText(self.tr("Autenticar con Google y verificar conexión"))

    def _persist_settings(self):
        """Guarda correo y proyecto GEE en QgsSettings."""
        settings = QgsSettings()
        email = self.txt_email.text().strip()
        project = self.txt_project.text().strip()

        if email:
            settings.setValue(SETTINGS_KEY_EMAIL, email)
        else:
            settings.remove(SETTINGS_KEY_EMAIL)

        if project:
            settings.setValue(SETTINGS_KEY_PROJECT, project)
        else:
            settings.remove(SETTINGS_KEY_PROJECT)

    def save_config(self):
        """Guarda la configuración e intenta inicializar GEE en segundo plano."""
        self._persist_settings()
        background_gee_initialize(force=True)

        QMessageBox.information(
            self,
            self.tr("Guardado"),
            self.tr("Configuración guardada exitosamente."),
        )
        self._update_status()

    def _set_busy(self, busy):
        """Habilita o deshabilita controles mientras corre la tarea de autenticación."""
        self.btn_auth.setEnabled(not busy)
        self.btn_save.setEnabled(not busy)
        self.txt_project.setEnabled(not busy)
        self.txt_email.setEnabled(not busy)
        if busy:
            self.progress.show()
        else:
            self.progress.hide()

    def start_auth(self):
        """Verifica `earthengine-api` y lanza el flujo OAuth en segundo plano."""
        try:
            import ee  # noqa: F401
        except ImportError:
            QMessageBox.critical(
                self,
                self.tr("Dependencia faltante"),
                self.tr(
                    "No se encontró el módulo 'earthengine-api'. "
                    "Ejecuta primero 'Instalar dependencias GEE' en el menú de GeoAmbiental."
                ),
            )
            return

        project_id = self.txt_project.text().strip()
        if not project_id:
            QMessageBox.warning(
                self,
                self.tr("Atención"),
                self.tr(
                    "Debes ingresar un ID de Proyecto GEE (Google Cloud Project) válido "
                    "para continuar. Si no tienes uno, créalo en Google Cloud Console."
                ),
            )
            return

        self.task = GEEAuthTask(
            project_id, self.tr("Autenticando Google Earth Engine")
        )
        self.task.taskCompleted.connect(self.on_task_completed)
        self.task.taskTerminated.connect(self.on_task_failed)

        self._set_busy(True)
        QgsApplication.taskManager().addTask(self.task)

    def on_task_completed(self):
        """Maneja la autenticación exitosa."""
        self._set_busy(False)
        self._persist_settings()
        self._update_status()
        QMessageBox.information(
            self,
            self.tr("Éxito"),
            self.tr("Autenticación con Google Earth Engine completada correctamente."),
        )

    def on_task_failed(self):
        """Muestra el detalle del error si la autenticación falla."""
        self._set_busy(False)
        self._update_status()
        msg = (
            self.task.exception_msg
            if self.task and getattr(self.task, "exception_msg", None)
            else "Error desconocido"
        )
        QMessageBox.critical(
            self,
            self.tr("Fallo en Autenticación"),
            self.tr(f"La autenticación falló:\n\n{msg}"),
        )
