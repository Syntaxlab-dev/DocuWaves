---
order: 0
published: true
title: Environment variables
---

Everything DocuWaves reads from the environment. All of them are optional; the only one you will normally set is `CONTENT_REPO_URL` and its credential.

One contract runs through the whole list: **blank means the default, and for a feature it means off.** No variable has to be set to keep something working.

## Content repository

| Variable | Default | Purpose |
|---|---|---|
| `CONTENT_REPO_URL` | *(empty — feature off)* | The Git remote holding your Markdown content. Blank is allowed: the application starts, the public site is empty, and the admin area shows **No content repo connected** instead of an editor |
| `CONTENT_REPO_TOKEN` | *(empty)* | Push token, for an `https://` content repo URL. Spliced into the remote URL at push time and never logged |
| `CONTENT_REPO_SSH_KEY` | *(empty)* | Private deploy key, for a `git@` or `ssh://` URL. Written to `/data/content_repo_ssh_key` with `0600` permissions and used through `GIT_SSH_COMMAND` |
| `CONTENT_REPO_BRANCH` | `main` | The branch to track |
| `CONTENT_REPO_PATH` | `/data/content-repo` | Where the working clone lives inside the container |
| `CONTENT_REPO_SYNC_INTERVAL_SECONDS` | `300` | How often the background job pulls and reindexes. There is also a **Sync now** button |
| `REVIEW_BRANCHES` | off | `on`: every proposal waiting for approval is also kept as a branch `docuwaves/proposal/...` and pushed, so it can be reviewed as a pull request. See [Approval before publishing](/p/docuwaves/pages/approval-before-publishing) |

Set exactly one of `CONTENT_REPO_TOKEN` and `CONTENT_REPO_SSH_KEY`, matching the URL's scheme. Which mechanism is used is decided by the URL, not by which variable you filled in.

## Database

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | *(empty — SQLite)* | PostgreSQL connection string. Filling it in switches every store to Postgres — see [PostgreSQL](/p/docuwaves/pages/postgresql) |
| `SQLITE_PATH` | `/data/docuwaves.db` | Where the SQLite index file lives. Unused when `DATABASE_URL` is set |

## Addresses

| Variable | Default | Purpose |
|---|---|---|
| `PUBLIC_BASE_URL` | *(empty — auto-detected)* | The address readers use, e.g. `https://docs.example.com`. An **override** for what the application works out from `X-Forwarded-Proto` / `X-Forwarded-Host` and the `Host` header |

It must be an absolute `http://` or `https://` URL. A trailing slash is stripped, and anything that is not an absolute URL — a bare hostname, say — is **ignored** in favour of the auto-detected address, because a canonical tag pointing at `docs.example.com/p/x` is one no crawler can fetch. See [Behind a reverse proxy](/p/docuwaves/pages/behind-a-reverse-proxy).

## Crawlers and security contact

| Variable | Default | Purpose |
|---|---|---|
| `AI_CRAWLERS` | `on` | `off` asks the known AI crawlers in `robots.txt` to stay away and turns off `/llms.txt` and `/llms-full.txt` |
| `SECURITY_CONTACT` | *(empty)* | E-mail address or `https://` link for security reports, published at `/.well-known/security.txt`. Several are separated by commas |

See [For search engines and other programs](/p/docuwaves/pages/for-search-engines-and-other-programs).

## Single sign-on

| Variable | Default | Purpose |
|---|---|---|
| `OIDC_ISSUER_URL` | *(empty — SSO off)* | Your identity provider's base issuer URL. A trailing slash is stripped. Discovery is fetched from `{issuer}/.well-known/openid-configuration` |
| `OIDC_CLIENT_ID` | *(empty)* | OIDC client id |
| `OIDC_CLIENT_SECRET` | *(empty)* | OIDC client secret |
| `OIDC_PROVIDER_NAME` | `authentik` | The label on the login button — "Sign in with authentik". Cosmetic only |

See [Single sign-on](/p/docuwaves/pages/single-sign-on).

## The documentation chat

| Variable | Default | Purpose |
|---|---|---|
| `CHAT_API_BASE` | *(empty — chat off)* | Base URL of an **OpenAI-compatible** endpoint, i.e. one that answers `POST {base}/chat/completions`. A local Ollama is `http://host:11434/v1` |
| `CHAT_MODEL` | *(empty)* | The model name to ask for, e.g. `llama3.1:8b` |
| `CHAT_MAX_CONCURRENT` | `4` | How many chat questions may wait on the model at once; more get "busy, try again" |
| `CHAT_API_KEY` | *(empty)* | Sent as `Authorization: Bearer`. A local server usually ignores it, but it must be non-empty for the feature to count as configured |

All three or none: half a configuration would be a chat box that fails on
every question, so the feature stays off until the third is filled in. An
instance that sets none of them makes no request to any model, ever. See
[The documentation chat](/p/docuwaves/pages/the-documentation-chat).

## Search by meaning

| Variable | Default | Purpose |
|---|---|---|
| `EMBEDDINGS_API_BASE` | *(empty — off)* | Base URL of an **OpenAI-compatible** embeddings endpoint, i.e. one that answers `POST {base}/embeddings`. A local Ollama is `http://host:11434/v1` |
| `EMBEDDINGS_MODEL` | *(empty)* | The embedding model, e.g. `nomic-embed-text` |
| `EMBEDDINGS_API_KEY` | *(empty)* | Sent as `Authorization: Bearer` when set. A local server usually needs none |

Off until both the base and the model are set. See
[Search by meaning](/p/docuwaves/pages/search-by-meaning).

## Webhooks

| Variable | Default | Purpose |
|---|---|---|
| `WEBHOOK_URLS` | *(empty — off)* | Discord, Slack, Microsoft Teams, Matrix or JSON endpoints to notify, comma-separated. `#project=…&events=…` at the end narrows one down |
| `WEBHOOK_EVENTS` | `published` | Which of `published`, `updated`, `unpublished`, `review_requested`, `review_decided`, `feedback`, `search_gap` to send |
| `WEBHOOK_SECRET` | *(empty)* | Signs JSON deliveries with HMAC-SHA256 |

See [Webhooks](/p/docuwaves/pages/webhooks).

## E-mail

| Variable | Default | Purpose |
|---|---|---|
| `SMTP_HOST` | *(empty — off)* | The SMTP server notifications are sent through |
| `SMTP_PORT` | *587, 465 or 25* | Defaults to the usual port for `SMTP_SECURITY` |
| `SMTP_SECURITY` | `starttls` | `starttls`, `ssl` or `none` |
| `SMTP_TLS_SERVER_NAME` | *the host* | The name the certificate is checked against, when `SMTP_HOST` is an internal address |
| `SMTP_USERNAME` | *(empty)* | Sign in to the SMTP server; no sign-in when empty |
| `SMTP_PASSWORD` | *(empty)* | The password for `SMTP_USERNAME` |
| `SMTP_FROM` | `SMTP_USERNAME` | The sender, e.g. `DocuWaves <docs@example.com>` |

See [E-mail notifications](/p/docuwaves/pages/e-mail-notifications).

## Search

| Variable | Default | Purpose |
|---|---|---|
| `FEEDBACK_COMMENTS` | `on` | The optional note after "Was this page helpful?", read by editors under **Insights**. `off` keeps the thumbs only. See [Reader feedback](/p/docuwaves/pages/reader-feedback-and-link-checking#was-this-page-helpful) |
| `SEARCH_GAPS` | `on` | The anonymous tally of searches that found nothing, under **Insights**. `off` writes nothing. See [Reader feedback](/p/docuwaves/pages/reader-feedback-and-link-checking#what-readers-searched-for-and-did-not-find) |
| `SEARCH_STATS` | `off` | `on` counts searches that found something as well, for the statistics and **Often searched**. See [Reader feedback](/p/docuwaves/pages/reader-feedback-and-link-checking#what-readers-searched-for-and-found) |
| `PAGE_VIEWS` | `off` | `on` counts how often each page is opened, per day and without anything about the reader. See [Analytics](/p/docuwaves/pages/analytics) |
| `SEARCH_WIDGET_ORIGINS` | `*` | Which other websites may use the [search widget](/p/docuwaves/pages/a-search-box-on-your-own-website): `*` any, `off` none, or a comma-separated list of origins |

## Updates

| Variable | Default | Purpose |
|---|---|---|
| `UPDATE_CHECK` | `on` | Ask GitHub once a day whether a newer release exists, and tell admins. `off` sends nothing. See [Backups and updates](/p/docuwaves/pages/backups-and-updates#knowing-when-there-is-an-update) |

## Monitoring

| Variable | Default | Purpose |
|---|---|---|
| `METRICS_TOKEN` | *(empty — off)* | Turns on `/metrics` for Prometheus, for a scraper that sends this token as a bearer. See [Monitoring with Prometheus](/p/docuwaves/pages/monitoring-with-prometheus) |

## Behind several proxies

| Variable | Default | Purpose |
|---|---|---|
| `CLIENT_IP_HEADER` | *(empty)* | Which header carries the reader's real address when there is **more than one** proxy in front of DocuWaves (e.g. `CF-Connecting-IP` behind Cloudflare and nginx). Feeds the rate limits on sign-in, the chat, page feedback and the search tally. Behind a single reverse proxy leave it empty |

## First-run setup

| Variable | Default | Purpose |
|---|---|---|
| `SETUP_TOKEN` | *(empty — no code)* | A setup code the first-run screen asks for before it creates the first account. Without it, whoever opens a fresh instance first becomes its administrator. The installer sets a random one and prints it. While it is set, a first SSO sign-in cannot create the first account. It has no effect once an account exists, so you can remove it then. See [The first run](/p/docuwaves/pages/the-first-run) |

## Sessions

| Variable | Default | Purpose |
|---|---|---|
| `SESSION_SECRET_PATH` | `/data/.session_secret` | Where the session cookie signing key is stored |
| `SESSION_COOKIE_SECURE` | *(on when `PUBLIC_BASE_URL` is https)* | Send the admin session cookie over HTTPS only. Set `true` behind an HTTPS proxy if the address is auto-detected |

The key is generated on first run and written with `0600` permissions. It lives in a file rather than in an environment variable so it never ends up in a `docker-compose.yml` or `.env` that gets shared or committed — and it is persisted rather than regenerated so a container restart does not log every browser out.

This one is real but is **not** listed in `.env.example`. You will not normally need it; it exists so the path can be moved if `/data` is laid out differently.

## Not read by DocuWaves

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_PASSWORD` | `changeme` | Consumed by `docker-compose.yml` to configure the optional Postgres container. The application never reads it — it reads the password out of `DATABASE_URL` |

If you use Postgres, the two have to agree.
