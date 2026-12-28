"""Storage backend: SQLite by default (a single file under /data, zero
config -- matches the "easy to install" goal), or PostgreSQL when
DATABASE_URL is set. Unlike CachePanel (where the non-Postgres path is
flat JSON files), DocuWaves' content is inherently relational
(projects -> categories -> pages, plus full-text search), so BOTH backends
here are real SQL databases -- every store branches on is_postgres() and
writes each query twice (SQLite's `?` placeholders vs Postgres' `%s`,
and two different full-text-search strategies, see pages_store.py)
rather than hiding the difference behind a fake shared query layer.

get_connection() is used identically for both backends via
`with db.get_connection() as conn: ...` -- psycopg3's own Connection
already commits-and-closes as a context manager; _SqliteConnWrapper below
exists purely to make sqlite3.Connection behave the same way (its own
context manager only handles the transaction, never closes the
connection), so store code never has to care which backend it's talking
to beyond the one `if is_postgres():` branch.
"""

import logging
import sqlite3
from pathlib import Path

import psycopg

from app.settings import settings

log = logging.getLogger("docuwaves")


def is_postgres() -> bool:
    return bool(settings.database_url)


class _SqliteConnWrapper:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def __enter__(self) -> sqlite3.Connection:
        return self._conn

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()
        return False


def get_connection():
    if is_postgres():
        return psycopg.connect(settings.database_url)
    Path(settings.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.sqlite_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL lets readers carry on while a reindex writes, and busy_timeout makes
    # two writers WAIT for each other instead of the second one failing at
    # once with "database is locked" -- after its git commit already happened.
    # journal_mode is stored in the database file, so setting it again on
    # every connection is a no-op after the first.
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return _SqliteConnWrapper(conn)


_SQLITE_SCHEMA = [
    # Semantic search (services/semantic_search.py): one vector per chunk of
    # text, keyed by a hash of the model and the text -- so an unchanged
    # paragraph is never sent to the embeddings endpoint twice, a reindex
    # (which drops the content tables) costs no request at all, and a page
    # edit only re-embeds the chunk that changed. Not a content table: it is
    # expensive to rebuild, and a stale row is merely unused.
    """
    CREATE TABLE IF NOT EXISTS embeddings (
        hash TEXT PRIMARY KEY,
        vector BLOB NOT NULL,
        used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS auth (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        -- Which of viewer/editor/admin this account is. The DEFAULT is what
        -- migrates the single account this app used to have: the moment the
        -- column exists, the account that was already there is an admin, and
        -- no UPDATE is needed. See services/users_store.py for what the
        -- three roles mean and why there are three.
        role TEXT NOT NULL DEFAULT 'admin',
        created_at TEXT NOT NULL DEFAULT '',
        last_login_at TEXT NOT NULL DEFAULT '',
        -- The identity provider's `sub` this account is bound to after its
        -- first SSO sign-in; '' = never signed in via SSO. See routers/auth.py.
        oidc_subject TEXT NOT NULL DEFAULT '',
        -- E-mail notifications (services/mail_notifications.py): the
        -- address, and which events it wants, comma-separated. '' = none.
        email TEXT NOT NULL DEFAULT '',
        notify TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        client_ip TEXT NOT NULL,
        user_agent TEXT NOT NULL
    )
    """,
    # Signing one account out everywhere and pruning stale sessions both
    # filter on these; without them each is a scan of every session.
    "CREATE INDEX IF NOT EXISTS sessions_username ON sessions (username)",
    "CREATE INDEX IF NOT EXISTS sessions_last_seen ON sessions (last_seen_at)",
    # API tokens for the MCP endpoint (see services/api_tokens_store.py for
    # the full reasoning). Here rather than in the content repo on purpose:
    # everything else this app owns is a file in that repo because the repo
    # is the source of truth -- but the repo exists to be cloned, forked and
    # read in pull requests, and a credential must not be published by the
    # very thing that makes the repo useful. So it sits beside `auth` and
    # `sessions`, the other two tables holding state that exists nowhere
    # else, and like them it is NOT in _CONTENT_TABLES: a schema rebuild
    # never drops it.
    #
    # `token_hash` is SHA-256 of the whole `dwt_...` value, never the value.
    # `expires_at` is '' for "never" and an ISO date otherwise; `scope` is
    # 'read' or 'write'. Both are plain TEXT with no CHECK constraint, since
    # the store validates them and two backends' constraint syntax would be
    # one more thing to keep line-for-line identical.
    """
    CREATE TABLE IF NOT EXISTS api_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        token_hash TEXT UNIQUE NOT NULL,
        scope TEXT NOT NULL,
        expires_at TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        last_used_at TEXT NOT NULL DEFAULT '',
        -- A SYNC token's one project (services/docs_sync.py); '' otherwise.
        project_slug TEXT NOT NULL DEFAULT ''
    )
    """,
    # Every docs-as-code sync (services/docs_sync.py), the last 50 per
    # project: when, from which commit, what it did. Real state.
    """
    CREATE TABLE IF NOT EXISTS sync_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        ref TEXT NOT NULL DEFAULT '',
        author TEXT NOT NULL DEFAULT '',
        synced_at TEXT NOT NULL,
        added INTEGER NOT NULL DEFAULT 0,
        changed INTEGER NOT NULL DEFAULT 0,
        removed INTEGER NOT NULL DEFAULT 0,
        committed INTEGER NOT NULL DEFAULT 0
    )
    """,
    # name_i18n / description_i18n hold the per-language MAPPING a
    # `_project.yml` may spell its name with (see site_languages.py), as a
    # JSON object, or '' for the plain-string form every single-language
    # repo uses. It's stored verbatim rather than normalized into rows of
    # its own because it is two short strings that vary per language, not a
    # second entity: a project_names table would put a join on the path of
    # every homepage tile and every sidebar, to carry what the file already
    # holds as one mapping. `name` stays the DEFAULT language's value, so
    # every existing query (ORDER BY name included) reads as it always did.
    #
    # `image` is the optional cover, stored EXACTLY as the file spells it --
    # a relative path from the `_project.yml` it appears in ('' for the vast
    # majority that have none). Not the resolved URL: the file is the source
    # of truth, the admin form has to be able to show what it says, and
    # whether that path currently resolves to a real image is a question for
    # read time (content_assets.project_cover_url), not for index time.
    """
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        name_i18n TEXT NOT NULL DEFAULT '',
        slug TEXT UNIQUE NOT NULL,
        icon TEXT NOT NULL DEFAULT '',
        color TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        description_i18n TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        -- 1 = only signed-in accounts see it (see services/visibility.py).
        -- INTEGER on both backends so one comparison works everywhere.
        private INTEGER NOT NULL DEFAULT 0,
        -- 1 = nothing goes live without approval (services/page_review.py).
        review_required INTEGER NOT NULL DEFAULT 0,
        -- Docs-as-code: the `source:` mapping as JSON, '' for a project edited
        -- here (services/docs_sync.py).
        source TEXT NOT NULL DEFAULT ''
    )
    """,
    # `version` is the documentation version a row belongs to (see
    # content_versions.py): '' for a project that has no `_versions.yml` at
    # all -- so such a project keeps exactly one row per category/page and
    # (project, slug) is the same uniqueness it always had -- and otherwise
    # the version's directory name, 'current' for the working one. It is
    # part of the key rather than a filter because a frozen version holds
    # its OWN copy of every category and page: the same slug legitimately
    # exists once per version, and they are different rows describing
    # different files.
    """
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        name_i18n TEXT NOT NULL DEFAULT '',
        slug TEXT NOT NULL,
        version TEXT NOT NULL DEFAULT '',
        icon TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        parent TEXT NOT NULL DEFAULT '',
        UNIQUE(project_id, version, slug)
    )
    """,
    # One row per page PER LANGUAGE -- `installation.de.md` and
    # `installation.en.md` are two rows sharing one slug, which is what lets
    # a reader switch language and stay on the same page. `language` is ''
    # on an instance with no `languages:` configured, so such an install
    # still has exactly one row per page and (project, slug, '') is the same
    # uniqueness the old UNIQUE(project_id, slug) gave it.
    """
    CREATE TABLE IF NOT EXISTS pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        markdown_content TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        published INTEGER NOT NULL DEFAULT 0,
        -- The review note: who marked this page as checked, and on what
        -- date. Both '' for every page nobody has -- which is the normal
        -- state, and the only state on an instance that never uses it.
        -- Indexed here like every other frontmatter field, because it is
        -- one: the file in the content repo is where it actually lives.
        reviewed_by TEXT NOT NULL DEFAULT '',
        reviewed_at TEXT NOT NULL DEFAULT '',
        -- The review WORKFLOW (services/page_review.py): '' | pending |
        -- changes_requested, and whether proposed changes wait in _pending/.
        review_status TEXT NOT NULL DEFAULT '',
        has_pending INTEGER NOT NULL DEFAULT 0,
        -- The optional page properties (content_files.page_meta) as JSON,
        -- '' for a page that has none.
        meta TEXT NOT NULL DEFAULT '',
        -- What the row was read from (content_sync.py).
        stamp TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(project_id, version, slug, language)
    )
    """,
    # External-content FTS5 index -- content='pages' means the index stores
    # no page text of its own, just the search structures, and always reads
    # the real row via content_rowid=id; the three triggers below are what
    # SQLite's own FTS5 docs recommend for keeping such an index in sync
    # (there's no built-in "auto-sync" mode).
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
        title, markdown_content, content='pages', content_rowid='id'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS pages_fts_insert AFTER INSERT ON pages BEGIN
        INSERT INTO pages_fts(rowid, title, markdown_content) VALUES (new.id, new.title, new.markdown_content);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS pages_fts_delete AFTER DELETE ON pages BEGIN
        INSERT INTO pages_fts(pages_fts, rowid, title, markdown_content) VALUES ('delete', old.id, old.title, old.markdown_content);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS pages_fts_update AFTER UPDATE ON pages BEGIN
        INSERT INTO pages_fts(pages_fts, rowid, title, markdown_content) VALUES ('delete', old.id, old.title, old.markdown_content);
        INSERT INTO pages_fts(rowid, title, markdown_content) VALUES (new.id, new.title, new.markdown_content);
    END
    """,
    # Reader feedback: one row per "was this helpful?" answer.
    #
    # NOT in _CONTENT_TABLES, for the same reason api_tokens is not: a schema
    # rebuild reindexes the content repo, and this is not in the content repo.
    # It cannot be -- an anonymous reader's vote must not become a commit, and
    # a repo taking a write per click would be unusable. So it lives here with
    # the credentials and the tokens: operational data the instance owns, and
    # the one thing in this database that a backup of the volume is actually
    # needed for.
    #
    # The page is named by SLUG rather than by a foreign key to pages.id,
    # deliberately: those ids are reassigned on every full reindex, so a
    # numeric reference would silently repoint a page's votes at a different
    # page. The slug is what the URL says and what survives.
    #
    # `helpful` is 1/0 rather than a boolean, matching how the rest of this
    # schema stores flags across both backends.
    """
    CREATE TABLE IF NOT EXISTS page_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        helpful INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        -- The reader's optional note after the vote; '' for most.
        comment TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS page_feedback_page
        ON page_feedback (project_slug, page_slug)
    """,
    # Searches that found nothing, as a tally (services/search_gaps.py): the
    # words, never who searched. Real state like page_feedback -- not part of
    # the content index, never dropped by a rebuild.
    """
    CREATE TABLE IF NOT EXISTS search_gaps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        project_slug TEXT NOT NULL DEFAULT '',
        hits INTEGER NOT NULL DEFAULT 0,
        first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL,
        UNIQUE(query, language, project_slug)
    )
    """,
    # What the authors tell each other about a page (services/page_notes.py).
    """
    CREATE TABLE IF NOT EXISTS page_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        version TEXT NOT NULL DEFAULT '',
        author TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS page_notes_page ON page_notes (project_slug, page_slug, version)",
    # When something that happens every day or week last did
    # (services/team_mail.py), so a restart does not send it twice.
    """
    CREATE TABLE IF NOT EXISTS job_runs (
        name TEXT PRIMARY KEY,
        day TEXT NOT NULL
    )
    """,
    # What was told to other services and whether it arrived
    # (services/webhooks.py): the last few hundred, without the message.
    """
    CREATE TABLE IF NOT EXISTS webhook_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        at TEXT NOT NULL,
        target TEXT NOT NULL,
        event TEXT NOT NULL,
        subject TEXT NOT NULL DEFAULT '',
        ok INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        answer TEXT NOT NULL DEFAULT ''
    )
    """,
    # A password that opens one private project to readers without an account
    # (services/project_password.py). Not in _project.yml: that file is
    # cloned and read by people who are not meant to have it.
    """
    CREATE TABLE IF NOT EXISTS project_passwords (
        project_slug TEXT PRIMARY KEY,
        password_hash TEXT NOT NULL,
        changed_at TEXT NOT NULL
    )
    """,
    # How often a page was opened, per day (services/page_views.py). No
    # address, no account, no time of day.
    """
    CREATE TABLE IF NOT EXISTS page_views (
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        day TEXT NOT NULL,
        views INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (project_slug, page_slug, language, day)
    )
    """,
    "CREATE INDEX IF NOT EXISTS page_views_day ON page_views (day)",
    # Switches of the whole instance that are neither content nor an
    # environment variable (services/maintenance.py), as JSON.
    """
    CREATE TABLE IF NOT EXISTS instance_state (
        name TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    # How good a project's content was, day by day (services/quality.py).
    """
    CREATE TABLE IF NOT EXISTS quality_history (
        project_slug TEXT NOT NULL,
        day TEXT NOT NULL,
        score INTEGER NOT NULL,
        errors INTEGER NOT NULL,
        warnings INTEGER NOT NULL,
        PRIMARY KEY (project_slug, day)
    )
    """,
    # Searches that found something, per month (services/search_stats.py).
    # Like search_gaps: words only, and never dropped by a rebuild.
    """
    CREATE TABLE IF NOT EXISTS search_stats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        project_slug TEXT NOT NULL DEFAULT '',
        month TEXT NOT NULL,
        hits INTEGER NOT NULL DEFAULT 0,
        UNIQUE(query, language, project_slug, month)
    )
    """,
    # A preview link: one URL that shows one unpublished page to somebody
    # with no login here, until a date. See preview_links_store.py for what
    # this is and (at more length) what it deliberately is not.
    #
    # NOT in _CONTENT_TABLES, like api_tokens and page_feedback next to it:
    # a schema rebuild reindexes the content repo, and a credential is not
    # in the content repo -- it cannot be, since that repo exists to be
    # cloned and read.
    #
    # The page is named by SLUG, not by pages.id: those ids are reassigned
    # on every full reindex, so a numeric reference would silently repoint
    # an old link at a different page. Renaming a page therefore breaks the
    # preview links made before the rename, which is the safe direction --
    # a dead link, never a link to the wrong text.
    """
    CREATE TABLE IF NOT EXISTS preview_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token_hash TEXT UNIQUE NOT NULL,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        created_by TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS preview_links_page
        ON preview_links (project_slug, page_slug, version)
    """,
    # Two-factor sign-in (services/mfa_store.py). Like `auth` beside it this
    # is state that exists nowhere else -- a security key's public half, an
    # authenticator app's secret, the hashes of the recovery codes -- so none
    # of it is in _CONTENT_TABLES and none of it is ever dropped.
    """
    CREATE TABLE IF NOT EXISTS mfa_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        credential_id TEXT UNIQUE NOT NULL,
        public_key TEXT NOT NULL,
        sign_count INTEGER NOT NULL DEFAULT 0,
        transports TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        last_used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS mfa_keys_username ON mfa_keys (username)",
    """
    CREATE TABLE IF NOT EXISTS mfa_totp (
        username TEXT PRIMARY KEY,
        secret TEXT NOT NULL,
        confirmed INTEGER NOT NULL DEFAULT 0,
        last_step INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mfa_recovery_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS mfa_recovery_username ON mfa_recovery_codes (username)",
    # Scheduled publishing (services/scheduled_publish.py). Keyed by the
    # page's address like a preview link. Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS scheduled_publish (
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        publish_at TEXT NOT NULL,
        scheduled_by TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (project_slug, page_slug, language, version)
    )
    """,
    # Permissions per project (services/project_access.py): exceptions to
    # an account's role, keyed by project SLUG because ids belong to the
    # content index, which is rebuilt. Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS project_roles (
        username TEXT NOT NULL,
        project_slug TEXT NOT NULL,
        role TEXT NOT NULL,
        PRIMARY KEY (username, project_slug)
    )
    """,
    "CREATE INDEX IF NOT EXISTS project_roles_project ON project_roles (project_slug)",
    # What administrators did to the instance (services/admin_log.py).
    # Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS admin_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        at TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT '',
        address TEXT NOT NULL DEFAULT '',
        action TEXT NOT NULL,
        target TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
]

_POSTGRES_SCHEMA = [
    # See the SQLite schema above (services/semantic_search.py).
    """
    CREATE TABLE IF NOT EXISTS embeddings (
        hash TEXT PRIMARY KEY,
        vector BYTEA NOT NULL,
        used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS auth (
        id SERIAL PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        -- Which of viewer/editor/admin this account is. The DEFAULT is what
        -- migrates the single account this app used to have: the moment the
        -- column exists, the account that was already there is an admin, and
        -- no UPDATE is needed. See services/users_store.py for what the
        -- three roles mean and why there are three.
        role TEXT NOT NULL DEFAULT 'admin',
        created_at TEXT NOT NULL DEFAULT '',
        last_login_at TEXT NOT NULL DEFAULT '',
        -- The identity provider's `sub` this account is bound to after its
        -- first SSO sign-in; '' = never signed in via SSO. See routers/auth.py.
        oidc_subject TEXT NOT NULL DEFAULT '',
        -- E-mail notifications (services/mail_notifications.py): the
        -- address, and which events it wants, comma-separated. '' = none.
        email TEXT NOT NULL DEFAULT '',
        notify TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        client_ip TEXT NOT NULL,
        user_agent TEXT NOT NULL
    )
    """,
    # Signing one account out everywhere and pruning stale sessions both
    # filter on these; without them each is a scan of every session.
    "CREATE INDEX IF NOT EXISTS sessions_username ON sessions (username)",
    "CREATE INDEX IF NOT EXISTS sessions_last_seen ON sessions (last_seen_at)",
    # See the SQLite block above for what this table is and why it lives in
    # the database rather than in the content repo.
    """
    CREATE TABLE IF NOT EXISTS api_tokens (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        token_hash TEXT UNIQUE NOT NULL,
        scope TEXT NOT NULL,
        expires_at TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        last_used_at TEXT NOT NULL DEFAULT '',
        -- A SYNC token's one project (services/docs_sync.py); '' otherwise.
        project_slug TEXT NOT NULL DEFAULT ''
    )
    """,
    # Every docs-as-code sync (services/docs_sync.py), the last 50 per
    # project: when, from which commit, what it did. Real state.
    """
    CREATE TABLE IF NOT EXISTS sync_runs (
        id SERIAL PRIMARY KEY,
        project_slug TEXT NOT NULL,
        ref TEXT NOT NULL DEFAULT '',
        author TEXT NOT NULL DEFAULT '',
        synced_at TEXT NOT NULL,
        added INTEGER NOT NULL DEFAULT 0,
        changed INTEGER NOT NULL DEFAULT 0,
        removed INTEGER NOT NULL DEFAULT 0,
        committed INTEGER NOT NULL DEFAULT 0
    )
    """,
    # See the SQLite block above for what name_i18n / language / version /
    # image are and why they are shaped this way -- the two schemas stay
    # line-for-line comparable on purpose.
    """
    CREATE TABLE IF NOT EXISTS projects (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        name_i18n TEXT NOT NULL DEFAULT '',
        slug TEXT UNIQUE NOT NULL,
        icon TEXT NOT NULL DEFAULT '',
        color TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        description_i18n TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        -- 1 = only signed-in accounts see it (see services/visibility.py).
        -- INTEGER on both backends so one comparison works everywhere.
        private INTEGER NOT NULL DEFAULT 0,
        -- 1 = nothing goes live without approval (services/page_review.py).
        review_required INTEGER NOT NULL DEFAULT 0,
        -- Docs-as-code: the `source:` mapping as JSON, '' for a project edited
        -- here (services/docs_sync.py).
        source TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS categories (
        id SERIAL PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        name_i18n TEXT NOT NULL DEFAULT '',
        slug TEXT NOT NULL,
        version TEXT NOT NULL DEFAULT '',
        icon TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        parent TEXT NOT NULL DEFAULT '',
        UNIQUE(project_id, version, slug)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pages (
        id SERIAL PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        markdown_content TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        published BOOLEAN NOT NULL DEFAULT FALSE,
        -- See the SQLite table above: the page's review note, indexed from
        -- its frontmatter like every other field on it.
        reviewed_by TEXT NOT NULL DEFAULT '',
        reviewed_at TEXT NOT NULL DEFAULT '',
        -- The review WORKFLOW (services/page_review.py): '' | pending |
        -- changes_requested, and whether proposed changes wait in _pending/.
        review_status TEXT NOT NULL DEFAULT '',
        has_pending INTEGER NOT NULL DEFAULT 0,
        -- The optional page properties (content_files.page_meta) as JSON,
        -- '' for a page that has none.
        meta TEXT NOT NULL DEFAULT '',
        -- What the row was read from (content_sync.py).
        stamp TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(project_id, version, slug, language)
    )
    """,
    # No triggers/materialized tsvector column here -- to_tsvector() is
    # computed live in pages_store.py's search query instead (see that
    # module's own docstring for why: simpler, and fast enough at the
    # scale a self-hosted docs tool actually runs at).
    "CREATE INDEX IF NOT EXISTS pages_project_idx ON pages(project_id)",
    # Reader feedback: one row per "was this helpful?" answer.
    #
    # NOT in _CONTENT_TABLES, for the same reason api_tokens is not: a schema
    # rebuild reindexes the content repo, and this is not in the content repo.
    # It cannot be -- an anonymous reader's vote must not become a commit, and
    # a repo taking a write per click would be unusable. So it lives here with
    # the credentials and the tokens: operational data the instance owns, and
    # the one thing in this database that a backup of the volume is actually
    # needed for.
    #
    # The page is named by SLUG rather than by a foreign key to pages.id,
    # deliberately: those ids are reassigned on every full reindex, so a
    # numeric reference would silently repoint a page's votes at a different
    # page. The slug is what the URL says and what survives.
    #
    # `helpful` is 1/0 rather than a boolean, matching how the rest of this
    # schema stores flags across both backends.
    """
    CREATE TABLE IF NOT EXISTS page_feedback (
        id SERIAL PRIMARY KEY,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        helpful INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        -- The reader's optional note after the vote; '' for most.
        comment TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS page_feedback_page
        ON page_feedback (project_slug, page_slug)
    """,
    # See the SQLite schema above (services/search_gaps.py).
    """
    CREATE TABLE IF NOT EXISTS search_gaps (
        id SERIAL PRIMARY KEY,
        query TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        project_slug TEXT NOT NULL DEFAULT '',
        hits INTEGER NOT NULL DEFAULT 0,
        first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL,
        UNIQUE(query, language, project_slug)
    )
    """,
    # What the authors tell each other about a page (services/page_notes.py).
    """
    CREATE TABLE IF NOT EXISTS page_notes (
        id SERIAL PRIMARY KEY,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        version TEXT NOT NULL DEFAULT '',
        author TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS page_notes_page ON page_notes (project_slug, page_slug, version)",
    # When something that happens every day or week last did
    # (services/team_mail.py), so a restart does not send it twice.
    """
    CREATE TABLE IF NOT EXISTS job_runs (
        name TEXT PRIMARY KEY,
        day TEXT NOT NULL
    )
    """,
    # What was told to other services and whether it arrived
    # (services/webhooks.py): the last few hundred, without the message.
    """
    CREATE TABLE IF NOT EXISTS webhook_log (
        id SERIAL PRIMARY KEY,
        at TEXT NOT NULL,
        target TEXT NOT NULL,
        event TEXT NOT NULL,
        subject TEXT NOT NULL DEFAULT '',
        ok INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        answer TEXT NOT NULL DEFAULT ''
    )
    """,
    # A password that opens one private project to readers without an account
    # (services/project_password.py). Not in _project.yml: that file is
    # cloned and read by people who are not meant to have it.
    """
    CREATE TABLE IF NOT EXISTS project_passwords (
        project_slug TEXT PRIMARY KEY,
        password_hash TEXT NOT NULL,
        changed_at TEXT NOT NULL
    )
    """,
    # How often a page was opened, per day (services/page_views.py). No
    # address, no account, no time of day.
    """
    CREATE TABLE IF NOT EXISTS page_views (
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        day TEXT NOT NULL,
        views INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (project_slug, page_slug, language, day)
    )
    """,
    "CREATE INDEX IF NOT EXISTS page_views_day ON page_views (day)",
    # Switches of the whole instance that are neither content nor an
    # environment variable (services/maintenance.py), as JSON.
    """
    CREATE TABLE IF NOT EXISTS instance_state (
        name TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    # How good a project's content was, day by day (services/quality.py).
    """
    CREATE TABLE IF NOT EXISTS quality_history (
        project_slug TEXT NOT NULL,
        day TEXT NOT NULL,
        score INTEGER NOT NULL,
        errors INTEGER NOT NULL,
        warnings INTEGER NOT NULL,
        PRIMARY KEY (project_slug, day)
    )
    """,
    # Searches that found something, per month (services/search_stats.py).
    # Like search_gaps: words only, and never dropped by a rebuild.
    """
    CREATE TABLE IF NOT EXISTS search_stats (
        id SERIAL PRIMARY KEY,
        query TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        project_slug TEXT NOT NULL DEFAULT '',
        month TEXT NOT NULL,
        hits INTEGER NOT NULL DEFAULT 0,
        UNIQUE(query, language, project_slug, month)
    )
    """,
    # See the SQLite schema above for what a preview link is and why it lives
    # here rather than in the content repo.
    """
    CREATE TABLE IF NOT EXISTS preview_links (
        id SERIAL PRIMARY KEY,
        token_hash TEXT UNIQUE NOT NULL,
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        created_by TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS preview_links_page ON preview_links (project_slug, page_slug, version)",
    # Two-factor sign-in (services/mfa_store.py). Like `auth` beside it this
    # is state that exists nowhere else -- a security key's public half, an
    # authenticator app's secret, the hashes of the recovery codes -- so none
    # of it is in _CONTENT_TABLES and none of it is ever dropped.
    """
    CREATE TABLE IF NOT EXISTS mfa_keys (
        id SERIAL PRIMARY KEY,
        username TEXT NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        credential_id TEXT UNIQUE NOT NULL,
        public_key TEXT NOT NULL,
        sign_count INTEGER NOT NULL DEFAULT 0,
        transports TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        last_used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS mfa_keys_username ON mfa_keys (username)",
    """
    CREATE TABLE IF NOT EXISTS mfa_totp (
        username TEXT PRIMARY KEY,
        secret TEXT NOT NULL,
        confirmed INTEGER NOT NULL DEFAULT 0,
        last_step INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mfa_recovery_codes (
        id SERIAL PRIMARY KEY,
        username TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        used_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS mfa_recovery_username ON mfa_recovery_codes (username)",
    # Scheduled publishing (services/scheduled_publish.py). Keyed by the
    # page's address like a preview link. Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS scheduled_publish (
        project_slug TEXT NOT NULL,
        page_slug TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        publish_at TEXT NOT NULL,
        scheduled_by TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (project_slug, page_slug, language, version)
    )
    """,
    # Permissions per project (services/project_access.py): exceptions to
    # an account's role, keyed by project SLUG because ids belong to the
    # content index, which is rebuilt. Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS project_roles (
        username TEXT NOT NULL,
        project_slug TEXT NOT NULL,
        role TEXT NOT NULL,
        PRIMARY KEY (username, project_slug)
    )
    """,
    "CREATE INDEX IF NOT EXISTS project_roles_project ON project_roles (project_slug)",
    # What administrators did to the instance (services/admin_log.py).
    # Real state, never dropped.
    """
    CREATE TABLE IF NOT EXISTS admin_log (
        id SERIAL PRIMARY KEY,
        at TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT '',
        address TEXT NOT NULL DEFAULT '',
        action TEXT NOT NULL,
        target TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
]


# Every column the content index must have to be the CURRENT shape. Checked
# rather than version-stamped: the schema above is the single source of
# truth, and a stamp is one more thing that can disagree with it.
_REQUIRED_COLUMNS = {
    "projects": {"name_i18n", "description_i18n", "image"},
    "categories": {"name_i18n", "version", "image", "parent"},
    "pages": {"language", "version", "reviewed_by", "reviewed_at", "meta"},
}

# Only the content index is ever rebuilt. `auth`, `sessions`, `api_tokens`,
# `page_feedback`, `preview_links`, `project_roles`, `admin_log`, `scheduled_publish` and the `mfa_*` tables are real state that exists nowhere else
# (the admin's password hash, live logins, the credentials handed to an AI
# assistant, readers' votes, the links people were sent) -- none of them is
# in this list and none is ever dropped. That is the whole difference between
# them and the three below: dropping a content table costs one reindex from
# files that are still on disk, while dropping one of those would destroy
# something no reindex could bring back.
_CONTENT_TABLES = ["pages", "categories", "projects"]

_SQLITE_FTS_OBJECTS = [
    "DROP TRIGGER IF EXISTS pages_fts_insert",
    "DROP TRIGGER IF EXISTS pages_fts_delete",
    "DROP TRIGGER IF EXISTS pages_fts_update",
    "DROP TABLE IF EXISTS pages_fts",
]


def _table_columns(conn, table: str) -> set[str]:
    """Empty set for a table that doesn't exist yet (both backends), which
    is exactly what a fresh install looks like."""
    if is_postgres():
        rows = conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = %s",
            (table,),
        ).fetchall()
        return {r[0] for r in rows}
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _rebuild_content_index(conn) -> None:
    """Drops the projects/categories/pages tables (and SQLite's FTS index
    over them) so the CREATE TABLE statements above can lay them out afresh.

    This is the whole migration story, on purpose: these tables hold nothing
    that isn't already in the content repo's files -- they are documented
    everywhere in this codebase as a rebuildable INDEX (see content_sync.py)
    -- so recreating them costs one reindex of files that are already on
    disk, while an ALTER-by-ALTER migration would have to hand-write SQLite's
    12-step table rebuild for the changed UNIQUE constraint anyway, twice
    (once per backend), and get the back-filled values right by hand.

    Startup runs this, then repopulates from the working clone in the very
    same lifespan (main.py), so an existing deployment starting the new
    image needs no manual step and never serves an emptied index."""
    log.warning("Rebuilding the content index for the current schema (projects/categories/pages, from the content repo).")
    if is_postgres():
        for table in _CONTENT_TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        return
    # SQLite: the FTS triggers reference `pages`, so they and the FTS table
    # go first -- dropping the table out from under a trigger leaves the
    # trigger behind, and the next INSERT then fails on a missing table.
    for statement in _SQLITE_FTS_OBJECTS:
        conn.execute(statement)
    for table in _CONTENT_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


# Columns added to a table that already exists and must NEVER be dropped to
# get them. The content index is rebuilt instead of migrated (see
# _rebuild_content_index) precisely because it holds nothing that isn't in
# the repo -- `auth` is the opposite case: it holds the password hashes, and
# dropping it to add a column would lock every user out of their own
# instance.
#
# Every entry is ADDITIVE and carries a DEFAULT, which is what lets the
# migration be one ALTER per missing column with no data step after it: the
# rows that already exist get the default, and for `role` that default is
# exactly right -- the account that predates roles is the admin.
_ADDED_COLUMNS = {
    "projects": {
        "private": "INTEGER NOT NULL DEFAULT 0",
        "review_required": "INTEGER NOT NULL DEFAULT 0",
        "source": "TEXT NOT NULL DEFAULT ''",
    },
    "api_tokens": {
        "project_slug": "TEXT NOT NULL DEFAULT ''",
    },
    "page_feedback": {
        "comment": "TEXT NOT NULL DEFAULT ''",
    },
    "pages": {
        "review_status": "TEXT NOT NULL DEFAULT ''",
        "has_pending": "INTEGER NOT NULL DEFAULT 0",
        # What the row was read from (content_sync.py); '' = read it again.
        "stamp": "TEXT NOT NULL DEFAULT ''",
    },
    "auth": {
        "role": "TEXT NOT NULL DEFAULT 'admin'",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "last_login_at": "TEXT NOT NULL DEFAULT ''",
        "oidc_subject": "TEXT NOT NULL DEFAULT ''",
        "email": "TEXT NOT NULL DEFAULT ''",
        "notify": "TEXT NOT NULL DEFAULT ''",
    },
}


def _add_missing_columns(conn) -> None:
    """Brings a pre-existing table up to the current shape, one ALTER TABLE
    ADD COLUMN at a time.

    Checked against the live column list rather than written as `ADD COLUMN
    IF NOT EXISTS`: SQLite has no such clause, and one code path that works
    on both backends is worth more than the shorter statement on one of
    them. A fresh install has no missing columns here -- the CREATE TABLE
    statements above already have them -- so this is a no-op except on the
    upgrade it exists for."""
    for table, columns in _ADDED_COLUMNS.items():
        existing = _table_columns(conn, table)
        if not existing:
            continue  # the table isn't there yet; CREATE TABLE will make it whole
        for column, ddl in columns.items():
            if column in existing:
                continue
            log.warning("Adding column %s.%s", table, column)
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_schema() -> None:
    """Called once at startup (see main.py's lifespan) for BOTH backends --
    unlike CachePanel, where this was a Postgres-only no-op, DocuWaves
    always has a real schema to create (SQLite included)."""
    with get_connection() as conn:
        for table, required in _REQUIRED_COLUMNS.items():
            columns = _table_columns(conn, table)
            # Empty = the table isn't there at all (fresh install): nothing
            # to migrate, the CREATE statements below do the work.
            if columns and not required <= columns:
                _rebuild_content_index(conn)
                break
        for statement in (_POSTGRES_SCHEMA if is_postgres() else _SQLITE_SCHEMA):
            conn.execute(statement)
        # After the CREATEs, so a fresh install has its tables to inspect,
        # and an existing one is measured against the shape they describe.
        _add_missing_columns(conn)
