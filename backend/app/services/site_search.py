"""One search as the public site runs it: everything around the full-text
index (pages_store.search) that decides what a reader gets to see.

In this order: a typo is corrected, the pinned pages go on top
(services/search_settings.py), pages that mean the same are added
(services/semantic_search.py), and a finished search is counted
(services/search_stats.py, services/search_gaps.py).
"""
from app.services import (
    content_versions,
    content_files,
    git_content_repo,
    pages_store,
    projects_store,
    search_gaps,
    search_query,
    search_settings,
    search_stats,
    search_suggest,
    semantic_search,
)

PAGE_SIZE = 20


def _keep(parsed: search_query.Query) -> set[str]:
    """Words the typo correction must not touch: the commands, what is to be
    left out, exact phrases, and words the site knows by another name."""
    vocabulary = search_suggest.vocabulary()
    keep = {"title", "titel", "tag", "schlagwort", "code"}
    for text in (*parsed.phrases, *parsed.excluded, *parsed.tags, *parsed.code):
        keep.update(text.split())
    synonyms = search_settings.synonyms()
    for needle in (*parsed.words, *parsed.titles):
        known = (vocabulary.knows(search_suggest.fold(w)) for w in search_query.spellings(needle))
        if search_suggest.fold(needle) in synonyms or any(known):
            keep.update(needle.split())
    return keep


def _pinned(query: str, language: str, project_id: int | None, version: str | None, include_private: bool,
            terms: list[str]) -> list[dict]:
    ids = []
    for project_slug, wanted_version, page_slug in search_settings.pinned(query):
        project = projects_store.get_project_by_slug(project_slug)
        # A search inside one project stays inside it.
        if project is None or (project_id is not None and project["id"] != project_id):
            continue
        if project_id is None and not wanted_version:
            wanted_version = content_versions.default_version(project_slug)
        page = pages_store.resolve_page(
            project["id"], page_slug, language, published_only=True, version=version or wanted_version
        )
        if page is not None:
            ids.append(page["id"])
    return [{**hit, "pinned": True} for hit in pages_store.pages_as_results(ids, language, terms, include_private)]


def run(
    query: str,
    language: str,
    project_id: int | None = None,
    version: str | None = None,
    include_private: bool = False,
    offset: int = 0,
    limit: int = PAGE_SIZE,
    finished: bool = False,
    count_for: tuple[str, str] | None = None,
) -> dict:
    """`finished`: a search somebody submitted, not one while typing.
    `count_for`: (project slug, client key) when it may be counted."""
    scope = {"language": language, "project_id": project_id, "version": version, "include_private": include_private}
    parsed = search_query.parse(query)
    searched, corrected = query, None

    def page_of(text: str) -> list[dict]:
        # One more than shown, to know whether there are more.
        return pages_store.search(text, limit=limit + 1, offset=offset, **scope)

    hits: list[dict] = []
    # A misspelled word matches nothing (see services/search_suggest.py).
    # When the query has one, the corrected query runs instead -- it can only
    # find more, never less -- and the answer says what was searched.
    # Further hits are asked for with the words that were searched, so there
    # is nothing left to correct.
    candidate = None if offset else search_suggest.correct(query, _keep(parsed))
    if candidate:
        hits = page_of(candidate)
        if hits:
            searched, corrected = candidate, candidate
    if corrected is None:
        hits = page_of(query)
    more = len(hits) > limit
    hits = hits[:limit]
    terms = search_query.parse(searched).highlight()

    if offset == 0:
        # Pages about the question that do not use its words (off unless
        # configured). Not for search as you type: an embedding request per
        # keystroke is a cost nobody asked for. Not with a command either:
        # `title:x` asks for exactly that.
        if finished and not parsed.filtered:
            hits = semantic_search.merge(hits, searched, language, project_id, version, include_private)
        pins = _pinned(query, language, project_id, version, include_private, terms)
        if pins:
            on_top = {hit["page_id"] for hit in pins}
            hits = pins + [hit for hit in hits if hit["page_id"] not in on_top]
    _add_dates(hits)

    if finished and offset == 0 and count_for is not None:
        (search_stats if hits else search_gaps).record(query, language, *count_for)
    return {"results": hits, "corrected": corrected, "terms": terms, "more": more}


def _add_dates(hits: list[dict]) -> None:
    """When each page last changed, to the day (public_content.public_page
    says why no more than that). One walk of the history for all of them,
    kept until the next commit."""
    changes = git_content_repo.last_change_map() if hits else {}
    for hit in hits:
        path = content_files.page_repo_path(
            hit["project_slug"], hit["category_slug"], hit["page_slug"], hit["language"], hit["version"]
        )
        hit["last_updated"] = changes.get(path, {}).get("date", "")[:10]
