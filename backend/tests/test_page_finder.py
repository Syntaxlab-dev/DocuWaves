"""Pages by title for the admin's command palette (services/page_finder.py)."""

import git
import pytest
from fastapi.testclient import TestClient

from app.services import content_sync, content_versions, db, git_content_repo, page_finder, users_store
from app.settings import settings


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def page(title, published=True):
    return f"---\norder: 1\npublished: {str(published).lower()}\ntitle: {title}\n---\n\nText.\n"


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    content = repo_dir / "content"
    write(content, "docs/_project.yml", "name: Docs\n")
    write(content, "docs/guide/_category.yml", "name: Guide\n")
    write(content, "docs/guide/uebersicht.md", page("Übersicht der Geräte"))
    write(content, "docs/guide/device-list.md", page("The device list"))
    write(content, "docs/guide/devices.md", page("Device settings", published=False))
    repository = git.Repo.init(repo_dir)
    repository.index.add([str(p.relative_to(repo_dir)) for p in content.rglob("*") if p.is_file()])
    actor = git.Actor("Test", "t@example.com")
    repository.index.commit("Inhalt", author=actor, committer=actor)
    monkeypatch.setattr(settings, "content_repo_path", str(repo_dir))
    monkeypatch.setattr(settings, "content_repo_url", "")
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "index.db"))
    monkeypatch.setattr(git_content_repo, "_repo", repository)
    monkeypatch.setattr(git_content_repo, "_mode", git_content_repo.LOCAL)
    monkeypatch.setattr(git_content_repo, "_read_repo", lambda: repository)
    git_content_repo._read_cache.clear()
    monkeypatch.setattr(content_versions, "_cache", {})
    db.init_schema()
    content_sync.full_sync()
    users_store.create_first_admin("chef", "chef-passwort-123")


def titles(query):
    return [p["title"] for p in page_finder.find(query)]


def test_drafts_are_found_and_the_closest_title_comes_first(world):
    assert titles("dev") == ["Device settings", "The device list"]
    draft = page_finder.find("device set")[0]
    assert (draft["published"], draft["project_slug"], draft["category_name"]) == (False, "docs", "Guide")


def test_case_is_folded_beyond_ascii(world):
    assert titles("übersicht") == ["Übersicht der Geräte"]


def test_every_word_has_to_match_and_nothing_finds_nothing(world):
    assert titles("device guide") == []
    assert titles("   ") == []


def test_strangers_get_no_titles(world):
    from app.main import app

    assert TestClient(app).get("/api/admin/find?q=dev").status_code == 401
