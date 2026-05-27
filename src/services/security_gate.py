from dataclasses import dataclass

from src.services.security_service import SecurityService


ACTION_LOCK_PROFILE = "lock_profile"
ACTION_UNLOCK_PROFILE = "unlock_profile"
ACTION_TOGGLE_REMEMBER_PIN = "toggle_remember_pin"
ACTION_UNLOCK_ALL_PROFILES = "unlock_all_profiles"
ACTION_VIEW_PROFILE_DETAIL = "view_profile_detail"
ACTION_TOGGLE_PROTECT_ACCOUNT_DETAIL = "toggle_protect_account_detail"
ACTION_CLEAR_AUDIT_LOG = "clear_audit_log"
ACTION_LAUNCH_LOCKED_GAME = "launch_locked_game"
ACTION_PAIR_LOCKED_GAME = "pair_locked_game"


@dataclass(frozen=True)
class SecurityDecision:
    allowed: bool
    requires_pin: bool
    reason: str = ""


class SecurityGate:
    def __init__(self, security_service: SecurityService):
        self.security_service = security_service

    def evaluate(
        self,
        action: str,
        *,
        profile_is_locked: bool = False,
        profile_is_active: bool = False,
    ) -> SecurityDecision:
        if not self.security_service.is_configured():
            return SecurityDecision(allowed=False, requires_pin=False, reason="security_not_configured")

        if action == ACTION_LOCK_PROFILE:
            if profile_is_active:
                return SecurityDecision(allowed=False, requires_pin=False, reason="active_profile_cannot_lock")
            if self.security_service.is_pin_remembered():
                return SecurityDecision(allowed=True, requires_pin=False)
            return SecurityDecision(allowed=True, requires_pin=True)

        if action == ACTION_UNLOCK_PROFILE:
            if not profile_is_locked:
                return SecurityDecision(allowed=True, requires_pin=False)
            if self.security_service.is_pin_remembered():
                return SecurityDecision(allowed=True, requires_pin=False)
            return SecurityDecision(allowed=True, requires_pin=True)

        if action in (
            ACTION_TOGGLE_REMEMBER_PIN,
            ACTION_UNLOCK_ALL_PROFILES,
            ACTION_VIEW_PROFILE_DETAIL,
            ACTION_TOGGLE_PROTECT_ACCOUNT_DETAIL,
            ACTION_CLEAR_AUDIT_LOG,
            ACTION_LAUNCH_LOCKED_GAME,
            ACTION_PAIR_LOCKED_GAME,
        ):
            if self.security_service.is_pin_remembered():
                return SecurityDecision(allowed=True, requires_pin=False)
            return SecurityDecision(allowed=True, requires_pin=True)

        return SecurityDecision(allowed=False, requires_pin=False, reason="unknown_action")
