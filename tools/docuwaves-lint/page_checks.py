"""What is inside the pages: links, images, headings, notes, credentials.

Used by `docuwaves_lint.py --pages`. Not part of the content format -- a
page with a dead link is a perfectly valid file -- so it has levels and codes
of its own, and the conformance cases know nothing about it. It answers the
same questions as the quality report in DocuWaves where a pull request can
still act on them, and only the ones a file tree can answer: headings that
`#fragments` point at depend on how a renderer numbers them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

import yaml

LEVELS = {
    "secret": "error",
    "broken-link": "error",
    "draft-link": "warning",
    "missing-alt": "warning",
    "heading-jump": "warning",
    "todo": "warning",
}

FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
INLINE_CODE_RE = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(\s*<?([^)\s>]+)>?[^)]*\)")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+)$")
GROUP_RE = re.compile(r"^<!--\s*(/?)(details|faq|tabs)\s*-->$", re.IGNORECASE)
TODO_RE = re.compile(r"\b(?:TODO|FIXME|XXX|TBD|TBC|Lorem ipsum)\b|\btodo:")
ELSEWHERE_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.IGNORECASE)
# Addresses of a project that are not a page or a category.
PROJECT_VIEWS = {"changes", "glossary", "feed.xml", "print"}
SECRETS = {
    "AWS": r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "GitHub": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b",
    "GitLab": r"\bglpat-[A-Za-z0-9_-]{20,}",
    "API key": r"\bsk-[A-Za-z0-9_-]{32,}|\b[sr]k_live_[A-Za-z0-9]{20,}|\bAIza[A-Za-z0-9_-]{35}",
    "Slack": r"\bxox[abprs]-[A-Za-z0-9-]{20,}",
    "npm": r"\bnpm_[A-Za-z0-9]{36}\b",
    "private key": r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----(?:\\n|\s)*[A-Za-z0-9+/]{40}",
}
STAND_IN_RE = re.compile(r"example|xxxx|1234567890|abcdefgh|0000000", re.IGNORECASE)


def _body_lines(text: str) -> Iterator[tuple[int, str, bool]]:
    """(line in the file, text, is code), without the frontmatter."""
    lines = text.split("\n")
    start = 0
    if lines[0].rstrip() == "---":
        ends = [i for i in range(1, len(lines)) if lines[i].rstrip() in ("---", "...")]
        start = ends[0] + 1 if ends else 0
    fence = None
    for number, line in enumerate(lines[start:], start=start + 1):
        match = FENCE_RE.match(line)
        if fence is None and match:
            fence = match[1]
            yield number, line, True
        elif fence is not None:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                fence = None
            yield number, line, True
        else:
            yield number, line, False


class PageChecks:
    def __init__(self, root: Path, model: dict):
        self.root = root
        self.projects = {p["slug"]: p for p in model["projects"]}
        self.default_language = (model["languages"] or [""])[0]
        self.versions = {slug: self._default_version(slug) for slug in self.projects}
        # (project, version, page) -> published in any language; and the other
        # names each project's pages answer to.
        self.published: dict[tuple[str, str, str], bool] = {}
        self.aliases: dict[str, set[str]] = {slug: set(p["redirects"]) for slug, p in self.projects.items()}
        self.files: list[tuple[str, Path]] = []
        for slug, project in self.projects.items():
            for page in project["pages"]:
                key = (slug, page["version"], page["slug"])
                self.published[key] = self.published.get(key, False) or page["published"]
                path = self._file(slug, page)
                self.files.append((slug, path))
                self.aliases[slug] |= self._aliases(path)

    def _default_version(self, slug: str) -> str:
        versions = self.projects[slug]["versions"]
        if not versions:
            return ""
        try:
            data = yaml.safe_load((self.root / slug / "_versions.yml").read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            data = None
        default = str(data.get("default") or "") if isinstance(data, dict) else ""
        return default if default in versions else versions[0]

    def _file(self, project: str, page: dict) -> Path:
        directory = self.root / project / page["version"] / page["category"]
        named = directory / f"{page['slug']}.{page['language']}.md"
        return named if page["language"] and named.is_file() else directory / f"{page['slug']}.md"

    @staticmethod
    def _aliases(path: Path) -> set[str]:
        try:
            match = re.match(r"---\n(.*?)\n(?:---|\.\.\.)", path.read_text(encoding="utf-8-sig"), re.DOTALL)
            data = yaml.safe_load(match[1]) if match else None
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            return set()
        names = data.get("aliases") if isinstance(data, dict) else None
        return {str(name).strip() for name in names} if isinstance(names, list) else set()

    def run(self) -> list[dict]:
        found = []
        for project, path in self.files:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue  # reported by the format check
            for line, code, detail in self._page(project, path, text):
                found.append(
                    {
                        "level": LEVELS[code],
                        "code": code,
                        "path": path.relative_to(self.root).as_posix(),
                        "line": line,
                        "detail": detail,
                    }
                )
        return sorted(found, key=lambda d: (d["path"], d["line"], d["code"]))

    def _page(self, project: str, path: Path, text: str) -> Iterator[tuple[int, str, str]]:
        previous, titles, group = 1, 0, 0
        lines = text.split("\n")
        for number, line, is_code in _body_lines(text):
            # In samples as well: that is where keys leak.
            # A private key is only one with its first line of data.
            sample = "\n".join(lines[number - 1 : number + 1]) if "PRIVATE KEY" in line else line
            for name, pattern in SECRETS.items():
                match = re.search(pattern, sample)
                if match and not STAND_IN_RE.search(match[0]):
                    # Never the value: the output of a CI job is public.
                    yield number, "secret", name
                    break
            if is_code:
                continue
            marker = GROUP_RE.match(line.strip())
            if marker:
                group = max(0, group + (-1 if marker[1] else 1))
            heading = HEADING_RE.match(line)
            if heading and not group:
                level = len(heading[1])
                titles += level == 1
                if (level == 1 and titles > 1) or (level > 1 and level > previous + 1):
                    yield number, "heading-jump", heading[2].strip()
                previous = level
            prose = INLINE_CODE_RE.sub(lambda m: " " * len(m[0]), line)
            note = TODO_RE.search(prose)
            if note:
                yield number, "todo", prose[note.start() :][:80].strip()
            for image, words, target in LINK_RE.findall(prose):
                if image and not words.strip():
                    yield number, "missing-alt", target
                code = self._link(project, path, target)
                if code:
                    yield number, code, target

    def _link(self, project: str, path: Path, target: str) -> str:
        """The code of what is wrong with a link, "" for nothing."""
        # `{{name}}` is filled in when the page is shown.
        if "{{" in target or ELSEWHERE_RE.match(target):
            return ""
        address = unquote(re.split(r"[?#]", target, maxsplit=1)[0])
        if not address.startswith("/"):
            file = (path.parent / address).resolve()
            inside = file.is_relative_to((self.root / project).resolve())
            return "" if inside and file.is_file() else "broken-link"
        if not address.startswith("/p/"):
            return ""  # another route of the site
        slug, *rest = [s for s in address.split("/") if s][1:] or [""]
        if slug not in self.projects:
            return "broken-link"
        version = self.versions[slug]
        if rest and rest[0] not in ("c", "pages"):
            if rest[0] in PROJECT_VIEWS:
                return ""
            version, *rest = rest
            if version not in self.projects[slug]["versions"]:
                return "broken-link"
        if not rest:
            return ""
        if len(rest) < 2:
            return "broken-link"
        if rest[0] == "c":
            known = {(c["version"], c["slug"]) for c in self.projects[slug]["categories"]}
            return "" if (version, rest[1]) in known else "broken-link"
        page = rest[1].removesuffix(".md")
        if (slug, version, page) in self.published:
            return "" if self.published[(slug, version, page)] else "draft-link"
        return "" if page in self.aliases[slug] else "broken-link"


def check(root: Path, model: dict) -> list[dict]:
    return PageChecks(root, model).run()
