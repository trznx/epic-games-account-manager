import json
import shutil
import unittest
import uuid
from pathlib import Path

from src.core.storage_paths import ensure_user_data_ready


class StoragePathsTests(unittest.TestCase):
    def _temp_root(self) -> Path:
        root = Path(__file__).resolve().parents[1] / ".tmp-tests" / "storage-paths"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _make_temp_dir(self, prefix: str) -> Path:
        temp_dir = self._temp_root() / f"{prefix}-{uuid.uuid4().hex}"
        temp_dir.mkdir(parents=True, exist_ok=False)
        return temp_dir

    def test_legacy_install_data_is_migrated_to_user_data_root(self):
        install_dir = self._make_temp_dir("install")
        user_data_dir = self._make_temp_dir("user-data")
        try:
            (install_dir / "config.json").write_text(
                json.dumps({"theme": "Light"}, ensure_ascii=False),
                encoding="utf-8",
            )
            (install_dir / "audit-log.json").write_text(
                json.dumps({"items": [{"id": "1"}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            (install_dir / "security").mkdir(parents=True, exist_ok=True)
            (install_dir / "security" / "vault_config.json").write_text(
                json.dumps({"version": 1}, ensure_ascii=False),
                encoding="utf-8",
            )
            profile_root = install_dir / "Profiles" / "profile-1"
            (profile_root / "payload" / "Data").mkdir(parents=True, exist_ok=True)
            (profile_root / "payload" / "Data" / "session.dat").write_text("payload", encoding="utf-8")
            (profile_root / "metadata.json").write_text(
                json.dumps(
                    {
                        "id": "profile-1",
                        "display_name": "Main Account",
                        "normalized_name": "mainaccount",
                        "account_id": "acc-main",
                        "created_at": "2026-05-17T10:00:00+00:00",
                        "updated_at": "2026-05-17T10:00:00+00:00",
                        "schema_version": 4,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            paths = ensure_user_data_ready(app_install_dir=install_dir, user_data_dir=user_data_dir)

            self.assertTrue(paths.config_path.exists())
            self.assertTrue(paths.audit_log_path.exists())
            self.assertTrue((paths.security_dir / "vault_config.json").exists())
            self.assertTrue((paths.profiles_dir / "profile-1" / "metadata.json").exists())
            self.assertTrue((paths.profiles_dir / "profile-1" / "payload" / "Data" / "session.dat").exists())

            meta = json.loads(paths.storage_meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["storage_schema_version"], 1)
            self.assertTrue(meta["migrated_from_legacy_root"])
            self.assertEqual(meta["legacy_root_path"], str(install_dir))

            self.assertTrue((install_dir / "config.json").exists())
            self.assertTrue((install_dir / "security" / "vault_config.json").exists())
            self.assertTrue((install_dir / "Profiles" / "profile-1" / "metadata.json").exists())
        finally:
            shutil.rmtree(install_dir, ignore_errors=True)
            shutil.rmtree(user_data_dir, ignore_errors=True)

    def test_existing_user_data_is_preserved_without_legacy_copy(self):
        install_dir = self._make_temp_dir("install")
        user_data_dir = self._make_temp_dir("user-data")
        try:
            (install_dir / "config.json").write_text(
                json.dumps({"theme": "Light"}, ensure_ascii=False),
                encoding="utf-8",
            )
            (user_data_dir / "config.json").write_text(
                json.dumps({"theme": "Dark"}, ensure_ascii=False),
                encoding="utf-8",
            )

            paths = ensure_user_data_ready(app_install_dir=install_dir, user_data_dir=user_data_dir)

            migrated_config = json.loads(paths.config_path.read_text(encoding="utf-8"))
            self.assertEqual(migrated_config["theme"], "Dark")

            meta = json.loads(paths.storage_meta_path.read_text(encoding="utf-8"))
            self.assertFalse(meta["migrated_from_legacy_root"])
        finally:
            shutil.rmtree(install_dir, ignore_errors=True)
            shutil.rmtree(user_data_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
