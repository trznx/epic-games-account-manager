from pathlib import Path
from typing import Iterable, Set


EPIC_SAVED_TRANSIENT_TOP_LEVEL_NAMES = ("logs",)
EPIC_SAVED_TRANSIENT_TOP_LEVEL_PREFIXES = ("webcache",)


def is_epic_saved_transient_top_level_name(name: str) -> bool:
    normalized = str(name or "").strip().lower()
    if not normalized:
        return False
    if normalized in EPIC_SAVED_TRANSIENT_TOP_LEVEL_NAMES:
        return True
    return any(normalized.startswith(prefix) for prefix in EPIC_SAVED_TRANSIENT_TOP_LEVEL_PREFIXES)


def filter_epic_saved_transient_names(names: Iterable[str]) -> Set[str]:
    return {name for name in names if is_epic_saved_transient_top_level_name(name)}


def should_skip_epic_saved_relative_path(relative_path: Path) -> bool:
    parts = Path(relative_path).parts
    if not parts:
        return False
    return is_epic_saved_transient_top_level_name(parts[0])
