"""/api/v1/: the documentation as plain HTTP routes, for scripts.

A release script that files its notes, a job that writes a reference from
the code: neither speaks the protocol an AI assistant does, and both want
what it can do. So every route here IS one of the MCP tools
(services/mcp_tools.py) under an address -- the same checks, the same
commits under the token's name, the same rules for frozen versions and for
projects that need approval -- and only the envelope differs. A second
implementation would be a second set of rules to keep in step.

Authorized by the same API tokens (`Authorization: Bearer dwt_...`), read or
write, checked in auth_guard.py. There is no delete, for the reason the tools
have none: it stays a person's decision in the admin area.

Errors are JSON with a `detail` that says what to change: 400 for a value
that cannot be, 403 for a read-only token or a frozen version, 404 for
something that does not exist, 409 when the repository refused, 503 during
maintenance.
"""
import logging

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.routers.mcp import _schema_fault
from app.services import api_tokens_store, git_content_repo, mcp_tools

log = logging.getLogger("docuwaves")

router = APIRouter(prefix="/api/v1", tags=["rest"])

_LANG = Query(default=None, max_length=8, description="Content language; the site's default when left out.")
_VERSION = Query(default=None, max_length=40, description="Documentation version; the one being edited when left out.")


def _run(tool_name: str, request: Request, **arguments) -> dict:
    token = getattr(request.state, "api_token", None)
    if not token:
        raise HTTPException(status_code=401, detail="invalid_token")
    tool = mcp_tools.get(tool_name)
    if tool["write"] and not api_tokens_store.may_write(token):
        raise HTTPException(status_code=403, detail="This token may read, not write. Nothing was changed.")
    given = {key: value for key, value in arguments.items() if value is not None}
    fault = _schema_fault(tool, given)
    if fault:
        raise HTTPException(status_code=400, detail=fault)
    try:
        # A frozen version's refusal is answered in main.py, as everywhere.
        return tool["handler"](given, token)
    except mcp_tools.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except mcp_tools.ToolError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        log.warning("REST write failed: %s", exc)
        raise HTTPException(status_code=409, detail="The change could not be committed to the content repository.") from exc


class _Body(BaseModel):
    # A misspelt field is an error, not silently nothing: see _schema_fault
    # in routers/mcp.py for the 29 empty pages that taught us this.
    model_config = ConfigDict(extra="forbid")


# ---- Reading ----


@router.get("/projects", summary="Every project")
def projects(request: Request):
    return _run("list_projects", request)


@router.get("/projects/{project}/pages", summary="A project's categories and pages, drafts included")
def pages(project: str, request: Request, version: str | None = _VERSION):
    return _run("list_pages", request, project=project, version=version)


@router.get("/projects/{project}/pages/{page}", summary="One page with its Markdown")
def page(project: str, page: str, request: Request, language: str | None = _LANG, version: str | None = _VERSION):
    return _run("read_page", request, project=project, page=page, language=language, version=version)


@router.get("/projects/{project}/pages/{page}/history", summary="One page's latest changes")
def history(
    project: str, page: str, request: Request, language: str | None = _LANG, version: str | None = _VERSION,
    limit: int = Query(default=20, ge=1, le=100),
):
    return _run("page_history", request, project=project, page=page, language=language, version=version, limit=limit)


@router.get("/projects/{project}/quality", summary="What the quality report finds")
def quality(project: str, request: Request, check: str | None = Query(default=None, max_length=40)):
    return _run("quality_report", request, project=project, check=check)


@router.get("/projects/{project}/glossary", summary="The project's glossary")
def glossary(project: str, request: Request, language: str | None = _LANG, version: str | None = _VERSION):
    return _run("list_glossary", request, project=project, language=language, version=version)


@router.get("/projects/{project}/tags", summary="Every tag and the pages that carry it")
def tags(project: str, request: Request, version: str | None = _VERSION):
    return _run("list_tags", request, project=project, version=version)


@router.get("/search", summary="Search the published pages")
def search(
    request: Request, q: str = Query(min_length=1, max_length=200), project: str | None = Query(default=None),
    language: str | None = _LANG, version: str | None = _VERSION, limit: int = Query(default=20, ge=1, le=50),
):
    return _run("search", request, query=q, project=project, language=language, version=version, limit=limit)


# ---- Writing ----


class NewProject(_Body):
    name: str
    icon: str | None = None
    color: str | None = None
    description: str | None = None


class NewCategory(_Body):
    name: str
    icon: str | None = None
    order: int | None = None
    parent: str | None = Field(default=None, description="Slug of the category to nest it under.")


class NewPage(_Body):
    category: str = Field(description="Slug of an existing category.")
    title: str
    markdown: str = Field(min_length=1, description="The text, without front matter.")
    published: bool = Field(default=False, description="false keeps it a draft.")
    language: str | None = None


class ChangedPage(_Body):
    markdown: str = Field(description="The whole new text; it replaces the old one.")
    title: str | None = None
    published: bool | None = Field(default=None, description="Left out: as it was.")
    language: str | None = None


class Translation(_Body):
    language: str
    title: str
    markdown: str
    published: bool = False


class Tags(_Body):
    tags: list[str] = Field(max_length=50, description="All tags the page is to have.")
    language: str | None = None


class Term(_Body):
    term: str
    definition: str


@router.post("/projects", status_code=201, summary="Create a project")
def create_project(body: NewProject, request: Request):
    return _run("create_project", request, **body.model_dump())


@router.post("/projects/{project}/categories", status_code=201, summary="Create a category")
def create_category(project: str, body: NewCategory, request: Request):
    return _run("create_category", request, project=project, **body.model_dump())


@router.post("/projects/{project}/pages", status_code=201, summary="Create a page")
def create_page(project: str, body: NewPage, request: Request):
    return _run("create_page", request, project=project, **body.model_dump())


@router.put(
    "/projects/{project}/pages/{page}",
    summary="Replace a page's text",
    description="In a project that needs approval the change waits for it, and the answer says so. A new title "
    "changes the address; the answer carries the slug to use from now on.",
)
def update_page(project: str, page: str, body: ChangedPage, request: Request):
    return _run("update_page", request, project=project, page=page, **body.model_dump())


@router.post("/projects/{project}/pages/{page}/translations", status_code=201, summary="Add a translation of a page")
def translate_page(project: str, page: str, body: Translation, request: Request):
    return _run("translate_page", request, project=project, page=page, **body.model_dump())


@router.post(
    "/projects/{project}/pages/{page}/preview-links", status_code=201,
    summary="A link that shows this one page to somebody without an account, published or not",
)
def preview_link(
    project: str, page: str, request: Request, language: str | None = _LANG, version: str | None = _VERSION,
    days: int = Query(default=7, ge=1, le=90),
):
    return _run("create_preview_link", request, project=project, page=page, language=language, version=version, days=days)


@router.put("/projects/{project}/pages/{page}/tags", summary="Set a page's tags")
def set_tags(project: str, page: str, body: Tags, request: Request):
    return _run("set_page_tags", request, project=project, page=page, **body.model_dump())


@router.post("/projects/{project}/glossary", status_code=201, summary="Add a term to the glossary")
def add_term(project: str, body: Term, request: Request):
    return _run("add_glossary_term", request, project=project, **body.model_dump())
