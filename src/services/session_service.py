from typing import Tuple

from src.core.account_manager import AccountSwapper


class SessionPreparationService:
    def __init__(self, swapper: AccountSwapper):
        self.swapper = swapper

    def prepare_new_login(self) -> Tuple[bool, str]:
        return self.swapper.prepare_new_login()

    def sync_active_profile(self) -> Tuple[bool, str]:
        return self.swapper.sync_active_profile()
