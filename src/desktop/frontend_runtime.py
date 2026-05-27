import re
from pathlib import Path


_IMPORT_RE = re.compile(r'@import\s+url\(["\'](?P<path>[^"\']+)["\']\)\s*;?')
_SCRIPT_RE = re.compile(r'<script\s+src="(?P<path>[^"]+)"\s*></script>')
_STYLESHEET_RE = re.compile(r'<link\s+rel="stylesheet"\s+href="styles\.css"\s*/?>')


def build_frontend_runtime_html(source_dir: Path) -> str:
    styles_source = source_dir / "styles.css"
    styles_runtime = _flatten_stylesheet(styles_source, source_dir)
    index_source = (source_dir / "index.html").read_text(encoding="utf-8")

    runtime_html = _STYLESHEET_RE.sub(
        f"<style>\n{styles_runtime}\n</style>",
        index_source,
        count=1,
    )
    runtime_html = _SCRIPT_RE.sub(
        lambda match: _inline_script_tag(source_dir / match.group("path")),
        runtime_html,
    )
    return runtime_html


def _flatten_stylesheet(stylesheet_path: Path, source_root: Path, visited: set[Path] | None = None) -> str:
    visited = visited or set()
    resolved_path = stylesheet_path.resolve()
    if resolved_path in visited:
        return ""

    visited.add(resolved_path)
    content = stylesheet_path.read_text(encoding="utf-8")

    def replace_import(match: re.Match[str]) -> str:
        relative_target = match.group("path")
        target_path = (stylesheet_path.parent / relative_target).resolve()
        if not target_path.exists():
            return match.group(0)

        try:
            label = target_path.relative_to(source_root).as_posix()
        except ValueError:
            label = target_path.name

        inlined = _flatten_stylesheet(target_path, source_root, visited)
        if not inlined:
            return ""

        return f"/* Begin {label} */\n{inlined}\n/* End {label} */"

    return _IMPORT_RE.sub(replace_import, content)
def _inline_script_tag(script_path: Path) -> str:
    content = script_path.read_text(encoding="utf-8")
    return f"<script>\n{content}\n</script>"
