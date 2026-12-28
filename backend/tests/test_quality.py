"""The quality report of a project, the links that follow a rename, the
warning before a linked page goes, and the writing rules."""
import importlib

import git
import pytest
from fastapi.testclient import TestClient

from app.services import (
    changelog,
    content_sync,
    db,
    git_content_repo,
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
TOKEN = "ghp_" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5"
SHARED = "This very paragraph was copied from one page to another and is long enough that it cannot be an accident. " * 2


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def page(title, body, published=True, extra=""):
    return f"---\norder: 1\npublished: {str(published).lower()}\ntitle: {title}\n{extra}---\n\n{body}\n"


ENOUGH = "Enough words to be a page of its own, which this one certainly is, all in all."


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    content = repo_dir / "content"
    write(content, "_site.yml", "languages: [en, de]\n")
    write(content, "_writing.yml", "avoid:\n  utilise: use\n")
    write(content, "docs/_project.yml", "name: Docs\n")
    write(content, "docs/guide/_category.yml", "name: Guide\n")
    write(content, "docs/guide/backups.md", page("Backups", (
        f"{ENOUGH}\n\n## Restoring\n\n[here](/p/docs/pages/restor) and [there](#restorin)\n\n"
        "[later](/p/docs/pages/plan) and [old](/p/docs/pages/former) and [web](https://example.org/x)\n\n"
        f"![](../assets/used.png)\n\n{SHARED}"
    )))
    write(content, "docs/guide/restore.md", page("Restore", (
        f"{ENOUGH} We utilise it.\n\n#### Deep\n\nTODO: more\n\nBack to [backups](/p/docs/pages/backups#restoring), "
        f"`[sample](/p/docs/pages/backups)`.\n\n{SHARED}"
    ), extra="reviewed_by: Clara\nreviewed_at: '2026-01-01'\n"))
    write(content, "docs/guide/restore.de.md", page("Wiederherstellen", "Kurz."))
    write(content, "docs/guide/plan.md", page("Plan", f"token {TOKEN}", published=False))
    write(content, "docs/_redirects.yml", "pages:\n  former: restore\n")
    write(content, "docs/assets/used.png", "x")
    write(content, "docs/assets/spare.png", "x")
    write(content, "good/_project.yml", "name: Good\n")
    write(content, "good/guide/_category.yml", "name: Guide\n")
    write(content, "good/guide/info.md", page("Info", f"{ENOUGH} [Docs](/p/docs/pages/backups)."))
    repository = git.Repo.init(repo_dir)
    repository.index.add([str(p.relative_to(repo_dir)) for p in content.rglob("*") if p.is_file()])
    actor = git.Actor("Test", "t@example.com")
    repository.index.commit("Inhalt", author=actor, committer=actor)

    monkeypatch.setattr(settings, "content_repo_path", str(repo_dir))
    monkeypatch.setattr(settings, "content_repo_url", "")
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "index.db"))
    monkeypatch.setattr(settings, "public_base_url", "")
    monkeypatch.setattr(session_secret, "_SECRET_PATH", tmp_path / ".session_secret")
    monkeypatch.setattr(git_content_repo, "_read_repo", lambda: repository)
    monkeypatch.setattr(git_content_repo, "_repo", repository)
    monkeypatch.setattr(git_content_repo, "_mode", git_content_repo.LOCAL)
    git_content_repo._read_cache.clear()
    monkeypatch.setattr(changelog, "_cache", None)
    monkeypatch.setattr(search_suggest, "_cached", None)
    monkeypatch.setattr(quality, "_cache", {})
    events = []
    monkeypatch.setattr(webhooks, "notify", lambda event, page, *a, **k: events.append((event, page["slug"])))
    db.init_schema()
    content_sync.full_sync()
    users_store.create_first_admin("chef", "chef-passwort-123")
    users_store.create_user("leser", "leser-passwort-123", users_store.VIEWER)
    client = TestClient(importlib.import_module("app.main").app)
    login(client, "chef")
    return {"client": client, "content": content, "repo": repository, "events": events}


def login(client, name):
    r = client.post("/api/auth/login", json={"username": name, "password": f"{name}-passwort-123"}, headers=ORIGIN)
    assert r.status_code == 200, r.text


def page_id(slug, project="docs", language="en"):
    return pages_store.get_page_by_slug(projects_store.get_project_by_slug(project)["id"], slug, language)["id"]


def report(world):
    r = world["client"].get("/api/admin/quality?project=docs")
    assert r.status_code == 200, r.text
    return r.json()


def found(result, code):
    for check in result["checks"]:
        if check["code"] == code:
            return [(f["slug"], f["line"], f["detail"], f["suggestion"]) for f in check["findings"]]
    return []


def test_the_report_names_place_and_way_out(world):
    result = report(world)
    assert found(result, "broken_link") == [
        ("backups", 5, "/p/docs/pages/restor", "/p/docs/pages/restore"),
        ("backups", 5, "#restorin", "#restoring"),
    ]
    assert found(result, "draft_link") == [("backups", 7, "/p/docs/pages/plan", "")]
    assert found(result, "moved_link") == [("backups", 7, "/p/docs/pages/former", "/p/docs/pages/restore")]
    assert found(result, "missing_alt") == [("backups", 9, "used.png", "")]
    assert found(result, "heading_jump") == [("restore", 3, "Deep", "")]
    assert found(result, "todo") == [("restore", 5, "TODO: more", "")]
    assert found(result, "wording") == [("restore", 1, "utilise", "use")]
    assert found(result, "thin_page")[0][0] == "restore"
    assert found(result, "missing_translation") == [("backups", 0, "de", "")]
    assert [f[0] for f in found(result, "duplicate_text")] == ["restore"]
    assert [f[2] for f in found(result, "unused_image")] == ["spare.png (1 KB)"]
    assert result["external_links"] == [
        {"url": "https://example.org/x", "pages": [{"slug": "backups", "title": "Backups", "line": 7}]}
    ]


def test_a_secret_is_reported_from_a_draft_and_not_repeated(world):
    r = world["client"].get("/api/admin/quality?project=docs")
    assert found(r.json(), "secret") == [("plan", 1, "GitHub: ghp_aB3d…", "")]
    assert TOKEN not in r.text


def test_score_and_its_history(world):
    result = report(world)
    # Three published files; the draft's secret counts as well.
    assert result["pages"] == 3
    assert result["score"] < 50
    assert [h["score"] for h in result["history"]] == [result["score"]]
    overview = world["client"].get("/api/admin/quality").json()["projects"]
    assert {p["slug"]: p["score"] for p in overview}["good"] == 100
    quality.record_all()
    assert len(quality.history("good")) == 1
    quality.rename_project("good", "better")
    assert quality.history("good") == [] and len(quality.history("better")) == 1


def test_a_fix_shows_up_in_the_next_report(world):
    c = world["client"]
    pid = page_id("backups")
    r = c.post(f"/api/admin/pages/{pid}/fix-link", headers=ORIGIN,
               json={"target": "#restorin", "replacement": "#restoring"})
    assert r.status_code == 200, r.text
    assert [f[2] for f in found(report(world), "broken_link")] == ["/p/docs/pages/restor"]
    again = c.post(f"/api/admin/pages/{pid}/fix-link", headers=ORIGIN,
                   json={"target": "#restorin", "replacement": "#restoring"})
    assert (again.status_code, again.json()["detail"]) == (409, "not_in_page")


def test_links_follow_a_rename(world):
    c = world["client"]
    current = c.get(f"/api/admin/pages/{page_id('backups')}").json()
    r = c.put(f"/api/admin/pages/{current['id']}", headers=ORIGIN, json={
        "title": "Safety copies", "markdown_content": current["markdown_content"], "category_id": current["category_id"],
    })
    assert r.status_code == 200, r.text
    assert (r.json()["slug"], r.json()["links_updated"]) == ("safety-copies", 1)
    text = (world["content"] / "docs/guide/restore.md").read_text()
    assert "[backups](/p/docs/pages/safety-copies#restoring)" in text
    # A sample is not a link, and the note about the words still holds.
    assert "`[sample](/p/docs/pages/backups)`" in text and "reviewed_by: Clara" in text
    assert ("updated", "restore") not in world["events"]
    assert not world["repo"].is_dirty(untracked_files=True)


def test_who_links_to_a_page(world):
    r = world["client"].get(f"/api/admin/page-links?ids={page_id('backups')}")
    assert [(p["project_slug"], p["slug"]) for p in r.json()["pages"]] == [("docs", "restore"), ("good", "info")]
    both = f"{page_id('backups')},{page_id('restore')}"
    assert [p["slug"] for p in world["client"].get(f"/api/admin/page-links?ids={both}").json()["pages"]] == ["info"]


def test_saving_tells_about_a_secret(world):
    c = world["client"]
    current = c.get(f"/api/admin/pages/{page_id('restore')}").json()
    r = c.put(f"/api/admin/pages/{current['id']}", headers=ORIGIN, json={
        "title": current["title"], "markdown_content": f"Use\n{TOKEN}", "category_id": current["category_id"],
    })
    assert r.json()["secrets"] == [{"line": 2, "detail": "GitHub: ghp_aB3d…"}]
    assert TOKEN not in r.text


def test_writing_rules(world):
    c = world["client"]
    assert c.get("/api/admin/writing-rules").json() == {"rules": {"utilise": "use"}}
    r = c.put("/api/admin/writing-rules", json={"rules": {"Login": "Anmeldung", "just": ""}}, headers=ORIGIN)
    assert r.json() == {"rules": {"just": "", "Login": "Anmeldung"}}
    assert found(report(world), "wording") == []
    bad = c.put("/api/admin/writing-rules", json={"rules": {"a": "a"}}, headers=ORIGIN)
    assert bad.status_code == 400
    login(c, "leser")
    assert c.put("/api/admin/writing-rules", json={"rules": {}}, headers=ORIGIN).status_code == 403
    assert c.get("/api/admin/quality?project=docs").status_code == 200


def test_a_link_without_a_version_means_the_default_one(world, tmp_path):
    from app.services import content_versions, link_check

    c = world["client"]
    r = c.post("/api/admin/projects/docs/versions", json={"id": "1.0", "label": "1.0"}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    assert content_versions.default_version("docs")
    targets = {b["target"] for b in link_check.broken_links("docs")}
    assert "/p/docs/pages/backups#restoring" not in targets
    assert "/p/docs/pages/restor" in targets
