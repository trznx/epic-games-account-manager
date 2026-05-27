import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.core.account_manager import AccountSwapper


class AccountSwapperTests(unittest.TestCase):
    @staticmethod
    def _write_verified_session(saved_root: Path, account_id: str) -> None:
        (saved_root / "Config" / "WindowsEditor").mkdir(parents=True, exist_ok=True)
        (saved_root / "Config" / "WindowsEditor" / "GameUserSettings.ini").write_text(
            "[RememberMe]\nData=current-account\n",
            encoding="utf-8",
        )
        (saved_root / "Data").mkdir(parents=True, exist_ok=True)
        (saved_root / "Data" / f"{account_id}.dat").write_text("current-account", encoding="utf-8")
        (saved_root / "Data" / f"OC_{account_id}.dat").write_text("owned-content", encoding="utf-8")

    @staticmethod
    def _write_launcher_log(saved_root: Path, filename: str, content: str) -> Path:
        logs_dir = saved_root / "Logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        path = logs_dir / filename
        path.write_text(content, encoding="utf-8")
        return path

    def test_save_profile_rejects_unsupported_name_characters_before_system_checks(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"

            swapper = AccountSwapper(str(profiles_root), str(saved_root))

            success, code = swapper.save_profile("Invalid#Name")

            self.assertFalse(success)
            self.assertEqual(code, swapper.CODE_ERROR_NAME_INVALID_CHARACTERS)

    def test_save_profile_sets_last_used_at(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, account_id)
            (saved_root / "Data" / "session.dat").write_text("fresh-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            swapper.is_epic_installed = lambda: True
            swapper.is_user_logged_in = lambda: True
            swapper._get_registry_account_id = lambda: account_id

            success, code = swapper.save_profile("Main Account")

            self.assertTrue(success, code)
            profile = swapper.store.list_profiles()[0]
            self.assertIsNotNone(profile.last_used_at)

    def test_update_profile_only_allows_active_profile(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            active_account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, active_account_id)
            (saved_root / "Data" / "session.dat").write_text("fresh-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            active_profile = swapper.store.create_profile("Active", active_account_id)
            other_profile = swapper.store.create_profile("Other", "22222222222222222222222222222222")
            swapper._get_registry_account_id = lambda: active_account_id

            success, code = swapper.update_profile(other_profile.id)

            self.assertFalse(success)
            self.assertEqual(code, swapper.CODE_ERROR_SYNC_ONLY_ACTIVE)

    def test_update_profile_sets_last_used_at(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            active_account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, active_account_id)
            (saved_root / "Data" / "fresh-session.dat").write_text("fresh-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            profile = swapper.store.create_profile("Active", active_account_id)
            (swapper.store.payload_path(profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(profile.id) / "Data" / "old-session.dat").write_text("old-session", encoding="utf-8")
            swapper._get_registry_account_id = lambda: active_account_id
            swapper.has_verified_current_session = lambda: True

            success, code = swapper.update_profile(profile.id)

            self.assertTrue(success, code)
            updated_profile = swapper.store.load_profile(profile.id)
            self.assertIsNotNone(updated_profile.last_used_at)
            self.assertTrue((swapper.store.payload_path(profile.id) / "Data" / "fresh-session.dat").exists())

    def test_get_active_profile_returns_none_for_stale_logged_out_session(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            (saved_root / "Data").mkdir(parents=True, exist_ok=True)
            (saved_root / "Data" / "session.dat").write_text("stale-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            account_id = "11111111111111111111111111111111"
            profile = swapper.store.create_profile("Main", account_id)
            swapper._get_registry_account_id = lambda: account_id

            self.assertFalse(swapper.has_verified_current_session())
            self.assertIsNone(swapper.get_active_profile())
            self.assertIsNone(swapper.get_active_profile_id())

    def test_verified_session_ignores_newer_non_launcher_log(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, account_id)
            launcher_log = self._write_launcher_log(
                saved_root,
                "EpicGamesLauncher.log",
                "\n".join(
                    [
                        f"[2026.05.13-16.43.09:460][107]FAccountService::OnLoginComplete - 0 TRUE {account_id}",
                        "[2026.05.13-16.43.09:570][107]FAccountService::OnLoginChanged - LoggedIn 0",
                    ]
                ),
            )
            newer_noise_log = self._write_launcher_log(
                saved_root,
                "cef3.log",
                "[2026.05.13-16.43.20:000][999]LogWebBrowser: unrelated noise",
            )
            stale_mtime = launcher_log.stat().st_mtime
            os.utime(newer_noise_log, (stale_mtime + 60, stale_mtime + 60))

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            swapper.store.create_profile("Main", account_id)
            swapper._get_registry_account_id = lambda: account_id
            swapper.is_epic_running = lambda: True

            self.assertTrue(swapper.has_verified_current_session())
            self.assertIsNotNone(swapper.get_active_profile_id())

    def test_verified_session_reads_recent_launcher_backup_logs(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, account_id)
            backup_log = self._write_launcher_log(
                saved_root,
                "EpicGamesLauncher-backup-2026.05.13-16.43.00.log",
                "\n".join(
                    [
                        f"[2026.05.13-16.43.09:460][107]FAccountService::OnLoginComplete - 0 TRUE {account_id}",
                        "[2026.05.13-16.43.09:570][107]FAccountService::OnLoginChanged - LoggedIn 0",
                    ]
                ),
            )
            current_log = self._write_launcher_log(
                saved_root,
                "EpicGamesLauncher.log",
                "[2026.05.13-16.43.15:807][287]LogExternalChatPresentation: unrelated activity",
            )
            backup_mtime = backup_log.stat().st_mtime
            os.utime(current_log, (backup_mtime + 60, backup_mtime + 60))

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            swapper.store.create_profile("Main", account_id)
            swapper._get_registry_account_id = lambda: account_id
            swapper.is_epic_running = lambda: True

            self.assertTrue(swapper.has_verified_current_session())
            self.assertIsNotNone(swapper.get_active_profile_id())

    def test_session_bound_profiles_include_session_candidate_and_pending_switch(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            session_account_id = "11111111111111111111111111111111"
            pending_account_id = "22222222222222222222222222222222"
            self._write_verified_session(saved_root, session_account_id)

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            session_profile = swapper.store.create_profile("Session", session_account_id)
            pending_profile = swapper.store.create_profile("Pending", pending_account_id)
            swapper._get_registry_account_id = lambda: session_account_id
            swapper._last_prepared_or_switched_profile_id = pending_profile.id

            self.assertEqual(swapper.get_session_candidate_profile_id(), session_profile.id)
            self.assertTrue(swapper.is_profile_session_bound(session_profile.id))
            self.assertTrue(swapper.is_profile_session_bound(pending_profile.id))
            self.assertCountEqual(
                swapper.get_session_bound_profile_ids(),
                [session_profile.id, pending_profile.id],
            )

    def test_sync_profile_payload_skips_locked_profile(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, account_id)
            (saved_root / "Data" / "fresh-session.dat").write_text("fresh-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            profile = swapper.store.create_profile("Locked", account_id)
            swapper.store.update_profile_metadata(profile.id, is_locked=True)
            locked_profile = swapper.store.load_profile(profile.id)
            swapper._get_registry_account_id = lambda: account_id
            import shutil
            shutil.rmtree(swapper.store.payload_path(profile.id))

            success, code = swapper._sync_profile_payload(locked_profile)

            self.assertTrue(success, code)
            self.assertEqual(code, swapper.CODE_SUCCESS_SYNCED)
            self.assertFalse(swapper.store.payload_path(profile.id).exists())
            self.assertFalse(swapper.store.registry_backup_path(profile.id).exists())

    def test_is_epic_running_uses_short_lived_cache(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            call_count = {"value": 0}

            def fake_has_running_processes(_targets):
                call_count["value"] += 1
                return True

            swapper._has_running_processes = fake_has_running_processes

            self.assertTrue(swapper.is_epic_running())
            self.assertTrue(swapper.is_epic_running())
            self.assertEqual(call_count["value"], 1)

            swapper._invalidate_epic_running_cache()
            self.assertTrue(swapper.is_epic_running())
            self.assertEqual(call_count["value"], 2)

    def test_prepare_new_login_syncs_active_profile_before_cleaning(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            account_id = "11111111111111111111111111111111"
            self._write_verified_session(saved_root, account_id)
            (saved_root / "Data" / "session.dat").write_text("fresh-session", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            active_account = {"value": account_id}

            swapper.kill_epic_process = lambda: (True, swapper.CODE_SUCCESS_ALREADY_CLOSED)
            swapper.start_epic_launcher = lambda: (True, swapper.CODE_SUCCESS_PREPARED)
            swapper.is_epic_installed = lambda: True
            swapper.is_epic_running = lambda: False
            swapper._wait_for_post_shutdown_readiness = lambda: True
            swapper.has_verified_current_session = lambda: True
            swapper._get_registry_account_id = lambda: active_account["value"]
            swapper._clear_registry_account_id = lambda: (True, swapper.CODE_SUCCESS_REGISTRY_SKIPPED)

            profile = swapper.store.create_profile("Main Account", account_id)
            swapper._save_registry_to_file(profile.id)
            success, code = swapper.prepare_new_login()

            self.assertTrue(success, code)
            payload_file = swapper.store.payload_path(profile.id) / "Data" / "session.dat"
            self.assertTrue(payload_file.exists())
            self.assertEqual(payload_file.read_text(encoding="utf-8"), "fresh-session")
            self.assertFalse((saved_root / "Config" / "WindowsEditor" / "GameUserSettings.ini").exists())

            with open(swapper.store.registry_backup_path(profile.id), "r", encoding="utf-8") as handle:
                registry_data = json.load(handle)
            self.assertEqual(registry_data["account_id"], account_id)

    def test_switch_to_profile_keeps_target_game_user_settings(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            current_account_id = "11111111111111111111111111111111"
            target_account_id = "22222222222222222222222222222222"
            self._write_verified_session(saved_root, current_account_id)
            (saved_root / "Data" / "current.dat").write_text("current", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            current_profile = swapper.store.create_profile("Current", current_account_id)
            target_profile = swapper.store.create_profile("Target", target_account_id)

            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor" / "GameUserSettings.ini").write_text(
                "[RememberMe]\nData=target-account\n",
                encoding="utf-8",
            )
            (swapper.store.payload_path(target_profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Data" / f"{target_account_id}.dat").write_text("target", encoding="utf-8")
            (swapper.store.payload_path(target_profile.id) / "Data" / f"OC_{target_account_id}.dat").write_text("owned-target", encoding="utf-8")

            swapper.kill_epic_process = lambda: (True, swapper.CODE_SUCCESS_ALREADY_CLOSED)
            swapper.start_epic_launcher = lambda: (True, swapper.CODE_SUCCESS_SWITCHED)
            swapper.is_epic_running = lambda: False
            swapper._wait_for_post_shutdown_readiness = lambda: True
            swapper.has_verified_current_session = lambda: True
            swapper._restore_registry_from_file = lambda _profile_id: (True, swapper.CODE_SUCCESS_REGISTRY_SKIPPED)
            swapper._get_registry_account_id = lambda: current_account_id

            success, code = swapper.switch_to_profile(target_profile.id)

            self.assertTrue(success, code)
            saved_gus = saved_root / "Config" / "WindowsEditor" / "GameUserSettings.ini"
            self.assertEqual(saved_gus.read_text(encoding="utf-8"), "[RememberMe]\nData=target-account\n")
            self.assertTrue((saved_root / "Data" / f"{target_account_id}.dat").exists())
            self.assertTrue((swapper.store.payload_path(current_profile.id) / "Data" / "current.dat").exists())
            refreshed_target = swapper.store.load_profile(target_profile.id)
            self.assertIsNotNone(refreshed_target.last_used_at)
            self.assertIsNotNone(refreshed_target.last_switched_at)

    def test_switch_to_profile_does_not_flush_dns(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            current_account_id = "11111111111111111111111111111111"
            target_account_id = "22222222222222222222222222222222"
            self._write_verified_session(saved_root, current_account_id)

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            current_profile = swapper.store.create_profile("Current", current_account_id)
            target_profile = swapper.store.create_profile("Target", target_account_id)

            current_payload_data = swapper.store.payload_path(current_profile.id) / "Data"
            current_payload_data.mkdir(parents=True, exist_ok=True)
            (current_payload_data / "current.dat").write_text("current", encoding="utf-8")

            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor" / "GameUserSettings.ini").write_text(
                "[RememberMe]\nData=target-account\n",
                encoding="utf-8",
            )
            (swapper.store.payload_path(target_profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Data" / f"{target_account_id}.dat").write_text("target", encoding="utf-8")
            (swapper.store.payload_path(target_profile.id) / "Data" / f"OC_{target_account_id}.dat").write_text("owned-target", encoding="utf-8")

            swapper.kill_epic_process = lambda: (True, swapper.CODE_SUCCESS_ALREADY_CLOSED)
            swapper.start_epic_launcher = lambda: (True, swapper.CODE_SUCCESS_SWITCHED)
            swapper.is_epic_running = lambda: False
            swapper._wait_for_post_shutdown_readiness = lambda: True
            swapper.has_verified_current_session = lambda: True
            swapper._restore_registry_from_file = lambda _profile_id: (True, swapper.CODE_SUCCESS_REGISTRY_SKIPPED)
            swapper._get_registry_account_id = lambda: current_account_id

            with mock.patch("src.core.account_manager.subprocess.run") as run_mock:
                success, code = swapper.switch_to_profile(target_profile.id)

            self.assertTrue(success, code)
            run_mock.assert_not_called()

    def test_switch_to_profile_does_not_sync_stale_logged_out_active_profile(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            (saved_root / "Data").mkdir(parents=True, exist_ok=True)
            (saved_root / "Data" / "logged-out.dat").write_text("logged-out", encoding="utf-8")

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            current_account_id = "11111111111111111111111111111111"
            target_account_id = "22222222222222222222222222222222"
            current_profile = swapper.store.create_profile("Current", current_account_id)
            target_profile = swapper.store.create_profile("Target", target_account_id)

            current_payload_data = swapper.store.payload_path(current_profile.id) / "Data"
            current_payload_data.mkdir(parents=True, exist_ok=True)
            (current_payload_data / "kept.dat").write_text("keep-me", encoding="utf-8")

            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Config" / "WindowsEditor" / "GameUserSettings.ini").write_text(
                "[RememberMe]\nData=target-account\n",
                encoding="utf-8",
            )
            (swapper.store.payload_path(target_profile.id) / "Data").mkdir(parents=True, exist_ok=True)
            (swapper.store.payload_path(target_profile.id) / "Data" / f"{target_account_id}.dat").write_text("target", encoding="utf-8")
            (swapper.store.payload_path(target_profile.id) / "Data" / f"OC_{target_account_id}.dat").write_text("owned-target", encoding="utf-8")

            swapper.kill_epic_process = lambda: (True, swapper.CODE_SUCCESS_ALREADY_CLOSED)
            swapper.start_epic_launcher = lambda: (True, swapper.CODE_SUCCESS_SWITCHED)
            swapper.is_epic_running = lambda: False
            swapper._wait_for_post_shutdown_readiness = lambda: True
            swapper._restore_registry_from_file = lambda _profile_id: (True, swapper.CODE_SUCCESS_REGISTRY_SKIPPED)
            swapper._get_registry_account_id = lambda: current_account_id

            success, code = swapper.switch_to_profile(target_profile.id)

            self.assertTrue(success, code)
            self.assertEqual(
                (swapper.store.payload_path(current_profile.id) / "Data" / "kept.dat").read_text(encoding="utf-8"),
                "keep-me",
            )
            self.assertFalse((swapper.store.payload_path(current_profile.id) / "Data" / "logged-out.dat").exists())

    def test_active_profile_prefers_latest_owned_content_account_over_stale_registry(self):
        with tempfile.TemporaryDirectory(dir="C:\\tmp") as temp_dir:
            profiles_root = Path(temp_dir) / "Profiles"
            saved_root = Path(temp_dir) / "Saved"
            stale_account_id = "11111111111111111111111111111111"
            live_account_id = "22222222222222222222222222222222"
            self._write_verified_session(saved_root, stale_account_id)
            (saved_root / "Data" / f"OC_{live_account_id}.dat").write_text("newer-owned-content", encoding="utf-8")

            stale_file = saved_root / "Data" / f"OC_{stale_account_id}.dat"
            live_file = saved_root / "Data" / f"OC_{live_account_id}.dat"
            stale_mtime = stale_file.stat().st_mtime
            live_mtime = max(stale_mtime + 10, live_file.stat().st_mtime + 10)
            os.utime(live_file, (live_mtime, live_mtime))

            swapper = AccountSwapper(str(profiles_root), str(saved_root))
            stale_profile = swapper.store.create_profile("Stale", stale_account_id)
            live_profile = swapper.store.create_profile("Live", live_account_id)
            swapper._get_registry_account_id = lambda: stale_account_id
            swapper.is_epic_running = lambda: True
            swapper.has_verified_current_session = lambda: True

            self.assertEqual(swapper.get_current_session_account_id(), live_account_id)
            self.assertTrue(swapper.has_verified_current_session())
            self.assertEqual(swapper.get_active_profile_id(), live_profile.id)


if __name__ == "__main__":
    unittest.main()
