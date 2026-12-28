"""The installer's browser wizard (app/setup_wizard/server.py): who may talk
to it, and what its answers can contain."""
import hashlib
import hmac
import json
import secrets
import shutil
import socket
import subprocess
import threading
import urllib.error
import urllib.request

import pytest

from app.setup_wizard import server

CODE = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def wizard(tmp_path):
    (tmp_path / "code").write_text(CODE + "\n")
    (tmp_path / "facts").write_text("OS=Debian\nIPS=192.0.2.10 2001:db8::1 \nPORTS_BUSY=\n")
    httpd = server.make_server(tmp_path, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.dir = tmp_path
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def request(wizard, path, body=None, code=CODE, nonce=None, headers=None):
    url = f"http://127.0.0.1:{wizard.server_address[1]}{path}"
    data = None if body is None else json.dumps(body).encode()
    sent = {}
    if data is not None:
        nonce = nonce or secrets.token_hex(16)
        signature = hmac.new(code.encode(), f"{nonce}\n{path}\n".encode() + data, hashlib.sha256).hexdigest()
        sent = {"X-Nonce": nonce, "X-Signature": signature}
    sent.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=sent), timeout=10) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def call(wizard, path, body, **kwargs):
    status, raw, _ = request(wizard, path, body, **kwargs)
    return status, json.loads(raw)


def test_the_page_and_its_files_are_served(wizard):
    for path, content_type in (("/", "text/html"), ("/wizard.js", "text/javascript"), ("/wizard.css", "text/css"),
                               ("/logo.svg", "image/svg+xml")):
        status, body, headers = request(wizard, path)
        assert status == 200 and body
        assert headers["Content-Type"].startswith(content_type)
        assert "default-src 'none'" in headers["Content-Security-Policy"]
        assert headers["Cache-Control"] == "no-store"


def test_nothing_else_is_served(wizard):
    for path in ("/code", "/../code", "/server.py", "/wizard.js/../../server.py", "/api/state"):
        assert request(wizard, path)[0] == 404


def test_only_the_code_opens_it(wizard):
    assert call(wizard, "/api/state", {}, code="f" * 32) == (403, {"error": "code_invalid"})
    assert not (wizard.dir / "connected").exists()
    status, state = call(wizard, "/api/state", {})
    assert status == 200 and state["facts"]["OS"] == "Debian" and state["answers"] is None
    assert (wizard.dir / "connected").exists()


def test_a_signed_request_works_once(wizard):
    nonce = secrets.token_hex(16)
    assert call(wizard, "/api/state", {}, nonce=nonce)[0] == 200
    assert call(wizard, "/api/state", {}, nonce=nonce)[0] == 403


def test_a_signature_covers_path_and_body(wizard):
    nonce = secrets.token_hex(16)
    other = hmac.new(CODE.encode(), f"{nonce}\n/api/state\n".encode() + b"{}", hashlib.sha256).hexdigest()
    assert call(wizard, "/api/install", {}, nonce=nonce, headers={"X-Signature": other})[0] == 403
    assert call(wizard, "/api/state", {"a": 1}, nonce=nonce, headers={"X-Signature": other})[0] == 403


def test_an_oversized_body_is_refused_unread(wizard):
    assert call(wizard, "/api/state", {"a": "x" * 9000})[0] == 413


def test_the_answers_are_written_once(wizard):
    body = {"mode": "domain", "domain": "https://Docs.Example.com/", "channel": "stable", "backup": True}
    assert call(wizard, "/api/install", body) == (200, {"ok": True})
    assert (wizard.dir / "answers").read_text() == (
        "MODE=domain\nDOMAIN=docs.example.com\nREPO_URL=\nFORGEJO=0\nGIT_DOMAIN=\nCHANNEL=stable\nBACKUP=1\n"
    )
    assert call(wizard, "/api/install", {"mode": "http"}) == (400, {"error": "already_started"})
    assert call(wizard, "/api/state", {})[1]["answers"]["MODE"] == "domain"


@pytest.mark.parametrize("raw", ["", "localhost", "a b.com", "x.com\nMODE=http", "-a.com", "a..com", "1.2.3.4", "x.com;id"])
def test_what_is_not_a_domain(raw):
    with pytest.raises(server.Refused):
        server.clean_domain(raw)


def test_an_umlaut_domain_becomes_what_dns_knows():
    assert server.clean_domain("Döku.example.com") == "xn--dku-sna.example.com"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://github.com/acme/docs", "git@github.com:acme/docs.git"),
        ("https://github.com/acme/docs.git/", "git@github.com:acme/docs.git"),
        ("https://user:secret@gitlab.com/group/sub/docs", "git@gitlab.com:group/sub/docs.git"),
        ("git@git.example.com:acme/docs.git", "git@git.example.com:acme/docs.git"),
        ("ssh://git@git.example.com:2222/acme/docs.git", "ssh://git@git.example.com:2222/acme/docs.git"),
    ],
)
def test_repository_addresses(raw, expected):
    assert server.clean_repo(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "docs", "file:///etc", "ext::sh -c id", "git@-oProxyCommand=id:x", "git@host:-x", "ssh://-oX/y",
     "git@host:a b", "git@host:x\nCHANNEL=latest", "git@host:$(id)", 'git@host:x"'],
)
def test_what_is_not_a_repository(raw):
    with pytest.raises(server.Refused):
        server.clean_repo(raw)


def test_a_remote_needs_its_key():
    with pytest.raises(server.Refused, match="key_missing"):
        server.clean_answers({"mode": "http", "repo": "git@github.com:a/b.git"}, has_key=False)


def test_forgejo_next_to_docuwaves():
    def answers(**body):
        given = server.clean_answers({"forgejo": True, **body}, has_key=True)
        return given["FORGEJO"], given["GIT_DOMAIN"]

    assert answers(mode="domain", domain="docs.example.com", git_domain="https://Git.Example.com/") == ("1", "git.example.com")
    # Without a domain for DocuWaves there is none for Forgejo either: a port.
    assert answers(mode="http", git_domain="git.example.com") == ("1", "")
    assert answers(mode="proxy") == ("1", "")
    for wrong, body in (
        ("domain_invalid", {"mode": "domain", "domain": "docs.example.com"}),
        ("git_domain_same", {"mode": "domain", "domain": "docs.example.com", "git_domain": "docs.example.com"}),
        ("repo_invalid", {"mode": "http", "repo": "git@github.com:a/b.git"}),
    ):
        with pytest.raises(server.Refused, match=wrong):
            answers(**body)


@pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="needs ssh-keygen (it is in the image)")
def test_the_private_key_never_leaves(wizard):
    status, raw, _ = request(wizard, "/api/deploy-key", {"repo": "https://github.com/acme/docs"})
    answer = json.loads(raw)
    assert status == 200 and answer["public_key"].startswith("ssh-ed25519 ")
    assert answer["key_page"] == "https://github.com/acme/docs/settings/keys/new"
    assert b"PRIVATE" not in raw
    assert (wizard.dir / "deploy_key").stat().st_mode & 0o077 == 0
    # Asking again keeps the key that may already be on GitHub.
    assert call(wizard, "/api/deploy-key", {"repo": "https://github.com/acme/docs"})[1] == answer


def _resolves_to(monkeypatch, *addresses):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (address, 80)) for address in addresses]
    )


def test_a_domain_that_points_here(monkeypatch):
    _resolves_to(monkeypatch, "192.0.2.10", "2001:db8:0:0::1")
    assert server.check_domain("docs.example.com", ["192.0.2.10", "2001:db8::1"])["other"] == []


def test_a_leftover_ipv6_record_is_noticed(monkeypatch):
    _resolves_to(monkeypatch, "192.0.2.10", "2001:db8::dead")
    assert server.check_domain("docs.example.com", ["192.0.2.10", "nonsense"])["other"] == ["2001:db8::dead"]


def test_a_domain_without_an_entry(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert server.check_domain("docs.example.com", [])["addresses"] == []


def test_the_repository_check_pushes_nothing(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    assert server.check_repo(str(remote), tmp_path / "key") == {"ok": True, "empty": True}
    refs = subprocess.run(["git", "-C", str(remote), "for-each-ref"], capture_output=True, text=True, check=True)
    assert refs.stdout == ""
    assert server.check_repo(str(tmp_path / "missing.git"), tmp_path / "key")["reason"] == "not_found"


def test_progress_is_the_last_line_per_step(wizard):
    (wizard.dir / "progress").write_text("image running\nimage done\nstart running\nstart failed It did not come up\n")
    progress = call(wizard, "/api/state", {})[1]["progress"]
    assert progress == {
        "image": {"state": "done", "text": ""},
        "start": {"state": "failed", "text": "It did not come up"},
    }
