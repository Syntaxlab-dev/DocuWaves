"""Jumping to a page by name in the admin area (the command palette).

The public search will not do for this: it knows published pages only, and an
author is looking for the draft they left yesterday at least as often. So
this looks at every page of each project's working version, drafts included,
and at its title and address rather than its text.

Matched here rather than with LIKE: SQLite folds case for ASCII only, so
"übersicht" would never find "Übersicht" there and would on PostgreSQL. A
title is short and an instance has thousands of pages, not millions.
"""

from app.services import categories_store, content_versions, db, projects_store

DEFAULT_LIMIT = 12


def _score(title: str, slug: str, words: list[str]) -> int | None:
    """Lower is better; None when a word is in neither title nor slug."""
    folded = title.casefold()
    if not all(word in folded or word in slug for word in words):
        return None
    if folded.startswith(words[0]):
        return 0
    if any(part.startswith(words[0]) for part in folded.split()):
        return 1
    return 2


def find(query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
    words = query.casefold().split()
    if not words:
        return []
    placeholder = "%s" if db.is_postgres() else "?"
    hits: list[tuple[int, str, dict]] = []
    for project in projects_store.list_projects():
        version = content_versions.writable_version(project["slug"])
        with db.get_connection() as conn:
            rows = conn.execute(
                f"SELECT id, title, slug, language, category_id, published FROM pages "
                f"WHERE project_id = {placeholder} AND version = {placeholder}",
                (project["id"], version),
            ).fetchall()
        for row in rows:
            score = _score(row[1], row[2], words)
            if score is None:
                continue
            hits.append((score, row[1].casefold(), {
                "page_id": row[0],
                "title": row[1],
                "slug": row[2],
                "language": row[3],
                "category_id": row[4],
                "published": bool(row[5]),
                "project_slug": project["slug"],
                "project_name": project["name"],
            }))
    hits.sort(key=lambda hit: hit[:2])
    found = [hit[2] for hit in hits[: max(1, min(limit, 50))]]
    for page in found:
        category = categories_store.get_category(page["category_id"])
        page["category_name"] = category["name"] if category else ""
    return found
