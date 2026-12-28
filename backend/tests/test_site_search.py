"""Package 3 of v3.0, end to end: what somebody may type into the search box,
where a hit leads, and what the site knows about its own search."""
import importlib

import git
import pytest
from fastapi.testclient import TestClient

from app.services import (
    content_files,
    content_sync,
    db,
    git_content_repo,
    pages_store,
    projects_store,
    search_gaps,
    search_query,
    search_settings,
    search_stats,
    search_suggest,
    session_secret,
    users_store,
)
from app.settings import settings

ORIGIN = {"Origin": "http://testserver"}
CHEF = ("chef", "chef-passwort-123")


def page(title, body, extra=""):
    return f"---\ntitle: {title}\npublished: true\n{extra}---\n\n{body}\n"


PAGES = {
    "_search.yml": "synonyms:\n  - [Passwort, Kennwort]\npins:\n  notfall: /p/docs/pages/backup\n  plan: /p/intern/pages/plan\n",
    "docs/_project.yml": "name: Docs\n",
    "docs/_glossary.yml": "Kubernetes: Verwaltet Container.\n",
    "docs/guide/_category.yml": "name: Guide\n",
    "docs/guide/backup.md": page(
        "Backup", "Einleitung.\n\n## Täglich sichern\n\nJede Nacht läuft `restic`.\n\n"
        "## Zurückspielen\n\nDen Dienst anhalten, dann das Archiv **zurück** holen.", "tags: [Betrieb, Sicherheit]\n"),
    "docs/guide/restore.md": page("Archiv prüfen", "Siehe [Backup](/p/docs/pages/backup#taeglich).", "tags: [betrieb]\n"),
    "docs/guide/login.md": page("Anmelden", "Mit dem Kennwort anmelden.\n\n```bash\ndocuwaves login --force\n```"),
    "docs/guide/mention.md": page("Erste Schritte", "Ein Backup ist wichtig. Backup, Backup, Backup und noch ein Backup."),
    "docs/guide/draft.md": "---\ntitle: Backup-Entwurf\ntags: [Betrieb]\n---\n\nSiehe [Backup](/p/docs/pages/backup).\n",
    "intern/_project.yml": "name: Intern\nvisibility: private\n",
    "intern/guide/_category.yml": "name: Guide\n",
    "intern/guide/plan.md": page("Geheimplan", "Siehe [Backup](/p/docs/pages/backup).", "tags: [Betrieb]\n"),
}


@pytest.fixture
def app(tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    for path, text in PAGES.items():
        target = repo_dir / "content" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    repository = git.Repo.init(repo_dir)
    repository.git.add(A=True)
    actor = git.Actor("Test", "t@example.com")
    repository.index.commit("Inhalt", author=actor, committer=actor)

    monkeypatch.setattr(settings, "content_repo_path", str(repo_dir))
    monkeypatch.setattr(settings, "content_repo_url", "")
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "index.db"))
    monkeypatch.setattr(settings, "search_gaps_enabled", True)
    monkeypatch.setattr(settings, "search_stats_enabled", True)
    monkeypatch.setattr(session_secret, "_SECRET_PATH", tmp_path / ".session_secret")
    monkeypatch.setattr(git_content_repo, "_read_repo", lambda: repository)
    monkeypatch.setattr(git_content_repo, "_repo", repository)
    monkeypatch.setattr(git_content_repo, "_mode", git_content_repo.LOCAL)
    git_content_repo._read_cache.clear()
    monkeypatch.setattr(search_suggest, "_cached", None)
    monkeypatch.setattr(search_settings, "_cache", None)
    search_suggest._correct_word.cache_clear()
    search_gaps.reset_rate_limits()

    db.init_schema()
    content_sync.full_sync()
    users_store.create_first_admin(*CHEF)
    return importlib.import_module("app.main").app


@pytest.fixture
def reader(app):
    return TestClient(app)


@pytest.fixture
def chef(app):
    client = TestClient(app, headers=ORIGIN)
    assert client.post("/api/auth/login", json={"username": CHEF[0], "password": CHEF[1]}).status_code == 200
    return client


def found(client, q, **params):
    return [r["page_slug"] for r in client.get("/api/public/search", params={"q": q, **params}).json()["results"]]


class TestCommands:
    def test_a_phrase_reads_past_the_markup(self, reader):
        assert found(reader, '"archiv zurück holen"') == ["backup"]
        assert found(reader, '"holen zurück"') == []

    def test_a_word_can_be_left_out(self, reader):
        assert set(found(reader, "backup")) == {"backup", "mention", "restore"}
        assert set(found(reader, "backup -wichtig")) == {"backup", "restore"}

    def test_leaving_out_a_word_keeps_the_flag_of_that_name(self, reader):
        assert found(reader, "anmelden -force") == ["login"]

    def test_only_a_word_to_leave_out_is_searched_for(self, reader):
        assert found(reader, "-wichtig") == ["mention"]

    @pytest.mark.parametrize("q", ["title:anmelden", "titel:Anmelden", "TITLE:anmeld"])
    def test_only_the_title(self, reader, q):
        assert found(reader, q) == ["login"]
        assert found(reader, "title:kennwort") == []

    def test_a_tag_whatever_its_case(self, reader):
        assert found(reader, "tag:Betrieb") == ["restore", "backup"]  # by title
        assert found(reader, "schlagwort:betrieb nacht") == ["backup"]
        assert found(reader, "tag:nirgends") == []

    def test_only_code(self, reader):
        assert found(reader, "code:force") == ["login"]
        assert found(reader, "code:kennwort") == []

    @pytest.mark.parametrize("q", ['"', "-", "title:", '-""', "tag:", "((", "AND OR NOT", '"a" "', "code:*"])
    def test_nothing_typed_is_an_error(self, reader, q):
        assert reader.get("/api/public/search", params={"q": q}).status_code == 200

    def test_a_question_to_the_chat_holds_no_commands(self):
        parsed = search_query.parse('was heißt "title:x" -y', plain=True)
        assert not parsed.filtered and parsed.words == ("was", "heißt", "title:x", "-y")


class TestRanking:
    def test_the_title_counts_more_than_many_mentions(self, reader):
        assert found(reader, "backup")[0] == "backup"

    def test_umlauts_and_their_spelling_find_the_same(self, reader):
        assert found(reader, "pruefen") == found(reader, "prüfen") == ["restore"]
        assert reader.get("/api/public/search?q=pruefen").json()["corrected"] is None

    def test_a_synonym_finds_the_page_and_is_marked(self, reader):
        answer = reader.get("/api/public/search?q=Passwort").json()
        assert [r["page_slug"] for r in answer["results"]] == ["login"]
        assert "kennwort" in answer["terms"] and answer["corrected"] is None

    def test_a_pinned_page_is_on_top_even_without_the_word(self, reader):
        results = reader.get("/api/public/search?q=Notfall").json()["results"]
        assert (results[0]["page_slug"], results[0]["pinned"]) == ("backup", True)

    def test_a_pin_never_shows_a_private_page(self, reader, chef):
        assert "plan" not in found(reader, "plan")
        assert found(chef, "plan")[0] == "plan"

    def test_a_glossary_word_is_known(self, app):
        assert search_suggest.correct("kubernetis") == "Kubernetes".lower()

    def test_more_can_be_loaded(self, reader, monkeypatch):
        first = reader.get("/api/public/search?q=backup").json()
        assert first["more"] is False
        assert found(reader, "backup", offset=1) == [r["page_slug"] for r in first["results"]][1:]


class TestWhereAHitLeads:
    def test_to_the_section_that_says_it(self, reader):
        hit = reader.get("/api/public/search?q=nacht").json()["results"][0]
        assert (hit["anchor"], hit["section"]) == ("täglich-sichern", "Täglich sichern")
        assert "Jede Nacht" in hit["snippet"]
        assert len(hit["last_updated"]) == 10

    def test_to_the_top_when_the_title_says_it_all(self, reader):
        assert reader.get("/api/public/search?q=backup").json()["results"][0]["anchor"] == ""


class TestStatistics:
    def test_found_and_not_found_are_two_lists(self, reader, chef):
        found(reader, "backup", record="true")
        found(reader, "zeppelin", record="true")
        assert [s["query"] for s in chef.get("/api/admin/search-stats").json()["searches"]] == ["backup"]
        assert [g["query"] for g in search_gaps.top()] == ["zeppelin"]

    def test_off_unless_switched_on(self, reader, chef, monkeypatch):
        monkeypatch.setattr(settings, "search_stats_enabled", False)
        found(reader, "backup", record="true")
        assert search_stats.top() == []
        assert chef.get("/api/admin/search-stats").json()["enabled"] is False
        assert reader.get("/api/public/search/popular").json() == {"queries": []}

    def test_a_chosen_hit_counts_but_not_a_signed_in_one(self, reader, chef):
        body = {"q": "Backup"}
        assert reader.post("/api/public/search/picked", json=body, headers=ORIGIN).json() == {"counted": True}
        assert chef.post("/api/public/search/picked", json=body).json() == {"counted": False}
        assert reader.post(
            "/api/public/search/picked", json={"q": "Backup", "project": "intern"}, headers=ORIGIN
        ).json() == {"counted": False}
        assert search_stats.top()[0]["hits"] == 1

    def test_popular_only_says_words_of_the_documentation(self, reader):
        for _ in range(3):
            search_stats.record("backup")
            search_stats.record("backup kauft bei uns")
        search_stats.record("archiv")
        assert reader.get("/api/public/search/popular").json() == {"queries": ["backup"]}

    def test_similar_gaps_are_one_line(self, app):
        for q in ("proxy hinzufügen", "hinzufuegen proxy", "proxi hinzufügen", "proxy löschen"):
            search_gaps.record(q)
        top = search_gaps.top()
        assert [(g["hits"], len(g["also"])) for g in top] == [(3, 2), (1, 0)]
        assert search_gaps.forget(top[0]["id"]) == 3
        assert [g["query"] for g in search_gaps.top()] == ["proxy löschen"]


class TestPagesTogether:
    def test_related_and_linked_from(self, reader):
        answer = reader.get("/api/public/projects/docs/pages/backup/related").json()
        assert [p["page_slug"] for p in answer["related"]] == ["restore"]
        assert [p["page_slug"] for p in answer["linked_from"]] == ["restore"]  # not the draft, not the private one

    def test_a_signed_in_reader_sees_the_private_link_too(self, chef):
        answer = chef.get("/api/public/projects/docs/pages/backup/related").json()
        assert {p["page_slug"] for p in answer["linked_from"]} == {"restore", "plan"}

    def test_a_private_project_answers_like_none(self, reader):
        assert reader.get("/api/public/projects/intern/pages/plan/related").status_code == 404
        assert reader.get("/api/public/index?project=intern").status_code == 404

    def test_a_to_z(self, reader):
        pages = reader.get("/api/public/index").json()["pages"]
        assert [p["title"] for p in pages] == ["Anmelden", "Archiv prüfen", "Backup", "Erste Schritte"]
        assert pages[2]["tags"] == ["Betrieb", "Sicherheit"]


class TestEditing:
    def test_synonyms_and_pins_are_saved_to_the_repo(self, chef, reader):
        body = {"synonyms": [["Archiv", "Ablage"]], "pins": [{"query": "start", "pages": ["/p/docs/pages/login"]}]}
        assert chef.put("/api/admin/search-settings", json=body).json() == body
        assert "Ablage" in (content_files.content_root() / "_search.yml").read_text(encoding="utf-8")
        assert found(reader, "ablage")[0] == "restore"
        assert found(reader, "start")[0] == "login"

    @pytest.mark.parametrize("body", [
        {"synonyms": [["allein"]], "pins": []},
        {"synonyms": [], "pins": [{"query": "x", "pages": ["https://example.com"]}]},
        {"synonyms": [], "pins": [{"query": " ", "pages": ["/p/docs/pages/login"]}]},
        {"synonyms": [], "pins": [{"query": "x", "pages": []}]},
    ])
    def test_a_wrong_entry_is_refused(self, chef, body):
        assert chef.put("/api/admin/search-settings", json=body).status_code == 400

    def test_a_broken_file_does_not_stop_the_search(self, reader):
        (content_files.content_root() / "_search.yml").write_text("synonyms: [", encoding="utf-8")
        assert found(reader, "nacht") == ["backup"]

    def test_tags_are_saved_as_written_once_each(self, chef):
        project = projects_store.get_project_by_slug("docs")
        login = pages_store.get_page_by_slug(project["id"], "login")
        meta = chef.put(f"/api/admin/pages/{login['id']}/meta", json={"tags": [" Erste  Hilfe", "erste hilfe", ""]}).json()
        assert meta == {"meta": {"tags": ["Erste Hilfe"]}}
