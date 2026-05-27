from copy import deepcopy
from typing import Dict

from src.core.app_config import DEFAULT_CONFIG, ROOT_DIR, load_config, save_setting
from src.utils.system import check_startup, toggle_startup


class SettingsService:
    def __init__(self):
        self.script_path = str(ROOT_DIR) + "\\main.py"

    def refresh_startup_shortcut_if_enabled(self) -> None:
        if not check_startup():
            return
        try:
            toggle_startup(True, script_path=self.script_path)
        except Exception:
            return

    def get_settings(self) -> Dict:
        config = deepcopy(DEFAULT_CONFIG)
        config.update(load_config())
        config["start_with_windows"] = check_startup()
        return config

    def update_settings(self, patch: Dict) -> Dict:
        current = self.get_settings()
        for key, value in patch.items():
            if key == "start_with_windows":
                toggle_startup(bool(value), script_path=self.script_path)
                current["start_with_windows"] = bool(value)
                continue
            save_setting(key, value)
            current[key] = value
        return self.get_settings()
