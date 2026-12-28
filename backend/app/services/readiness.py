"""Whether this instance can answer readers right now: GET /ready.

/health says the process is alive and must stay cheap and lenient -- failing
it gets a container restarted, and a restart cures none of what is checked
here. This is the other question, asked by a load balancer or Kubernetes
before it sends anybody: is the database there, is the content there, has
the index been filled once. 503 until all three are true.

The answer names the parts and never the reason: anybody can ask, and an
error text can hold a path or a host name.
"""
from pathlib import Path

from app.services import content_files, content_sync, db


def _database() -> bool:
    with db.get_connection() as conn:
        conn.execute("SELECT 1")
    return True


def _content() -> bool:
    return Path(content_files.content_root()).is_dir()


def _index() -> bool:
    return bool(content_sync.last_sync())


def check() -> dict[str, bool]:
    result = {}
    for name, probe in (("database", _database), ("content", _content), ("index", _index)):
        try:
            result[name] = probe()
        except Exception:  # noqa: BLE001 -- "not ready" is the whole answer
            result[name] = False
    return result
