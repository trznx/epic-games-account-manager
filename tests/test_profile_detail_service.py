import tempfile
import unittest
from pathlib import Path

from src.core.profile_detail_store import ProfileDetailStore
from src.core.profile_store import ProfileStore
from src.services.profile_detail_service import ProfileDetailService, ProfileDetailValidationError


class ProfileDetailServiceTests(unittest.TestCase):
    def _make_services(self):
        temp_dir = tempfile.TemporaryDirectory(dir="C:\\tmp")
        root = Path(temp_dir.name)
        store = ProfileStore(root / "Profiles")
        detail_store = ProfileDetailStore(store)
        service = ProfileDetailService(store, detail_store)
        return temp_dir, store, service

    def test_default_detail_record_has_expected_shape(self):
        temp_dir, store, service = self._make_services()
        try:
            profile = store.create_profile("Main Account", "acc-main")

            detail = service.get_detail(profile.id)

            self.assertEqual(detail.profile_id, profile.id)
            self.assertEqual(detail.user.notes, ["", "", ""])
            self.assertEqual(detail.user.tags, [])
            self.assertEqual(detail.user.custom_description, "")
            self.assertFalse(detail.user.is_favorite)
            self.assertIsNone(detail.epic.epic_original_name)
            self.assertIsNone(detail.epic.email)
        finally:
            temp_dir.cleanup()

    def test_save_detail_validates_notes_tags_and_description(self):
        temp_dir, store, service = self._make_services()
        try:
            profile = store.create_profile("Main Account", "acc-main")

            detail = service.save_detail(
                profile.id,
                notes=["Main ranked account", "", "Shared with family"],
                tags=["Main", "IŞIK"],
                custom_description="Only used for ranked matches.",
                is_favorite=True,
            )

            self.assertEqual(detail.user.notes[0], "Main ranked account")
            self.assertEqual(detail.user.notes[1], "")
            self.assertEqual(detail.user.tags, ["main", "ışık"])
            self.assertEqual(detail.user.custom_description, "Only used for ranked matches.")
            self.assertTrue(detail.user.is_favorite)
            self.assertIsNotNone(detail.user.favorite_marked_at)

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["ab", "", ""],
                    tags=[],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=["Main", "main"],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=["ab"],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=["Main", "Ranked", "Trade"],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=["rocket league"],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=["ranked!"],
                    custom_description="",
                )

            with self.assertRaises(ProfileDetailValidationError):
                service.save_detail(
                    profile.id,
                    notes=["", "", ""],
                    tags=[],
                    custom_description="ab",
                )
        finally:
            temp_dir.cleanup()

    def test_migrate_legacy_favorites_preserves_order_and_skips_when_backend_has_any(self):
        temp_dir, store, service = self._make_services()
        try:
            first = store.create_profile("Main Account", "acc-main")
            second = store.create_profile("Trading Account", "acc-trade")

            migrated = service.migrate_legacy_favorites([second.id, first.id])

            self.assertEqual(migrated, [second.id, first.id])
            self.assertEqual(service.favorite_profile_ids(), [second.id, first.id])

            third = store.create_profile("Spare Account", "acc-spare")
            self.assertEqual(service.migrate_legacy_favorites([third.id]), [second.id, first.id])
            self.assertEqual(service.favorite_profile_ids(), [second.id, first.id])
        finally:
            temp_dir.cleanup()


if __name__ == "__main__":
    unittest.main()
