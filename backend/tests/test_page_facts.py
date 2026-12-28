"""Status, owner and expiry: what a page says about itself besides its text."""
import importlib
from datetime import date

import git
import pytest
from fastapi.testclient import TestClient

from app.services import (
    changelog,
    content_files,
    content_sync,
    db,
    git_content_repo,
    page_expiry,
    pages_store,
    projects_store,
    quality,
    search_suggest,
    session_secret,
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


def test_only_what_makes_sense_is_read():
    meta = content_files.page_meta
    assert meta({"status": "shiny", "expires": "soon", "owner": ["x"], "on_expiry": "unpublish"}) == {}
    assert meta({"expires": date(2027, 1, 31), "on_expiry": "explode"}) == {"expires": "2027-01-31"}


def test_readers_see_the_status(world):
    nav = world["client"].get("/api/public/projects/docs/nav").json()
    assert [p["status"] for p in nav["categories"][0]["pages"]] == ["beta", ""]
    shown = world["client"].get("/api/public/projects/docs/pages/a").json()["page"]["meta"]
    assert shown["owner"] == "Anna"


def test_the_last_day_still_counts(world):
    assert page_expiry.run_due(date(2026, 5, 31)) == 0
    assert page_expiry.run_due(date(2026, 6, 1)) == 1
    assert not row("a")["published"]
    # No action asked for: it stays, and the report says so.
    assert row("b")["published"]
    assert page_expiry.run_due(date(2026, 6, 2)) == 0
    checks = {c["code"]: c for c in quality.report(projects_store.get_project_by_slug("docs"))["checks"]}
    assert [f["slug"] for f in checks["expired"]["findings"]] == ["b"]


def test_setting_one_property_leaves_the_others(world):
    c = world["client"]
    r = c.put(f"/api/admin/pages/{row('a')['id']}/meta", json={"status": "deprecated"}, headers=ORIGIN)
    assert r.json()["meta"] == {
        "status": "deprecated", "owner": "Anna", "expires": "2026-05-31", "on_expiry": "unpublish",
    }
    r = c.put(f"/api/admin/pages/{row('a')['id']}/meta", json={"status": "", "expires": ""}, headers=ORIGIN)
    assert r.json()["meta"] == {"owner": "Anna"}
    assert "expires" not in (world["content"] / "docs/guide/a.md").read_text()
