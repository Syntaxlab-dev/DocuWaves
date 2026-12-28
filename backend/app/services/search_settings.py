"""What the people who run a site know about its search: `content/_search.yml`.

    # Words that mean the same. Searching for one finds the others too.
    synonyms:
      - [Passwort, Kennwort, Password]
      - [K8s, Kubernetes]

    # The page that has to be on top for these words.
    pins:
      backup: /p/guide/pages/backups
      preise:
        - /p/shop/pages/pricing
        - /p/shop/pages/discounts

In the content repo, like the documentation it is about: it is reviewed,
versioned and backed up with it.
"""
import logging
import re
from pathlib import Path

import yaml

from app.services import content_files
from app.services.search_suggest import fold
from app.settings import settings

log = logging.getLogger("docuwaves")

FILENAME = "_search.yml"
_HEADER = "# Synonyms and pinned results of the search (services/search_settings.py).\n"
MAX_GROUPS = 1000
MAX_WORDS = 20
MAX_LENGTH = 80
MAX_PINS = 1000
MAX_PINNED_PAGES = 3
_PAGE_RE = re.compile(r"^/p/([^/\s#?]+)(?:/([^/\s#?]+))?/pages/([^/\s#?]+)$")

_cache: tuple[tuple, dict, dict] | None = None


def _path() -> Path:
    return content_files.content_root() / FILENAME


def _words(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    words = [" ".join(str(w).split()) for w in raw if isinstance(w, (str, int, float)) and not isinstance(w, bool)]
    return list(dict.fromkeys(w for w in words if w and len(w) <= MAX_LENGTH))[:MAX_WORDS]


def parse_page(address: str) -> tuple[str, str, str] | None:
    """(project, version, page) of `/p/guide/pages/backups`, or None."""
    match = _PAGE_RE.match(address.strip())
    return (match[1], match[2] or "", match[3]) if match else None


def _load() -> tuple[list[list[str]], dict[str, list[str]]]:
    global _cache
    path = _path()
    try:
        stat = path.stat()
    except OSError:
        return [], {}
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if _cache is not None and _cache[0] == key:
        return _cache[1], _cache[2]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        # Written by hand and wrong: search works without it.
        log.warning("Could not read %s; no synonyms and no pinned results", path)
        data = None
    data = data if isinstance(data, dict) else {}
    raw_groups, raw_pins = data.get("synonyms"), data.get("pins")
    groups = [_words(g) for g in (raw_groups if isinstance(raw_groups, list) else [])[:MAX_GROUPS]]
    groups = [g for g in groups if len(g) > 1]
    pins: dict[str, list[str]] = {}
    for words, pages in list((raw_pins if isinstance(raw_pins, dict) else {}).items())[:MAX_PINS]:
        targets = [p.strip() for p in (pages if isinstance(pages, list) else [pages]) if isinstance(p, str)]
        targets = [p for p in targets if parse_page(p)][:MAX_PINNED_PAGES]
        text = " ".join(str(words).split())
        if text and targets:
            pins[text] = targets
    _cache = (key, groups, pins)
    return groups, pins


def read() -> dict:
    groups, pins = _load()
    return {"synonyms": groups, "pins": [{"query": q, "pages": p} for q, p in pins.items()]}


def synonyms() -> dict[str, tuple[str, ...]]:
    """word, folded -> the others of its group."""
    result: dict[str, tuple[str, ...]] = {}
    for group in _load()[0]:
        for word in group:
            others = tuple(w for w in group if fold(w) != fold(word))
            result[fold(word)] = tuple(dict.fromkeys((*result.get(fold(word), ()), *others)))
    return result


def pinned(query: str) -> list[tuple[str, str, str]]:
    """The pages pinned for exactly these words, as (project, version, page)."""
    wanted = fold(" ".join(query.split()))
    for words, pages in _load()[1].items():
        if fold(words) == wanted:
            return [p for p in map(parse_page, pages) if p]
    return []


def write(groups: list[list[str]], pins: list[tuple[str, list[str]]]) -> str:
    """Replaces the file. ValueError names the first entry that is wrong."""
    cleaned_groups = []
    for group in groups:
        words = _words(group)
        if len(words) < 2:
            raise ValueError(f"'{', '.join(map(str, group))}': synonyms need at least two words.")
        cleaned_groups.append(words)
    cleaned_pins: dict[str, list[str]] = {}
    for query, pages in pins:
        text = " ".join(query.split())
        if not text or len(text) > MAX_LENGTH:
            raise ValueError("A pinned result needs the words it is for.")
        for page in pages:
            if parse_page(page) is None:
                raise ValueError(f"'{page}' is not the address of a page. It looks like /p/guide/pages/backups.")
        if not pages or len(pages) > MAX_PINNED_PAGES:
            raise ValueError(f"'{text}': one to {MAX_PINNED_PAGES} pages can be pinned.")
        cleaned_pins[text] = [p.strip() for p in pages]
    data: dict = {}
    if cleaned_groups:
        data["synonyms"] = cleaned_groups
    if cleaned_pins:
        data["pins"] = {q: p[0] if len(p) == 1 else p for q, p in sorted(cleaned_pins.items())}
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_HEADER + yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return str(path.relative_to(Path(settings.content_repo_path)))
