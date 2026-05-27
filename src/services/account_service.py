from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.core.account_manager import AccountSwapper
from src.core.app_version import APP_VERSION
from src.core.profile_store import utc_now_iso
from src.resources.web_locale import EN, LANGUAGES, get_web_locale
from src.services.audit_log_service import AuditLogService
from src.services.game_service import GameService
from src.services.profile_detail_service import ProfileDetailService, ProfileDetailValidationError
from src.services.security_gate import (
    ACTION_CLEAR_AUDIT_LOG,
    ACTION_LAUNCH_LOCKED_GAME,
    ACTION_LOCK_PROFILE,
    ACTION_PAIR_LOCKED_GAME,
    ACTION_TOGGLE_PROTECT_ACCOUNT_DETAIL,
    ACTION_TOGGLE_REMEMBER_PIN,
    ACTION_UNLOCK_ALL_PROFILES,
    ACTION_UNLOCK_PROFILE,
    ACTION_VIEW_PROFILE_DETAIL,
    SecurityGate,
)
from src.services.security_service import PinCooldownError, SecurityActionCooldownError, SecurityService
from src.services.session_service import SessionPreparationService
from src.services.settings_service import SettingsService
from src.services.system_service import SystemService
from src.services.transfer_service import TransferService
from src.services.update_service import UpdateService
from src.services.vault_service import (
    ActiveProfileLockError,
    VaultProfileDataAccessError,
    VaultService,
    VaultServiceError,
)


class AccountService:
    CODE_SUCCESS_SECURITY_ENABLED = "SECURITY_ENABLED"
    CODE_SUCCESS_PIN_CHANGED = "SECURITY_PIN_CHANGED"
    CODE_SUCCESS_PIN_REMOVED = "SECURITY_PIN_REMOVED"
    CODE_SUCCESS_PIN_REMEMBERED = "PIN_REMEMBERED_ENABLED"
    CODE_SUCCESS_PIN_FORGOTTEN = "PIN_REMEMBERED_DISABLED"
    CODE_SUCCESS_RECOVERY_KEY_ROTATED = "RECOVERY_KEY_ROTATED"
    CODE_SUCCESS_PIN_WAIT_CLEARED = "PIN_WAIT_CLEARED"
    CODE_SUCCESS_PROFILE_LOCKED = "PROFILE_LOCKED"
    CODE_SUCCESS_PROFILE_UNLOCKED = "PROFILE_UNLOCKED"
    CODE_SUCCESS_ALL_PROFILES_UNLOCKED = "ALL_PROFILES_UNLOCKED"
    CODE_SUCCESS_PROFILE_DETAIL_SAVED = "PROFILE_DETAIL_SAVED"
    CODE_SUCCESS_FAVORITE_ADDED = "PROFILE_FAVORITE_ADDED"
    CODE_SUCCESS_FAVORITE_REMOVED = "PROFILE_FAVORITE_REMOVED"
    CODE_SUCCESS_TRAY_MODE_ADDED = "PROFILE_TRAY_MODE_ADDED"
    CODE_SUCCESS_TRAY_MODE_REMOVED = "PROFILE_TRAY_MODE_REMOVED"
    CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_ENABLED = "ACCOUNT_DETAIL_PROTECTION_ENABLED"
    CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_DISABLED = "ACCOUNT_DETAIL_PROTECTION_DISABLED"

    CODE_ERROR_SECURITY_NOT_CONFIGURED = "SECURITY_NOT_CONFIGURED"
    CODE_ERROR_SECURITY_ALREADY_CONFIGURED = "SECURITY_ALREADY_CONFIGURED"
    CODE_ERROR_PIN_REQUIRED = "PIN_REQUIRED"
    CODE_ERROR_PIN_INVALID = "PIN_INVALID"
    CODE_ERROR_PIN_FORMAT = "PIN_FORMAT_INVALID"
    CODE_ERROR_RECOVERY_KEY_INVALID = "RECOVERY_KEY_INVALID"
    CODE_ERROR_ACTIVE_PROFILE_CANNOT_LOCK = "ACTIVE_PROFILE_CANNOT_LOCK"
    CODE_ERROR_PROFILE_LOCKED = "PROFILE_IS_LOCKED"
    CODE_ERROR_PIN_SAME_AS_CURRENT = "PIN_SAME_AS_CURRENT"
    CODE_ERROR_PIN_COOLDOWN = "PIN_COOLDOWN"
    CODE_ERROR_PIN_ENTRY_DISABLED = "PIN_ENTRY_DISABLED"
    CODE_ERROR_SECURITY_ACTION_COOLDOWN = "SECURITY_ACTION_COOLDOWN"
    CODE_ERROR_PIN_REMEMBER_DURATION = "PIN_REMEMBER_DURATION_INVALID"
    CODE_ERROR_RECOVERY_KEY_REQUIRED = "RECOVERY_KEY_REQUIRED"
    CODE_ERROR_DETAIL_NOTES = "DETAIL_NOTES_INVALID"
    CODE_ERROR_DETAIL_TAGS = "DETAIL_TAGS_INVALID"
    CODE_ERROR_DETAIL_DESCRIPTION = "DETAIL_DESCRIPTION_INVALID"
    CODE_ERROR_DETAIL_TEXT = "DETAIL_TEXT_INVALID"
    CODE_ERROR_TRAY_MODE_LIMIT = "TRAY_MODE_LIMIT_REACHED"
    CODE_ERROR_UPDATE_NOT_CONFIGURED = "UPDATE_NOT_CONFIGURED"
    CODE_ERROR_UPDATE_CHECK_FAILED = "UPDATE_CHECK_FAILED"
    CODE_ERROR_UPDATE_RELEASE_ASSET_MISSING = "UPDATE_RELEASE_ASSET_MISSING"
    CODE_ERROR_UPDATE_APPLY_UNSUPPORTED = "UPDATE_APPLY_UNSUPPORTED"
    CODE_ERROR_UPDATE_DOWNLOAD_FAILED = "UPDATE_DOWNLOAD_FAILED"
    CODE_ERROR_GAME_PIN_REQUIRED = "GAME_PIN_REQUIRED"

    MESSAGE_MAP = {
        AccountSwapper.CODE_SUCCESS_PROFILE_SAVED: "toast_profile_saved",
        AccountSwapper.CODE_SUCCESS_PROFILE_UPDATED: "toast_profile_updated",
        AccountSwapper.CODE_SUCCESS_PROFILE_DELETED: "toast_profile_deleted",
        AccountSwapper.CODE_SUCCESS_PROFILE_RENAMED: "toast_profile_renamed",
        AccountSwapper.CODE_SUCCESS_PROFILE_ORDER_UPDATED: "toast_profile_order_saved",
        AccountSwapper.CODE_SUCCESS_SWITCHED: "toast_profile_switched",
        AccountSwapper.CODE_SUCCESS_PREPARED: "toast_new_login_ready",
        AccountSwapper.CODE_SUCCESS_SYNCED: "toast_sync_complete",
        AccountSwapper.CODE_ERROR_NAME_EMPTY: "error_name_empty",
        AccountSwapper.CODE_ERROR_NAME_INVALID_CHARACTERS: "error_name_invalid_characters",
        AccountSwapper.CODE_ERROR_NAME_LENGTH: "error_name_length",
        AccountSwapper.CODE_ERROR_NAME_TAKEN: "error_name_taken",
        AccountSwapper.CODE_ERROR_EPIC_NOT_INSTALLED: "error_epic_not_installed",
        AccountSwapper.CODE_ERROR_NOT_LOGGED_IN: "error_not_logged_in",
        AccountSwapper.CODE_ERROR_SESSION_NOT_FOUND: "error_session_not_found",
        AccountSwapper.CODE_ERROR_PROFILE_NOT_FOUND: "error_profile_not_found",
        AccountSwapper.CODE_ERROR_ACCOUNT_EXISTS: "error_account_exists",
        AccountSwapper.CODE_ERROR_PERMISSION_DENIED: "error_permission_denied",
        AccountSwapper.CODE_ERROR_PROCESS_RUNNING: "error_process_running",
        AccountSwapper.CODE_ERROR_SYNC_FAILED: "error_active_sync_failed",
        AccountSwapper.CODE_ERROR_SYNC_ONLY_ACTIVE: "toast_sync_only_active_profile",
        AccountSwapper.CODE_ERROR_LAUNCHER_NOT_FOUND: "error_launcher_not_found",
        AccountSwapper.CODE_ERROR_INVALID_REFERENCE: "error_invalid_profile_reference",
        AccountSwapper.CODE_ERROR_INVALID_PROFILE_ORDER: "error_profile_order_invalid",
        AccountSwapper.CODE_ERROR_UNKNOWN: "error_unknown",
        TransferService.CODE_SUCCESS_EXPORTED: "toast_export_complete",
        TransferService.CODE_SUCCESS_IMPORTED: "toast_import_complete",
        TransferService.CODE_ERROR_PASSWORD_REQUIRED: "error_password_required",
        TransferService.CODE_ERROR_PACKAGE_REQUIRED: "error_package_required",
        TransferService.CODE_ERROR_DESTINATION_REQUIRED: "error_export_destination_required",
        TransferService.CODE_ERROR_IMPORT_PASSWORD: "error_import_password",
        TransferService.CODE_ERROR_IMPORT_MANIFEST: "error_import_manifest",
        TransferService.CODE_ERROR_IMPORT_ACCOUNT_CONFLICT: "error_import_conflict_account",
        TransferService.CODE_ERROR_DEPENDENCY_MISSING: "error_dependency_missing",
        TransferService.CODE_ERROR_PROFILE_NOT_FOUND: "error_profile_not_found",
        TransferService.CODE_ERROR_PROFILE_LOCKED: "error_profile_locked_export",
        TransferService.CODE_ERROR_PACKAGE_TOO_LARGE: "error_package_too_large",
        TransferService.CODE_ERROR_PASSWORD_WEAK: "error_export_password_weak",
        TransferService.CODE_ERROR_UNKNOWN: "error_unknown",
        CODE_SUCCESS_SECURITY_ENABLED: "toast_security_enabled",
        CODE_SUCCESS_PIN_CHANGED: "toast_security_pin_changed",
        CODE_SUCCESS_PIN_REMOVED: "toast_security_pin_removed",
        CODE_SUCCESS_PIN_REMEMBERED: "toast_pin_remember_enabled",
        CODE_SUCCESS_PIN_FORGOTTEN: "toast_pin_remember_disabled",
        CODE_SUCCESS_RECOVERY_KEY_ROTATED: "toast_recovery_key_rotated",
        CODE_SUCCESS_PIN_WAIT_CLEARED: "toast_pin_wait_cleared",
        CODE_SUCCESS_PROFILE_LOCKED: "toast_profile_locked",
        CODE_SUCCESS_PROFILE_UNLOCKED: "toast_profile_unlocked",
        CODE_SUCCESS_ALL_PROFILES_UNLOCKED: "toast_all_locks_removed",
        CODE_SUCCESS_PROFILE_DETAIL_SAVED: "toast_profile_detail_saved",
        CODE_SUCCESS_FAVORITE_ADDED: "toast_favorite_added",
        CODE_SUCCESS_FAVORITE_REMOVED: "toast_favorite_removed",
        CODE_SUCCESS_TRAY_MODE_ADDED: "toast_tray_mode_added",
        CODE_SUCCESS_TRAY_MODE_REMOVED: "toast_tray_mode_removed",
        CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_ENABLED: "toast_account_detail_protection_enabled",
        CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_DISABLED: "toast_account_detail_protection_disabled",
        CODE_ERROR_SECURITY_NOT_CONFIGURED: "error_security_not_configured",
        CODE_ERROR_SECURITY_ALREADY_CONFIGURED: "error_security_already_configured",
        CODE_ERROR_PIN_REQUIRED: "error_pin_required",
        CODE_ERROR_PIN_INVALID: "error_pin_invalid",
        CODE_ERROR_PIN_FORMAT: "error_pin_format",
        CODE_ERROR_RECOVERY_KEY_INVALID: "error_recovery_key_invalid",
        CODE_ERROR_ACTIVE_PROFILE_CANNOT_LOCK: "error_active_profile_cannot_lock",
        CODE_ERROR_PROFILE_LOCKED: "error_profile_locked",
        CODE_ERROR_PIN_SAME_AS_CURRENT: "error_pin_same_as_current",
        CODE_ERROR_PIN_COOLDOWN: "error_pin_cooldown",
        CODE_ERROR_PIN_ENTRY_DISABLED: "error_pin_entry_disabled",
        CODE_ERROR_SECURITY_ACTION_COOLDOWN: "error_security_action_cooldown",
        CODE_ERROR_PIN_REMEMBER_DURATION: "error_pin_remember_duration",
        CODE_ERROR_RECOVERY_KEY_REQUIRED: "error_recovery_key_required",
        CODE_ERROR_DETAIL_NOTES: "error_detail_notes_invalid",
        CODE_ERROR_DETAIL_TAGS: "error_detail_tags_invalid",
        CODE_ERROR_DETAIL_DESCRIPTION: "error_detail_description_invalid",
        CODE_ERROR_DETAIL_TEXT: "error_detail_text_invalid",
        CODE_ERROR_TRAY_MODE_LIMIT: "error_tray_mode_limit",
        CODE_ERROR_UPDATE_NOT_CONFIGURED: "error_update_not_configured",
        CODE_ERROR_UPDATE_CHECK_FAILED: "error_update_check_failed",
        CODE_ERROR_UPDATE_RELEASE_ASSET_MISSING: "error_update_release_asset_missing",
        CODE_ERROR_UPDATE_APPLY_UNSUPPORTED: "error_update_apply_unsupported",
        CODE_ERROR_UPDATE_DOWNLOAD_FAILED: "error_update_download_failed",
        GameService.CODE_SUCCESS_GAME_ADDED: "toast_game_added",
        GameService.CODE_SUCCESS_GAME_REMOVED: "toast_game_removed",
        GameService.CODE_SUCCESS_GAME_PAIRING_SAVED: "toast_game_pairing_saved",
        GameService.CODE_SUCCESS_GAME_LAUNCHED: "toast_game_launch_started",
        GameService.CODE_ERROR_GAME_NOT_FOUND: "error_game_not_found",
        GameService.CODE_ERROR_GAME_FOLDER_REQUIRED: "error_game_folder_required",
        GameService.CODE_ERROR_GAME_INVALID_FOLDER: "error_game_invalid_folder",
        GameService.CODE_ERROR_GAME_MANIFEST_MISMATCH: "error_game_manifest_mismatch",
        GameService.CODE_ERROR_GAME_PAIRING_REQUIRED: "error_game_pairing_required",
        GameService.CODE_ERROR_GAME_PROFILE_SELECTION_REQUIRED: "error_game_profile_selection_required",
        GameService.CODE_ERROR_GAME_PROFILE_NOT_PAIRED: "error_game_profile_not_paired",
        GameService.CODE_ERROR_GAME_PIN_REQUIRED: "error_pin_required",
        GameService.CODE_ERROR_GAME_EPIC_CONFIRM_REQUIRED: "error_game_epic_confirm_required",
        GameService.CODE_ERROR_GAME_LAUNCH_FAILED: "error_game_launch_failed",
    }

    def __init__(
        self,
        swapper: AccountSwapper,
        settings_service: SettingsService,
        session_service: SessionPreparationService,
        transfer_service: TransferService,
        system_service: SystemService,
        game_service: GameService,
        profile_detail_service: ProfileDetailService,
        security_service: SecurityService,
        vault_service: VaultService,
        security_gate: SecurityGate,
        audit_log_service: AuditLogService,
        update_service: UpdateService,
    ):
        self.swapper = swapper
        self.settings_service = settings_service
        self.session_service = session_service
        self.transfer_service = transfer_service
        self.system_service = system_service
        self.game_service = game_service
        self.profile_detail_service = profile_detail_service
        self.security_service = security_service
        self.vault_service = vault_service
        self.security_gate = security_gate
        self.audit_log_service = audit_log_service
        self.update_service = update_service
        self._audit_log_clear_granted_until: Optional[datetime] = None
        self._protected_data_granted_until: Optional[datetime] = None
        self._protected_data_master_key: Optional[bytes] = None

    def _locale(self):
        settings = self.settings_service.get_settings()
        return get_web_locale(settings.get("language", "EN"))

    def _text(self, key: str, **kwargs) -> str:
        locale = self._locale()
        template = locale.get(key) or EN.get(key) or key
        return template.format(**kwargs)

    def _message_for_code(self, code: str, **kwargs) -> str:
        key = self.MESSAGE_MAP.get(code, "error_unknown")
        return self._text(key, **kwargs)

    def _format_duration(self, seconds: int) -> str:
        total_seconds = max(1, int(seconds))
        language = self.settings_service.get_settings().get("language", "EN")
        if total_seconds < 60:
            if language == "TR":
                return f"{total_seconds} saniye"
            return f"{total_seconds} second" + ("" if total_seconds == 1 else "s")
        minutes, remaining_seconds = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        parts = []
        if language == "TR":
            if hours:
                parts.append(f"{hours} saat")
            if minutes:
                parts.append(f"{minutes} dakika")
            if remaining_seconds and not hours:
                parts.append(f"{remaining_seconds} saniye")
        else:
            if hours:
                parts.append(f"{hours} hour" + ("" if hours == 1 else "s"))
            if minutes:
                parts.append(f"{minutes} minute" + ("" if minutes == 1 else "s"))
            if remaining_seconds and not hours:
                parts.append(f"{remaining_seconds} second" + ("" if remaining_seconds == 1 else "s"))
        return " ".join(parts) if parts else ("1 saniye" if language == "TR" else "1 second")

    def _format_lockout_duration(self, seconds: int) -> str:
        total_minutes = max(1, int((max(1, int(seconds)) + 59) // 60))
        language = self.settings_service.get_settings().get("language", "EN")
        hours, minutes = divmod(total_minutes, 60)
        parts = []
        if language == "TR":
            if hours:
                parts.append(f"{hours} saat")
            if minutes:
                parts.append(f"{minutes} dakika")
            if not parts:
                parts.append("1 dakika")
        else:
            if hours:
                parts.append(f"{hours} hour" + ("" if hours == 1 else "s"))
            if minutes:
                parts.append(f"{minutes} minute" + ("" if minutes == 1 else "s"))
            if not parts:
                parts.append("1 minute")
        return " ".join(parts)

    def _serialize_profile(
        self,
        profile: Dict,
        detail_summary: Optional[Dict[str, Any]] = None,
        active_profile_id: Optional[str] = None,
        session_bound_profile_ids: Optional[set] = None,
    ) -> Dict:
        if active_profile_id is None:
            active_profile_id = self.swapper.get_active_profile_id()
        session_bound_profile_ids = session_bound_profile_ids or set()
        detail_summary = detail_summary or {}
        return {
            "id": profile["id"],
            "display_name": profile["display_name"],
            "normalized_name": profile["normalized_name"],
            "account_id": profile.get("account_id"),
            "created_at": profile["created_at"],
            "updated_at": profile["updated_at"],
            "last_synced_at": profile.get("last_synced_at"),
            "last_used_at": profile.get("last_used_at"),
            "last_switched_at": profile.get("last_switched_at"),
            "is_locked": bool(profile.get("is_locked", False)),
            "manual_order": profile.get("manual_order", -1),
            "schema_version": profile.get("schema_version"),
            "is_favorite": bool(detail_summary.get("is_favorite", False)),
            "favorite_marked_at": detail_summary.get("favorite_marked_at"),
            "is_tray_mode": bool(detail_summary.get("is_tray_enabled", False)),
            "tray_marked_at": detail_summary.get("tray_marked_at"),
            "tags": list(detail_summary.get("tags") or []),
            "custom_description": str(detail_summary.get("custom_description") or ""),
            "is_active": profile["id"] == active_profile_id,
            "is_session_bound": profile["id"] in session_bound_profile_ids,
        }

    def _build_state(self) -> Dict:
        settings = self.settings_service.get_settings()
        locale = self._locale()
        active_profile_id = self.swapper.get_active_profile_id()
        session_candidate_profile_id = self.swapper.get_session_candidate_profile_id()
        session_bound_profile_ids = set(self.swapper.get_session_bound_profile_ids())
        last_prepared_or_switched_profile_id = self.swapper.get_last_prepared_or_switched_profile_id()
        locked_session_conflict_profile_id = self.swapper.get_locked_session_conflict_profile_id()
        locked_session_conflict_profile = (
            self.swapper.store.load_profile(locked_session_conflict_profile_id)
            if locked_session_conflict_profile_id else None
        )
        profiles_data = self.swapper.list_profiles_data()
        detail_summaries = self.profile_detail_service.favorite_summary_map(
            [profile["id"] for profile in profiles_data]
        )
        profiles = [
            self._serialize_profile(
                profile,
                detail_summaries.get(profile["id"]),
                active_profile_id,
                session_bound_profile_ids,
            )
            for profile in profiles_data
        ]
        locked_profile_count = sum(1 for profile in profiles if profile.get("is_locked"))
        security_status = self.security_service.get_status()
        pin_lockout_remaining_seconds = int(security_status.get("pin_lockout_remaining_seconds", 0) or 0)
        pin_entry_disabled = bool(security_status.get("pin_entry_disabled")) or pin_lockout_remaining_seconds > 0

        return {
            "app": {
                "title": locale.get("app_title", EN["app_title"]),
                "version": APP_VERSION,
                "version_display": f"v{APP_VERSION}",
                "epic_running": self.swapper.is_epic_running(),
                "epic_installed": self.swapper.is_epic_installed(),
                "active_profile_id": active_profile_id,
                "verified_active_profile_id": active_profile_id,
                "has_verified_session": bool(active_profile_id),
                "session_candidate_profile_id": session_candidate_profile_id,
                "last_prepared_or_switched_profile_id": last_prepared_or_switched_profile_id,
                "session_bound_profile_ids": sorted(session_bound_profile_ids),
                "has_locked_session_conflict": bool(locked_session_conflict_profile_id),
                "locked_session_conflict_profile_id": locked_session_conflict_profile_id,
                "webview2": self.system_service.get_webview2_status(),
                "update": self.update_service.get_public_state(),
            },
            "settings": settings,
            "profiles": profiles,
            "locale": locale,
            "languages": [{"code": code, "label": label} for code, label in LANGUAGES.items()],
            "security": {
                **security_status,
                "pin_entry_disabled": pin_entry_disabled,
                "pin_recovery_required": False,
                "locked_profile_count": locked_profile_count,
                "has_locked_session_conflict": bool(locked_session_conflict_profile_id),
                "locked_session_conflict_profile_id": locked_session_conflict_profile_id,
                "locked_session_conflict_profile_name": (
                    locked_session_conflict_profile.display_name if locked_session_conflict_profile else ""
                ),
                "pin_lockout_message": self._text(
                    "error_pin_cooldown",
                    duration=self._format_lockout_duration(pin_lockout_remaining_seconds),
                ) if pin_lockout_remaining_seconds > 0 else "",
            },
        }

    def _response(
        self,
        ok: bool,
        code: str,
        data: Optional[Dict] = None,
        message_html: str = "",
        **message_kwargs,
    ) -> Dict:
        payload = {"ok": ok, "code": code, "message": self._message_for_code(code, **message_kwargs)}
        payload["state"] = self._build_state()
        if data:
            payload["data"] = data
        if message_html:
            payload["message_html"] = message_html
        return payload

    def _normalize_optional_pin(self, pin: str) -> Optional[str]:
        normalized = str(pin or "").strip()
        return normalized or None

    def _is_account_detail_protection_enabled(self) -> bool:
        return bool(self.settings_service.get_settings().get("protect_account_detail")) and self.security_service.is_configured()

    def _authorize_security_action(self, action: str, pin: str = "") -> Optional[Dict]:
        decision = self.security_gate.evaluate(action)
        if not decision.allowed:
            return self._security_reason_response(decision.reason)
        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)
        if not decision.requires_pin:
            return None
        try:
            self.security_service.resolve_master_key(pin=normalized_pin, allow_session=False)
            return None
        except Exception as exc:
            return self._security_error_response(exc)

    def _resolve_authorized_master_key(self, action: str, pin: str = "") -> Tuple[Optional[bytes], Optional[Dict]]:
        decision = self.security_gate.evaluate(action)
        if not decision.allowed:
            return None, self._security_reason_response(decision.reason)
        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return None, self._response(False, self.CODE_ERROR_PIN_REQUIRED)
        try:
            if decision.requires_pin:
                return self.security_service.resolve_master_key(pin=normalized_pin, allow_session=False), None
            return self.security_service.resolve_master_key(allow_session=True), None
        except Exception as exc:
            return None, self._security_error_response(exc)

    def _profile_ids_include_locked(self, profile_ids: List[str]) -> bool:
        for profile_id in list(profile_ids or []):
            profile = self.swapper.store.resolve_profile(profile_id)
            if profile is not None and bool(profile.is_locked):
                return True
        return False

    def _locked_profile_ids(self, profile_ids: List[str]) -> List[str]:
        locked_ids: List[str] = []
        for profile_id in list(profile_ids or []):
            profile = self.swapper.store.resolve_profile(profile_id)
            if profile is not None and bool(profile.is_locked):
                locked_ids.append(profile.id)
        return sorted(set(locked_ids))

    def _pairing_update_touches_locked_profile(
        self,
        current_pairing: Dict[str, Any],
        next_profile_ids: List[str],
        next_default_profile_id: Optional[str],
        next_launch_mode: str,
    ) -> bool:
        current_profile_ids = list((current_pairing or {}).get("profile_ids") or [])
        current_locked_ids = self._locked_profile_ids(current_profile_ids)
        next_locked_ids = self._locked_profile_ids(next_profile_ids)
        if current_locked_ids != next_locked_ids:
            return True
        if not current_locked_ids:
            return False

        current_default_profile_id = str((current_pairing or {}).get("default_profile_id") or "").strip() or None
        current_default_locked = current_default_profile_id in current_locked_ids if current_default_profile_id else False
        next_default_locked = next_default_profile_id in next_locked_ids if next_default_profile_id else False
        if current_default_locked != next_default_locked:
            return True
        if current_default_locked and next_default_locked and current_default_profile_id != next_default_profile_id:
            return True
        current_launch_mode = str((current_pairing or {}).get("launch_mode") or "").strip().lower()
        if current_launch_mode != GameService.LAUNCH_MODE_ASK:
            current_launch_mode = GameService.LAUNCH_MODE_AUTO
        normalized_next_launch_mode = str(next_launch_mode or "").strip().lower()
        if normalized_next_launch_mode != GameService.LAUNCH_MODE_ASK:
            normalized_next_launch_mode = GameService.LAUNCH_MODE_AUTO
        if current_launch_mode != normalized_next_launch_mode:
            return True
        return False

    def _detail_error_response(self, exc: Exception) -> Dict:
        if isinstance(exc, FileNotFoundError):
            return self._response(False, AccountSwapper.CODE_ERROR_PROFILE_NOT_FOUND)
        if isinstance(exc, ProfileDetailValidationError):
            message = str(exc)
            if "DETAIL_NOTE" in message:
                return self._response(False, self.CODE_ERROR_DETAIL_NOTES)
            if "DETAIL_TAG" in message:
                return self._response(False, self.CODE_ERROR_DETAIL_TAGS)
            if "DETAIL_DESCRIPTION" in message:
                return self._response(False, self.CODE_ERROR_DETAIL_DESCRIPTION)
            return self._response(False, self.CODE_ERROR_DETAIL_TEXT)
        return self._response(False, AccountSwapper.CODE_ERROR_UNKNOWN)

    def _security_reason_response(self, reason: str) -> Dict:
        if reason == "security_not_configured":
            return self._response(False, self.CODE_ERROR_SECURITY_NOT_CONFIGURED)
        if reason == "active_profile_cannot_lock":
            return self._response(False, self.CODE_ERROR_ACTIVE_PROFILE_CANNOT_LOCK)
        return self._response(False, AccountSwapper.CODE_ERROR_UNKNOWN)

    def _security_error_response(self, exc: Exception) -> Dict:
        if isinstance(exc, ActiveProfileLockError):
            return self._response(False, self.CODE_ERROR_ACTIVE_PROFILE_CANNOT_LOCK)
        if isinstance(exc, VaultProfileDataAccessError):
            return self._response(False, AccountSwapper.CODE_ERROR_PERMISSION_DENIED)
        if isinstance(exc, PinCooldownError):
            return self._response(
                False,
                self.CODE_ERROR_PIN_COOLDOWN,
                data={
                    "remaining_seconds": exc.remaining_seconds,
                    "failed_attempts": exc.failed_attempts,
                    "locked_until": exc.locked_until_iso,
                    "pin_entry_disabled": exc.pin_entry_disabled,
                    "recovery_required": exc.recovery_required,
                },
                duration=self._format_lockout_duration(exc.remaining_seconds) if exc.remaining_seconds > 0 else "",
            )
        if isinstance(exc, SecurityActionCooldownError):
            duration = self._format_duration(exc.remaining_seconds)
            return self._response(
                False,
                self.CODE_ERROR_SECURITY_ACTION_COOLDOWN,
                data={
                    "remaining_seconds": exc.remaining_seconds,
                    "action_type": exc.action_type,
                },
                message_html=self._text(
                    "error_security_action_cooldown_html",
                    duration=f"<strong>{duration}</strong>",
                ),
                duration=duration,
            )
        if isinstance(exc, PermissionError):
            return self._response(False, AccountSwapper.CODE_ERROR_PERMISSION_DENIED)
        if isinstance(exc, ValueError):
            message = str(exc)
            if "different from current PIN" in message:
                return self._response(False, self.CODE_ERROR_PIN_SAME_AS_CURRENT)
            if "4 or 6 digits" in message:
                return self._response(False, self.CODE_ERROR_PIN_FORMAT)
            if "Recovery key format is invalid" in message:
                return self._response(False, self.CODE_ERROR_RECOVERY_KEY_INVALID)
            if "already configured" in message:
                return self._response(False, self.CODE_ERROR_SECURITY_ALREADY_CONFIGURED)
            if "not configured" in message:
                return self._response(False, self.CODE_ERROR_SECURITY_NOT_CONFIGURED)
            if "Remember PIN duration is invalid" in message:
                return self._response(False, self.CODE_ERROR_PIN_REMEMBER_DURATION)
            if "Recovery key is required" in message:
                return self._response(False, self.CODE_ERROR_RECOVERY_KEY_REQUIRED)
            if "decrypt" in message:
                return self._response(False, self.CODE_ERROR_PIN_INVALID)
            return self._response(False, self.CODE_ERROR_PIN_INVALID)
        if isinstance(exc, VaultServiceError):
            return self._response(False, AccountSwapper.CODE_ERROR_UNKNOWN)
        return self._response(False, AccountSwapper.CODE_ERROR_UNKNOWN)

    def _resolve_profile_or_response(self, profile_id: str):
        profile = self.swapper._resolve_profile(profile_id)
        if profile is None:
            return None, self._response(False, AccountSwapper.CODE_ERROR_PROFILE_NOT_FOUND)
        return profile, None

    def _audit_record(
        self,
        action_type: str,
        *,
        profile_id: Optional[str] = None,
        account_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        try:
            self.audit_log_service.record(
                action_type,
                profile_id=profile_id,
                account_id=account_id,
                payload=payload,
            )
        except Exception:
            pass

    def _grant_audit_log_clear(self, seconds: int = 30) -> None:
        self._audit_log_clear_granted_until = datetime.now(timezone.utc) + timedelta(seconds=max(5, int(seconds)))

    def _has_audit_log_clear_grant(self) -> bool:
        if self._audit_log_clear_granted_until is None:
            return False
        return datetime.now(timezone.utc) <= self._audit_log_clear_granted_until

    def _clear_audit_log_clear_grant(self) -> None:
        self._audit_log_clear_granted_until = None

    def _grant_protected_data_access(self, master_key: bytes, seconds: int = 180) -> None:
        self._protected_data_master_key = bytes(master_key)
        self._protected_data_granted_until = datetime.now(timezone.utc) + timedelta(seconds=max(30, int(seconds)))

    def _get_protected_data_master_key(self) -> Optional[bytes]:
        if self._protected_data_granted_until is None or self._protected_data_master_key is None:
            return None
        if datetime.now(timezone.utc) > self._protected_data_granted_until:
            self._clear_protected_data_grant()
            return None
        return bytes(self._protected_data_master_key)

    def _clear_protected_data_grant(self) -> None:
        self._protected_data_granted_until = None
        self._protected_data_master_key = None

    def _audit_item_message(self, item: Dict[str, Any]) -> str:
        action_type = str(item.get("action_type") or "").strip()
        payload = dict(item.get("payload") or {})
        profile_name = str(payload.get("profile_name") or "").strip() or self._text("label_not_available")
        new_name = str(payload.get("new_name") or "").strip() or self._text("label_not_available")
        from_name = str(payload.get("from_name") or "").strip()
        imported_count = int(payload.get("imported_count", 0) or 0)
        skipped_count = int(payload.get("skipped_count", 0) or 0)
        count = int(payload.get("count", 0) or 0)

        if action_type == AuditLogService.ACTION_PIN_ENABLED:
            return self._text("audit_pin_protection_enabled")
        if action_type == AuditLogService.ACTION_PIN_DISABLED:
            return self._text("audit_pin_protection_disabled")
        if action_type == AuditLogService.ACTION_PIN_CHANGED:
            return self._text("audit_pin_changed")
        if action_type == AuditLogService.ACTION_PIN_REMEMBER_ENABLED:
            return self._text("audit_pin_remember_enabled")
        if action_type == AuditLogService.ACTION_PIN_REMEMBER_DISABLED:
            return self._text("audit_pin_remember_disabled")
        if action_type == AuditLogService.ACTION_UNLOCK_ALL:
            return self._text("audit_unlock_all_profiles")
        if action_type == AuditLogService.ACTION_PROFILE_SAVED:
            return self._text("audit_profile_saved", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_SWITCHED:
            if from_name:
                return self._text(
                    "audit_profile_switched_from_to",
                    from_name=from_name,
                    to_name=profile_name,
                )
            return self._text("audit_profile_switched_to", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_LOCKED:
            return self._text("audit_profile_locked", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_UNLOCKED:
            return self._text("audit_profile_unlocked", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_DELETED:
            return self._text("audit_profile_deleted", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_FAVORITE_CHANGED:
            return self._text(
                "audit_profile_favorite_changed",
                profile_name=profile_name,
                state=self._text("audit_state_added" if bool(payload.get("enabled")) else "audit_state_removed"),
            )
        if action_type == AuditLogService.ACTION_PROFILE_RENAMED:
            return self._text(
                "audit_profile_renamed",
                profile_name=profile_name,
                new_name=new_name,
            )
        if action_type == AuditLogService.ACTION_PROFILE_TAGS_UPDATED:
            return self._text("audit_profile_tags_updated", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILE_ABOUT_UPDATED:
            return self._text("audit_profile_about_updated", profile_name=profile_name)
        if action_type == AuditLogService.ACTION_PROFILES_EXPORTED:
            return self._text("audit_profiles_exported", count=count)
        if action_type == AuditLogService.ACTION_PROFILES_IMPORTED:
            if skipped_count > 0:
                return self._text(
                    "audit_profiles_imported_with_skipped",
                    imported=imported_count,
                    skipped=skipped_count,
                )
            return self._text("audit_profiles_imported", imported=imported_count)
        return self._text("label_not_available")

    def _audit_log_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        timestamp = str(item.get("updated_at") or item.get("created_at") or utc_now_iso())
        return {
            "id": item.get("id"),
            "action_type": item.get("action_type"),
            "message": self._audit_item_message(item),
            "timestamp": timestamp,
            "created_at": item.get("created_at"),
            "updated_at": item.get("updated_at"),
            "payload": dict(item.get("payload") or {}),
        }

    def get_app_state(self) -> Dict:
        return self._build_state()

    def check_unsaved_current_session(self) -> Dict:
        account_id = self.swapper.get_current_session_candidate_account_id()
        saved_profile = self.swapper.store.find_by_account_id(account_id) if account_id else None
        return {
            "ok": True,
            "data": {
                "current_session_account_id": account_id,
                "saved_profile_id": saved_profile.id if saved_profile else None,
                "has_unsaved_session": bool(account_id and saved_profile is None),
            },
        }

    def list_profiles(self) -> Dict:
        return {
            "ok": True,
            "message": self._text("action_refresh"),
            "state": self._build_state(),
        }

    def get_installed_games(self, force_refresh: bool = False) -> Dict:
        return {
            "ok": True,
            "code": GameService.CODE_SUCCESS_GAMES_LISTED,
            "message": "",
            "data": {
                "games": self.game_service.get_installed_games(force_refresh=bool(force_refresh)),
            },
            "state": self._build_state(),
        }

    def add_custom_game(self, directory_path: str) -> Dict:
        success, code, games, matched_game = self.game_service.add_custom_game(directory_path)
        if success:
            return self._response(True, code, data={"games": games, "game": matched_game})
        return self._response(False, code, data={"games": games})

    def remove_custom_game(self, directory_path: str) -> Dict:
        success, code, games = self.game_service.remove_custom_game(directory_path)
        if success:
            return self._response(True, code, data={"games": games})
        return self._response(False, code, data={"games": games})

    def pair_game(
        self,
        app_name: str,
        profile_ids: List[str],
        default_profile_id: Optional[str] = None,
        pin: str = "",
    ) -> Dict:
        def silent_response(code: str, data: Optional[Dict[str, Any]] = None) -> Dict:
            return {
                "ok": False,
                "code": code,
                "message": "",
                "data": data or {},
                "state": self._build_state(),
            }

        normalized_profile_ids = [str(profile_id or "").strip() for profile_id in list(profile_ids or []) if str(profile_id or "").strip()]
        normalized_default_profile_id = str(default_profile_id or "").strip() or None
        next_launch_mode = GameService.LAUNCH_MODE_AUTO
        if normalized_default_profile_id == GameService.ASK_EVERY_TIME_SENTINEL:
            next_launch_mode = GameService.LAUNCH_MODE_ASK
        current_game = next(
            (
                game
                for game in self.game_service.get_installed_games(force_refresh=False)
                if str(game.get("app_name") or "").strip() == str(app_name or "").strip()
            ),
            None,
        )
        current_pairing = dict((current_game or {}).get("pairing") or {})
        if self._pairing_update_touches_locked_profile(current_pairing, normalized_profile_ids, normalized_default_profile_id, next_launch_mode):
            auth_error = self._authorize_security_action(ACTION_PAIR_LOCKED_GAME, pin)
            if auth_error:
                if auth_error.get("code") == self.CODE_ERROR_PIN_REQUIRED:
                    return silent_response(self.CODE_ERROR_PIN_REQUIRED)
                return auth_error
        success, code, games, pairing = self.game_service.pair_game(app_name, normalized_profile_ids, normalized_default_profile_id)
        if success:
            return self._response(True, code, data={"games": games, "pairing": pairing})
        return self._response(False, code, data={"games": games})

    def launch_game(
        self,
        app_name: str,
        profile_id: str = "",
        pin: str = "",
        confirm_close_running_epic: bool = False,
    ) -> Dict:
        def build_result_payload(success: bool, code: str, data: Optional[Dict[str, Any]]) -> Dict:
            return self._response(success, code, data=data or {})

        def build_silent_control_payload(code: str, data: Optional[Dict[str, Any]]) -> Dict:
            return {
                "ok": False,
                "code": code,
                "message": "",
                "data": data or {},
                "state": self._build_state(),
            }

        success, code, data = self.game_service.launch_game(
            app_name,
            profile_id,
            master_key=None,
            confirm_close_running_epic=bool(confirm_close_running_epic),
        )
        if success:
            return build_result_payload(True, code, data)
        if code in (
            GameService.CODE_ERROR_GAME_PROFILE_SELECTION_REQUIRED,
            GameService.CODE_ERROR_GAME_EPIC_CONFIRM_REQUIRED,
        ):
            return build_silent_control_payload(code, data)
        if code != GameService.CODE_ERROR_GAME_PIN_REQUIRED:
            return build_result_payload(False, code, data)

        master_key, auth_error = self._resolve_authorized_master_key(ACTION_LAUNCH_LOCKED_GAME, pin)
        if auth_error:
            if auth_error.get("code") == self.CODE_ERROR_PIN_REQUIRED:
                return build_silent_control_payload(GameService.CODE_ERROR_GAME_PIN_REQUIRED, data)
            auth_error.setdefault("data", data or {})
            return auth_error

        retry_success, retry_code, retry_data = self.game_service.launch_game(
            app_name,
            profile_id,
            master_key=master_key,
            confirm_close_running_epic=bool(confirm_close_running_epic),
        )
        return build_result_payload(retry_success, retry_code, retry_data)

    def save_current_profile(self, display_name: str) -> Dict:
        success, code = self.swapper.save_profile(display_name)
        response = self._response(success, code, profile_name=display_name)
        if success and code == AccountSwapper.CODE_SUCCESS_PROFILE_SAVED:
            current_account_id = self.swapper.get_current_session_account_id() or self.swapper.get_current_account_id()
            saved_profile = (
                self.swapper.store.find_by_account_id(current_account_id)
                if current_account_id else self.swapper.store.find_by_display_name(display_name)
            )
            if saved_profile:
                self._audit_record(
                    AuditLogService.ACTION_PROFILE_SAVED,
                    profile_id=saved_profile.id,
                    account_id=saved_profile.account_id,
                    payload={"profile_name": saved_profile.display_name},
                )
        return response

    def prepare_new_login(self) -> Dict:
        success, code = self.session_service.prepare_new_login()
        return self._response(success, code)

    def switch_profile(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        previous_active_profile = self.swapper.get_active_profile()
        success, code = self.swapper.switch_to_profile(profile_id)
        response = self._response(success, code, profile_name=profile.display_name)
        if success and code == AccountSwapper.CODE_SUCCESS_SWITCHED:
            if previous_active_profile is None or previous_active_profile.id != profile.id:
                self._audit_record(
                    AuditLogService.ACTION_PROFILE_SWITCHED,
                    profile_id=profile.id,
                    account_id=profile.account_id,
                    payload={
                        "profile_name": profile.display_name,
                        "from_name": previous_active_profile.display_name if previous_active_profile else "",
                    },
                )
        return response

    def rename_profile(self, profile_id: str, display_name: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        success, code = self.swapper.rename_profile(profile_id, display_name)
        response = self._response(success, code, profile_name=display_name)
        if success and code == AccountSwapper.CODE_SUCCESS_PROFILE_RENAMED:
            self._audit_record(
                AuditLogService.ACTION_PROFILE_RENAMED,
                profile_id=profile.id,
                account_id=profile.account_id,
                payload={"profile_name": profile.display_name, "new_name": display_name.strip()},
            )
        return response

    def reorder_profiles(self, ordered_profile_ids) -> Dict:
        normalized_ids = [
            str(profile_id or "").strip()
            for profile_id in list(ordered_profile_ids or [])
            if str(profile_id or "").strip()
        ]
        success, code = self.swapper.reorder_profiles(normalized_ids)
        return self._response(success, code)

    def delete_profile(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        success, code = self.swapper.delete_profile(profile_id)
        if success and code == AccountSwapper.CODE_SUCCESS_PROFILE_DELETED:
            try:
                self.profile_detail_service.detail_store.delete(profile.id)
            except Exception:
                pass
        response = self._response(success, code)
        if success and code == AccountSwapper.CODE_SUCCESS_PROFILE_DELETED:
            self._audit_record(
                AuditLogService.ACTION_PROFILE_DELETED,
                profile_id=profile.id,
                account_id=profile.account_id,
                payload={"profile_name": profile.display_name},
            )
        return response

    def update_profile(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        success, code = self.swapper.update_profile(profile_id)
        return self._response(success, code)

    def export_profiles(self, profile_ids, destination_path: str, password: str) -> Dict:
        has_locked_profiles = False
        for profile_id in list(profile_ids or []):
            profile = self.swapper.store.find_by_id(profile_id)
            if profile is None:
                return self._response(False, self.CODE_ERROR_PROFILE_NOT_FOUND)
            if bool(profile.is_locked):
                has_locked_profiles = True
        master_key = None
        if has_locked_profiles:
            if self.security_service.is_pin_remembered():
                try:
                    master_key = self.security_service.resolve_master_key(allow_session=True)
                except Exception:
                    master_key = None
            if master_key is None:
                master_key = self._get_protected_data_master_key()
            if master_key is None:
                return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        success, code, data = self.transfer_service.export_profiles(
            profile_ids,
            destination_path,
            password,
            master_key=master_key,
        )
        if success and has_locked_profiles and not self.security_service.is_pin_remembered():
            self._clear_protected_data_grant()
        if success and data:
            response = self._response(True, code, data=data, count=data.get("count", 0))
            export_count = int(data.get("count", 0) or 0)
            if export_count > 0:
                self._audit_record(
                    AuditLogService.ACTION_PROFILES_EXPORTED,
                    payload={"count": export_count},
                )
            return response
        return self._response(success, code, data=data)

    def import_profiles(self, package_path: str, password: str, conflict_strategy: str) -> Dict:
        success, code, data = self.transfer_service.import_profiles(package_path, password, conflict_strategy)
        if success and data:
            response = self._response(True, code, data=data)
            response["message"] = self._text(
                "result_import_summary",
                imported=data.get("imported", 0),
                skipped=data.get("skipped", 0),
            )
            imported_count = int(data.get("imported", 0) or 0)
            skipped_count = int(data.get("skipped", 0) or 0)
            if imported_count > 0:
                self._audit_record(
                    AuditLogService.ACTION_PROFILES_IMPORTED,
                    payload={"imported_count": imported_count, "skipped_count": skipped_count},
                )
            return response
        return self._response(success, code, data=data)

    def sync_profile_detail_core(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        active_profile = self.swapper.get_active_profile()
        if active_profile is None or active_profile.id != profile.id:
            return self._response(False, AccountSwapper.CODE_ERROR_SYNC_ONLY_ACTIVE)
        if not self.swapper.is_user_logged_in():
            return self._response(False, AccountSwapper.CODE_ERROR_NOT_LOGGED_IN)
        account_id = self.swapper.get_current_session_account_id() or self.swapper.get_current_account_id()
        if not account_id:
            return self._response(False, AccountSwapper.CODE_ERROR_SESSION_NOT_FOUND)
        try:
            now = utc_now_iso()
            self.swapper.store.update_profile_metadata(
                profile.id,
                account_id=account_id,
                last_synced_at=now,
                last_used_at=now,
            )
            refreshed_profile = self.swapper.store.load_profile(profile.id)
            detail = self.profile_detail_service.get_detail(profile.id)
            detail_summary = self.profile_detail_service.favorite_summary_map([profile.id]).get(profile.id)
            response = self._response(True, AccountSwapper.CODE_SUCCESS_PROFILE_UPDATED, data={"detail": detail.to_dict()})
            response["profile_detail"] = {
                "profile": self._serialize_profile(refreshed_profile.to_dict(), detail_summary),
                "detail": detail.to_dict(),
                "can_sync": bool(refreshed_profile.id == self.swapper.get_active_profile_id() and not refreshed_profile.is_locked),
            }
            return response
        except PermissionError:
            return self._response(False, AccountSwapper.CODE_ERROR_PERMISSION_DENIED)
        except Exception:
            return self._response(False, AccountSwapper.CODE_ERROR_UNKNOWN)

    def get_profile_detail(self, profile_id: str, pin: str = "") -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        if bool(profile.is_locked):
            return self._response(False, self.CODE_ERROR_PROFILE_LOCKED)
        if self._is_account_detail_protection_enabled():
            auth_error = self._authorize_security_action(ACTION_VIEW_PROFILE_DETAIL, pin)
            if auth_error:
                return auth_error
        try:
            detail = self.profile_detail_service.get_detail(profile.id)
        except Exception as exc:
            return self._detail_error_response(exc)
        payload = {
            "profile": self._serialize_profile(profile.to_dict()),
            "detail": detail.to_dict(),
            "can_sync": bool(profile.id == self.swapper.get_active_profile_id() and not profile.is_locked),
        }
        return {"ok": True, "data": payload, "state": self._build_state()}

    def save_profile_detail(self, profile_id: str, payload: Dict[str, Any]) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        try:
            current_detail = self.profile_detail_service.get_detail(profile.id)
            user_payload = payload.get("user") or {}
            self.profile_detail_service.save_detail(
                profile.id,
                notes=user_payload.get("notes") or [],
                tags=user_payload.get("tags") or [],
                custom_description=user_payload.get("custom_description") or "",
                is_favorite=user_payload.get("is_favorite"),
            )
            detail = self.profile_detail_service.get_detail(profile.id)
            response = self._response(True, self.CODE_SUCCESS_PROFILE_DETAIL_SAVED, data={"detail": detail.to_dict()})
            response["profile_detail"] = {
                "profile": self._serialize_profile(self.swapper.store.load_profile(profile.id).to_dict()),
                "detail": detail.to_dict(),
                "can_sync": bool(profile.id == self.swapper.get_active_profile_id() and not profile.is_locked),
            }
            if bool(current_detail.user.is_favorite) != bool(detail.user.is_favorite):
                self._audit_record(
                    AuditLogService.ACTION_PROFILE_FAVORITE_CHANGED,
                    profile_id=profile.id,
                    account_id=profile.account_id,
                    payload={
                        "profile_name": profile.display_name,
                        "enabled": bool(detail.user.is_favorite),
                    },
                )
            if list(current_detail.user.tags or []) != list(detail.user.tags or []):
                self._audit_record(
                    AuditLogService.ACTION_PROFILE_TAGS_UPDATED,
                    profile_id=profile.id,
                    account_id=profile.account_id,
                    payload={"profile_name": profile.display_name},
                )
            if str(current_detail.user.custom_description or "") != str(detail.user.custom_description or ""):
                self._audit_record(
                    AuditLogService.ACTION_PROFILE_ABOUT_UPDATED,
                    profile_id=profile.id,
                    account_id=profile.account_id,
                    payload={"profile_name": profile.display_name},
                )
            return response
        except Exception as exc:
            return self._detail_error_response(exc)

    def toggle_profile_favorite(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        try:
            detail = self.profile_detail_service.toggle_favorite(profile.id)
            code = self.CODE_SUCCESS_FAVORITE_ADDED if detail.user.is_favorite else self.CODE_SUCCESS_FAVORITE_REMOVED
            response = self._response(True, code, data={"detail": detail.to_dict()})
            response["profile_detail"] = {
                "profile": self._serialize_profile(self.swapper.store.load_profile(profile.id).to_dict()),
                "detail": detail.to_dict(),
                "can_sync": bool(profile.id == self.swapper.get_active_profile_id() and not profile.is_locked),
            }
            self._audit_record(
                AuditLogService.ACTION_PROFILE_FAVORITE_CHANGED,
                profile_id=profile.id,
                account_id=profile.account_id,
                payload={
                    "profile_name": profile.display_name,
                    "enabled": bool(detail.user.is_favorite),
                },
            )
            return response
        except Exception as exc:
            return self._detail_error_response(exc)

    def toggle_profile_tray_mode(self, profile_id: str) -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error
        try:
            current_detail = self.profile_detail_service.get_detail(profile.id)
            enable_tray = not bool(current_detail.user.is_tray_enabled)
            if enable_tray:
                tray_profile_ids = self.profile_detail_service.tray_profile_ids()
                if profile.id not in tray_profile_ids and len(tray_profile_ids) >= 5:
                    return self._response(False, self.CODE_ERROR_TRAY_MODE_LIMIT)
            detail = self.profile_detail_service.set_tray_enabled(profile.id, enable_tray)
            code = self.CODE_SUCCESS_TRAY_MODE_ADDED if enable_tray else self.CODE_SUCCESS_TRAY_MODE_REMOVED
            response = self._response(True, code, data={"detail": detail.to_dict()})
            response["profile_detail"] = {
                "profile": self._serialize_profile(self.swapper.store.load_profile(profile.id).to_dict()),
                "detail": detail.to_dict(),
                "can_sync": bool(profile.id == self.swapper.get_active_profile_id() and not profile.is_locked),
            }
            return response
        except Exception as exc:
            return self._detail_error_response(exc)

    def migrate_legacy_favorites(self, profile_ids: List[str]) -> Dict:
        try:
            migrated_ids = self.profile_detail_service.migrate_legacy_favorites(profile_ids)
        except Exception as exc:
            return self._detail_error_response(exc)
        return {
            "ok": True,
            "migrated_profile_ids": migrated_ids,
            "state": self._build_state(),
        }

    def setup_security_pin(self, pin: str, recovery_key: str = "") -> Dict:
        try:
            generated_recovery_key = self.security_service.setup_pin(pin, recovery_key)
            data = {"recovery_key": generated_recovery_key} if generated_recovery_key else None
            response = self._response(True, self.CODE_SUCCESS_SECURITY_ENABLED, data=data)
            self._audit_record(AuditLogService.ACTION_PIN_ENABLED)
            return response
        except Exception as exc:
            return self._security_error_response(exc)

    def change_security_pin(self, current_pin: str, new_pin: str, recovery_key: str = "") -> Dict:
        recovery_value = str(recovery_key or "").strip()
        try:
            if recovery_value:
                self.security_service.change_pin_with_recovery(recovery_value, new_pin)
            else:
                self.security_service.change_pin(current_pin, new_pin)
            response = self._response(True, self.CODE_SUCCESS_PIN_CHANGED)
            self._audit_record(AuditLogService.ACTION_PIN_CHANGED)
            return response
        except ValueError as exc:
            message = str(exc)
            if recovery_value and ("decrypt" in message or "Recovery key format is invalid" in message):
                return self._response(False, self.CODE_ERROR_RECOVERY_KEY_INVALID)
            return self._security_error_response(exc)
        except Exception as exc:
            return self._security_error_response(exc)

    def reset_security_pin(self, current_pin: str = "", recovery_key: str = "") -> Dict:
        recovery_value = str(recovery_key or "").strip()
        current_pin_value = str(current_pin or "").strip()
        try:
            if recovery_value:
                master_key = self.security_service.resolve_master_key(recovery_key=recovery_value, allow_session=False)
            else:
                master_key = self.security_service.resolve_master_key(pin=current_pin_value, allow_session=False)
            unlocked_count = self.vault_service.unlock_all_profiles_with_master_key(master_key)
            self.security_service.disable_security(master_key)
            self.settings_service.update_settings({"protect_account_detail": False})
            response = self._response(
                True,
                self.CODE_SUCCESS_PIN_REMOVED,
                data={"count": unlocked_count},
                count=unlocked_count,
            )
            self._audit_record(AuditLogService.ACTION_PIN_DISABLED)
            return response
        except ValueError as exc:
            message = str(exc)
            if recovery_value and ("decrypt" in message or "Recovery key format is invalid" in message):
                return self._response(False, self.CODE_ERROR_RECOVERY_KEY_INVALID)
            return self._security_error_response(exc)
        except Exception as exc:
            return self._security_error_response(exc)

    def set_pin_remembered(self, enabled: bool, pin: str, duration_key: str = "session") -> Dict:
        decision = self.security_gate.evaluate(ACTION_TOGGLE_REMEMBER_PIN)
        if not decision.allowed:
            return self._security_reason_response(decision.reason)

        normalized_pin = self._normalize_optional_pin(pin)
        if not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)

        try:
            self.security_service.set_pin_remembered(bool(enabled), normalized_pin, duration_key)
            response = self._response(
                True,
                self.CODE_SUCCESS_PIN_REMEMBERED if enabled else self.CODE_SUCCESS_PIN_FORGOTTEN,
            )
            self._audit_record(
                AuditLogService.ACTION_PIN_REMEMBER_ENABLED
                if enabled else AuditLogService.ACTION_PIN_REMEMBER_DISABLED
            )
            return response
        except Exception as exc:
            return self._security_error_response(exc)

    def rotate_recovery_key(self, pin: str) -> Dict:
        try:
            recovery_key = self.security_service.rotate_recovery_key(pin)
            return self._response(
                True,
                self.CODE_SUCCESS_RECOVERY_KEY_ROTATED,
                data={"recovery_key": recovery_key},
            )
        except Exception as exc:
            return self._security_error_response(exc)

    def clear_pin_lockout_with_recovery(self, recovery_key: str) -> Dict:
        try:
            self.security_service.clear_pin_lockout_with_recovery(recovery_key)
            return self._response(True, self.CODE_SUCCESS_PIN_WAIT_CLEARED)
        except Exception as exc:
            return self._security_error_response(exc)

    def lock_profile(self, profile_id: str, pin: str = "") -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error

        is_session_bound = self.swapper.is_profile_session_bound(profile.id)
        decision = self.security_gate.evaluate(
            ACTION_LOCK_PROFILE,
            profile_is_locked=bool(profile.is_locked),
            profile_is_active=is_session_bound,
        )
        if not decision.allowed:
            return self._security_reason_response(decision.reason)

        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)

        try:
            self.vault_service.lock_profile(
                profile.id,
                pin=normalized_pin,
                allow_session=not decision.requires_pin,
                is_active=is_session_bound,
            )
            response = self._response(True, self.CODE_SUCCESS_PROFILE_LOCKED, profile_name=profile.display_name)
            self._audit_record(
                AuditLogService.ACTION_PROFILE_LOCKED,
                profile_id=profile.id,
                account_id=profile.account_id,
                payload={"profile_name": profile.display_name},
            )
            return response
        except Exception as exc:
            return self._security_error_response(exc)

    def unlock_profile(self, profile_id: str, pin: str = "") -> Dict:
        profile, error = self._resolve_profile_or_response(profile_id)
        if error:
            return error

        decision = self.security_gate.evaluate(
            ACTION_UNLOCK_PROFILE,
            profile_is_locked=bool(profile.is_locked),
            profile_is_active=profile.id == self.swapper.get_active_profile_id(),
        )
        if not decision.allowed:
            return self._security_reason_response(decision.reason)

        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)

        try:
            self.vault_service.unlock_profile(
                profile.id,
                pin=normalized_pin,
                allow_session=not decision.requires_pin,
            )
            response = self._response(True, self.CODE_SUCCESS_PROFILE_UNLOCKED, profile_name=profile.display_name)
            self._audit_record(
                AuditLogService.ACTION_PROFILE_UNLOCKED,
                profile_id=profile.id,
                account_id=profile.account_id,
                payload={"profile_name": profile.display_name},
            )
            return response
        except Exception as exc:
            return self._security_error_response(exc)

    def unlock_all_profiles(self, pin: str) -> Dict:
        decision = self.security_gate.evaluate(ACTION_UNLOCK_ALL_PROFILES)
        if not decision.allowed:
            return self._security_reason_response(decision.reason)

        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)

        try:
            unlocked_count = self.vault_service.unlock_all_profiles(pin=normalized_pin)
            response = self._response(
                True,
                self.CODE_SUCCESS_ALL_PROFILES_UNLOCKED,
                data={"count": unlocked_count},
                count=unlocked_count,
            )
            self._audit_record(AuditLogService.ACTION_UNLOCK_ALL, payload={"count": unlocked_count})
            return response
        except Exception as exc:
            return self._security_error_response(exc)

    def get_settings(self) -> Dict:
        return {
            "ok": True,
            "settings": self.settings_service.get_settings(),
            "locale": self._locale(),
            "security": self._build_state()["security"],
        }

    def set_account_detail_protection(self, enabled: bool, pin: str = "") -> Dict:
        auth_error = self._authorize_security_action(ACTION_TOGGLE_PROTECT_ACCOUNT_DETAIL, pin)
        if auth_error:
            return auth_error
        self.settings_service.update_settings({"protect_account_detail": bool(enabled)})
        return self._response(
            True,
            self.CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_ENABLED
            if enabled else self.CODE_SUCCESS_ACCOUNT_DETAIL_PROTECTION_DISABLED,
        )

    def update_settings(self, patch: Dict) -> Dict:
        safe_patch = dict(patch or {})
        safe_patch.pop("protect_account_detail", None)
        settings = self.settings_service.get_settings() if not safe_patch else self.settings_service.update_settings(safe_patch)
        response = self._response(True, AccountSwapper.CODE_SUCCESS_ALREADY_CLOSED)
        response["message"] = self._text("toast_settings_saved")
        response["settings"] = settings
        response["state"] = self._build_state()
        return response

    def check_for_updates(self, manual: bool = False) -> Dict:
        result = self.update_service.check_for_updates(bool(manual))
        state = self._build_state()
        if result.ok:
            return {
                "ok": True,
                "code": result.code,
                "data": {
                    "should_prompt": bool(result.should_prompt),
                    "release": state["app"]["update"],
                },
                "state": state,
            }
        if result.code == self.update_service.CODE_NOT_CONFIGURED and not manual:
            return {
                "ok": False,
                "code": result.code,
                "message": "",
                "state": state,
                "data": {"should_prompt": False},
            }
        code = self.CODE_ERROR_UPDATE_NOT_CONFIGURED if result.code == self.update_service.CODE_NOT_CONFIGURED else self.CODE_ERROR_UPDATE_CHECK_FAILED
        return self._response(False, code)

    def start_update(self) -> Dict:
        result = self.update_service.start_update()
        if result.ok:
            return {
                "ok": True,
                "code": result.code,
                "data": {"should_quit": bool(result.should_quit)},
                "state": self._build_state(),
            }
        if result.code == self.update_service.CODE_APPLY_UNSUPPORTED and result.release_url:
            opened = self.system_service.open_url(result.release_url)
            if opened:
                return {
                    "ok": True,
                    "code": self.update_service.CODE_RELEASE_PAGE_OPENED,
                    "data": {"should_quit": False},
                    "state": self._build_state(),
                }
        code_map = {
            self.update_service.CODE_NOT_CONFIGURED: self.CODE_ERROR_UPDATE_NOT_CONFIGURED,
            self.update_service.CODE_RELEASE_ASSET_MISSING: self.CODE_ERROR_UPDATE_RELEASE_ASSET_MISSING,
            self.update_service.CODE_APPLY_UNSUPPORTED: self.CODE_ERROR_UPDATE_APPLY_UNSUPPORTED,
            self.update_service.CODE_DOWNLOAD_FAILED: self.CODE_ERROR_UPDATE_DOWNLOAD_FAILED,
        }
        return self._response(False, code_map.get(result.code, self.CODE_ERROR_UPDATE_CHECK_FAILED))

    def open_update_release_page(self) -> Dict:
        opened = self.system_service.open_url(str(self.update_service.get_public_state().get("release_url") or ""))
        return {
            "ok": bool(opened),
            "state": self._build_state(),
            "message": "" if opened else self._message_for_code(self.CODE_ERROR_UPDATE_CHECK_FAILED),
            "code": self.update_service.CODE_RELEASE_PAGE_OPENED if opened else self.CODE_ERROR_UPDATE_CHECK_FAILED,
        }

    def dismiss_update_offer(self, tag: str) -> Dict:
        self.update_service.dismiss_update_offer(tag)
        return {
            "ok": True,
            "state": self._build_state(),
            "data": {"dismissed_tag": str(tag or "")},
        }

    def get_audit_logs(self, range_key: str = "all", offset: int = 0, limit: int = 50) -> Dict:
        result = self.audit_log_service.list_records(range_key, offset=offset, limit=limit)
        return {
            "ok": True,
            "data": {
                "items": [self._audit_log_item(item) for item in result.get("items", [])],
                "total": result.get("total", 0),
                "has_more": bool(result.get("has_more")),
                "next_offset": result.get("next_offset", 0),
                "range_key": result.get("range_key", "all"),
            },
            "state": self._build_state(),
        }

    def verify_audit_log_clear_pin(self, pin: str = "") -> Dict:
        if not self.security_service.is_configured():
            self._grant_audit_log_clear()
            return {"ok": True, "state": self._build_state()}
        decision = self.security_gate.evaluate(ACTION_CLEAR_AUDIT_LOG)
        if not decision.allowed:
            return self._security_reason_response(decision.reason)
        normalized_pin = self._normalize_optional_pin(pin)
        if decision.requires_pin and not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)
        if decision.requires_pin:
            try:
                self.security_service.resolve_master_key(pin=normalized_pin, allow_session=False)
            except Exception as exc:
                return self._security_error_response(exc)
        self._grant_audit_log_clear()
        return {"ok": True, "state": self._build_state()}

    def verify_security_pin(self, pin: str = "") -> Dict:
        if not self.security_service.is_configured():
            self._clear_protected_data_grant()
            return {"ok": True, "state": self._build_state()}
        normalized_pin = self._normalize_optional_pin(pin)
        if not normalized_pin:
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)
        try:
            master_key = self.security_service.resolve_master_key(pin=normalized_pin, allow_session=False)
            self._grant_protected_data_access(master_key)
            return {"ok": True, "state": self._build_state()}
        except Exception as exc:
            return self._security_error_response(exc)

    def clear_protected_data_grant(self) -> Dict:
        self._clear_protected_data_grant()
        return {"ok": True, "state": self._build_state()}

    def clear_audit_logs(self) -> Dict:
        if self.security_service.is_configured() and not (self._has_audit_log_clear_grant() or self.security_service.is_pin_remembered()):
            return self._response(False, self.CODE_ERROR_PIN_REQUIRED)
        self.audit_log_service.clear()
        self._clear_audit_log_clear_grant()
        return {
            "ok": True,
            "message": self._text("toast_audit_logs_cleared"),
            "code": AccountSwapper.CODE_SUCCESS_ALREADY_CLOSED,
            "state": self._build_state(),
        }
