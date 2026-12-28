"""Deleted pages, and bringing one back.

There is no bin where they lie: a deleted page is a commit that took its
files away, and the commit before it still has them. This lists those
commits and writes the files again. So nothing expires, nothing takes up
room twice, and a page deleted through a pull request can be brought back
like one deleted with the button.

It comes back as a DRAFT. It was taken away for a reason, and whoever brings
it back should see it before the readers do.
"""
import frontmatter
import yaml

from app.services import (
    categories_store,
    content_files,
    content_sync,
    content_versions,
    git_content_repo,
    page_moves,
    pages_store,
    projects_store,
    site_languages,
    site_redirects,
)

_COMMITS = 1000
MAX_LISTED = 100


class RestoreError(ValueError):
    """`str()` is a code the admin area has a sentence for."""


def _place(path: str) -> tuple[str, str, str, str, str] | None:
    """(project, version, category, slug, language) of a page file's path in
    the repository, None when it is not one."""
    parts = path.split("/")
    if parts[0] != "content" or not parts[-1].endswith(".md") or any(p.startswith("_") for p in parts):
        return None
    if len(parts) == 4:
        version = ""
    elif len(parts) == 5:
        version = parts[2]
    else:
        return None
    if parts[-2] == "assets":
        return None
    slug, language = site_languages.parse_page_filename(parts[-1][: -len(".md")])
    return parts[1], version, parts[-2], slug, language


def _entries() -> dict[tuple, dict]:
    """(commit, project, version, category, page) -> what was deleted there,
    for pages that are not back and could be."""
    found: dict[tuple, dict] = {}
    projects: dict[str, dict | None] = {}
    seen: set[tuple] = set()
    moved = site_redirects.read()
    for file in git_content_repo.deleted_files("content", _COMMITS):
        place = _place(file["path"])
        if place is None:
            continue
        project_slug, version, category, slug, language = place
        page = (project_slug, version, slug)
        key = (file["sha"], project_slug, version, category, slug)
        if key not in found:
            if page in seen:
                continue  # deleted before as well: the newest one counts
            seen.add(page)
            if project_slug not in projects:
                projects[project_slug] = projects_store.get_project_by_slug(project_slug)
            project = projects[project_slug]
            if project is None or version != content_versions.writable_version(project_slug):
                continue
            if pages_store.slug_taken(project["id"], version, slug):
                continue
            # Moved to another project (services/page_moves.py), which git
            # does not recognise in a very short page.
            if any(address in moved for address in page_moves.addresses(project_slug, version, slug)):
                continue
            found[key] = {
                "sha": file["sha"],
                "date": file["date"],
                "author": file["author"],
                "project_slug": project_slug,
                "project_name": project["name"],
                "category_slug": category,
                "slug": slug,
                "files": {},
                "_parent": file["parent"],
            }
        found[key]["files"][language] = file["path"]
    return found


def listing() -> list[dict]:
    out = []
    for entry in list(_entries().values())[:MAX_LISTED]:
        default = site_languages.default_language()
        path = entry["files"].get(default) or next(iter(entry["files"].values()))
        text = git_content_repo.blob_text(entry["_parent"], path)
        if text is None:
            continue
        try:
            title = content_files.parse_page_document(text)["title"]
        except yaml.YAMLError:
            title = ""
        out.append(
            {
                **{k: v for k, v in entry.items() if k not in ("files", "_parent")},
                "title": title or entry["slug"],
                "languages": sorted(entry["files"]),
            }
        )
    return out


def restore(sha: str, project_slug: str, slug: str, author: str) -> dict:
    """Writes the page's files again, in every language that went with it."""
    entry = next(
        (e for e in _entries().values() if (e["sha"], e["project_slug"], e["slug"]) == (sha, project_slug, slug)), None
    )
    project = projects_store.get_project_by_slug(project_slug)
    if entry is None or project is None:
        raise RestoreError("not_found")
    version = content_versions.writable_version(project_slug)
    content_versions.ensure_editable(project_slug, version)
    category = categories_store.get_category_by_slug(project["id"], entry["category_slug"], version=version)
    if category is None:
        # Its category went too. Into the first one rather than nowhere: it
        # is a draft, and moving it is one click.
        category = next(iter(categories_store.list_categories(project["id"], version=version)), None)
    if category is None:
        raise RestoreError("no_category")
    paths: list[str] = []
    title = slug
    for language, path in sorted(entry["files"].items()):
        text = git_content_repo.blob_text(entry["_parent"], path)
        if text is None:
            continue
        document = content_files.parse_page_document(text)
        title = document["title"] or slug
        extra = content_files.extra_from(frontmatter.loads(text).metadata)
        paths += content_files.write_page(
            project_slug, category["slug"], slug, title, document["markdown_content"],
            document["order"], False, language, version, review={"review_changed_by": author},
            extra=extra,
        )
    if not paths:
        raise RestoreError("not_found")
    git_content_repo.commit_and_push(paths, f"Restore page: {title}", author)
    content_sync.full_sync()
    return {"project_slug": project_slug, "category_id": category["id"], "slug": slug, "language": min(entry["files"])}
