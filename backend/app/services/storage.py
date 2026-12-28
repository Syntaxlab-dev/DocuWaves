"""What takes up the space: per project, the biggest files, the history.

"The disk is filling" is answered by a file manager nobody has inside a
container. This walks the content repository once and says where the bytes
are, so the answer to it is a 200 MB video in one project and not a guess.

Sizes only and paths inside the content folder: nothing from outside it is
looked at.
"""
import shutil
from pathlib import Path

from app.services import content_files, db, projects_store
from app.settings import settings

BIGGEST = 10
_TEXT_SUFFIXES = {".md", ".yml", ".yaml"}


def _size(directory: Path) -> int:
    total = 0
    for file in directory.rglob("*"):
        try:
            if file.is_file() and not file.is_symlink():
                total += file.stat().st_size
        except OSError:  # gone between the listing and the look
            continue
    return total


def _database_bytes() -> int:
    if db.is_postgres():
        with db.get_connection() as conn:
            return int(conn.execute("SELECT pg_database_size(current_database())").fetchone()[0])
    # With its write-ahead log, which can be larger than the file itself.
    return sum(p.stat().st_size for s in ("", "-wal", "-shm") if (p := Path(settings.sqlite_path + s)).is_file())


def disk() -> tuple[int, int]:
    """(free, total) where the content is kept."""
    root = Path(settings.content_repo_path)
    usage = shutil.disk_usage(root if root.exists() else root.parent)
    return usage.free, usage.total


def overview() -> dict:
    root = content_files.content_root()
    names = {p["slug"]: p["name"] for p in projects_store.list_projects()}
    projects: dict[str, dict] = {}
    files: list[tuple[int, str]] = []
    if root.is_dir():
        for file in root.rglob("*"):
            if not file.is_file() or file.is_symlink():
                continue
            relative = file.relative_to(root)
            size = file.stat().st_size
            top = relative.parts[0] if len(relative.parts) > 1 else ""
            # Templates, the site's images and settings belong to no project.
            slug = top if top in names else ""
            entry = projects.setdefault(
                slug, {"slug": slug, "name": names.get(slug, ""), "text_bytes": 0, "file_bytes": 0, "files": 0}
            )
            entry["files"] += 1
            entry["text_bytes" if file.suffix.lower() in _TEXT_SUFFIXES else "file_bytes"] += size
            if file.suffix.lower() not in _TEXT_SUFFIXES:
                files.append((size, relative.as_posix()))
    files.sort(key=lambda f: (-f[0], f[1]))
    return {
        "projects": sorted(projects.values(), key=lambda p: -(p["text_bytes"] + p["file_bytes"])),
        "biggest": [{"path": path, "bytes": size} for size, path in files[:BIGGEST]],
        "history_bytes": _size(Path(settings.content_repo_path) / ".git"),
        "database_bytes": _database_bytes(),
    }
