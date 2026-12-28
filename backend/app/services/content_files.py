"""Reads and writes the actual Markdown/YAML files under the content repo's
`content/` directory -- pure file I/O, no git and no database. See
docs/the-content-repository/the-file-layout.md for the on-disk
convention this implements (also documented inline below, since that's the
single source of truth a community contributor would read this file to
understand):

    content/<project-slug>/_project.yml
    content/<project-slug>/<category-slug>/_category.yml
    content/<project-slug>/<category-slug>/<page-slug>.md
    content/<project-slug>/<category-slug>/<page-slug>.<lang>.md

...or, once the project has frozen a documentation version, with one extra
directory level between the project and its categories:

    content/<project-slug>/_versions.yml
    content/<project-slug>/current/<category-slug>/<page-slug>.<lang>.md
    content/<project-slug>/v2.0/<category-slug>/<page-slug>.<lang>.md

(content/_site.yml and content/_site/ are the instance's own branding, owned
by site_branding.py -- underscore-prefixed names are skipped by every
enumeration here, see _RESERVED_PREFIX.)

`_project.yml` / `_category.yml` are plain YAML: name, icon, (color/
description for projects only), an optional cover `image:`, order. A page's
`.md` file is YAML
frontmatter (title, order, published, and the optional review note
`reviewed_by`/`reviewed_at`) followed by its Markdown body,
parsed/written with python-frontmatter so the format is the same one most
static-site generators already use -- a contributor who's touched Jekyll,
Hugo or MkDocs will recognize it immediately.

Multi-language content changes only two things here, both governed by
site_languages.py (which owns `languages:` in _site.yml):
- a page file may carry a language code before its `.md` extension, and the
  SLUG is the part in front of it, so `installation.de.md` and
  `installation.en.md` are one page in two languages, not two pages;
- `name`/`description` in a `_project.yml`/`_category.yml` may be a mapping
  of language code to string instead of a plain string. Every reader here
  returns BOTH the resolved default-language text and that raw mapping
  (`name` + `name_i18n`), so callers that serve one language index the
  mapping and callers that serve the file back to an editor still see what
  the file actually says.
An instance with no `languages:` configured hits neither: no suffix is
recognized, every field is a plain string, and every function below behaves
exactly as it did before any of this existed.

Versions are the same kind of addition, one level up: every function below
takes a `version`, and content_versions.content_dir() resolves it to the
project directory itself for a project with no `_versions.yml` -- so an
unversioned project reads and writes exactly the paths it always did, with
`version=""` flowing through untouched. The default is "" on purpose:
nothing has to pass a version for the unversioned case to keep working.

Every write function returns the list of paths it touched, *relative to the
content repo root* (not the `content/` subdirectory), exactly the form
git_content_repo.commit_and_push() expects for staging.
"""

import logging
import re
from datetime import date, datetime
import shutil
from pathlib import Path

import frontmatter
import yaml
from slugify import slugify

from app.services import content_versions, site_languages
from app.settings import settings

log = logging.getLogger("docuwaves")

# Defined in site_languages.py rather than here: that module has to build the
# path to content/_site.yml itself (it sits BELOW this one -- see its layering
# note), and one spelling of the directory name is better than two.
_CONTENT_DIRNAME = site_languages.CONTENT_DIRNAME

# A leading underscore marks a directory as DocuWaves' own, not a
# project/category: content/_site/ holds the instance's branding images (see
# site_branding.py). Enumerating skips those names, so `_site` can never turn
# into a phantom project on the homepage -- not even if someone drops a
# _project.yml into it -- and the namespace stays free for whatever the next
# instance-level folder turns out to be.
_RESERVED_PREFIX = "_"


def content_root() -> Path:
    return Path(settings.content_repo_path) / _CONTENT_DIRNAME


def project_content_dir(project_slug: str, version: str = "") -> Path:
    """Where this project's categories and assets/ live for `version` -- the
    project directory itself while the project is unversioned. Every path
    below is built from this one function, so the optional version level is
    resolved in exactly one place (content_versions.content_dir())."""
    return content_versions.content_dir(project_slug, version)


def is_reserved(name: str) -> bool:
    return name.startswith(_RESERVED_PREFIX)


def _rel(path: Path) -> str:
    return str(path.relative_to(Path(settings.content_repo_path)))


def repo_relative(path: Path) -> str:
    """The form git_content_repo.commit_and_push() stages."""
    return _rel(path)


def make_slug(name: str) -> str:
    return slugify(name) or "item"


def unique_slug(base: str, taken_fn, *args, exclude_id: int | None = None) -> str:
    """A slug derived from `base` that nothing else is using: `base`, then
    `base-2`, `base-3`, ... until taken_fn says it's free.

    Lives here, next to make_slug(), rather than in the admin router,
    because it is not the admin router's rule: the MCP endpoint creates
    pages and categories too (routers/mcp.py), and a page created by an
    assistant has to get the same slug -- and therefore the same URL -- a
    page created through the editor would. Two implementations of "what is
    this page's address" is exactly the kind of thing that agrees right up
    until the first collision.

    `args` are whatever comes BEFORE the slug in taken_fn's signature (a
    project id, or nothing); the row to ignore goes after it.

    The rename paths used to pass the excluded id as a positional arg, which
    put it where the slug belongs and pushed the slug into exclude_id --
    every rename then asked "is any row's slug equal to this numeric id?",
    which is never true, so uniqueness was silently not enforced. Renaming a
    project onto an existing one got a slug that was already in use, and the
    write that followed overwrote the other project's _project.yml.
    Keyword-only, so the two positions can't be confused again."""
    slug = make_slug(base)
    candidate = slug
    n = 2
    while taken_fn(*args, candidate, exclude_id):
        candidate = f"{slug}-{n}"
        n += 1
    return candidate


# ---- Projects ----


def list_project_slugs() -> list[str]:
    root = content_root()
    if not root.exists():
        return []
    return sorted(
        p.name for p in root.iterdir() if p.is_dir() and not is_reserved(p.name) and (p / "_project.yml").exists()
    )


def _localized_field(data: dict, key: str, fallback: str = "") -> tuple[str, dict[str, str]]:
    """A `name:`/`description:` that may be a plain string or a per-language
    mapping, as (default-language text, mapping). See site_languages."""
    text, mapping = site_languages.split_localized(data.get(key))
    return (text or fallback), mapping


def _load_mapping(path: Path) -> dict:
    """A `_project.yml`/`_category.yml` as a mapping. A file that is not
    valid YAML, or holds something other than a mapping, reads as an empty
    one: every field takes its default (spec/content-format.md, section 3)
    and the problem goes to the log, rather than one hand-edited file taking
    the project, or a whole reindex, down."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        log.warning("Ignoring unreadable %s: %s", _rel(path), str(exc).splitlines()[0] if str(exc) else exc)
        return {}
    if data is None:
        return {}
    if not isinstance(data, dict):
        log.warning("Ignoring %s: expected a YAML mapping.", _rel(path))
        return {}
    return data


def _int_field(data: dict, key: str) -> int:
    """An integer field (`order`), or 0 for anything that is not one -- a
    quoted "3", a 2.5, a `true` -- instead of the ValueError that used to
    stop a reindex. Spec section 3: a wrong type takes the default."""
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value


def _text_field(data: dict, key: str, default: str = "") -> str:
    """A plain text field. Numbers and booleans are read as the text they
    were written as (`title: 2026` is the title "2026"); a list or a mapping
    takes the default."""
    value = data.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return default


_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n.*?^(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S | re.M)


def _title(metadata: dict, slug: str) -> str:
    title = _text_field(metadata, "title")
    return title if title.strip() else slug


def _read_page_file(path: Path) -> frontmatter.Post:
    """A page file as frontmatter + body. Frontmatter that is not valid YAML
    or not a mapping counts as none (the fields take their defaults), and
    the body is still the text after it -- one broken line must not stop a
    reindex at this file."""
    text = path.read_text(encoding="utf-8-sig")
    try:
        post = frontmatter.loads(text)
    except yaml.YAMLError as exc:
        log.warning("Ignoring the frontmatter of %s: %s", _rel(path), str(exc).splitlines()[0] if str(exc) else exc)
        match = _FRONTMATTER_RE.match(text)
        return frontmatter.Post(text[match.end():] if match else text)
    if not isinstance(post.metadata, dict):
        post.metadata = {}
    return post


def _image_field(data: dict) -> str:
    """A cover `image:` as a plain relative path, or "" for anything that
    isn't one.

    Type-checked, unlike the `icon`/`color` beside it, and the difference is
    load-bearing rather than fussiness: an icon is only ever printed, while
    this value is handed to the filesystem resolver, where an `image: 42`
    would reach `project_dir / 42` and raise -- taking the public site down
    over one wrong line in a file anyone can send a pull request for. Same
    rule the README already states for `_site.yml`: a field holding the
    wrong type falls back to its default."""
    value = data.get("image")
    return value.strip() if isinstance(value, str) else ""


def read_project(slug: str) -> dict | None:
    path = content_root() / slug / "_project.yml"
    if not path.exists():
        return None
    data = _load_mapping(path)
    name, name_i18n = _localized_field(data, "name", slug)
    description, description_i18n = _localized_field(data, "description")
    return {
        "name": name,
        "name_i18n": name_i18n,
        "icon": data.get("icon", ""),
        "color": data.get("color", ""),
        # Relative to THIS file's directory (the project directory), so
        # `assets/cover.png` -- see content_assets.project_cover_url(), which
        # is the only thing that turns it into a URL.
        "image": _image_field(data),
        "description": description,
        "description_i18n": description_i18n,
        "order": _int_field(data, "order"),
        # Only the exact word counts. Anything else -- missing, a typo,
        # `visibility: public` -- is public, which is what every project was
        # before this existed. A typo must not hide docs nobody meant to hide;
        # the admin form writes the exact word, so a project made private
        # there is private.
        "private": _text_field(data, "visibility").strip().lower() == "private",
        # Same rule: only the exact word. `review: required` means nothing in
        # this project goes live without somebody else's approval.
        "review_required": _text_field(data, "review").strip().lower() == "required",
        # Docs-as-code (services/docs_sync.py): the project's pages come from
        # a code repository, so they are read-only here.
        "source": normalize_source(data.get("source")),
        # `review_every: 180` -- a published page whose review note is older
        # than this many days, or that has none, is due for a review
        # (services/review_due.py). 0 or missing: off.
        "review_every_days": _review_every(data),
    }


def _review_every(data: dict) -> int:
    try:
        return max(0, int(data.get("review_every") or 0))
    except (TypeError, ValueError):
        return 0


def review_every_days_of_file(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return 0
    return _review_every(data) if isinstance(data, dict) else 0


def review_every_days(slug: str) -> int:
    project = read_project(slug)
    return project["review_every_days"] if project else 0


def write_project(
    slug: str,
    name: str,
    icon: str,
    color: str,
    image: str,
    description: str,
    order: int,
    name_i18n: dict[str, str] | None = None,
    description_i18n: dict[str, str] | None = None,
    private: bool = False,
    review_required: bool = False,
    source: dict | None = None,
    review_every_days: int | None = None,
) -> list[str]:
    """`review_every_days` None = keep whatever the file says now: most
    callers rewrite the file for another reason (a reorder, a docs-as-code
    sync) and know nothing about it.

    The two i18n mappings default to None so every existing caller (and
    every single-language install) writes exactly the plain `name: My
    Project` string it always wrote -- a mapping only appears in the file
    once someone actually translates the field."""
    path = content_root() / slug / "_project.yml"
    if review_every_days is None:
        review_every_days = review_every_days_of_file(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    default_lang = site_languages.default_language()
    data = {
        "name": site_languages.to_yaml_value(name, name_i18n or {}, default_lang),
        "icon": icon,
        "color": color,
    }
    # Written only when there IS one, unlike every other key here.
    # `icon: ''` is already in every _project.yml in every repo, so writing
    # it empty changes nothing; `image` is new, and emitting it empty would
    # add a line to every file in every existing repo on its next save, for
    # a feature its owner never asked for. Clearing a cover therefore
    # removes the key entirely, which is also exactly what a file that never
    # had one looks like.
    if image:
        data["image"] = image
    data["description"] = site_languages.to_yaml_value(description, description_i18n or {}, default_lang)
    data["order"] = order
    # Written only when private, for the reason `image` is: an existing repo
    # gains no line on its next save, and a public project's file looks
    # exactly as it always did.
    if private:
        data["visibility"] = "private"
    if review_required:
        data["review"] = "required"
    if review_every_days and review_every_days > 0:
        data["review_every"] = int(review_every_days)
    source = normalize_source(source)
    if source is not None:
        data["source"] = source
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return [_rel(path)]


def normalize_source(raw) -> dict | None:
    """A project's `source:` -- where its pages come from (docs-as-code), or
    None. `source: repository` and `source: {}` both mean "from a repository,
    details not given"; `repo` is the repository's web address (only
    http(s) is kept -- it becomes a link in the admin area), `branch` and
    `path` where the docs live in it."""
    if raw is None or raw is False or raw == "":
        return None
    if not isinstance(raw, dict):
        raw = {}
    repo = str(raw.get("repo") or "").strip().rstrip("/")
    if repo and not re.match(r"^https?://[^\s]+$", repo):
        repo = ""
    return {
        "repo": repo,
        "branch": str(raw.get("branch") or "main").strip() or "main",
        "path": str(raw.get("path") if raw.get("path") is not None else "docs").strip().strip("/"),
    }


def delete_project(slug: str) -> list[str]:
    """Removes the whole project directory (all its categories/pages with
    it) and returns every file path that existed, for git staging as
    deletions -- an empty return means the project directory didn't exist,
    which callers treat as a no-op, not an error."""
    path = content_root() / slug
    if not path.exists():
        return []
    touched = [_rel(p) for p in path.rglob("*") if p.is_file()]
    shutil.rmtree(path)
    return touched


def rename_project(old_slug: str, new_slug: str) -> list[str]:
    """Only called when the slug actually changes (a name edit that keeps
    the same slug just rewrites _project.yml in place via write_project).
    Returns both the old (now-deleted) and new paths for git staging."""
    old_path = content_root() / old_slug
    new_path = content_root() / new_slug
    if not old_path.exists() or new_path.exists():
        return []
    old_files = [_rel(p) for p in old_path.rglob("*") if p.is_file()]
    old_path.rename(new_path)
    new_files = [_rel(p) for p in new_path.rglob("*") if p.is_file()]
    return old_files + new_files


# ---- Categories ----


def list_category_slugs(project_slug: str, version: str = "") -> list[str]:
    root = project_content_dir(project_slug, version)
    if not root.exists():
        return []
    # `assets/` holds the files pages link to and is never a category, even
    # with a _category.yml in it (spec section 2.1).
    return sorted(
        p.name
        for p in root.iterdir()
        if p.is_dir() and not is_reserved(p.name) and p.name != "assets" and (p / "_category.yml").exists()
    )


def read_category(project_slug: str, slug: str, version: str = "") -> dict | None:
    path = project_content_dir(project_slug, version) / slug / "_category.yml"
    if not path.exists():
        return None
    data = _load_mapping(path)
    name, name_i18n = _localized_field(data, "name", slug)
    return {
        "name": name,
        "name_i18n": name_i18n,
        "icon": data.get("icon", ""),
        # Relative to THIS file's directory (the category directory, one
        # below assets/), so `../assets/x.png` -- the same one `..` a page's
        # Markdown uses, which is what keeps it resolving in GitHub's own
        # preview of the file as well.
        "image": _image_field(data),
        "order": _int_field(data, "order"),
        # The slug of the category this one sits under, in the same version
        # -- '' for a top-level one. Directories stay flat on disk on
        # purpose: nesting is a property of the category, so moving one
        # under another is a one-line change to this file and never moves a
        # page (whose URL has no category in it anyway). content_sync drops a
        # parent that does not exist or would make a loop.
        "parent": _text_field(data, "parent").strip(),
    }


def write_category(
    project_slug: str,
    slug: str,
    name: str,
    icon: str,
    image: str,
    order: int,
    name_i18n: dict[str, str] | None = None,
    version: str = "",
    parent: str = "",
) -> list[str]:
    path = project_content_dir(project_slug, version) / slug / "_category.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "name": site_languages.to_yaml_value(name, name_i18n or {}, site_languages.default_language()),
        "icon": icon,
    }
    # Omitted when empty -- see write_project() for why this one key is
    # treated differently from the ones around it.
    if image:
        data["image"] = image
    # Omitted when empty too, so a top-level category's file stays exactly
    # the file it always was.
    if parent:
        data["parent"] = parent
    data["order"] = order
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return [_rel(path)]


def delete_category(project_slug: str, slug: str, version: str = "") -> list[str]:
    path = project_content_dir(project_slug, version) / slug
    if not path.exists():
        return []
    touched = [_rel(p) for p in path.rglob("*") if p.is_file()]
    shutil.rmtree(path)
    return touched


def rename_category(project_slug: str, old_slug: str, new_slug: str, version: str = "") -> list[str]:
    directory = project_content_dir(project_slug, version)
    old_path = directory / old_slug
    new_path = directory / new_slug
    if not old_path.exists() or new_path.exists():
        return []
    old_files = [_rel(p) for p in old_path.rglob("*") if p.is_file()]
    old_path.rename(new_path)
    new_files = [_rel(p) for p in new_path.rglob("*") if p.is_file()]
    return old_files + new_files


# ---- Pages ----


def list_page_variants(project_slug: str, category_slug: str, version: str = "") -> list[tuple[str, str]]:
    """Every page file in the category as (slug, language) -- one entry per
    file, so `installation.de.md` and `installation.en.md` are two entries
    sharing one slug. `language` is the file's EFFECTIVE language: the
    suffix when it has one, the instance's default otherwise (and "" on an
    instance with no `languages:` configured, which is what keeps such a
    repo indexing to exactly one row per page as it always did).

    A repo holding BOTH `installation.md` and `installation.<default>.md`
    describes the same page twice; that's one entry here (and one row in
    the index, whose uniqueness is (project, slug, language)), served from
    the explicitly suffixed file -- see page_path(), which prefers it as the
    more specific statement of what it is. The duplicate is logged so it
    doesn't stay invisible."""
    root = project_content_dir(project_slug, version) / category_slug
    if not root.exists():
        return []
    default_lang = site_languages.default_language()
    variants: dict[tuple[str, str], None] = {}
    for path in sorted(root.glob("*.md")):
        if not path.is_file():
            continue
        slug, code = site_languages.parse_page_filename(path.stem)
        key = (slug, code or default_lang)
        if key in variants:
            log.warning(
                "%s/%s: %s and its unsuffixed form both describe page '%s' in '%s' -- serving the suffixed file.",
                project_slug, category_slug, path.name, slug, key[1],
            )
        variants[key] = None
    return list(variants)


def _page_paths(
    project_slug: str, category_slug: str, slug: str, language: str, version: str = ""
) -> tuple[Path, Path | None]:
    """(the file this language would be named, the unsuffixed `<slug>.md` if
    that file is ALSO this language's).

    The second one is only ever the DEFAULT language's: an unsuffixed file
    is by definition written in the default language, which is what lets a
    repo that predates `languages:` keep every file exactly where it is. For
    any other language it is somebody else's file and must be left alone --
    reading it would serve German text as English, writing it would
    overwrite the very page the translation was made from."""
    directory = project_content_dir(project_slug, version) / category_slug
    suffixed = directory / site_languages.page_filename(slug, language)
    plain = directory / f"{slug}.md"
    return suffixed, (plain if language == site_languages.default_language() else None)


def page_path(project_slug: str, category_slug: str, slug: str, language: str, version: str = "") -> Path:
    """Where a page in `language` lives, for reading."""
    suffixed, plain = _page_paths(project_slug, category_slug, slug, language, version)
    if suffixed.exists() or plain is None:
        return suffixed
    return plain


def _page_path_for_write(project_slug: str, category_slug: str, slug: str, language: str, version: str = "") -> Path:
    """Where to WRITE a page in `language`. An existing file is rewritten
    where it already is (so saving a page whose default-language version
    the repo spells `installation.md` doesn't leave that file behind and
    start a second `installation.de.md` beside it); anything new gets the
    explicit `<slug>.<lang>.md` name on a multilingual instance."""
    suffixed, plain = _page_paths(project_slug, category_slug, slug, language, version)
    if not suffixed.exists() and plain is not None and plain.exists():
        return plain
    return suffixed


def page_repo_path(project_slug: str, category_slug: str, slug: str, language: str = "", version: str = "") -> str:
    """Where this page's file sits INSIDE the content repo -- the same
    repo-relative form every write function below returns, which is also how
    git_content_repo's history functions address a file. A page's translations
    are separate files, so this answers for exactly one language.

    Returns a path even when nothing is there yet (page_path() does), which is
    the right answer for a caller asking git about it: git has no history for
    a file that doesn't exist, and says so by returning nothing."""
    return _rel(page_path(project_slug, category_slug, slug, language, version))


def read_page(project_slug: str, category_slug: str, slug: str, language: str = "", version: str = "") -> dict | None:
    path = page_path(project_slug, category_slug, slug, language, version)
    if not path.exists():
        return None
    post = _read_page_file(path)
    return {
        # An empty or whitespace title is no title: the slug, as for a
        # missing one (spec section 6).
        "title": _title(post.metadata, slug),
        "order": _int_field(post.metadata, "order"),
        # Only a YAML boolean publishes. `published: "false"` is a string,
        # and bool() of it used to be True -- a page meant as a draft went
        # live.
        "published": post.metadata.get("published") is True,
        # The review note, or "" for a page nobody has marked as reviewed --
        # which is every page until someone does, and every page in an
        # instance that never uses the feature. Read as str() rather than
        # trusted: a hand-written `reviewed_at: 2026-09-04` in the repo is
        # parsed by PyYAML as a date OBJECT, and handing that to the database
        # layer as-is would be a type error at index time. See write_page for
        # the quoting that stops this instance's own writes doing it.
        "reviewed_by": str(post.metadata.get("reviewed_by", "") or ""),
        "reviewed_at": str(post.metadata.get("reviewed_at", "") or ""),
        "markdown_content": post.content,
        "language": language,
        "review": review_from(post.metadata),
        "meta": page_meta(post.metadata),
    }


def parse_page_document(text: str) -> dict:
    """A page file's raw text split into the fields read_page() returns,
    minus the review note -- the only caller is the history panel, which
    shows what a page SAID at a commit, and a note is about the current
    text rather than part of it (see write_page).

    Separate from read_page() because the text does not have to come from
    disk: git_content_repo.file_at() hands back a version of a page that no
    longer exists anywhere on the filesystem, and the history panel has to
    show its title and body like any other.

    More forgiving than read_page() about `order`, and that difference is the
    point: this text is an ARBITRARY historical version of the file, possibly
    hand-edited in the repo years ago, and one bad line in it must show up as
    a rendered old version rather than as a failed history request."""
    post = frontmatter.loads(text or "")
    metadata = post.metadata if isinstance(post.metadata, dict) else {}
    try:
        order = int(metadata.get("order", 0))
    except (TypeError, ValueError):
        order = 0
    return {
        "title": str(metadata.get("title", "") or ""),
        "order": order,
        "published": metadata.get("published") is True,
        "markdown_content": post.content,
    }


def write_page(
    project_slug: str,
    category_slug: str,
    slug: str,
    title: str,
    markdown_content: str,
    order: int,
    published: bool,
    language: str = "",
    version: str = "",
    reviewed_by: str = "",
    reviewed_at: str = "",
    review: "dict | object" = None,
    extra: dict | None = None,
) -> list[str]:
    """`review` is the page's REVIEW-WORKFLOW state (services/page_review.py)
    -- a different thing from the review NOTE below. Left out, whatever
    state the file already holds is kept: six places rewrite a page file
    (save, publish, the note, reorder, restore, ...) and a reorder must not
    silently drop a submission. Pass a dict to set it, {} to clear it.

    `extra` is every other key of the frontmatter: the optional page
    properties below (META_KEYS) and whatever a contributor added for a tool
    of their own. The same rule: left out, the file's own are kept, because
    a save from the editor must not delete a line it knows nothing about.

    `reviewed_by`/`reviewed_at` are the page's review note, and both being
    set is what makes one exist -- a name with no date, or a date with no
    name, is half a statement and is written as no statement at all.

    The two keys are OMITTED from the frontmatter entirely when there is no
    note, rather than written as empty strings. Every page in the repo is a
    file somebody reads in a pull request, and a feature nobody on this
    instance uses must not add two blank lines to every one of them -- nor
    produce a diff on every page the first time an instance running this
    version saves them.

    `reviewed_at` is written through str(), which is what makes PyYAML quote
    it (`reviewed_at: '2026-09-04'`) -- it quotes any string that would
    otherwise re-read as another type. Handed a `date` object instead, it
    would emit a bare `2026-09-04`, and the page's own frontmatter would
    round-trip back as a `datetime.date` rather than as the string every
    caller here expects."""
    path = _page_path_for_write(project_slug, category_slug, slug, language, version)
    path.parent.mkdir(parents=True, exist_ok=True)
    if review is None or extra is None:
        existing = _read_page_file(path).metadata if path.exists() else {}
        review = review_from(existing) if review is None else review
        extra = extra_from(existing) if extra is None else extra
    metadata = {"title": title, "order": order, "published": published}
    if reviewed_by and reviewed_at:
        metadata["reviewed_by"] = reviewed_by
        metadata["reviewed_at"] = str(reviewed_at)
    metadata.update(_review_metadata(review))
    metadata.update(extra_from(extra))
    post = frontmatter.Post(markdown_content)
    post.metadata = metadata
    path.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
    return [_rel(path)]


# ---- Optional page properties ----

# What a page may say about itself beyond its title, order and state. All of
# them are absent from a page that does not use them.
META_KEYS = (
    "description",  # one or two sentences, for search results and link previews
    "image",  # picture for link previews, relative to the page like any image
    "noindex",  # true: readable, but search engines are asked to leave it out
    "aliases",  # further names (slugs) this page answers to
    "tags",  # topics, across categories
    "status",  # one of PAGE_STATUS, shown beside the title and in the contents
    "owner",  # who to ask about this page
    "expires",  # the last day (2027-01-31) on which it is right
    "on_expiry",  # "unpublish": and after that day it becomes a draft by itself
)
PAGE_STATUS = ("new", "beta", "deprecated")
ON_EXPIRY = ("unpublish",)
MAX_OWNER = 80
MAX_DESCRIPTION = 300
MAX_ALIASES = 20
MAX_TAGS = 20
MAX_TAG_LENGTH = 40


def extra_from(metadata: dict) -> dict:
    """The frontmatter keys DocuWaves does not manage itself. Keys as text:
    `2026: x` is valid YAML, and a mapping with mixed key types cannot be
    written back sorted."""
    managed = {"title", "order", "published", "reviewed_by", "reviewed_at", COMMENTS_KEY, *REVIEW_KEYS}
    return {str(k): v for k, v in metadata.items() if str(k) not in managed}


def read_extra(path: Path) -> dict:
    return extra_from(_read_page_file(path).metadata) if path.exists() else {}


def _day(value) -> str:
    """An ISO date, "" for anything else. YAML reads an unquoted one as a
    date of its own."""
    if isinstance(value, datetime):
        value = value.date()
    text = value.isoformat() if isinstance(value, date) else value.strip() if isinstance(value, str) else ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return ""


def page_meta(metadata: dict) -> dict:
    """The optional properties as the rest of the app reads them: only the
    ones that say something, a value of the wrong type dropped (spec section
    3), so `{}` is a page without any."""
    meta: dict = {}
    description = " ".join(_text_field(metadata, "description").split())[:MAX_DESCRIPTION].strip()
    if description:
        meta["description"] = description
    image = _image_field(metadata)
    if image:
        meta["image"] = image
    if metadata.get("noindex") is True:
        meta["noindex"] = True
    raw = metadata.get("aliases")
    if isinstance(raw, list):
        # Slugified like every other name that becomes an address.
        aliases = [slugify(str(a)) for a in raw if isinstance(a, (str, int)) and not isinstance(a, bool)]
        aliases = list(dict.fromkeys(a for a in aliases if a))[:MAX_ALIASES]
        if aliases:
            meta["aliases"] = aliases
    raw = metadata.get("tags")
    if isinstance(raw, list):
        # As written, because they are shown; "Setup" and "setup" are one tag.
        tags: dict[str, str] = {}
        for item in raw:
            if isinstance(item, (str, int, float)) and not isinstance(item, bool):
                name = " ".join(str(item).split())[:MAX_TAG_LENGTH].strip()
                if name:
                    tags.setdefault(name.casefold(), name)
        if tags:
            meta["tags"] = list(tags.values())[:MAX_TAGS]
    if metadata.get("status") in PAGE_STATUS:
        meta["status"] = metadata["status"]
    owner = " ".join(_text_field(metadata, "owner").split())[:MAX_OWNER].strip()
    if owner:
        meta["owner"] = owner
    expires = _day(metadata.get("expires"))
    if expires:
        meta["expires"] = expires
        # Says nothing without a day to do it on.
        if metadata.get("on_expiry") in ON_EXPIRY:
            meta["on_expiry"] = metadata["on_expiry"]
    return meta


def page_variant_paths(project_slug: str, category_slug: str, slug: str, version: str = "") -> list[Path]:
    """Every file that is this page, in any language -- `<slug>.md` plus
    every `<slug>.<lang>.md`. The unit of a rename/move/delete is the PAGE,
    not one translation of it: the slug is shared by definition (that's what
    keeps a reader on the same page when they switch language), so a slug
    that changes has to change for all of them at once or the translations
    silently come apart."""
    directory = project_content_dir(project_slug, version) / category_slug
    if not directory.is_dir():
        return []
    return [
        path
        for path in sorted(directory.glob("*.md"))
        if path.is_file() and site_languages.parse_page_filename(path.stem)[0] == slug
    ]


def delete_page(project_slug: str, category_slug: str, slug: str, version: str = "") -> list[str]:
    paths = page_variant_paths(project_slug, category_slug, slug, version)
    paths += pending_variant_paths(project_slug, category_slug, slug, version)
    touched = [_rel(p) for p in paths]
    for path in paths:
        path.unlink()
    return touched


def relocate_page(
    project_slug: str,
    old_category_slug: str,
    old_slug: str,
    new_category_slug: str,
    new_slug: str,
    version: str = "",
) -> list[str]:
    """Handles both cases an admin edit can trigger at once -- a title edit
    that changes the slug, and/or picking a different category for the page
    -- in one filesystem move (always within the same project: the admin
    editor's category dropdown only ever offers the currently selected
    project's own categories). No-op (empty list) if neither actually
    changed, so callers can call this unconditionally rather than checking
    themselves.

    Every language variant of the page moves together, see
    page_variant_paths()."""
    if old_category_slug == new_category_slug and old_slug == new_slug:
        return []
    old_paths = page_variant_paths(project_slug, old_category_slug, old_slug, version)
    if not old_paths:
        return []
    new_directory = project_content_dir(project_slug, version) / new_category_slug
    moves: list[tuple[Path, Path]] = []
    # A waiting revision (services/page_review.py) moves with its page, into
    # the new category's own `_pending/`.
    for old_path in old_paths + pending_variant_paths(project_slug, old_category_slug, old_slug, version):
        _, code = site_languages.parse_page_filename(old_path.stem)
        # Keeps each variant's own naming: a `<slug>.md` stays unsuffixed,
        # a `<slug>.de.md` stays `.de`.
        name = f"{new_slug}.{code}.md" if code else f"{new_slug}.md"
        target = new_directory / PENDING_DIRNAME if old_path.parent.name == PENDING_DIRNAME else new_directory
        new_path = target / name
        if new_path.exists():
            return []  # something is already there -- refuse the whole move rather than half of it
        moves.append((old_path, new_path))

    new_directory.mkdir(parents=True, exist_ok=True)
    touched: list[str] = []
    for old_path, new_path in moves:
        new_path.parent.mkdir(parents=True, exist_ok=True)
        touched.append(_rel(old_path))
        old_path.rename(new_path)
        touched.append(_rel(new_path))
    return touched


# ---- Review workflow: state in frontmatter, waiting revisions beside the page ----
#
# See services/page_review.py for the workflow itself. Here only the files:
# the state keys a page (or a waiting revision) carries, and where a waiting
# revision of a PUBLISHED page lives -- `<category>/_pending/<page file>`,
# beside the live file it would replace, and invisible to everything that
# lists pages (list_page_variants() reads the category's own `*.md` only).

PENDING_DIRNAME = "_pending"
REVIEW_KEYS = (
    "review_status",  # "" (none) | pending | changes_requested
    "review_submitted_by",
    "review_submitted_at",
    "review_note",  # what the author asked the reviewer to look at
    "review_comment",  # what the reviewer asked to change
    "review_decided_by",
    "review_changed_by",  # who last changed the text -- may not approve it
)


# Comments on passages of the text under review (page_review.add_comment):
# a list rather than one more string, so it is read and written apart from
# REVIEW_KEYS. Each entry: id, quote (the passage), text, by, at, and
# resolved_by once somebody marked it done.
COMMENTS_KEY = "review_comments"
_COMMENT_FIELDS = ("id", "quote", "text", "by", "at", "resolved_by")


def comments_from(value) -> list[dict]:
    """The comments as a clean list: a hand-edited entry missing its id or
    its text is left out, every field is a string -- the frontmatter is
    repository content, and this must never be what fails to load a page."""
    if not isinstance(value, list):
        return []
    comments = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        comment = {field: str(entry.get(field) or "") for field in _COMMENT_FIELDS}
        if comment["id"] and comment["text"]:
            comments.append(comment)
    return comments


def review_from(metadata: dict) -> dict:
    review = {k: str(metadata.get(k) or "") for k in REVIEW_KEYS if metadata.get(k)}
    comments = comments_from(metadata.get(COMMENTS_KEY))
    if comments:
        review[COMMENTS_KEY] = comments
    return review


def _review_metadata(review: dict) -> dict:
    """Only the keys that say something, in a fixed order: a page with no
    review state gets no review lines at all."""
    metadata = {k: str(review[k]) for k in REVIEW_KEYS if review.get(k)}
    comments = comments_from(review.get(COMMENTS_KEY))
    if comments:
        # Empty fields left out, so an open comment is four short lines.
        metadata[COMMENTS_KEY] = [{k: v for k, v in c.items() if v} for c in comments]
    return metadata


def pending_path(project_slug: str, category_slug: str, slug: str, language: str, version: str = "") -> Path:
    directory = project_content_dir(project_slug, version) / category_slug / PENDING_DIRNAME
    return directory / site_languages.page_filename(slug, language)


def pending_variant_paths(project_slug: str, category_slug: str, slug: str, version: str = "") -> list[Path]:
    directory = project_content_dir(project_slug, version) / category_slug / PENDING_DIRNAME
    if not directory.is_dir():
        return []
    return [p for p in sorted(directory.glob("*.md")) if site_languages.parse_page_filename(p.stem)[0] == slug]


def read_pending(project_slug: str, category_slug: str, slug: str, language: str, version: str = "") -> dict | None:
    path = pending_path(project_slug, category_slug, slug, language, version)
    if not path.is_file():
        return None
    post = _read_page_file(path)
    return {
        "title": _text_field(post.metadata, "title", slug),
        "markdown_content": post.content,
        "review": review_from(post.metadata),
    }


def write_pending(
    project_slug: str, category_slug: str, slug: str, language: str, version: str,
    title: str, markdown_content: str, review: dict,
) -> list[str]:
    path = pending_path(project_slug, category_slug, slug, language, version)
    path.parent.mkdir(parents=True, exist_ok=True)
    post = frontmatter.Post(markdown_content, title=title, **_review_metadata(review))
    path.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
    return [_rel(path)]


def delete_pending(project_slug: str, category_slug: str, slug: str, language: str, version: str = "") -> list[str]:
    path = pending_path(project_slug, category_slug, slug, language, version)
    if not path.exists():
        return []
    path.unlink()
    try:
        path.parent.rmdir()  # only succeeds once it was the last one
    except OSError:
        pass
    return [_rel(path)]
