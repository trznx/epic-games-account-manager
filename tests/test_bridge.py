import unittest

from src.desktop.bridge import WebviewBridge


class _FakeAccountService:
    def _response(self, ok, code, data=None, **kwargs):
        return {
            "ok": ok,
            "code": code,
            "message": "Something went wrong.",
            "state": {"app": {"active_profile_id": None}},
        }

    def get_app_state(self):
        return {"app": {"active_profile_id": None}}

    def update_settings(self, patch):
        return {
            "ok": True,
            "code": "SETTINGS_UPDATED",
            "message": "Settings saved.",
            "state": {"app": {"active_profile_id": None}, "settings": patch},
        }

    def switch_profile(self, profile_id):
        return {
            "ok": True,
            "code": "PROFILE_SWITCHED",
            "message": "Switched.",
            "state": {"app": {"active_profile_id": profile_id}},
        }


class _FakeSystemService:
    pass


class WebviewBridgeTests(unittest.TestCase):
    def test_run_emits_finish_when_callback_raises(self):
        bridge = WebviewBridge(_FakeAccountService(), _FakeSystemService())
        emitted = []
        bridge.emit = lambda event_type, payload=None: emitted.append((event_type, payload))

        def explode():
            raise RuntimeError("boom")

        result = bridge._run("explode", explode)

        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "UNKNOWN_ERROR")
        self.assertEqual([event for event, _ in emitted], ["operation:start", "operation:finish"])
        self.assertEqual(emitted[-1][1]["name"], "explode")
        self.assertFalse(emitted[0][1]["silent"])
        self.assertFalse(emitted[-1][1]["silent"])
        self.assertFalse(emitted[-1][1]["ok"])

    def test_update_settings_emits_silent_true(self):
        bridge = WebviewBridge(_FakeAccountService(), _FakeSystemService())
        emitted = []
        bridge.emit = lambda event_type, payload=None: emitted.append((event_type, payload))

        result = bridge.update_settings({"theme": "Dark"})

        self.assertTrue(result["ok"])
        self.assertEqual([event for event, _ in emitted], ["operation:start", "operation:finish"])
        self.assertTrue(emitted[0][1]["silent"])
        self.assertTrue(emitted[-1][1]["silent"])
        self.assertEqual(emitted[-1][1]["name"], "update_settings")

    def test_switch_profile_emits_silent_false(self):
        bridge = WebviewBridge(_FakeAccountService(), _FakeSystemService())
        emitted = []
        bridge.emit = lambda event_type, payload=None: emitted.append((event_type, payload))

        result = bridge.switch_profile("prof_1")

        self.assertTrue(result["ok"])
        self.assertEqual([event for event, _ in emitted], ["operation:start", "operation:finish"])
        self.assertFalse(emitted[0][1]["silent"])
        self.assertFalse(emitted[-1][1]["silent"])
        self.assertEqual(emitted[-1][1]["name"], "switch_profile")


if __name__ == "__main__":
    unittest.main()
