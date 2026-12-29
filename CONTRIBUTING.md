# Contributing to DocuWaves

Contributions to DocuWaves itself are welcome — bug fixes, features, better
error messages, translations, documentation of the tool. If you run DocuWaves
and something annoys you, that's exactly the kind of thing worth opening an
issue about.

## Where to start

- [ROADMAP.md](ROADMAP.md) lists what is planned, phase by phase. Anything on
  it is fair game; say in its issue or in Discussions that you're on it.
- Issues labelled [`good first issue`](https://github.com/Syntaxlab-dev/DocuWaves/labels/good%20first%20issue)
  are small, self-contained and explain where in the code to look.
- Questions ("how do I...", "would this make sense...") belong in
  [Discussions](https://github.com/Syntaxlab-dev/DocuWaves/discussions)
  rather than in issues.

## Before you build something big

Open an issue first and describe what you have in mind. Not as a formality —
it's so you don't spend an evening on something that turns out to conflict with
how a part of the system is meant to work. Small fixes need no ceremony: just
open the pull request.

## Running it locally

You need Docker, or Python 3.15 and Node 26 (the versions CI and the image use).

```bash
git clone https://github.com/Syntaxlab-dev/DocuWaves.git
cd DocuWaves
cp .env.example .env
```

You don't need a content repo to develop against, and you don't need GitHub or
a token: started with `CONTENT_REPO_URL` blank — which is how `.env.example`
ships — DocuWaves creates a Git repository inside its data directory and
commits every save there. Set `CONTENT_REPO_URL` only when you want to test
the push path; a local bare repository is enough for that:

```bash
git init --bare /tmp/docuwaves-dev-content.git
# then in .env:
#   CONTENT_REPO_URL=file:///tmp/docuwaves-dev-content.git
```

Then either `docker compose up -d --build`, or run the two halves directly:

```bash
cd backend  && pip install -r requirements.txt && uvicorn app.main:app --reload
cd frontend && npm install && npm run dev    # proxies /api to localhost:8000
```

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest
```

They run against a content repo built in a temp directory, with no database
and no server, so the whole suite finishes in under a second. What they cover
is the set of rules that are easy to break without noticing: where an image
path is allowed to resolve to, what a slug becomes when it collides, which
language a reader falls back to, whether a frozen version refuses a write, and
which passage a search result shows.

They are not a complete suite, and a pull request doesn't need to add to them.
But if you're changing one of those rules, changing its test alongside is the
clearest way to say what you meant the new rule to be.

The frontend has two more:

```bash
cd frontend && npm test                          # unit tests, incl. the visual editor's round trip
cd frontend && npm run lint                      # oxlint
cd frontend && npm run build && npm run e2e      # a real browser against a real instance
```

The end-to-end tests (`frontend/e2e/`) start a throwaway DocuWaves from
`e2e/serve.sh` with an empty content repository, then do what a new operator
would: set the instance up, write and publish a page, read and search it,
rename and unpublish it, and open every admin panel. They need the backend's
dependencies on `python3` (or point `E2E_PYTHON` at a virtualenv's python) and
a Chromium for Playwright (`npx playwright install chromium`). A failure in CI
uploads the trace as an artifact; `npx playwright show-trace` replays it.

`npm run build` in `frontend/` type-checks the whole app. CI runs all of
these on every pull request, plus the content-format checks:

```bash
python -m pytest tools/docuwaves-lint   # the linter against spec/conformance/
```

## How the pieces fit together

[ARCHITECTURE.md](ARCHITECTURE.md) maps the code: which module does what,
and what happens on a page save from the editor to the Git commit. The short
version, worth knowing before you change anything:

- **The content repo is the source of truth, the database is not.** Every
  project, category, and page is a file in a Git repository. The database is a
  rebuildable index over those files, used for browsing and full-text search.
  Deleting the database loses nothing; it's rebuilt on the next start or sync.
- **`git_content_repo.py` is the only module that talks to Git.** Everything
  else reads and writes plain files in the local clone and lets that module
  handle commits, pushes, and conflicts. Please keep it that way.
- **Anything user-supplied that becomes a path gets slugified first.** Project,
  category, and page names all end up as directory and file names.
- **The file format is specified.** A change to what DocuWaves reads or
  writes in the content repository belongs in
  [spec/content-format.md](spec/content-format.md) and its conformance cases
  in the same pull request.
- **Raw SQL, no ORM**, and it has to work on both SQLite and PostgreSQL — see
  the placeholder handling in `db.py`.

## What a good pull request looks like

- One concern per pull request.
- Match the surrounding style. Comments in this codebase explain *why* something
  is the way it is, not what the line does — several of them exist because a bug
  was found the hard way, and they're there so it isn't reintroduced.
- Say in the description what you actually ran to convince yourself it works.
  "Built the container, uploaded an image, checked it appears on the public
  page" is worth more than a green checkmark.
- If you found something broken along the way that's unrelated to your change,
  mention it separately rather than fixing it in the same pull request.

## Trying the installer before a release

`installer/install.sh` installs the `stable` image by default, and that
tag only exists once there is a release. To try the installer from `main`
on a throwaway server:

```bash
curl -fsSL https://raw.githubusercontent.com/Syntaxlab-dev/DocuWaves/main/installer/install.sh | sudo sh -s -- --channel latest
```

CI already runs it on every pull request that touches it, on the runner
and inside a container of each supported distribution
(`.github/workflows/installer.yml`, `installer/tests/in-distro.sh`). What
CI cannot do is a real domain with a real certificate. Only a real server
tests that.

## Making a release

1. The pages that describe a not-yet-released feature carry
   `published: false`. Set it to `true` in the same pull request that
   prepares the release, and link them from the existing pages.
   Notes written by hand go into `.github/release-notes/v1.2.0.md`; the
   release page shows them above the list of pull requests.
2. Merge that pull request, then tag the merge commit:
   ```bash
   git tag -a v1.2.0 -m "DocuWaves 1.2.0" && git push origin v1.2.0
   ```
   A tag with a hyphen (`v1.2.0-rc.1`) is a pre-release. It does not move
   `stable`, and the GitHub release is marked as one.
3. The tag is all it takes. `docker-publish.yml` builds the images
   `1.2.0`, `1.2` and `stable`. `release.yml` creates the GitHub release with
   notes and attaches `install.sh` and its checksum. `docs.yml` freezes
   DocuWaves' own documentation as version 1.2 on docs.docuwaves.app.
4. `get.docuwaves.app` redirects to
   `https://github.com/Syntaxlab-dev/DocuWaves/releases/latest/download/install.sh`,
   so it serves the new installer without any change of its own.

## Reporting a bug

Include what you did, what you expected, and what happened instead — plus your
DocuWaves version (under **Diagnostics** in the admin area, or
`docuwaves version` on an installer setup), whether you're on SQLite or
Postgres, and whether you're behind a reverse proxy. That last one explains a
surprising share of login and redirect problems.

## Security

Found something with security impact? Please don't open a public issue — use
GitHub's private vulnerability reporting on this repository instead.

## License

By contributing you agree that your contribution is licensed under this
project's MIT license.
