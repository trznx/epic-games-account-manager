import uuid
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.core.audit_log_store import AuditLogStore
from src.services.audit_log_service import AuditLogService


def _test_root() -> Path:
    root = Path.cwd() / ".tmp-tests" / f"audit-log-{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    return root


class AuditLogServiceTests(unittest.TestCase):
    def test_mergeable_action_updates_recent_record_instead_of_spamming(self):
        store = AuditLogStore(_test_root())
        service = AuditLogService(store)

        first = service.record(
            AuditLogService.ACTION_PROFILE_FAVORITE_CHANGED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "X", "enabled": True},
        )
        second = service.record(
            AuditLogService.ACTION_PROFILE_FAVORITE_CHANGED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "X", "enabled": False},
        )

        records = store.load()
        self.assertEqual(len(records), 1)
        self.assertEqual(first.id, second.id)
        self.assertFalse(records[0].payload["enabled"])

    def test_critical_actions_always_create_distinct_records(self):
        store = AuditLogStore(_test_root())
        service = AuditLogService(store)

        service.record(
            AuditLogService.ACTION_PROFILE_SWITCHED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "X"},
        )
        service.record(
            AuditLogService.ACTION_PROFILE_SWITCHED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "X"},
        )

        records = store.load()
        self.assertEqual(len(records), 2)

    def test_merge_window_expiry_creates_new_record(self):
        store = AuditLogStore(_test_root())
        service = AuditLogService(store)

        original = service.record(
            AuditLogService.ACTION_PROFILE_RENAMED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "Old", "new_name": "New"},
        )
        stale = replace(
            original,
            updated_at=(datetime.now(timezone.utc) - timedelta(seconds=AuditLogService.SPAM_WINDOW_SECONDS + 5)).isoformat(),
        )
        store.save([stale])

        service.record(
            AuditLogService.ACTION_PROFILE_RENAMED,
            profile_id="profile-1",
            account_id="account-1",
            payload={"profile_name": "New", "new_name": "Newest"},
        )

        self.assertEqual(len(store.load()), 2)

    def test_range_filter_returns_only_recent_records(self):
        store = AuditLogStore(_test_root())
        service = AuditLogService(store)

        old_record = replace(
            store.create_record(AuditLogService.ACTION_PIN_ENABLED),
            created_at=(datetime.now(timezone.utc) - timedelta(days=40)).isoformat(),
            updated_at=(datetime.now(timezone.utc) - timedelta(days=40)).isoformat(),
        )
        new_record = store.create_record(AuditLogService.ACTION_PIN_CHANGED)
        store.save([old_record, new_record])

        result = service.list_records(AuditLogService.FILTER_30_DAYS, offset=0, limit=20)

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["action_type"], AuditLogService.ACTION_PIN_CHANGED)


if __name__ == "__main__":
    unittest.main()
