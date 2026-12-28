---
order: 19
published: true
title: More building blocks
description: Folding text, questions and answers, columns, timelines, key figures, file trees, checklists, galleries, videos, charts and more, all from plain Markdown.
---

Every block here follows the same idea as [steps and cards](/p/docuwaves/pages/steps-cards-and-badges):
a comment on a line of its own says how the Markdown after it is shown. On
GitHub the comment is invisible and an ordinary list, link or image is left.

You do not have to remember any of them. In the visual editor, type `/` and
pick a block. In the Markdown editor, the cheat sheet under the text lists
them all.

## Folding text

Every heading becomes a line that opens the text under it. Leave a blank line
after each comment.

```markdown
<!-- details -->

#### What happens to my old data?

It stays where it is. Nothing is deleted.

#### Can I go back?

Yes, install the previous version over the new one.

<!-- /details -->
```

<!-- details -->

#### What happens to my old data?

It stays where it is. Nothing is deleted.

#### Can I go back?

Yes, install the previous version over the new one.

<!-- /details -->

Written with `<!-- faq -->` and `<!-- /faq -->`, the same block also tells
search engines that these are questions and answers.

Each line has its own address: the page's address with `#q-` and the title in
small letters with dashes. Whoever opens `#q-can-i-go-back` finds that answer
open.

## Columns

Two to four texts next to each other, and below each other on a phone.

```markdown
<!-- columns -->

**For readers**

Search, bookmarks and offline reading.

<!-- column -->

**For authors**

An editor, drafts and a history.

<!-- /columns -->
```

<!-- columns -->

**For readers**

Search, bookmarks and offline reading.

<!-- column -->

**For authors**

An editor, drafts and a history.

<!-- /columns -->

## Timeline

A list. Bold text at the start is the date.

```markdown
<!-- timeline -->

- **March** First version
- **June** Search and languages
- **October** Approvals
```

<!-- timeline -->

- **March** First version
- **June** Search and languages
- **October** Approvals

## Key figures

A list. Bold text at the start is the number.

```markdown
<!-- stats -->

- **99.9 %** Uptime
- **24 h** Response time
- **0** Cookies
```

<!-- stats -->

- **99.9 %** Uptime
- **24 h** Response time
- **0** Cookies

## File tree

A nested list. Whatever holds something, or ends in `/`, is a folder.

```markdown
<!-- files -->

- content/
  - guide
    - settings.yml
    - installation.md
  - assets/
- README.md
```

<!-- files -->

- content/
  - guide
    - settings.yml
    - installation.md
  - assets/
- README.md

## Definitions

A list of terms in bold, each with its explanation.

```markdown
<!-- definitions -->

- **Slug**: The part of an address that names a page.
- **Draft**: A page only signed-in users see.
```

<!-- definitions -->

- **Slug**: The part of an address that names a page.
- **Draft**: A page only signed-in users see.

## Checklist

A task list that readers tick off for themselves. The ticks stay in their
browser, per page. A box you tick yourself is shown as done and cannot be
cleared.

```markdown
<!-- checklist -->

- [ ] Make a backup
- [ ] Install the update
- [ ] Sign in once
```

<!-- checklist -->

- [ ] Make a backup
- [ ] Install the update
- [ ] Sign in once

## Values of your readers

A list of example values: each entry is a name in bold and the value as
code. Readers get a field for each, and what they type replaces that value
in all code on the page, so commands can be copied as they are.

```markdown
<!-- values -->

- **Your domain**: `docs.example.com`
- **Port**: `8000`
```

<!-- values -->

- **Your domain**: `docs.example.com`
- **Port**: `8000`

```bash
curl -I https://docs.example.com:8000/api/health
```

Only whole values are replaced: `8000` leaves `18000` alone. The value stays
in the reader's browser, and every page with the same example value and such
a list uses it too. For values that are the same for everybody, use
[variables](/p/docuwaves/pages/snippets-and-variables).

## Gallery

Images in a row of their own, shown as a grid. A click enlarges one.

```markdown
<!-- gallery -->

![The home page](../assets/public-home.png) ![A page](../assets/public-page.png) ![The search](../assets/public-search.png)
```

<!-- gallery -->

![The home page](../assets/public-home.png) ![A page](../assets/public-page.png) ![The search](../assets/public-search.png)

## Before and after

Exactly two images of the same size, with a slider between them.

```markdown
<!-- compare -->

![Light](../assets/public-page.png) ![Dark](../assets/public-page-dark.png)
```

<!-- compare -->

![Light](../assets/public-page.png) ![Dark](../assets/public-page-dark.png)

## Buttons

One or more links. The first one stands out.

```markdown
<!-- button -->

[Install DocuWaves](/p/docuwaves/pages/installing-with-docker) [What it is](/p/docuwaves/pages/what-docuwaves-is)
```

<!-- button -->

[Install DocuWaves](/p/docuwaves/pages/installing-with-docker) [What it is](/p/docuwaves/pages/what-docuwaves-is)

## Videos from other sites

A link to a YouTube, Vimeo or PeerTube video. Nothing is loaded from the
other site until a reader presses play, so opening the page tells that site
nothing.

```markdown
<!-- video -->

[How to install it](https://www.youtube.com/watch?v=VIDEO_ID)
```

For a video file of your own, see
[Formulas, video and audio](/p/docuwaves/pages/formulas-video-and-audio).

## Tables from CSV

Paste rows from a spreadsheet into a `csv` block with the word `table`. Commas,
semicolons and tabs all work, and columns of numbers are set to the right.
Without `table` the block stays code.

````markdown
```csv table title="Sizes"
Name;Memory;Price
Small;1 GB;4,50
Large;8 GB;18,00
```
````

```csv table title="Sizes"
Name;Memory;Price
Small;1 GB;4,50
Large;8 GB;18,00
```

## Charts

The same rows, drawn. The first column names the points, up to four more
columns hold numbers. Write `bar` or `line`. Readers find the numbers as a
table below the chart.

````markdown
```chart bar title="Visits per month"
Month,2025,2026
January,120,180
February,140,210
March,90,240
```
````

```chart bar title="Visits per month"
Month,2025,2026
January,120,180
February,140,210
March,90,240
```

````markdown
```chart line title="Response time in ms"
Week,Median
1,120
2,95
3,88
4,61
```
````

```chart line title="Response time in ms"
Week,Median
1,120
2,95
3,88
4,61
```

## Keys and colours

| Written | Shown as |
|---|---|
| `` `kbd:Ctrl+Shift+K` `` | `kbd:Ctrl+Shift+K` |
| `` `#0b63ce` `` | `#0b63ce` |

## In PDF and other exports

Printed pages show everything that folds as open, a comparison as two images,
and a video as its link. The static website and the EPUB show charts as
tables.
