"""Package 7 against the real app: the REST API, maintenance mode, a project
opened with a password, one's own sessions, page views, readiness, what the
diagnostics advise, the log as CSV, and a sync that reads only what changed."""
import os
import re
import time

import pytest
from fastapi.testclient import TestClient

from app.services import (
    advice, api_tokens_store, content_files, content_sync, db, login_throttle, metrics, page_views,
    project_password, projects_store, search_gaps, session_registry_store, storage, team_mail, webhooks,
)
from app.settings import settings
from tests.test_teamwork import ORIGIN, row, world, write  # noqa: F401 -- the fixture


@pytest.fixture
def stranger(world):  # noqa: F811
    # Not at the top: importing the application opens its files at once, and
    # only the fixture has pointed it away from /data by then.
    import app.main

    login_throttle.reset()
    yield TestClient(app.main.app, headers=ORIGIN)
    login_throttle.reset()


def token(scope="write"):
    return {"Authorization": f"Bearer {api_tokens_store.create('ci', scope, '')[1]}"}


class TestRest:
    def test_a_script_reads_and_writes(self, stranger):
        auth = token()
        assert [p["slug"] for p in stranger.get("/api/v1/projects", headers=auth).json()["projects"]] == ["docs", "wiki"]
        made = stranger.post(
            "/api/v1/projects/docs/pages", headers=auth,
            json={"category": "guide", "title": "Release 4", "markdown": "New.", "published": True},
        )
        assert made.status_code == 201 and made.json()["page"]["slug"] == "release-4"
        assert made.json()["commit_author"] == "Claude (API token: ci)"
        assert stranger.put(
            "/api/v1/projects/docs/pages/release-4", headers=auth, json={"markdown": "Newer."}
        ).json()["updated"]
        got = stranger.get("/api/v1/projects/docs/pages/release-4", headers=auth).json()
        assert got["markdown"] == "Newer." and got["page"]["published"]
        assert len(stranger.get("/api/v1/projects/docs/pages/release-4/history", headers=auth).json()["commits"]) >= 2

    def test_tags_and_glossary(self, stranger):
        auth = token()
        assert stranger.put("/api/v1/projects/docs/pages/a/tags", headers=auth, json={"tags": ["Setup"]}).json()["tags"] == ["Setup"]
        assert stranger.get("/api/v1/projects/docs/tags", headers=auth).json()["tags"] == [{"tag": "Setup", "pages": ["a"]}]
        term = {"term": "Proxy: reverse", "definition": "Stands in front."}
        assert stranger.post("/api/v1/projects/docs/glossary", headers=auth, json=term).status_code == 201
        again = stranger.post("/api/v1/projects/docs/glossary", headers=auth, json=term)
        assert again.status_code == 400 and "already" in again.json()["detail"]
        assert stranger.get("/api/v1/projects/docs/glossary", headers=auth).json()["terms"] == [
            {"term": "Proxy: reverse", "definition": "Stands in front."}
        ]
        report = stranger.get("/api/v1/projects/docs/quality", headers=auth).json()
        assert {c["check"] for c in report["checks"]} >= {"expired"}

    def test_a_preview_link_and_a_request_for_approval(self, stranger):
        auth = token()
        link = stranger.post("/api/v1/projects/docs/pages/a/preview-links?days=2", headers=auth)
        assert link.status_code == 201
        assert stranger.get(link.json()["url_path"].replace("/preview/", "/api/public/preview/")).status_code == 200

    def test_refusals_say_what_to_do(self, stranger):
        assert stranger.get("/api/v1/projects").status_code == 401
        assert stranger.get("/api/v1/projects", headers=token("sync")).status_code == 403
        reading = token("read")
        assert stranger.get("/api/v1/projects/nope/pages", headers=reading).status_code == 404
        assert stranger.get("/api/v1/projects/docs/pages/nope", headers=reading).status_code == 404
        new = {"category": "guide", "title": "X", "markdown": "x"}
        assert stranger.post("/api/v1/projects/docs/pages", headers=reading, json=new).status_code == 403
        misspelt = stranger.post("/api/v1/projects/docs/pages", headers=token(), json={**new, "text": "y"})
        assert misspelt.status_code == 422
        assert row("x") is None

    def test_a_session_is_not_a_token(self, world):  # noqa: F811
        assert world["client"].get("/api/v1/projects").status_code == 401


def test_every_tool_that_is_written_is_offered():
    """Three of them were documented, tested by nobody, and never in the list
    an assistant is given."""
    from pathlib import Path

    from app.services import mcp_tools

    docs = (Path(__file__).parents[2] / "docs/ai-assistants/api-tokens-and-scopes.md").read_text(encoding="utf-8")
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)*)`", "".join(ln for ln in docs.splitlines() if "`list_projects`" in ln or "`create_project`" in ln)))
    assert named == set(mcp_tools.tool_names())


class TestMaintenance:
    def test_everything_is_readable_and_nothing_writable(self, world, stranger):  # noqa: F811
        client, auth = world["client"], token()
        page_id = row("a")["id"]
        assert client.put("/api/admin/maintenance", json={"on": True, "note": "Umzug"}, headers=ORIGIN).json()["on"]
        refused = client.delete(f"/api/admin/pages/{page_id}", headers=ORIGIN)
        assert refused.status_code == 503 and "Umzug" in refused.json()["detail"]
        assert stranger.put("/api/v1/projects/docs/pages/a", headers=auth, json={"markdown": "x"}).status_code == 503
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "update_page", "arguments": {"project": "docs", "page": "a", "markdown": "x"}}}
        assert "Maintenance" in stranger.post("/api/mcp", headers=auth, json=call).text
        call["params"] = {"name": "list_projects", "arguments": {}}
        assert "docs" in stranger.post("/api/mcp", headers=auth, json=call).text
        assert client.get("/api/admin/projects").status_code == 200
        assert stranger.get("/api/public/projects/docs").status_code == 200
        assert client.post(f"/api/admin/pages/{page_id}/presence?tab=tab-12345678", headers=ORIGIN).status_code != 503
        assert client.get("/api/auth/status").json()["maintenance"]["by"] == "chef"
        assert not client.put("/api/admin/maintenance", json={"on": False}, headers=ORIGIN).json()["on"]
        assert client.delete(f"/api/admin/pages/{page_id}", headers=ORIGIN).status_code == 200


class TestProjectPassword:
    @pytest.fixture
    def private(self, world):  # noqa: F811
        write(world["content"], "wiki/_project.yml", "name: Wiki\nvisibility: private\n")
        content_sync.full_sync()
        return projects_store.get_project_by_slug("wiki")

    def test_a_reader_gets_in_and_only_there(self, world, private, stranger):  # noqa: F811
        client = world["client"]
        address = f"/api/admin/projects/{private['id']}/password"
        assert stranger.get("/api/public/projects/wiki").status_code == 404
        assert client.put(address, json={"password": "kurz"}, headers=ORIGIN).status_code == 400
        assert client.put(address, json={"password": "kunde-2027"}, headers=ORIGIN).json() == {"has_password": True}
        assert [p["has_password"] for p in client.get("/api/admin/projects").json()["projects"]] == [False, True]

        asked = stranger.get("/api/public/projects/wiki")
        assert asked.status_code == 401 and asked.json()["detail"] == "project_password_required"
        assert stranger.post("/api/public/projects/wiki/open", json={"password": "falsch"}).status_code == 403
        assert stranger.post("/api/public/projects/docs/open", json={"password": "x"}).status_code == 404
        assert stranger.post("/api/public/projects/wiki/open", json={"password": "kunde-2027"}).status_code == 200

        opened = stranger.get("/api/public/projects/wiki")
        assert opened.status_code == 200 and "no-store" in opened.headers["cache-control"]
        assert stranger.get("/api/public/projects/wiki/pages/links").status_code == 200
        assert stranger.get("/api/public/assets/wiki/assets/x.png").status_code == 200
        assert stranger.get("/api/public/search?q=links&project=wiki").json()["results"]
        # Nothing that spans projects names it.
        assert stranger.get("/api/public/search?q=links").json()["results"] == []
        assert [p["slug"] for p in stranger.get("/api/public/projects").json()["projects"]] == ["docs"]
        related = stranger.get("/api/public/projects/docs/pages/a/related").json()
        assert related["linked_from"] == []

        client.put(address, json={"password": "kunde-2028"}, headers=ORIGIN)
        assert stranger.get("/api/public/projects/wiki").status_code == 401

    def test_only_for_a_private_project_and_gone_with_it(self, world, private):  # noqa: F811
        client = world["client"]
        docs = projects_store.get_project_by_slug("docs")["id"]
        assert client.put(f"/api/admin/projects/{docs}/password", json={"password": "abcdef"}, headers=ORIGIN).status_code == 409
        project_password.set_password("wiki", "abcdef")
        client.delete(f"/api/admin/projects/{private['id']}", headers=ORIGIN)
        assert not project_password.is_set("wiki")

    def test_guessing_is_slowed_down(self, private, stranger):
        project_password.set_password("wiki", "abcdef")
        answers = [stranger.post("/api/public/projects/wiki/open", json={"password": "x"}).status_code for _ in range(11)]
        assert answers[0] == 403 and answers[-1] == 429


def test_own_sessions(world, stranger):  # noqa: F811
    client = world["client"]
    login = {"username": "chef", "password": "chef-passwort-123"}
    assert stranger.post("/api/auth/login", json=login).status_code == 200
    mine = client.get("/api/auth/sessions").json()["sessions"]
    assert len(mine) == 2 and sum(s["current"] for s in mine) == 1
    other = next(s for s in mine if not s["current"])
    with db.get_connection() as conn:
        ids = [r[0] for r in conn.execute("SELECT session_id FROM sessions").fetchall()]
    assert other["id"] not in ids
    assert client.delete(f"/api/auth/sessions/{other['id']}", headers=ORIGIN).status_code == 200
    assert stranger.get("/api/auth/status").json()["authenticated"] is False
    stranger.post("/api/auth/login", json=login)
    assert len(client.delete("/api/auth/sessions/others", headers=ORIGIN).json()["sessions"]) == 1
    assert client.delete("/api/auth/sessions/0000", headers=ORIGIN).status_code == 404
    assert session_registry_store.count() == 1


class TestPageViews:
    def test_off_unless_switched_on(self, stranger):
        assert stranger.post("/api/public/page-view", json={"project": "docs", "page": "a"}).json() == {"counted": False}
        assert stranger.get("/api/public/site").json()["page_views"] is False

    def test_counts_readers_and_nobody_else(self, world, stranger, monkeypatch):  # noqa: F811
        monkeypatch.setattr(settings, "page_views_enabled", True)
        monkeypatch.setattr(page_views, "_rate_buckets", {})
        view = {"project": "docs", "page": "a"}
        for _ in range(3):
            assert stranger.post("/api/public/page-view", json=view).json()["counted"]
        for ignored in ({"DNT": "1"}, {"Sec-GPC": "1"}):
            assert not stranger.post("/api/public/page-view", json=view, headers=ignored).json()["counted"]
        assert not world["client"].post("/api/public/page-view", json=view).json()["counted"]
        assert not stranger.post("/api/public/page-view", json={"project": "docs", "page": "nope"}).json()["counted"]
        answer = world["client"].get("/api/admin/page-views?days=7").json()
        assert answer["pages"] == [{"project_slug": "docs", "page_slug": "a", "views": 3, "before": 0, "title": "A"}]
        assert len(answer["days"]) == 7 and answer["days"][-1]["views"] == 3
        page_views.move("docs", "a", "b")
        page_views.record("docs", "b", "")
        assert [(p["page_slug"], p["views"]) for p in page_views.top()] == [("b", 4)]
        page_views.rename_project("docs", "manual")
        page_views.forget_project("manual")
        assert page_views.total() == 0


def test_ready_only_with_content_and_index(stranger, monkeypatch):
    assert stranger.get("/ready").json() == {"ready": True, "database": True, "content": True, "index": True}
    monkeypatch.setattr(content_sync, "_last_sync", "")
    answer = stranger.get("/ready")
    assert answer.status_code == 503 and answer.json()["index"] is False


def test_the_log_as_csv(world):  # noqa: F811
    from app.services import admin_log

    admin_log.record(None, "account.create", "=cmd()", "a, b")
    answer = world["client"].get("/api/admin/log.csv")
    assert answer.headers["content-type"].startswith("text/csv")
    lines = answer.text.splitlines()
    assert lines[0] == "at,actor,address,action,target,detail"
    assert "account.create,'=cmd(),\"a, b\"" in lines[1]


class TestAdvice:
    def test_what_is_wrong_first(self, world, monkeypatch):  # noqa: F811
        monkeypatch.setattr(storage, "disk", lambda: (10**8, 10**11))
        monkeypatch.setattr(settings, "webhook_urls", ("https://hooks.example/x",))
        webhooks._write_down(None, "https://hooks.example/x", "published", "A", webhooks._FAILED, 5, "502")
        found = advice.collect()
        assert found[0] == {"id": "disk_low", "severity": "error", "values": {"free": 10**8}}
        assert {"id": "webhooks_failing", "severity": "warning", "values": {"n": 1, "name": "hooks.example"}} in found
        assert world["client"].get("/api/admin/diagnostics").json()["advice"][0]["id"] == "disk_low"

    def test_space_by_project(self, world):  # noqa: F811
        usage = storage.overview()
        assert {p["slug"] for p in usage["projects"]} == {"docs", "wiki"}
        assert usage["biggest"][0]["path"] == "wiki/assets/x.png"
        assert usage["history_bytes"] > 0 and usage["database_bytes"] > 0

    def test_tokens_warn_before_they_end(self, world, monkeypatch):  # noqa: F811
        from datetime import datetime, timedelta, timezone

        today = datetime.now(timezone.utc).date()
        api_tokens_store.create("soon", "read", (today + timedelta(days=3)).isoformat())
        api_tokens_store.create("later", "read", (today + timedelta(days=90)).isoformat())
        api_tokens_store.create("never", "read", "")
        assert [(t["name"], t["days_left"]) for t in api_tokens_store.expiring()] == [("soon", 3)]
        sent = []
        monkeypatch.setattr(team_mail.mail_notifications, "recipients", lambda kind: [
            {"username": "chef", "email": "a@x", "role": "admin"}, {"username": "eva", "email": "e@x", "role": "editor"},
        ])
        monkeypatch.setattr(team_mail.mailer, "send", lambda to, subject, body: sent.append((to, subject)))
        assert team_mail.warn_about_tokens(today) == 1
        assert len(sent) == 1 and sent[0][0] == "a@x" and "soon" in sent[0][1]
        assert team_mail.warn_about_tokens(today + timedelta(days=1)) == 0


def test_a_search_is_announced_the_third_time(world, monkeypatch):  # noqa: F811
    told = []
    monkeypatch.setattr(webhooks, "notify_search_gap", lambda *a: told.append(a[:2]))
    monkeypatch.setattr(search_gaps, "_rate_buckets", {})
    for _ in range(5):
        search_gaps.record("reverse proxy")
    assert told == [("reverse proxy", "")]


def test_the_new_numbers_for_prometheus(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "page_views_enabled", True)
    text = metrics.render()
    for line in (
        'docuwaves_webhook_deliveries{state="failed"} 0', "docuwaves_sessions 1", "docuwaves_maintenance 0",
        "docuwaves_page_views_today 0", "docuwaves_api_tokens_expiring 0", "docuwaves_reviews_waiting 0",
    ):
        assert line in text
    assert "docuwaves_disk_free_bytes " in text


class TestReadsOnlyWhatChanged:
    @pytest.fixture
    def read(self, world, monkeypatch):  # noqa: F811
        """Every page file read, by slug; all of them old enough to trust."""
        for file in world["content"].rglob("*.md"):
            os.utime(file, (time.time() - 60,) * 2)
        content_sync.full_sync()
        seen = []
        real = content_files.read_page

        def reading(project, category, slug, *rest):
            seen.append(slug)
            return real(project, category, slug, *rest)

        monkeypatch.setattr(content_files, "read_page", reading)
        return seen

    def test_nothing_when_nothing_did(self, read):
        content_sync.full_sync()
        assert read == []

    def test_the_one_file_that_did(self, world, read):  # noqa: F811
        write(world["content"], "docs/guide/a.md", "---\npublished: true\ntitle: Neu\n---\n\nText.\n")
        content_sync.full_sync()
        assert read == ["a"] and row("a")["title"] == "Neu"
        # Written a moment ago: its time could hide a second change.
        content_sync.full_sync()
        assert read == ["a", "a"]

    def test_a_page_that_moved_is_read_again(self, world, read):  # noqa: F811
        write(world["content"], "docs/more/_category.yml", "name: More\n")
        (world["content"] / "docs/guide/a.md").rename(world["content"] / "docs/more/a.md")
        content_sync.full_sync()
        assert read == ["a"] and row("a") is not None

    def test_another_version_of_docuwaves_reads_everything(self, read, monkeypatch):
        monkeypatch.setattr(content_sync.app_version, "REVISION", "next")
        content_sync.full_sync()
        assert len(read) == 4
