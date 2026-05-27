from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional


APP_NAME = "EpicGamesSwitch"
STORAGE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class StoragePaths:
    app_install_dir: Path
    user_data_dir: Path
    profiles_dir: Path
    security_dir: Path
    config_path: Path
    audit_log_path: Path
    games_config_path: Path
    game_cover_cache_dir: Path
    failed_covers_path: Path
    storage_meta_path: Path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _current_install_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _default_user_data_dir(app_install_dir: Path) -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if local_app_data:
        return Path(local_app_data) / APP_NAME
    return app_install_dir / ".user-data"


def _default_roaming_data_dir(app_install_dir: Path) -> Path:
    roaming_app_data = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    if roaming_app_data:
        return Path(roaming_app_data) / APP_NAME
    return _default_user_data_dir(app_install_dir)


def build_storage_paths(
    app_install_dir: Optional[Path] = None,
    user_data_dir: Optional[Path] = None,
) -> StoragePaths:
    install_dir = Path(app_install_dir) if app_install_dir else _current_install_dir()
    data_dir = Path(user_data_dir) if user_data_dir else _default_user_data_dir(install_dir)
    roaming_dir = _default_roaming_data_dir(install_dir)
    return StoragePaths(
        app_install_dir=install_dir,
        user_data_dir=data_dir,
        profiles_dir=data_dir / "Profiles",
        security_dir=data_dir / "security",
        config_path=data_dir / "config.json",
        audit_log_path=data_dir / "audit-log.json",
        games_config_path=data_dir / "games-config.json",
        game_cover_cache_dir=roaming_dir / "cache" / "game_covers",
        failed_covers_path=roaming_dir / "failed_covers.json",
        storage_meta_path=data_dir / "storage_meta.json",
    )


def _legacy_entries(paths: StoragePaths) -> Dict[str, Path]:
    return {
        "config": paths.app_install_dir / "config.json",
        "audit_log": paths.app_install_dir / "audit-log.json",
        "security": paths.app_install_dir / "security",
        "profiles": paths.app_install_dir / "Profiles",
    }


def _user_entries(paths: StoragePaths) -> Dict[str, Path]:
    return {
        "config": paths.config_path,
        "audit_log": paths.audit_log_path,
        "security": paths.security_dir,
        "profiles": paths.profiles_dir,
    }


def _path_has_data(path: Path) -> bool:
    if path.is_file():
        return True
    if path.is_dir():
        try:
            next(path.iterdir())
            return True
        except StopIteration:
            return False
        except Exception:
            return False
    return False


def _fs_path(path: Path) -> str:
    resolved = os.path.abspath(str(path))
    if os.name != "nt":
        return resolved
    if resolved.startswith("\\\\?\\"):
        return resolved
    if resolved.startswith("\\\\"):
        return f"\\\\?\\UNC\\{resolved[2:]}"
    return f"\\\\?\\{resolved}"


def has_user_data(paths: StoragePaths) -> bool:
    if paths.storage_meta_path.exists():
        return True
    return any(_path_has_data(path) for path in _user_entries(paths).values())


def has_legacy_data(paths: StoragePaths) -> bool:
    if _same_path(paths.app_install_dir, paths.user_data_dir):
        return False
    return any(_path_has_data(path) for path in _legacy_entries(paths).values())


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(os.path.abspath(str(right)))


def _read_storage_meta(meta_path: Path) -> Dict[str, object]:
    if not meta_path.exists():
        return {}
    try:
        with open(meta_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict):
            return payload
    except Exception:
        pass
    return {}


def _write_storage_meta(
    paths: StoragePaths,
    *,
    migrated_from_legacy_root: bool,
    legacy_root_path: Optional[Path] = None,
) -> None:
    existing = _read_storage_meta(paths.storage_meta_path)
    payload = {
        "storage_schema_version": STORAGE_SCHEMA_VERSION,
        "initialized_at": existing.get("initialized_at") or utc_now_iso(),
        "migrated_from_legacy_root": bool(migrated_from_legacy_root),
        "legacy_root_path": str(legacy_root_path) if legacy_root_path else existing.get("legacy_root_path"),
    }
    paths.storage_meta_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = paths.storage_meta_path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    temp_path.replace(paths.storage_meta_path)


def _ensure_directory_structure(paths: StoragePaths) -> None:
    paths.user_data_dir.mkdir(parents=True, exist_ok=True)
    paths.profiles_dir.mkdir(parents=True, exist_ok=True)
    paths.security_dir.mkdir(parents=True, exist_ok=True)


def _copy_entry(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(_fs_path(source), _fs_path(target))
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_fs_path(source), _fs_path(target))


def _verify_migrated_entries(paths: StoragePaths, legacy_entries: Dict[str, Path]) -> None:
    if legacy_entries["config"].exists() and not paths.config_path.exists():
        raise RuntimeError("Config migration failed.")
    if legacy_entries["audit_log"].exists() and not paths.audit_log_path.exists():
        raise RuntimeError("Audit log migration failed.")
    if legacy_entries["security"].exists() and not paths.security_dir.exists():
        raise RuntimeError("Security migration failed.")
    if legacy_entries["profiles"].exists():
        if not paths.profiles_dir.exists():
            raise RuntimeError("Profiles migration failed.")
        legacy_profile_ids = {entry.name for entry in legacy_entries["profiles"].iterdir()}
        migrated_profile_ids = {entry.name for entry in paths.profiles_dir.iterdir()}
        if not legacy_profile_ids.issubset(migrated_profile_ids):
            raise RuntimeError("Profiles migration is incomplete.")


def _migrate_legacy_data(paths: StoragePaths) -> None:
    legacy_entries = _legacy_entries(paths)
    temp_root = paths.user_data_dir.parent / f"egsx-mig-{uuid.uuid4().hex[:8]}"
    temp_root.mkdir(parents=True, exist_ok=False)
    try:
        for key, source in legacy_entries.items():
            if not _path_has_data(source):
                continue
            target = temp_root / ("security" if key == "security" else "Profiles" if key == "profiles" else source.name)
            _copy_entry(source, target)

        paths.user_data_dir.mkdir(parents=True, exist_ok=True)
        for child in temp_root.iterdir():
            target = paths.user_data_dir / child.name
            if target.exists():
                raise RuntimeError(f"Migration target already exists: {target}")
            shutil.move(_fs_path(child), _fs_path(target))

        _ensure_directory_structure(paths)
        _write_storage_meta(
            paths,
            migrated_from_legacy_root=True,
            legacy_root_path=paths.app_install_dir,
        )
        _verify_migrated_entries(paths, legacy_entries)
    finally:
        shutil.rmtree(_fs_path(temp_root), ignore_errors=True)


def ensure_user_data_ready(
    app_install_dir: Optional[Path] = None,
    user_data_dir: Optional[Path] = None,
) -> StoragePaths:
    paths = build_storage_paths(app_install_dir=app_install_dir, user_data_dir=user_data_dir)
    paths.user_data_dir.parent.mkdir(parents=True, exist_ok=True)

    if has_user_data(paths):
        _ensure_directory_structure(paths)
        _write_storage_meta(paths, migrated_from_legacy_root=False)
        return paths

    if has_legacy_data(paths):
        _migrate_legacy_data(paths)
        return paths

    _ensure_directory_structure(paths)
    _write_storage_meta(paths, migrated_from_legacy_root=False)
    return paths


DEFAULT_STORAGE_PATHS = build_storage_paths()
APP_INSTALL_DIR = DEFAULT_STORAGE_PATHS.app_install_dir
USER_DATA_DIR = DEFAULT_STORAGE_PATHS.user_data_dir
PROFILES_DIR = DEFAULT_STORAGE_PATHS.profiles_dir
SECURITY_DIR = DEFAULT_STORAGE_PATHS.security_dir
CONFIG_PATH = DEFAULT_STORAGE_PATHS.config_path
AUDIT_LOG_PATH = DEFAULT_STORAGE_PATHS.audit_log_path
STORAGE_META_PATH = DEFAULT_STORAGE_PATHS.storage_meta_path
GAMES_CONFIG_PATH = DEFAULT_STORAGE_PATHS.games_config_path
GAME_COVER_CACHE_DIR = DEFAULT_STORAGE_PATHS.game_cover_cache_dir
FAILED_COVERS_PATH = DEFAULT_STORAGE_PATHS.failed_covers_path
