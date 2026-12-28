"""Copying a page, and taking one to another project.

Within a project a page moves by being saved in another category
(pages_store.update_page). To another project more has to come along: the
images it uses lie in the project's own folder, its address changes, and
every link to it with that.
"""
import re

from app.services import (
    categories_store,
    content_assets,
    content_files,
    content_sync,
    content_versions,
    git_content_repo,
    link_check,
    page_links,
    page_notes,
    pages_store,
    preview_links_store,
    projects_store,
    scheduled_publish,
    site_languages,
    site_redirects,
)

_COPY = {"de": "{title} (Kopie)"}
# What a copy does not take along: these addresses belong to the original.
_OWN_TO_THE_PAGE = ("aliases",)
_ASSET = re.compile(r"^(?:\.\./)+assets/([^/#?]+)(.*)$")


class MoveError(ValueError):
    """`str()` is a code the admin area has a sentence for."""


def _variants(page: dict) -> list[dict]:
    languages = pages_store.page_languages(page["project_id"], page["slug"], page["version"])
    found = (pages_store.get_page_by_slug(page["project_id"], page["slug"], code, page["version"]) for code in languages)
    return [variant for variant in found if variant is not None]


def _extra(project: dict, category: dict, variant: dict) -> dict:
    path = content_files.page_path(
        project["slug"], category["slug"], variant["slug"], variant["language"], variant["version"]
    )
    return content_files.read_extra(path)


def duplicate(page_id: int, author: str) -> dict | None:
    """The page once more, right after itself in the same category, with
    every language and as a draft."""
    page = pages_store.get_page(page_id)
    if page is None:
        return None
    project = projects_store.get_project(page["project_id"])
    category = categories_store.get_category(page["category_id"])
    content_versions.ensure_editable(project["slug"], page["version"])

    def title(variant: dict) -> str:
        return _COPY.get(variant["language"], "{title} (copy)").replace("{title}", variant["title"])

    slug = content_files.unique_slug(
        content_files.make_slug(title(page)), pages_store.slug_taken, project["id"], page["version"]
    )
    paths: list[str] = []
    for variant in _variants(page):
        extra = {k: v for k, v in _extra(project, category, variant).items() if k not in _OWN_TO_THE_PAGE}
        paths += content_files.write_page(
            project["slug"], category["slug"], slug, title(variant), variant["markdown_content"],
            page["sort_order"], False, variant["language"], page["version"],
            review={"review_changed_by": author}, extra=extra,
        )
    git_content_repo.commit_and_push(paths, f"Duplicate page: {page['title']}", author)
    content_sync.full_sync()
    return pages_store.get_page_by_slug(project["id"], slug, page["language"], page["version"])


def _take_assets(markdown: str, source: tuple[str, str], target: tuple[str, str], taken: dict[str, str]) -> tuple[str, list[str]]:
    """The text with its images copied into the target project. They stay
    where they were as well: another page may show the same one."""
    paths: list[str] = []

    def change(link: str) -> str | None:
        match = _ASSET.match(link)
        if not match:
            return None
        name, rest = match.groups()
        if name not in taken:
            file = content_assets.assets_dir(*source) / name
            if not file.is_file():
                return None
            data = file.read_bytes()
            there = content_assets.assets_dir(*target) / name
            if there.is_file() and there.read_bytes() == data:
                taken[name] = name
            else:
                taken[name] = content_assets.unique_filename(target[0], name, target[1])
                paths.append(content_assets.write_asset(target[0], taken[name], data, target[1]))
        return content_assets.markdown_path(taken[name]) + rest

    return link_check.rewrite(markdown, change), paths


def addresses(project_slug: str, version: str, slug: str) -> list[str]:
    """Every address a reader may have for the page: with and without the
    language, and with and without the version it is in by default."""
    places = [f"/p/{project_slug}/pages/{slug}"] if version == content_versions.default_version(project_slug) else []
    if version:
        places.append(f"/p/{project_slug}/{version}/pages/{slug}")
    return places + [f"/{code}{place}" for place in places for code in site_languages.languages()]


def move_to_project(page_id: int, category_id: int, author: str) -> dict:
    page = pages_store.get_page(page_id)
    category = categories_store.get_category(category_id)
    source = projects_store.get_project(page["project_id"])
    target = projects_store.get_project(category["project_id"])
    if source["id"] == target["id"]:
        raise MoveError("same_project")
    old_category = categories_store.get_category(page["category_id"])
    content_versions.ensure_editable(source["slug"], page["version"])
    content_versions.ensure_editable(target["slug"], category["version"])
    variants = _variants(page)
    if any(pages_store.pending_version(source, old_category, variant) for variant in variants):
        # Somebody's proposal would be left behind, or approved in a project
        # whose reviewers never saw it.
        raise MoveError("pending_changes")

    slug = content_files.unique_slug(page["slug"], pages_store.slug_taken, target["id"], category["version"])
    draft = pages_store.review_required(target)
    old = (source["slug"], page["version"], page["slug"])
    prefix = f"/p/{target['slug']}"
    if category["version"] and category["version"] != content_versions.default_version(target["slug"]):
        prefix += f"/{category['version']}"
    new_address = f"{prefix}/pages/{slug}"

    def follow(link: str) -> str | None:
        if page_links.page_of(link) != old:
            return None
        return new_address + (link[link.index("#"):] if "#" in link else "")

    links_updated = 0
    # Copied, deleted, relinked and redirected as ONE commit: no reader ever
    # sees the page twice or not at all, and taking it back is one revert.
    with git_content_repo.batch(f"Move page to {target['name']}: {page['title']}", author), content_sync.deferred():
        paths: list[str] = []
        taken: dict[str, str] = {}
        for variant in variants:
            extra = _extra(source, old_category, variant)
            text, copied = _take_assets(
                variant["markdown_content"], (source["slug"], page["version"]), (target["slug"], category["version"]), taken
            )
            paths += copied
            paths += content_files.write_page(
                target["slug"], category["slug"], slug, variant["title"], link_check.rewrite(text, follow),
                pages_store.next_order(category["id"]), bool(variant["published"]) and not draft,
                variant["language"], category["version"],
                reviewed_by=variant["reviewed_by"], reviewed_at=variant["reviewed_at"],
                review={"review_changed_by": author}, extra=extra,
            )
        paths += content_files.delete_page(source["slug"], old_category["slug"], page["slug"], page["version"])
        for project in projects_store.list_projects():
            if pages_store.review_required(project):
                continue  # their live pages change through an approval; the redirect covers them
            version = content_versions.writable_version(project["slug"])
            for other_category in categories_store.list_categories(project["id"], version=version):
                for other in pages_store.list_all_pages(other_category["id"]):
                    if (project["slug"], version, other["slug"]) == old:
                        continue
                    text = link_check.rewrite(other["markdown_content"], follow)
                    if text == other["markdown_content"]:
                        continue
                    links_updated += 1
                    paths += content_files.write_page(
                        project["slug"], other_category["slug"], other["slug"], other["title"], text,
                        other["sort_order"], bool(other["published"]), other["language"], version,
                        reviewed_by=other["reviewed_by"], reviewed_at=other["reviewed_at"],
                    )
        if any(variant["published"] for variant in variants):
            redirects = dict(site_redirects.read())
            for address in addresses(source["slug"], page["version"], page["slug"]):
                language = address.split("/p/")[0]
                redirects[address] = language + new_address
            for address in addresses(target["slug"], category["version"], slug):
                redirects.pop(address, None)  # moved back: it answers here itself again
            paths.append(site_redirects.write(list(redirects.items())))
        # Both name the page by project and slug, and neither is worth
        # guessing about: a preview link was sent for another place.
        preview_links_store.revoke_for_page(source["slug"], page["slug"], page["version"])
        page_notes.move(
            (source["slug"], page["slug"], page["version"]), (target["slug"], slug, category["version"])
        )
        scheduled_publish.forget_page(source["slug"], page["slug"], page["version"])
        git_content_repo.commit_and_push(paths, f"Move page: {page['title']}", author)
        content_sync.full_sync()
    return {
        "project_slug": target["slug"],
        "category_id": category["id"],
        "slug": slug,
        "language": page["language"],
        "draft": draft,
        "links_updated": links_updated,
    }
