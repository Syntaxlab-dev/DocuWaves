---
order: 5
published: true
title: Embedding pages and a help window
---

Two ways to show the documentation where people already are: one page inside
another site, or a help window in your own application. Both always show the
current text.

## One page in another site

Open the page, choose **Embed this page** in its **⋯** menu, set a height and
copy the code:

```html
<iframe src="https://docs.example.com/p/handbook/pages/opening-hours?embed=1" title="Opening hours" loading="lazy" style="width:100%;height:600px;border:0"></iframe>
```

`?embed=1` leaves out the header, the contents and the footer. Links to other
pages stay inside the frame, links to other sites open in a new tab, and a
line at the end opens the page in the documentation.

## A help window in your application

```html
<script src="https://docs.example.com/help.js" data-project="handbook" async></script>
```

A round **?** button appears in the corner. It opens the documentation in a
window at the side, with its own search, while the application stays usable
next to it. **Esc** closes it.

### Help for the place somebody is at

Give any element the page it should open, with a heading's anchor if you like:

```html
<a href="#" data-docuwaves-help="opening-hours">When are you open?</a>
<button data-docuwaves-help="invoices#sending-one">?</button>
```

That also works for elements added later. From a script:
`DocuWavesHelp.open("invoices")` and `DocuWavesHelp.close()`.

### Options

| Attribute | What it does |
|---|---|
| `data-project` | The project's slug, as in `/p/handbook`. Needed |
| `data-page` | The page the button opens, otherwise the project's start page |
| `data-lang` | A language, e.g. `de`, on a site with several |
| `data-version` | A documentation version of the project |
| `data-label` | What the button and the window are called |
| `data-accent` | The button's colour, any CSS colour |
| `data-side` | `left` puts the button and the window on the left |
| `data-button` | `off` leaves the button out, for your own links only |

## What to know

- **Your site and the documentation cannot see each other.** The page is in a
  frame, so neither can read or change the other.
- **Private projects** don't work in a frame on another domain: browsers keep
  the sign-in and the project's password from it.
- A site with a **Content-Security-Policy** has to allow this address in
  `frame-src`, and for the help window in `script-src`.
- For the search alone, there is [a search
  box](/p/docuwaves/pages/a-search-box-on-your-own-website).
