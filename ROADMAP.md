# Roadmap

Where DocuWaves is going, in the order it is planned. Each phase ends in a
release, so every step stays small enough to test and to ship.

This is a plan, not a promise: items move between phases when something
turns out more or less useful than expected. Two rules don't move. Content
stays files in Git, and nothing calls a third party unless an operator
switched it on.

**Want something on it, or higher up?** Say so in
[Discussions](https://github.com/Syntaxlab-dev/DocuWaves/discussions) under
*Ideas*, or open a [feature request](https://github.com/Syntaxlab-dev/DocuWaves/issues/new?template=feature_request.yml).
**Want to help build it?** Issues labelled
[`good first issue`](https://github.com/Syntaxlab-dev/DocuWaves/labels/good%20first%20issue)
are small and self-contained; [CONTRIBUTING.md](CONTRIBUTING.md) says how to
start.

Effort: **S** up to a day, **M** two to five days, **L** more than a week.

## v1.1: foundations and quick wins

| | Item | Effort |
|---|---|---|
| ✅ | Two-factor sign-in: security keys such as a YubiKey, passkeys, authenticator apps, recovery codes | M |
| ✅ | Previous/next links at the end of every page | S |
| ✅ | Renamed pages keep their old address (`_redirects.yml`, a 301) | M |
| ✅ | "Review due": pages nobody has checked for a project's review interval | S |
| ✅ | Activity feed in the admin area, read from the Git history | S |
| ✅ | A first draft, written by AI from existing pages, for a search that found nothing | S |
| ✅ | A notice for admins when a new release is out (can be switched off) | S |
| ✅ | Lint in CI (ruff, oxlint) and a main bundle a quarter of its former size | S |
| ✅ | The admin app split into one file per panel | M |
| ✅ | End-to-end tests with Playwright, in CI | M |
| ✅ | A short README; the details live in the documentation | S |
| ✅ | The landing page in German, published by GitHub Actions | S |
| ✅ | This roadmap, Discussions and `good first issue` labels | S |

## v1.2: teams

| | Item | Effort |
|---|---|---|
| ✅ | Permissions per project (for example, Write for project A only) | L |
| ✅ | E-mail notifications: approval requested or decided, page changed | M |
| ✅ | A log of admin actions (accounts, tokens, branding) | M |
| ✅ | Scheduled publishing | M |
| ✅ | Bulk actions: publish, move or delete several pages at once | M |
| ✅ | Search and replace across a project, with a preview, as one commit | M |
| ✅ | Readers subscribe to one page or category (RSS) | S |

## v1.3: reach

| | Item | Effort |
|---|---|---|
| ✅ | A live demo instance that resets every night | M |
| ✅ | A comparison page: DocuWaves and BookStack, Wiki.js, Docusaurus, Outline | S |
| ✅ | Import straight from a Git repository URL (MkDocs, Docusaurus) | M |
| ✅ | Import from BookStack, Wiki.js and MediaWiki | M |
| ✅ | Export as a static website (HTML zip) | M |
| ✅ | A documentation preview for pull requests, for docs-as-code | M |
| ✅ | AI writing help in the editor: rephrase, shorten, summarise | M |
| ✅ | Translation drafts for a second language, always as a draft | M |
| ✅ | More MCP tools: page history, request approval, create a preview link | S |
| ✅ | Official support and a guide for rootless Podman | S |
| ✅ | Deploy templates for Coolify, Unraid, Proxmox LXC and Kubernetes (Helm) | M |

## v2.0: bigger pieces

| | Item | Effort |
|---|---|---|
| ✅ | Nested categories | L |
| ✅ | Inline comments on passages, for reviews | L |
| ✅ | Suggested changes also as a Git branch (`REVIEW_BRANCHES`) | L |
| ✅ | Optional semantic search (embeddings, local ones too) | L |
| ✅ | An API reference page from an OpenAPI file | L |
| ✅ | Search filters by project, version and language | M |
| ✅ | A glossary, with tooltips for its terms | M |
| ✅ | Offline reading as an installable web app (PWA) | M |
| ✅ | An embeddable search widget for other apps and sites | M |
| ✅ | An optional, anonymous comment with "Was this helpful?" | S |
| ✅ | PDF templates with your own branding (header, footer, logo) | M |
| ✅ | Crop, annotate and blur screenshots in the editor | M |
| ✅ | New blocks: steps, card grids, badges | M |
| ✅ | Export a project as EPUB or a Markdown zip | S |
| ✅ | Webhook formats for Microsoft Teams and Matrix | S |
| ✅ | Automatic off-site backups (S3 or SFTP) in the installer | M |
| ✅ | A `/metrics` endpoint for Prometheus | S |

## v2.1: a tidier admin

| | Item | Effort |
|---|---|---|
| ✅ | A dashboard as the admin's start page: recently edited, open approvals, search gaps, reviews due, quick actions | M |
| ✅ | Admin navigation as a grouped sidebar instead of eleven links in the header | M |
| ✅ | Action icons (edit, move, delete) only on hover | S |
| ✅ | Status chips in the page list (draft, live, approval open, scheduled), with last change and author | S |
| ✅ | Empty states with a clear next step | S |
| ✅ | Its own URL for every admin view, with breadcrumbs and a working Back button | M |
| ✅ | In-app confirmation dialogs instead of browser pop-ups, with Undo after a delete | M |
| ✅ | Skeleton loading states instead of empty areas | S |
| ✅ | Images in the editor as a collapsible side panel instead of a list above the text | S |
| ✅ | A status bar in the editor: word count, reading time, "saved a minute ago" | S |
| ✅ | Drafts kept in the browser while writing and offered back after a crash | S |

## v2.2: a better read

| | Item | Effort |
|---|---|---|
| ✅ | Click an image to enlarge it (lightbox with zoom) | S |
| ✅ | A reading-progress bar on long pages | S |
| ✅ | A "back to top" button | S |
| ✅ | Reader settings: text size and line width, remembered in the browser | S |
| ✅ | Nicer tables: striped rows, sticky header, horizontal scrolling on phones | S |
| ✅ | Previous/next as cards with category and a short excerpt | S |
| ✅ | Image captions from the image title, optional frame and shadow | S |
| ✅ | A home page header: large search field, tagline, optional cover image | M |
| ✅ | Category tiles with a short description and their top three pages | S |
| ✅ | "Recently updated" on the home page | S |
| ✅ | A calmer sidebar with category icons instead of capitals | S |
| ✅ | A friendlier 404 page with search and similar pages | S |
| ✅ | Typography: a clear heading scale, more white space, a choice of reading font | M |
| ✅ | A polished dark mode: contrast checked, bright screenshots dimmed slightly | S |
| ✅ | Gentle transitions, off under "reduce motion" | S |
| ✅ | Sign-in and setup pages in the instance's branding | S |
| ✅ | Mobile navigation as a drawer with search | S |

## v2.3: tools for power users

| | Item | Effort |
|---|---|---|
| ✅ | Content as one tree (project, category, page) instead of three narrow columns | L |
| ✅ | Drag and drop to sort and move | M |
| ✅ | Page properties in a right-hand sidebar in the editor | M |
| ✅ | A distraction-free full-screen writing mode | S |
| ✅ | A slash menu to insert blocks | M |
| ✅ | A floating formatting bar on text selection | M |
| ✅ | Split view in Markdown mode: text left, live preview right | M |
| ✅ | A keyboard-shortcut overview behind "?" | S |
| ✅ | Code blocks with a file-name header, line numbers and highlighted lines | M |
| ✅ | Link previews for internal links on hover | M |
| ✅ | "Recently read" and bookmarks for readers, in their own browser | S |
| ✅ | A filter field in the sidebar; expanded categories remembered | S |
| ✅ | Quick search (Ctrl+K) shows recent pages and actions before typing | S |
| ✅ | A project switcher in the header | S |
| ✅ | An announcement bar, set in the admin, dismissible for readers | S |
| ✅ | A footer with link columns and "Made with DocuWaves" (can be turned off) | S |
| ✅ | More branding with a live preview: background tone, corner radius, header style | M |
| ✅ | Ready-made themes to pick with one click | M |
| ✅ | Custom CSS for those who want it | S |
| ✅ | Icons from one consistent set for categories and projects, as an alternative to emoji | M |
| ✅ | An accessibility pass: focus rings, WCAG AA contrast, skip link, labels, an automated axe check in CI | M |
| ✅ | Admin and editor usable on tablets and phones | M |

## v3.0: found, written, read, run

In progress. More than 100 features and 50 improvements, in seven packages.

### A new face, and simpler to use

| | Item | Effort |
|---|---|---|
| ✅ | A palette taken from the logo, one set of tones for light and dark, shipped fonts | M |
| ✅ | Reading view: contents rail, one search, downloads in one menu, a home page with a face | L |
| ✅ | Admin area with a sidebar: five entries for the daily work, everything else under Settings | L |
| ✅ | Ctrl+K in the admin area: open any page, area or action by typing | M |
| ✅ | "New page" from anywhere, with the category made on the spot | M |
| ✅ | Editor: Save and Publish always in view, properties beside the text, project tools in one menu | M |

### Package 1: found by people, search engines and programs

| | Item | Effort |
|---|---|---|
| ✅ | Page properties: description, preview picture, noindex, further addresses | M |
| ✅ | Redirects from any old address, with wildcards | M |
| ✅ | `llms.txt` and `llms-full.txt`, for the site and per project; `AI_CRAWLERS=off` | M |
| ✅ | Every page as Markdown under its address plus `.md` | S |
| ✅ | JSON Feed next to every RSS feed | S |
| ✅ | OpenSearch with title suggestions, oEmbed cards, README badges, `security.txt` | M |
| ✅ | Sitemap with language alternates, split above 50,000 addresses | S |
| ✅ | Compressed answers, `304 Not Modified`, security headers on every answer | S |
| ✅ | Unknown frontmatter keys survive a save | S |
| ✅ | Content format 1.1, with a conformance case and linter checks | S |

### Package 2: more building blocks for writing

| | Item | Effort |
|---|---|---|
| ✅ | Folding text, and questions with answers that search engines read as such | M |
| ✅ | Columns, timelines, key figures, definitions, file trees, buttons | M |
| ✅ | Checklists that remember the reader's ticks | S |
| ✅ | Image galleries and before/after sliders | S |
| ✅ | YouTube, Vimeo and PeerTube videos that load only on click | S |
| ✅ | Tables and bar or line charts from CSV | M |
| ✅ | Callouts with their own title that can fold | S |
| ✅ | Terminal blocks that copy only the commands; added and removed code lines | S |
| ✅ | Keys and colour codes | S |
| ✅ | All blocks in the "/" menu, the cheat sheet, the static export and the EPUB | M |
| ✅ | Links to a tab and to h4 headings; diagram errors mark their line | S |

### Package 3: a better search

| | Item | Effort |
|---|---|---|
| ✅ | Exact phrases, words to leave out, and searching only titles, tags or code | M |
| ✅ | Hits lead to the section that says it | M |
| ✅ | Tags with an overview, all pages from A to Z | M |
| ✅ | Synonyms and pinned pages, edited in the admin area | M |
| ✅ | Related pages, and "Linked from" | M |
| ✅ | Search statistics and often searched words, opt-in | S |
| ✅ | Titles count more; umlauts and their spelling find the same | S |
| ✅ | More results on request, with category and date; recent searches | S |
| ✅ | Typo correction knows the glossary; similar gaps are one line | S |

### Package 4: comfortable reading

| | Item | Effort |
|---|---|---|
| ✅ | Copy a page as Markdown or ask an assistant about it; QR code | S |
| ✅ | Links to a marked passage | M |
| ✅ | Focus mode, high contrast, wider spacing | S |
| ✅ | Read aloud with the voices on the device | M |
| ✅ | Readers' own values in the examples | M |
| ✅ | Tick pages off, go on where you stopped, take bookmarks along | M |
| ✅ | Sort and filter tables, wrap long code, browse images | M |
| ✅ | Compare a page between two versions | M |
| ✅ | Images keep their place; contents follow more exactly; printouts list addresses; offline copies say their date | S |

### Package 5: quality of the content

| | Item | Effort |
|---|---|---|
| ✅ | A report per project: descriptions, headings, length, duplicates, notes, readability | L |
| ✅ | A score with its history | S |
| ✅ | Broken links with line and suggestion, one click to fix; links to drafts | M |
| ✅ | Missing and outdated translations | S |
| ✅ | Unused and very large images; uploads are scaled down and lose their location data | M |
| ✅ | Credentials found in texts, also right after saving | S |
| ✅ | The site's own writing rules | S |
| ✅ | Links follow a renamed page; deleting a linked page asks first | M |
| ✅ | The same checks in a pull request (`tools/docuwaves-lint --pages`) | M |

### Package 6: working together

| | Item | Effort |
|---|---|---|
| ✅ | Status, owner and expiry day of a page, for many pages at once too | M |
| ✅ | Duplicate a page, move it to another project | M |
| ✅ | A trash for deleted pages | M |
| ✅ | The site's own page templates | S |
| ✅ | Internal notes, `@name` in notes and comments | M |
| ✅ | A weekly e-mail, reminders for waiting approvals, e-mails in the site's look | M |
| ✅ | An editorial calendar to subscribe to | S |
| ✅ | Any two versions compared, changed words marked, own messages in the history | M |
| ✅ | Word import, pasting from Word and Google Docs, a glossary from CSV | L |

### Package 7: automation and operation

| | Item | Effort |
|---|---|---|
| ✅ | A REST API for scripts, more tools for AI assistants | L |
| ✅ | Webhooks per project and event, for feedback and searches without results, with retries, a history and a test | M |
| ✅ | A private project that opens with a password | M |
| ✅ | Page views, counted without anything about the reader | M |
| ✅ | Pages in other sites, a help window for one's own application | M |
| ✅ | Export as a Word document and as one HTML file | L |
| ✅ | Maintenance mode, `/ready`, own sessions, the log as CSV | M |
| ✅ | Diagnostics that say what to do and what takes up the space, more Prometheus values, warnings before tokens expire | M |
| ✅ | Unchanged pages are not read again at a sync; backend tests in a third of the time | S |
