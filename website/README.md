# docuwaves.app

The source of the landing page at <https://docuwaves.app>: two HTML files
(English and German), one stylesheet, one small script, fonts and images.
There is no build step: what is in this folder is what the web server serves.

The user documentation at <https://docs.docuwaves.app> is something else —
that is a DocuWaves instance, and its source is [`docs/`](../docs/).

## Files

| Path | What it is |
|---|---|
| `index.html`, `de/index.html` | The page in English, at `/`, and in German, at `/de/` |
| `site.css`, `site.js` | Shared by both. The script moves the waterline and adds the copy buttons; without it the page is complete |
| `fonts/` | Gabarito (headings), Figtree (text) and JetBrains Mono (code), Latin subset, SIL Open Font Licence (`OFL.txt`). Served from here, never from a font service |
| `favicon.svg`, `apple-touch-icon.png` | Browser and home-screen icons |
| `img/logo.svg`, `img/logo-light.svg`, `img/mark.svg` | The logo for dark and light backgrounds, and the mark alone. `favicon.svg` is the simplified mark for small sizes. The wordmark is Montserrat (SIL Open Font Licence), converted to paths |
| `img/og-en.png`, `img/og-de.png` | 1200×630 link-preview images |
| `img/*-en.webp`, `img/*-de.webp` | Screenshots of DocuWaves, one set per language |
| `robots.txt`, `sitemap.xml` | For search engines |

## Previewing

Open `index.html` through any static server, so the absolute `/img/...`
paths resolve:

```bash
cd website && python3 -m http.server 8000
# then http://localhost:8000
```

## Publishing

A push to `main` that changes `website/` publishes it:
[`.github/workflows/website.yml`](../.github/workflows/website.yml) checks
that every page parses and every local link exists, copies the folder to the
web root over SSH with `rsync --delete`, and then checks that the live pages
answer. It can also be started by hand from the Actions tab.

It needs the repository secrets `WEBSITE_SSH_HOST`, `WEBSITE_SSH_USER` and
`WEBSITE_SSH_KEY`, and optionally `WEBSITE_PATH`, `WEBSITE_OWNER` and
`WEBSITE_SSH_KNOWN_HOSTS`; the workflow file says what goes in each. Until
the first three are set, the job skips the copy and says so.

On the server, the deploy key is locked to `rrsync` for the document root
(`command="/usr/bin/rrsync <docroot>",restrict` in `authorized_keys`), so it
can write that one folder and do nothing else.

By hand, the same copy is:

```bash
rsync -av --delete --exclude README.md website/ user@server:/path/to/docuwaves.app/
```

Two things to check after a change to the server's panel: `robots.txt` must
still be this one (the panel writes a `Disallow: /` version when a site is
created), and `sitemap.xml`'s `<lastmod>` should be the date of the last
content change.

## The idea

The page is a cross-section of the sea. Above the waterline is what readers
see, below it what it is made of: the example page at the top turns into its
Markdown file, and the sections go deeper, down to Git and to the sea floor,
where the installation is. One custom property, `--lvl`, holds the height of
the water; the sea, the boat, the buoy and the lower half of the example page
follow it. While the page scrolls, `site.js` keeps the water at the same height
of the screen, so the buoy floats along; whoever drags it sets that height.

Both halves of the example page are lists of `.row`s with the same heights
(`--h`). When you change a row in one half, change its partner too, or the
Markdown no longer lines up with what it produces.

## Two languages

A change to one page belongs in the other in the same commit: same structure,
translated text. Both carry `<link rel="alternate" hreflang>` for each other,
and `sitemap.xml` lists both. After a change to `site.css` or `site.js`,
raise the `?v=` in both pages, so browsers fetch the new file.

## Updating the screenshots

`page`, `dark`, `editor` and `quality` are 1280×860 windows at double
resolution, scaled to 1920×1290; `wizard` is the card of the setup wizard,
1400×902. Take each in English and in German. Keep the `width`/`height` on
each `<img>` in step with the file, so the page does not jump while images
load.
