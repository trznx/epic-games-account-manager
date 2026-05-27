from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.profile_store import utc_now_iso
from src.core.storage_paths import AUDIT_LOG_PATH, USER_DATA_DIR


@dataclass
class AuditLogRecord:
    id: str
    action_type: str
    created_at: str
    updated_at: str
    profile_id: Optional[str] = None
    account_id: Optional[str] = None
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AuditLogStore:
    FILE_NAME = "audit-log.json"

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = Path(root_dir) if root_dir else USER_DATA_DIR
        self.path = self.root_dir / self.FILE_NAME if root_dir else AUDIT_LOG_PATH

    def load(self) -> List[AuditLogRecord]:
        raw_payload = self._read_payload()
        raw_items = raw_payload.get("items") or []
        records: List[AuditLogRecord] = []
        for item in raw_items:
            try:
                records.append(
                    AuditLogRecord(
                        id=str(item.get("id") or uuid.uuid4().hex),
                        action_type=str(item.get("action_type") or "").strip(),
                        created_at=str(item.get("created_at") or utc_now_iso()),
                        updated_at=str(item.get("updated_at") or item.get("created_at") or utc_now_iso()),
                        profile_id=self._optional_text(item.get("profile_id")),
                        account_id=self._optional_text(item.get("account_id")),
                        payload=dict(item.get("payload") or {}),
                    )
                )
            except Exception:
                continue
        return records

    def save(self, records: List[AuditLogRecord]) -> None:
        payload = {"items": [record.to_dict() for record in records]}
        self._write_payload(payload)

    def clear(self) -> None:
        self.save([])

    def create_record(
        self,
        action_type: str,
        *,
        profile_id: Optional[str] = None,
        account_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> AuditLogRecord:
        timestamp = utc_now_iso()
        return AuditLogRecord(
            id=uuid.uuid4().hex,
            action_type=str(action_type or "").strip(),
            created_at=timestamp,
            updated_at=timestamp,
            profile_id=self._optional_text(profile_id),
            account_id=self._optional_text(account_id),
            payload=dict(payload or {}),
        )

    def _read_payload(self) -> Dict[str, Any]:
        if not self.path.exists():
            return {"items": []}
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except Exception:
            return {"items": []}
        if not isinstance(raw, dict):
            return {"items": []}
        return raw

    def _write_payload(self, payload: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        temp_path.replace(self.path)

    @staticmethod
    def _optional_text(value: Any) -> Optional[str]:
        text = str(value or "").strip()
        return text or None
