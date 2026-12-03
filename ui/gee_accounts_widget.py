# -*- coding: utf-8 -*-
"""Widget y diálogo del Gestor de cuentas Google Earth Engine (GEE) para QGIS."""

from __future__ import annotations

from typing import Optional

from qgis.core import QgsApplication, QgsTask
from qgis.PyQt.QtCore import QCoreApplication, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..ee_accounts import GEEAccount, GEEAccountError, GEEAccountManager
from ..utils.qt_compat import (
    QGIS_CRITICAL,
    QGIS_INFO,
    QGIS_SUCCESS,
    QGSTASK_CAN_CANCEL,
    WINDOW_CONTEXT_HELP_HINT,
    dialog_exec,
)


class _AddAccountTask(QgsTask):
    """Tarea en segundo plano para autenticación OAuth sin congelar QGIS."""

    def __init__(
        self,
        manager: GEEAccountManager,
        alias: str,
        project_id: str,
        email_hint: str = "",
    ):
        super().__init__("Autenticando nueva cuenta GEE", QGSTASK_CAN_CANCEL)
        self.manager = manager
        self.alias = alias
        self.project_id = project_id
        self.email_hint = email_hint
        self.created_account: Optional[GEEAccount] = None
        self.error_msg: str = ""

    def run(self):
        try:
            self.created_account = self.manager.authenticate_and_add_account(
                alias=self.alias,
                project_id=self.project_id,
                email_hint=self.email_hint,
            )
            return True
        except Exception as exc:
            self.error_msg = str(exc)
            return False


class _AddAccountDialog(QDialog):
    """Solicita alias, ID de proyecto Cloud y correo opcional antes de abrir el navegador."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Añadir cuenta GEE")
        self.resize(440, 200)
        self.setWindowFlags(self.windowFlags() & ~WINDOW_CONTEXT_HELP_HINT)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.txt_alias = QLineEdit()
        self.txt_alias.setPlaceholderText("Ej: Cuenta Institucional, Personal")
        form.addRow("Alias de la cuenta *:", self.txt_alias)

        self.txt_project = QLineEdit()
        self.txt_project.setPlaceholderText("Ej: gee-proyecto-ambiental")
        form.addRow("ID proyecto Google Cloud *:", self.txt_project)

        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("Opcional (se detectará si es posible)")
        form.addRow("Correo Google (opcional):", self.txt_email)

        layout.addLayout(form)

        note = QLabel(
            "Se abrirá el navegador para autenticar con Google. El token se guardará "
            "cifrado en el Gestor de autenticación de QGIS sin alterar tus credenciales globales."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #555; font-size: 11px;")
        layout.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_ok = QPushButton("Autenticar en navegador")
        self.btn_ok.setDefault(True)
        btns.addWidget(self.btn_cancel)
        btns.addWidget(self.btn_ok)
        layout.addLayout(btns)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._validate_and_accept)

    def _validate_and_accept(self):
        if not self.txt_alias.text().strip():
            QMessageBox.warning(self, "Alias requerido", "Ingresa un alias para la cuenta.")
            return
        if not self.txt_project.text().strip():
            QMessageBox.warning(
                self,
                "Proyecto requerido",
                "Ingresa el ID del proyecto de Google Cloud.",
            )
            return
        self.accept()

    def values(self):
        return (
            self.txt_alias.text().strip(),
            self.txt_project.text().strip(),
            self.txt_email.text().strip(),
        )


class GEEAccountsWidget(QWidget):
    """Widget reutilizable de selección y gestión de cuentas GEE."""

    account_changed = pyqtSignal(str)

    def tr(self, message):
        """Traduce cadenas del widget usando el contexto del componente."""
        return QCoreApplication.translate("GEEAccountsWidget", message)

    def __init__(self, iface=None, manager: Optional[GEEAccountManager] = None, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.manager = manager or GEEAccountManager()
        self._auth_task: Optional[_AddAccountTask] = None
        self._suppress_combo_signal = False

        self._build_ui()
        self.refresh_accounts()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        group = QGroupBox(self.tr("Cuenta GEE"))
        layout = QVBoxLayout(group)

        row_combo = QHBoxLayout()
        lbl = QLabel(self.tr("Cuenta GEE:"))
        self.combo_accounts = QComboBox()
        self.combo_accounts.setMinimumWidth(320)
        row_combo.addWidget(lbl)
        row_combo.addWidget(self.combo_accounts, 1)
        layout.addLayout(row_combo)

        row_btns = QHBoxLayout()
        self.btn_add = QPushButton(self.tr("Añadir cuenta"))
        self.btn_edit_project = QPushButton(self.tr("Editar proyecto"))
        self.btn_delete = QPushButton(self.tr("Eliminar cuenta"))
        self.btn_test = QPushButton(self.tr("Probar conexión"))

        row_btns.addWidget(self.btn_add)
        row_btns.addWidget(self.btn_edit_project)
        row_btns.addWidget(self.btn_delete)
        row_btns.addWidget(self.btn_test)
        layout.addLayout(row_btns)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("font-size: 11px; color: #444;")
        layout.addWidget(self.lbl_status)

        outer.addWidget(group)

        self.combo_accounts.currentIndexChanged.connect(self._on_combo_changed)
        self.btn_add.clicked.connect(self.on_add_account)
        self.btn_edit_project.clicked.connect(self.on_edit_project)
        self.btn_delete.clicked.connect(self.on_delete_account)
        self.btn_test.clicked.connect(self.on_test_connection)

    def _notify(self, title: str, message: str, level=QGIS_INFO, duration: int = 6):
        """Publica mensajes en `iface.messageBar()` si existe y en la etiqueta local."""
        self.lbl_status.setText(message.replace("\n", " "))
        if level == QGIS_SUCCESS:
            self.lbl_status.setStyleSheet("font-size: 11px; color: #2E7D32;")
        elif level == QGIS_CRITICAL:
            self.lbl_status.setStyleSheet("font-size: 11px; color: #C62828;")
        else:
            self.lbl_status.setStyleSheet("font-size: 11px; color: #444;")

        if self.iface is not None and hasattr(self.iface, "messageBar"):
            bar = self.iface.messageBar()
            if bar is not None:
                bar.pushMessage(title, message, level=level, duration=duration)

    def refresh_accounts(self):
        """Recarga el combo de cuentas manteniendo seleccionada la cuenta activa."""
        self._suppress_combo_signal = True
        try:
            self.combo_accounts.clear()
            accounts = self.manager.list_accounts()
            active_id = self.manager.get_active_account_id()

            if not accounts:
                self.combo_accounts.addItem("Sin cuentas registradas", "")
                self._update_button_states(has_account=False)
                self.lbl_status.setText("Añade una cuenta GEE para comenzar.")
                return

            selected_idx = 0
            for idx, acc in enumerate(accounts):
                self.combo_accounts.addItem(acc.display_label(), acc.id)
                if acc.id == active_id:
                    selected_idx = idx

            self.combo_accounts.setCurrentIndex(selected_idx)
            chosen_id = self.combo_accounts.currentData()
            if chosen_id:
                self.manager.set_active_account_id(chosen_id)
            self._update_button_states(has_account=True)
        finally:
            self._suppress_combo_signal = False

    def _update_button_states(self, has_account: bool):
        self.btn_edit_project.setEnabled(has_account)
        self.btn_delete.setEnabled(has_account)
        self.btn_test.setEnabled(has_account)

    def current_account_id(self) -> str:
        data = self.combo_accounts.currentData()
        return str(data) if data else ""

    def current_account(self) -> Optional[GEEAccount]:
        acc_id = self.current_account_id()
        return self.manager.get_account(acc_id) if acc_id else None

    def _on_combo_changed(self, _index: int):
        if self._suppress_combo_signal:
            return
        acc_id = self.current_account_id()
        if not acc_id:
            self.account_changed.emit("")
            return

        self.manager.set_active_account_id(acc_id)
        try:
            acc = self.manager.initialize_account(acc_id)
            self._notify(
                "GeoAmbiental GEE",
                f"Cuenta activa: {acc.alias} (Proyecto: {acc.project_id}).",
                level=QGIS_INFO,
                duration=4,
            )
        except GEEAccountError as exc:
            self._notify("GeoAmbiental GEE", str(exc), level=QGIS_CRITICAL, duration=8)
        self.account_changed.emit(acc_id)

    def _set_busy(self, busy: bool):
        self.btn_add.setEnabled(not busy)
        self.combo_accounts.setEnabled(not busy)
        has_acc = bool(self.current_account_id())
        self.btn_edit_project.setEnabled(not busy and has_acc)
        self.btn_delete.setEnabled(not busy and has_acc)
        self.btn_test.setEnabled(not busy and has_acc)
        if busy:
            self.progress.show()
        else:
            self.progress.hide()

    def on_add_account(self):
        dlg = _AddAccountDialog(self)
        if not dialog_exec(dlg):
            return
        alias, project_id, email_hint = dlg.values()

        self._set_busy(True)
        self.lbl_status.setText(
            "Esperando autenticación OAuth en el navegador..."
        )
        self._auth_task = _AddAccountTask(self.manager, alias, project_id, email_hint)
        self._auth_task.taskCompleted.connect(self._on_add_finished)
        self._auth_task.taskTerminated.connect(self._on_add_finished)
        QgsApplication.taskManager().addTask(self._auth_task)

    def _on_add_finished(self):
        self._set_busy(False)
        task = self._auth_task
        self._auth_task = None
        if task is None:
            return

        if task.created_account is not None:
            self.refresh_accounts()
            self._notify(
                "Cuenta GEE añadida",
                f"Se registró '{task.created_account.alias}' correctamente.",
                level=QGIS_SUCCESS,
            )
            self.account_changed.emit(task.created_account.id)
        else:
            msg = task.error_msg or "No se pudo completar la autenticación."
            self._notify("Error al añadir cuenta", msg, level=QGIS_CRITICAL)
            QMessageBox.critical(self, "Error al añadir cuenta GEE", msg)

    def on_edit_project(self):
        acc = self.current_account()
        if acc is None:
            return
        new_project, ok = QInputDialog.getText(
            self,
            "Editar proyecto Cloud",
            f"Nuevo ID de proyecto Google Cloud para '{acc.alias}':",
            text=acc.project_id,
        )
        if not ok or not new_project.strip():
            return

        try:
            updated = self.manager.update_project(acc.id, new_project.strip())
            self.refresh_accounts()
            self._notify(
                "Proyecto actualizado",
                f"Cuenta '{updated.alias}' ahora apunta al proyecto '{updated.project_id}'.",
                level=QGIS_SUCCESS,
            )
            self.account_changed.emit(updated.id)
        except GEEAccountError as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def on_delete_account(self):
        acc = self.current_account()
        if acc is None:
            return
        reply = QMessageBox.question(
            self,
            "Confirmar eliminación",
            f"¿Eliminar la cuenta '{acc.alias}' ({acc.project_id}) y su token cifrado?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.manager.delete_account(acc.id)
        self.refresh_accounts()
        self._notify(
            "Cuenta eliminada",
            f"Se eliminó la cuenta '{acc.alias}'.",
            level=QGIS_INFO,
        )
        self.account_changed.emit(self.current_account_id())

    def on_test_connection(self):
        acc_id = self.current_account_id()
        if not acc_id:
            return
        ok, message = self.manager.test_connection(acc_id)
        if ok:
            self._notify("Conexión GEE", message, level=QGIS_SUCCESS)
        else:
            self._notify("Fallo de conexión GEE", message, level=QGIS_CRITICAL, duration=10)
            QMessageBox.warning(self, "Fallo de conexión GEE", message)


class GEEAccountsDialog(QDialog):
    """Diálogo independiente para abrir el Gestor de cuentas GEE desde el menú o barra."""

    def __init__(self, iface=None, manager: Optional[GEEAccountManager] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GeoAmbiental — Gestor de cuentas GEE")
        self.resize(580, 230)
        self.setWindowFlags(self.windowFlags() & ~WINDOW_CONTEXT_HELP_HINT)

        layout = QVBoxLayout(self)
        self.widget = GEEAccountsWidget(iface=iface, manager=manager, parent=self)
        layout.addWidget(self.widget)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_close = QPushButton("Cerrar")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)
