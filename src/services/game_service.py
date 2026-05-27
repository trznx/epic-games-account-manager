from __future__ import annotations

import base64
import io
import json
import os
import queue
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import quote
from urllib import error as urllib_error
from urllib import request as urllib_request

from PIL import Image
from src.core.account_manager import AccountSwapper
from src.core.storage_paths import (
    FAILED_COVERS_PATH,
    GAME_COVER_CACHE_DIR,
    GAMES_CONFIG_PATH,
    utc_now_iso,
)
from src.services.vault_service import VaultService


class GameService:
    DEFAULT_SCHEMA_VERSION = 1
    ASK_EVERY_TIME_SENTINEL = "__ASK_EVERY_TIME__"
    LAUNCH_MODE_AUTO = "auto"
    LAUNCH_MODE_ASK = "ask"
    DEFAULT_MANIFEST_DIR = (
        Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData")
        / "Epic"
        / "EpicGamesLauncher"
        / "Data"
        / "Manifests"
    )
    GRAPHQL_URL = "https://store.epicgames.com/graphql"
    CATALOG_PUBLIC_URL_TEMPLATE = (
        "https://catalog-public-service-prod06.ol.epicgames.com/catalog/api/shared/namespace/"
        "{namespace}/bulk/items?id={catalog_item_id}&country=TR&locale=tr"
    )
    GRAPHQL_TIMEOUT_SECONDS = 8
    IMAGE_TIMEOUT_SECONDS = 12
    GRAPHQL_OPERATION_NAME = "getCatalogItem"
    COVER_RESOLVER_VERSION = "3"
    PREFERRED_IMAGE_TYPES = (
        "DieselGameBoxTall",
        "OfferImageTall",
        "DieselStoreFrontTall",
        "Thumbnail",
        "DieselGameBox",
    )

    CODE_SUCCESS_GAMES_LISTED = "GAMES_LISTED"
    CODE_SUCCESS_GAME_ADDED = "GAME_CUSTOM_PATH_ADDED"
    CODE_SUCCESS_GAME_REMOVED = "GAME_CUSTOM_PATH_REMOVED"
    CODE_SUCCESS_GAME_PAIRING_SAVED = "GAME_PAIRING_SAVED"
    CODE_SUCCESS_GAME_LAUNCHED = "GAME_LAUNCHED"

    CODE_ERROR_GAME_NOT_FOUND = "GAME_NOT_FOUND"
    CODE_ERROR_GAME_FOLDER_REQUIRED = "GAME_FOLDER_REQUIRED"
    CODE_ERROR_GAME_INVALID_FOLDER = "GAME_INVALID_FOLDER"
    CODE_ERROR_GAME_MANIFEST_MISMATCH = "GAME_MANIFEST_MISMATCH"
    CODE_ERROR_GAME_PAIRING_REQUIRED = "GAME_PAIRING_REQUIRED"
    CODE_ERROR_GAME_PROFILE_SELECTION_REQUIRED = "GAME_PROFILE_SELECTION_REQUIRED"
    CODE_ERROR_GAME_PROFILE_NOT_PAIRED = "GAME_PROFILE_NOT_PAIRED"
    CODE_ERROR_GAME_PIN_REQUIRED = "GAME_PIN_REQUIRED"
    CODE_ERROR_GAME_EPIC_CONFIRM_REQUIRED = "GAME_EPIC_CONFIRM_REQUIRED"
    CODE_ERROR_GAME_LAUNCH_FAILED = "GAME_LAUNCH_FAILED"

    def __init__(
        self,
        swapper: AccountSwapper,
        vault_service: VaultService,
        *,
        config_path: Optional[Path] = None,
        manifest_dir: Optional[Path] = None,
        cover_cache_dir: Optional[Path] = None,
        failed_covers_path: Optional[Path] = None,
    ):
        self.swapper = swapper
        self.vault_service = vault_service
        self.config_path = Path(config_path) if config_path else GAMES_CONFIG_PATH
        self.manifest_dir = Path(manifest_dir) if manifest_dir else self.DEFAULT_MANIFEST_DIR
        self.cover_cache_dir = Path(cover_cache_dir) if cover_cache_dir else GAME_COVER_CACHE_DIR
        self.failed_covers_path = Path(failed_covers_path) if failed_covers_path else FAILED_COVERS_PATH
        self._lock = threading.RLock()
        self._manifest_cache_signature: Optional[Tuple[int, int, str]] = None
        self._manifest_cache_games: Dict[str, Dict[str, Any]] = {}
        self._cover_ram_cache: Dict[str, str] = {}
        self._failed_covers_loaded = False
        self._failed_covers: Dict[str, Dict[str, Any]] = {}
        self._failed_covers_dirty = False
        self._cover_workers: List[threading.Thread] = []
        self._cover_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._queued_cover_app_names: Set[str] = set()
        self._inflight_cover_app_names: Set[str] = set()
        self._cover_ready_emitter: Optional[Callable[[Dict[str, Any]], None]] = None

    @staticmethod
    def _normalize_directory_path(directory_path: str) -> Optional[str]:
        text = str(directory_path or "").strip()
        if not text:
            return None
        return os.path.normpath(os.path.abspath(os.path.expandvars(text)))

    @staticmethod
    def _same_path(left: str, right: str) -> bool:
        return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(os.path.abspath(str(right)))

    @staticmethod
    def _normalize_app_name(app_name: str) -> str:
        return str(app_name or "").strip()

    @staticmethod
    def _normalize_catalog_value(value: Any) -> str:
        return str(value or "").strip()

    @classmethod
    def _cover_cache_file_name(cls, app_name: str) -> str:
        normalized = cls._normalize_app_name(app_name)
        safe_name = "".join(character if character.isalnum() or character in ("-", "_", ".") else "_" for character in normalized)
        return f"{safe_name or 'game'}.jpg"

    def set_cover_ready_emitter(self, callback: Optional[Callable[[Dict[str, Any]], None]]) -> None:
        with self._lock:
            self._cover_ready_emitter = callback

    def _cover_cache_file_path(self, app_name: str) -> Path:
        return self.cover_cache_dir / self._cover_cache_file_name(app_name)

    def _build_cover_data_url(self, image_bytes: bytes) -> str:
        return "data:image/jpeg;base64," + base64.b64encode(bytes(image_bytes)).decode("ascii")

    def _read_cover_data_url_from_disk_locked(self, app_name: str) -> Optional[str]:
        normalized_app_name = self._normalize_app_name(app_name)
        if not normalized_app_name:
            return None
        cover_path = self._cover_cache_file_path(normalized_app_name)
        if not cover_path.exists() or not cover_path.is_file():
            return None
        try:
            with open(cover_path, "rb") as handle:
                image_bytes = handle.read()
        except Exception:
            return None
        if not image_bytes:
            return None
        data_url = self._build_cover_data_url(image_bytes)
        self._cover_ram_cache[normalized_app_name] = data_url
        return data_url

    def _get_cover_data_url_locked(self, app_name: str) -> Optional[str]:
        normalized_app_name = self._normalize_app_name(app_name)
        if not normalized_app_name:
            return None
        cached = self._cover_ram_cache.get(normalized_app_name)
        if cached:
            return cached
        return self._read_cover_data_url_from_disk_locked(normalized_app_name)

    def _load_failed_covers_locked(self) -> None:
        if self._failed_covers_loaded:
            return
        payload: Dict[str, Any] = {}
        if self.failed_covers_path.exists():
            try:
                with open(self.failed_covers_path, "r", encoding="utf-8") as handle:
                    candidate = json.load(handle)
                if isinstance(candidate, dict):
                    payload = candidate
            except Exception:
                payload = {}
        normalized: Dict[str, Dict[str, Any]] = {}
        for app_name, entry in payload.items():
            normalized_app_name = self._normalize_app_name(app_name)
            if not normalized_app_name or not isinstance(entry, dict):
                continue
            normalized[normalized_app_name] = {
                "app_name": normalized_app_name,
                "catalog_namespace": self._normalize_catalog_value(entry.get("catalog_namespace")),
                "catalog_item_id": self._normalize_catalog_value(entry.get("catalog_item_id")),
                "reason": str(entry.get("reason") or "").strip(),
                "updated_at": str(entry.get("updated_at") or "").strip(),
                "resolver_version": str(entry.get("resolver_version") or "").strip(),
            }
        self._failed_covers = normalized
        self._failed_covers_loaded = True

    def _save_failed_covers_locked(self) -> None:
        self.failed_covers_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.failed_covers_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self._failed_covers, handle, indent=2, ensure_ascii=False)
        temp_path.replace(self.failed_covers_path)

    def _mark_cover_fetch_failed_locked(
        self,
        app_name: str,
        catalog_namespace: str,
        catalog_item_id: str,
        reason: str,
    ) -> None:
        normalized_app_name = self._normalize_app_name(app_name)
        if not normalized_app_name:
            return
        self._load_failed_covers_locked()
        self._failed_covers[normalized_app_name] = {
            "app_name": normalized_app_name,
            "catalog_namespace": self._normalize_catalog_value(catalog_namespace),
            "catalog_item_id": self._normalize_catalog_value(catalog_item_id),
            "reason": str(reason or "").strip(),
            "updated_at": utc_now_iso(),
            "resolver_version": self.COVER_RESOLVER_VERSION,
        }
        self._failed_covers_dirty = True

    def _clear_failed_cover_locked(self, app_name: str) -> None:
        normalized_app_name = self._normalize_app_name(app_name)
        if not normalized_app_name:
            return
        self._load_failed_covers_locked()
        if normalized_app_name not in self._failed_covers:
            return
        self._failed_covers.pop(normalized_app_name, None)
        self._failed_covers_dirty = True

    def _is_failed_cover_locked(self, app_name: str, catalog_namespace: str, catalog_item_id: str) -> bool:
        normalized_app_name = self._normalize_app_name(app_name)
        if not normalized_app_name:
            return False
        self._load_failed_covers_locked()
        entry = self._failed_covers.get(normalized_app_name)
        if not entry:
            return False
        return (
            self._normalize_catalog_value(entry.get("catalog_namespace")) == self._normalize_catalog_value(catalog_namespace)
            and self._normalize_catalog_value(entry.get("catalog_item_id")) == self._normalize_catalog_value(catalog_item_id)
            and str(entry.get("resolver_version") or "").strip() == self.COVER_RESOLVER_VERSION
        )

    def _ensure_cover_workers_started_locked(self) -> None:
        self._cover_workers = [t for t in self._cover_workers if t.is_alive()]
        limit = 2
        while len(self._cover_workers) < limit and not self._cover_queue.empty():
            worker = threading.Thread(
                target=self._cover_worker_loop,
                name=f"egam-cover-worker-{len(self._cover_workers)}",
                daemon=True,
            )
            self._cover_workers.append(worker)
            worker.start()

    def _enqueue_cover_fetch_locked(self, game: Dict[str, Any], *, bypass_failed: bool = False) -> None:
        app_name = self._normalize_app_name(game.get("app_name"))
        catalog_namespace = self._normalize_catalog_value(game.get("catalog_namespace"))
        catalog_item_id = self._normalize_catalog_value(game.get("catalog_item_id"))
        if not app_name:
            return
        if self._get_cover_data_url_locked(app_name):
            self._clear_failed_cover_locked(app_name)
            return
        if not catalog_namespace or not catalog_item_id:
            self._mark_cover_fetch_failed_locked(app_name, catalog_namespace, catalog_item_id, "missing_catalog_metadata")
            return
        if not bypass_failed and self._is_failed_cover_locked(app_name, catalog_namespace, catalog_item_id):
            return
        if app_name in self._queued_cover_app_names or app_name in self._inflight_cover_app_names:
            return
        self._queued_cover_app_names.add(app_name)
        self._cover_queue.put(
            {
                "app_name": app_name,
                "catalog_namespace": catalog_namespace,
                "catalog_item_id": catalog_item_id,
            }
        )
        self._ensure_cover_workers_started_locked()

    def _emit_cover_ready(self, app_name: str, cover_data_url: str) -> None:
        payload = {
            "app_name": self._normalize_app_name(app_name),
            "cover_data_url": str(cover_data_url or ""),
        }
        callback: Optional[Callable[[Dict[str, Any]], None]]
        with self._lock:
            callback = self._cover_ready_emitter
        if callback is None:
            return
        try:
            callback(payload)
        except Exception:
            pass

    def _graphql_request_payload(self, catalog_namespace: str, catalog_item_id: str) -> bytes:
        return json.dumps(
            {
                "operationName": self.GRAPHQL_OPERATION_NAME,
                "variables": {
                    "namespace": catalog_namespace,
                    "id": catalog_item_id,
                    "locale": "tr",
                },
                "query": (
                    "query getCatalogItem($namespace: String!, $id: String!, $locale: String) {"
                    " Catalog {"
                    "  catalogItem(namespace: $namespace, id: $id, locale: $locale) {"
                    "   id namespace keyImages { type url }"
                    "  }"
                    " }"
                    "}"
                ),
            },
            ensure_ascii=False,
        ).encode("utf-8")

    def _fetch_cover_source_url(self, catalog_namespace: str, catalog_item_id: str) -> Optional[str]:
        try:
            image_url = self._fetch_cover_source_url_via_graphql(catalog_namespace, catalog_item_id)
            if image_url:
                return image_url
        except Exception:
            pass
        return self._fetch_cover_source_url_via_catalog_service(catalog_namespace, catalog_item_id)

    def _fetch_cover_source_url_via_graphql(self, catalog_namespace: str, catalog_item_id: str) -> Optional[str]:
        request = urllib_request.Request(
            self.GRAPHQL_URL,
            data=self._graphql_request_payload(catalog_namespace, catalog_item_id),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "EpicGamesSwitch/1.0",
            },
            method="POST",
        )
        with urllib_request.urlopen(request, timeout=self.GRAPHQL_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
        item = (
            payload.get("data", {})
            .get("Catalog", {})
            .get("catalogItem", {})
        )
        if not isinstance(item, dict):
            return None
        key_images = item.get("keyImages") or []
        if not isinstance(key_images, list):
            return None
        best_url = None
        best_rank = len(self.PREFERRED_IMAGE_TYPES) + 1
        for image in key_images:
            if not isinstance(image, dict):
                continue
            image_url = str(image.get("url") or "").strip()
            if not image_url:
                continue
            image_type = str(image.get("type") or "").strip()
            if best_url is None:
                best_url = image_url
            if image_type in self.PREFERRED_IMAGE_TYPES:
                rank = self.PREFERRED_IMAGE_TYPES.index(image_type)
                if rank < best_rank:
                    best_rank = rank
                    best_url = image_url
        return best_url

    def _fetch_cover_source_url_via_catalog_service(self, catalog_namespace: str, catalog_item_id: str) -> Optional[str]:
        url = self.CATALOG_PUBLIC_URL_TEMPLATE.format(
            namespace=quote(catalog_namespace, safe=""),
            catalog_item_id=quote(catalog_item_id, safe=""),
        )
        request = urllib_request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "EpicGamesSwitch/1.0",
            },
        )
        with urllib_request.urlopen(request, timeout=self.GRAPHQL_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        item = payload.get(catalog_item_id) or {}
        if not isinstance(item, dict):
            return None
        key_images = item.get("keyImages") or []
        if not isinstance(key_images, list):
            return None
        best_url = None
        best_rank = len(self.PREFERRED_IMAGE_TYPES) + 1
        for image in key_images:
            if not isinstance(image, dict):
                continue
            image_url = str(image.get("url") or "").strip()
            if not image_url:
                continue
            image_type = str(image.get("type") or "").strip()
            if best_url is None:
                best_url = image_url
            if image_type in self.PREFERRED_IMAGE_TYPES:
                rank = self.PREFERRED_IMAGE_TYPES.index(image_type)
                if rank < best_rank:
                    best_rank = rank
                    best_url = image_url
        return best_url

    def _download_cover_source_bytes(self, image_url: str) -> bytes:
        request = urllib_request.Request(
            image_url,
            headers={
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "User-Agent": "EpicGamesSwitch/1.0",
            },
        )
        with urllib_request.urlopen(request, timeout=self.IMAGE_TIMEOUT_SECONDS) as response:
            return response.read()

    def _normalize_cover_image_bytes(self, source_bytes: bytes) -> bytes:
        output = io.BytesIO()
        with Image.open(io.BytesIO(source_bytes)) as image:
            normalized = image.convert("RGB")
            normalized.save(output, format="JPEG", quality=92, optimize=True)
        return output.getvalue()

    def _write_cover_bytes_to_disk(self, app_name: str, image_bytes: bytes) -> None:
        target_path = self._cover_cache_file_path(app_name)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target_path.with_suffix(".tmp")
        with open(temp_path, "wb") as handle:
            handle.write(image_bytes)
        temp_path.replace(target_path)

    def _process_cover_task(self, task: Dict[str, Any]) -> None:
        app_name = self._normalize_app_name(task.get("app_name"))
        catalog_namespace = self._normalize_catalog_value(task.get("catalog_namespace"))
        catalog_item_id = self._normalize_catalog_value(task.get("catalog_item_id"))
        if not app_name:
            return
        if not catalog_namespace or not catalog_item_id:
            with self._lock:
                self._mark_cover_fetch_failed_locked(app_name, catalog_namespace, catalog_item_id, "missing_catalog_metadata")
            return
        try:
            image_url = self._fetch_cover_source_url(catalog_namespace, catalog_item_id)
            if not image_url:
                with self._lock:
                    self._mark_cover_fetch_failed_locked(app_name, catalog_namespace, catalog_item_id, "cover_url_not_found")
                return
            source_bytes = self._download_cover_source_bytes(image_url)
            normalized_bytes = self._normalize_cover_image_bytes(source_bytes)
            self._write_cover_bytes_to_disk(app_name, normalized_bytes)
            data_url = self._build_cover_data_url(normalized_bytes)
            with self._lock:
                self._cover_ram_cache[app_name] = data_url
                self._clear_failed_cover_locked(app_name)
            self._emit_cover_ready(app_name, data_url)
        except (urllib_error.URLError, urllib_error.HTTPError):
            with self._lock:
                self._mark_cover_fetch_failed_locked(app_name, catalog_namespace, catalog_item_id, "network_error")
        except Exception:
            with self._lock:
                self._mark_cover_fetch_failed_locked(app_name, catalog_namespace, catalog_item_id, "cover_processing_failed")

    def _cover_worker_loop(self) -> None:
        while True:
            try:
                task = self._cover_queue.get(timeout=15.0)
            except queue.Empty:
                with self._lock:
                    if self._cover_queue.empty():
                        current_thread = threading.current_thread()
                        if current_thread in self._cover_workers:
                            self._cover_workers.remove(current_thread)
                        break
                    else:
                        continue

            app_name = self._normalize_app_name(task.get("app_name"))
            with self._lock:
                self._queued_cover_app_names.discard(app_name)
                if app_name:
                    self._inflight_cover_app_names.add(app_name)
            try:
                self._process_cover_task(task)
            finally:
                with self._lock:
                    self._inflight_cover_app_names.discard(app_name)
                    if not self._queued_cover_app_names and not self._inflight_cover_app_names:
                        if self._failed_covers_dirty:
                            try:
                                self._save_failed_covers_locked()
                                self._failed_covers_dirty = False
                            except Exception:
                                pass
                self._cover_queue.task_done()

    def _default_config(self) -> Dict[str, Any]:
        return {
            "schema_version": self.DEFAULT_SCHEMA_VERSION,
            "custom_paths": [],
            "pairings": {},
        }

    def _unique_profile_ids(self, profile_ids: List[str]) -> List[str]:
        valid_ids = {profile.id for profile in self.swapper.store.list_profiles()}
        unique_ids: List[str] = []
        for profile_id in list(profile_ids or []):
            normalized_id = str(profile_id or "").strip()
            if not normalized_id or normalized_id not in valid_ids or normalized_id in unique_ids:
                continue
            unique_ids.append(normalized_id)
        return unique_ids

    def _sanitize_pairings(self, raw_pairings: Any) -> Dict[str, Dict[str, Any]]:
        if not isinstance(raw_pairings, dict):
            return {}
        sanitized: Dict[str, Dict[str, Any]] = {}
        for app_name, entry in raw_pairings.items():
            normalized_app_name = str(app_name or "").strip()
            if not normalized_app_name or not isinstance(entry, dict):
                continue
            profile_ids = self._unique_profile_ids(entry.get("profile_ids") or [])
            if not profile_ids:
                continue
            default_profile_id = str(entry.get("default_profile_id") or "").strip() or None
            if default_profile_id not in profile_ids:
                default_profile_id = None
            launch_mode = str(entry.get("launch_mode") or "").strip().lower()
            if launch_mode != self.LAUNCH_MODE_ASK:
                launch_mode = self.LAUNCH_MODE_AUTO
            sanitized[normalized_app_name] = {
                "profile_ids": profile_ids,
                "default_profile_id": default_profile_id,
                "launch_mode": launch_mode,
            }
        return sanitized

    def _sanitize_custom_paths(self, raw_paths: Any) -> List[str]:
        if not isinstance(raw_paths, list):
            return []
        sanitized: List[str] = []
        for path_value in raw_paths:
            normalized_path = self._normalize_directory_path(path_value)
            if not normalized_path:
                continue
            if any(self._same_path(normalized_path, existing) for existing in sanitized):
                continue
            sanitized.append(normalized_path)
        return sanitized

    def _save_config_locked(self, payload: Dict[str, Any]) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.config_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        temp_path.replace(self.config_path)

    def _load_config_locked(self) -> Dict[str, Any]:
        raw_payload: Dict[str, Any] = {}
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as handle:
                    candidate = json.load(handle)
                if isinstance(candidate, dict):
                    raw_payload = candidate
            except Exception:
                raw_payload = {}

        normalized_payload = {
            "schema_version": self.DEFAULT_SCHEMA_VERSION,
            "custom_paths": self._sanitize_custom_paths(raw_payload.get("custom_paths")),
            "pairings": self._sanitize_pairings(raw_payload.get("pairings")),
        }
        if normalized_payload != raw_payload:
            self._save_config_locked(normalized_payload)
        return normalized_payload

    def _manifest_signature_locked(self) -> Tuple[int, int, str]:
        if not self.manifest_dir.exists():
            return (0, 0, "")
        newest_mtime_ns = 0
        newest_name = ""
        file_count = 0
        try:
            for path in self.manifest_dir.glob("*.item"):
                if not path.is_file():
                    continue
                file_count += 1
                stat_result = path.stat()
                current_mtime = int(getattr(stat_result, "st_mtime_ns", int(stat_result.st_mtime * 1_000_000_000)))
                if current_mtime >= newest_mtime_ns:
                    newest_mtime_ns = current_mtime
                    newest_name = path.name
        except Exception:
            return (-1, -1, "")
        return (file_count, newest_mtime_ns, newest_name)

    def _scan_manifest_games_locked(self) -> Dict[str, Dict[str, Any]]:
        games: Dict[str, Dict[str, Any]] = {}
        if not self.manifest_dir.exists():
            return games
        try:
            manifest_paths = sorted(self.manifest_dir.glob("*.item"))
        except Exception:
            return games

        for manifest_path in manifest_paths:
            try:
                with open(manifest_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            app_name = str(payload.get("AppName") or payload.get("MainGameAppName") or "").strip()
            install_location = self._normalize_directory_path(payload.get("InstallLocation"))
            if not app_name or not install_location:
                continue
            display_name = str(payload.get("DisplayName") or app_name).strip() or app_name
            games[app_name] = {
                "app_name": app_name,
                "display_name": display_name,
                "install_location": install_location,
                "launch_executable": str(payload.get("LaunchExecutable") or "").strip(),
                "manifest_path": str(manifest_path),
                "catalog_namespace": self._normalize_catalog_value(payload.get("CatalogNamespace")),
                "catalog_item_id": self._normalize_catalog_value(payload.get("CatalogItemId")),
            }
        return games

    def _get_manifest_games_locked(self, *, force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
        signature = self._manifest_signature_locked()
        if not force_refresh and signature == self._manifest_cache_signature and self._manifest_cache_games:
            return dict(self._manifest_cache_games)
        self._manifest_cache_games = self._scan_manifest_games_locked()
        self._manifest_cache_signature = signature
        return dict(self._manifest_cache_games)

    def _find_manifest_by_directory_locked(
        self,
        directory_path: str,
        *,
        force_refresh: bool = False,
    ) -> Optional[Dict[str, Any]]:
        normalized_directory = self._normalize_directory_path(directory_path)
        if not normalized_directory:
            return None
        manifest_games = self._get_manifest_games_locked(force_refresh=force_refresh)
        for game in manifest_games.values():
            if self._same_path(game.get("install_location", ""), normalized_directory):
                return dict(game)
        return None

    def _build_profile_selection_data(self, profile_ids: List[str]) -> List[Dict[str, Any]]:
        selections: List[Dict[str, Any]] = []
        for profile_id in list(profile_ids or []):
            profile = self.swapper.store.resolve_profile(profile_id)
            if profile is None:
                continue
            selections.append(
                {
                    "id": profile.id,
                    "display_name": profile.display_name,
                    "is_locked": bool(profile.is_locked),
                }
            )
        return selections

    def _pairing_for_app_locked(self, app_name: str, config: Dict[str, Any]) -> Dict[str, Any]:
        return dict(
            config.get("pairings", {}).get(
                app_name,
                {"profile_ids": [], "default_profile_id": None, "launch_mode": self.LAUNCH_MODE_AUTO},
            )
            or {"profile_ids": [], "default_profile_id": None, "launch_mode": self.LAUNCH_MODE_AUTO}
        )

    def _build_available_game_entry_locked(
        self,
        manifest_game: Dict[str, Any],
        pairing: Dict[str, Any],
        custom_path: Optional[str],
        cover_data_url: Optional[str],
    ) -> Dict[str, Any]:
        return {
            "id": manifest_game["app_name"],
            "app_name": manifest_game["app_name"],
            "display_name": manifest_game["display_name"],
            "install_location": manifest_game["install_location"],
            "launch_executable": manifest_game["launch_executable"],
            "catalog_namespace": manifest_game.get("catalog_namespace") or "",
            "catalog_item_id": manifest_game.get("catalog_item_id") or "",
            "cover_data_url": cover_data_url,
            "is_custom": bool(custom_path),
            "custom_path": custom_path,
            "is_available": True,
            "status": "ready",
            "pairing": {
                "profile_ids": list(pairing.get("profile_ids") or []),
                "default_profile_id": pairing.get("default_profile_id"),
                "launch_mode": str(pairing.get("launch_mode") or self.LAUNCH_MODE_AUTO),
            },
        }

    def _build_unavailable_custom_entry_locked(self, custom_path: str) -> Dict[str, Any]:
        path_obj = Path(custom_path)
        status = "missing_folder" if not path_obj.exists() else "manifest_mismatch"
        return {
            "id": f"custom::{custom_path}",
            "app_name": "",
            "display_name": path_obj.name or custom_path,
            "install_location": custom_path,
            "launch_executable": "",
            "catalog_namespace": "",
            "catalog_item_id": "",
            "cover_data_url": None,
            "is_custom": True,
            "custom_path": custom_path,
            "is_available": False,
            "status": status,
            "pairing": {
                "profile_ids": [],
                "default_profile_id": None,
                "launch_mode": self.LAUNCH_MODE_AUTO,
            },
        }

    def get_installed_games(self, *, force_refresh: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            config = self._load_config_locked()
            manifest_games = self._get_manifest_games_locked(force_refresh=force_refresh)
            custom_paths = list(config.get("custom_paths") or [])
            matched_custom_paths: List[str] = []
            games: List[Dict[str, Any]] = []

            for app_name, manifest_game in sorted(
                manifest_games.items(),
                key=lambda item: (str(item[1].get("display_name") or item[0]).casefold(), item[0].casefold()),
            ):
                matched_custom_path = next(
                    (path for path in custom_paths if self._same_path(path, manifest_game.get("install_location", ""))),
                    None,
                )
                if matched_custom_path:
                    matched_custom_paths.append(matched_custom_path)
                pairing = self._pairing_for_app_locked(app_name, config)
                cover_data_url = self._get_cover_data_url_locked(manifest_game.get("app_name"))
                if not cover_data_url:
                    self._enqueue_cover_fetch_locked(manifest_game, bypass_failed=bool(force_refresh))
                games.append(
                    self._build_available_game_entry_locked(
                        manifest_game,
                        pairing,
                        matched_custom_path,
                        cover_data_url,
                    )
                )

            for custom_path in custom_paths:
                if any(self._same_path(custom_path, matched_path) for matched_path in matched_custom_paths):
                    continue
                games.append(self._build_unavailable_custom_entry_locked(custom_path))

            return games

    def add_custom_game(self, directory_path: str) -> Tuple[bool, str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        normalized_path = self._normalize_directory_path(directory_path)
        if not normalized_path:
            return False, self.CODE_ERROR_GAME_FOLDER_REQUIRED, self.get_installed_games(), None
        game_directory = Path(normalized_path)
        if not game_directory.exists() or not game_directory.is_dir():
            return False, self.CODE_ERROR_GAME_INVALID_FOLDER, self.get_installed_games(), None
        egstore_dir = game_directory / ".egstore"
        if not egstore_dir.exists() or not egstore_dir.is_dir() or not (egstore_dir / "appmanifest.mfs").exists():
            return False, self.CODE_ERROR_GAME_INVALID_FOLDER, self.get_installed_games(), None

        with self._lock:
            manifest_game = self._find_manifest_by_directory_locked(normalized_path, force_refresh=False)
            if manifest_game is None:
                manifest_game = self._find_manifest_by_directory_locked(normalized_path, force_refresh=True)
            if manifest_game is None:
                return False, self.CODE_ERROR_GAME_MANIFEST_MISMATCH, self.get_installed_games(), None

            config = self._load_config_locked()
            custom_paths = list(config.get("custom_paths") or [])
            if not any(self._same_path(path, normalized_path) for path in custom_paths):
                custom_paths.append(normalized_path)
                config["custom_paths"] = custom_paths
                self._save_config_locked(config)
            games = self.get_installed_games()
            return True, self.CODE_SUCCESS_GAME_ADDED, games, dict(manifest_game)

    def remove_custom_game(self, directory_path: str) -> Tuple[bool, str, List[Dict[str, Any]]]:
        normalized_path = self._normalize_directory_path(directory_path)
        if not normalized_path:
            return False, self.CODE_ERROR_GAME_FOLDER_REQUIRED, self.get_installed_games()

        with self._lock:
            config = self._load_config_locked()
            custom_paths = [path for path in list(config.get("custom_paths") or []) if not self._same_path(path, normalized_path)]
            config["custom_paths"] = custom_paths
            self._save_config_locked(config)
            return True, self.CODE_SUCCESS_GAME_REMOVED, self.get_installed_games()

    def pair_game(
        self,
        app_name: str,
        profile_ids: List[str],
        default_profile_id: Optional[str] = None,
    ) -> Tuple[bool, str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        normalized_app_name = str(app_name or "").strip()
        if not normalized_app_name:
            return False, self.CODE_ERROR_GAME_NOT_FOUND, self.get_installed_games(), None

        with self._lock:
            manifest_game = self._get_manifest_games_locked().get(normalized_app_name)
            if manifest_game is None:
                return False, self.CODE_ERROR_GAME_NOT_FOUND, self.get_installed_games(), None

            sanitized_profile_ids = self._unique_profile_ids(profile_ids)
            normalized_default_profile_id = str(default_profile_id or "").strip() or None
            launch_mode = self.LAUNCH_MODE_AUTO
            if normalized_default_profile_id == self.ASK_EVERY_TIME_SENTINEL:
                normalized_default_profile_id = None
                launch_mode = self.LAUNCH_MODE_ASK
            elif normalized_default_profile_id not in sanitized_profile_ids:
                normalized_default_profile_id = None

            config = self._load_config_locked()
            pairings = dict(config.get("pairings") or {})
            if sanitized_profile_ids:
                pairings[normalized_app_name] = {
                    "profile_ids": sanitized_profile_ids,
                    "default_profile_id": normalized_default_profile_id,
                    "launch_mode": launch_mode,
                }
            else:
                pairings.pop(normalized_app_name, None)
            config["pairings"] = pairings
            self._save_config_locked(config)
            games = self.get_installed_games()
            return True, self.CODE_SUCCESS_GAME_PAIRING_SAVED, games, {
                "app_name": normalized_app_name,
                "profile_ids": sanitized_profile_ids,
                "default_profile_id": normalized_default_profile_id,
                "launch_mode": launch_mode,
            }

    def _resolve_effective_profile_for_launch_locked(
        self,
        app_name: str,
        profile_id: str = "",
    ) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]:
        config = self._load_config_locked()
        pairing = self._pairing_for_app_locked(app_name, config)
        paired_profile_ids = list(pairing.get("profile_ids") or [])
        explicit_profile_id = str(profile_id or "").strip()

        if explicit_profile_id:
            if explicit_profile_id not in paired_profile_ids:
                return None, self.CODE_ERROR_GAME_PROFILE_NOT_PAIRED, {
                    "app_name": app_name,
                    "profile_ids": paired_profile_ids,
                    "profiles": self._build_profile_selection_data(paired_profile_ids),
                }
            return explicit_profile_id, None, {}

        if not paired_profile_ids:
            return None, self.CODE_ERROR_GAME_PAIRING_REQUIRED, {"app_name": app_name}

        default_profile_id = str(pairing.get("default_profile_id") or "").strip() or None
        launch_mode = str(pairing.get("launch_mode") or self.LAUNCH_MODE_AUTO).strip().lower()
        if default_profile_id and default_profile_id in paired_profile_ids:
            return default_profile_id, None, {}
        if launch_mode == self.LAUNCH_MODE_ASK:
            return None, self.CODE_ERROR_GAME_PROFILE_SELECTION_REQUIRED, {
                "app_name": app_name,
                "profile_ids": paired_profile_ids,
                "profiles": self._build_profile_selection_data(paired_profile_ids),
            }
        if len(paired_profile_ids) == 1:
            return paired_profile_ids[0], None, {}
        return None, self.CODE_ERROR_GAME_PROFILE_SELECTION_REQUIRED, {
            "app_name": app_name,
            "profile_ids": paired_profile_ids,
            "profiles": self._build_profile_selection_data(paired_profile_ids),
        }

    def _launch_via_epic_protocol(self, app_name: str) -> Tuple[bool, str]:
        launch_uri = "com.epicgames.launcher://apps/{0}?action=launch&silent=true".format(quote(app_name, safe=""))
        try:
            os.startfile(launch_uri)
            return True, self.CODE_SUCCESS_GAME_LAUNCHED
        except FileNotFoundError:
            return False, AccountSwapper.CODE_ERROR_LAUNCHER_NOT_FOUND
        except Exception:
            return False, self.CODE_ERROR_GAME_LAUNCH_FAILED

    def launch_game(
        self,
        app_name: str,
        profile_id: str = "",
        *,
        master_key: Optional[bytes] = None,
        confirm_close_running_epic: bool = False,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        normalized_app_name = str(app_name or "").strip()
        if not normalized_app_name:
            return False, self.CODE_ERROR_GAME_NOT_FOUND, {}

        with self._lock:
            manifest_game = self._get_manifest_games_locked().get(normalized_app_name)
            if manifest_game is None:
                return False, self.CODE_ERROR_GAME_NOT_FOUND, {}

            effective_profile_id, error_code, error_data = self._resolve_effective_profile_for_launch_locked(
                normalized_app_name,
                profile_id,
            )
            if error_code:
                return False, error_code, error_data

            profile = self.swapper.store.resolve_profile(effective_profile_id)
            if profile is None:
                return False, AccountSwapper.CODE_ERROR_PROFILE_NOT_FOUND, {}

            target_already_prepared = self.swapper.is_profile_session_bound(profile.id) and self.swapper.is_epic_saved_exists()
            if self.swapper.is_epic_running():
                if self.swapper.is_profile_session_bound(profile.id):
                    if profile.is_locked and master_key is None:
                        return False, self.CODE_ERROR_GAME_PIN_REQUIRED, {
                            "app_name": normalized_app_name,
                            "profile_id": profile.id,
                        }
                    launch_success, launch_code = self._launch_via_epic_protocol(normalized_app_name)
                    return launch_success, launch_code, {
                        "app_name": normalized_app_name,
                        "profile_id": profile.id,
                    }
                if not confirm_close_running_epic:
                    active_profile = self.swapper.get_active_profile()
                    session_candidate_profile = self.swapper.get_session_candidate_profile()
                    return False, self.CODE_ERROR_GAME_EPIC_CONFIRM_REQUIRED, {
                        "app_name": normalized_app_name,
                        "profile_id": profile.id,
                        "running_profile_id": active_profile.id if active_profile else "",
                        "running_profile_name": active_profile.display_name if active_profile else "",
                        "session_candidate_profile_id": session_candidate_profile.id if session_candidate_profile else "",
                        "session_candidate_profile_name": session_candidate_profile.display_name if session_candidate_profile else "",
                    }

            if profile.is_locked and master_key is None:
                return False, self.CODE_ERROR_GAME_PIN_REQUIRED, {
                    "app_name": normalized_app_name,
                    "profile_id": profile.id,
                }

            if not target_already_prepared:
                if profile.is_locked:
                    exported_entries = self.vault_service.export_locked_profile_entries(profile.id, master_key=bytes(master_key))
                    prepare_success, prepare_code = self.swapper.prepare_profile_environment_from_entries(
                        profile.id,
                        exported_entries.get("payload_files") or [],
                        exported_entries.get("registry_backup"),
                    )
                else:
                    prepare_success, prepare_code = self.swapper.prepare_profile_environment(profile.id)
                if not prepare_success:
                    return False, prepare_code, {
                        "app_name": normalized_app_name,
                        "profile_id": profile.id,
                    }

            launch_success, launch_code = self._launch_via_epic_protocol(normalized_app_name)
            return launch_success, launch_code, {
                "app_name": normalized_app_name,
                "profile_id": profile.id,
            }
