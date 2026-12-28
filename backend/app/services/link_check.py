"""Links inside the documentation that no longer go anywhere.

WHAT IS CHECKED: everything this instance can answer for itself and
answer definitively -- links to a project, a category or a page here, a
`#fragment` on a page here, and a relative image or media path. Those either
resolve against the content repo or they do not, the answer is instant, and
it is never a false alarm.

WHAT IS DELIBERATELY NOT CHECKED: external URLs. Fetching them would mean
this server making requests to arbitrary addresses on someone else's say-so
-- a request-forgery surface pointed at whatever is reachable from inside
the network it runs in -- and the answers would be unreliable anyway, since
a great many sites answer a datacentre IP with 403 while serving a browser
perfectly. A checker that cries wolf gets switched off, and then the real
breakages go unseen too. External links belong in a job that runs outside
the instance, from an address that looks like a reader: external_links()
is the list to feed it.

WHAT COMES WITH A FINDING: the line it is on, and the address that was
probably meant, when there is one close enough to offer.
"""
import difflib
import re
from collections.abc import Callable, Iterator
from urllib.parse import unquote

from app.services import categories_store, content_assets, content_versions, pages_store, projects_store, snippets
from app.services.anchors import heading_ids
from app.services.text_checks import lines

# `[text](target)` and `![alt](target)`. Titles (`(url "title")`) are
# tolerated by stopping the target at the first whitespace.
_LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?[^)]*\)")
_INLINE_CODE_RE = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")

# A link to a marked passage (frontend lib/textAnchor.ts). When the words are
# gone it still opens the page, so it is never a broken link.
PASSAGE = "text="

_SKIPPED_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:", "ftp://", "//")


def _matches(line: str) -> Iterator[re.Match]:
    # Blanked rather than removed, so a match's position is one in `line`.
    return _LINK_RE.finditer(_INLINE_CODE_RE.sub(lambda m: "`" * len(m[0]), line))


def located(markdown: str) -> list[tuple[int, str]]:
    """(line, target) of every link outside code. A URL inside a ``` block or
    in `backticks` is a sample, not a link, and reporting it broken would be
    noise."""
    return [(number, m[1]) for number, line, is_code in lines(markdown) if not is_code for m in _matches(line)]


def targets(markdown: str) -> list[str]:
    return [target for _, target in located(markdown)]


def rewrite(markdown: str, change: Callable[[str], str | None]) -> str:
    """The text with every link target `change` answers for replaced by its
    answer; None leaves a link alone. Nothing but the target is touched."""
    out = []
    for _, line, is_code in lines(markdown):
        if not is_code:
            for match in reversed(list(_matches(line))):
                new = change(match[1])
                if new is not None and new != match[1]:
                    line = line[: match.start(1)] + new + line[match.end(1) :]
        out.append(line)
    return "\n".join(out)


def external_links(markdown: str) -> list[tuple[int, str]]:
    return [(number, t) for number, t in located(markdown) if t.lower().startswith(("http://", "https://"))]


def _close(wanted: str, known) -> str:
    found = difflib.get_close_matches(wanted, list(known), n=1, cutoff=0.75)
    return found[0] if found else ""


def problem(reason: str, suggestion: str = "", kind: str = "missing") -> dict:
    """`kind`: "missing", "draft" (there, but not published) or "moved" (the
    old address still leads there, through a redirect)."""
    return {"reason": reason, "suggestion": suggestion, "kind": kind}


class Checker:
    """Answers for many links of one run, looking up each page's headings
    and each version's addresses once."""

    def __init__(self) -> None:
        self._headings: dict[tuple, set[str]] = {}
        self._slugs: dict[tuple, list[str]] = {}

    def headings(self, project_slug: str, page: dict) -> set[str]:
        key = (project_slug, page["version"], page["slug"], page["language"])
        if key not in self._headings:
            body = snippets.resolve(page["markdown_content"], project_slug, page["version"], page["language"])
            self._headings[key] = heading_ids(body)
        return self._headings[key]

    def _published_slugs(self, project_id: int, version: str) -> list[str]:
        key = (project_id, version)
        if key not in self._slugs:
            self._slugs[key] = [
                page["slug"]
                for category in categories_store.list_categories(project_id, version=version)
                for page in pages_store.list_pages(category["id"], published_only=True)
            ]
        return self._slugs[key]

    def _internal(self, target: str, language: str) -> dict | None:
        """None = fine. `target` starts with `/p/`."""
        path, _, fragment = target.partition("#")
        path = path.split("?")[0]
        segments = [unquote(s) for s in path.split("/") if s][1:]  # drop the leading "p"
        if not segments:
            return problem("links to /p/ with no project")

        project = projects_store.get_project_by_slug(segments[0])
        if project is None:
            near = _close(segments[0], [p["slug"] for p in projects_store.list_projects()])
            return problem(
                f"no project '{segments[0]}'", target.replace(f"/p/{segments[0]}", f"/p/{near}", 1) if near else ""
            )
        slug = project["slug"]
        rest = segments[1:]

        # An optional version sits where `c` and `pages` do -- the same
        # disambiguation the router and seo.parse_route make. Without one,
        # the address shows the project's default version.
        version = content_versions.default_version(slug)
        prefix = f"/p/{slug}"
        if rest and rest[0] not in ("c", "pages"):
            version = rest[0]
            prefix += f"/{version}"
            rest = rest[1:]
            if version not in content_versions.version_ids(slug) + [content_versions.CURRENT_ID]:
                if version in ("changes", "glossary", "feed.xml", "print"):
                    return None
                return problem(f"no version '{version}' in '{slug}'")

        if not rest:
            return None  # the project's landing page

        if rest[0] == "c":
            if len(rest) < 2:
                return problem("links to /c/ with no category")
            if categories_store.get_category_by_slug(project["id"], rest[1], version=version) is None:
                known = [c["slug"] for c in categories_store.list_categories(project["id"], version=version)]
                near = _close(rest[1], known)
                return problem(f"no category '{rest[1]}' in '{slug}'", f"{prefix}/c/{near}" if near else "")
            return None

        if rest[0] != "pages":
            return problem(f"'{target}' is not a reading URL")
        if len(rest) < 2:
            return problem("links to /pages/ with no page")
        # The page as Markdown (`.md`) is an address of its own.
        page_slug = rest[1].removesuffix(".md")
        page = pages_store.resolve_page(project["id"], page_slug, language, published_only=True, version=version)
        if page is None:
            return self._missing_page(project, page_slug, version, prefix, fragment)
        fragment = unquote(fragment)
        if fragment and not fragment.startswith(PASSAGE) and fragment not in self.headings(slug, page):
            near = _close(fragment, self.headings(slug, page))
            return problem(
                f"no section '#{fragment}' on '{page_slug}'", f"{prefix}/pages/{page_slug}#{near}" if near else ""
            )
        return None

    def _missing_page(self, project: dict, slug: str, version: str, prefix: str, fragment: str) -> dict:
        reason = f"no published page '{slug}' in '{project['slug']}'"
        tail = f"#{fragment}" if fragment else ""
        if pages_store.resolve_page(project["id"], slug, None, version=version) is not None:
            return problem(f"'{slug}' is a draft: readers cannot open it", kind="draft")
        published = self._published_slugs(project["id"], version)
        moved = pages_store.moved_to(project, slug, version)
        if moved in published:
            return problem(f"'{slug}' is now called '{moved}'", f"{prefix}/pages/{moved}{tail}", "moved")
        near = _close(slug, published)
        return problem(reason, f"{prefix}/pages/{near}{tail}" if near else "")

    def check(self, target: str, project: dict, category: dict, page: dict) -> dict | None:
        """None when the link goes somewhere, or is not ours to judge."""
        if target.lower().startswith(_SKIPPED_SCHEMES):
            return None  # external, see this module's docstring

        if target.startswith("#"):
            fragment = unquote(target[1:])
            own = self.headings(project["slug"], page)
            if not fragment or fragment.startswith(PASSAGE) or fragment in own:
                return None
            near = _close(fragment, own)
            return problem(f"no section '{target}' on this page", f"#{near}" if near else "")

        if target.startswith("/p/"):
            return self._internal(target, page["language"])

        if target.startswith("/"):
            return None  # some other route on this site; not ours to judge

        # Anything left is a relative path, which in a page means an asset. It is
        # resolved from the page's own directory, exactly as the renderer does.
        version = page["version"]
        relative = f"{version + '/' if version else ''}{category['slug']}/{target}"
        if content_assets.resolve_asset(project["slug"], relative) is None:
            folder, _, name = target.rpartition("/")
            near = _close(name, [a["filename"] for a in content_assets.list_assets(project["slug"], version)])
            right = f"{folder}/{near}" if near and folder.endswith("assets") else ""
            return problem(f"no file at '{target}'", right)
        return None

    def page(self, project: dict, category: dict, page: dict) -> list[dict]:
        """Every link of one page that does not resolve, with its line. Line 0:
        it comes from a snippet or a variable, not from the page's own text."""
        own = located(page["markdown_content"])
        written = {target for _, target in own}
        # As readers get it: a link can come from a snippet, and a broken
        # one in there is broken on every page that includes it.
        body = snippets.resolve(page["markdown_content"], project["slug"], page["version"], page["language"])
        read = set(targets(body))
        found = [(line, target) for line, target in own if target in read]
        found += [(0, target) for target in targets(body) if target not in written]
        return [
            {"line": line, "target": target, **result}
            for line, target in found
            if (result := self.check(target, project, category, page))
        ]


def broken_links(project_slug: str = "") -> list[dict]:
    """Every link in every published page that does not resolve.

    Drafts are skipped: a page still being written is allowed to point at
    the page that will exist by the time it is published, and reporting
    those as breakages would train an author to ignore the list.
    """
    findings: list[dict] = []
    checker = Checker()
    projects = [projects_store.get_project_by_slug(project_slug)] if project_slug else projects_store.list_projects()
    for project in [p for p in projects if p]:
        for version in content_versions.index_versions(project["slug"]):
            for category in categories_store.list_categories(project["id"], version=version):
                for page in pages_store.list_pages(category["id"], published_only=True):
                    findings += [
                        {
                            "project_slug": project["slug"],
                            "page_slug": page["slug"],
                            "page_title": page["title"],
                            "version": version,
                            **finding,
                        }
                        for finding in checker.page(project, category, page)
                    ]
    return findings
