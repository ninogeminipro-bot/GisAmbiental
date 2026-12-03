# -*- coding: utf-8 -*-
"""Diálogo para instalar las dependencias de Google Earth Engine en QGIS."""

import os
import sys
import tempfile

from qgis.core import QgsMessageLog
from qgis.PyQt.QtCore import QCoreApplication, QProcess
from qgis.PyQt.QtWidgets import QDialog, QLabel, QPushButton, QTextEdit, QVBoxLayout

from ..utils.qt_compat import (
    QGIS_WARNING,
    WINDOW_CONTEXT_HELP_HINT,
    qprocess_merged_channels,
)


def resolve_qgis_python_target():
    """Obtiene la carpeta `python` del perfil activo de QGIS para `--target`."""
    try:
        from qgis.core import QgsApplication

        settings_dir = QgsApplication.qgisSettingsDirPath()
        if settings_dir:
            target_dir = os.path.join(settings_dir, "python")
            os.makedirs(target_dir, exist_ok=True)
            return target_dir
    except Exception as exc:
        QgsMessageLog.logMessage(
            f"No se pudo determinar la carpeta python del perfil: {exc}",
            "GeoAmbiental",
            QGIS_WARNING,
        )
    return ""


def build_pip_command(missing_deps, target_dir=""):
    """Construye los argumentos de pip de forma portable para QGIS 3/4."""
    cmd_args = ["-m", "pip", "install", *missing_deps]
    if target_dir:
        cmd_args.extend(["--target", target_dir])
    else:
        cmd_args.append("--user")
    cmd_args.append("--disable-pip-version-check")
    if sys.version_info >= (3, 11):
        cmd_args.append("--break-system-packages")
    return cmd_args


class InstallDepsDialog(QDialog):
    """Ventana modal que ejecuta `pip install` en segundo plano mostrando el progreso."""

    def tr(self, message):
        """Traduce cadenas del diálogo usando el contexto del componente."""
        return QCoreApplication.translate("InstallDepsDialog", message)

    def __init__(self, missing_deps, parent=None, installed_deps=None, auto_start=True):
        super().__init__(parent)
        self.missing_deps = list(missing_deps)
        self.installed_deps = list(installed_deps or [])
        self.temp_bat = None

        self.setWindowTitle(self.tr("GeoAmbiental — Instalar Dependencias GEE"))
        self.resize(660, 460)
        self.setWindowFlags(self.windowFlags() & ~WINDOW_CONTEXT_HELP_HINT)

        layout = QVBoxLayout(self)

        info_parts = []
        if self.installed_deps:
            installed_label = self.tr("Ya instalados:")
            info_parts.append(
                f"<span style='color:#2E8B57;'>✅ {installed_label} "
                f"<b>{', '.join(self.installed_deps)}</b></span>"
            )
        missing_label = self.tr("Instalando paquetes faltantes:")
        wait_label = self.tr(
            "Por favor espera, no cierres esta ventana. El proceso puede tardar unos "
            "minutos dependiendo de tu conexión a internet."
        )
        info_parts.append(
            f"⬇️ {missing_label} <b>{', '.join(self.missing_deps)}</b><br>{wait_label}"
        )
        self.info_label = QLabel("<br>".join(info_parts))
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setStyleSheet(
            "background-color: #1e1e1e; color: #00FF00; "
            "font-family: 'Consolas', 'Courier New', monospace; "
            "font-size: 12px; padding: 6px;"
        )
        layout.addWidget(self.text_edit)

        self.close_btn = QPushButton(self.tr("Cerrar (Instalación en progreso...)"))
        self.close_btn.setEnabled(False)
        self.close_btn.clicked.connect(self.accept)
        layout.addWidget(self.close_btn)

        self.process = QProcess(self)
        self.process.setProcessChannelMode(qprocess_merged_channels())
        self.process.readyReadStandardOutput.connect(self.handle_stdout)
        self.process.finished.connect(self.process_finished)

        if auto_start:
            self.start_installation()

    def start_installation(self):
        """Lanza la instalación mediante OSGeo4W.bat o el intérprete Python de QGIS."""
        target_dir = resolve_qgis_python_target()
        osgeo4w_root = os.environ.get("OSGEO4W_ROOT", "")
        bat_path = os.path.join(osgeo4w_root, "OSGeo4W.bat") if osgeo4w_root else ""

        self.text_edit.append("Iniciando instalación de dependencias GEE para GeoAmbiental...\n")

        if os.name == "nt" and bat_path and os.path.exists(bat_path):
            deps = " ".join(self.missing_deps)
            target_arg = f'--target "{target_dir}"' if target_dir else "--user"
            break_pkg = " --break-system-packages" if sys.version_info >= (3, 11) else ""
            script_content = (
                "@echo off\n"
                "echo ========================================================\n"
                "echo Instalando dependencias GEE para GeoAmbiental...\n"
                "echo ========================================================\n"
                f'call "{bat_path}" python -m pip install {deps} {target_arg} '
                f"--disable-pip-version-check{break_pkg}\n"
                "echo.\n"
                "echo ========================================================\n"
                "echo Ejecucion finalizada.\n"
                "echo ========================================================\n"
            )
            fd, self.temp_bat = tempfile.mkstemp(
                prefix="install_geoambiental_deps_", suffix=".bat"
            )
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(script_content)

            self.text_edit.append(f"$ cmd.exe /c {self.temp_bat}\n")
            self.process.start("cmd.exe", ["/c", self.temp_bat])
        else:
            python_exe = (
                os.path.join(sys.exec_prefix, "python.exe")
                if os.name == "nt"
                else os.path.join(sys.exec_prefix, "bin", "python3")
            )
            cmd_args = build_pip_command(self.missing_deps, target_dir=target_dir)
            self.text_edit.append(f"$ {python_exe} {' '.join(cmd_args)}\n")
            self.process.start(python_exe, cmd_args)

    def handle_stdout(self):
        """Agrega la salida estándar del subproceso en tiempo real."""
        data = self.process.readAllStandardOutput()
        stdout = bytes(data).decode("utf-8", errors="replace")
        self.text_edit.insertPlainText(stdout)
        scrollbar = self.text_edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def process_finished(self, exit_code, _exit_status):
        """Actualiza la interfaz al finalizar pip y limpia archivos temporales."""
        self.close_btn.setText(self.tr("Cerrar"))
        self.close_btn.setEnabled(True)

        if exit_code == 0:
            self.info_label.setText(
                self.tr(
                    "<b>¡Instalación completada con éxito!</b> "
                    "Por favor, <b>REINICIA QGIS</b> para aplicar los cambios."
                )
            )
            self.info_label.setStyleSheet("color: #2E8B57; font-size: 13px;")
            self.text_edit.append("\n>>> INSTALACIÓN EXITOSA. Reinicie QGIS.")
        else:
            self.info_label.setText(
                self.tr(
                    "<b>La instalación terminó con errores.</b> "
                    "Revisa la consola para más detalles."
                )
            )
            self.info_label.setStyleSheet("color: #D32F2F; font-size: 13px;")
            self.text_edit.append("\n>>> ERROR EN LA INSTALACIÓN.")

        if self.temp_bat and os.path.exists(self.temp_bat):
            try:
                os.remove(self.temp_bat)
            except OSError:
                pass
            self.temp_bat = None
