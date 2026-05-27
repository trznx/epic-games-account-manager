import json
import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

try:
    import winreg
except ImportError:
    winreg = None

try:
    import psutil
except ImportError:
    psutil = None

from src.core.epic_saved_filter import (
    filter_epic_saved_transient_names,
    is_epic_saved_transient_top_level_name,
)
from src.core.profile_store import ProfileRecord, ProfileStore, utc_now_iso
from src.core.storage_paths import PROFILES_DIR


class EpicGamesError(Exception):
    pass


class AccountSwapper:
    EPIC_RUNNING_CACHE_TTL_SECONDS = 0.75
    EPIC_AUTH_LOG_SCAN_LIMIT = 4
    EPIC_LAUNCH_START_TIMEOUT_SECONDS = 6.0
    EPIC_LAUNCH_RETRY_ATTEMPTS = 2
    EPIC_LAUNCH_POLL_INTERVAL_SECONDS = 0.2
    EPIC_POST_SHUTDOWN_READY_TIMEOUT_SECONDS = 1.5
    EPIC_POST_SHUTDOWN_READY_INTERVAL_SECONDS = 0.1
    EPIC_REGISTRY_KEY = r"Software\Epic Games\Unreal Engine\Identifiers"
    EPIC_REGISTRY_VALUE = "AccountId"
    EPIC_INSTALL_REGISTRY = r"SOFTWARE\WOW6432Node\Epic Games\EpicGamesLauncher"
    EPIC_RUNTIME_PROCESSES = (
        "EpicGamesLauncher.exe",
        "EpicWebHelper.exe",
        "UnrealEngineLauncher.exe",
    )
    EPIC_KILL_TARGETS = (
        "EpicGamesLauncher.exe",
        "EpicWebHelper.exe",
        "UnrealEngineLauncher.exe",
        "EpicOnlineServices.exe",
        "EpicOnlineServicesHost.exe",
        "EOSOverlayRenderer-Win64-Shipping.exe",
    )

    CODE_SUCCESS_PROFILE_SAVED = "PROFILE_SAVED"
    CODE_SUCCESS_PROFILE_UPDATED = "PROFILE_UPDATED"
    CODE_SUCCESS_PROFILE_DELETED = "PROFILE_DELETED"
    CODE_SUCCESS_PROFILE_RENAMED = "PROFILE_RENAMED"
    CODE_SUCCESS_PROFILE_ORDER_UPDATED = "PROFILE_ORDER_UPDATED"
    CODE_SUCCESS_SWITCHED = "PROFILE_SWITCHED"
    CODE_SUCCESS_PREPARED = "NEW_LOGIN_PREPARED"
    CODE_SUCCESS_ALREADY_CLOSED = "EPIC_ALREADY_CLOSED"
    CODE_SUCCESS_REGISTRY_SKIPPED = "REGISTRY_SKIPPED"
    CODE_SUCCESS_SYNCED = "PROFILE_SYNCED"

    CODE_ERROR_NAME_EMPTY = "NAME_EMPTY"
    CODE_ERROR_NAME_INVALID_CHARACTERS = "NAME_INVALID_CHARACTERS"
    CODE_ERROR_NAME_LENGTH = "NAME_LENGTH_INVALID"
    CODE_ERROR_NAME_TAKEN = "NAME_TAKEN"
    CODE_ERROR_EPIC_NOT_INSTALLED = "EPIC_NOT_INSTALLED"
    CODE_ERROR_NOT_LOGGED_IN = "NOT_LOGGED_IN"
    CODE_ERROR_SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
    CODE_ERROR_PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND"
    CODE_ERROR_ACCOUNT_EXISTS = "ACCOUNT_ALREADY_SAVED"
    CODE_ERROR_PERMISSION_DENIED = "PERMISSION_DENIED"
    CODE_ERROR_PROCESS_RUNNING = "PROCESS_RUNNING"
    CODE_ERROR_UNKNOWN = "UNKNOWN_ERROR"
    CODE_ERROR_SYNC_FAILED = "ACTIVE_SYNC_FAILED"
    CODE_ERROR_SYNC_ONLY_ACTIVE = "SYNC_ONLY_ACTIVE_PROFILE"
    CODE_ERROR_LAUNCHER_NOT_FOUND = "LAUNCHER_NOT_FOUND"
    CODE_ERROR_INVALID_REFERENCE = "INVALID_PROFILE_REFERENCE"
    CODE_ERROR_INVALID_PROFILE_ORDER = "INVALID_PROFILE_ORDER"
    EPIC_LOG_ACTIVITY_MARKERS = (
        "userid=",
        "/users/",
        "presence/api/v1/_/",
        "socialban/api/public/v1/",
        "settings/public/users/",
        "OnLoginComplete",
    )
    EPIC_LOGIN_ROUTE_PATTERN = re.compile(r"SignInRouter.*GoToUrl\('/id/login", re.IGNORECASE)
    EPIC_LOGGED_OUT_PATTERN = re.compile(r"OnLoginChanged\s*-\s*(LoggedOut|NotLoggedIn)\b", re.IGNORECASE)
    EPIC_LOGGED_IN_PATTERN = re.compile(r"OnLoginChanged\s*-\s*LoggedIn\b", re.IGNORECASE)
    EPIC_LOGIN_SUCCESS_PATTERN = re.compile(
        r"FAccountService::OnLoginComplete\s*-\s*0\s+TRUE\s+([a-f0-9]{32})",
        re.IGNORECASE,
    )
    EPIC_LOG_TIMESTAMP_PATTERN = re.compile(
        r"^\[(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2}):(\d{3})\]"
    )

    def __init__(
        self,
        profiles_dir: Optional[str] = None,
        epic_saved_path: Optional[str] = None,
    ):
        if epic_saved_path:
            self.epic_saved_path = Path(epic_saved_path)
        else:
            self.epic_saved_path = Path(os.path.expandvars(r"%localappdata%\EpicGamesLauncher\Saved"))

        profiles_root = Path(profiles_dir) if profiles_dir else PROFILES_DIR
        self.store = ProfileStore(profiles_root)
        self.profiles_path = self.store.profiles_path
        self._launcher_path_cache = None
        self._epic_install_path_cache: Optional[Path] = None
        self._epic_install_path_cache_ready = False
        self._is_epic_installed_cache: Optional[bool] = None
        self._last_prepared_or_switched_profile_id: Optional[str] = None
        self._epic_running_cache_value: Optional[bool] = None
        self._epic_running_cache_expires_at: float = 0.0
        self._recent_log_auth_state_cache: Dict[str, Dict[str, object]] = {}
        self._environment_cache_lock = threading.RLock()

    def run_startup_maintenance(self) -> None:
        self.store.run_startup_maintenance()
        self._cleanup_unlocked_profile_payloads()

    def prime_environment_cache(self) -> None:
        self.get_epic_install_path()
        self._get_epic_launcher_path()
        self.is_epic_installed()

    def _ensure_profiles_dir(self) -> None:
        self.store.ensure_profiles_dir()

    def _discover_epic_install_path(self) -> Optional[Path]:
        if winreg is not None:
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.EPIC_INSTALL_REGISTRY)
                value, _ = winreg.QueryValueEx(key, "AppDataPath")
                winreg.CloseKey(key)
                if value and os.path.exists(value):
                    return Path(value)
            except Exception:
                pass

        default_paths = [
            Path(r"C:\Program Files (x86)\Epic Games"),
            Path(r"C:\Program Files\Epic Games"),
            Path(r"D:\Epic Games"),
            Path(r"E:\Epic Games"),
        ]
        for path in default_paths:
            if path.exists():
                return path
        return None

    def get_epic_install_path(self) -> Optional[Path]:
        with self._environment_cache_lock:
            if not self._epic_install_path_cache_ready:
                self._epic_install_path_cache = self._discover_epic_install_path()
                self._epic_install_path_cache_ready = True
            return self._epic_install_path_cache

    def is_epic_installed(self) -> bool:
        with self._environment_cache_lock:
            if self._is_epic_installed_cache is None:
                launcher = self._get_epic_launcher_path()
                self._is_epic_installed_cache = bool(
                    (launcher and launcher.exists())
                    or self.epic_saved_path.parent.exists()
                    or self.get_epic_install_path() is not None
                )
            return self._is_epic_installed_cache

    def is_user_logged_in(self) -> bool:
        if not self.epic_saved_path.exists():
            return False

        config_dir = self.epic_saved_path / "Config"
        if not config_dir.exists():
            return False

        critical_paths = [
            self.epic_saved_path / "Config" / "Windows" / "Engine.ini",
            self.epic_saved_path / "Data",
        ]
        for item in critical_paths:
            if item.exists():
                return True

        data_dir = self.epic_saved_path / "Data"
        if data_dir.exists():
            try:
                return any(data_dir.iterdir())
            except Exception:
                return False
        return False

    def check_system_ready(self) -> Tuple[bool, str]:
        if not self.is_epic_installed():
            return False, self.CODE_ERROR_EPIC_NOT_INSTALLED
        if not self.is_user_logged_in():
            return False, self.CODE_ERROR_NOT_LOGGED_IN
        return True, self.CODE_SUCCESS_ALREADY_CLOSED

    def _get_current_session_config_paths(self) -> List[Path]:
        return [
            self.epic_saved_path / "Config" / "WindowsEditor" / "GameUserSettings.ini",
            self.epic_saved_path / "Config" / "Windows" / "GameUserSettings.ini",
            self.epic_saved_path / "Config" / "Windows" / "Engine.ini",
        ]

    def _get_current_session_data_paths(self, account_id: str) -> List[Path]:
        data_dir = self.epic_saved_path / "Data"
        return [
            data_dir / f"{account_id}.dat",
            data_dir / f"OC_{account_id}.dat",
        ]

    def _get_latest_session_account_id_from_data(self) -> Optional[str]:
        data_dir = self.epic_saved_path / "Data"
        if not data_dir.exists():
            return None

        latest_oc: Tuple[Optional[str], float] = (None, -1.0)
        latest_any: Tuple[Optional[str], float] = (None, -1.0)

        try:
            for path in data_dir.iterdir():
                if not path.is_file():
                    continue
                name = path.name
                account_id = None
                is_owned_content = False
                if name.startswith("OC_") and name.endswith(".dat"):
                    candidate = name[3:-4]
                    account_id = candidate if len(candidate) == 32 else None
                    is_owned_content = True
                elif name.endswith(".dat"):
                    candidate = name[:-4]
                    account_id = candidate if len(candidate) == 32 else None

                if not account_id:
                    continue

                try:
                    modified_at = path.stat().st_mtime
                except Exception:
                    continue

                if modified_at > latest_any[1]:
                    latest_any = (account_id, modified_at)
                if is_owned_content and modified_at > latest_oc[1]:
                    latest_oc = (account_id, modified_at)
        except Exception:
            return None

        return latest_oc[0] or latest_any[0]

    def _get_recent_launcher_log_paths(self, limit: int = None) -> List[Path]:
        logs_dir = self.epic_saved_path / "Logs"
        if not logs_dir.exists():
            return []
        max_logs = limit or self.EPIC_AUTH_LOG_SCAN_LIMIT
        try:
            candidates = sorted(
                logs_dir.glob("EpicGamesLauncher*.log"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
        except Exception:
            return []
        return candidates[:max_logs]

    def _parse_epic_log_timestamp(self, line: str) -> Optional[datetime]:
        match = self.EPIC_LOG_TIMESTAMP_PATTERN.match(line)
        if not match:
            return None
        try:
            year, month, day, hour, minute, second, millisecond = map(int, match.groups())
            return datetime(year, month, day, hour, minute, second, millisecond * 1000, tzinfo=timezone.utc)
        except ValueError:
            return None

    @staticmethod
    def _empty_log_auth_state() -> dict:
        return {
            "latest_login_success": None,
            "latest_login_state": None,
            "latest_account_activity": None,
            "latest_negative": None,
        }

    def _build_recent_log_signature(self, log_paths: List[Path]) -> Tuple[Tuple[str, int, float], ...]:
        signature = []
        for log_path in log_paths:
            try:
                stat_result = log_path.stat()
                signature.append((str(log_path), int(stat_result.st_size), float(stat_result.st_mtime)))
            except Exception:
                signature.append((str(log_path), -1, -1.0))
        return tuple(signature)

    def _get_recent_log_auth_state(self, account_id: str) -> dict:
        state = self._empty_log_auth_state()
        log_paths = self._get_recent_launcher_log_paths()
        if not log_paths:
            return state

        normalized_account_id = str(account_id or "").lower()
        log_signature = self._build_recent_log_signature(log_paths)
        cached_entry = self._recent_log_auth_state_cache.get(normalized_account_id)
        if cached_entry and cached_entry.get("signature") == log_signature:
            return dict(cached_entry.get("state") or state)

        for log_path in log_paths:
            try:
                with open(log_path, "r", encoding="utf-8", errors="ignore") as handle:
                    lines = handle.readlines()[-1200:]
            except Exception:
                continue

            for raw_line in lines:
                line = raw_line.strip()
                if not line:
                    continue
                timestamp = self._parse_epic_log_timestamp(line)
                if timestamp is None:
                    continue

                login_success_match = self.EPIC_LOGIN_SUCCESS_PATTERN.search(line)
                if login_success_match and login_success_match.group(1).lower() == normalized_account_id:
                    if state["latest_login_success"] is None or timestamp > state["latest_login_success"]:
                        state["latest_login_success"] = timestamp

                if self.EPIC_LOGGED_IN_PATTERN.search(line):
                    if state["latest_login_state"] is None or timestamp > state["latest_login_state"]:
                        state["latest_login_state"] = timestamp

                if self.EPIC_LOGIN_ROUTE_PATTERN.search(line) or self.EPIC_LOGGED_OUT_PATTERN.search(line):
                    if state["latest_negative"] is None or timestamp > state["latest_negative"]:
                        state["latest_negative"] = timestamp

                lowered = line.lower()
                if normalized_account_id in lowered and any(marker.lower() in lowered for marker in self.EPIC_LOG_ACTIVITY_MARKERS):
                    if state["latest_account_activity"] is None or timestamp > state["latest_account_activity"]:
                        state["latest_account_activity"] = timestamp

        self._recent_log_auth_state_cache[normalized_account_id] = {
            "signature": log_signature,
            "state": dict(state),
        }
        return state

    def _has_remember_me_session_data(self) -> bool:
        for path in self._get_current_session_config_paths():
            if not path.exists():
                continue
            try:
                remember_me_section = False
                remember_me_enabled = None
                remember_me_data_present = False
                with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                    for raw_line in handle:
                        line = raw_line.strip()
                        if not line:
                            continue
                        if line.startswith("["):
                            remember_me_section = line.lower() == "[rememberme]"
                            continue
                        if not remember_me_section:
                            continue
                        lower_line = line.lower()
                        if lower_line.startswith("enable="):
                            remember_me_enabled = lower_line.split("=", 1)[1].strip() == "true"
                        elif lower_line.startswith("data="):
                            remember_me_data_present = bool(line.split("=", 1)[1].strip())
                if remember_me_data_present and (remember_me_enabled is None or remember_me_enabled):
                    return True
            except Exception:
                continue
        return False

    def has_verified_current_session(self) -> bool:
        account_id = self.get_current_session_account_id()
        if not account_id or not self.epic_saved_path.exists():
            return False

        if not self._has_remember_me_session_data():
            return False

        if not any(path.exists() for path in self._get_current_session_data_paths(account_id)):
            return False

        if not self.is_epic_running():
            return False

        auth_state = self._get_recent_log_auth_state(account_id)
        latest_positive = max(
            [ts for ts in (auth_state["latest_login_success"], auth_state["latest_login_state"], auth_state["latest_account_activity"]) if ts],
            default=None,
        )
        latest_negative = auth_state["latest_negative"]

        if latest_positive is None:
            return False
        if latest_negative is not None and latest_negative >= latest_positive:
            return False
        return True

    def _has_current_session_candidate(self, account_id: Optional[str]) -> bool:
        if not account_id or not self.epic_saved_path.exists():
            return False
        if self._has_remember_me_session_data():
            return True
        return any(path.exists() for path in self._get_current_session_data_paths(account_id))

    def _get_registry_account_id(self) -> Optional[str]:
        if winreg is None:
            return None
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.EPIC_REGISTRY_KEY)
            value, _ = winreg.QueryValueEx(key, self.EPIC_REGISTRY_VALUE)
            winreg.CloseKey(key)
            return value
        except Exception:
            return None

    def _set_registry_account_id(self, account_id: str) -> Tuple[bool, str]:
        if winreg is None:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        if not account_id:
            return False, self.CODE_ERROR_INVALID_REFERENCE
        try:
            key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.EPIC_REGISTRY_KEY)
            winreg.SetValueEx(key, self.EPIC_REGISTRY_VALUE, 0, winreg.REG_SZ, account_id)
            winreg.CloseKey(key)
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _clear_registry_account_id(self) -> Tuple[bool, str]:
        if winreg is None:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        try:
            key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.EPIC_REGISTRY_KEY)
            try:
                winreg.DeleteValue(key, self.EPIC_REGISTRY_VALUE)
            except FileNotFoundError:
                pass
            finally:
                winreg.CloseKey(key)
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _save_registry_to_file(self, profile_id: str) -> Tuple[bool, str]:
        current_account_id = self.get_current_session_account_id() or self.get_current_account_id()
        data = {
            "account_id": current_account_id,
            "registry_key": self.EPIC_REGISTRY_KEY,
            "save_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            with open(self.store.registry_backup_path(profile_id), "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _restore_registry_from_file(self, profile_id: str) -> Tuple[bool, str]:
        registry_file = self.store.registry_backup_path(profile_id)
        if not registry_file.exists():
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        try:
            with open(registry_file, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            account_id = payload.get("account_id")
            if account_id:
                return self._set_registry_account_id(account_id)
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        except json.JSONDecodeError:
            return False, self.CODE_ERROR_UNKNOWN
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _restore_registry_from_bytes(self, registry_backup_bytes: Optional[bytes]) -> Tuple[bool, str]:
        if not registry_backup_bytes:
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        try:
            payload = json.loads(bytes(registry_backup_bytes).decode("utf-8"))
            account_id = payload.get("account_id")
            if account_id:
                return self._set_registry_account_id(account_id)
            return True, self.CODE_SUCCESS_REGISTRY_SKIPPED
        except json.JSONDecodeError:
            return False, self.CODE_ERROR_UNKNOWN
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def get_current_account_id(self) -> Optional[str]:
        return self._get_registry_account_id()

    def get_current_session_account_id(self) -> Optional[str]:
        if not self.epic_saved_path.exists():
            return None
        return self._get_latest_session_account_id_from_data() or self.get_current_account_id()

    def get_current_session_candidate_account_id(self) -> Optional[str]:
        account_id = self.get_current_session_account_id()
        if not self._has_current_session_candidate(account_id):
            return None
        return account_id

    def get_last_prepared_or_switched_profile_id(self) -> Optional[str]:
        return self._last_prepared_or_switched_profile_id

    def get_profile_account_id(self, profile_ref: str) -> Optional[str]:
        profile = self.store.resolve_profile(profile_ref)
        return profile.account_id if profile else None

    def get_active_profile(self) -> Optional[ProfileRecord]:
        if not self.has_verified_current_session():
            return None
        return self.store.find_by_account_id(self.get_current_session_account_id())

    def get_active_profile_name(self) -> Optional[str]:
        active = self.get_active_profile()
        return active.display_name if active else None

    def get_active_profile_id(self) -> Optional[str]:
        active = self.get_active_profile()
        return active.id if active else None

    def get_session_candidate_profile(self) -> Optional[ProfileRecord]:
        account_id = self.get_current_session_candidate_account_id()
        if not account_id:
            return None
        return self.store.find_by_account_id(account_id)

    def get_session_candidate_profile_id(self) -> Optional[str]:
        candidate = self.get_session_candidate_profile()
        return candidate.id if candidate else None

    def get_session_bound_profile_ids(self) -> List[str]:
        session_bound_ids: List[str] = []

        def add_profile_id(profile_id: Optional[str]) -> None:
            if profile_id and profile_id not in session_bound_ids:
                session_bound_ids.append(profile_id)

        add_profile_id(self.get_active_profile_id())
        add_profile_id(self.get_session_candidate_profile_id())

        pending_profile_id = self._last_prepared_or_switched_profile_id
        if pending_profile_id and self.store.resolve_profile(pending_profile_id):
            add_profile_id(pending_profile_id)

        return session_bound_ids

    def is_profile_session_bound(self, profile_ref: str) -> bool:
        profile = self.store.resolve_profile(profile_ref)
        if profile is None:
            return False
        return profile.id in self.get_session_bound_profile_ids()

    def get_locked_session_conflict_profile(self) -> Optional[ProfileRecord]:
        for profile_id in self.get_session_bound_profile_ids():
            profile = self.store.resolve_profile(profile_id)
            if profile is not None and bool(profile.is_locked):
                return profile
        return None

    def get_locked_session_conflict_profile_id(self) -> Optional[str]:
        conflict_profile = self.get_locked_session_conflict_profile()
        return conflict_profile.id if conflict_profile else None

    def is_account_id_saved(self) -> bool:
        return self.get_active_profile() is not None

    @staticmethod
    def _remove_readonly(func, path, excinfo):
        import stat

        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except Exception:
            pass

    def _safe_rmtree(self, path: Path) -> Tuple[bool, str]:
        try:
            if path.exists():
                shutil.rmtree(path, onerror=self._remove_readonly)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _copy_directory(
        self,
        src: Path,
        dst: Path,
        *,
        ignore: Optional[Callable[[str, List[str]], Iterable[str]]] = None,
    ) -> Tuple[bool, str]:
        try:
            if not src.exists():
                return False, self.CODE_ERROR_SESSION_NOT_FOUND
            if dst.exists():
                success, code = self._safe_rmtree(dst)
                if not success:
                    return False, code
            shutil.copytree(src, dst, ignore=ignore)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    @staticmethod
    def _same_path(left: Path, right: Path) -> bool:
        return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(os.path.abspath(str(right)))

    def _build_epic_saved_snapshot_ignore(self, snapshot_root: Path):
        def ignore(current_dir: str, names: List[str]):
            current_path = Path(current_dir)
            if not self._same_path(current_path, snapshot_root):
                return []
            return sorted(filter_epic_saved_transient_names(names))

        return ignore

    def _copy_epic_saved_snapshot(self, dst: Path) -> Tuple[bool, str]:
        return self._copy_directory(
            self.epic_saved_path,
            dst,
            ignore=self._build_epic_saved_snapshot_ignore(self.epic_saved_path),
        )

    def _write_payload_files_to_directory(self, payload_files: List[Dict[str, bytes]], destination: Path) -> Tuple[bool, str]:
        try:
            if destination.exists():
                success, code = self._safe_rmtree(destination)
                if not success:
                    return False, code
            destination.mkdir(parents=True, exist_ok=True)
            for payload_file in list(payload_files or []):
                relative_path = Path(str(payload_file.get("relative_path") or "").replace("\\", "/"))
                if relative_path.is_absolute() or ".." in relative_path.parts:
                    return False, self.CODE_ERROR_UNKNOWN
                target_path = destination / relative_path
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with open(target_path, "wb") as handle:
                    handle.write(bytes(payload_file.get("data") or b""))
            return True, self.CODE_SUCCESS_ALREADY_CLOSED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _remove_epic_saved_transient_entries(self, root: Path) -> None:
        if not root.exists() or not root.is_dir():
            return
        for child in list(root.iterdir()):
            if not is_epic_saved_transient_top_level_name(child.name):
                continue
            try:
                if child.is_dir():
                    shutil.rmtree(child, onerror=self._remove_readonly)
                else:
                    os.chmod(child, 0o666)
                    child.unlink()
            except Exception:
                continue

    def _cleanup_unlocked_profile_payloads(self) -> None:
        for profile in self.store.list_profiles():
            if bool(profile.is_locked):
                continue
            self._remove_epic_saved_transient_entries(self.store.payload_path(profile.id))

    def _create_backup(self, source: Path) -> Tuple[bool, Path, str]:
        if not source.exists():
            return False, Path(), self.CODE_ERROR_PROFILE_NOT_FOUND
        backup_path = source.parent / "{0}_backup_{1}".format(source.name, int(time.time()))
        try:
            if backup_path.exists():
                self._safe_rmtree(backup_path)
            shutil.copytree(source, backup_path)
            return True, backup_path, self.CODE_SUCCESS_ALREADY_CLOSED
        except Exception:
            return False, Path(), self.CODE_ERROR_UNKNOWN

    def _restore_backup(self, backup: Path, target: Path) -> Tuple[bool, str]:
        if not backup.exists():
            return False, self.CODE_ERROR_UNKNOWN
        try:
            if target.exists():
                self._safe_rmtree(target)
            shutil.copytree(backup, target)
            self._safe_rmtree(backup)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _cleanup_backup(self, backup: Path) -> None:
        if backup.exists():
            self._safe_rmtree(backup)

    def _prepare_profile_environment_common(
        self,
        profile: ProfileRecord,
        *,
        payload_source_dir: Optional[Path] = None,
        payload_files: Optional[List[Dict[str, bytes]]] = None,
        registry_backup_bytes: Optional[bytes] = None,
    ) -> Tuple[bool, str]:
        source_profile = self.get_active_profile() or self.get_session_candidate_profile()

        success, code = self.kill_epic_process()
        if not success:
            return False, code

        if not self._wait_for_post_shutdown_readiness():
            return False, self.CODE_ERROR_PROCESS_RUNNING

        if source_profile and source_profile.id != profile.id and self.epic_saved_path.exists():
            sync_success, sync_code = self._sync_profile_payload_snapshot(source_profile)
            if not sync_success:
                return False, sync_code

        try:
            if payload_source_dir is not None:
                success, code = self._copy_directory(payload_source_dir, self.epic_saved_path)
                if not success:
                    return False, code
            else:
                success, code = self._write_payload_files_to_directory(payload_files or [], self.epic_saved_path)
                if not success:
                    return False, code

            reg_success, reg_code = (
                self._restore_registry_from_file(profile.id)
                if registry_backup_bytes is None
                else self._restore_registry_from_bytes(registry_backup_bytes)
            )
            if not reg_success:
                return False, reg_code

            switched_at = utc_now_iso()
            self.store.update_profile_metadata(
                profile.id,
                last_used_at=switched_at,
                last_switched_at=switched_at,
            )
            self._last_prepared_or_switched_profile_id = profile.id
            return True, self.CODE_SUCCESS_SWITCHED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def prepare_profile_environment(self, profile_ref: str) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND
        return self._prepare_profile_environment_common(
            profile,
            payload_source_dir=self.store.payload_path(profile.id),
        )

    def prepare_profile_environment_from_entries(
        self,
        profile_ref: str,
        payload_files: List[Dict[str, bytes]],
        registry_backup_bytes: Optional[bytes],
    ) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND
        return self._prepare_profile_environment_common(
            profile,
            payload_files=payload_files,
            registry_backup_bytes=registry_backup_bytes,
        )

    def is_epic_saved_exists(self) -> bool:
        return self.epic_saved_path.exists()

    def is_epic_running(self) -> bool:
        return self._is_epic_running()

    def _is_epic_running(self) -> bool:
        now = time.monotonic()
        if self._epic_running_cache_value is not None and now < self._epic_running_cache_expires_at:
            return self._epic_running_cache_value
        running = self._has_running_processes(self.EPIC_RUNTIME_PROCESSES)
        self._set_epic_running_cache(running)
        return running

    def _set_epic_running_cache(self, value: bool) -> None:
        self._epic_running_cache_value = value
        self._epic_running_cache_expires_at = time.monotonic() + self.EPIC_RUNNING_CACHE_TTL_SECONDS

    def _invalidate_epic_running_cache(self) -> None:
        self._epic_running_cache_value = None
        self._epic_running_cache_expires_at = 0.0

    @staticmethod
    def _wait_for_condition(
        predicate,
        *,
        timeout: float,
        interval: float,
    ) -> bool:
        deadline = time.monotonic() + max(0.0, timeout)
        last_result = False
        while True:
            last_result = bool(predicate())
            if last_result:
                return True
            if time.monotonic() >= deadline:
                return last_result
            time.sleep(max(0.01, interval))

    def _collect_named_processes(self, targets) -> List["psutil.Process"]:
        if psutil is None:
            return []
        target_names = set(targets)
        matches = []
        seen_pids = set()
        try:
            for process in psutil.process_iter(["pid", "name"]):
                try:
                    process_name = process.info.get("name")
                    process_pid = process.info.get("pid", process.pid)
                    if process_name in target_names and process_pid not in seen_pids:
                        seen_pids.add(process_pid)
                        matches.append(process)
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
        except Exception:
            return []
        return matches

    def _has_running_processes(self, targets) -> bool:
        return bool(self._collect_named_processes(targets))

    def _has_launcher_runtime_processes(self) -> bool:
        return self._has_running_processes(self.EPIC_RUNTIME_PROCESSES)

    def _expand_process_tree(self, processes: List["psutil.Process"]) -> List["psutil.Process"]:
        if psutil is None:
            return []
        expanded = []
        seen_pids = set()

        def add_process(process) -> None:
            try:
                pid = process.pid
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                return
            if pid in seen_pids:
                return
            seen_pids.add(pid)
            expanded.append(process)

        for process in processes:
            add_process(process)
            try:
                for child in process.children(recursive=True):
                    add_process(child)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        return expanded

    def _kill_processes(self, processes: List["psutil.Process"]) -> bool:
        if psutil is None:
            return False
        killed_any = False
        for process in processes:
            try:
                process.kill()
                killed_any = True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception:
                continue
        return killed_any

    def _wait_for_processes_to_exit(self, processes: List["psutil.Process"], timeout: float) -> bool:
        if psutil is None:
            return True
        candidates = []
        for process in processes:
            try:
                if process.is_running():
                    candidates.append(process)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        if not candidates:
            return True
        try:
            _, alive = psutil.wait_procs(candidates, timeout=max(0.0, timeout))
        except Exception:
            alive = candidates
        for process in alive:
            try:
                if process.is_running():
                    return False
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return True

    def kill_epic_process(self) -> Tuple[bool, str]:
        if psutil is None:
            return False, self.CODE_ERROR_PROCESS_RUNNING

        self._invalidate_epic_running_cache()
        start_time = time.monotonic()
        initial_processes = self._expand_process_tree(self._collect_named_processes(self.EPIC_KILL_TARGETS))
        if not initial_processes:
            self._set_epic_running_cache(False)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED

        self._kill_processes(initial_processes)
        if self._wait_for_processes_to_exit(initial_processes, timeout=3.0):
            self._set_epic_running_cache(False)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED

        remaining_timeout = max(0.0, 10.0 - (time.monotonic() - start_time))
        fallback_processes = self._expand_process_tree(self._collect_named_processes(self.EPIC_KILL_TARGETS))
        if not fallback_processes:
            self._set_epic_running_cache(False)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED

        self._kill_processes(fallback_processes)
        if self._wait_for_processes_to_exit(fallback_processes, timeout=remaining_timeout):
            self._set_epic_running_cache(False)
            return True, self.CODE_SUCCESS_ALREADY_CLOSED

        self._invalidate_epic_running_cache()
        return False, self.CODE_ERROR_PROCESS_RUNNING

    def _get_epic_launcher_path(self) -> Optional[Path]:
        if self._launcher_path_cache and self._launcher_path_cache.exists():
            return self._launcher_path_cache

        defaults = [
            r"C:\Program Files (x86)\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe",
            r"C:\Program Files (x86)\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
            r"C:\Program Files\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe",
            r"C:\Program Files\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
            r"D:\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe",
            r"D:\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
            r"E:\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe",
        ]
        for candidate in defaults:
            path = Path(candidate)
            if path.exists():
                self._launcher_path_cache = path
                return path

        install_path = self.get_epic_install_path()
        if install_path:
            possible = [
                install_path / "Launcher" / "Portal" / "Binaries" / "Win32" / "EpicGamesLauncher.exe",
                install_path / "Launcher" / "Portal" / "Binaries" / "Win64" / "EpicGamesLauncher.exe",
            ]
            for exe_path in possible:
                if exe_path.exists():
                    self._launcher_path_cache = exe_path
                    return exe_path
        return None

    def _wait_for_post_shutdown_readiness(self) -> bool:
        def ready() -> bool:
            if self._has_running_processes(self.EPIC_KILL_TARGETS):
                return False
            parent = self.epic_saved_path.parent
            try:
                if parent.exists():
                    with os.scandir(parent):
                        pass
                if self.epic_saved_path.exists():
                    with os.scandir(self.epic_saved_path):
                        pass
                return True
            except (PermissionError, OSError):
                return False

        return self._wait_for_condition(
            ready,
            timeout=self.EPIC_POST_SHUTDOWN_READY_TIMEOUT_SECONDS,
            interval=self.EPIC_POST_SHUTDOWN_READY_INTERVAL_SECONDS,
        )

    def _wait_for_launcher_start(self) -> bool:
        self._invalidate_epic_running_cache()
        return self._wait_for_condition(
            self._has_launcher_runtime_processes,
            timeout=self.EPIC_LAUNCH_START_TIMEOUT_SECONDS,
            interval=self.EPIC_LAUNCH_POLL_INTERVAL_SECONDS,
        )

    def start_epic_launcher(self) -> Tuple[bool, str]:
        launcher = self._get_epic_launcher_path()
        try:
            if launcher and launcher.exists():
                for _ in range(self.EPIC_LAUNCH_RETRY_ATTEMPTS):
                    subprocess.Popen([str(launcher)], cwd=str(launcher.parent))
                    if self._wait_for_launcher_start():
                        self._invalidate_epic_running_cache()
                        return True, self.CODE_SUCCESS_SWITCHED
            else:
                os.startfile("com.epicgames.launcher://")
                if self._wait_for_launcher_start():
                    self._invalidate_epic_running_cache()
                    return True, self.CODE_SUCCESS_SWITCHED
            self._invalidate_epic_running_cache()
            return False, self.CODE_ERROR_UNKNOWN
        except FileNotFoundError:
            return False, self.CODE_ERROR_LAUNCHER_NOT_FOUND
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def _validate_profile_name(self, name: str) -> Tuple[bool, str]:
        validation_error = self.store.validate_display_name(name)
        if validation_error:
            return False, validation_error
        return True, name.strip()

    def list_profiles_data(self) -> List[dict]:
        return [profile.to_dict() for profile in self.store.list_profiles()]

    def get_profiles(self) -> List[str]:
        return sorted([profile.display_name for profile in self.store.list_profiles()])

    def _resolve_profile(self, profile_ref: str) -> Optional[ProfileRecord]:
        return self.store.resolve_profile(profile_ref)

    def _sync_profile_payload(self, profile: ProfileRecord) -> Tuple[bool, str]:
        if bool(profile.is_locked):
            return True, self.CODE_SUCCESS_SYNCED
        if not self.has_verified_current_session():
            return True, self.CODE_SUCCESS_SYNCED
        if not self.epic_saved_path.exists():
            return False, self.CODE_ERROR_SESSION_NOT_FOUND

        return self._sync_profile_payload_snapshot(profile)

    def _sync_profile_payload_snapshot(self, profile: ProfileRecord) -> Tuple[bool, str]:
        if bool(profile.is_locked):
            return True, self.CODE_SUCCESS_SYNCED
        if not self.epic_saved_path.exists():
            return False, self.CODE_ERROR_SESSION_NOT_FOUND

        payload_path = self.store.payload_path(profile.id)
        success, code = self._copy_epic_saved_snapshot(payload_path)
        if not success:
            return False, code

        reg_success, reg_code = self._save_registry_to_file(profile.id)
        if not reg_success:
            return False, reg_code

        self.store.update_profile_metadata(
            profile.id,
            account_id=self.get_current_session_account_id() or self.get_current_account_id() or profile.account_id,
            last_synced_at=utc_now_iso(),
        )
        return True, self.CODE_SUCCESS_SYNCED

    def sync_active_profile(self) -> Tuple[bool, str]:
        active_profile = self.get_active_profile()
        if active_profile is None:
            return True, self.CODE_SUCCESS_SYNCED
        return self._sync_profile_payload(active_profile)

    def save_profile(self, name: str) -> Tuple[bool, str]:
        is_valid, normalized = self._validate_profile_name(name)
        if not is_valid:
            return False, normalized

        if not self.is_epic_installed():
            return False, self.CODE_ERROR_EPIC_NOT_INSTALLED
        if not self.epic_saved_path.exists():
            return False, self.CODE_ERROR_SESSION_NOT_FOUND
        if not self.is_user_logged_in():
            return False, self.CODE_ERROR_NOT_LOGGED_IN
        if self.store.display_name_exists(normalized):
            return False, self.CODE_ERROR_NAME_TAKEN
        if self.is_account_id_saved():
            return False, self.CODE_ERROR_ACCOUNT_EXISTS

        current_account_id = self.get_current_session_account_id() or self.get_current_account_id()
        profile = self.store.create_profile(normalized, current_account_id)
        success, code = self._copy_epic_saved_snapshot(self.store.payload_path(profile.id))
        if not success:
            self.store.delete_profile(profile.id)
            return False, code

        reg_success, reg_code = self._save_registry_to_file(profile.id)
        if not reg_success:
            self.store.delete_profile(profile.id)
            return False, reg_code

        self.store.update_profile_metadata(
            profile.id,
            account_id=current_account_id,
            last_synced_at=utc_now_iso(),
            last_used_at=utc_now_iso(),
        )
        self._last_prepared_or_switched_profile_id = profile.id
        return True, self.CODE_SUCCESS_PROFILE_SAVED

    def delete_profile(self, profile_ref: str) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND
        try:
            self.store.delete_profile(profile.id)
            return True, self.CODE_SUCCESS_PROFILE_DELETED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def rename_profile(self, profile_ref: str, new_name: str) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND

        is_valid, normalized = self._validate_profile_name(new_name)
        if not is_valid:
            return False, normalized
        if self.store.display_name_exists(normalized, exclude_profile_id=profile.id):
            return False, self.CODE_ERROR_NAME_TAKEN

        try:
            self.store.update_profile_metadata(profile.id, display_name=normalized)
            return True, self.CODE_SUCCESS_PROFILE_RENAMED
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def reorder_profiles(self, ordered_profile_ids: List[str]) -> Tuple[bool, str]:
        try:
            self.store.save_profile_order(list(ordered_profile_ids or []))
            return True, self.CODE_SUCCESS_PROFILE_ORDER_UPDATED
        except ValueError:
            return False, self.CODE_ERROR_INVALID_PROFILE_ORDER
        except PermissionError:
            return False, self.CODE_ERROR_PERMISSION_DENIED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN

    def update_profile(self, profile_ref: str) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND
        active_profile = self.get_active_profile()
        if active_profile is None or active_profile.id != profile.id:
            return False, self.CODE_ERROR_SYNC_ONLY_ACTIVE
        if not self.epic_saved_path.exists():
            return False, self.CODE_ERROR_SESSION_NOT_FOUND
        if not self.has_verified_current_session():
            return False, self.CODE_ERROR_NOT_LOGGED_IN

        payload_path = self.store.payload_path(profile.id)
        backup_success, backup_path, backup_code = self._create_backup(payload_path)
        if not backup_success:
            return False, backup_code

        try:
            self._safe_rmtree(payload_path)
            success, code = self._copy_epic_saved_snapshot(payload_path)
            if not success:
                self._restore_backup(backup_path, payload_path)
                return False, code
            reg_success, reg_code = self._save_registry_to_file(profile.id)
            if not reg_success:
                self._restore_backup(backup_path, payload_path)
                return False, reg_code
            self.store.update_profile_metadata(
                profile.id,
                account_id=self.get_current_session_account_id() or self.get_current_account_id(),
                last_synced_at=utc_now_iso(),
                last_used_at=utc_now_iso(),
            )
            self._cleanup_backup(backup_path)
            return True, self.CODE_SUCCESS_PROFILE_UPDATED
        except Exception:
            self._restore_backup(backup_path, payload_path)
            return False, self.CODE_ERROR_UNKNOWN

    def switch_to_profile(self, profile_ref: str) -> Tuple[bool, str]:
        profile = self._resolve_profile(profile_ref)
        if profile is None:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND

        source_profile = self.get_active_profile() or self.get_session_candidate_profile()
        if source_profile and source_profile.id == profile.id:
            return True, self.CODE_SUCCESS_SWITCHED

        prepare_success, prepare_code = self.prepare_profile_environment(profile.id)
        if not prepare_success:
            return False, prepare_code

        launch_success, launch_code = self.start_epic_launcher()
        if not launch_success:
            return False, launch_code
        return True, self.CODE_SUCCESS_SWITCHED

    def prepare_new_login(self) -> Tuple[bool, str]:
        source_profile = self.get_active_profile() or self.get_session_candidate_profile()
        if source_profile is not None:
            sync_success, sync_code = self.sync_active_profile()
            if not sync_success:
                return False, self.CODE_ERROR_SYNC_FAILED if sync_code == self.CODE_SUCCESS_SYNCED else sync_code

        success, code = self.kill_epic_process()
        if not success:
            return False, code

        if not self._wait_for_post_shutdown_readiness():
            return False, self.CODE_ERROR_PROCESS_RUNNING
        try:
            if source_profile is not None and self.epic_saved_path.exists():
                sync_success, sync_code = self._sync_profile_payload_snapshot(source_profile)
                if not sync_success:
                    return False, sync_code

            if self.epic_saved_path.exists():
                success, code = self._safe_rmtree(self.epic_saved_path)
                if not success:
                    return False, code

            self.epic_saved_path.mkdir(parents=True, exist_ok=True)

            reg_success, reg_code = self._clear_registry_account_id()
            if not reg_success:
                return False, reg_code

            launch_success, launch_code = self.start_epic_launcher()
            if not launch_success:
                return False, launch_code
            self._last_prepared_or_switched_profile_id = None
            return True, self.CODE_SUCCESS_PREPARED
        except Exception:
            return False, self.CODE_ERROR_UNKNOWN
