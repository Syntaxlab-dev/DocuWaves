---
order: 2
published: true
title: The REST API
---

Read and write the documentation from a script: a release job that files its
notes, a build that writes a reference page from the code. Plain HTTP and
JSON, no library needed.

It does what the [MCP endpoint](/p/docuwaves/pages/the-mcp-endpoint) does for
AI assistants, with the same tokens, checks and commits. To replace a whole
project from a code repository, [docs-as-code](/p/docuwaves/pages/docs-as-code)
is the better tool.

## A first call

Create a token under **Settings → API tokens**: `read` to look, `write` to
change. Send it with every request:

```bash
curl https://docs.example.com/api/v1/projects \
  -H "Authorization: Bearer $DOCS_TOKEN"
```

## Publishing the notes of a release

```bash
curl -X POST https://docs.example.com/api/v1/projects/handbook/pages \
  -H "Authorization: Bearer $DOCS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"category": "releases", "title": "Version 4.2", "markdown": "## New\n\n- …", "published": true}'
```

The answer (`201`) names the page with its slug and the commit. In a project
that [requires approval](/p/docuwaves/pages/approval-before-publishing) the
page is submitted instead of published.

## The routes

All of them start with `/api/v1`.

| Route | What it does |
|---|---|
| `GET /projects` | Every project |
| `GET /projects/{project}/pages` | Its categories and pages, drafts included |
| `GET /projects/{project}/pages/{page}` | One page with its Markdown |
| `GET /projects/{project}/pages/{page}/history` | Its latest changes |
| `GET /projects/{project}/quality` | What the quality report finds |
| `GET /projects/{project}/glossary` | The glossary |
| `GET /projects/{project}/tags` | Every tag with its pages |
| `GET /search?q=` | Search the published pages |
| `POST /projects` | Create a project |
| `POST /projects/{project}/categories` | Create a category |
| `POST /projects/{project}/pages` | Create a page |
| `PUT /projects/{project}/pages/{page}` | Replace a page's text |
| `POST /projects/{project}/pages/{page}/translations` | Add a translation |
| `POST /projects/{project}/pages/{page}/preview-links` | A link to one page for somebody without an account |
| `PUT /projects/{project}/pages/{page}/tags` | Set a page's tags |
| `POST /projects/{project}/glossary` | Add a term |

`?language=` and `?version=` choose a translation or a documentation version
where there are several. There is no route that deletes: that stays a
person's decision in the admin area.

## When something is wrong

The answer is JSON with a `detail` that says what to change.

| Status | Means |
|---|---|
| `400` | A value cannot be, for example a category that does not exist |
| `401` | No token, or one that is unknown, expired or revoked |
| `403` | A `read` token tried to write, or the version is frozen |
| `404` | No such project or page |
| `409` | The change could not be committed to the content repository |
| `422` | A field is missing, misspelt or of the wrong kind |
| `429` | More than 120 requests in a minute |
| `503` | [Maintenance mode](/p/docuwaves/pages/diagnostics#maintenance-mode) is on |

Every change is a commit under the token's name, so give each script its own
token: the history then says which one it was.
