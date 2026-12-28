"""Working together: notes, mentions, reminders, the weekly mail, the calendar, bulk properties."""
import importlib
from datetime import datetime, timedelta, timezone

import git
import pytest
from fastapi.testclient import TestClient

from app.services import (
    changelog,
    content_sync,
    db,
    git_content_repo,
    mail_layout,
    mailer,
    pages_store,
    projects_store,
    quality,
    search_suggest,
    session_secret,
    team_mail,
    users_store,
    webhooks,
)
from app.settings import settings

ORIGIN = {"Origin": "http://testserver"}


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def page(title, extra=""):
    return f"---\norder: 1\npublished: true\ntitle: {title}\n{extra}---\n\nText.\n"


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    content = repo_dir / "content"
    write(content, "docs/_project.yml", "name: Docs\n")
    write(content, "docs/guide/_category.yml", "name: Guide\n")
    write(content, "wiki/_project.yml", "name: Wiki\n")
    write(content, "wiki/notes/_category.yml", "name: Notes\n")
    write(content, "wiki/notes/links.md", page("Links").rstrip() + "\n[to A](/p/docs/pages/a#top)\n")
    (content / "docs/assets").mkdir()
    (content / "docs/assets/x.png").write_bytes(b"one")
    (content / "wiki/assets").mkdir()
    (content / "wiki/assets/x.png").write_bytes(b"other")
    write(content, "docs/guide/pic.md", page("Pic").rstrip() + "\n![x](../assets/x.png)\n[self](/p/docs/pages/pic)\n")
    write(content, "docs/guide/a.md", page("A", "status: beta\nowner: Anna\nexpires: 2026-05-31\non_expiry: unpublish\n"))
    write(content, "docs/guide/b.md", page("B", "status: shiny\nexpires: 2026-05-31\n"))
    repository = git.Repo.init(repo_dir)
    repository.index.add([str(p.relative_to(repo_dir)) for p in content.rglob("*") if p.is_file()])
    actor = git.Actor("Test", "t@example.com")
    repository.index.commit("Inhalt", author=actor, committer=actor)
    for name, value in {
        "content_repo_path": str(repo_dir), "content_repo_url": "", "database_url": "",
        "sqlite_path": str(tmp_path / "index.db"), "public_base_url": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(session_secret, "_SECRET_PATH", tmp_path / ".session_secret")
    monkeypatch.setattr(git_content_repo, "_read_repo", lambda: repository)
    monkeypatch.setattr(git_content_repo, "_repo", repository)
    monkeypatch.setattr(git_content_repo, "_mode", git_content_repo.LOCAL)
    git_content_repo._read_cache.clear()
    monkeypatch.setattr(changelog, "_cache", None)
    monkeypatch.setattr(search_suggest, "_cached", None)
    monkeypatch.setattr(quality, "_cache", {})
    monkeypatch.setattr(webhooks, "notify", lambda *a, **k: None)
    db.init_schema()
    content_sync.full_sync()
    users_store.create_first_admin("chef", "chef-passwort-123")
    client = TestClient(importlib.import_module("app.main").app)
    r = client.post("/api/auth/login", json={"username": "chef", "password": "chef-passwort-123"}, headers=ORIGIN)
    assert r.status_code == 200
    return {"client": client, "content": content}


def row(slug):
    return pages_store.get_page_by_slug(projects_store.get_project_by_slug("docs")["id"], slug)



@pytest.fixture
def sent(monkeypatch):
    """Every e-mail as (address, subject, text). Anna wants all of them."""
    out = []
    monkeypatch.setattr(mailer, "is_enabled", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, text: out.append((to, subject, text)))
    return out


def account(name, kinds, role="editor"):
    users_store.create_user(name, "ein-langes-passwort", role)
    users_store.set_notifications(name, f"{name}@example.com", kinds)


def test_notes_are_for_authors_and_go_with_the_page(world, sent):
    account("anna", ["mentioned"])
    account("ann", ["mentioned"])
    account("leser", ["mentioned"], "reader")
    c, page_id = world["client"], row("a")["id"]
    r = c.post(f"/api/admin/pages/{page_id}/notes", json={"text": "@anna schau mal, @leser auch, mail@ann.de"}, headers=ORIGIN)
    [note] = r.json()["notes"]
    assert (note["author"], note["text"][:5]) == ("chef", "@anna")
    assert [to for to, _, _ in sent] == ["anna@example.com"]
    assert "Leser" not in c.get("/api/public/projects/docs/pages/a").text and "schau" not in c.get("/api/public/projects/docs/pages/a").text
    assert "leser" not in c.get("/api/admin/people").json()["people"]

    page = row("a")
    c.put(
        f"/api/admin/pages/{page_id}",
        json={"title": "Renamed", "markdown_content": page["markdown_content"], "category_id": page["category_id"], "note": "Besserer  Titel"},
        headers=ORIGIN,
    )
    page_id = row("renamed")["id"]
    assert len(c.get(f"/api/admin/pages/{page_id}/notes").json()["notes"]) == 1
    assert c.get(f"/api/admin/pages/{page_id}/history").json()["commits"][0]["subject"] == "Renamed: Besserer Titel"
    assert c.delete(f"/api/admin/pages/{page_id}/notes/{note['id']}", headers=ORIGIN).json()["notes"] == []
    assert c.delete(f"/api/admin/pages/{page_id}/notes/{note['id']}", headers=ORIGIN).status_code == 404


def test_nobody_is_told_about_themselves(world, sent):
    users_store.set_notifications("chef", "chef@example.com", ["mentioned"])
    world["client"].post(f"/api/admin/pages/{row('a')['id']}/notes", json={"text": "@chef: Erinnerung"}, headers=ORIGIN)
    assert sent == []


def test_the_reminder_comes_on_the_third_day_and_once(world, sent):
    account("anna", ["review_requested"])
    with_draft = row("b")
    world["client"].post(f"/api/admin/pages/{with_draft['id']}/publish?published=false", headers=ORIGIN)
    r = world["client"].post(f"/api/admin/pages/{row('b')['id']}/review/submit", json={"note": ""}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    sent.clear()
    start = datetime.now(timezone.utc).replace(hour=9)
    team_mail.run_due(start + timedelta(days=2))
    assert [s for s in sent if "Waiting" in s[1]] == []
    team_mail.run_due(start + timedelta(days=3))
    team_mail.run_due(start + timedelta(days=3, hours=1))
    assert [(to, subject) for to, subject, _ in sent] == [("anna@example.com", "Waiting for approval for 3 days: B")]


def test_the_week_in_one_message(world, sent):
    account("anna", ["weekly"])
    today = datetime.now(timezone.utc).date()
    assert team_mail.send_weekly(today) == 1
    [(_, subject, text)] = sent
    assert subject == "The week in your documentation"
    assert "- A (Docs)" in text and "Links (Wiki)" in text
    # Nothing happened, nothing is waiting: no message about nothing.
    assert team_mail.weekly_text(today + timedelta(days=400)) == ""


def test_the_weekly_message_goes_once_a_week(world, sent):
    account("anna", ["weekly"])
    monday = datetime(2030, 1, 7, 5, 0, tzinfo=timezone.utc)
    calls = []
    team_mail_send = team_mail.send_weekly
    try:
        team_mail.send_weekly = lambda day: calls.append(day)
        team_mail.run_due(monday)  # too early in the day
        assert calls == []
        team_mail.run_due(monday + timedelta(days=1, hours=5))  # down on Monday
        team_mail.run_due(monday + timedelta(days=2, hours=5))
        assert len(calls) == 1
        team_mail.run_due(monday + timedelta(days=7, hours=5))
        assert len(calls) == 2
    finally:
        team_mail.send_weekly = team_mail_send


def test_the_calendar_opens_with_its_address_only(world):
    c = world["client"]
    path = c.get("/api/admin/calendar").json()["path"]
    c.cookies.clear()
    answer = c.get(path)
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/calendar")
    text = answer.text
    assert "SUMMARY:Expires: A\r\n" in text and "DTSTART;VALUE=DATE:20260531\r\n" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert c.get(path.replace(".ics", "0.ics")).status_code == 404
    assert c.get("/api/public/calendar/x.y.ics").status_code == 404
    users_store.set_password("chef", "ein-anderes-passwort")
    assert c.get(path).status_code == 404


def test_properties_for_several_pages_at_once(world):
    ids = [row("a")["id"], row("b")["id"]]
    r = world["client"].post(
        "/api/admin/pages/bulk",
        json={"action": "set", "page_ids": ids, "meta": {"status": "new"}, "add_tags": ["Netzwerk"]}, headers=ORIGIN,
    )
    assert len(r.json()["done"]) == 2
    assert row("a")["meta"]["owner"] == "Anna" and row("a")["meta"]["status"] == "new"
    assert row("b")["meta"]["tags"] == ["Netzwerk"]


def test_the_mail_in_the_sites_look_says_what_the_text_says():
    text = "Neu: <Seite>\nProjekt: X\n\n- eins\n\nÖffnen: https://docs.example.com/p/a?b=1&c=2\n\n-- \nAbbestellen\n"
    page = mail_layout.html(text)
    assert "Neu: &lt;Seite&gt;</h1>" in page and "<li" in page and "Abbestellen" in page
    assert 'href="https://docs.example.com/p/a?b=1&amp;c=2"' in page
    assert "src=" not in page
