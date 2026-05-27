from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.core.audit_log_store import AuditLogRecord, AuditLogStore
from src.core.profile_store import utc_now_iso


class AuditLogService:
    MAX_RECORDS = 250
    ACTION_PIN_ENABLED = "pin_enabled"
    ACTION_PIN_DISABLED = "pin_disabled"
    ACTION_PIN_CHANGED = "pin_changed"
    ACTION_PIN_REMEMBER_ENABLED = "pin_remember_enabled"
    ACTION_PIN_REMEMBER_DISABLED = "pin_remember_disabled"
    ACTION_UNLOCK_ALL = "unlock_all_profiles"
    ACTION_PROFILE_SAVED = "profile_saved"
    ACTION_PROFILE_SWITCHED = "profile_switched"
    ACTION_PROFILE_LOCKED = "profile_locked"
    ACTION_PROFILE_UNLOCKED = "profile_unlocked"
    ACTION_PROFILE_DELETED = "profile_deleted"
    ACTION_PROFILE_FAVORITE_CHANGED = "profile_favorite_changed"
    ACTION_PROFILE_RENAMED = "profile_renamed"
    ACTION_PROFILE_TAGS_UPDATED = "profile_tags_updated"
    ACTION_PROFILE_ABOUT_UPDATED = "profile_about_updated"
    ACTION_PROFILES_EXPORTED = "profiles_exported"
    ACTION_PROFILES_IMPORTED = "profiles_imported"

    FILTER_DAY = "day"
    FILTER_7_DAYS = "7days"
    FILTER_30_DAYS = "30days"
    FILTER_ALL = "all"

    SPAM_WINDOW_SECONDS = 60
    MERGEABLE_ACTIONS = {
        ACTION_PROFILE_FAVORITE_CHANGED,
        ACTION_PROFILE_RENAMED,
        ACTION_PROFILE_TAGS_UPDATED,
        ACTION_PROFILE_ABOUT_UPDATED,
    }

    def __init__(self, store: AuditLogStore):
        self.store = store

    def record(
        self,
        action_type: str,
        *,
        profile_id: Optional[str] = None,
        account_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> AuditLogRecord:
        records = self.store.load()
        new_record = self.store.create_record(
            action_type,
            profile_id=profile_id,
            account_id=account_id,
            payload=payload,
        )

        if action_type in self.MERGEABLE_ACTIONS:
            merged_record = self._merge_into_recent_record(records, new_record)
            if merged_record is not None:
                self.store.save(self._trim_records(records))
                return merged_record

        records.append(new_record)
        self.store.save(self._trim_records(records))
        return new_record

    def list_records(
        self,
        range_key: str = FILTER_ALL,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        safe_offset = max(0, int(offset or 0))
        safe_limit = max(1, min(int(limit or 50), 200))
        filtered = self._filtered_records(range_key)
        total = len(filtered)
        items = filtered[safe_offset : safe_offset + safe_limit]
        next_offset = safe_offset + len(items)
        return {
            "items": [self._record_to_payload(record) for record in items],
            "total": total,
            "has_more": next_offset < total,
            "next_offset": next_offset,
            "range_key": self._normalize_range_key(range_key),
        }

    def clear(self) -> None:
        self.store.clear()

    def _trim_records(self, records: List[AuditLogRecord]) -> List[AuditLogRecord]:
        if len(records) <= self.MAX_RECORDS:
            return records
        return records[-self.MAX_RECORDS :]

    def _merge_into_recent_record(
        self,
        records: List[AuditLogRecord],
        new_record: AuditLogRecord,
    ) -> Optional[AuditLogRecord]:
        new_timestamp = self._parse_iso(new_record.updated_at)
        merge_key = self._merge_key(new_record)
        if not merge_key:
            return None
        for index in range(len(records) - 1, -1, -1):
            existing = records[index]
            if existing.action_type != new_record.action_type:
                continue
            if self._merge_key(existing) != merge_key:
                continue
            existing_timestamp = self._parse_iso(existing.updated_at or existing.created_at)
            if existing_timestamp is None:
                continue
            if (new_timestamp - existing_timestamp).total_seconds() > self.SPAM_WINDOW_SECONDS:
                break
            merged_payload = dict(existing.payload or {})
            merged_payload.update(dict(new_record.payload or {}))
            merged_record = replace(existing, updated_at=new_record.updated_at, payload=merged_payload)
            records[index] = merged_record
            return merged_record
        return None

    def _filtered_records(self, range_key: str) -> List[AuditLogRecord]:
        threshold = self._range_threshold(range_key)
        records = self.store.load()
        if threshold is not None:
            records = [
                record
                for record in records
                if self._parse_iso(record.updated_at or record.created_at) >= threshold
            ]
        records.sort(
            key=lambda record: self._parse_iso(record.updated_at or record.created_at),
            reverse=True,
        )
        return records

    def _range_threshold(self, range_key: str) -> Optional[datetime]:
        normalized = self._normalize_range_key(range_key)
        now = datetime.now(timezone.utc)
        if normalized == self.FILTER_DAY:
            return now - timedelta(days=1)
        if normalized == self.FILTER_7_DAYS:
            return now - timedelta(days=7)
        if normalized == self.FILTER_30_DAYS:
            return now - timedelta(days=30)
        return None

    def _normalize_range_key(self, range_key: str) -> str:
        value = str(range_key or self.FILTER_ALL).strip().lower()
        if value in {self.FILTER_DAY, self.FILTER_7_DAYS, self.FILTER_30_DAYS, self.FILTER_ALL}:
            return value
        return self.FILTER_ALL

    def _record_to_payload(self, record: AuditLogRecord) -> Dict[str, Any]:
        return {
            "id": record.id,
            "action_type": record.action_type,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "profile_id": record.profile_id,
            "account_id": record.account_id,
            "payload": dict(record.payload or {}),
        }

    @staticmethod
    def _merge_key(record: AuditLogRecord) -> Optional[str]:
        base_value = record.account_id or record.profile_id
        if not base_value:
            return None
        return f"{record.action_type}:{base_value}"

    @staticmethod
    def _parse_iso(value: Optional[str]) -> datetime:
        raw = str(value or utc_now_iso()).strip()
        try:
            parsed = datetime.fromisoformat(raw)
        except Exception:
            parsed = datetime.now(timezone.utc)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
