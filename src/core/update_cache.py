from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from src.core.storage_paths import USER_DATA_DIR, utc_now_iso
from src.core.update_config import UPDATE_CACHE_NAME


UPDATE_CACHE_PATH = Path(USER_DATA_DIR) / UPDATE_CACHE_NAME

DEFAULT_UPDATE_CACHE = {
    "tag": "",
    "latest_version": "",
    "published_at": "",
    "release_notes": "",
    "release_url": "",
    "asset_url": "",
    "asset_name": "",
    "dismissed_tag": "",
    "last_checked_at": "",
}


def load_update_cache() -> Dict[str, str]:
    payload = dict(DEFAULT_UPDATE_CACHE)
    try:
        if UPDATE_CACHE_PATH.exists():
            with open(UPDATE_CACHE_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in DEFAULT_UPDATE_CACHE:
                    payload[key] = str(data.get(key) or "")
    except Exception:
        return dict(DEFAULT_UPDATE_CACHE)
    return payload


def save_update_cache(cache: Dict[str, str]) -> Dict[str, str]:
    payload = dict(DEFAULT_UPDATE_CACHE)
    for key in DEFAULT_UPDATE_CACHE:
        payload[key] = str((cache or {}).get(key) or "")
    payload["last_checked_at"] = payload.get("last_checked_at") or utc_now_iso()
    UPDATE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = UPDATE_CACHE_PATH.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    temp_path.replace(UPDATE_CACHE_PATH)
    return payload

