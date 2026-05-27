import os
import threading
from typing import Dict, Optional

try:
    import winreg
except ImportError:
    winreg = None


class SystemService:
    WEBVIEW2_DOWNLOAD_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
    WEBVIEW2_CLIENT_ID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

    def __init__(self):
        self._lock = threading.RLock()
        self._webview2_status_cache: Optional[Dict[str, Optional[str]]] = None

    def prime_cache(self) -> None:
        self.get_webview2_status()

    def is_webview2_installed(self) -> bool:
        version = self.get_webview2_version()
        return bool(version and version != "0.0.0.0")

    def get_webview2_version(self) -> Optional[str]:
        if winreg is None:
            return None

        registry_paths = [
            r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{0}".format(self.WEBVIEW2_CLIENT_ID),
            r"Software\Microsoft\EdgeUpdate\Clients\{0}".format(self.WEBVIEW2_CLIENT_ID),
        ]
        hives = [winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER]

        for hive in hives:
            for path in registry_paths:
                try:
                    key = winreg.OpenKey(hive, path)
                    value, _ = winreg.QueryValueEx(key, "pv")
                    winreg.CloseKey(key)
                    if value and value != "0.0.0.0":
                        return value
                except Exception:
                    continue
        return None

    def get_webview2_status(self) -> Dict[str, Optional[str]]:
        with self._lock:
            if self._webview2_status_cache is None:
                version = self.get_webview2_version()
                self._webview2_status_cache = {
                    "available": bool(version and version != "0.0.0.0"),
                    "version": version,
                    "download_url": self.WEBVIEW2_DOWNLOAD_URL,
                }
            return dict(self._webview2_status_cache)

    def open_webview2_download_page(self) -> bool:
        return self.open_url(self.WEBVIEW2_DOWNLOAD_URL)

    def open_url(self, url: str) -> bool:
        try:
            if not str(url or "").strip():
                return False
            os.startfile(str(url))
            return True
        except Exception:
            return False
