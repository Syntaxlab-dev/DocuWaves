"""Links between pages, when a page they lead to changes: which pages point
at one (before it is deleted), and pointing them at its new address (after it
is renamed).

A renamed page's old address keeps working through a redirect
(services/page_redirects.py), so readers are never lost. The links are still
rewritten: a text that names the old address is a little wrong everywhere it
appears, and the next rename makes it wrong twice.
"""
from collections.abc import Iterator

from app.services import (
    categories_store,
    content_files,
    content_sync,
    content_versions,
    git_content_repo,
    link_check,
    pages_store,
    projects_store,
)


def page_of(target: str) -> tuple[str, str, str] | None:
    """(project, version, page) a link names, None when it is not one to a
    page here. Without a version it means the project's default one."""
    segments = [s for s in target.split("#")[0].split("?")[0].split("/") if s]
    if not target.startswith("/p/") or len(segments) not in (4, 5) or segments[-2] != "pages":
        return None
    version = segments[2] if len(segments) == 5 else content_versions.default_version(segments[1])
    return segments[1], version, segments[-1]


def _all_pages(project: dict) -> Iterator[tuple[dict, dict]]:
    for version in content_versions.index_versions(project["slug"]):
        for category in categories_store.list_categories(project["id"], version=version):
            for page in pages_store.list_all_pages(category["id"]):
                yield category, page


def linking_to(page_ids: list[int]) -> list[dict]:
    """The pages, of any project, that link to one of these and are not one
    of them: the ones deleting them would leave with a dead link."""
    wanted = set()
    for page_id in page_ids:
        page = pages_store.get_page(page_id)
        project = projects_store.get_project(page["project_id"]) if page else None
        if page and project:
            wanted.add((project["slug"], page["version"], page["slug"]))
    found: dict[tuple, dict] = {}
    for project in projects_store.list_projects() if wanted else []:
        for _, page in _all_pages(project):
            key = (project["slug"], page["version"], page["slug"])
            if key in wanted or key in found:
                continue
            if any(page_of(target) in wanted for target in link_check.targets(page["markdown_content"])):
                found[key] = {
                    "title": page["title"],
                    "slug": page["slug"],
                    "version": page["version"],
                    "project_slug": project["slug"],
                    "published": bool(page["published"]),
                }
    return sorted(found.values(), key=lambda p: (p["project_slug"], p["title"].casefold()))


def follow_rename(project: dict, version: str, old: str, new: str, author: str) -> int:
    """Points the links of this version's pages at the page's new address, as
    one commit of its own. Returns how many pages changed.

    Nothing about those pages is news: the words stay the same, so a review
    note stays too, nobody is notified, and in a project that needs approval
    the live pages are left to the redirect instead of raising a proposal
    each."""
    slug = project["slug"]
    if old == new or pages_store.review_required(project):
        return 0

    def change(target: str) -> str | None:
        if page_of(target) != (slug, version, old):
            return None
        at = target.index(f"/pages/{old}") + len("/pages/")
        return target[:at] + new + target[at + len(old) :]

    paths: list[str] = []
    for category in categories_store.list_categories(project["id"], version=version):
        for page in pages_store.list_all_pages(category["id"]):
            text = link_check.rewrite(page["markdown_content"], change)
            if text == page["markdown_content"]:
                continue
            paths += content_files.write_page(
                slug, category["slug"], page["slug"], page["title"], text, page["sort_order"],
                bool(page["published"]), page["language"], version,
                reviewed_by=page["reviewed_by"], reviewed_at=page["reviewed_at"],
            )
    if paths:
        git_content_repo.commit_and_push(paths, f"Update links to renamed page: {new}", author)
        content_sync.full_sync()
    return len(paths)


def replace_target(page: dict, target: str, new: str) -> str | None:
    """The page's text with one link target replaced, None when the page's
    own text has no such link (it is in a snippet, or was fixed already)."""
    text = link_check.rewrite(page["markdown_content"], lambda t: new if t == target else None)
    return None if text == page["markdown_content"] else text
