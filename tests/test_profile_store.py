import json
import tempfile
import unittest
from pathlib import Path

from src.core.profile_store import ProfileStore


class ProfileStoreTests(unittest.TestCase):
    def test_legacy_profile_is_migrated_to_metadata_layout(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            legacy_profile = profiles_root / "Legacy Main"
            (legacy_profile / "Data").mkdir(parents=True, exist_ok=True)
            (legacy_profile / "Data" / "session.dat").write_text("session-x", encoding="utf-8")
            with open(legacy_profile / "registry_backup.json", "w", encoding="utf-8") as handle:
                json.dump({"account_id": "acc-legacy"}, handle)

            store = ProfileStore(profiles_root)
            profiles = store.list_profiles()

            self.assertEqual(len(profiles), 1)
            profile = profiles[0]
            self.assertEqual(profile.display_name, "Legacy Main")
            self.assertEqual(profile.account_id, "acc-legacy")
            self.assertIsNotNone(profile.last_used_at)
            self.assertIsNone(profile.last_switched_at)
            self.assertTrue(store.metadata_path(profile.id).exists())
            self.assertTrue(store.payload_path(profile.id).exists())
            self.assertTrue((store.payload_path(profile.id) / "Data" / "session.dat").exists())
            self.assertTrue(store.registry_backup_path(profile.id).exists())

    def test_validate_display_name_allows_latin_letters_numbers_spaces_and_supported_symbols(self):
        self.assertIsNone(ProfileStore.validate_display_name("Çağrı 123 @/Test & Co-*.,"))

    def test_validate_display_name_rejects_unsupported_characters(self):
        self.assertEqual(ProfileStore.validate_display_name("Test#Name"), "NAME_INVALID_CHARACTERS")


if __name__ == "__main__":
    unittest.main()
