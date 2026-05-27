from pathlib import Path

from src.core.app_version import APP_VERSION
from src.core.storage_paths import USER_DATA_DIR


# Fill these with the dedicated GitHub Releases repository that will publish updates.
GITHUB_OWNER = "trznx"
GITHUB_REPO = "epic-games-account-manager"

UPDATE_USER_AGENT = f"EpicGamesSwitch/{APP_VERSION}"
UPDATE_HTTP_TIMEOUT_SECONDS = 15
UPDATE_DOWNLOAD_TIMEOUT_SECONDS = 180
UPDATE_HELPER_WAIT_SECONDS = 90

UPDATES_DIR = Path(USER_DATA_DIR) / "updates"
UPDATE_DOWNLOAD_NAME = "latest-update.exe"
UPDATE_HELPER_SCRIPT_NAME = "apply-update.ps1"
UPDATE_CACHE_NAME = "update-cache.json"


def is_update_repo_configured() -> bool:
    return bool(str(GITHUB_OWNER).strip() and str(GITHUB_REPO).strip())


def get_releases_web_url() -> str:
    if not is_update_repo_configured():
        return ""
    return f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases"


def get_latest_release_api_url() -> str:
    if not is_update_repo_configured():
        return ""
    return f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"

