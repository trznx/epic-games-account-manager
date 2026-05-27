import ctypes
import os
import sys
import threading
from pathlib import Path

import pystray
import webview
from PIL import Image
from pystray import MenuItem as item

from src.core.account_manager import AccountSwapper
from src.core.audit_log_store import AuditLogStore
from src.core.profile_detail_store import ProfileDetailStore
from src.core.storage_paths import ensure_user_data_ready
from src.resources.web_locale import EN
from src.services.account_service import AccountService
from src.services.audit_log_service import AuditLogService
from src.services.game_service import GameService
from src.services.profile_detail_service import ProfileDetailService
from src.services.security_gate import SecurityGate
from src.services.security_service import SecurityService
from src.services.session_service import SessionPreparationService
from src.services.settings_service import SettingsService
from src.services.system_service import SystemService
from src.services.transfer_service import TransferService
from src.services.update_service import UpdateService
from src.services.vault_service import VaultService
from src.desktop.bridge import WebviewBridge
from src.desktop.frontend_runtime import build_frontend_runtime_html


def resource_path(relative_path: str) -> Path:
    try:
        base_path = Path(sys._MEIPASS)
    except AttributeError:
        base_path = Path(__file__).resolve().parents[2]
    return base_path / relative_path


class EpicAccountSwitcherDesktopApp:
    TRAY_IMAGE_SIZE = (32, 32)

    def __init__(self):
        ensure_user_data_ready()
        self.settings_service = SettingsService()
        self.settings_service.refresh_startup_shortcut_if_enabled()
        self.system_service = SystemService()
        self.update_service = UpdateService()
        self.swapper = AccountSwapper()
        self.system_service.prime_cache()
        self.swapper.run_startup_maintenance()
        self.swapper.prime_environment_cache()
        self.session_service = SessionPreparationService(self.swapper)
        self.profile_detail_store = ProfileDetailStore(self.swapper.store)
        self.profile_detail_service = ProfileDetailService(self.swapper.store, self.profile_detail_store)
        self.audit_log_store = AuditLogStore()
        self.audit_log_service = AuditLogService(self.audit_log_store)
        self.security_service = SecurityService()
        self.vault_service = VaultService(self.swapper.store, self.security_service)
        self.game_service = GameService(self.swapper, self.vault_service)
        self.transfer_service = TransferService(self.swapper.store, self.profile_detail_service, self.vault_service)
        self.security_gate = SecurityGate(self.security_service)
        self.account_service = AccountService(
            self.swapper,
            self.settings_service,
            self.session_service,
            self.transfer_service,
            self.system_service,
            self.game_service,
            self.profile_detail_service,
            self.security_service,
            self.vault_service,
            self.security_gate,
            self.audit_log_service,
            self.update_service,
        )
        self.bridge = WebviewBridge(self.account_service, self.system_service)
        self.game_service.set_cover_ready_emitter(self._emit_game_cover_ready)
        self.bridge.set_state_listener(self._on_state_changed)
        self.bridge.set_quit_handler(self._quit_for_update)
        self.window = None
        self.tray_icon = None
        self.allow_close = False
        self._last_tray_state = None
        self._tray_image_cache = None

    def run(self):
        if not self.system_service.is_webview2_installed():
            self._show_webview2_prompt()
            return

        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False

        frontend_html = build_frontend_runtime_html(resource_path("src/desktop/frontend"))

        self.window = webview.create_window(
            self.account_service.get_app_state()["app"]["title"],
            html=frontend_html,
            js_api=self.bridge,
            width=1180,
            height=760,
            resizable=False,
            confirm_close=False,
        )
        self.window.events.loaded += self._on_window_loaded
        self.window.events.minimized += self._on_window_minimized
        self.window.events.closing += self._on_window_closing
        self.window.events.closed += self._on_window_closed

        self._setup_tray()
        webview.start(gui="edgechromium", debug=False, http_server=True)


    def _load_tray_image(self):
        if self._tray_image_cache is not None:
            return self._tray_image_cache

        resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)
        for relative_path in ("icon.ico", "icon.png"):
            icon_path = resource_path(relative_path)
            if not icon_path.exists():
                continue
            with Image.open(icon_path) as source_image:
                prepared_image = source_image.convert("RGBA")
                if prepared_image.size != self.TRAY_IMAGE_SIZE:
                    prepared_image = prepared_image.resize(self.TRAY_IMAGE_SIZE, resampling)
            self._tray_image_cache = prepared_image
            return self._tray_image_cache

        self._tray_image_cache = Image.new("RGBA", self.TRAY_IMAGE_SIZE, "#0b1020")
        return self._tray_image_cache

    def _setup_tray(self):
        state = self.account_service.get_app_state()
        title = state["app"]["title"]
        image = self._load_tray_image()
        self._last_tray_state = state

        self.tray_icon = pystray.Icon(
            "EpicAccountSwitcher",
            image,
            title,
            self._build_tray_menu(),
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _tray_locale(self):
        return (self._last_tray_state or {}).get("locale") or EN

    def _build_tray_menu(self):
        return pystray.Menu(
            item(lambda _: self._tray_locale().get("tray_show", "Show"), self._tray_show_window, default=True),
            item(
                lambda _: self._tray_locale().get("tray_accounts", "Tray Accounts"),
                pystray.Menu(lambda: self._build_tray_account_items(
                    self._tray_profiles_from_state(self._last_tray_state),
                    self._tray_locale(),
                )),
            ),
            item(lambda _: self._tray_locale().get("tray_exit", "Exit"), self._tray_quit_app),
        )

    def _build_tray_account_items(self, tray_profiles, locale):
        if not tray_profiles:
            return [item(locale.get("tray_empty", EN.get("tray_empty", "No tray accounts")), lambda *_: None, enabled=False)]
        return [
            item(
                self._format_tray_profile_label(profile),
                self._make_tray_profile_click_handler(profile.get("id")),
                enabled=not bool(profile.get("is_locked")) and not bool(profile.get("is_active")),
            )
            for profile in tray_profiles
        ]

    def _make_tray_profile_click_handler(self, profile_id):
        def on_click(_icon, _item):
            self._handle_tray_profile_click(profile_id)

        return on_click

    @staticmethod
    def _shorten_tray_label(name: str, max_length: int = 22) -> str:
        text = str(name or "").strip()
        if len(text) <= max_length:
            return text
        return f"{text[:max_length-3]}..."

    def _format_tray_profile_label(self, profile):
        label = self._shorten_tray_label(profile.get("display_name", ""))
        locale = self._tray_locale()
        if profile.get("is_active"):
            active_text = locale.get("label_active", "Active")
            return f"[{active_text}] {label}"
        if profile.get("is_locked"):
            locked_text = locale.get("label_locked", "Locked")
            return f"[{locked_text}] {label}"
        return label

    @staticmethod
    def _tray_profiles_from_state(state):
        profiles = list((state or {}).get("profiles") or [])
        tray_profiles = [profile for profile in profiles if profile.get("is_tray_mode")]
        tray_profiles.sort(key=lambda profile: (profile.get("tray_marked_at") or "", profile.get("display_name") or ""))
        return tray_profiles[:5]

    def _tray_show_window(self, _icon=None, _item=None):
        self.show_window()

    def _tray_quit_app(self, _icon=None, _item=None):
        self._quit_for_update()

    def _quit_for_update(self):
        self.allow_close = True
        try:
            if self.window is not None:
                self.window.destroy()
        except Exception:
            os._exit(0)

    def _handle_tray_profile_click(self, profile_id: str):
        if not profile_id:
            return
        self.show_window()
        self.bridge.emit("tray:switch-intent", {"profile_id": profile_id})

    def _on_state_changed(self, state):
        self._last_tray_state = state
        self._refresh_tray_menu(state)

    def _emit_game_cover_ready(self, payload):
        try:
            self.bridge.emit("game-cover:ready", payload)
        except Exception:
            pass

    def _refresh_tray_menu(self, state=None):
        if self.tray_icon is None:
            return
        current_state = state or self._last_tray_state or self.account_service.get_app_state()
        locale = (current_state or {}).get("locale") or EN
        try:
            self.tray_icon.title = current_state["app"]["title"]
            if hasattr(self.tray_icon, "update_menu"):
                self.tray_icon.update_menu()
        except Exception:
            self.tray_icon.title = locale.get("app_title", EN["app_title"])

    def show_window(self):
        if self.window is None:
            return
        try:
            self.window.show()
            self.window.restore()
        except Exception:
            pass

    def hide_window(self):
        if self.window is None:
            return
        try:
            self.window.hide()
        except Exception:
            pass

    def _show_webview2_prompt(self):
        title = EN["app_title"]
        message = (
            "Microsoft Edge WebView2 is required for the new interface.\n\n"
            "Click Yes to open the official download page."
        )
        response = ctypes.windll.user32.MessageBoxW(None, message, title, 0x24)
        if response == 6:
            self.system_service.open_webview2_download_page()

    def _on_window_loaded(self, window):
        self.bridge.attach_window(window)

    def _on_window_minimized(self):
        return

    def _should_close_to_tray(self) -> bool:
        try:
            settings = self.settings_service.get_settings()
        except Exception:
            settings = {}
        return bool(settings.get("minimize_to_tray", True))

    def _on_window_closing(self):
        if self.allow_close:
            return True
        if self._should_close_to_tray():
            self.hide_window()
            return False
        return True

    def _on_window_closed(self):
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
