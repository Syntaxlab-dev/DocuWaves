"""What could be better about a project's content, and one number for it.

A report on the version being edited: older versions are frozen, and a list
of things nobody can change is not a report. Published pages only, with one
exception -- credentials, which are a leak in a draft as well, since the
file is already in the repository.

THE SCORE counts pages, not findings, so that one very bad page cannot sink
a project of two hundred good ones: every page starts whole, an error takes
it off completely, each kind of warning takes a quarter of it. Hints cost
nothing: a page no other page links to may be exactly right.
"""
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from app.services import (
    categories_store,
    content_assets,
    content_files,
    content_versions,
    db,
    git_content_repo,
    link_check,
    page_links,
    pages_store,
    projects_store,
    site_languages,
    text_checks,
    writing_rules,
)

ERROR, WARNING, HINT = "error", "warning", "hint"
CHECKS = {
    "secret": ERROR,
    "broken_link": ERROR,
    "draft_link": WARNING,
    "missing_alt": WARNING,
    "heading_jump": WARNING,
    "todo": WARNING,
    "expired": WARNING,
    "duplicate_title": WARNING,
    "duplicate_text": WARNING,
    "long_page": WARNING,
    "thin_page": WARNING,
    "hard_to_read": WARNING,
    "wording": WARNING,
    "missing_translation": WARNING,
    "outdated_translation": WARNING,
    "large_image": WARNING,
    "moved_link": HINT,
    "orphan": HINT,
    "unused_image": HINT,
}
LONG_WORDS = 3000
THIN_WORDS = 15
LARGE_IMAGE_BYTES = 1024 * 1024
# Below this the Flesch scale says "very difficult": academic prose.
_HARD_EASE = 20
_PHOTO_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif"}
# A translation is behind when the original changed at least this much later:
# both saved in one sitting is one state of the text.
_TRANSLATION_GRACE = timedelta(days=1)
HISTORY_DAYS = 365

_cache: dict[str, tuple[tuple, dict]] = {}


def report(project: dict) -> dict:
    """The findings by check, the score, the external links. Worked out once
    a day and per state of the content repository: everything read here is in
    it, and only an expiry date needs to know what day it is."""
    version = content_versions.writable_version(project["slug"])
    key = (project["id"], version, git_content_repo.head_sha(), datetime.now(timezone.utc).date())
    cached = _cache.get(project["slug"])
    if cached is None or cached[0] != key or not key[2]:
        cached = (key, _report(project, version))
        _cache[project["slug"]] = cached
    return cached[1]


def _report(project: dict, version: str) -> dict:
    slug = project["slug"]
    categories = {c["id"]: c for c in categories_store.list_categories(project["id"], version=version)}
    everything = [p for c in categories for p in pages_store.list_all_pages(c)]
    pages = [p for p in everything if p["published"]]
    findings: dict[str, list[dict]] = {code: [] for code in CHECKS}

    def add(code: str, page: dict | None, line: int = 0, detail: str = "", suggestion: str = "") -> None:
        findings[code].append(
            {
                "page_id": page["id"] if page else None,
                "slug": page["slug"] if page else "",
                "title": page["title"] if page else "",
                "language": page["language"] if page else "",
                "category_id": page["category_id"] if page else None,
                "line": line,
                "detail": detail,
                "suggestion": suggestion,
            }
        )

    today = datetime.now(timezone.utc).date().isoformat()
    checker = link_check.Checker()
    rules = writing_rules.read()
    external: dict[str, list[dict]] = defaultdict(list)
    for page in everything:
        for line, detail in text_checks.secrets(page["markdown_content"]):
            add("secret", page, line, detail)
    for page in pages:
        text = page["markdown_content"]
        for broken in checker.page(project, categories[page["category_id"]], page):
            code = {"draft": "draft_link", "moved": "moved_link"}.get(broken["kind"], "broken_link")
            add(code, page, broken["line"], broken["target"], broken["suggestion"])
        for line, detail in text_checks.missing_alt(text):
            add("missing_alt", page, line, detail)
        for line, detail in text_checks.heading_jumps(text):
            add("heading_jump", page, line, detail)
        for line, detail in text_checks.todos(text):
            add("todo", page, line, detail)
        if page["meta"].get("expires", "9999") < today:
            add("expired", page, detail=page["meta"]["expires"])
        for line, word, better in text_checks.unwanted_words(text, rules):
            add("wording", page, line, word, better)
        words = text_checks.word_count(text)
        if words > LONG_WORDS:
            add("long_page", page, detail=str(words))
        # A page can be a table, a picture or an example: short in words and
        # still complete.
        elif words < THIN_WORDS and not re.search(r"^\s*(\||```|~~~|!\[|<!--)", text, re.MULTILINE):
            add("thin_page", page, detail=str(words))
        ease = text_checks.reading_ease(text, page["language"] or site_languages.default_language())
        if ease is not None and ease[0] < _HARD_EASE:
            add("hard_to_read", page, detail=str(ease[1]))
        for line, target in link_check.external_links(text):
            external[target].append({"slug": page["slug"], "title": page["title"], "line": line})

    _duplicates(pages, add)
    if site_languages.is_multilingual():
        _translations(project, categories, pages, add)
    _orphans(slug, version, pages, add)
    _images(slug, version, add)

    checks = [{"code": c, "severity": s, "findings": findings[c]} for c, s in CHECKS.items() if findings[c]]
    return {
        "project_slug": slug,
        "version": version,
        "pages": len(pages),
        "score": _score(checks, len(pages)),
        "errors": sum(len(c["findings"]) for c in checks if c["severity"] == ERROR),
        "warnings": sum(len(c["findings"]) for c in checks if c["severity"] == WARNING),
        "checks": checks,
        "external_links": [{"url": url, "pages": where} for url, where in sorted(external.items())],
    }


def _duplicates(pages: list[dict], add) -> None:
    titles: dict[tuple, list[dict]] = defaultdict(list)
    texts: dict[tuple, dict[int, dict]] = defaultdict(dict)
    for page in pages:
        titles[(page["language"], page["title"].strip().casefold())].append(page)
        for paragraph in text_checks.paragraphs(page["markdown_content"]):
            texts[(page["language"], paragraph)].setdefault(page["id"], page)
    for same in titles.values():
        # Named in full, or the reader of the report cannot tell which two.
        for page in same if len(same) > 1 else []:
            others = [p["slug"] for p in same if p is not page]
            add("duplicate_title", page, detail=", ".join(others[:3]))
    reported = set()
    for (_, paragraph), where in texts.items():
        if len(where) < 2:
            continue
        first, *rest = where.values()
        for page in rest:
            if (first["id"], page["id"]) not in reported:
                reported.add((first["id"], page["id"]))
                add("duplicate_text", page, detail=f"{first['title']}: {paragraph[:80]}…")


def _translations(project: dict, categories: dict[int, dict], pages: list[dict], add) -> None:
    by_slug: dict[str, dict[str, dict]] = defaultdict(dict)
    for page in pages:
        by_slug[page["slug"]][page["language"]] = page
    # A language nobody has started in this project is a decision, not a gap.
    used = [lang for lang in site_languages.languages() if any(lang in v for v in by_slug.values())]
    changes = git_content_repo.last_change_map()

    def changed(page: dict) -> datetime | None:
        path = content_files.page_repo_path(
            project["slug"], categories[page["category_id"]]["slug"], page["slug"], page["language"], page["version"]
        )
        date = changes.get(path, {}).get("date")
        return datetime.fromisoformat(date) if date else None

    default = site_languages.default_language()
    for variants in by_slug.values():
        shown = variants.get(default) or next(iter(variants.values()))
        missing = [lang for lang in used if lang not in variants]
        if missing:
            add("missing_translation", shown, detail=", ".join(missing))
        source = changed(variants[default]) if default in variants else None
        for language, page in variants.items():
            own = changed(page) if source and language != default else None
            if own and source - own >= _TRANSLATION_GRACE:
                add("outdated_translation", page, detail=str((source - own).days))


def _orphans(slug: str, version: str, pages: list[dict], add) -> None:
    linked = {
        found[2]
        for page in pages
        for target in link_check.targets(page["markdown_content"])
        if (found := page_links.page_of(target)) and found[:2] == (slug, version) and found[2] != page["slug"]
    }
    seen = set()
    for page in pages:
        if page["slug"] not in linked and page["slug"] not in seen and len(pages) > 1:
            seen.add(page["slug"])
            add("orphan", page)


def _images(slug: str, version: str, add) -> None:
    assets = content_assets.list_assets(slug, version)
    if not assets:
        return
    # Everything that can name an image: pages, drafts, waiting proposals,
    # snippets, the covers in the YAML files -- of every version, because an
    # unversioned folder's images can be used from more than one.
    root: Path = content_versions.project_dir(slug)
    texts = []
    for path in root.rglob("*"):
        if path.suffix.lower() in (".md", ".yml", ".yaml") and path.is_file():
            try:
                texts.append(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
    text = "\n".join(texts)
    for asset in assets:
        name = asset["filename"]
        size = f"{asset['size'] / (1024 * 1024):.1f} MB" if asset["size"] >= 100 * 1024 else f"{asset['size'] // 1024 + 1} KB"
        if name not in text and quote(name) not in text:
            add("unused_image", None, detail=f"{name} ({size})")
        elif asset["size"] > LARGE_IMAGE_BYTES and Path(name).suffix.lower() in _PHOTO_TYPES:
            add("large_image", None, detail=f"{name} ({size})")


def _score(checks: list[dict], pages: int) -> int:
    if not pages:
        return 100
    lost: dict[int, float] = defaultdict(float)
    beside = 0.0  # findings about no page: the images
    for check in checks:
        weight = {ERROR: 1.0, WARNING: 0.25}.get(check["severity"], 0.0)
        beside += weight * sum(1 for f in check["findings"] if f["page_id"] is None)
        for page_id in {f["page_id"] for f in check["findings"]} - {None}:
            lost[page_id] = min(1.0, lost[page_id] + weight)
    # Rounded down: 100 is for a project with nothing left to do.
    return max(0, int(100 * (1 - (sum(lost.values()) + beside) / pages)))


# ---- Day by day ----


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def record(result: dict) -> None:
    """Today's score, the last one of the day winning."""
    p = _placeholder()
    today = datetime.now(timezone.utc).date()
    with db.get_connection() as conn:
        conn.execute(
            f"INSERT INTO quality_history (project_slug, day, score, errors, warnings) VALUES ({p},{p},{p},{p},{p}) "
            "ON CONFLICT (project_slug, day) DO UPDATE SET "
            "score = excluded.score, errors = excluded.errors, warnings = excluded.warnings",
            (result["project_slug"], today.isoformat(), result["score"], result["errors"], result["warnings"]),
        )
        conn.execute(
            f"DELETE FROM quality_history WHERE day < {p}", ((today - timedelta(days=HISTORY_DAYS)).isoformat(),)
        )


def record_all() -> None:
    for project in projects_store.list_projects():
        record(report(project))


def history(project_slug: str) -> list[dict]:
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT day, score, errors, warnings FROM quality_history WHERE project_slug = {_placeholder()} ORDER BY day",
            (project_slug,),
        ).fetchall()
    return [{"day": r[0], "score": r[1], "errors": r[2], "warnings": r[3]} for r in rows]


def rename_project(old: str, new: str) -> None:
    if old == new:
        return
    p = _placeholder()
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM quality_history WHERE project_slug = {p}", (new,))
        conn.execute(f"UPDATE quality_history SET project_slug = {p} WHERE project_slug = {p}", (new, old))


def forget_project(slug: str) -> None:
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM quality_history WHERE project_slug = {_placeholder()}", (slug,))
    _cache.pop(slug, None)
