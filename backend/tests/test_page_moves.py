"""Trash, templates of the site's own, copies, and moving a page to another project."""
import importlib

import git
import pytest
from fastapi.testclient import TestClient

from app.services import (
    categories_store,
    changelog,
    content_sync,
    db,
    git_content_repo,
    pages_store,
    projects_store,
    quality,
    search_suggest,
    site_redirects,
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



def delete(world, slug):
    assert world["client"].delete(f"/api/admin/pages/{row(slug)['id']}", headers=ORIGIN).status_code == 200


def category_of(project):
    return categories_store.list_categories(projects_store.get_project_by_slug(project)["id"])[0]["id"]


def test_a_deleted_page_comes_back_as_a_draft_with_its_properties(world):
    c = world["client"]
    assert c.get("/api/admin/trash").json()["pages"] == []
    delete(world, "a")
    [gone] = c.get("/api/admin/trash").json()["pages"]
    assert (gone["title"], gone["slug"], gone["project_slug"]) == ("A", "a", "docs")
    body = {"sha": gone["sha"], "project_slug": "docs", "slug": "a"}
    assert c.post("/api/admin/trash/restore", json=body, headers=ORIGIN).status_code == 200
    assert not row("a")["published"]
    assert row("a")["meta"]["owner"] == "Anna"
    assert c.get("/api/admin/trash").json()["pages"] == []
    # It is back, so the same request finds nothing any more.
    assert c.post("/api/admin/trash/restore", json=body, headers=ORIGIN).status_code == 404


def test_a_renamed_page_is_not_in_the_trash(world):
    page = row("b")
    r = world["client"].put(
        f"/api/admin/pages/{page['id']}",
        json={"title": "New name", "markdown_content": page["markdown_content"], "category_id": page["category_id"]},
        headers=ORIGIN,
    )
    assert r.json()["slug"] == "new-name"
    assert world["client"].get("/api/admin/trash").json()["pages"] == []


def test_a_page_whose_category_is_gone_goes_to_the_first_one(world):
    c = world["client"]
    project = projects_store.get_project_by_slug("docs")["id"]
    write(world["content"], "docs/zz/_category.yml", "name: ZZ\norder: 9\n")
    write(world["content"], "docs/zz/lost.md", page("Lost"))
    git_content_repo.commit_and_push(["content/docs/zz/_category.yml", "content/docs/zz/lost.md"], "x", "T")
    content_sync.full_sync()
    gone = categories_store.get_category_by_slug(project, "zz")
    c.delete(f"/api/admin/categories/{gone['id']}", headers=ORIGIN)
    [entry] = c.get("/api/admin/trash").json()["pages"]
    r = c.post(
        "/api/admin/trash/restore", json={"sha": entry["sha"], "project_slug": "docs", "slug": "lost"}, headers=ORIGIN
    )
    assert r.json()["category_id"] == category_of("docs")


def test_own_templates(world):
    c = world["client"]
    r = c.post("/api/admin/page-templates", json={"name": "Störung", "description": "Kurz", "page_id": row("a")["id"]}, headers=ORIGIN)
    assert r.status_code == 200
    first = c.get("/api/admin/page-templates").json()["templates"][0]
    assert (first["id"], first["name"], first["description"], first["own"]) == ("own:storung", "Störung", "Kurz", True)
    assert first["markdown"].strip() == row("a")["markdown_content"].strip()
    # A directory of templates is not a project.
    assert sorted(p["slug"] for p in projects_store.list_projects()) == ["docs", "wiki"]
    assert c.delete("/api/admin/page-templates/storung", headers=ORIGIN).status_code == 200
    assert not c.get("/api/admin/page-templates").json()["templates"][0]["own"]
    assert c.delete("/api/admin/page-templates/storung", headers=ORIGIN).status_code == 404


def test_a_copy_is_a_draft_with_the_same_text(world):
    r = world["client"].post(f"/api/admin/pages/{row('a')['id']}/duplicate", headers=ORIGIN)
    assert (r.json()["slug"], r.json()["title"]) == ("a-copy", "A (copy)")
    copy = row("a-copy")
    assert not copy["published"]
    assert copy["markdown_content"] == row("a")["markdown_content"]
    assert copy["meta"]["status"] == "beta"


def test_moving_takes_images_links_and_the_address_along(world):
    c = world["client"]
    r = c.post(f"/api/admin/pages/{row('pic')['id']}/move-to", json={"category_id": category_of("wiki")}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    text = (world["content"] / "wiki/notes/pic.md").read_text()
    # The name was taken there by another picture.
    assert "![x](../assets/x-2.png)" in text and "[self](/p/wiki/pages/pic)" in text
    assert (world["content"] / "wiki/assets/x-2.png").read_bytes() == b"one"
    assert (world["content"] / "wiki/assets/x.png").read_bytes() == b"other"
    assert row("pic") is None
    assert site_redirects.lookup("p/docs/pages/pic") == "/p/wiki/pages/pic"
    # Moved is not deleted.
    assert c.get("/api/admin/trash").json()["pages"] == []

    r = c.post(f"/api/admin/pages/{row('a')['id']}/move-to", json={"category_id": category_of("wiki")}, headers=ORIGIN)
    assert r.json()["links_updated"] == 1
    assert "(/p/wiki/pages/a#top)" in (world["content"] / "wiki/notes/links.md").read_text()


def test_moving_within_the_project_is_another_call(world):
    r = world["client"].post(
        f"/api/admin/pages/{row('a')['id']}/move-to", json={"category_id": category_of("docs")}, headers=ORIGIN
    )
    assert (r.status_code, r.json()["detail"]) == (409, "same_project")
