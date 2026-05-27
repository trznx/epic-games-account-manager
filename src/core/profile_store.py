import json
import string
import shutil
import threading
import unicodedata
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


PROFILE_SCHEMA_VERSION = 4
NAME_MIN_LENGTH = 3
NAME_MAX_LENGTH = 32
ALLOWED_NAME_EXTRA_CHARACTERS = set(" @/&-*.,")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ProfileRecord:
    id: str
    display_name: str
    normalized_name: str
    account_id: Optional[str]
    created_at: str
    updated_at: str
    last_synced_at: Optional[str] = None
    last_used_at: Optional[str] = None
    last_switched_at: Optional[str] = None
    is_locked: bool = False
    manual_order: int = -1
    schema_version: int = PROFILE_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Optional[str]]:
        return asdict(self)


class ProfileStore:
    def __init__(self, profiles_dir: Path):
        self.profiles_path = Path(profiles_dir)
        self._lock = threading.RLock()
        self._profiles_cache: Dict[str, ProfileRecord] = {}
        self._ordered_profile_ids_cache: Optional[List[str]] = None
        self._startup_maintenance_completed = False
        self.ensure_profiles_dir()

    def ensure_profiles_dir(self) -> None:
        self.profiles_path.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def is_supported_display_name_character(char: str) -> bool:
        if char in ALLOWED_NAME_EXTRA_CHARACTERS:
            return True
        if char.isdigit():
            return True
        if not char.isalpha():
            return False
        try:
            return "LATIN" in unicodedata.name(char)
        except ValueError:
            return False

    @staticmethod
    def normalize_name(name: str) -> str:
        return "".join(name.split()).lower()

    @staticmethod
    def validate_display_name(name: str) -> Optional[str]:
        trimmed = name.strip()
        if not trimmed:
            return "NAME_EMPTY"
        if any(not ProfileStore.is_supported_display_name_character(char) for char in trimmed):
            return "NAME_INVALID_CHARACTERS"
        if not (NAME_MIN_LENGTH <= len(trimmed) <= NAME_MAX_LENGTH):
            return "NAME_LENGTH_INVALID"
        return None

    def generate_profile_id(self) -> str:
        return uuid.uuid4().hex

    def profile_dir(self, profile_id: str) -> Path:
        return self.profiles_path / profile_id

    def payload_path(self, profile_id: str) -> Path:
        return self.profile_dir(profile_id) / "payload"

    def metadata_path(self, profile_id: str) -> Path:
        return self.profile_dir(profile_id) / "metadata.json"

    def registry_backup_path(self, profile_id: str) -> Path:
        return self.profile_dir(profile_id) / "registry_backup.json"

    def vault_path(self, profile_id: str) -> Path:
        return self.profile_dir(profile_id) / "vault.json"

    def details_path(self, profile_id: str) -> Path:
        return self.profile_dir(profile_id) / "details.json"

    def _read_json(self, path: Path) -> Dict:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def _write_json(self, path: Path, payload: Dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        temp_path.replace(path)

    @staticmethod
    def _clone_profile(profile: ProfileRecord) -> ProfileRecord:
        return ProfileRecord(**profile.to_dict())

    def _is_modern_profile_dir(self, profile_dir: Path) -> bool:
        if not profile_dir.is_dir():
            return False
        metadata_path = profile_dir / "metadata.json"
        payload_dir = profile_dir / "payload"
        vault_path = profile_dir / "vault.json"
        if not metadata_path.exists():
            return False
        if payload_dir.is_dir() or vault_path.exists():
            return True
        return False

    @staticmethod
    def _looks_like_profile_id(value: str) -> bool:
        return len(value) == 32 and all(char in string.hexdigits for char in value)

    def _repair_corrupted_locked_profile(self, profile_dir: Path) -> Path:
        payload_dir = profile_dir / "payload"
        nested_metadata_path = payload_dir / "metadata.json"
        nested_vault_path = payload_dir / "vault.json"
        root_vault_path = profile_dir / "vault.json"
        if not nested_metadata_path.exists() or not nested_vault_path.exists() or root_vault_path.exists():
            return profile_dir

        try:
            original_metadata = self._read_json(nested_metadata_path)
            original_profile_id = str(original_metadata.get("id", "")).strip()
            if not self._looks_like_profile_id(original_profile_id):
                return profile_dir

            target_dir = self.profile_dir(original_profile_id)
            if target_dir.exists() and target_dir != profile_dir:
                return profile_dir

            temp_dir = self.profiles_path / f"__repair__{original_profile_id}"
            if temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=False)
            temp_dir.mkdir(parents=True, exist_ok=False)

            self._write_json(temp_dir / "metadata.json", original_metadata)
            shutil.move(str(nested_vault_path), str(temp_dir / "vault.json"))
            shutil.rmtree(profile_dir, ignore_errors=False)

            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=False)
            temp_dir.replace(target_dir)
            return target_dir
        except Exception:
            return profile_dir

    def _normalize_profile_storage(self, profile_id: str) -> None:
        metadata_path = self.metadata_path(profile_id)
        if not metadata_path.exists():
            return

        try:
            metadata = self._read_json(metadata_path)
        except Exception:
            return

        payload_dir = self.payload_path(profile_id)
        vault_path = self.vault_path(profile_id)
        registry_path = self.registry_backup_path(profile_id)
        is_locked = bool(metadata.get("is_locked", False))
        payload_exists = payload_dir.is_dir()
        vault_exists = vault_path.exists()

        changed = False

        if not is_locked and payload_exists and vault_exists:
            vault_path.unlink(missing_ok=True)
            vault_exists = False

        if not is_locked and not payload_exists and vault_exists:
            metadata["is_locked"] = True
            is_locked = True
            changed = True

        if is_locked and payload_exists and vault_exists:
            shutil.rmtree(payload_dir, ignore_errors=False)
            if registry_path.exists():
                registry_path.unlink()
            payload_exists = False

        if is_locked and not vault_exists and payload_exists:
            metadata["is_locked"] = False
            changed = True

        if changed:
            self._write_json(metadata_path, metadata)

    def migrate_legacy_profiles(self) -> None:
        self.ensure_profiles_dir()
        for entry in list(self.profiles_path.iterdir()):
            if not entry.is_dir():
                continue
            entry = self._repair_corrupted_locked_profile(entry)
            if self._is_modern_profile_dir(entry):
                continue

            legacy_name = entry.name.strip() or "Imported Account"
            profile_id = self.generate_profile_id()
            target_dir = self.profile_dir(profile_id)
            payload_dir = self.payload_path(profile_id)
            target_dir.mkdir(parents=True, exist_ok=False)

            try:
                shutil.move(str(entry), str(payload_dir))
                legacy_registry = payload_dir / "registry_backup.json"
                account_id = None

                if legacy_registry.exists():
                    try:
                        account_id = self._read_json(legacy_registry).get("account_id")
                    except Exception:
                        account_id = None
                    shutil.move(str(legacy_registry), str(self.registry_backup_path(profile_id)))

                timestamp = utc_now_iso()
                profile = ProfileRecord(
                    id=profile_id,
                    display_name=legacy_name,
                    normalized_name=self.normalize_name(legacy_name),
                    account_id=account_id,
                    created_at=timestamp,
                    updated_at=timestamp,
                    last_synced_at=timestamp,
                    last_used_at=timestamp,
                    is_locked=False,
                )
                self.save_metadata(profile)
            except Exception:
                shutil.rmtree(target_dir, ignore_errors=True)
                raise

    def _load_profile_from_disk(self, profile_id: str) -> ProfileRecord:
        payload = self._read_json(self.metadata_path(profile_id))
        return ProfileRecord(
            id=payload["id"],
            display_name=payload["display_name"],
            normalized_name=payload["normalized_name"],
            account_id=payload.get("account_id"),
            created_at=payload["created_at"],
            updated_at=payload["updated_at"],
            last_synced_at=payload.get("last_synced_at", payload["updated_at"]),
            last_used_at=payload.get("last_used_at"),
            last_switched_at=payload.get("last_switched_at"),
            is_locked=bool(payload.get("is_locked", False)),
            manual_order=self._coerce_manual_order(payload.get("manual_order")),
            schema_version=payload.get("schema_version", PROFILE_SCHEMA_VERSION),
        )

    def _cache_profiles_locked(self, profiles: List[ProfileRecord]) -> None:
        self._profiles_cache = {profile.id: self._clone_profile(profile) for profile in profiles}
        self._ordered_profile_ids_cache = [profile.id for profile in sorted(profiles, key=self._manual_order_sort_key)]

    def _rebuild_ordered_profile_ids_locked(self) -> None:
        ordered_profiles = sorted(self._profiles_cache.values(), key=self._manual_order_sort_key)
        self._ordered_profile_ids_cache = [profile.id for profile in ordered_profiles]

    def _upsert_profile_cache_locked(self, profile: ProfileRecord) -> None:
        self._profiles_cache[profile.id] = self._clone_profile(profile)
        self._rebuild_ordered_profile_ids_locked()

    def _ensure_cache_loaded_locked(self) -> None:
        if self._ordered_profile_ids_cache is None:
            self.run_startup_maintenance()

    def run_startup_maintenance(self) -> None:
        with self._lock:
            if self._startup_maintenance_completed and self._ordered_profile_ids_cache is not None:
                return
            self.ensure_profiles_dir()
            self.migrate_legacy_profiles()
            profiles: List[ProfileRecord] = []
            for entry in list(self.profiles_path.iterdir()):
                if not entry.is_dir():
                    continue
                entry = self._repair_corrupted_locked_profile(entry)
                if not self._is_modern_profile_dir(entry):
                    continue
                try:
                    self._normalize_profile_storage(entry.name)
                    profiles.append(self._load_profile_from_disk(entry.name))
                except Exception:
                    continue
            normalized_profiles = self._ensure_manual_ordering(profiles)
            self._cache_profiles_locked(normalized_profiles)
            self._startup_maintenance_completed = True

    def list_profiles(self) -> List[ProfileRecord]:
        with self._lock:
            self._ensure_cache_loaded_locked()
            ordered_ids = list(self._ordered_profile_ids_cache or [])
            return [self._clone_profile(self._profiles_cache[profile_id]) for profile_id in ordered_ids if profile_id in self._profiles_cache]

    def load_profile(self, profile_id: str) -> ProfileRecord:
        with self._lock:
            self._ensure_cache_loaded_locked()
            cached = self._profiles_cache.get(profile_id)
            if cached is not None:
                return self._clone_profile(cached)
            profile = self._load_profile_from_disk(profile_id)
            self._upsert_profile_cache_locked(profile)
            return self._clone_profile(profile)

    def save_metadata(self, profile: ProfileRecord) -> None:
        with self._lock:
            self._write_json(self.metadata_path(profile.id), profile.to_dict())
            self._upsert_profile_cache_locked(profile)

    def create_profile(self, display_name: str, account_id: Optional[str]) -> ProfileRecord:
        with self._lock:
            self._ensure_cache_loaded_locked()
            profile_id = self.generate_profile_id()
            timestamp = utc_now_iso()
            profile = ProfileRecord(
                id=profile_id,
                display_name=display_name.strip(),
                normalized_name=self.normalize_name(display_name),
                account_id=account_id,
                created_at=timestamp,
                updated_at=timestamp,
                last_synced_at=timestamp,
                last_used_at=timestamp,
                last_switched_at=None,
                is_locked=False,
                manual_order=self._next_manual_order_locked(),
            )
            self.profile_dir(profile_id).mkdir(parents=True, exist_ok=False)
            self.payload_path(profile_id).mkdir(parents=True, exist_ok=True)
            self.save_metadata(profile)
            return profile

    def update_profile_metadata(
        self,
        profile_id: str,
        *,
        display_name: Optional[str] = None,
        account_id: Optional[str] = None,
        last_synced_at: Optional[str] = None,
        last_used_at: Optional[str] = None,
        last_switched_at: Optional[str] = None,
        is_locked: Optional[bool] = None,
        manual_order: Optional[int] = None,
    ) -> ProfileRecord:
        profile = self.load_profile(profile_id)
        if display_name is not None:
            profile.display_name = display_name.strip()
            profile.normalized_name = self.normalize_name(display_name)
        if account_id is not None:
            profile.account_id = account_id
        if last_synced_at is not None:
            profile.last_synced_at = last_synced_at
        if last_used_at is not None:
            profile.last_used_at = last_used_at
        if last_switched_at is not None:
            profile.last_switched_at = last_switched_at
        if is_locked is not None:
            profile.is_locked = bool(is_locked)
        if manual_order is not None:
            profile.manual_order = int(manual_order)
        profile.updated_at = utc_now_iso()
        self.save_metadata(profile)
        return profile

    @staticmethod
    def _coerce_manual_order(value) -> int:
        try:
            normalized = int(value)
        except (TypeError, ValueError):
            return -1
        return normalized if normalized >= 0 else -1

    @staticmethod
    def _manual_order_sort_key(profile: ProfileRecord):
        manual_order = profile.manual_order if profile.manual_order >= 0 else 10**9
        return (
            manual_order,
            profile.display_name.casefold(),
            profile.created_at or "",
            profile.id,
        )

    def _ensure_manual_ordering(self, profiles: List[ProfileRecord]) -> List[ProfileRecord]:
        ordered_profiles = sorted(profiles, key=self._manual_order_sort_key)
        needs_normalization = False
        for index, profile in enumerate(ordered_profiles):
            if profile.manual_order != index:
                needs_normalization = True
                break

        if needs_normalization:
            for index, profile in enumerate(ordered_profiles):
                profile.manual_order = index
                self._write_json(self.metadata_path(profile.id), profile.to_dict())

        return ordered_profiles

    def _next_manual_order_locked(self) -> int:
        if not self._profiles_cache:
            return 0
        return max(profile.manual_order for profile in self._profiles_cache.values()) + 1

    def save_profile_order(self, ordered_profile_ids: List[str]) -> List[ProfileRecord]:
        with self._lock:
            self._ensure_cache_loaded_locked()
            profiles_by_id = {profile_id: self._clone_profile(profile) for profile_id, profile in self._profiles_cache.items()}
            normalized_ids = [str(profile_id or "").strip() for profile_id in list(ordered_profile_ids or [])]
            if len(normalized_ids) != len(profiles_by_id):
                raise ValueError("PROFILE_ORDER_INVALID")
            if len(set(normalized_ids)) != len(normalized_ids):
                raise ValueError("PROFILE_ORDER_INVALID")
            if set(normalized_ids) != set(profiles_by_id.keys()):
                raise ValueError("PROFILE_ORDER_INVALID")

            ordered_profiles: List[ProfileRecord] = []
            for index, profile_id in enumerate(normalized_ids):
                profile = profiles_by_id[profile_id]
                profile.manual_order = index
                self.save_metadata(profile)
                ordered_profiles.append(profile)
            return ordered_profiles

    def delete_profile(self, profile_id: str) -> None:
        with self._lock:
            shutil.rmtree(self.profile_dir(profile_id), ignore_errors=False)
            self._profiles_cache.pop(profile_id, None)
            if self._ordered_profile_ids_cache is not None:
                self._ordered_profile_ids_cache = [cached_id for cached_id in self._ordered_profile_ids_cache if cached_id != profile_id]

    def find_by_id(self, profile_id: str) -> Optional[ProfileRecord]:
        if not self.metadata_path(profile_id).exists():
            return None
        try:
            return self.load_profile(profile_id)
        except Exception:
            return None

    def find_by_account_id(self, account_id: Optional[str]) -> Optional[ProfileRecord]:
        if not account_id:
            return None
        for profile in self.list_profiles():
            if profile.account_id == account_id:
                return profile
        return None

    def find_by_display_name(self, display_name: str) -> Optional[ProfileRecord]:
        normalized_name = self.normalize_name(display_name)
        for profile in self.list_profiles():
            if profile.normalized_name == normalized_name:
                return profile
        return None

    def resolve_profile(self, profile_ref: str) -> Optional[ProfileRecord]:
        if not profile_ref:
            return None

        profile = self.find_by_id(profile_ref)
        if profile is not None:
            return profile
        return self.find_by_display_name(profile_ref)

    def display_name_exists(
        self,
        display_name: str,
        exclude_profile_id: Optional[str] = None,
    ) -> bool:
        normalized_name = self.normalize_name(display_name)
        for profile in self.list_profiles():
            if exclude_profile_id and profile.id == exclude_profile_id:
                continue
            if profile.normalized_name == normalized_name:
                return True
        return False

    def make_unique_display_name(self, base_name: str) -> str:
        candidate = base_name.strip()
        if not self.display_name_exists(candidate):
            return candidate

        suffix = 1
        while True:
            tentative = "{0} ({1})".format(base_name.strip(), suffix)
            if len(tentative) > NAME_MAX_LENGTH:
                trim_length = max(NAME_MIN_LENGTH, NAME_MAX_LENGTH - len(" ({0})".format(suffix)))
                tentative = "{0} ({1})".format(base_name.strip()[:trim_length].rstrip(), suffix)
            if not self.display_name_exists(tentative):
                return tentative
            suffix += 1
