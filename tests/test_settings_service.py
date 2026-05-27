import unittest
from unittest import mock

from src.services.settings_service import SettingsService


class SettingsServiceTests(unittest.TestCase):
    @mock.patch("src.services.settings_service.toggle_startup")
    @mock.patch("src.services.settings_service.check_startup", return_value=True)
    def test_refresh_startup_shortcut_updates_existing_shortcut_target(self, check_startup_mock, toggle_startup_mock):
        service = SettingsService()

        service.refresh_startup_shortcut_if_enabled()

        check_startup_mock.assert_called_once()
        toggle_startup_mock.assert_called_once_with(True, script_path=service.script_path)

    @mock.patch("src.services.settings_service.toggle_startup")
    @mock.patch("src.services.settings_service.check_startup", return_value=False)
    def test_refresh_startup_shortcut_skips_when_startup_is_disabled(self, check_startup_mock, toggle_startup_mock):
        service = SettingsService()

        service.refresh_startup_shortcut_if_enabled()

        check_startup_mock.assert_called_once()
        toggle_startup_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
