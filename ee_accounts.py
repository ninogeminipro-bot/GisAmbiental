# -*- coding: utf-8 -*-
"""Gestión segura de múltiples cuentas de Google Earth Engine (GEE) en QGIS.

Almacena los tokens de actualización (`refresh_token`) cifrados en `QgsAuthManager`
y guarda únicamente metadatos no sensibles en un JSON dentro del perfil de QGIS.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from qgis.core import QgsApplication, QgsAuthMethodConfig, QgsMessageLog, QgsSettings

from .utils.qt_compat import QGIS_WARNING

SETTINGS_KEY_ACTIVE_ACCOUNT = "geoambiental/active_account_id"
AUTH_METHOD_KEY = "Basic"
OAUTH_ENDPOINT = "/".join(("https://oauth2.googleapis.com", "token"))


class GEEAccountError(RuntimeError):
    """Error descriptivo en español para operaciones de cuentas y credenciales GEE."""


@dataclasses.dataclass
class GEEAccount:
    """Metadatos no sensibles de una cuenta GEE registrada."""

    id: str
    alias: str
    email: str
    project_id: str
    auth_config_id: str
    created_at: str

    def display_label(self) -> str:
        """Etiqueta legible para mostrar en el combo de cuentas."""
        email_part = self.email or "sin-correo"
        return f"{self.alias} — {email_part} ({self.project_id})"

    def to_dict(self) -> Dict[str, str]:
        """Serializa los metadatos públicos a diccionario JSON."""
        return {
            "id": self.id,
            "alias": self.alias,
            "email": self.email,
            "project_id": self.project_id,
            "auth_config_id": self.auth_config_id,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GEEAccount":
        """Reconstruye una instancia desde un diccionario JSON."""
        return cls(
            id=str(data.get("id", "")),
            alias=str(data.get("alias", "")),
            email=str(data.get("email", "")),
            project_id=str(data.get("project_id", "")),
            auth_config_id=str(data.get("auth_config_id", "")),
            created_at=str(data.get("created_at", "")),
        )


def inspect_ee_oauth_constants(ee_module: Any) -> Dict[str, Any]:
    """Verifica dinámicamente los atributos internos de `ee.oauth` en la versión instalada.

    Antes de invocar `ee.Initialize` con `google.oauth2.credentials.Credentials`,
    comprueba cómo expone la versión instalada de `earthengine-api` sus constantes
    OAuth (`TOKEN_URI`, `CLIENT_ID`, `CLIENT_SECRET`, `SCOPES`, etc.).
    """
    oauth_mod = getattr(ee_module, "oauth", None)
    if oauth_mod is None:
        raise GEEAccountError(
            "La versión instalada de 'earthengine-api' no expone el submódulo 'ee.oauth'."
        )

    token_uri = getattr(oauth_mod, "TOKEN_URI", None) or OAUTH_ENDPOINT
    client_id = getattr(oauth_mod, "CLIENT_ID", None)
    client_secret = getattr(oauth_mod, "CLIENT_SECRET", None)
    scopes = getattr(oauth_mod, "SCOPES", None)

    missing = []
    if not client_id:
        missing.append("CLIENT_ID")
    if not token_uri:
        missing.append("TOKEN_URI")
    if not scopes:
        missing.append("SCOPES")

    if missing:
        ee_ver = getattr(ee_module, "__version__", "desconocida")
        raise GEEAccountError(
            f"La versión instalada de earthengine-api ({ee_ver}) no expone los "
            f"atributos esperados en ee.oauth: {', '.join(missing)}. "
            "Actualiza earthengine-api desde 'Instalar dependencias GEE'."
        )

    if isinstance(scopes, (tuple, set)):
        scopes = list(scopes)
    elif isinstance(scopes, str):
        scopes = [scopes]

    return {
        "token_uri": str(token_uri),
        "client_id": str(client_id),
        "client_secret": str(client_secret) if client_secret else None,
        "scopes": list(scopes),
        "ee_version": getattr(ee_module, "__version__", "desconocida"),
    }


def classify_gee_error(exc: Exception) -> str:
    """Traduce errores comunes de Google Auth / Earth Engine a mensajes claros en español."""
    raw = str(exc)
    low = raw.lower()

    if any(
        k in low
        for k in (
            "invalid_grant",
            "token has been expired or revoked",
            "refresherror",
            "expired",
            "revoked",
            "invalid credentials",
            "401",
        )
    ):
        return (
            "El token de autenticación ha caducado o fue revocado.\n"
            "Vuelve a añadir o reautenticar esta cuenta en el Gestor de cuentas GEE.\n\n"
            f"Detalle técnico: {raw}"
        )

    if any(
        k in low
        for k in (
            "not registered",
            "earth engine api has not been used",
            "earthengine.googleapis.com",
            "project has not been enabled",
            "caller does not have permission",
            "project_not_found",
            "not a valid project",
        )
    ):
        return (
            "El proyecto de Google Cloud no está registrado en Earth Engine o no tiene "
            "la API 'earthengine.googleapis.com' habilitada.\n"
            "Verifica el ID del proyecto en Google Cloud Console y su registro en Earth Engine.\n\n"
            f"Detalle técnico: {raw}"
        )

    if any(
        k in low
        for k in (
            "permission_denied",
            "permission",
            "403",
            "not authorized",
            "insufficient",
            "roles/earthengine",
        )
    ):
        return (
            "Permisos insuficientes sobre el proyecto de Google Cloud seleccionado.\n"
            "Asegúrate de que tu cuenta tenga un rol válido de Earth Engine (por ejemplo, "
            "Earth Engine Resource Writer o Admin) y permisos en el destino elegido.\n\n"
            f"Detalle técnico: {raw}"
        )

    return f"Error al conectar con Google Earth Engine:\n\n{raw}"


def _resolve_ee_credentials_path(ee_module: Any) -> Path:
    """Obtiene la ruta del archivo global de credenciales de `earthengine-api` usando `pathlib`."""
    oauth_mod = getattr(ee_module, "oauth", None)
    if oauth_mod is not None and hasattr(oauth_mod, "get_credentials_path"):
        return Path(oauth_mod.get_credentials_path())
    return Path.home() / ".config" / "earthengine" / "credentials"


def _fetch_email_from_credentials(creds: Any) -> str:
    """Intenta consultar el correo de la cuenta Google autenticada sin fallar si no hay red."""
    try:
        import requests
        from google.auth.transport.requests import Request

        if not creds.valid:
            creds.refresh(Request())
        if creds.token:
            resp = requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {creds.token}"},
                timeout=15,
            )
            if resp.ok:
                email = resp.json().get("email", "")
                if email:
                    return str(email).strip()
    except Exception as exc:
        QgsMessageLog.logMessage(
            f"No se pudo consultar el correo de la cuenta Google: {exc}",
            "GeoAmbiental",
            QGIS_WARNING,
        )
    return ""


class GEEAccountManager:
    """Administra cuentas GEE, almacenamiento cifrado en `QgsAuthManager` e inicialización."""

    def __init__(self, metadata_path: Optional[Path] = None):
        self._metadata_path = Path(metadata_path) if metadata_path else self._default_metadata_path()

    @staticmethod
    def _default_metadata_path() -> Path:
        """Ruta del JSON de metadatos dentro del perfil activo de QGIS."""
        settings_dir = QgsApplication.qgisSettingsDirPath()
        base = Path(settings_dir) if settings_dir else (Path.home() / ".geoambiental")
        return base / "geoambiental" / "gee_accounts.json"

    @property
    def metadata_path(self) -> Path:
        return self._metadata_path

    def _load_raw(self) -> List[Dict[str, Any]]:
        if not self._metadata_path.exists():
            return []
        try:
            content = self._metadata_path.read_text(encoding="utf-8")
            data = json.loads(content)
            if isinstance(data, dict) and isinstance(data.get("accounts"), list):
                return data["accounts"]
            if isinstance(data, list):
                return data
        except Exception as exc:
            raise GEEAccountError(
                f"No se pudo leer el archivo de metadatos de cuentas GEE ({self._metadata_path}): {exc}"
            ) from exc
        return []

    def _save_raw(self, accounts: List[GEEAccount]) -> None:
        self._metadata_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "accounts": [acc.to_dict() for acc in accounts],
        }
        tmp_path = self._metadata_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp_path.replace(self._metadata_path)

    def list_accounts(self) -> List[GEEAccount]:
        """Retorna todas las cuentas registradas ordenadas por alias."""
        accounts = [GEEAccount.from_dict(item) for item in self._load_raw()]
        accounts.sort(key=lambda a: a.alias.lower())
        return accounts

    def get_account(self, account_id: str) -> Optional[GEEAccount]:
        """Busca una cuenta por su identificador único."""
        for acc in self.list_accounts():
            if acc.id == account_id:
                return acc
        return None

    def get_active_account_id(self) -> str:
        """Obtiene el ID de la última cuenta seleccionada desde `QgsSettings`."""
        return QgsSettings().value(SETTINGS_KEY_ACTIVE_ACCOUNT, "", type=str)

    def set_active_account_id(self, account_id: str) -> None:
        """Persiste el ID de la cuenta activa en `QgsSettings`."""
        settings = QgsSettings()
        if account_id:
            settings.setValue(SETTINGS_KEY_ACTIVE_ACCOUNT, account_id)
        else:
            settings.remove(SETTINGS_KEY_ACTIVE_ACCOUNT)

    def get_active_account(self) -> Optional[GEEAccount]:
        """Retorna la cuenta activa actual o la primera disponible si no hay selección previa."""
        accounts = self.list_accounts()
        if not accounts:
            return None
        active_id = self.get_active_account_id()
        for acc in accounts:
            if acc.id == active_id:
                return acc
        return accounts[0]

    @staticmethod
    def _auth_manager():
        am = QgsApplication.authManager()
        if am is None or am.isDisabled():
            raise GEEAccountError(
                "QgsAuthManager está deshabilitado en esta sesión de QGIS; "
                "no se pueden almacenar tokens cifrados."
            )
        return am

    def _store_refresh_token(self, alias: str, email: str, refresh_token: str) -> str:
        """Guarda el `refresh_token` cifrado en `QgsAuthManager` y devuelve el `auth_config_id`."""
        am = self._auth_manager()
        cfg = QgsAuthMethodConfig(AUTH_METHOD_KEY)
        cfg.setName(f"GeoAmbiental GEE - {alias}")
        cfg.setConfig("username", email or alias)
        cfg.setConfig("password", refresh_token)
        ok, stored_cfg = am.storeAuthenticationConfig(cfg)
        if not ok or not stored_cfg.id():
            raise GEEAccountError(
                "No se pudo guardar el refresh_token cifrado en QgsAuthManager. "
                "Verifica la contraseña maestra de autenticación de QGIS."
            )
        return stored_cfg.id()

    def _load_refresh_token(self, auth_config_id: str) -> str:
        """Recupera y descifra el `refresh_token` desde `QgsAuthManager`."""
        am = self._auth_manager()
        cfg = QgsAuthMethodConfig()
        ok, loaded_cfg = am.loadAuthenticationConfig(auth_config_id, cfg, True)
        if not ok or not loaded_cfg.isValid():
            raise GEEAccountError(
                f"No se encontró la configuración cifrada '{auth_config_id}' en QgsAuthManager."
            )
        token = loaded_cfg.config("password")
        if not token:
            raise GEEAccountError(
                "La entrada en QgsAuthManager no contiene un refresh_token válido."
            )
        return token

    def _remove_auth_config(self, auth_config_id: str) -> None:
        if not auth_config_id:
            return
        try:
            am = self._auth_manager()
            am.removeAuthenticationConfig(auth_config_id)
        except Exception as exc:
            QgsMessageLog.logMessage(
                f"No se pudo eliminar config '{auth_config_id}' en QgsAuthManager: {exc}",
                "GeoAmbiental",
                QGIS_WARNING,
            )

    def register_account_with_token(
        self,
        alias: str,
        project_id: str,
        refresh_token: str,
        email: str = "",
    ) -> GEEAccount:
        """Registra una cuenta guardando el token cifrado en QgsAuthManager y metadatos en JSON."""
        clean_alias = alias.strip()
        clean_project = project_id.strip()
        clean_email = email.strip()
        if not clean_alias:
            raise GEEAccountError("El alias de la cuenta no puede estar vacío.")
        if not clean_project:
            raise GEEAccountError("El ID del proyecto de Google Cloud no puede estar vacío.")
        if not refresh_token or not refresh_token.strip():
            raise GEEAccountError("No se obtuvo un refresh_token válido.")

        accounts = self.list_accounts()
        if any(a.alias.lower() == clean_alias.lower() for a in accounts):
            raise GEEAccountError(
                f"Ya existe una cuenta registrada con el alias '{clean_alias}'."
            )

        auth_config_id = self._store_refresh_token(
            clean_alias, clean_email, refresh_token.strip()
        )
        account = GEEAccount(
            id=uuid.uuid4().hex[:12],
            alias=clean_alias,
            email=clean_email,
            project_id=clean_project,
            auth_config_id=auth_config_id,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        accounts.append(account)
        self._save_raw(accounts)
        self.set_active_account_id(account.id)
        return account

    def authenticate_and_add_account(
        self,
        alias: str,
        project_id: str,
        email_hint: str = "",
    ) -> GEEAccount:
        """Ejecuta `ee.Authenticate` en el navegador sin alterar permanentemente las credenciales globales."""
        clean_alias = alias.strip()
        clean_project = project_id.strip()
        if not clean_alias:
            raise GEEAccountError("Debe ingresar un alias para identificar la cuenta.")
        if not clean_project:
            raise GEEAccountError("Debe ingresar el ID del proyecto de Google Cloud.")

        accounts = self.list_accounts()
        if any(a.alias.lower() == clean_alias.lower() for a in accounts):
            raise GEEAccountError(
                f"Ya existe una cuenta registrada con el alias '{clean_alias}'."
            )

        try:
            import ee
        except ImportError as exc:
            raise GEEAccountError(
                "No se encontró 'earthengine-api'. Ejecuta primero 'Instalar dependencias GEE'."
            ) from exc

        oauth_info = inspect_ee_oauth_constants(ee)
        cred_path = _resolve_ee_credentials_path(ee)
        had_existing = cred_path.exists()
        backup_bytes: Optional[bytes] = None
        if had_existing:
            backup_bytes = cred_path.read_bytes()

        refresh_token: Optional[str] = None
        detected_email = email_hint.strip()

        try:
            auth_kwargs: Dict[str, Any] = {}
            sig = inspect.signature(ee.Authenticate)
            if "auth_mode" in sig.parameters:
                auth_kwargs["auth_mode"] = "localhost"
            if "force" in sig.parameters:
                auth_kwargs["force"] = True
            if "quiet" in sig.parameters:
                auth_kwargs["quiet"] = False

            ee.Authenticate(**auth_kwargs)

            if not cred_path.exists():
                raise GEEAccountError(
                    "El flujo OAuth finalizó pero no se encontró el archivo temporal de credenciales."
                )

            raw_creds = json.loads(cred_path.read_text(encoding="utf-8"))
            refresh_token = str(raw_creds.get("refresh_token", "")).strip()
            if not refresh_token:
                raise GEEAccountError(
                    "La respuesta OAuth no incluyó un 'refresh_token'. "
                    "Intenta autenticar nuevamente aceptando acceso sin conexión."
                )

            if not detected_email:
                try:
                    from google.oauth2.credentials import Credentials

                    temp_creds = Credentials(
                        token=None,
                        refresh_token=refresh_token,
                        token_uri=oauth_info["token_uri"],
                        client_id=oauth_info["client_id"],
                        client_secret=oauth_info["client_secret"],
                        scopes=oauth_info["scopes"],
                    )
                    detected_email = _fetch_email_from_credentials(temp_creds)
                except Exception as exc:
                    QgsMessageLog.logMessage(
                        f"No se pudo detectar correo automáticamente: {exc}",
                        "GeoAmbiental",
                        QGIS_WARNING,
                    )
        finally:
            # Restaura siempre el archivo global de credenciales del usuario
            if had_existing and backup_bytes is not None:
                cred_path.parent.mkdir(parents=True, exist_ok=True)
                cred_path.write_bytes(backup_bytes)
            elif not had_existing and cred_path.exists():
                try:
                    cred_path.unlink()
                except OSError:
                    pass

        return self.register_account_with_token(
            alias=clean_alias,
            project_id=clean_project,
            refresh_token=refresh_token,
            email=detected_email,
        )

    def update_project(self, account_id: str, new_project_id: str) -> GEEAccount:
        """Actualiza el ID del proyecto Google Cloud de una cuenta existente."""
        clean_project = new_project_id.strip()
        if not clean_project:
            raise GEEAccountError("El ID del proyecto no puede estar vacío.")

        accounts = self.list_accounts()
        updated: Optional[GEEAccount] = None
        for acc in accounts:
            if acc.id == account_id:
                acc.project_id = clean_project
                updated = acc
                break

        if updated is None:
            raise GEEAccountError("La cuenta seleccionada ya no existe.")

        self._save_raw(accounts)
        return updated

    def delete_account(self, account_id: str) -> None:
        """Elimina una cuenta del JSON y borra su secreto cifrado en `QgsAuthManager`."""
        accounts = self.list_accounts()
        target = next((a for a in accounts if a.id == account_id), None)
        if target is None:
            return

        remaining = [a for a in accounts if a.id != account_id]
        self._remove_auth_config(target.auth_config_id)
        self._save_raw(remaining)

        if self.get_active_account_id() == account_id:
            self.set_active_account_id(remaining[0].id if remaining else "")

    def build_credentials(self, account: GEEAccount) -> Any:
        """Construye `google.oauth2.credentials.Credentials` desde el token cifrado."""
        try:
            import ee
        except ImportError as exc:
            raise GEEAccountError(
                "No se encontró 'earthengine-api'. Ejecuta primero 'Instalar dependencias GEE'."
            ) from exc

        try:
            from google.oauth2.credentials import Credentials
        except ImportError as exc:
            raise GEEAccountError(
                "No se encontró 'google-auth' (google.oauth2.credentials). "
                "Reinstala las dependencias GEE."
            ) from exc

        oauth_info = inspect_ee_oauth_constants(ee)
        refresh_token = self._load_refresh_token(account.auth_config_id)

        return Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=oauth_info["token_uri"],
            client_id=oauth_info["client_id"],
            client_secret=oauth_info["client_secret"],
            scopes=oauth_info["scopes"],
        )

    def initialize_account(self, account_id: Optional[str] = None) -> GEEAccount:
        """Inicializa `ee.Initialize(credentials=..., project=...)` para la cuenta indicada."""
        account = (
            self.get_account(account_id)
            if account_id
            else self.get_active_account()
        )
        if account is None:
            raise GEEAccountError(
                "No hay ninguna cuenta GEE registrada. Usa 'Añadir cuenta' para registrar una."
            )

        try:
            import ee
        except ImportError as exc:
            raise GEEAccountError(
                "No se encontró 'earthengine-api'. Ejecuta primero 'Instalar dependencias GEE'."
            ) from exc

        creds = self.build_credentials(account)
        try:
            ee.Initialize(credentials=creds, project=account.project_id)
        except Exception as exc:
            raise GEEAccountError(classify_gee_error(exc)) from exc

        self.set_active_account_id(account.id)
        return account

    def test_connection(self, account_id: Optional[str] = None) -> Tuple[bool, str]:
        """Prueba la conexión ejecutando `ee.Number(1).getInfo()` con la cuenta elegida."""
        try:
            account = self.initialize_account(account_id)
            import ee

            value = ee.Number(1).getInfo()
            if value != 1:
                return False, f"Respuesta inesperada de Earth Engine: {value}"
            return (
                True,
                f"Conexión exitosa con GEE — Cuenta '{account.alias}' "
                f"(Proyecto: {account.project_id}).",
            )
        except Exception as exc:
            if isinstance(exc, GEEAccountError):
                return False, str(exc)
            return False, classify_gee_error(exc)
