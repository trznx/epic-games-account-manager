import json
import sys
from pathlib import Path

from src.core.storage_paths import APP_INSTALL_DIR, CONFIG_PATH as USER_CONFIG_PATH

def get_base_dir():
    """Uygulamanın çalıştığı ana dizini döndürür (Exe veya Kaynak Kod)"""
    if getattr(sys, 'frozen', False):
        # Exe olarak çalışıyorsa, exe'nin olduğu klasör
        return str(APP_INSTALL_DIR)
    else:
        # Kaynak koddan çalışıyorsa, proje kök dizini
        return str(APP_INSTALL_DIR)

ROOT_DIR = get_base_dir()
CONFIG_PATH = str(USER_CONFIG_PATH)

DEFAULT_CONFIG = {
    "language": "EN",  # Varsayılan dil İngilizce
    "theme": "Dark",
    "minimize_to_tray": True,
    "protect_account_detail": False,
    "pin_active_account": True,
    "switch_guard": False,
    "keyboard_shortcuts_enabled": True,
}

def load_config():
    """Config dosyasını okur ve varsayılanlarla birleştirir"""
    config = DEFAULT_CONFIG.copy()
    try:
        config_path = Path(CONFIG_PATH)
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                config.update(data)
    except:
        pass
    return config

def save_setting(key, value):
    """Tek bir ayarı günceller ve kaydeder"""
    try:
        config = load_config()
        config[key] = value
        config_path = Path(CONFIG_PATH)
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except:
        pass

# Geriye dönük uyumluluk için (eski fonksiyonlar yeni yapıyı kullansın)
def load_language(default="TR"):
    return load_config().get("language", default)

def save_language(lang):
    save_setting("language", lang)
