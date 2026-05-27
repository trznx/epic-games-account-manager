from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Optional

from src.core.app_version import APP_VERSION
from src.core.storage_paths import APP_INSTALL_DIR, USER_DATA_DIR, utc_now_iso
from src.core.update_cache import DEFAULT_UPDATE_CACHE, UPDATE_CACHE_PATH, load_update_cache, save_update_cache
from src.core.update_config import (
    UPDATE_DOWNLOAD_NAME,
    UPDATE_DOWNLOAD_TIMEOUT_SECONDS,
    UPDATE_HELPER_SCRIPT_NAME,
    UPDATE_HELPER_WAIT_SECONDS,
    UPDATE_HTTP_TIMEOUT_SECONDS,
    UPDATE_USER_AGENT,
    UPDATES_DIR,
    get_latest_release_api_url,
    get_releases_web_url,
    is_update_repo_configured,
)
from src.services.update_models import UpdateCheckResult, UpdateReleaseInfo, UpdateStartResult


class UpdateService:
    CODE_UP_TO_DATE = "UPDATE_UP_TO_DATE"
    CODE_UPDATE_AVAILABLE = "UPDATE_AVAILABLE"
    CODE_NOT_CONFIGURED = "UPDATE_NOT_CONFIGURED"
    CODE_CHECK_FAILED = "UPDATE_CHECK_FAILED"
    CODE_RELEASE_ASSET_MISSING = "UPDATE_RELEASE_ASSET_MISSING"
    CODE_APPLY_UNSUPPORTED = "UPDATE_APPLY_UNSUPPORTED"
    CODE_DOWNLOAD_FAILED = "UPDATE_DOWNLOAD_FAILED"
    CODE_UPDATE_READY = "UPDATE_READY"
    CODE_RELEASE_PAGE_OPENED = "UPDATE_RELEASE_PAGE_OPENED"

    VERSION_RE = re.compile(r"^v?(?P<version>\d+(?:\.\d+)*)$")

    def __init__(
        self,
        *,
        current_version: str = APP_VERSION,
        app_install_dir: Optional[Path] = None,
        user_data_dir: Optional[Path] = None,
        is_frozen: Optional[bool] = None,
        executable_path: Optional[Path] = None,
    ) -> None:
        self.current_version = str(current_version or APP_VERSION)
        self.app_install_dir = Path(app_install_dir) if app_install_dir else Path(APP_INSTALL_DIR)
        self.user_data_dir = Path(user_data_dir) if user_data_dir else Path(USER_DATA_DIR)
        self.is_frozen = bool(getattr(sys, "frozen", False) if is_frozen is None else is_frozen)
        self.executable_path = Path(executable_path) if executable_path else Path(sys.executable)
        self.update_dir = Path(UPDATES_DIR) if user_data_dir is None else Path(user_data_dir) / "updates"
        self.download_path = self.update_dir / UPDATE_DOWNLOAD_NAME
        self.helper_script_path = self.update_dir / UPDATE_HELPER_SCRIPT_NAME
        self._state_lock = threading.RLock()
        self._operation_lock = threading.RLock()
        self._cached_release_snapshot = load_update_cache()
        self._runtime_status = "idle"
        self._runtime_error = ""
        self._last_checked_at = ""
        self._has_validated_release_this_session = False

    def is_repo_configured(self) -> bool:
        return is_update_repo_configured()

    def can_auto_check(self) -> bool:
        return self.is_repo_configured()

    def can_update_in_place(self) -> bool:
        if not self.is_frozen:
            return False
        executable = self.executable_path
        if executable.suffix.lower() != ".exe":
            return False
        try:
            return executable.exists() and os.access(str(executable.parent), os.W_OK)
        except Exception:
            return False

    def get_public_state(self) -> Dict[str, object]:
        with self._state_lock:
            cache = dict(self._cached_release_snapshot)
            runtime_status = self._runtime_status
            runtime_error = self._runtime_error
            last_checked_at = self._last_checked_at
            has_validated_release = self._has_validated_release_this_session

        expose_release_state = has_validated_release
        latest_version = cache.get("latest_version", "") if expose_release_state else ""
        update_available = bool(latest_version and self._is_newer(latest_version, self.current_version))
        if runtime_status == "checking":
            status = "checking"
        elif runtime_status == "error":
            status = "error"
        elif not self.is_repo_configured():
            status = "not_configured"
        elif self.can_auto_check() and not has_validated_release:
            status = "checking"
        elif update_available:
            status = "update_available"
        elif latest_version:
            status = "up_to_date"
        else:
            status = "idle"
        return {
            "status": status,
            "current_version": self.current_version,
            "latest_version": latest_version,
            "published_at": cache.get("published_at", "") if expose_release_state else "",
            "release_notes": cache.get("release_notes", "") if expose_release_state else "",
            "release_url": (cache.get("release_url", "") if expose_release_state else "") or get_releases_web_url(),
            "asset_url": cache.get("asset_url", "") if expose_release_state else "",
            "asset_name": cache.get("asset_name", "") if expose_release_state else "",
            "can_update_in_place": bool(
                expose_release_state and update_available and self.can_update_in_place() and cache.get("asset_url")
            ),
            "auto_check_enabled": self.can_auto_check(),
            "last_checked_at": last_checked_at or cache.get("last_checked_at", ""),
            "dismissed_tag": cache.get("dismissed_tag", ""),
            "error_message": runtime_error,
            "tag": cache.get("tag", "") if expose_release_state else "",
        }

    def dismiss_update_offer(self, tag: str) -> Dict[str, object]:
        with self._operation_lock:
            with self._state_lock:
                cache = dict(self._cached_release_snapshot)
                cache["dismissed_tag"] = str(tag or "")
                self._cached_release_snapshot = save_update_cache(cache)
        return self.get_public_state()

    def check_for_updates(self, manual: bool = False) -> UpdateCheckResult:
        with self._operation_lock:
            if not self.is_repo_configured():
                with self._state_lock:
                    self._runtime_status = "not_configured"
                    self._runtime_error = ""
                return UpdateCheckResult(ok=not manual, code=self.CODE_NOT_CONFIGURED)

            with self._state_lock:
                self._runtime_status = "checking"
                self._runtime_error = ""
            try:
                release = self._refresh_release_state()
                if not release:
                    return UpdateCheckResult(ok=True, code=self.CODE_UP_TO_DATE)

                with self._state_lock:
                    cache = dict(self._cached_release_snapshot)
                if self._is_newer(release.version, self.current_version):
                    with self._state_lock:
                        self._runtime_status = "update_available"
                    should_prompt = (
                        (not manual)
                        and self.can_update_in_place()
                        and bool(release.asset_url)
                        and cache.get("dismissed_tag") != release.tag
                    )
                    if not release.asset_url:
                        return UpdateCheckResult(ok=True, code=self.CODE_RELEASE_ASSET_MISSING, release=release, should_prompt=False)
                    return UpdateCheckResult(ok=True, code=self.CODE_UPDATE_AVAILABLE, release=release, should_prompt=should_prompt)
                with self._state_lock:
                    self._runtime_status = "up_to_date"
                return UpdateCheckResult(ok=True, code=self.CODE_UP_TO_DATE, release=release)
            except Exception as exc:
                with self._state_lock:
                    self._runtime_status = "error"
                    self._runtime_error = str(exc)
                return UpdateCheckResult(ok=False, code=self.CODE_CHECK_FAILED, message=str(exc))

    def start_update(self) -> UpdateStartResult:
        with self._operation_lock:
            if not self.is_repo_configured():
                return UpdateStartResult(False, self.CODE_NOT_CONFIGURED)
            release_url = get_releases_web_url()
            try:
                release = self._refresh_release_state()
                release_url = str((release.release_url if release else "") or release_url)
                if not release or not self._is_newer(release.version, self.current_version):
                    return UpdateStartResult(False, self.CODE_CHECK_FAILED, release_url=release_url)
                if not self.can_update_in_place():
                    return UpdateStartResult(False, self.CODE_APPLY_UNSUPPORTED, release_url=release_url)
                asset_url = str(release.asset_url or "")
                asset_name = str(release.asset_name or "")
                if not asset_url:
                    return UpdateStartResult(False, self.CODE_RELEASE_ASSET_MISSING, release_url=release_url)
                self.update_dir.mkdir(parents=True, exist_ok=True)
                downloaded_path = self._download_release_asset(asset_url, asset_name or UPDATE_DOWNLOAD_NAME)
                self._write_helper_script(downloaded_path)
                self._launch_helper(downloaded_path)
                return UpdateStartResult(True, self.CODE_UPDATE_READY, should_quit=True, release_url=release_url)
            except Exception as exc:
                with self._state_lock:
                    self._runtime_status = "error"
                    self._runtime_error = str(exc)
                return UpdateStartResult(False, self.CODE_DOWNLOAD_FAILED, message=str(exc), release_url=release_url)

    def _fetch_latest_release(self) -> Optional[UpdateReleaseInfo]:
        api_url = get_latest_release_api_url()
        if not api_url:
            return None
        try:
            payload = self._fetch_json(api_url)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise
        if not isinstance(payload, dict):
            return None
        if payload.get("draft") or payload.get("prerelease"):
            return None
        tag = str(payload.get("tag_name") or "").strip()
        version = self._normalize_version(tag)
        if not version:
            return None
        asset = self._select_asset(payload.get("assets") or [])
        return UpdateReleaseInfo(
            tag=tag,
            version=version,
            published_at=str(payload.get("published_at") or ""),
            release_notes=str(payload.get("body") or "").strip(),
            release_url=str(payload.get("html_url") or get_releases_web_url()),
            asset_url=str((asset or {}).get("browser_download_url") or ""),
            asset_name=str((asset or {}).get("name") or ""),
        )

    def _refresh_release_state(self) -> Optional[UpdateReleaseInfo]:
        release = self._fetch_latest_release()
        with self._state_lock:
            self._last_checked_at = utc_now_iso()
        self._save_release_snapshot(release)
        with self._state_lock:
            self._has_validated_release_this_session = True
            self._runtime_error = ""
            self._runtime_status = "update_available" if release and self._is_newer(release.version, self.current_version) else "idle"
        return release

    def _save_release_snapshot(self, release: Optional[UpdateReleaseInfo]) -> Dict[str, str]:
        with self._state_lock:
            cache = dict(self._cached_release_snapshot)
            snapshot = {
                **DEFAULT_UPDATE_CACHE,
                "dismissed_tag": cache.get("dismissed_tag", ""),
                "last_checked_at": self._last_checked_at or cache.get("last_checked_at", "") or utc_now_iso(),
            }
            if release:
                snapshot.update(release.to_cache_dict())
            self._cached_release_snapshot = save_update_cache(snapshot)
            return dict(self._cached_release_snapshot)

    def _fetch_json(self, url: str) -> object:
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": UPDATE_USER_AGENT,
            },
        )
        with urllib.request.urlopen(request, timeout=UPDATE_HTTP_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))

    def _select_asset(self, assets) -> Optional[dict]:
        for asset in list(assets or []):
            name = str(asset.get("name") or "")
            if name.lower().endswith(".exe"):
                return asset
        return None

    def _normalize_version(self, value: str) -> str:
        match = self.VERSION_RE.match(str(value or "").strip())
        if not match:
            return ""
        return match.group("version")

    def _version_tuple(self, value: str):
        normalized = self._normalize_version(value)
        if not normalized:
            return ()
        return tuple(int(part) for part in normalized.split("."))

    def _is_newer(self, candidate: str, current: str) -> bool:
        left = self._version_tuple(candidate)
        right = self._version_tuple(current)
        if not left or not right:
            return False
        max_len = max(len(left), len(right))
        left += (0,) * (max_len - len(left))
        right += (0,) * (max_len - len(right))
        return left > right

    def _download_release_asset(self, url: str, asset_name: str) -> Path:
        temp_path = self.update_dir / f"{asset_name or UPDATE_DOWNLOAD_NAME}.download"
        final_path = self.update_dir / (asset_name or UPDATE_DOWNLOAD_NAME)
        request = urllib.request.Request(url, headers={"User-Agent": UPDATE_USER_AGENT})
        with urllib.request.urlopen(request, timeout=UPDATE_DOWNLOAD_TIMEOUT_SECONDS) as response:
            with open(temp_path, "wb") as handle:
                while True:
                    chunk = response.read(1024 * 128)
                    if not chunk:
                        break
                    handle.write(chunk)
        if temp_path.stat().st_size <= 0:
            raise RuntimeError("Downloaded update file is empty.")
        temp_path.replace(final_path)
        return final_path

    def _write_helper_script(self, downloaded_path: Path) -> None:
        backup_dir = self.update_dir / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{self.executable_path.stem}-{utc_now_iso().replace(':', '').replace('+00:00', 'Z')}.bak.exe"
        script = f"""param(
  [string]$TargetPath,
  [string]$SourcePath,
  [string]$BackupPath,
  [int]$ProcessId,
  [int]$WaitSeconds
)
$ErrorActionPreference = "Stop"
$deadline = (Get-Date).AddSeconds($WaitSeconds)
while ((Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $deadline)) {{
  Start-Sleep -Milliseconds 500
}}
$backupDir = Split-Path -Path $BackupPath -Parent
if (-not (Test-Path -LiteralPath $backupDir)) {{
  New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
}}
if (Test-Path -LiteralPath $TargetPath) {{
  Copy-Item -LiteralPath $TargetPath -Destination $BackupPath -Force
}}
try {{
  Copy-Item -LiteralPath $SourcePath -Destination $TargetPath -Force
}} catch {{
  if (Test-Path -LiteralPath $BackupPath) {{
    Copy-Item -LiteralPath $BackupPath -Destination $TargetPath -Force
  }}
  throw
}}
Start-Sleep -Milliseconds 500
Start-Process -FilePath $TargetPath
"""
        self.helper_script_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.helper_script_path, "w", encoding="utf-8") as handle:
            handle.write(script)
        self._prepared_download_path = downloaded_path
        self._prepared_backup_path = backup_path

    def _launch_helper(self, downloaded_path: Path) -> None:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        creationflags = 0x08000000
        subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(self.helper_script_path),
                "-TargetPath",
                str(self.executable_path),
                "-SourcePath",
                str(downloaded_path),
                "-BackupPath",
                str(self._prepared_backup_path),
                "-ProcessId",
                str(os.getpid()),
                "-WaitSeconds",
                str(UPDATE_HELPER_WAIT_SECONDS),
            ],
            startupinfo=startupinfo,
            creationflags=creationflags,
        )
