import hashlib
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from src.core.vault_crypto import (
    AES_KEY_LENGTH,
    DEFAULT_SCRYPT_N,
    DEFAULT_SCRYPT_P,
    DEFAULT_SCRYPT_R,
    PIN_WRAP_CONTEXT,
    RECOVERY_WRAP_CONTEXT,
    b64encode_bytes,
    generate_master_key,
    generate_recovery_key,
    normalize_recovery_key,
    utc_now_iso,
    validate_pin,
    wrap_master_key,
    unwrap_master_key,
)
from src.core.vault_models import VAULT_CONFIG_VERSION, VaultConfig
from src.core.storage_paths import SECURITY_DIR


class PinCooldownError(PermissionError):
    def __init__(
        self,
        remaining_seconds: int,
        failed_attempts: int,
        locked_until_iso: str,
        *,
        pin_entry_disabled: bool = False,
        recovery_required: bool = False,
    ):
        self.remaining_seconds = max(0, int(remaining_seconds))
        self.failed_attempts = max(0, int(failed_attempts))
        self.locked_until_iso = locked_until_iso
        self.pin_entry_disabled = bool(pin_entry_disabled)
        self.recovery_required = bool(recovery_required)
        super().__init__("PIN entry is temporarily locked.")


class SecurityActionCooldownError(PermissionError):
    def __init__(self, action_type: str, remaining_seconds: int):
        self.action_type = str(action_type or "").strip() or "security_action"
        self.remaining_seconds = max(1, int(remaining_seconds))
        super().__init__("Security action is temporarily locked.")


class SecurityService:
    ACTION_PIN_OPERATION = "pin_operation"
    ACTION_RECOVERY_KEY_ROTATION = "recovery_key_rotation"
    PIN_LOCKOUT_STEPS = (
        (8, 180 * 60),
        (7, 60 * 60),
        (6, 30 * 60),
        (5, 15 * 60),
        (4, 5 * 60),
        (3, 60),
    )
    PIN_OPERATION_COOLDOWN_SECONDS = 10 * 60
    RECOVERY_KEY_ROTATION_COOLDOWN_SECONDS = 10 * 60
    REMEMBER_PIN_DURATION_OPTIONS = {
        "15m": 15 * 60,
        "30m": 30 * 60,
        "45m": 45 * 60,
        "1h": 60 * 60,
        "2h": 2 * 60 * 60,
        "session": None,
    }

    def __init__(self, config_path: Optional[str] = None):
        default_path = SECURITY_DIR / "vault_config.json"
        self.config_path = Path(config_path) if config_path else default_path
        self.history_path = self.config_path.with_name("recovery_key_history.json")
        self.pin_attempts_path = self.config_path.with_name("pin_attempts.json")
        self.state_path = self.config_path.with_name("security_state.json")
        self._lock = threading.RLock()
        self._remembered_master_key: Optional[bytes] = None
        self._is_pin_remembered = False
        self._remembered_until: Optional[datetime] = None
        self._remembered_duration_key: str = "session"

    def is_configured(self) -> bool:
        if not self.config_path.exists():
            return False
        return bool(self._load_security_state().get("pin_enabled", True))

    def is_pin_remembered(self) -> bool:
        with self._lock:
            self._expire_remembered_pin_if_needed()
            return self._is_pin_remembered and self._remembered_master_key is not None

    def forget_pin_session(self) -> None:
        with self._lock:
            self._remembered_master_key = None
            self._is_pin_remembered = False
            self._remembered_until = None
            self._remembered_duration_key = "session"

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    def _remember_remaining_seconds(self) -> int:
        if self._remembered_until is None:
            return 0
        return max(0, int((self._remembered_until - self._utc_now()).total_seconds()))

    def _expire_remembered_pin_if_needed(self) -> bool:
        if not self._is_pin_remembered or self._remembered_master_key is None:
            return False
        if self._remembered_until is None:
            return False
        if self._remember_remaining_seconds() > 0:
            return False
        self.forget_pin_session()
        return True

    def _default_pin_attempt_state(self) -> dict:
        return {
            "failed_attempts": 0,
            "locked_until": None,
            "pin_entry_disabled": False,
            "updated_at": utc_now_iso(),
        }

    def _default_security_state(self) -> dict:
        return {
            "pin_enabled": self.config_path.exists(),
            "pin_operation_cooldown_until": None,
            "recovery_key_rotation_cooldown_until": None,
            "updated_at": utc_now_iso(),
        }

    def _load_security_state(self) -> dict:
        if not self.state_path.exists():
            return self._default_security_state()
        try:
            with open(self.state_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            return {
                "pin_enabled": bool(payload.get("pin_enabled", self.config_path.exists())),
                "pin_operation_cooldown_until": payload.get("pin_operation_cooldown_until"),
                "recovery_key_rotation_cooldown_until": payload.get("recovery_key_rotation_cooldown_until"),
                "updated_at": payload.get("updated_at") or utc_now_iso(),
            }
        except Exception:
            return self._default_security_state()

    def _save_security_state(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.state_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        temp_path.replace(self.state_path)

    def _load_pin_attempt_state(self) -> dict:
        if not self.pin_attempts_path.exists():
            return self._default_pin_attempt_state()
        try:
            with open(self.pin_attempts_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            return {
                "failed_attempts": max(0, int(payload.get("failed_attempts", 0))),
                "locked_until": payload.get("locked_until"),
                "pin_entry_disabled": bool(payload.get("pin_entry_disabled", False)),
                "updated_at": payload.get("updated_at") or utc_now_iso(),
            }
        except Exception:
            return self._default_pin_attempt_state()

    def _save_pin_attempt_state(self, state: dict) -> None:
        self.pin_attempts_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.pin_attempts_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        temp_path.replace(self.pin_attempts_path)

    def _reset_pin_attempt_state(self) -> None:
        self._save_pin_attempt_state(self._default_pin_attempt_state())

    def _remaining_lockout_seconds(self, state: Optional[dict] = None) -> int:
        state = state or self._load_pin_attempt_state()
        locked_until_raw = state.get("locked_until")
        if not locked_until_raw:
            return 0
        try:
            locked_until = datetime.fromisoformat(str(locked_until_raw))
        except ValueError:
            return 0
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        return max(0, int((locked_until - self._utc_now()).total_seconds()))

    def _remaining_security_cooldown_seconds(self, until_raw: Optional[str]) -> int:
        if not until_raw:
            return 0
        try:
            locked_until = datetime.fromisoformat(str(until_raw))
        except ValueError:
            return 0
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        return max(0, int((locked_until - self._utc_now()).total_seconds()))

    def _set_security_cooldown(self, key: str, seconds: int) -> None:
        state = self._load_security_state()
        state[key] = (self._utc_now() + timedelta(seconds=max(1, int(seconds)))).replace(microsecond=0).isoformat()
        state["updated_at"] = utc_now_iso()
        self._save_security_state(state)

    def _set_pin_enabled(self, enabled: bool) -> None:
        state = self._load_security_state()
        state["pin_enabled"] = bool(enabled)
        state["updated_at"] = utc_now_iso()
        self._save_security_state(state)

    def _raise_if_security_action_locked(self, action_type: str) -> None:
        state = self._load_security_state()
        if action_type == self.ACTION_PIN_OPERATION:
            remaining_seconds = self._remaining_security_cooldown_seconds(state.get("pin_operation_cooldown_until"))
        else:
            remaining_seconds = self._remaining_security_cooldown_seconds(
                state.get("recovery_key_rotation_cooldown_until")
            )
        if remaining_seconds > 0:
            raise SecurityActionCooldownError(action_type, remaining_seconds)

    def _lockout_seconds_for_failures(self, failed_attempts: int) -> int:
        for threshold, cooldown_seconds in self.PIN_LOCKOUT_STEPS:
            if failed_attempts >= threshold:
                return cooldown_seconds
        return 0

    def _raise_if_pin_locked(self) -> None:
        state = self._load_pin_attempt_state()
        remaining_seconds = self._remaining_lockout_seconds(state)
        if remaining_seconds > 0:
            raise PinCooldownError(
                remaining_seconds=remaining_seconds,
                failed_attempts=state["failed_attempts"],
                locked_until_iso=str(state.get("locked_until") or ""),
                pin_entry_disabled=True,
                recovery_required=False,
            )

    def _record_pin_failure(self) -> dict:
        state = self._load_pin_attempt_state()
        state["failed_attempts"] = max(0, int(state.get("failed_attempts", 0))) + 1
        cooldown_seconds = self._lockout_seconds_for_failures(state["failed_attempts"])
        if cooldown_seconds > 0:
            state["locked_until"] = (self._utc_now() + timedelta(seconds=cooldown_seconds)).replace(
                microsecond=0
            ).isoformat()
            state["pin_entry_disabled"] = True
        else:
            state["locked_until"] = None
            state["pin_entry_disabled"] = False
        state["updated_at"] = utc_now_iso()
        self._save_pin_attempt_state(state)
        return state

    def _record_pin_success(self) -> None:
        self._reset_pin_attempt_state()

    def get_status(self) -> dict:
        with self._lock:
            self._expire_remembered_pin_if_needed()
            attempts = self._load_pin_attempt_state()
            security_state = self._load_security_state()
            is_pin_remembered = self._is_pin_remembered and self._remembered_master_key is not None
            has_expiration = is_pin_remembered and self._remembered_until is not None
            remaining_lockout_seconds = self._remaining_lockout_seconds(attempts)
            return {
                "enabled": self.is_configured(),
                "has_recovery_key": self.config_path.exists(),
                "is_pin_remembered": is_pin_remembered,
                "pin_remember_duration_key": self._remembered_duration_key,
                "pin_remember_has_expiration": has_expiration,
                "pin_remember_remaining_seconds": self._remember_remaining_seconds() if has_expiration else 0,
                "failed_pin_attempts": attempts["failed_attempts"],
                "pin_locked_until": attempts["locked_until"],
                "pin_lockout_remaining_seconds": remaining_lockout_seconds,
                "pin_entry_disabled": remaining_lockout_seconds > 0,
                "pin_recovery_required": False,
                "pin_operation_cooldown_remaining_seconds": self._remaining_security_cooldown_seconds(
                    security_state.get("pin_operation_cooldown_until")
                ),
                "recovery_key_rotation_cooldown_remaining_seconds": self._remaining_security_cooldown_seconds(
                    security_state.get("recovery_key_rotation_cooldown_until")
                ),
            }

    def load_config(self) -> Optional[VaultConfig]:
        if not self.config_path.exists():
            return None
        with open(self.config_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return VaultConfig.from_dict(payload)

    def _save_config(self, config: VaultConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.config_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(config.to_dict(), handle, indent=2)
        temp_path.replace(self.config_path)

    def _load_recovery_key_history(self) -> list[str]:
        if not self.history_path.exists():
            return []
        with open(self.history_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            return []
        return [str(item) for item in payload]

    def _save_recovery_key_history(self, hashes: list[str]) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.history_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(hashes, handle, indent=2)
        temp_path.replace(self.history_path)

    @staticmethod
    def _hash_recovery_key(recovery_key: str) -> str:
        normalized = normalize_recovery_key(recovery_key)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def _generate_unique_recovery_key(self) -> str:
        known_hashes = set(self._load_recovery_key_history())
        while True:
            recovery_key = generate_recovery_key()
            recovery_hash = self._hash_recovery_key(recovery_key)
            if recovery_hash not in known_hashes:
                known_hashes.add(recovery_hash)
                self._save_recovery_key_history(sorted(known_hashes))
                return recovery_key

    def disable_security(self, master_key: bytes) -> None:
        with self._lock:
            existing = self.load_config()
            if existing is None:
                raise ValueError("Vault security is not configured.")
            disabled = self._replace_pin_wrapper(existing, master_key, secrets.token_urlsafe(24))
            self._save_config(disabled)
            self._set_pin_enabled(False)
            self.forget_pin_session()
            self._reset_pin_attempt_state()

    def _build_config(self, master_key: bytes, pin: str, recovery_key: str) -> VaultConfig:
        pin_salt_b64 = b64encode_bytes(secrets.token_bytes(16))
        recovery_salt_b64 = b64encode_bytes(secrets.token_bytes(16))
        timestamp = utc_now_iso()
        return VaultConfig(
            version=VAULT_CONFIG_VERSION,
            created_at=timestamp,
            updated_at=timestamp,
            pin_salt_b64=pin_salt_b64,
            recovery_salt_b64=recovery_salt_b64,
            wrapped_master_key_by_pin=wrap_master_key(
                master_key,
                pin,
                pin_salt_b64,
                n=DEFAULT_SCRYPT_N,
                r=DEFAULT_SCRYPT_R,
                p=DEFAULT_SCRYPT_P,
                key_length=AES_KEY_LENGTH,
                context=PIN_WRAP_CONTEXT,
            ),
            wrapped_master_key_by_recovery=wrap_master_key(
                master_key,
                recovery_key,
                recovery_salt_b64,
                n=DEFAULT_SCRYPT_N,
                r=DEFAULT_SCRYPT_R,
                p=DEFAULT_SCRYPT_P,
                key_length=AES_KEY_LENGTH,
                context=RECOVERY_WRAP_CONTEXT,
            ),
            scrypt_n=DEFAULT_SCRYPT_N,
            scrypt_r=DEFAULT_SCRYPT_R,
            scrypt_p=DEFAULT_SCRYPT_P,
            key_length=AES_KEY_LENGTH,
        )

    def _replace_pin_wrapper(self, existing: VaultConfig, master_key: bytes, pin: str) -> VaultConfig:
        pin_salt_b64 = b64encode_bytes(secrets.token_bytes(16))
        return VaultConfig(
            version=existing.version,
            created_at=existing.created_at,
            updated_at=utc_now_iso(),
            pin_salt_b64=pin_salt_b64,
            recovery_salt_b64=existing.recovery_salt_b64,
            wrapped_master_key_by_pin=wrap_master_key(
                master_key,
                pin,
                pin_salt_b64,
                n=existing.scrypt_n,
                r=existing.scrypt_r,
                p=existing.scrypt_p,
                key_length=existing.key_length,
                context=PIN_WRAP_CONTEXT,
            ),
            wrapped_master_key_by_recovery=existing.wrapped_master_key_by_recovery,
            scrypt_n=existing.scrypt_n,
            scrypt_r=existing.scrypt_r,
            scrypt_p=existing.scrypt_p,
            key_length=existing.key_length,
        )

    def _replace_recovery_wrapper(self, existing: VaultConfig, master_key: bytes, recovery_key: str) -> VaultConfig:
        recovery_salt_b64 = b64encode_bytes(secrets.token_bytes(16))
        return VaultConfig(
            version=existing.version,
            created_at=existing.created_at,
            updated_at=utc_now_iso(),
            pin_salt_b64=existing.pin_salt_b64,
            recovery_salt_b64=recovery_salt_b64,
            wrapped_master_key_by_pin=existing.wrapped_master_key_by_pin,
            wrapped_master_key_by_recovery=wrap_master_key(
                master_key,
                recovery_key,
                recovery_salt_b64,
                n=existing.scrypt_n,
                r=existing.scrypt_r,
                p=existing.scrypt_p,
                key_length=existing.key_length,
                context=RECOVERY_WRAP_CONTEXT,
            ),
            scrypt_n=existing.scrypt_n,
            scrypt_r=existing.scrypt_r,
            scrypt_p=existing.scrypt_p,
            key_length=existing.key_length,
        )

    def setup_pin(self, pin: str, recovery_key: str = "") -> Optional[str]:
        with self._lock:
            existing = self.load_config()
            if existing is not None and self.is_configured():
                raise ValueError("Vault security is already configured.")
            self._raise_if_security_action_locked(self.ACTION_PIN_OPERATION)
            normalized_pin = validate_pin(pin)
            if existing is not None and recovery_key:
                master_key = self.resolve_master_key(
                    recovery_key=recovery_key,
                    allow_session=False,
                )
                config = self._replace_pin_wrapper(existing, master_key, normalized_pin)
                created_recovery_key = None
            else:
                created_recovery_key = self._generate_unique_recovery_key()
                config = self._build_config(
                    generate_master_key(),
                    normalized_pin,
                    normalize_recovery_key(created_recovery_key),
                )
            self._save_config(config)
            self._set_pin_enabled(True)
            self._set_security_cooldown("pin_operation_cooldown_until", self.PIN_OPERATION_COOLDOWN_SECONDS)
            self.forget_pin_session()
            self._reset_pin_attempt_state()
            return created_recovery_key

    def resolve_master_key(
        self,
        *,
        pin: Optional[str] = None,
        recovery_key: Optional[str] = None,
        allow_session: bool = True,
        track_pin_attempt: bool = True,
    ) -> bytes:
        with self._lock:
            if allow_session and self.is_pin_remembered():
                return bytes(self._remembered_master_key)
            config = self.load_config()
            if config is None:
                raise ValueError("Vault security is not configured.")
            if pin is not None:
                if not self.is_configured():
                    raise ValueError("Vault security is not configured.")
                normalized_pin = validate_pin(pin)
                if track_pin_attempt:
                    self._raise_if_pin_locked()
                try:
                    master_key = unwrap_master_key(
                        config.wrapped_master_key_by_pin,
                        normalized_pin,
                        config.pin_salt_b64,
                        n=config.scrypt_n,
                        r=config.scrypt_r,
                        p=config.scrypt_p,
                        key_length=config.key_length,
                        context=PIN_WRAP_CONTEXT,
                    )
                except Exception:
                    if track_pin_attempt:
                        state = self._record_pin_failure()
                        remaining_seconds = self._remaining_lockout_seconds(state)
                        if remaining_seconds > 0:
                            raise PinCooldownError(
                                remaining_seconds=remaining_seconds,
                                failed_attempts=state["failed_attempts"],
                                locked_until_iso=str(state.get("locked_until") or ""),
                                pin_entry_disabled=True,
                                recovery_required=False,
                            )
                    raise
                if track_pin_attempt:
                    self._record_pin_success()
                return master_key
            if recovery_key is not None:
                normalized_recovery = normalize_recovery_key(recovery_key)
                return unwrap_master_key(
                    config.wrapped_master_key_by_recovery,
                    normalized_recovery,
                    config.recovery_salt_b64,
                    n=config.scrypt_n,
                    r=config.scrypt_r,
                    p=config.scrypt_p,
                    key_length=config.key_length,
                    context=RECOVERY_WRAP_CONTEXT,
                )
            raise PermissionError("A valid PIN or recovery key is required.")

    def verify_pin(self, pin: str) -> bool:
        try:
            self.resolve_master_key(pin=pin, allow_session=False, track_pin_attempt=False)
            return True
        except Exception:
            return False

    def _validate_new_pin_is_different(self, new_pin: str) -> str:
        normalized_new_pin = validate_pin(new_pin)
        if self.verify_pin(normalized_new_pin):
            raise ValueError("New PIN must be different from current PIN.")
        return normalized_new_pin

    def set_pin_remembered(self, enabled: bool, pin: str, duration_key: str = "session") -> None:
        with self._lock:
            master_key = self.resolve_master_key(pin=pin, allow_session=False)
            if enabled:
                if duration_key not in self.REMEMBER_PIN_DURATION_OPTIONS:
                    raise ValueError("Remember PIN duration is invalid.")
                self._remembered_master_key = master_key
                self._is_pin_remembered = True
                self._remembered_duration_key = duration_key
                duration_seconds = self.REMEMBER_PIN_DURATION_OPTIONS[duration_key]
                self._remembered_until = (
                    None if duration_seconds is None else self._utc_now() + timedelta(seconds=duration_seconds)
                )
                return
            self.forget_pin_session()

    def change_pin(self, current_pin: str, new_pin: str) -> str:
        with self._lock:
            if not self.is_configured():
                raise ValueError("Vault security is not configured.")
            self._raise_if_security_action_locked(self.ACTION_PIN_OPERATION)
            master_key = self.resolve_master_key(pin=current_pin, allow_session=False)
            return self.change_pin_with_master_key(master_key, new_pin)

    def change_pin_with_recovery(self, recovery_key: str, new_pin: str) -> str:
        with self._lock:
            if not self.is_configured():
                raise ValueError("Vault security is not configured.")
            self._raise_if_security_action_locked(self.ACTION_PIN_OPERATION)
            master_key = self.resolve_master_key(recovery_key=recovery_key, allow_session=False)
            return self.change_pin_with_master_key(master_key, new_pin)

    def change_pin_with_master_key(self, master_key: bytes, new_pin: str) -> Optional[str]:
        with self._lock:
            normalized_new_pin = self._validate_new_pin_is_different(new_pin)
            existing = self.load_config()
            if existing is None or not self.is_configured():
                raise ValueError("Vault security is not configured.")
            rotated = self._replace_pin_wrapper(existing, master_key, normalized_new_pin)
            self._save_config(rotated)
            self._set_pin_enabled(True)
            self._set_security_cooldown("pin_operation_cooldown_until", self.PIN_OPERATION_COOLDOWN_SECONDS)
            self.forget_pin_session()
            self._reset_pin_attempt_state()
            return None

    def reset_pin_with_recovery(self, recovery_key: str, new_pin: str) -> Optional[str]:
        with self._lock:
            self._raise_if_security_action_locked(self.ACTION_PIN_OPERATION)
            master_key = self.resolve_master_key(recovery_key=recovery_key, allow_session=False)
            return self.change_pin_with_master_key(master_key, new_pin)

    def rotate_recovery_key(self, pin: str) -> str:
        with self._lock:
            if not self.is_configured():
                raise ValueError("Vault security is not configured.")
            self._raise_if_security_action_locked(self.ACTION_RECOVERY_KEY_ROTATION)
            master_key = self.resolve_master_key(pin=pin, allow_session=False)
            existing = self.load_config()
            if existing is None:
                raise ValueError("Vault security is not configured.")
            new_recovery_key = self._generate_unique_recovery_key()
            rotated = self._replace_recovery_wrapper(
                existing,
                master_key,
                normalize_recovery_key(new_recovery_key),
            )
            self._save_config(rotated)
            self._set_security_cooldown(
                "recovery_key_rotation_cooldown_until",
                self.RECOVERY_KEY_ROTATION_COOLDOWN_SECONDS,
            )
            self.forget_pin_session()
            return new_recovery_key

    def clear_pin_lockout_with_recovery(self, recovery_key: str) -> None:
        with self._lock:
            self.resolve_master_key(recovery_key=recovery_key, allow_session=False)
            self._reset_pin_attempt_state()
