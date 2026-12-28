---
order: 4
published: true
title: For search engines and other programs
description: How DocuWaves pages are found and read by search engines, chat previews, scripts and AI assistants, and how to steer it.
---

A documentation site is read by more than people. This page lists the
addresses other programs ask for. All of them work without any setup, and
none of them shows a draft or a private project.

## A page as Markdown

Add `.md` to the address of a page and you get its text as Markdown:
`/p/<project>/pages/<page>.md`. Snippets and variables are filled in, and
pictures and links have full addresses, so the text can be pasted anywhere.
Signed-in readers get the pages of private projects this way too.

## For AI assistants: llms.txt

| Address | What it holds |
|---|---|
| `/llms.txt` | Every page with one line about it and a link to its Markdown |
| `/llms-full.txt` | The text of every page in one file |
| `/p/<project>/llms.txt`, `/p/<project>/llms-full.txt` | The same for one project |

On a site with several languages, add `?lang=en`.

If you do not want AI services to read your documentation, set
`AI_CRAWLERS=off`. The addresses above then answer with 404, and
`robots.txt` asks the known AI crawlers to stay away. That is a request: a
crawler that ignores `robots.txt` has to be blocked at your reverse proxy.
An assistant you connect yourself uses the
[MCP endpoint](/p/docuwaves/pages/the-mcp-endpoint) and is not affected.

## What a page says about itself

Under **Properties** in the editor, or in the page's
[frontmatter](/p/docuwaves/pages/yaml-and-frontmatter-fields):

- **Description**: the text under the link in a search result and in a chat
  preview. Without one, the first paragraph is used.
- **Picture**: shown in link previews. Without one, the cover of the
  category or project is used.
- **Further addresses**: other names the page answers to, for example the
  short one printed in a manual. They redirect to the page.
- **Ask search engines not to list this page**: the page stays readable, but
  leaves the sitemap and `llms.txt` and carries `noindex`.

In a project that needs [approval](/p/docuwaves/pages/approval-before-publishing),
the description and picture of a published page can only change through an
approval.

## Redirects from old addresses

If the documentation lived somewhere else before, links to the old addresses
can keep working. An admin finds **Redirects from old addresses** next to the
import. Write one old address and its new target per line:

```
/docs/install.html /p/guide/pages/installation
/wiki/* /p/wiki/pages/*
```

A `*` at the end stands for everything below. A redirect is only used when
nothing else answers at the old address, so it can never hide a page. A page
that is renamed in DocuWaves gets its redirect by itself.

The list is stored in `content/_redirects.yml`.

## Sitemap

`/sitemap.xml` lists every published page with the date of its last change,
and on a site with several languages also the address in every language. Above
50,000 addresses it turns into an index of several files by itself.

## Search from the browser's address bar

Browsers that support OpenSearch, such as Firefox, offer to add the site as a search engine.
It then suggests page titles while you type. Only public pages are suggested.

## A badge for your README

```markdown
[![Docs](https://docs.example.com/p/guide/badge.svg)](https://docs.example.com/p/guide)
```

`?show=updated` shows the date of the newest change, `?show=version` the
current version. `?label=Manual` changes the text on the left.

## Link cards

Programs that support oEmbed turn a pasted link to a page into a card with
its title and description. They ask at `/oembed?url=...`, and every page
tells them so.

## security.txt

Set `SECURITY_CONTACT` to an e-mail address or a link, and
`/.well-known/security.txt` tells researchers where to report a security
problem.
