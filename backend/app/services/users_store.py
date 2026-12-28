"""The accounts that may open the editing UI, and what each of them may do.

This replaces the single-account store this app shipped with. That store's
docstring said multi-user was "not worth pre-building here before anyone has
asked for it", which was right at the time and is why the migration is as
small as it is: one table gained three columns, and the account that already
existed became the first admin.

FOUR ROLES

    reader   reads the documentation, including PRIVATE projects (see
             services/visibility.py), on the public site. Never the admin
             area: no drafts, no history, nothing about how the docs are
             made. This is the colleague who should read the internal docs.
    viewer   reads the admin area: drafts, page history, which translations
             exist. Changes nothing. This is the reviewer -- the person who
             is asked whether a page is correct and who should not be able
             to "just fix" it in passing.
    editor   everything about the documentation: projects, categories,
             pages, images, versions, review notes, preview links.
    admin    the above, plus the instance itself: other accounts, API
             tokens, branding, diagnostics and the export.

The line between editor and admin is not seniority, it is blast radius. An
editor can rewrite every page and that is recoverable from the git history;
an admin can hand out a credential, change what the site claims to be, and
download the whole instance. Those are different mistakes.

NO "DEACTIVATED" STATE. Removing somebody's access is deleting their
account, and their sessions go with it. A disabled-but-present account is a
second way to say no that has to be checked at every gate that already
checks the first one, and on an instance with a handful of accounts it buys
nothing. Nothing is lost by deleting: the content repo attributes commits by
NAME, so everything that person wrote keeps their name on it, forever, with
no row in this table required.

WHY THERE IS A READER ACCOUNT NOW. This docstring used to say there would
never be one, because the documentation was public and a login for reading
would be a login for a site that has none. Private projects changed the
premise: a project can now be readable by signed-in accounts only, and
somebody who should read it without seeing drafts needs an account that is
exactly that. Showing ONE unpublished page to somebody without any account
is still what a preview link is for (see preview_links_store.py).

bcrypt hashes are stored as-is -- a bcrypt hash is designed to be safe to
store (one-way, salted, deliberately slow to brute-force).
"""

import hashlib

import bcrypt

from datetime import datetime, timezone

from app.services import db

READER = "reader"
VIEWER = "viewer"
EDITOR = "editor"
ADMIN = "admin"
# Least to most powerful -- the order IS the meaning (see rank()).
ROLES = (READER, VIEWER, EDITOR, ADMIN)

# The role an account gets when nothing says otherwise -- which is the case
# for exactly one account, the one that existed before roles did, and it has
# to be admin or the upgrade locks its owner out of their own instance. It
# is also the DEFAULT of the database column, so the migration needs no
# UPDATE at all: the value is right the moment the column exists.
DEFAULT_ROLE = ADMIN

_USERNAME_MAX_LENGTH = 60
MIN_PASSWORD_LENGTH = 8

# bcrypt hashes at most the first 72 bytes of a password -- the algorithm's
# own limit, not a library choice. bcrypt 4.x truncated silently; 5.0 raises
# instead, which would turn an upgrade into a lockout for anyone whose
# passphrase is longer (their stored hash IS of the first 72 bytes, and
# checkpw() would raise rather than compare). So do explicitly what 4.x did
# implicitly, at the one boundary where a password becomes bytes.
# Truncating the ENCODED bytes rather than the string is what reproduces the
# old behaviour exactly, mid-character or not -- slicing characters instead
# would silently invalidate every non-ASCII password ever set here.
_BCRYPT_MAX_BYTES = 72


def _password_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def _hash(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("utf-8")


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_role(role: str) -> str:
    """A role this app knows, or the least powerful one. Unknown values
    resolve DOWN, never up: a hand-edited row saying `role: superuser` must
    not be read as more than admin, and a typo must not silently grant
    anything."""
    return role if role in ROLES else READER


def rank(role: str) -> int:
    """Position from least (reader) to most powerful (admin). A role change
    to a lower rank signs the account out (routers/users.py)."""
    return ROLES.index(normalize_role(role))


def may_open_admin(role: str) -> bool:
    """Everybody but a reader. A reader's account exists to read private
    projects on the public site; the admin area shows drafts and history."""
    return normalize_role(role) != READER


def may_write(role: str) -> bool:
    return role in (EDITOR, ADMIN)


def is_admin(role: str) -> bool:
    return role == ADMIN


# ---- Reading ----

_COLUMNS = "username, role, created_at, last_login_at"


def _row_to_dict(row) -> dict:
    return {
        "username": row[0],
        "role": normalize_role(row[1]),
        "created_at": row[2],
        "last_login_at": row[3],
    }


def is_configured() -> bool:
    with db.get_connection() as conn:
        return conn.execute("SELECT 1 FROM auth LIMIT 1").fetchone() is not None


def get_user(username: str) -> dict | None:
    """One account WITHOUT its password hash -- the shape every caller but
    verify_credentials() wants, and the one that cannot leak a hash through
    an endpoint that forgot to strip it."""
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM auth WHERE username = {_placeholder()}", (username,)
        ).fetchone()
    return None if row is None else _row_to_dict(row)


def list_users() -> list[dict]:
    with db.get_connection() as conn:
        rows = conn.execute(f"SELECT {_COLUMNS} FROM auth ORDER BY username").fetchall()
    return [_row_to_dict(row) for row in rows]


def admin_count() -> int:
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT COUNT(*) FROM auth WHERE role = {_placeholder()}", (ADMIN,)
        ).fetchone()
    return int(row[0])


def is_last_admin(username: str) -> bool:
    """True when removing this account's admin rights (by deleting it, or by
    giving it another role) would leave the instance with nobody who can
    manage it. Every such change is refused -- an instance whose last admin
    demoted themselves has no way back that does not involve editing the
    database by hand."""
    user = get_user(username)
    return user is not None and user["role"] == ADMIN and admin_count() <= 1


# ---- Writing ----


def normalize_username(username: str) -> str:
    return username.strip()[:_USERNAME_MAX_LENGTH]


def create_first_admin(username: str, password: str) -> None:
    """First-run only: the account that opens a brand-new instance. Callers
    must have checked is_configured() first -- see routers/auth.py's /setup
    and the OIDC bootstrap."""
    create_user(normalize_username(username), password, ADMIN)


def create_user(username: str, password: str, role: str) -> dict | None:
    """A new account, or None when the name is already taken.

    Checked-then-inserted rather than relying on the UNIQUE constraint,
    because "that name is taken" is a sentence for a person and an
    IntegrityError is not."""
    username = normalize_username(username)
    if not username or get_user(username) is not None:
        return None
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"INSERT INTO auth (username, password_hash, role, created_at, last_login_at) "
            f"VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, '')",
            (username, _hash(password), normalize_role(role), _now_iso()),
        )
    return get_user(username)


def set_password(username: str, new_password: str) -> None:
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE auth SET password_hash = {placeholder} WHERE username = {placeholder}",
            (_hash(new_password), username),
        )


def set_role(username: str, role: str) -> bool:
    """False when this would take away the last admin -- see is_last_admin.
    The check and the write are one function so no caller can do one without
    the other."""
    if role != ADMIN and is_last_admin(username):
        return False
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE auth SET role = {placeholder} WHERE username = {placeholder}",
            (normalize_role(role), username),
        )
    return True


def delete_user(username: str) -> bool:
    """False when this account is the last admin. Everything that person
    wrote keeps their name on it: the content repo attributes commits by
    name, and no row here is needed for that to stay true."""
    if is_last_admin(username):
        return False
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM auth WHERE username = {placeholder}", (username,))
    # Its keys and codes go with it: a later account given the same name
    # must not inherit somebody else's second factor.
    from app.services import mfa_store, project_access

    mfa_store.delete_all(username)
    # And its permissions per project, for the same reason.
    project_access.forget_user(username)
    return True


def touch_login(username: str) -> None:
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE auth SET last_login_at = {placeholder} WHERE username = {placeholder}",
            (_now_iso(), username),
        )


# ---- Verifying ----


def verify_credentials(username: str, password: str) -> bool:
    """One answer for "no such account" and "wrong password" -- and the
    bcrypt comparison is skipped for the first, which is the one place this
    function could otherwise be timed to enumerate account names. That is a
    small leak and this is a cheap fix, but it is not free: without a real
    hash there is nothing to compare, so a dummy verification is run instead
    to keep both paths taking about the same time."""
    placeholder = _placeholder()
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT password_hash FROM auth WHERE username = {placeholder}", (username,)
        ).fetchone()
    try:
        if row is None:
            bcrypt.checkpw(_password_bytes(password), _DUMMY_HASH)
            return False
        return bcrypt.checkpw(_password_bytes(password), row[0].encode("utf-8"))
    except ValueError:
        return False


# A real bcrypt hash of a value nobody knows, so the no-such-account branch
# above costs the same bcrypt round the found-account branch does. Computed
# once at import; the password is discarded.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-password", bcrypt.gensalt())


# ---- Single sign-on binding ----
#
# An account is bound to ONE identity at the provider: its `sub`, the one
# claim a provider guarantees is stable and never reassigned. Usernames and
# email addresses are not -- at many providers a user can choose or change
# them -- so after the first SSO sign-in they are no longer what decides
# which account somebody gets. See routers/auth.py's oidc_callback.


def get_user_by_oidc_subject(subject: str) -> dict | None:
    if not subject:
        return None
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM auth WHERE oidc_subject = {_placeholder()}", (subject,)
        ).fetchone()
    return _row_to_dict(row) if row else None


def oidc_subject(username: str) -> str:
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT oidc_subject FROM auth WHERE username = {_placeholder()}", (username,)
        ).fetchone()
    return (row[0] or "") if row else ""


def bind_oidc_subject(username: str, subject: str) -> None:
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE auth SET oidc_subject = {placeholder} WHERE username = {placeholder}", (subject, username)
        )


def credential_fingerprint(username: str) -> str:
    """Changes when the account's password does; says nothing about it. For
    what has to end with the password (services/calendar_feed.py)."""
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT password_hash, created_at FROM auth WHERE username = {_placeholder()}", (username,)
        ).fetchone()
    return "" if row is None else hashlib.sha256(f"{row[0]}\0{row[1]}".encode()).hexdigest()


# ---- E-mail notifications (services/mail_notifications.py) ----
#
# Kept out of get_user()/list_users() on purpose: an address is personal
# data, and the account list an admin reads does not need it.


def _notify_set(raw: str) -> list[str]:
    return [part for part in (raw or "").split(",") if part]


def get_notifications(username: str) -> dict:
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT email, notify FROM auth WHERE username = {_placeholder()}", (username,)
        ).fetchone()
    if row is None:
        return {"email": "", "notify": []}
    return {"email": row[0] or "", "notify": _notify_set(row[1])}


def set_notifications(username: str, email: str, kinds: list[str]) -> None:
    placeholder = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE auth SET email = {placeholder}, notify = {placeholder} WHERE username = {placeholder}",
            (email, ",".join(kinds), username),
        )


def notification_accounts() -> list[dict]:
    """Every account that wants at least one kind of notification."""
    with db.get_connection() as conn:
        rows = conn.execute("SELECT username, role, email, notify FROM auth WHERE notify <> ''").fetchall()
    return [
        {"username": r[0], "role": normalize_role(r[1]), "email": r[2] or "", "notify": _notify_set(r[3])}
        for r in rows
    ]
