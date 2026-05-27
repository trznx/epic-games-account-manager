from __future__ import annotations

import unicodedata
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from src.core.profile_detail_store import (
    DETAIL_NOTE_SLOTS,
    ProfileDetailRecord,
    ProfileDetailStore,
    ProfileEpicDetail,
    ProfileUserDetail,
)
from src.core.profile_store import ProfileStore


NOTE_MIN_LENGTH = 3
NOTE_MAX_LENGTH = 64
TAG_MIN_LENGTH = 3
TAG_MAX_LENGTH = 8
TAG_MAX_COUNT = 2
DESCRIPTION_MIN_LENGTH = 3
DESCRIPTION_MAX_LENGTH = 120
ALLOWED_DETAIL_PUNCTUATION = set(" @/&-*.,:;!?()[]'\"+#_%")


class ProfileDetailValidationError(ValueError):
    pass


class ProfileDetailService:
    def __init__(self, profile_store: ProfileStore, detail_store: ProfileDetailStore):
        self.profile_store = profile_store
        self.detail_store = detail_store

    def get_detail(self, profile_id: str) -> ProfileDetailRecord:
        self._ensure_profile_exists(profile_id)
        return self.detail_store.load(profile_id)

    def get_detail_payload(self, profile_id: str) -> Dict[str, Any]:
        return self.get_detail(profile_id).to_dict()

    def save_detail(
        self,
        profile_id: str,
        *,
        notes: Iterable[str],
        tags: Iterable[str],
        custom_description: str,
        is_favorite: Optional[bool] = None,
    ) -> ProfileDetailRecord:
        current = self.get_detail(profile_id)
        normalized_notes = self._normalize_notes(notes, strict=True)
        normalized_tags = self._normalize_tags(tags, strict=True)
        normalized_description = self._normalize_description(custom_description, strict=True)

        favorite_value = current.user.is_favorite if is_favorite is None else bool(is_favorite)
        favorite_marked_at = current.user.favorite_marked_at
        if favorite_value and not favorite_marked_at:
            favorite_marked_at = self._favorite_timestamp()
        if not favorite_value:
            favorite_marked_at = None

        record = replace(
            current,
            user=ProfileUserDetail(
                notes=normalized_notes,
                tags=normalized_tags,
                custom_description=normalized_description,
                is_favorite=favorite_value,
                favorite_marked_at=favorite_marked_at,
                is_tray_enabled=current.user.is_tray_enabled,
                tray_marked_at=current.user.tray_marked_at,
            ),
        )
        self.detail_store.save(record)
        return record

    def toggle_favorite(self, profile_id: str) -> ProfileDetailRecord:
        current = self.get_detail(profile_id)
        next_value = not current.user.is_favorite
        record = replace(
            current,
            user=replace(
                current.user,
                is_favorite=next_value,
                favorite_marked_at=self._favorite_timestamp() if next_value else None,
            ),
        )
        self.detail_store.save(record)
        return record

    def set_favorite(self, profile_id: str, enabled: bool, favorite_marked_at: Optional[str] = None) -> ProfileDetailRecord:
        current = self.get_detail(profile_id)
        record = replace(
            current,
            user=replace(
                current.user,
                is_favorite=bool(enabled),
                favorite_marked_at=(favorite_marked_at or self._favorite_timestamp()) if enabled else None,
            ),
        )
        self.detail_store.save(record)
        return record

    def migrate_legacy_favorites(self, profile_ids: Iterable[str]) -> List[str]:
        if self.has_any_favorites():
            return self.favorite_profile_ids()
        migrated: List[str] = []
        base = datetime.now(timezone.utc).replace(microsecond=0)
        for index, profile_id in enumerate(profile_ids):
            if not self.profile_store.find_by_id(profile_id):
                continue
            timestamp = (base + timedelta(seconds=index)).isoformat()
            self.set_favorite(profile_id, True, favorite_marked_at=timestamp)
            migrated.append(profile_id)
        return migrated

    def has_any_favorites(self) -> bool:
        for profile in self.profile_store.list_profiles():
            if self.detail_store.load(profile.id).user.is_favorite:
                return True
        return False

    def favorite_profile_ids(self) -> List[str]:
        favorites = []
        for profile in self.profile_store.list_profiles():
            detail = self.detail_store.load(profile.id)
            if detail.user.is_favorite:
                favorites.append(
                    (
                        detail.user.favorite_marked_at or "",
                        profile.id,
                    )
                )
        favorites.sort(key=lambda item: item[0] or "")
        return [profile_id for _, profile_id in favorites]

    def tray_profile_ids(self) -> List[str]:
        tray_profiles = []
        for profile in self.profile_store.list_profiles():
            detail = self.detail_store.load(profile.id)
            if detail.user.is_tray_enabled:
                tray_profiles.append(
                    (
                        detail.user.tray_marked_at or "",
                        profile.id,
                    )
                )
        tray_profiles.sort(key=lambda item: item[0] or "")
        return [profile_id for _, profile_id in tray_profiles]

    def set_tray_enabled(self, profile_id: str, enabled: bool) -> ProfileDetailRecord:
        current = self.get_detail(profile_id)
        next_value = bool(enabled)
        record = replace(
            current,
            user=replace(
                current.user,
                is_tray_enabled=next_value,
                tray_marked_at=(current.user.tray_marked_at or self._favorite_timestamp()) if next_value else None,
            ),
        )
        self.detail_store.save(record)
        return record

    def favorite_summary_map(self, profile_ids: Iterable[str]) -> Dict[str, Dict[str, Any]]:
        summary: Dict[str, Dict[str, Any]] = {}
        for profile_id in profile_ids:
            detail = self.detail_store.load(profile_id)
            summary[profile_id] = {
                "is_favorite": detail.user.is_favorite,
                "favorite_marked_at": detail.user.favorite_marked_at,
                "is_tray_enabled": detail.user.is_tray_enabled,
                "tray_marked_at": detail.user.tray_marked_at,
                "tags": list(detail.user.tags or []),
                "custom_description": detail.user.custom_description or "",
            }
        return summary

    def import_detail(self, profile_id: str, payload: Optional[Dict[str, Any]]) -> ProfileDetailRecord:
        self._ensure_profile_exists(profile_id)
        current = self.detail_store.default_record(profile_id)
        raw = payload or {}
        epic_payload = raw.get("epic") or {}
        user_payload = raw.get("user") or {}

        record = replace(
            current,
            epic=ProfileEpicDetail(
                epic_original_name=self._optional_text(epic_payload.get("epic_original_name")),
                email=self._optional_text(epic_payload.get("email")),
            ),
            user=ProfileUserDetail(
                notes=self._normalize_notes(user_payload.get("notes") or [], strict=False),
                tags=self._normalize_tags(user_payload.get("tags") or [], strict=False),
                custom_description=self._normalize_description(
                    user_payload.get("custom_description") or "",
                    strict=False,
                ),
                is_favorite=bool(user_payload.get("is_favorite", False)),
                favorite_marked_at=self._optional_text(user_payload.get("favorite_marked_at")),
                is_tray_enabled=bool(user_payload.get("is_tray_enabled", False)),
                tray_marked_at=self._optional_text(user_payload.get("tray_marked_at")),
            ),
        )
        if record.user.is_favorite and not record.user.favorite_marked_at:
            record.user.favorite_marked_at = self._favorite_timestamp()
        self.detail_store.save(record)
        return record

    def export_payload(self, profile_id: str) -> Dict[str, Any]:
        return self.get_detail(profile_id).to_dict()

    def _ensure_profile_exists(self, profile_id: str) -> None:
        if not self.profile_store.find_by_id(profile_id):
            raise FileNotFoundError(profile_id)

    def _normalize_notes(self, notes: Iterable[str], *, strict: bool) -> List[str]:
        values = list(notes)[:DETAIL_NOTE_SLOTS]
        normalized: List[str] = []
        for value in values:
            text = self._normalize_text(value, strict=strict)
            if text and not (NOTE_MIN_LENGTH <= len(text) <= NOTE_MAX_LENGTH):
                if strict:
                    raise ProfileDetailValidationError("DETAIL_NOTE_LENGTH_INVALID")
                text = text[:NOTE_MAX_LENGTH].strip()
                if len(text) < NOTE_MIN_LENGTH:
                    text = ""
            normalized.append(text)
        while len(normalized) < DETAIL_NOTE_SLOTS:
            normalized.append("")
        return normalized

    def _normalize_tags(self, tags: Iterable[str], *, strict: bool) -> List[str]:
        raw_values = list(tags)
        normalized: List[str] = []
        seen = set()
        for raw in raw_values:
            text = self._normalize_tag(raw, strict=strict)
            if not text:
                continue
            lowered = text.casefold()
            if lowered in seen:
                if strict:
                    raise ProfileDetailValidationError("DETAIL_TAG_DUPLICATE")
                continue
            seen.add(lowered)
            normalized.append(text)
            if len(normalized) == TAG_MAX_COUNT:
                break
        if strict and len(raw_values) > TAG_MAX_COUNT:
            meaningful = [value for value in raw_values if str(value or "").strip()]
            if len(meaningful) > TAG_MAX_COUNT:
                raise ProfileDetailValidationError("DETAIL_TAG_COUNT_INVALID")
        return normalized

    def _normalize_description(self, value: str, *, strict: bool) -> str:
        text = self._normalize_text(value, strict=strict)
        if not text:
            return ""
        if DESCRIPTION_MIN_LENGTH <= len(text) <= DESCRIPTION_MAX_LENGTH:
            return text
        if strict:
            raise ProfileDetailValidationError("DETAIL_DESCRIPTION_LENGTH_INVALID")
        return text[:DESCRIPTION_MAX_LENGTH].strip()

    def _normalize_text(self, value: Any, *, strict: bool) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        filtered = "".join(char for char in raw if self._is_supported_detail_character(char))
        if strict and filtered != raw:
            raise ProfileDetailValidationError("DETAIL_TEXT_INVALID_CHARACTERS")
        return filtered.strip()

    def _normalize_tag(self, value: Any, *, strict: bool) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        filtered = "".join(char for char in raw if self._is_supported_tag_character(char))
        if strict and filtered != raw:
            raise ProfileDetailValidationError("DETAIL_TAG_INVALID_CHARACTERS")
        filtered = self._normalize_tag_case(filtered.strip())
        if not filtered:
            return ""
        if TAG_MIN_LENGTH <= len(filtered) <= TAG_MAX_LENGTH:
            return filtered
        if strict:
            raise ProfileDetailValidationError("DETAIL_TAG_LENGTH_INVALID")
        return filtered[:TAG_MAX_LENGTH].strip()

    @staticmethod
    def _normalize_tag_case(value: str) -> str:
        return value.translate(str.maketrans({"I": "ı", "İ": "i"})).lower()

    @staticmethod
    def _optional_text(value: Any) -> Optional[str]:
        text = str(value or "").strip()
        return text or None

    @staticmethod
    def _favorite_timestamp() -> str:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    @staticmethod
    def _is_supported_detail_character(char: str) -> bool:
        if char in ALLOWED_DETAIL_PUNCTUATION:
            return True
        if char.isdigit() or char.isspace():
            return True
        if not char.isalpha():
            return False
        try:
            return "LATIN" in unicodedata.name(char)
        except ValueError:
            return False

    @staticmethod
    def _is_supported_tag_character(char: str) -> bool:
        if char.isdigit():
            return True
        if not char.isalpha():
            return False
        try:
            return "LATIN" in unicodedata.name(char)
        except ValueError:
            return False
