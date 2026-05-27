import json
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from src.core.profile_detail_store import ProfileDetailStore
from src.core.profile_store import ProfileStore
from src.services.profile_detail_service import ProfileDetailService
from src.services.transfer_service import AESGCM, Argon2id, TransferService


@unittest.skipUnless(AESGCM is not None and Argon2id is not None, "cryptography is not installed")
class TransferServiceTests(unittest.TestCase):
    def _temp_root(self) -> Path:
        root = Path(tempfile.gettempdir()) / "EpicGamesSwitch-tests"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _make_temp_dir(self) -> Path:
        temp_dir = self._temp_root() / f"transfer-{uuid.uuid4().hex}"
        temp_dir.mkdir(parents=True, exist_ok=False)
        return temp_dir

    def test_export_import_roundtrip(self):
        temp_dir = self._make_temp_dir()
        try:
            source_store = ProfileStore(Path(temp_dir) / "source_profiles")
            source_detail_service = ProfileDetailService(source_store, ProfileDetailStore(source_store))
            profile = source_store.create_profile("Main Account", "acc-main")
            (source_store.payload_path(profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (source_store.payload_path(profile.id) / "Data" / "session.dat").write_text("payload", encoding="utf-8")
            with open(source_store.registry_backup_path(profile.id), "w", encoding="utf-8") as handle:
                json.dump({"account_id": "acc-main"}, handle)
            source_store.update_profile_metadata(
                profile.id,
                last_synced_at="2026-05-12T10:00:00+00:00",
                last_used_at="2026-05-12T11:00:00+00:00",
                last_switched_at="2026-05-12T11:30:00+00:00",
            )
            source_detail_service.save_detail(
                profile.id,
                notes=["Main account", "", "Ready for export"],
                tags=["Main", "Ranked"],
                custom_description="Primary Rocket League profile.",
                is_favorite=True,
            )

            package_path = Path(temp_dir) / "bundle.egas"
            exporter = TransferService(source_store, source_detail_service)
            success, code, data = exporter.export_profiles([profile.id], str(package_path), "Password123!")
            self.assertTrue(success, code)
            self.assertTrue(package_path.exists())
            exported_bytes = package_path.read_bytes()
            self.assertTrue(exported_bytes.startswith(TransferService.PACKAGE_MAGIC))
            self.assertNotIn(b"Main Account", exported_bytes)
            self.assertNotIn(b"session.dat", exported_bytes)

            target_store = ProfileStore(Path(temp_dir) / "target_profiles")
            target_detail_service = ProfileDetailService(target_store, ProfileDetailStore(target_store))
            importer = TransferService(target_store, target_detail_service)
            success, code, data = importer.import_profiles(str(package_path), "Password123!", "rename")
            self.assertTrue(success, code)
            self.assertEqual(data["imported"], 1)
            imported_profile = target_store.list_profiles()[0]
            imported_payload = target_store.payload_path(imported_profile.id) / "Data" / "session.dat"
            self.assertEqual(imported_payload.read_text(encoding="utf-8"), "payload")
            self.assertEqual(imported_profile.last_synced_at, "2026-05-12T10:00:00+00:00")
            self.assertEqual(imported_profile.last_used_at, "2026-05-12T11:00:00+00:00")
            self.assertEqual(imported_profile.last_switched_at, "2026-05-12T11:30:00+00:00")
            imported_detail = target_detail_service.get_detail(imported_profile.id)
            self.assertEqual(imported_detail.user.notes, ["Main account", "", "Ready for export"])
            self.assertEqual(imported_detail.user.tags, ["main", "ranked"])
            self.assertEqual(imported_detail.user.custom_description, "Primary Rocket League profile.")
            self.assertTrue(imported_detail.user.is_favorite)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_import_legacy_package_without_details_uses_default_detail(self):
        temp_dir = self._make_temp_dir()
        try:
            source_store = ProfileStore(Path(temp_dir) / "source_profiles")
            profile = source_store.create_profile("Main Account", "acc-main")
            (source_store.payload_path(profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (source_store.payload_path(profile.id) / "Data" / "session.dat").write_text("payload", encoding="utf-8")

            package_path = Path(temp_dir) / "bundle.egas"
            exporter = TransferService(source_store)
            success, code, _ = exporter.export_profiles([profile.id], str(package_path), "Password123!")
            self.assertTrue(success, code)

            target_store = ProfileStore(Path(temp_dir) / "target_profiles")
            target_detail_service = ProfileDetailService(target_store, ProfileDetailStore(target_store))
            importer = TransferService(target_store, target_detail_service)
            success, code, data = importer.import_profiles(str(package_path), "Password123!", "rename")
            self.assertTrue(success, code)
            self.assertEqual(data["imported"], 1)

            imported_profile = target_store.list_profiles()[0]
            imported_detail = target_detail_service.get_detail(imported_profile.id)
            self.assertEqual(imported_detail.user.notes, ["", "", ""])
            self.assertEqual(imported_detail.user.tags, [])
            self.assertEqual(imported_detail.user.custom_description, "")
            self.assertFalse(imported_detail.user.is_favorite)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_export_requires_strong_password(self):
        temp_dir = self._make_temp_dir()
        try:
            source_store = ProfileStore(Path(temp_dir) / "source_profiles")
            profile = source_store.create_profile("Main Account", "acc-main")
            (source_store.payload_path(profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (source_store.payload_path(profile.id) / "Data" / "session.dat").write_text("payload", encoding="utf-8")

            package_path = Path(temp_dir) / "bundle.egas"
            exporter = TransferService(source_store)
            success, code, _ = exporter.export_profiles([profile.id], str(package_path), "weakpass")
            self.assertFalse(success)
            self.assertEqual(code, TransferService.CODE_ERROR_PASSWORD_WEAK)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_export_does_not_use_payload_staging_copy(self):
        temp_dir = self._make_temp_dir()
        try:
            source_store = ProfileStore(Path(temp_dir) / "source_profiles")
            profile = source_store.create_profile("Main Account", "acc-main")
            deep_payload_file = (
                source_store.payload_path(profile.id)
                / "webcache_4430"
                / "Service Worker"
                / "CacheStorage"
                / "nested"
                / "session.dat"
            )
            deep_payload_file.parent.mkdir(parents=True, exist_ok=True)
            deep_payload_file.write_text("payload", encoding="utf-8")

            package_path = Path(temp_dir) / "bundle.egas"
            exporter = TransferService(source_store)
            with mock.patch.object(exporter, "_copy_payload", side_effect=AssertionError("staging copy should not run")):
                success, code, _ = exporter.export_profiles([profile.id], str(package_path), "Password123!")
            self.assertTrue(success, code)
            self.assertTrue(package_path.exists())
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_import_does_not_use_temporary_extract(self):
        temp_dir = self._make_temp_dir()
        try:
            source_store = ProfileStore(Path(temp_dir) / "source_profiles")
            profile = source_store.create_profile("Main Account", "acc-main")
            payload_file = source_store.payload_path(profile.id) / "Data" / "session.dat"
            payload_file.parent.mkdir(parents=True, exist_ok=True)
            payload_file.write_text("payload", encoding="utf-8")

            package_path = Path(temp_dir) / "bundle.egas"
            exporter = TransferService(source_store)
            success, code, _ = exporter.export_profiles([profile.id], str(package_path), "Password123!")
            self.assertTrue(success, code)

            target_store = ProfileStore(Path(temp_dir) / "target_profiles")
            importer = TransferService(target_store)
            with mock.patch.object(importer, "_safe_extract_archive", side_effect=AssertionError("temp extract should not run")):
                success, code, data = importer.import_profiles(str(package_path), "Password123!", "rename")
            self.assertTrue(success, code)
            self.assertEqual(data["imported"], 1)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
