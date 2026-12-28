"""Package 1 of v3.0, end to end: page properties, the operator's redirects,
and the addresses other programs ask for (routers/discovery.py)."""
import importlib
import json
from xml.etree import ElementTree

import frontmatter
import git
import pytest
from fastapi.testclient import TestClient

from app import http_responses
from app.routers import sitemap
from app.services import (
    changelog,
    content_files,
    content_sync,
    content_versions,
    db,
    git_content_repo,
    page_markdown,
    pages_store,
    projects_store,
    session_secret,
    site_redirects,
    users_store,
)
from app.settings import settings


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def page(title, body, extra="", published=True):
    return f"---\ntitle: {title}\norder: 1\npublished: {'true' if published else 'false'}\n{extra}---\n\n{body}\n"


INTRO = """The intro of {{project}}.

![Shot](../assets/a%20b.png) and [setup](setup.md#first) and [there](/p/docs/pages/tokens) and [out](https://x.test/y)

```
![Not touched](../assets/x.png)
```

After the code: ![Again](../assets/x.png)"""


@pytest.fixture
def content(tmp_path):
    return tmp_path / "repo" / "content"


@pytest.fixture
def world(tmp_path, content, monkeypatch):
    repo_dir = tmp_path / "repo"
    write(content, "docs/_project.yml", "name: Docs\ndescription: All about it\n")
    write(content, "docs/guide/_category.yml", "name: Guide\n")
    write(content, "docs/guide/intro.md", page(
        "Intro", INTRO,
        "description: What this is about.\nimage: ../assets/cover.png\naliases: [Old Intro, start]\nweight: 7\n",
    ))
    write(content, "docs/guide/setup.md", page("Setup", "A draft.", "aliases: [secret]\n", published=False))
    write(content, "docs/guide/hidden.md", page("Hidden", "Not for search engines.", "noindex: true\n"))
    write(content, "docs/api/_category.yml", "name: API\n")
    write(content, "docs/api/tokens.md", page("Tokens", "About tokens."))
    write(content, "docs/assets/cover.png", "x")
    write(content, "private/_project.yml", "name: Private\nvisibility: private\n")
    write(content, "private/a/_category.yml", "name: A\n")
    write(content, "private/a/inside.md", page("Inside", "Private words."))
    repository = git.Repo.init(repo_dir)
    repository.index.add([str(p.relative_to(repo_dir)) for p in content.rglob("*") if p.is_file()])
    actor = git.Actor("Test", "t@example.com")
    repository.index.commit("Inhalt", author=actor, committer=actor)

    monkeypatch.setattr(settings, "content_repo_path", str(repo_dir))
    monkeypatch.setattr(settings, "content_repo_url", "")
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "index.db"))
    monkeypatch.setattr(settings, "webhook_urls", ())
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "public_base_url", "")
    monkeypatch.setattr(session_secret, "_SECRET_PATH", tmp_path / ".session_secret")
    monkeypatch.setattr(git_content_repo, "_read_repo", lambda: repository)
    monkeypatch.setattr(git_content_repo, "_repo", repository)
    monkeypatch.setattr(git_content_repo, "_mode", git_content_repo.LOCAL)
    monkeypatch.setattr(content_versions, "_cache", {})
    monkeypatch.setattr(changelog, "_cache", None)
    monkeypatch.setattr(site_redirects, "_cache", None)
    git_content_repo._read_cache.clear()

    db.init_schema()
    content_sync.full_sync()
    return TestClient(importlib.import_module("app.main").app)


def sign_in(client):
    users_store.create_user("ada", "a long password 1", "admin")
    r = client.post(
        "/api/auth/login", json={"username": "ada", "password": "a long password 1"},
        headers={"Origin": "http://testserver"},
    )
    assert r.status_code == 200, r.text


def get_page(slug):
    project = projects_store.get_project_by_slug("docs")
    return pages_store.get_page_by_slug(project["id"], slug)


# ---- Page properties ----


def test_properties_are_read_and_wrong_ones_dropped():
    assert content_files.page_meta(
        {"description": "  Two\n lines ", "image": "x.png", "noindex": True, "aliases": ["Alt Name", 12, None, "alt-name"]}
    ) == {"description": "Two lines", "image": "x.png", "noindex": True, "aliases": ["alt-name", "12"]}
    assert content_files.page_meta({"description": ["x"], "noindex": "yes", "aliases": "one"}) == {}


def test_a_save_keeps_the_keys_it_does_not_know(world, content):
    paths = content_files.write_page("docs", "guide", "intro", "Intro 2", "New text", 3, True)
    assert paths
    data = frontmatter.loads((content / "docs/guide/intro.md").read_text(encoding="utf-8")).metadata
    assert data["weight"] == 7 and data["aliases"] == ["Old Intro", "start"] and data["order"] == 3


def test_the_admin_sets_and_clears_properties(world, content):
    sign_in(world)
    current = get_page("tokens")
    url = f"/api/admin/pages/{current['id']}/meta"
    body = {"description": "About API tokens.", "image": "", "noindex": True, "aliases": ["API Keys", "tokens"]}
    r = world.put(url, json=body, headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    # Its own slug is not another name for it.
    assert r.json()["meta"] == {"description": "About API tokens.", "noindex": True, "aliases": ["api-keys"]}
    assert "noindex: true" in (content / "docs/api/tokens.md").read_text(encoding="utf-8")
    blank = {"description": "", "noindex": False, "aliases": []}
    world.put(url, json=blank, headers={"Origin": "http://testserver"})
    assert set(frontmatter.loads((content / "docs/api/tokens.md").read_text(encoding="utf-8")).metadata) == {
        "title", "order", "published",
    }


def test_approval_projects_do_not_publish_words_through_properties(world, content):
    write(content, "docs/_project.yml", "name: Docs\nreview: required\n")
    content_sync.full_sync()
    current = get_page("tokens")
    with pytest.raises(pages_store.ReviewRequiredError):
        pages_store.set_meta(current["id"], {"description": "Unseen"}, "Ada")
    assert pages_store.set_meta(current["id"], {"noindex": True}, "Ada")["meta"] == {"noindex": True}


def test_an_alias_redirects_unless_it_is_a_drafts(world):
    r = world.get("/api/public/projects/docs/pages/old-intro", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"].endswith("/pages/intro")
    assert world.get("/api/public/projects/docs/pages/secret").status_code == 404


# ---- The operator's redirects ----


def test_redirects_match_exactly_then_by_prefix(world, content):
    write(content, "_redirects.yml", (
        "paths:\n"
        "  /alt/install.html: /p/docs/pages/intro\n"
        "  /alt/*: /p/docs/pages/*\n"
        "  /alt/deep/*: https://x.test/\n"
        "  /one: /two\n"
        "  /two: /p/docs\n"
        "  /loop: /pool\n"
        "  /pool: /loop\n"
        "  /bad: //evil.test\n"
        "  /worse: 'javascript:alert(1)'\n"
        "  /p/docs/pages/tokens: /p/docs\n"
        "  /p/private/pages/x: /p/docs\n"
        "  /admin/x: /p/docs\n"
    ))
    assert site_redirects.lookup("alt/install.html") == "/p/docs/pages/intro"
    assert site_redirects.lookup("alt/a b\r\nX: y") == "/p/docs/pages/a%20b%0D%0AX%3A%20y"
    assert site_redirects.lookup("alt/deep/x") == "https://x.test/"
    assert site_redirects.lookup("one/") == "/p/docs"
    for nothing in ("loop", "bad", "worse", "admin/x", "p/docs/pages/tokens", "p/private/pages/x", "other", ""):
        assert site_redirects.lookup(nothing) is None, nothing


def test_the_admin_writes_redirects(world, content):
    assert world.get("/api/admin/redirects").status_code == 401
    sign_in(world)
    origin = {"Origin": "http://testserver"}
    ok = {"redirects": [{"source": "wiki/Setup.php?x=1", "target": "/p/docs"}]}
    r = world.put("/api/admin/redirects", json=ok, headers=origin)
    assert r.json() == {"redirects": [{"source": "/wiki/Setup.php", "target": "/p/docs"}]}, r.text
    for source, target in [("/", "/p/docs"), ("/a*b", "/p/docs"), ("/a", "p/docs"), ("/a", "//evil.test"), ("/a", "/x\ny")]:
        bad = {"redirects": [{"source": source, "target": target}]}
        assert world.put("/api/admin/redirects", json=bad, headers=origin).status_code == 400, (source, target)
    assert site_redirects.read() == {"/wiki/Setup.php": "/p/docs"}


# ---- llms.txt and Markdown ----


def test_llms_txt_lists_public_pages(world):
    text = world.get("/llms.txt").text
    assert "- [Intro](http://testserver/p/docs/pages/intro.md): What this is about." in text
    assert "Tokens" in text
    for absent in ("Hidden", "Setup", "Private", "Inside"):
        assert absent not in text
    assert world.get("/p/docs/llms.txt").text.startswith("# Docs\n\n> All about it\n\n## ")
    full = world.get("/llms-full.txt").text
    assert "The intro of Docs." in full and "Private words" not in full and "A draft" not in full
    assert world.get("/p/private/llms.txt").status_code == 404


def test_ai_crawlers_off(world, monkeypatch):
    assert "GPTBot" not in world.get("/robots.txt").text
    monkeypatch.setattr(settings, "ai_crawlers", False)
    assert world.get("/llms.txt").status_code == 404
    robots = world.get("/robots.txt").text
    assert "User-agent: GPTBot\n" in robots and "Disallow: /\n\nUser-agent: *\nAllow: /\n" in robots


def test_a_page_as_markdown_stands_alone(world):
    r = world.get("/p/docs/pages/intro.md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert r.headers["link"] == '<http://testserver/p/docs/pages/intro>; rel="canonical"'
    assert r.headers["x-robots-tag"] == "noindex"
    assert r.text.startswith("# Intro\n\nThe intro of Docs.")
    assert "](http://testserver/api/public/assets/docs/assets/a%20b.png)" in r.text
    assert "](http://testserver/p/docs/pages/setup.md#first)" in r.text
    assert "](http://testserver/p/docs/pages/tokens)" in r.text and "](https://x.test/y)" in r.text
    assert "![Not touched](../assets/x.png)" in r.text
    assert "![Again](http://testserver/api/public/assets/docs/assets/x.png)" in r.text
    for missing in ("/p/docs/pages/setup.md", "/p/docs/v9/pages/intro.md", "/de/p/docs/pages/intro.md"):
        assert world.get(missing).status_code == 404, missing
    moved = world.get("/p/docs/pages/start.md", follow_redirects=False)
    assert moved.status_code == 301 and moved.headers["location"] == "/p/docs/pages/intro.md"


def test_markdown_never_leaves_the_project():
    assert page_markdown.absolute_links("![x](../../../etc/passwd)", "http://h", "docs", "", "guide") == (
        "![x](../../../etc/passwd)"
    )


def test_private_markdown_needs_a_session(world):
    assert world.get("/p/private/pages/inside.md").status_code == 404
    sign_in(world)
    r = world.get("/p/private/pages/inside.md")
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store" and "etag" not in r.headers


# ---- OpenSearch, security.txt, badge, oEmbed, JSON feed ----


def test_opensearch_and_suggestions(world):
    root = ElementTree.fromstring(world.get("/opensearch.xml").text)
    templates = [u.get("template") for u in root.iter("{http://a9.com/-/spec/opensearch/1.1/}Url")]
    assert templates[0] == "http://testserver/search?q={searchTerms}"
    sign_in(world)  # signed in or not: nothing private in the address bar
    r = world.get("/api/public/search/suggestions", params={"q": "about tokens"})
    query, titles, projects, urls = r.json()
    assert (query, titles[0], projects[0], urls[0]) == (
        "about tokens", "Tokens", "Docs", "http://testserver/p/docs/pages/tokens",
    )
    assert world.get("/api/public/search/suggestions", params={"q": "private"}).json()[1] == []


def test_security_txt(world, monkeypatch):
    assert world.get("/.well-known/security.txt").status_code == 404
    monkeypatch.setattr(settings, "security_contact", ("sec@x.test", "https://x.test/report"))
    text = world.get("/.well-known/security.txt").text
    assert "Contact: mailto:sec@x.test\nContact: https://x.test/report\nExpires: 2" in text
    assert world.get("/security.txt").text == text


def test_badges(world):
    svg = world.get("/p/docs/badge.svg").text
    assert ElementTree.fromstring(svg).get("aria-label") == "docs: 3 pages"
    named = world.get("/p/docs/badge.svg", params={"label": '"><script>'}).text
    assert "<script>" not in named and ElementTree.fromstring(named) is not None
    assert "docs updated" in world.get("/p/docs/badge.svg?show=updated").text
    assert world.get("/p/private/badge.svg").status_code == 404


def test_oembed(world):
    r = world.get("/oembed", params={"url": "http://testserver/p/docs/pages/intro"})
    assert r.json()["title"] == "Intro" and "What this is about." in r.json()["html"]
    for foreign in ("http://other.test/p/docs/pages/intro", "http://testserver/p/docs/pages/setup",
                    "http://testserver/p/private/pages/inside", "http://testserver/nope", "http://[bad"):
        assert world.get("/oembed", params={"url": foreign}).status_code == 404, foreign
    assert world.get("/oembed", params={"url": "http://testserver/", "format": "xml"}).status_code == 501


@pytest.mark.parametrize("path", ["/feed", "/p/docs/feed", "/p/docs/c/api/feed", "/p/docs/pages/tokens/feed"])
def test_json_feeds_match_the_rss(world, path):
    r = world.get(path + ".json")
    assert r.headers["content-type"].startswith("application/feed+json")
    data = r.json()
    assert data["feed_url"] == f"http://testserver{path}.json"
    assert len(data["items"]) == world.get(path + ".xml").text.count("<item>") > 0
    assert "New: Tokens" in [i["title"] for i in data["items"]]
    assert "Private words" not in json.dumps(data)


# ---- Sitemap ----


def test_the_sitemap_leaves_noindex_pages_out(world):
    text = world.get("/sitemap.xml").text
    assert "/p/docs/pages/intro<" in text and "hidden" not in text and "xhtml" not in text


def test_the_sitemap_names_every_language(world, content):
    write(content, "_site.yml", "languages: [en, de]\n")
    content_sync.full_sync()
    root = ElementTree.fromstring(world.get("/sitemap.xml").text)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    entry = next(u for u in root.findall("s:url", ns) if u.find("s:loc", ns).text.endswith("/de/p/docs/pages/tokens"))
    assert {link.get("hreflang"): link.get("href") for link in entry.findall("x:link", ns)} == {
        "en": "http://testserver/en/p/docs/pages/tokens",
        "de": "http://testserver/de/p/docs/pages/tokens",
        "x-default": "http://testserver/en/p/docs/pages/tokens",
    }


def test_a_big_sitemap_is_split(world, monkeypatch):
    whole = world.get("/sitemap.xml").text.count("<url>")
    assert world.get("/sitemap-1.xml").status_code == 404
    monkeypatch.setattr(sitemap, "_MAX_URLS", 2)
    index = world.get("/sitemap.xml").text
    parts = index.count("<sitemap>")
    assert "<sitemapindex" in index and parts == -(-whole // 2)
    assert sum(world.get(f"/sitemap-{n}.xml").text.count("<url>") for n in range(1, parts + 1)) == whole
    assert world.get(f"/sitemap-{parts + 1}.xml").status_code == 404


# ---- Answers ----


def test_an_unchanged_answer_is_304(world):
    first = world.get("/api/public/projects/docs")
    etag = first.headers["etag"]
    again = world.get("/api/public/projects/docs", headers={"If-None-Match": f'"other", {etag}'})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == etag
    assert world.get("/api/public/projects/docs", headers={"If-None-Match": '"x"'}).status_code == 200
    assert "etag" not in world.get("/api/auth/me").headers


def test_text_is_compressed(world):
    r = world.get("/openapi.json", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and r.json()["info"]["title"] == "DocuWaves API"


def test_security_headers(world):
    public = world.get("/robots.txt").headers
    assert public["x-content-type-options"] == "nosniff" and "x-frame-options" not in public
    assert "x-robots-tag" not in public
    admin = world.get("/admin").headers
    assert admin["x-frame-options"] == "SAMEORIGIN" and admin["x-robots-tag"] == "noindex"
    assert world.get("/api/public/projects").headers["x-robots-tag"] == "noindex"


def test_long_answers_are_passed_on_whole(monkeypatch):
    import asyncio

    monkeypatch.setattr(http_responses, "_MAX_BUFFER", 3)
    sent = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
        for part in (b"ab", b"cd", b"ef"):
            await send({"type": "http.response.body", "body": part, "more_body": True})
        await send({"type": "http.response.body", "body": b""})

    async def send(message):
        sent.append(message)

    asyncio.run(http_responses.Revalidation(app)(
        {"type": "http", "method": "GET", "path": "/x.txt", "headers": []}, None, send
    ))
    assert b"".join(m.get("body", b"") for m in sent) == b"abcdef"
    assert [m.get("more_body", False) for m in sent[1:]] == [True, True, False]
