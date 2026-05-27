import shutil
import unittest
import uuid
from pathlib import Path

import src.core.update_cache as update_cache_module
import src.core.update_config as update_config_module
from src.core.update_cache import load_update_cache, save_update_cache
from src.services.update_service import UpdateService


class _StaticPayloadUpdateService(UpdateService):
    def __init__(self, payload, **kwargs):
        self._payload = payload
        super().__init__(**kwargs)

    def _fetch_json(self, url: str):
        return self._payload


class UpdateServiceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1] / ".tmp-tests" / f"update-service-{uuid.uuid4().hex}"
        self.root.mkdir(parents=True, exist_ok=False)
        self.user_data_dir = self.root / "user-data"
        self.install_dir = self.root / "install"
        self.install_dir.mkdir(parents=True, exist_ok=True)
        self.exe_path = self.install_dir / "EpicGamesSwitch.exe"
        self.exe_path.write_bytes(b"fake-exe")

        self.original_cache_path = update_cache_module.UPDATE_CACHE_PATH
        self.original_owner = update_config_module.GITHUB_OWNER
        self.original_repo = update_config_module.GITHUB_REPO

        update_cache_module.UPDATE_CACHE_PATH = self.user_data_dir / "update-cache.json"
        update_config_module.GITHUB_OWNER = "example"
        update_config_module.GITHUB_REPO = "releases"

    def tearDown(self):
        update_cache_module.UPDATE_CACHE_PATH = self.original_cache_path
        update_config_module.GITHUB_OWNER = self.original_owner
        update_config_module.GITHUB_REPO = self.original_repo
        shutil.rmtree(self.root, ignore_errors=True)

    def _payload(self, *, tag="v2.1.0", with_asset=True):
        return {
            "tag_name": tag,
            "published_at": "2026-05-17T12:00:00Z",
            "body": "Bug fixes\n- A\n- B",
            "html_url": "https://github.com/example/releases/tag/v2.1.0",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "EpicGamesSwitch.exe",
                    "browser_download_url": "https://github.com/example/releases/download/v2.1.0/EpicGamesSwitch.exe",
                }
            ] if with_asset else [],
        }

    def test_check_for_updates_marks_available_and_cache_is_written(self):
        service = _StaticPayloadUpdateService(
            self._payload(),
            current_version="2.0.0",
            app_install_dir=self.install_dir,
            user_data_dir=self.user_data_dir,
            is_frozen=True,
            executable_path=self.exe_path,
        )

        result = service.check_for_updates(manual=False)

        self.assertTrue(result.ok)
        self.assertEqual(result.code, service.CODE_UPDATE_AVAILABLE)
        self.assertTrue(result.should_prompt)
        cache = load_update_cache()
        self.assertEqual(cache["tag"], "v2.1.0")
        self.assertEqual(cache["latest_version"], "2.1.0")
        self.assertTrue(cache["asset_url"].endswith(".exe"))

    def test_dismissed_tag_suppresses_auto_prompt(self):
        save_update_cache({
            "dismissed_tag": "v2.1.0",
        })
        service = _StaticPayloadUpdateService(
            self._payload(),
            current_version="2.0.0",
            app_install_dir=self.install_dir,
            user_data_dir=self.user_data_dir,
            is_frozen=True,
            executable_path=self.exe_path,
        )

        result = service.check_for_updates(manual=False)

        self.assertTrue(result.ok)
        self.assertEqual(result.code, service.CODE_UPDATE_AVAILABLE)
        self.assertFalse(result.should_prompt)

    def test_missing_exe_asset_does_not_offer_in_place_update(self):
        service = _StaticPayloadUpdateService(
            self._payload(with_asset=False),
            current_version="2.0.0",
            app_install_dir=self.install_dir,
            user_data_dir=self.user_data_dir,
            is_frozen=True,
            executable_path=self.exe_path,
        )

        result = service.check_for_updates(manual=False)

        self.assertTrue(result.ok)
        self.assertEqual(result.code, service.CODE_RELEASE_ASSET_MISSING)
        self.assertFalse(result.should_prompt)

    def test_start_update_requires_frozen_exe_install(self):
        save_update_cache({
            "tag": "v2.1.0",
            "latest_version": "2.1.0",
            "release_url": "https://github.com/example/releases/tag/v2.1.0",
            "asset_url": "https://github.com/example/releases/download/v2.1.0/EpicGamesSwitch.exe",
            "asset_name": "EpicGamesSwitch.exe",
        })
        service = _StaticPayloadUpdateService(
            self._payload(),
            current_version="2.0.0",
            app_install_dir=self.install_dir,
            user_data_dir=self.user_data_dir,
            is_frozen=False,
            executable_path=self.exe_path,
        )

        result = service.start_update()

        self.assertFalse(result.ok)
        self.assertEqual(result.code, service.CODE_APPLY_UNSUPPORTED)


if __name__ == "__main__":
    unittest.main()
