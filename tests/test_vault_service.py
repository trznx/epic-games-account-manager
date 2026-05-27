import tempfile
import unittest
from pathlib import Path

from src.core.profile_store import ProfileStore
from src.services.security_service import SecurityService
from src.services.vault_service import ActiveProfileLockError, VaultService


class VaultServiceTests(unittest.TestCase):
    def test_lock_and_unlock_profile_moves_sensitive_data_between_plaintext_and_vault(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            base_path = Path(temp_dir)
            store = ProfileStore(base_path / "Profiles")
            security = SecurityService(str(base_path / "security" / "vault_config.json"))
            security.setup_pin("1234")
            vault = VaultService(store, security)

            profile = store.create_profile("Main Account", "acc-main")
            payload_file = store.payload_path(profile.id) / "Data" / "session.dat"
            payload_file.parent.mkdir(parents=True, exist_ok=True)
            payload_file.write_text("session-secret", encoding="utf-8")
            registry_file = store.registry_backup_path(profile.id)
            registry_file.write_text('{"account_id":"acc-main"}', encoding="utf-8")

            vault.lock_profile(profile.id, pin="1234")

            self.assertTrue(vault.is_locked(profile.id))
            self.assertTrue(vault.vault_path(profile.id).exists())
            self.assertFalse(store.payload_path(profile.id).exists())
            self.assertFalse(registry_file.exists())

            vault.unlock_profile(profile.id, pin="1234")

            self.assertFalse(vault.is_locked(profile.id))
            self.assertFalse(vault.vault_path(profile.id).exists())
            self.assertEqual(payload_file.read_text(encoding="utf-8"), "session-secret")
            self.assertEqual(registry_file.read_text(encoding="utf-8"), '{"account_id":"acc-main"}')

    def test_active_profile_cannot_be_locked(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            base_path = Path(temp_dir)
            store = ProfileStore(base_path / "Profiles")
            security = SecurityService(str(base_path / "security" / "vault_config.json"))
            security.setup_pin("1234")
            vault = VaultService(store, security)

            profile = store.create_profile("Main Account", "acc-main")
            payload_file = store.payload_path(profile.id) / "Data" / "session.dat"
            payload_file.parent.mkdir(parents=True, exist_ok=True)
            payload_file.write_text("session-secret", encoding="utf-8")

            with self.assertRaises(ActiveProfileLockError):
                vault.lock_profile(profile.id, pin="1234", is_active=True)


if __name__ == "__main__":
    unittest.main()
