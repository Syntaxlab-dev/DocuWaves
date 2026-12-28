"""The web server behind the installer's browser wizard.

installer/install.sh starts it from the DocuWaves image, before anything is
installed, with one directory shared between the two (WIZARD_DIR):

    code         installer -> here   the setup code, also in the link it prints
    facts        installer -> here   KEY=VALUE lines about the server
    connected    here -> installer   exists once a browser has opened the link
    answers      here -> installer   KEY=VALUE lines, written once, at the end
    deploy_key   here -> installer   the SSH key for the content remote, if any
    progress     installer -> here   one "<step> <running|done|skipped|failed> [text]"
                                     line per change

That directory is ALL this process can touch: no Docker socket, no
capabilities, a read-only container. It collects answers; the installer,
which has root, reads them as data and checks every one of them again.

The page is served over plain HTTP, because there is no domain yet and so no
certificate. Two things follow from that:

* The setup code never crosses the wire. It is in the link's #fragment,
  which browsers do not send, and every request is signed with it
  (HMAC-SHA256 over a one-time nonce, the path and the body). Someone
  listening in can neither act as the wizard nor claim the instance
  afterwards, when the same code protects the first account.
* The page asks for no secret. The admin password is chosen later, in
  DocuWaves itself; the content remote uses a key pair made here, of which
  only the public half is ever shown.

Standard library only, on purpose: nothing of the app is imported, so the
wizard cannot fail over a database or a setting that does not exist yet.
"""

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE_DIR = Path(__file__).parent / "page"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/wizard.css": ("wizard.css", "text/css; charset=utf-8"),
    "/wizard.js": ("wizard.js", "text/javascript; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}
# The app's own font, out of the built frontend the image carries. Without it
# (a checkout, say) the page uses the system's.
FONTS = Path(__file__).parents[2] / "static" / "assets"
MAX_BODY = 8 * 1024
MAX_NONCES = 100_000

DOMAIN_RE = re.compile(r"(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]")
# host, optional port, path -- the characters that need no quoting anywhere
# (.env, a shell, a URL). Neither part may start with "-": ssh and git would
# read that as an option.
_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"
_PATH = r"[A-Za-z0-9_~][A-Za-z0-9._~/-]*"
SCP_RE = re.compile(rf"git@({_HOST}):({_PATH})")
SSH_RE = re.compile(rf"ssh://(?:[A-Za-z0-9][A-Za-z0-9._-]*@)?({_HOST})(?::\d{{1,5}})?/({_PATH})")
HTTPS_RE = re.compile(rf"https?://(?:[^/@\s]*@)?({_HOST})/({_PATH})")


class Refused(Exception):
    """An answer that cannot be used; the message is a key the page translates."""


# ---- the answers ----


def clean_domain(raw: object) -> str:
    """The bare name out of whatever was pasted: a URL, capitals, a path."""
    value = re.sub(r"^https?://", "", str(raw or "").strip().lower())
    value = value.split("/", 1)[0].rstrip(".")
    try:
        value = value.encode("idna").decode("ascii")  # döku.example -> xn--...
    except UnicodeError:
        raise Refused("domain_invalid") from None
    if not DOMAIN_RE.fullmatch(value):
        raise Refused("domain_invalid")
    return value


def clean_repo(raw: object) -> str:
    """An SSH address for the repository. The https:// address people copy
    out of the browser is turned into it: the wizard signs in with a key."""
    value = str(raw or "").strip().rstrip("/")
    if match := HTTPS_RE.fullmatch(value):
        host, path = match.groups()
        value = f"git@{host}:{path if path.endswith('.git') else path + '.git'}"
    if not (SCP_RE.fullmatch(value) or SSH_RE.fullmatch(value)):
        raise Refused("repo_invalid")
    return value


def key_page(repo_url: str) -> str:
    """Where to add a deploy key, for the hosts whose address for it is
    known; "" otherwise."""
    match = SCP_RE.fullmatch(repo_url)
    if not match:
        return ""
    host, path = match.groups()
    path = path.removesuffix(".git")
    if host == "github.com":
        return f"https://github.com/{path}/settings/keys/new"
    if host == "gitlab.com":
        return f"https://gitlab.com/{path}/-/settings/repository#js-deploy-keys-settings"
    if host == "codeberg.org":
        return f"https://codeberg.org/{path}/settings/keys"
    return ""


def clean_answers(body: dict, has_key: bool) -> dict[str, str]:
    mode = body.get("mode")
    if mode not in ("domain", "http", "proxy"):
        raise Refused("mode_invalid")
    domain = ""
    if mode == "domain" or (mode == "proxy" and body.get("domain")):
        domain = clean_domain(body.get("domain"))
    repo = clean_repo(body["repo"]) if body.get("repo") else ""
    if repo and not has_key:
        raise Refused("key_missing")
    # A Git server of one's own instead: Forgejo, installed next to
    # DocuWaves. Next to a DocuWaves with a domain it needs one as well.
    forgejo = bool(body.get("forgejo"))
    git_domain = ""
    if forgejo and repo:
        raise Refused("repo_invalid")
    if forgejo and (mode == "domain" or (mode == "proxy" and body.get("git_domain"))):
        git_domain = clean_domain(body.get("git_domain"))
        if git_domain == domain:
            raise Refused("git_domain_same")
    channel = body.get("channel", "stable")
    if channel not in ("stable", "latest"):
        raise Refused("channel_invalid")
    return {
        "MODE": mode,
        "DOMAIN": domain,
        "REPO_URL": repo,
        "FORGEJO": "1" if forgejo else "0",
        "GIT_DOMAIN": git_domain,
        "CHANNEL": channel,
        "BACKUP": "1" if body.get("backup", True) else "0",
    }


# ---- the shared directory ----


class Exchange:
    def __init__(self, directory: Path):
        self.dir = directory
        self.code = (directory / "code").read_text(encoding="utf-8").strip()
        if len(self.code) < 16:
            raise SystemExit("The setup code is missing or too short.")
        # Says "this is the same wizard" to a request for a domain (see
        # /ping); public, and unrelated to the code.
        self.id = secrets.token_hex(8)
        self.lock = threading.Lock()
        self._nonces: set[str] = set()

    def facts(self) -> dict[str, str]:
        try:
            lines = (self.dir / "facts").read_text(encoding="utf-8").splitlines()
        except OSError:
            return {}
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def answers(self) -> dict[str, str] | None:
        try:
            lines = (self.dir / "answers").read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def progress(self) -> dict[str, dict[str, str]]:
        try:
            lines = (self.dir / "progress").read_text(encoding="utf-8").splitlines()
        except OSError:
            return {}
        steps: dict[str, dict[str, str]] = {}
        for line in lines:
            step, state, text = (line.split(" ", 2) + ["", ""])[:3]
            if state:
                steps[step] = {"state": state, "text": text}
        return steps

    def verify(self, nonce: str, signature: str, path: str, body: bytes) -> bool:
        if not re.fullmatch(r"[0-9a-f]{32}", nonce):
            return False
        message = f"{nonce}\n{path}\n".encode() + body
        expected = hmac.new(self.code.encode(), message, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected.encode(), signature.encode("utf-8", "replace")):
            return False
        # Only correctly signed nonces are remembered, so a stranger cannot
        # fill the set.
        with self.lock:
            if nonce in self._nonces or len(self._nonces) >= MAX_NONCES:
                return False
            self._nonces.add(nonce)
        return True

    def save_answers(self, answers: dict[str, str]) -> None:
        with self.lock:
            target = self.dir / "answers"
            if target.exists():
                raise Refused("already_started")
            partial = self.dir / "answers.partial"
            partial.write_text("".join(f"{k}={v}\n" for k, v in answers.items()), encoding="utf-8")
            partial.replace(target)  # the installer never sees half a file

    # ---- the content remote ----

    @property
    def key_path(self) -> Path:
        return self.dir / "deploy_key"

    def public_key(self) -> str:
        with self.lock:
            if not self.key_path.exists():
                subprocess.run(
                    ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "docuwaves", "-f", str(self.key_path)],
                    check=True, capture_output=True, timeout=30,
                )
        return self.key_path.with_suffix(".pub").read_text(encoding="utf-8").strip()


# ---- checks ----


def check_domain(domain: str, server_ips: list[str]) -> dict:
    """What the name resolves to, and whether every address is one of this
    server's. Every one: Let's Encrypt prefers IPv6, so a leftover AAAA
    record to an old host breaks the certificate while the A record is right."""
    try:
        found = sorted({info[4][0] for info in socket.getaddrinfo(domain, 80, type=socket.SOCK_STREAM)})
    except (OSError, UnicodeError):
        found = []
    known = {_ip(ip) for ip in server_ips} - {None}
    return {
        "domain": domain,
        "addresses": found,
        "other": [ip for ip in found if _ip(ip) not in known],
    }


def _ip(value: str):
    try:
        return ipaddress.ip_address(value.strip("[]").split("%", 1)[0])
    except ValueError:
        return None


def check_repo(repo_url: str, key_path: Path) -> dict:
    """Signs in to the remote with the deploy key and asks to push, without
    pushing anything (--dry-run): the write access DocuWaves needs, not just
    read access."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": tmp,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_SSH_COMMAND": f"ssh -i {key_path} -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10 "
            f"-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile={tmp}/known_hosts",
            "GIT_AUTHOR_NAME": "DocuWaves", "GIT_AUTHOR_EMAIL": "docuwaves@local",
            "GIT_COMMITTER_NAME": "DocuWaves", "GIT_COMMITTER_EMAIL": "docuwaves@local",
        }

        def git(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                ["git", *args], cwd=tmp, env=env, capture_output=True, text=True, errors="replace", timeout=40
            )

        try:
            heads = git("ls-remote", "--heads", "--", repo_url)
            if heads.returncode != 0:
                return {"ok": False, "reason": _git_reason(heads.stderr), "detail": _last_lines(heads.stderr)}
            git("init", "-q")
            git("commit", "-q", "--allow-empty", "-m", "check")
            push = git("push", "--dry-run", "--", repo_url, "HEAD:refs/heads/docuwaves-setup-check")
            if push.returncode != 0:
                return {"ok": False, "reason": "read_only", "detail": _last_lines(push.stderr)}
        except subprocess.TimeoutExpired:
            return {"ok": False, "reason": "unreachable", "detail": ""}
    return {"ok": True, "empty": not heads.stdout.strip()}


def _git_reason(stderr: str) -> str:
    text = stderr.lower()
    if "permission denied" in text:
        return "key_refused"
    if "not found" in text or "does not exist" in text or "does not appear" in text:
        return "not_found"
    return "unreachable"


def _last_lines(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("Warning: Permanently added")]
    return "\n".join(lines[-4:])[:600]


# ---- HTTP ----


class Handler(BaseHTTPRequestHandler):
    exchange: Exchange
    server_version = "DocuWaves"
    sys_version = ""
    timeout = 60  # a connection that sends nothing does not hold its thread

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/ping":
            # Asked by the page through the DOMAIN somebody typed: the right
            # id coming back proves the name leads here and the port is open.
            self._json(200, {"id": self.exchange.id}, {"Access-Control-Allow-Origin": "*"})
            return
        if path in FILES:
            name, content_type = FILES[path]
            self._send(200, (PAGE_DIR / name).read_bytes(), content_type)
            return
        if path == "/font.woff2":
            font = next(iter(sorted(FONTS.glob("figtree-latin-wght-normal*.woff2"))), None)
            self._send(200 if font else 404, font.read_bytes() if font else b"", "font/woff2")
            return
        if path.startswith("/admin"):  # somebody guessed the address of the app
            self._send(302, b"", "text/plain", {"Location": "/"})
            return
        self._json(404, {"error": "not_found"})

    do_HEAD = do_GET

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            self._json(413, {"error": "too_large"})
            return
        raw = self.rfile.read(length)
        if not self.exchange.verify(
            self.headers.get("X-Nonce", ""), self.headers.get("X-Signature", ""), self.path, raw
        ):
            self._json(403, {"error": "code_invalid"})
            return
        action = ACTIONS.get(self.path)
        if action is None:
            self._json(404, {"error": "not_found"})
            return
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self._json(400, {"error": "bad_request"})
            return
        try:
            self._json(200, action(self.exchange, body))
        except Refused as exc:
            self._json(400, {"error": str(exc)})
        except (OSError, subprocess.SubprocessError) as exc:
            self.log_error("%s: %r", self.path, exc)
            self._json(500, {"error": "internal"})

    def _json(self, status: int, data: dict, headers: dict[str, str] | None = None) -> None:
        self._send(status, json.dumps(data).encode(), "application/json", headers)

    def _send(self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # no-store: DocuWaves answers on this same address minutes later.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        # connect-src: the page asks the chosen domain, over http and later
        # https, whether it answers.
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
            "connect-src 'self' http: https:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_request(self, code="-", size="-") -> None:
        pass  # errors only


def _state(exchange: Exchange, body: dict) -> dict:
    (exchange.dir / "connected").touch()
    return {
        "id": exchange.id,
        "facts": exchange.facts(),
        "answers": exchange.answers(),
        "progress": exchange.progress(),
    }


def _check_domain(exchange: Exchange, body: dict) -> dict:
    ips = exchange.facts().get("IPS", "").split()
    # The address in the browser's address bar is this server's too, even
    # where the server itself only knows a private one (most clouds).
    ips.append(str(body.get("via", "")))
    return check_domain(clean_domain(body.get("domain")), ips)


def _deploy_key(exchange: Exchange, body: dict) -> dict:
    repo = clean_repo(body.get("repo"))
    return {"repo": repo, "public_key": exchange.public_key(), "key_page": key_page(repo)}


def _check_repo(exchange: Exchange, body: dict) -> dict:
    repo = clean_repo(body.get("repo"))
    exchange.public_key()
    return check_repo(repo, exchange.key_path)


def _install(exchange: Exchange, body: dict) -> dict:
    exchange.save_answers(clean_answers(body, exchange.key_path.exists()))
    return {"ok": True}


ACTIONS = {
    "/api/state": _state,
    "/api/check-domain": _check_domain,
    "/api/deploy-key": _deploy_key,
    "/api/check-repo": _check_repo,
    "/api/install": _install,
}


def make_server(directory: Path, host: str = "0.0.0.0", port: int = 8000) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"exchange": Exchange(directory)})
    return ThreadingHTTPServer((host, port), handler)


def main() -> None:
    make_server(Path(os.environ.get("WIZARD_DIR", "/wizard"))).serve_forever()
