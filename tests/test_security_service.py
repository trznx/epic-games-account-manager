import json
import shutil
import unittest
import uuid
from datetime import timedelta
from pathlib import Path

from src.services.security_service import PinCooldownError, SecurityActionCooldownError, SecurityService


class SecurityServiceTests(unittest.TestCase):
    def _temp_root(self) -> Path:
        root = Path(__file__).resolve().parents[1] / ".tmp-tests" / "security-service"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _make_temp_dir(self) -> Path:
        temp_dir = self._temp_root() / f"security-{uuid.uuid4().hex}"
        temp_dir.mkdir(parents=True, exist_ok=False)
        return temp_dir

    def test_setup_pin_and_reset_with_recovery_key(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))

            recovery_key = service.setup_pin("1234")

            self.assertTrue(service.is_configured())
            self.assertTrue(service.verify_pin("1234"))
            self.assertFalse(service.verify_pin("9999"))

            original_master_key = service.resolve_master_key(pin="1234", allow_session=False)
            service._save_security_state(
                {
                    **service._load_security_state(),
                    "pin_operation_cooldown_until": "2000-01-01T00:00:00+00:00",
                }
            )
            new_recovery_key = service.reset_pin_with_recovery(recovery_key, "654321")
            self.assertEqual(original_master_key, service.resolve_master_key(pin="654321", allow_session=False))
            self.assertIsNone(new_recovery_key)
            self.assertEqual(original_master_key, service.resolve_master_key(recovery_key=recovery_key, allow_session=False))
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_disable_then_reenable_can_create_fresh_recovery_key_without_existing_key(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            recovery_key = service.setup_pin("1234")
            master_key = service.resolve_master_key(pin="1234", allow_session=False)

            service.disable_security(master_key)

            self.assertFalse(service.is_configured())
            self.assertTrue(service.get_status()["has_recovery_key"])

            with self.assertRaises(SecurityActionCooldownError):
                service.setup_pin("654321")

            service._save_security_state(
                {
                    **service._load_security_state(),
                    "pin_operation_cooldown_until": "2000-01-01T00:00:00+00:00",
                }
            )
            returned_recovery_key = service.setup_pin("654321")

            self.assertTrue(returned_recovery_key)
            self.assertNotEqual(recovery_key, returned_recovery_key)
            self.assertTrue(service.is_configured())
            self.assertNotEqual(master_key, service.resolve_master_key(pin="654321", allow_session=False))
            self.assertEqual(
                service.resolve_master_key(pin="654321", allow_session=False),
                service.resolve_master_key(recovery_key=returned_recovery_key, allow_session=False),
            )
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_pin_operation_cooldown_blocks_change_and_reenable_but_not_remove(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            recovery_key = service.setup_pin("1234")
            master_key = service.resolve_master_key(pin="1234", allow_session=False)

            with self.assertRaises(SecurityActionCooldownError):
                service.change_pin("1234", "654321")

            service.disable_security(master_key)
            self.assertFalse(service.is_configured())

            with self.assertRaises(SecurityActionCooldownError):
                service.setup_pin("654321", recovery_key)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_rotate_recovery_key_invalidates_old_key_and_has_cooldown(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            recovery_key = service.setup_pin("1234")
            service._save_security_state(
                {
                    **service._load_security_state(),
                    "pin_operation_cooldown_until": "2000-01-01T00:00:00+00:00",
                }
            )

            new_recovery_key = service.rotate_recovery_key("1234")

            self.assertNotEqual(recovery_key, new_recovery_key)
            with self.assertRaises(Exception):
                service.resolve_master_key(recovery_key=recovery_key, allow_session=False)
            self.assertEqual(
                service.resolve_master_key(pin="1234", allow_session=False),
                service.resolve_master_key(recovery_key=new_recovery_key, allow_session=False),
            )
            with self.assertRaises(SecurityActionCooldownError):
                service.rotate_recovery_key("1234")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_clear_pin_lockout_with_recovery_resets_attempt_counter(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            recovery_key = service.setup_pin("1234")

            with self.assertRaises(ValueError):
                service.resolve_master_key(pin="9999", allow_session=False)
            with self.assertRaises(ValueError):
                service.resolve_master_key(pin="9999", allow_session=False)
            with self.assertRaises(PinCooldownError):
                service.resolve_master_key(pin="9999", allow_session=False)

            status = service.get_status()
            self.assertGreater(status["pin_lockout_remaining_seconds"], 0)
            self.assertTrue(status["pin_entry_disabled"])
            service.clear_pin_lockout_with_recovery(recovery_key)
            status = service.get_status()
            self.assertEqual(status["failed_pin_attempts"], 0)
            self.assertEqual(status["pin_lockout_remaining_seconds"], 0)
            self.assertFalse(status["pin_entry_disabled"])
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_remembered_pin_session_stays_in_memory_only(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            service.setup_pin("1234")

            service.set_pin_remembered(True, "1234", "session")
            self.assertTrue(service.is_pin_remembered())
            self.assertEqual(
                service.resolve_master_key(allow_session=True),
                service.resolve_master_key(pin="1234", allow_session=False),
            )

            service.set_pin_remembered(False, "1234")
            self.assertFalse(service.is_pin_remembered())
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_remembered_pin_session_expires_after_selected_duration(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            service.setup_pin("1234")

            service.set_pin_remembered(True, "1234", "15m")
            status = service.get_status()
            self.assertTrue(status["is_pin_remembered"])
            self.assertEqual(status["pin_remember_duration_key"], "15m")
            self.assertTrue(status["pin_remember_has_expiration"])
            self.assertGreater(status["pin_remember_remaining_seconds"], 0)

            service._remembered_until = service._utc_now() - timedelta(seconds=1)

            self.assertFalse(service.is_pin_remembered())
            expired_status = service.get_status()
            self.assertFalse(expired_status["is_pin_remembered"])
            self.assertEqual(expired_status["pin_remember_remaining_seconds"], 0)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_remembered_pin_rejects_invalid_duration(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            service.setup_pin("1234")

            with self.assertRaises(ValueError):
                service.set_pin_remembered(True, "1234", "forever")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_pin_lockout_escalates_and_success_resets_counter(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            service.setup_pin("1234")

            with self.assertRaises(ValueError):
                service.resolve_master_key(pin="9999", allow_session=False)
            with self.assertRaises(ValueError):
                service.resolve_master_key(pin="9999", allow_session=False)
            with self.assertRaises(PinCooldownError) as third_error:
                service.resolve_master_key(pin="9999", allow_session=False)
            self.assertGreaterEqual(third_error.exception.remaining_seconds, 59)

            status = service.get_status()
            self.assertEqual(status["failed_pin_attempts"], 3)
            self.assertGreater(status["pin_lockout_remaining_seconds"], 0)
            self.assertTrue(status["pin_entry_disabled"])

            attempts_path = Path(temp_dir) / "pin_attempts.json"
            payload = json.loads(attempts_path.read_text(encoding="utf-8"))
            payload["locked_until"] = "2000-01-01T00:00:00+00:00"
            attempts_path.write_text(json.dumps(payload), encoding="utf-8")

            with self.assertRaises(PinCooldownError) as fourth_error:
                service.resolve_master_key(pin="9999", allow_session=False)
            self.assertGreaterEqual(fourth_error.exception.remaining_seconds, 5 * 60 - 1)

            payload = json.loads(attempts_path.read_text(encoding="utf-8"))
            payload["locked_until"] = "2000-01-01T00:00:00+00:00"
            attempts_path.write_text(json.dumps(payload), encoding="utf-8")

            service.resolve_master_key(pin="1234", allow_session=False)
            status = service.get_status()
            self.assertEqual(status["failed_pin_attempts"], 0)
            self.assertEqual(status["pin_lockout_remaining_seconds"], 0)
            self.assertFalse(status["pin_entry_disabled"])
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_pin_lockout_caps_at_180_minutes_from_eighth_failure(self):
        temp_dir = self._make_temp_dir()
        try:
            config_path = Path(temp_dir) / "vault_config.json"
            service = SecurityService(str(config_path))
            service.setup_pin("1234")

            attempts_path = Path(temp_dir) / "pin_attempts.json"
            for expected_attempt in range(1, 9):
                try:
                    service.resolve_master_key(pin="9999", allow_session=False)
                except PinCooldownError as exc:
                    if expected_attempt < 3:
                        self.fail("Cooldown started too early.")
                    if expected_attempt == 8:
                        self.assertGreaterEqual(exc.remaining_seconds, 180 * 60 - 1)
                except ValueError:
                    if expected_attempt >= 3:
                        self.fail("Cooldown did not start when expected.")

                payload = json.loads(attempts_path.read_text(encoding="utf-8"))
                if payload.get("locked_until"):
                    payload["locked_until"] = "2000-01-01T00:00:00+00:00"
                    attempts_path.write_text(json.dumps(payload), encoding="utf-8")

            with self.assertRaises(PinCooldownError) as next_exc:
                service.resolve_master_key(pin="9999", allow_session=False)
            self.assertGreaterEqual(next_exc.exception.remaining_seconds, 180 * 60 - 1)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
