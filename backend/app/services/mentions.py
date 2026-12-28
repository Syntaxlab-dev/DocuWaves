"""`@anna` in a note or a review comment: that account gets an e-mail, if it
asked for those under Account.

Only accounts that can open the admin area are found, because only they can
read what they were mentioned in -- and only they are offered while typing
(the `people` endpoint in routers/admin_content.py).
"""
import re

from app.services import users_store


def people() -> list[str]:
    return [user["username"] for user in users_store.list_users() if users_store.may_open_admin(user["role"])]


def find(text: str) -> list[str]:
    """The accounts named with an @, longest names first, so `@anna.b` is
    not read as `@anna`."""
    if "@" not in text:
        return []
    found = []
    rest = text
    for name in sorted(people(), key=len, reverse=True):
        # Not inside an address: anna@example.com mentions nobody.
        pattern = re.compile(rf"(?<![\w.+-])@{re.escape(name)}(?![\w-]|\.\w)", re.IGNORECASE)
        if pattern.search(rest):
            found.append(name)
            rest = pattern.sub(" ", rest)
    return sorted(found)
