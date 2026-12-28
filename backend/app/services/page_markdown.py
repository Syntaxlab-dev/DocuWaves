"""A published page as plain Markdown that stands on its own.

The file in the content repo is written to live next to its neighbours:
images are `../assets/x.png`, snippets are a comment, the title is in the
frontmatter. Somebody who fetches one page by its address (a language model, a
script, a reader pasting it elsewhere) has none of that around it, so here
the title becomes a heading, snippets and variables are filled in, and every
relative address becomes an absolute one.
"""
import posixpath
import re
from urllib.parse import quote

from app.services import content_versions, seo, snippets

# `](target` and `src="target"` / `href="target"`, up to the end of the address.
_TARGET = re.compile(r'(\]\(<?|\b(?:src|href)=")([^)\s">]+)', re.IGNORECASE)
_ABSOLUTE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.IGNORECASE)
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


def _absolute(target: str, base: str, project_slug: str, version: str, category_slug: str) -> str:
    if _ABSOLUTE.match(target):
        return target
    if target.startswith("/"):
        return base + target
    path, mark, rest = re.match(r"([^?#]*)([?#]?)(.*)", target, re.DOTALL).groups()
    if path.lower().endswith(".md"):
        # A link to a neighbour file: its page, whatever the language suffix.
        slug = posixpath.basename(path)[:-3].split(".")[0]
        default = content_versions.default_version(project_slug)
        return seo.page_url(base, "", project_slug, version or default, default, slug) + ".md" + mark + rest
    # From the page's own directory, like MarkdownView.tsx's resolveImageSrc.
    inside = posixpath.normpath(posixpath.join(version, category_slug, path))
    if inside.startswith(".."):
        return target
    return f"{base}/api/public/assets/{quote(project_slug, safe='')}/{quote(inside, safe='/%')}{mark}{rest}"


def absolute_links(markdown: str, base: str, project_slug: str, version: str, category_slug: str) -> str:
    """Code blocks are left as they are: an address in one is an example."""
    lines, fence = [], ""
    for line in markdown.split("\n"):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif marker:
            fence = marker[1]
        else:
            line = _TARGET.sub(
                lambda m: m[1] + _absolute(m[2], base, project_slug, version, category_slug), line
            )
        lines.append(line)
    return "\n".join(lines)


def render(page: dict, project_slug: str, category_slug: str, base: str, heading: str = "#") -> str:
    body = snippets.resolve(page["markdown_content"], project_slug, page["version"], page["language"])
    body = absolute_links(body, base, project_slug, page["version"], category_slug)
    return f"{heading} {page['title']}\n\n{body.strip()}\n"
