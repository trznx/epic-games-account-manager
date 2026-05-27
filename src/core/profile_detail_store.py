from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
import threading
from typing import Any, Dict, List, Optional

from src.core.profile_store import ProfileStore


PROFILE_DETAIL_SCHEMA_VERSION = 1
DETAIL_NOTE_SLOTS = 3


@dataclass
class ProfileEpicDetail:
    epic_original_name: Optional[str] = None
    email: Optional[str] = None

    def to_dict(self) -> Dict[str, Optional[str]]:
        return asdict(self)


@dataclass
class ProfileUserDetail:
    notes: List[str] = field(default_factory=lambda: [""] * DETAIL_NOTE_SLOTS)
    tags: List[str] = field(default_factory=list)
    custom_description: str = ""
    is_favorite: bool = False
    favorite_marked_at: Optional[str] = None
    is_tray_enabled: bool = False
    tray_marked_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProfileDetailRecord:
    profile_id: str
    epic: ProfileEpicDetail = field(default_factory=ProfileEpicDetail)
    user: ProfileUserDetail = field(default_factory=ProfileUserDetail)
    schema_version: int = PROFILE_DETAIL_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["epic"] = self.epic.to_dict()
        payload["user"] = self.user.to_dict()
        return payload


class ProfileDetailStore:
    def __init__(self, profile_store: ProfileStore):
        self.profile_store = profile_store
        self._lock = threading.RLock()
        self._detail_cache: Dict[str, ProfileDetailRecord] = {}

    def detail_path(self, profile_id: str):
        return self.profile_store.details_path(profile_id)

    def default_record(self, profile_id: str) -> ProfileDetailRecord:
        return ProfileDetailRecord(profile_id=profile_id)

    def load(self, profile_id: str) -> ProfileDetailRecord:
        with self._lock:
            cached = self._detail_cache.get(profile_id)
            if cached is not None:
                return deepcopy(cached)
            path = self.detail_path(profile_id)
            if not path.exists():
                record = self.default_record(profile_id)
            else:
                payload = self.profile_store._read_json(path)
                record = self._coerce_record(profile_id, payload)
            self._detail_cache[profile_id] = deepcopy(record)
            return deepcopy(record)

    def save(self, record: ProfileDetailRecord) -> None:
        with self._lock:
            self.profile_store._write_json(self.detail_path(record.profile_id), record.to_dict())
            self._detail_cache[record.profile_id] = deepcopy(record)

    def delete(self, profile_id: str) -> None:
        with self._lock:
            self.detail_path(profile_id).unlink(missing_ok=True)
            self._detail_cache.pop(profile_id, None)

    def exists(self, profile_id: str) -> bool:
        return self.detail_path(profile_id).exists()

    def _coerce_record(self, profile_id: str, payload: Dict[str, Any]) -> ProfileDetailRecord:
        epic_payload = payload.get("epic") or {}
        user_payload = payload.get("user") or {}

        notes = user_payload.get("notes")
        if not isinstance(notes, list):
            notes = []
        normalized_notes = [str(value or "") for value in notes[:DETAIL_NOTE_SLOTS]]
        while len(normalized_notes) < DETAIL_NOTE_SLOTS:
            normalized_notes.append("")

        tags = user_payload.get("tags")
        if not isinstance(tags, list):
            tags = []
        normalized_tags = [str(value or "") for value in tags]

        return ProfileDetailRecord(
            profile_id=profile_id,
            epic=ProfileEpicDetail(
                epic_original_name=self._optional_string(epic_payload.get("epic_original_name")),
                email=self._optional_string(epic_payload.get("email")),
            ),
            user=ProfileUserDetail(
                notes=normalized_notes,
                tags=normalized_tags,
                custom_description=str(user_payload.get("custom_description") or ""),
                is_favorite=bool(user_payload.get("is_favorite", False)),
                favorite_marked_at=self._optional_string(user_payload.get("favorite_marked_at")),
                is_tray_enabled=bool(user_payload.get("is_tray_enabled", False)),
                tray_marked_at=self._optional_string(user_payload.get("tray_marked_at")),
            ),
            schema_version=int(payload.get("schema_version") or PROFILE_DETAIL_SCHEMA_VERSION),
        )

    @staticmethod
    def _optional_string(value: Any) -> Optional[str]:
        text = str(value or "").strip()
        return text or None
