---
order: 0
published: true
title: Search
---

The search box in the header — or **Ctrl/⌘+K** (or `/`) anywhere on the
site — searches the published pages of the language being read and, inside
a versioned project, the version being read.

## Finding things while you type

Results appear as you type, in a small window you can move through with the
arrow keys and open with Enter. **Enter** without picking a result opens the
full results page.

Search matches **word beginnings**: `instal` already finds "Installation".
A hit leads straight to the section that says it. A word in a page's title
counts more than the same word in its text, and `pruefen` finds "prüfen" as
well.

Before you type, the window offers your last searches. They stay in your
browser.

## Searching more precisely

| You type | You get |
|---|---|
| `"exactly this"` | The words next to each other |
| `backup -windows` | Pages about backup that do not say Windows |
| `title:backup` | Only in titles |
| `tag:network` | Only pages with this tag |
| `code:docker` | Only in code |

They can be combined, and the results page lists them under **Search more
precisely**.

## Narrowing the results

The full results page has filters above the results:

- **Project** — one project, or all of them. A search started inside a
  project starts narrowed to it.
- **Version** — for a project with [versions](/p/docuwaves/pages/freezing-a-version),
  which release's pages to search. Without a choice, each project's default
  version is searched, never the same page once per release.
- **Language** — on a site in several languages, which language's pages.
  Pages that exist only in the default language are found in every
  language, marked as such.

**Clear filters** searches everything again. The filters are part of the
address, so a narrowed search can be bookmarked or sent as a link.

## Typos

A word that appears nowhere in the published docs is corrected to the
closest one that does — one wrong letter in a short word, two in a longer
one, swapped letters counting as one — and the results page says so:
*Results for* installation, *searched as* instalation.

Only published words are ever suggested: a draft cannot leak through a
"did you mean". The same correction helps the
[documentation chat](/p/docuwaves/pages/the-documentation-chat) find its
sources when a question contains a typo.

## Tags, A to Z and related pages

- **Tags** group pages across categories. An author sets them under
  **Properties** in the editor; readers see them below the title and all of
  them at `/tags`.
- **All pages from A to Z** is at `/a-z`, and in the quick search.
- Below a page, **Related pages** come from tags, links and titles, and
  **Linked from** lists the pages that refer to it. Nothing has to be
  maintained for either.

## Teaching the search

Under **Settings → Search**:

- **Same meaning** — one group of words per line, such as
  `password, passphrase`. Searching for one finds the others.
- **Pinned pages** — one per line, such as `backup = /p/guide/pages/backups`.
  For exactly these words the page comes first, marked with a pin.

Terms of the [glossary](/p/docuwaves/pages/a-glossary) are known words too,
so a typo in one of them is corrected. Both lists are saved in the content
repository, in `content/_search.yml`.

## Searches that find nothing

Those are the most useful searches there are: a reader said, in their own
words, what is missing. DocuWaves keeps an anonymous tally of them for the
authors — see [the gaps radar](/p/docuwaves/pages/reader-feedback-and-link-checking#what-readers-searched-for-and-did-not-find).
