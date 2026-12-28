---
order: 14
published: true
title: Checking the quality
---

**Quality** in the admin area reads every published page of a project and
lists what could be better: dead links, images without a description, notes
somebody forgot, translations that fell behind. A click on a page's title
opens it in the editor.

Nothing is sent anywhere. The check runs on your server and looks at the
text only.

## What is checked

| Check | Reported when |
|---|---|
| **Errors** | |
| Credentials in the text | a line looks like a real key, token or password, in drafts too |
| Broken links | a page, category, section or file is not there |
| **Warnings** | |
| Links to drafts | the page exists, but readers cannot open it |
| Images without a description | the text in the square brackets is missing, or only the file name |
| Skipped heading levels | `##` is followed by `####`, or the page has a second title |
| Forgotten notes | `TODO`, `FIXME`, `TBD`, also inside a comment |
| Same titles, repeated paragraphs | two pages share a title or a longer paragraph |
| Very long and nearly empty pages | over 3,000 words, or under 15 |
| Hard to read | long sentences and long words (German and English) |
| Your own writing rules | a word you decided to avoid |
| Missing and outdated translations | a language you use in this project lacks the page, or its original changed later |
| Very large images | over 1 MB |
| **Suggestions** | |
| Links to old addresses | a redirect still helps, but the text names the old page |
| Linked from nowhere | no other page of the project leads there |
| Unused images | no text names the file |

Samples in code blocks and in `backticks` are left alone, except for
credentials: samples are where they leak.

External addresses are deliberately not opened. A server that fetches any
address written into its own content can be pointed at your internal
network, and many sites answer a data centre differently from a reader.
**External links** at the bottom lists them all, ready to copy into a link
checker of your choice.

## Fixing a link

A dead link comes with a suggestion when something close exists: the page's
new name, a similar page, the right section, a similar file. **Apply** puts
it into the text, as a save of its own that the page's history shows.

Two things happen without you asking:

- **Renaming a page** updates the links to it in the same project and
  version. The old address keeps working through a redirect. In a project
  that [needs approval](/p/docuwaves/pages/review-notes) the other pages
  stay as they are, and the redirect does the work.
- **Deleting a page** that others link to asks first, and names them.

## The score

One number from 0 to 100 per project. Every page counts the same: an error
costs the whole page, each kind of warning a quarter of it, suggestions
nothing. The curve beside it shows the last three months, one point a day.

It is a way to see whether things get better, not a mark. A short page can
be exactly right, and a project at 85 can be excellent.

## Writing rules

At the bottom, **Your own writing rules** takes one rule per line, the word
to avoid on the left and the better one on the right:

```text
utilise = use
E-mail = email
simply
```

Nothing on the right means "leave it out". Upper and lower case do not
matter. The rules are for all projects and live in the content repository,
in [`content/_writing.yml`](/p/docuwaves/pages/yaml-and-frontmatter-fields),
so a change to them can be reviewed like any other.

## Credentials

A page with something that looks like a key or password says so right after
saving. Take it out, **and have it revoked** where it came from: it stays in
the history of the page, and in every copy of the repository.

The report shows only the kind and the first characters, never the whole
value.

## In a pull request

The same questions can be asked before a change is merged. In the
repository that holds your documentation, save this as
`.github/workflows/docs.yml`:

```yaml
name: Check the docs
on: [pull_request]
permissions:
  contents: read
jobs:
  docs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Syntaxlab-dev/DocuWaves/tools/docuwaves-lint@main
        with:
          content: content
```

Findings appear beside the changed lines. Credentials, dead links and files
in the wrong format make the check fail; `strict: "true"` makes warnings
fail as well. It does not check `#sections`, translations or duplicates;
those are in the report above.

Anywhere else, the same check is a Python script:

```sh
pip install pyyaml
python tools/docuwaves-lint/docuwaves_lint.py content --pages
```
