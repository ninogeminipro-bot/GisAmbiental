# -*- coding: utf-8 -*-
"""Clase principal del plugin GeoAmbiental."""

import os

import processing
from qgis.core import QgsApplication, QgsSettings
from qgis.PyQt.QtCore import QCoreApplication, QTranslator
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QMenu, QMessageBox

from .processing.provider import GeoAmbientalProvider
from .utils.dependencies import check_installed
from .utils.gee_init import background_gee_initialize
from .utils.qt_compat import dialog_exec


class GeoAmbientalPlugin:
    """Plugin de QGIS para monitoreo ambiental y forestal."""

    def __init__(self, iface):
        """Inicializa el plugin con la interfaz de QGIS."""
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.provider = None
        self._provider_added = False
        self.toolbar = None
        self.main_menu = None
        self.actions = []
        self.translator = None
        self._install_translator()

    def _install_translator(self):
        """Carga el archivo compilado `.qm` según el idioma configurado en QGIS."""
        locale_raw = QgsSettings().value("locale/userLocale", "es")
        locale = str(locale_raw or "es")[:2]
        locale_path = os.path.join(
            self.plugin_dir, "i18n", f"GeoAmbiental_{locale}.qm"
        )
        if os.path.exists(locale_path):
            translator = QTranslator()
            if translator.load(locale_path):
                QCoreApplication.installTranslator(translator)
                self.translator = translator

    def tr(self, message):
        """Traduce cadenas usando el contexto de QGIS."""
        return QCoreApplication.translate("GeoAmbientalPlugin", message)

    def _icon(self, filename):
        """Carga un ícono desde la carpeta `icons/` del plugin."""
        return QIcon(os.path.join(self.plugin_dir, "icons", filename))

    def initProcessing(self):
        """Registra el proveedor de algoritmos en Processing."""
        if QgsApplication.processingRegistry().providerById("geoambiental") is None:
            self.provider = GeoAmbientalProvider()
            self._provider_added = QgsApplication.processingRegistry().addProvider(
                self.provider
            )
        else:
            self.provider = None
            self._provider_added = False

    def initGui(self):
        """Crea el menú, barra de herramientas, registra Processing e inicializa GEE."""
        self.initProcessing()
        background_gee_initialize()

        main_icon = self._icon("geo_ambiental.svg")
        buffer_icon = self._icon("multi_buffer.svg")
        chirps_icon = self._icon("chirps_precip.svg")
        tiled_icon = self._icon("tiled_export.svg")
        accounts_icon = self._icon("gee_accounts.svg")
        auth_icon = self._icon("gee_auth.svg")
        deps_icon = self._icon("gee_install.svg")

        self.main_menu = QMenu(self.tr("GeoAmbiental"), self.iface.mainWindow())
        self.main_menu.setIcon(main_icon)
        self.iface.pluginMenu().addMenu(self.main_menu)

        vector_submenu = self.main_menu.addMenu(
            buffer_icon, self.tr("Análisis Espacial Ambiental")
        )
        climate_submenu = self.main_menu.addMenu(
            chirps_icon, self.tr("Clima y Precipitación (GEE)")
        )
        batch_submenu = self.main_menu.addMenu(
            tiled_icon, self.tr("Exportación Masiva (GEE)")
        )

        self.toolbar = self.iface.addToolBar("GeoAmbiental")
        self.toolbar.setObjectName("GeoAmbientalToolbar")

        # ── Herramientas SIG ─────────────────────────────────────────
        self.action_multi_buffer = QAction(
            buffer_icon,
            self.tr("Buffer múltiple (lista de distancias)"),
            self.iface.mainWindow(),
        )
        self.action_multi_buffer.setToolTip(
            self.tr(
                "Genera buffers múltiples a partir de una lista de distancias (ej. 15, 25, 30, 40, 50)"
            )
        )
        self.action_multi_buffer.triggered.connect(self.run_multi_buffer)
        vector_submenu.addAction(self.action_multi_buffer)
        self.toolbar.addAction(self.action_multi_buffer)

        # ── Herramientas Clima (GEE) ─────────────────────────────────
        self.action_chirps_precip = QAction(
            chirps_icon,
            self.tr("Precipitación anual acumulada (CHIRPS)"),
            self.iface.mainWindow(),
        )
        self.action_chirps_precip.setToolTip(
            self.tr(
                "Calcula y exporta la precipitación acumulada anual (1981 - 2026) a 5566 m desde CHIRPS Daily (GEE)"
            )
        )
        self.action_chirps_precip.triggered.connect(self.run_chirps_precipitation)
        climate_submenu.addAction(self.action_chirps_precip)
        self.toolbar.addAction(self.action_chirps_precip)

        # ── Exportación Masiva por Teselas (GEE) ─────────────────────
        self.action_tiled_export = QAction(
            tiled_icon,
            self.tr("Pedido masivo por teselas (GEE)"),
            self.iface.mainWindow(),
        )
        self.action_tiled_export.setToolTip(
            self.tr(
                "Genera grilla de teselas, estima consumo y exporta mosaicos Sentinel-2 / Landsat por lotes en GEE"
            )
        )
        self.action_tiled_export.triggered.connect(self.run_tiled_export)
        batch_submenu.addAction(self.action_tiled_export)
        self.toolbar.addAction(self.action_tiled_export)

        # ── Herramientas Google Earth Engine (GEE) ───────────────────
        self.main_menu.addSeparator()
        self.toolbar.addSeparator()

        self.action_accounts = QAction(
            accounts_icon,
            self.tr("Gestor de cuentas GEE"),
            self.iface.mainWindow(),
        )
        self.action_accounts.setToolTip(
            self.tr("Administrar múltiples cuentas GEE con tokens cifrados en QgsAuthManager")
        )
        self.action_accounts.triggered.connect(self.run_accounts_manager)
        self.main_menu.addAction(self.action_accounts)
        self.toolbar.addAction(self.action_accounts)

        self.action_auth = QAction(
            auth_icon,
            self.tr("Autenticación GEE"),
            self.iface.mainWindow(),
        )
        self.action_auth.setToolTip(
            self.tr("Configurar proyecto de Google Cloud y autenticar con Google Earth Engine")
        )
        self.action_auth.triggered.connect(self.run_auth)
        self.main_menu.addAction(self.action_auth)
        self.toolbar.addAction(self.action_auth)

        self.action_deps = QAction(
            deps_icon,
            self.tr("Instalar dependencias GEE"),
            self.iface.mainWindow(),
        )
        self.action_deps.setToolTip(
            self.tr("Verificar e instalar librerías requeridas para Google Earth Engine")
        )
        self.action_deps.triggered.connect(self.run_deps)
        self.main_menu.addAction(self.action_deps)
        self.toolbar.addAction(self.action_deps)

        self.actions = [
            self.action_multi_buffer,
            self.action_chirps_precip,
            self.action_tiled_export,
            self.action_accounts,
            self.action_auth,
            self.action_deps,
        ]

    def unload(self):
        """Elimina menú, barra de herramientas y proveedor de Processing."""
        if self.toolbar is not None:
            for action in self.actions:
                self.toolbar.removeAction(action)
            del self.toolbar
            self.toolbar = None
        self.actions.clear()

        if self.main_menu is not None:
            self.iface.pluginMenu().removeAction(self.main_menu.menuAction())
            self.main_menu = None

        if self.provider is not None and self._provider_added:
            QgsApplication.processingRegistry().removeProvider(self.provider)
        self.provider = None
        self._provider_added = False

        if self.translator is not None:
            QCoreApplication.removeTranslator(self.translator)
            self.translator = None

    def check_dependencies(self):
        """Verifica dependencias de runtime antes de ejecutar herramientas GEE."""
        installed, missing = check_installed()
        if missing:
            from .gui.install_deps_dialog import InstallDepsDialog

            dlg = InstallDepsDialog(
                missing,
                parent=self.iface.mainWindow(),
                installed_deps=installed,
            )
            dialog_exec(dlg)
            return False
        return True

    def run_deps(self):
        """Verifica e instala las dependencias necesarias para Google Earth Engine."""
        installed, missing = check_installed()

        if not missing:
            installed_html = "".join(
                f"  • <span style='color:#2E8B57;'>{pkg}</span><br>"
                for pkg in installed
            )
            QMessageBox.information(
                self.iface.mainWindow(),
                self.tr("GeoAmbiental — Dependencias GEE"),
                self.tr(
                    "✅ <b>Todas las dependencias están instaladas y listas.</b><br><br>"
                    "Librerías verificadas:<br>{installed_html}"
                    "<br>No es necesario instalar paquetes adicionales."
                ).format(installed_html=installed_html),
            )
            return

        from .gui.install_deps_dialog import InstallDepsDialog

        dlg = InstallDepsDialog(
            missing,
            parent=self.iface.mainWindow(),
            installed_deps=installed,
        )
        dialog_exec(dlg)

    def run_auth(self):
        """Abre el diálogo de configuración y autenticación con Google Earth Engine."""
        from .gui.gee_auth_dialog import GEEAuthDialog

        dlg = GEEAuthDialog(self.iface.mainWindow())
        dialog_exec(dlg)

    def run_multi_buffer(self):
        """Abre el diálogo nativo de Processing para Buffer múltiple."""
        processing.execAlgorithmDialog("geoambiental:multidistancebuffer", {})

    def run_chirps_precipitation(self):
        """Verifica dependencias GEE y abre el diálogo de Precipitación anual CHIRPS."""
        if not self.check_dependencies():
            return
        processing.execAlgorithmDialog("geoambiental:chirpsannualprecipitation", {})

    def run_accounts_manager(self):
        """Abre el Gestor de cuentas GEE con almacenamiento cifrado en QgsAuthManager."""
        from .ui.gee_accounts_widget import GEEAccountsDialog

        dlg = GEEAccountsDialog(iface=self.iface, parent=self.iface.mainWindow())
        dialog_exec(dlg)

    def run_tiled_export(self):
        """Verifica dependencias GEE y abre el diálogo de Pedido masivo por teselas."""
        if not self.check_dependencies():
            return
        from .ui.tiled_export_dialog import TiledBatchExportDialog

        dlg = TiledBatchExportDialog(iface=self.iface, parent=self.iface.mainWindow())
        dialog_exec(dlg)
