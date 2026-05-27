from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class UpdateReleaseInfo:
    tag: str
    version: str
    published_at: str
    release_notes: str
    release_url: str
    asset_url: str
    asset_name: str

    def to_cache_dict(self) -> Dict[str, str]:
        return {
            "tag": self.tag,
            "latest_version": self.version,
            "published_at": self.published_at,
            "release_notes": self.release_notes,
            "release_url": self.release_url,
            "asset_url": self.asset_url,
            "asset_name": self.asset_name,
        }


@dataclass(frozen=True)
class UpdateStartResult:
    ok: bool
    code: str
    message: str = ""
    should_quit: bool = False
    release_url: str = ""


@dataclass(frozen=True)
class UpdateCheckResult:
    ok: bool
    code: str
    release: UpdateReleaseInfo | None = None
    should_prompt: bool = False
    message: str = ""

