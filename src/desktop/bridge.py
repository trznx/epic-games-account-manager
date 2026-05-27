import json
import threading
from tkinter import Tk, filedialog
from typing import Any, Callable, Dict, Optional


class WebviewBridge:
    def __init__(self, account_service, system_service):
        self.account_service = account_service
        self.system_service = system_service
        self.window = None
        self._lock = threading.RLock()
        self._state_listener = None
        self._quit_handler = None

    def set_state_listener(self, callback: Optional[Callable[[Dict[str, Any]], None]]) -> None:
        self._state_listener = callback

    def attach_window(self, window) -> None:
        self.window = window
        state = self.account_service.get_app_state()
        self._notify_state_listener(state)
        self.emit("state:ready", state)

    def set_quit_handler(self, callback) -> None:
        self._quit_handler = callback

    def emit(self, event_type: str, payload: Optional[Dict[str, Any]] = None) -> None:
        if self.window is None:
            return
        event_payload = {"type": event_type, "payload": payload or {}}
        script = (
            "window.dispatchEvent(new CustomEvent('app-event', { detail: "
            + json.dumps(event_payload, ensure_ascii=False)
            + " }));"
        )
        try:
            self.window.evaluate_js(script)
        except Exception:
            pass

    def _run(
        self,
        operation_name: str,
        callback: Callable[[], Dict[str, Any]],
        silent: bool = False,
    ) -> Dict[str, Any]:
        self.emit("operation:start", {"name": operation_name, "silent": bool(silent)})
        result: Optional[Dict[str, Any]] = None
        try:
            with self._lock:
                result = callback()
        except Exception:
            try:
                result = self.account_service._response(False, "UNKNOWN_ERROR")
            except Exception:
                state = None
                try:
                    state = self.account_service.get_app_state()
                except Exception:
                    state = None
                result = {
                    "ok": False,
                    "code": "UNKNOWN_ERROR",
                    "message": "Something went wrong.",
                    "state": state,
                }
        finally:
            payload = result or {
                "ok": False,
                "code": "UNKNOWN_ERROR",
                "message": "Something went wrong.",
                "state": None,
            }
            self._notify_state_listener(payload.get("state"))
            self.emit(
                "operation:finish",
                {
                    "name": operation_name,
                    "silent": bool(silent),
                    "ok": payload.get("ok", False),
                    "message": payload.get("message", ""),
                    "message_html": payload.get("message_html", ""),
                    "code": payload.get("code", ""),
                    "state": payload.get("state"),
                },
            )
        return result

    def _run_without_global_lock(
        self,
        operation_name: str,
        callback: Callable[[], Dict[str, Any]],
        silent: bool = False,
    ) -> Dict[str, Any]:
        self.emit("operation:start", {"name": operation_name, "silent": bool(silent)})
        result: Optional[Dict[str, Any]] = None
        try:
            result = callback()
        except Exception:
            try:
                result = self.account_service._response(False, "UNKNOWN_ERROR")
            except Exception:
                state = None
                try:
                    state = self.account_service.get_app_state()
                except Exception:
                    state = None
                result = {
                    "ok": False,
                    "code": "UNKNOWN_ERROR",
                    "message": "Something went wrong.",
                    "state": state,
                }
        finally:
            payload = result or {
                "ok": False,
                "code": "UNKNOWN_ERROR",
                "message": "Something went wrong.",
                "state": None,
            }
            self._notify_state_listener(payload.get("state"))
            self.emit(
                "operation:finish",
                {
                    "name": operation_name,
                    "silent": bool(silent),
                    "ok": payload.get("ok", False),
                    "message": payload.get("message", ""),
                    "message_html": payload.get("message_html", ""),
                    "code": payload.get("code", ""),
                    "state": payload.get("state"),
                },
            )
        return result

    def _notify_state_listener(self, state: Optional[Dict[str, Any]]) -> None:
        if not self._state_listener or state is None:
            return
        try:
            self._state_listener(state)
        except Exception:
            pass

    def _ask_open_path(self) -> Optional[str]:
        root = Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            return filedialog.askopenfilename(
                title="Select encrypted package",
                filetypes=[("Epic Games Switcher Package", "*.egas"), ("All files", "*.*")],
            )
        finally:
            root.destroy()

    def _ask_save_path(self) -> Optional[str]:
        root = Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            return filedialog.asksaveasfilename(
                title="Save encrypted package",
                defaultextension=".egas",
                filetypes=[("Epic Games Switcher Package", "*.egas"), ("All files", "*.*")],
            )
        finally:
            root.destroy()

    def _ask_directory_path(self) -> Optional[str]:
        root = Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            return filedialog.askdirectory(title="Select Epic Games folder", mustexist=True)
        finally:
            root.destroy()

    def get_app_state(self):
        return self.account_service.get_app_state()

    def check_unsaved_current_session(self):
        return self.account_service.check_unsaved_current_session()

    def list_profiles(self):
        return self.account_service.list_profiles()

    def get_installed_games(self, force_refresh: bool = False):
        return self.account_service.get_installed_games(bool(force_refresh))

    def choose_game_directory(self):
        path = self._ask_directory_path()
        return {"ok": bool(path), "path": path}

    def add_custom_game(self, directory_path: str):
        return self._run("add_custom_game", lambda: self.account_service.add_custom_game(directory_path))

    def remove_custom_game(self, directory_path: str):
        return self._run("remove_custom_game", lambda: self.account_service.remove_custom_game(directory_path))

    def pair_game(self, app_name: str, profile_ids, default_profile_id: Optional[str] = None, pin: str = ""):
        return self._run(
            "pair_game",
            lambda: self.account_service.pair_game(app_name, profile_ids, default_profile_id, pin),
        )

    def launch_game(
        self,
        app_name: str,
        profile_id: str = "",
        pin: str = "",
        confirm_close_running_epic: bool = False,
    ):
        return self._run(
            "launch_game",
            lambda: self.account_service.launch_game(app_name, profile_id, pin, bool(confirm_close_running_epic)),
        )

    def save_current_profile(self, display_name: str):
        return self._run("save_current_profile", lambda: self.account_service.save_current_profile(display_name))

    def prepare_new_login(self):
        return self._run("prepare_new_login", self.account_service.prepare_new_login)

    def switch_profile(self, profile_id: str):
        return self._run("switch_profile", lambda: self.account_service.switch_profile(profile_id))

    def rename_profile(self, profile_id: str, display_name: str):
        return self._run("rename_profile", lambda: self.account_service.rename_profile(profile_id, display_name))

    def delete_profile(self, profile_id: str):
        return self._run("delete_profile", lambda: self.account_service.delete_profile(profile_id))

    def update_profile(self, profile_id: str):
        return self._run("update_profile", lambda: self.account_service.update_profile(profile_id))

    def sync_profile_detail_core(self, profile_id: str):
        return self._run("sync_profile_detail_core", lambda: self.account_service.sync_profile_detail_core(profile_id))

    def get_profile_detail(self, profile_id: str, pin: str = ""):
        return self.account_service.get_profile_detail(profile_id, pin)

    def save_profile_detail(self, profile_id: str, payload: Dict[str, Any]):
        return self._run("save_profile_detail", lambda: self.account_service.save_profile_detail(profile_id, payload))

    def toggle_profile_favorite(self, profile_id: str):
        return self._run(
            "toggle_profile_favorite",
            lambda: self.account_service.toggle_profile_favorite(profile_id),
            silent=True,
        )

    def toggle_profile_tray_mode(self, profile_id: str):
        return self._run(
            "toggle_profile_tray_mode",
            lambda: self.account_service.toggle_profile_tray_mode(profile_id),
            silent=True,
        )

    def reorder_profiles(self, ordered_profile_ids):
        try:
            with self._lock:
                result = self.account_service.reorder_profiles(ordered_profile_ids)
        except Exception:
            result = {
                "ok": False,
                "code": "UNKNOWN_ERROR",
                "message": "Something went wrong.",
                "state": self.account_service.get_app_state(),
            }
        self._notify_state_listener(result.get("state"))
        return result

    def migrate_legacy_favorites(self, profile_ids):
        return self.account_service.migrate_legacy_favorites(profile_ids)

    def export_profiles(self, profile_ids, destination_path: str, password: str):
        return self._run(
            "export_profiles",
            lambda: self.account_service.export_profiles(profile_ids, destination_path, password),
        )

    def import_profiles(self, package_path: str, password: str, conflict_strategy: str):
        return self._run(
            "import_profiles",
            lambda: self.account_service.import_profiles(package_path, password, conflict_strategy),
        )

    def get_settings(self):
        return self.account_service.get_settings()

    def check_for_updates(self, manual: bool = False):
        try:
            result = self.account_service.check_for_updates(bool(manual))
        except Exception:
            result = {
                "ok": False,
                "code": "UPDATE_CHECK_FAILED",
                "message": "Something went wrong.",
                "state": self.account_service.get_app_state(),
            }
        self._notify_state_listener(result.get("state"))
        return result

    def start_update(self):
        return self._run_without_global_lock("start_update", self.account_service.start_update)

    def open_update_release_page(self):
        try:
            result = self.account_service.open_update_release_page()
        except Exception:
            result = {
                "ok": False,
                "code": "UPDATE_CHECK_FAILED",
                "message": "Something went wrong.",
                "state": self.account_service.get_app_state(),
            }
        self._notify_state_listener(result.get("state"))
        return result

    def dismiss_update_offer(self, tag: str):
        try:
            result = self.account_service.dismiss_update_offer(tag)
        except Exception:
            result = {
                "ok": False,
                "code": "UPDATE_CHECK_FAILED",
                "message": "Something went wrong.",
                "state": self.account_service.get_app_state(),
            }
        self._notify_state_listener(result.get("state"))
        return result

    def quit_for_update(self):
        if self._quit_handler is None:
            return {"ok": False}
        try:
            self._quit_handler()
            return {"ok": True}
        except Exception:
            return {"ok": False}

    def get_audit_logs(self, range_key: str = "all", offset: int = 0, limit: int = 50):
        return self.account_service.get_audit_logs(range_key, offset, limit)

    def verify_audit_log_clear_pin(self, pin: str = ""):
        return self.account_service.verify_audit_log_clear_pin(pin)

    def clear_audit_logs(self):
        return self._run("clear_audit_logs", self.account_service.clear_audit_logs)

    def verify_security_pin(self, pin: str = ""):
        return self.account_service.verify_security_pin(pin)

    def clear_protected_data_grant(self):
        return self.account_service.clear_protected_data_grant()

    def set_account_detail_protection(self, enabled: bool, pin: str = ""):
        return self._run(
            "set_account_detail_protection",
            lambda: self.account_service.set_account_detail_protection(enabled, pin),
        )

    def update_settings(self, patch: Dict[str, Any]):
        return self._run("update_settings", lambda: self.account_service.update_settings(patch), silent=True)

    def setup_security_pin(self, pin: str, recovery_key: str = ""):
        return self._run("setup_security_pin", lambda: self.account_service.setup_security_pin(pin, recovery_key))

    def change_security_pin(self, current_pin: str, new_pin: str, recovery_key: str = ""):
        return self._run(
            "change_security_pin",
            lambda: self.account_service.change_security_pin(current_pin, new_pin, recovery_key),
        )

    def reset_security_pin(self, current_pin: str = "", recovery_key: str = ""):
        return self._run(
            "reset_security_pin",
            lambda: self.account_service.reset_security_pin(current_pin, recovery_key),
        )

    def rotate_recovery_key(self, pin: str):
        return self._run("rotate_recovery_key", lambda: self.account_service.rotate_recovery_key(pin))

    def clear_pin_lockout_with_recovery(self, recovery_key: str):
        return self._run(
            "clear_pin_lockout_with_recovery",
            lambda: self.account_service.clear_pin_lockout_with_recovery(recovery_key),
        )

    def set_pin_remembered(self, enabled: bool, pin: str, duration_key: str = "session"):
        return self._run(
            "set_pin_remembered",
            lambda: self.account_service.set_pin_remembered(enabled, pin, duration_key),
            silent=True,
        )

    def lock_profile(self, profile_id: str, pin: str = ""):
        return self._run("lock_profile", lambda: self.account_service.lock_profile(profile_id, pin))

    def unlock_profile(self, profile_id: str, pin: str = ""):
        return self._run("unlock_profile", lambda: self.account_service.unlock_profile(profile_id, pin))

    def unlock_all_profiles(self, pin: str):
        return self._run("unlock_all_profiles", lambda: self.account_service.unlock_all_profiles(pin))

    def choose_export_destination(self):
        path = self._ask_save_path()
        return {"ok": bool(path), "path": path}

    def choose_import_package(self):
        path = self._ask_open_path()
        return {"ok": bool(path), "path": path}

    def open_webview2_download_page(self):
        return {"ok": self.system_service.open_webview2_download_page()}
