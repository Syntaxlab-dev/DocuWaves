#!/bin/sh
# DocuWaves installer.
#
#   curl -fsSL https://get.docuwaves.app | sudo sh
#   curl -fsSL https://get.docuwaves.app | sudo sh -s -- --domain docs.example.com
#
# Sets up one DocuWaves instance on this server, in /opt/docuwaves:
# Docker (if it is missing, after asking), the DocuWaves container, Caddy in
# front of it for HTTPS, a daily backup, and the `docuwaves` command that
# runs it all afterwards. Re-running it on a server that already has an
# installation changes nothing -- that is what `docuwaves update` is for.
#
# It asks its questions in the browser (it prints a link) or, if you prefer,
# right here in the terminal.
#
# Plain POSIX sh, so it runs as `| sh` on any distribution; read it before
# you run it -- it is meant to be read.
#
# Options (all optional; without them it asks):
#   --web                ask in the browser, without offering the terminal
#   --terminal           ask in the terminal, without offering the browser
#   --web-port PORT      the wizard's port (default: 80, or 8090 if 80 is taken)
#   --domain NAME        serve on NAME with an HTTPS certificate from Let's Encrypt
#   --no-domain          plain HTTP on port 80 for now (`docuwaves domain` later)
#   --no-proxy           no Caddy: DocuWaves on 127.0.0.1:8091, for your own proxy
#   --listen ADDR:PORT   with --no-proxy, where to listen instead (e.g. 0.0.0.0:8091)
#   --repo-url URL       a Git remote for the content (https:// or git@...)
#   --repo-ssh-key FILE  the private key for a git@/ssh:// remote
#                        (for https://, the token is asked for, or read from
#                        the DOCUWAVES_REPO_TOKEN environment variable)
#   --forgejo            install Forgejo too, a Git server of your own, and push
#                        the content there (instead of --repo-url)
#   --git-domain NAME    the domain Forgejo gets, e.g. git.example.com (implies
#                        --forgejo; without it, Forgejo is on port 3000)
#   --channel NAME       stable (default), latest, or a version like 1.2
#   --dir PATH           install somewhere other than /opt/docuwaves
#   --no-backup-timer    no daily backup
#   --offsite            also copy every backup, encrypted, to S3 or SFTP
#                        (asks for the target; later: docuwaves offsite setup)
#   --yes                ask nothing; take the defaults for anything not given
#   --image REF          a different image altogether (for testing)
set -eu

# Everything is one function, called on the last line: `curl | sh` runs
# nothing until all of it has arrived, so a connection that drops half way
# cannot leave half an installation.
main() {

DIR=/opt/docuwaves
CHANNEL=stable
IMAGE=""
DOMAIN=""
DOMAIN_SET=0
PROXY=1
LISTEN=127.0.0.1:8091
REPO_URL=""
REPO_KEY_FILE=""
REPO_TOKEN="${DOCUWAVES_REPO_TOKEN:-}"
FORGEJO=0
GIT_DOMAIN=""
FORGEJO_PASSWORD=""
BACKUP_TIMER=1
OFFSITE=0
YES=0
CHANNEL_SET=0
IMAGE_READY=0
WEB=ask
WEB_PORT=""
REGISTRY_IMAGE=ghcr.io/syntaxlab-dev/docuwaves
CLI_IN_IMAGE=/usr/share/docuwaves/docuwaves
# The same as in the docuwaves command, which does everything else about it.
FORGEJO_IMAGE=codeberg.org/forgejo/forgejo:15

if [ -t 1 ]; then
  BOLD=$(printf '\033[1m') DIM=$(printf '\033[2m') RED=$(printf '\033[31m')
  GREEN=$(printf '\033[32m') YELLOW=$(printf '\033[33m') RESET=$(printf '\033[0m')
else
  BOLD="" DIM="" RED="" GREEN="" YELLOW="" RESET=""
fi

say() { printf '%s\n' "$*"; }
step() { printf '\n%s==>%s %s\n' "$BOLD" "$RESET" "$*"; }
ok() { printf '%s✓%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '%s!%s %s\n' "$YELLOW" "$RESET" "$*" >&2; }
die() {
  printf '%s✗%s %s\n' "$RED" "$RESET" "$*" >&2
  wizard_failed "$*"
  exit 1
}

# Questions go to the terminal, not to stdin: under `curl ... | sh`, stdin is
# this script.
can_ask() { [ "$YES" = 0 ] && (: </dev/tty >/dev/tty) 2>/dev/null; }

ask() { # ask VAR "Question" "default"
  printf '%s%s%s %s[%s]%s ' "$BOLD" "$2" "$RESET" "$DIM" "$3" "$RESET" >/dev/tty
  IFS= read -r _answer </dev/tty || _answer=""
  [ -n "$_answer" ] || _answer=$3
  eval "$1=\$_answer"
}

ask_secret() { # ask_secret VAR "Question"
  printf '%s%s%s ' "$BOLD" "$2" "$RESET" >/dev/tty
  stty -echo </dev/tty 2>/dev/null || true
  IFS= read -r _answer </dev/tty || _answer=""
  stty echo </dev/tty 2>/dev/null || true
  printf '\n' >/dev/tty
  eval "$1=\$_answer"
}

confirm() { # confirm "Question" -> 0 for yes
  [ "$YES" = 1 ] && return 0
  can_ask || return 1
  printf '%s%s%s %s[Y/n]%s ' "$BOLD" "$1" "$RESET" "$DIM" "$RESET" >/dev/tty
  IFS= read -r _answer </dev/tty || _answer=""
  case $_answer in [nN]*) return 1 ;; *) return 0 ;; esac
}

# ---- the browser wizard ----
#
# A throwaway container from the DocuWaves image (backend/app/setup_wizard),
# published on one port. All it can reach is $WIZ, a directory with a few
# small files that go back and forth: no Docker socket, no capabilities, a
# read-only root. It only collects answers; everything is done here, and
# every answer is checked here again.

WIZ=""
WIZ_NAME=docuwaves-setup
WIZ_STEP=""

wizard_progress() { # wizard_progress STEP running|done
  WIZ_STEP=$1
  [ -z "$WIZ" ] || printf '%s %s\n' "$1" "$2" >>"$WIZ/progress"
}

wizard_failed() { # shown in the browser, then the wizard goes away with us
  if [ -z "$WIZ" ] || [ ! -s "$WIZ/answers" ]; then return 0; fi
  printf '%s failed %s\n' "${WIZ_STEP:-image}" "$(printf '%s' "$*" | tr '\n' ' ')" >>"$WIZ/progress"
  sleep 5
}

wizard_stop() {
  [ -n "$WIZ" ] || return 0
  docker rm -f "$WIZ_NAME" >/dev/null 2>&1 || true
  rm -rf "$WIZ"
  WIZ=""
}

wizard_answer() { sed -n "s/^$1=//p" "$WIZ/answers" | head -n 1; }

# From the kernel's own list (state 0A = listening): minimal systems have
# neither ss nor netstat.
port_in_use() {
  cat /proc/net/tcp /proc/net/tcp6 2>/dev/null |
    awk -v port=":$(printf '%04X' "$1")" '$4 == "0A" && substr($2, length($2) - 4) == port { hit = 1 } END { exit !hit }'
}

free_port() { # free_port FROM TO
  _port=$1
  while [ "$_port" -le "$2" ]; do
    port_in_use "$_port" || { printf '%s' "$_port"; return 0; }
    _port=$((_port + 1))
  done
  return 1
}

# This server's address, for links: the first IPv4 one, else IPv6.
server_ips() { hostname -I 2>/dev/null || ip -o addr show scope global 2>/dev/null | awk '{sub("/.*", "", $4); printf "%s ", $4}' || true; }
server_host() {
  server_ips | tr ' ' '\n' | awk '
    /^[0-9.]+$/ && !v4 { v4 = $0 }
    /:/ && !v6 { v6 = $0 }
    END { print v4 ? v4 : (v6 ? "[" v6 "]" : "SERVER-ADDRESS") }'
}

# Starts the wizard and waits for its answers. Returns 1 when the questions
# have to be asked in the terminal instead.
wizard_ask() {
  if ! docker run --rm --entrypoint python "$IMAGE" -c "import app.setup_wizard.server" >/dev/null 2>&1; then
    warn "$IMAGE does not have the browser wizard yet; asking here instead."
    return 1
  fi
  if [ -z "$WEB_PORT" ]; then
    WEB_PORT=80
    port_in_use 80 && WEB_PORT=$(free_port 8090 8099)
  fi
  WIZ=$(mktemp -d /tmp/docuwaves-setup.XXXXXX)
  trap wizard_stop EXIT
  (umask 077 && printf '%s\n' "$SETUP_TOKEN" >"$WIZ/code")
  {
    say "OS=$OS_NAME"
    say "ARCH=$ARCH"
    say "DOCKER=$(docker version --format '{{.Server.Version}}' 2>/dev/null || true)"
    say "MEM_MB=$(awk '/^MemTotal:/ { print int($2 / 1024) }' /proc/meminfo 2>/dev/null || true)"
    say "DISK_MB=$(df -Pm "$(dirname "$DIR")" 2>/dev/null | awk 'NR == 2 { print $4 }' || true)"
    say "IPS=$(server_ips)"
    say "PORTS_BUSY=$BUSY"
    say "LISTEN=$LISTEN"
    say "BACKUP_TIMER=$(can_schedule && echo 1 || echo 0)"
    say "WIZARD_PORT=$WEB_PORT"
  } >"$WIZ/facts"

  docker rm -f "$WIZ_NAME" >/dev/null 2>&1 || true
  if ! docker run -d --name "$WIZ_NAME" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
    --no-healthcheck -p "$WEB_PORT:8000" -v "$WIZ:/wizard" --entrypoint python "$IMAGE" -m app.setup_wizard >/dev/null; then
    warn "The browser wizard could not be started on port $WEB_PORT; asking here instead."
    wizard_stop
    return 1
  fi

  _host=$(server_host)
  _suffix=""
  [ "$WEB_PORT" = 80 ] || _suffix=":$WEB_PORT"
  step "Open this link in your browser"
  say ""
  say "  ${BOLD}http://$_host$_suffix/#$SETUP_TOKEN${RESET}"
  say ""
  case $_host in
    10.* | 192.168.* | 172.1[6-9].* | 172.2[0-9].* | 172.3[01].*)
      say "${DIM}$_host is a private address. From outside, use the address you reach this server by.${RESET}" ;;
  esac
  say "${DIM}Does it not open? Then a firewall blocks port $WEB_PORT. On your own computer, run"
  say "  ssh -L 8090:127.0.0.1:$WEB_PORT root@$_host"
  say "and open http://localhost:8090/#$SETUP_TOKEN${RESET}"
  can_ask && say "${DIM}To answer the questions here in the terminal instead, press Ctrl+C.${RESET}"
  say ""
  say "Waiting for your answers ..."

  _aborted=0 _seen=0 _waited=0
  trap '_aborted=1' INT
  while [ ! -s "$WIZ/answers" ]; do
    if [ "$_seen" = 0 ] && [ -e "$WIZ/connected" ]; then
      _seen=1
      ok "Browser connected"
    fi
    if [ "$_aborted" = 1 ] || [ "$_waited" -ge 7200 ] ||
      [ "$(docker inspect -f '{{.State.Running}}' "$WIZ_NAME" 2>/dev/null)" != true ]; then
      trap - INT
      [ "$_aborted" = 1 ] || warn "The browser wizard has ended without an answer."
      wizard_stop
      say ""
      return 1
    fi
    sleep 1 || true
    _waited=$((_waited + 1))
  done
  trap - INT

  # From here on these are ordinary settings, checked like the options are.
  DOMAIN=$(wizard_answer DOMAIN)
  DOMAIN_SET=1
  case $(wizard_answer MODE) in
    domain) [ -n "$DOMAIN" ] || die "The wizard sent no domain." ;;
    http) DOMAIN="" ;;
    proxy) PROXY=0 ;;
    *) die "The wizard sent an answer this installer does not know." ;;
  esac
  REPO_URL=$(wizard_answer REPO_URL)
  if [ -n "$REPO_URL" ]; then
    printf '%s' "$REPO_URL" | grep -Eq '^(git@|ssh://)[A-Za-z0-9._~:/@-]+$' || die "The wizard sent an unusable repository address."
    REPO_KEY_FILE="$WIZ/deploy_key"
  fi
  if [ "$(wizard_answer FORGEJO)" = 1 ]; then
    FORGEJO=1 # its domain is checked below, like one from the options
    GIT_DOMAIN=$(wizard_answer GIT_DOMAIN)
  fi
  case $(wizard_answer CHANNEL) in
    latest) _channel=latest ;;
    *) _channel=stable ;;
  esac
  # An image or channel named on the command line stays.
  if [ "$CHANNEL_SET" = 0 ] && [ "$_channel" != "$CHANNEL" ]; then
    CHANNEL=$_channel
    IMAGE="$REGISTRY_IMAGE:$CHANNEL"
    IMAGE_READY=0
  fi
  [ "$(wizard_answer BACKUP)" = 1 ] || BACKUP_TIMER=0
  YES=1 # nothing is left to ask
  ok "Answers received"
}

can_schedule() { command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; }

# "<first 12 characters of the digest> <bytes>" for each layer of an image,
# from the registry. Docker itself only names a layer's size once it is well
# into it, too late for a total. Prints nothing if that does not work out.
layer_sizes() {
  case ${1##*/} in *:*) _repo=${1%:*} ;; *) _repo=$1 ;; esac
  _manifest=$(timeout 20 docker manifest inspect "$1" 2>/dev/null | tr -d ' \t\n' | tr '{' '\n') || return 0
  case $_manifest in
    *'"manifests":'*)
      _digest=$(printf '%s\n' "$_manifest" | awk -v arch="\"architecture\":\"$ARCH\"" '
        match($0, /sha256:[0-9a-f]+/) { digest = substr($0, RSTART, RLENGTH) }
        index($0, arch) && /"os":"linux"/ { print digest; exit }')
      [ -n "$_digest" ] || return 0
      _manifest=$(timeout 20 docker manifest inspect "$_repo@$_digest" 2>/dev/null | tr -d ' \t\n' | tr '{' '\n') || return 0
      ;;
  esac
  printf '%s\n' "$_manifest" | awk '
    layers && match($0, /sha256:[0-9a-f]+/) {
      id = substr($0, RSTART + 7, 12)
      if (match($0, /"size":[0-9]+/)) print id, substr($0, RSTART + 7, RLENGTH - 7)
    }
    /"layers":/ { layers = 1 }'
}

# Pulls an image, with a progress bar in the terminal and a percentage in the
# browser wizard. The bar follows Docker's own API; whatever goes wrong with
# it, the plain `docker pull` at the end has the last word and is instant
# when everything is already here.
pull_image() {
  # mawk (Debian, Ubuntu) reads ahead in blocks unless told not to, and the
  # bar would only appear once everything is over.
  _awk="awk"
  case $(awk -W version 2>&1 </dev/null) in *mawk*) _awk="awk -W interactive" ;; esac
  _tty=0
  [ ! -t 1 ] || _tty=1
  if { [ "$_tty" = 1 ] || [ -n "$WIZ" ]; } && [ -S /var/run/docker.sock ] && command -v curl >/dev/null 2>&1; then
    case ${1##*/} in
      *@*) ;;
      *:*)
        [ "$_tty" = 0 ] || printf '  Connecting ...'
        _sizes=$(layer_sizes "$1" || true)
        # shellcheck disable=SC2016,SC2086 # awk's own $; $_awk is a command and its option
        { printf '%s\n\n' "$_sizes"
          curl -sN --unix-socket /var/run/docker.sock -X POST \
            "http://localhost/images/create?fromImage=${1%:*}&tag=${1##*:}" 2>/dev/null || true
        } | $_awk -v tty="$_tty" -v wizard="${WIZ:+$WIZ/progress}" '
          function show(text) { if (tty) { printf "\r  %s\033[K", text; fflush() } }
          function report(   id, done, loaded, count, p, i, bar) {
            for (id in state) {
              count++
              if (state[id] == "done") { done++; loaded += size[id] } else loaded += now[id]
            }
            if (!count) return
            if (!total) { show(sprintf("%d of %d parts, %.0f MB", done, count, loaded / 1000000)); return }
            p = int(loaded * 100 / total)
            if (p > 100) p = 100
            if (p <= percent) return
            percent = p
            bar = ""
            for (i = 1; i <= 25; i++) bar = bar (i <= p / 4 ? "#" : ".")
            show(p == 100 ? "Unpacking ..." : sprintf("[%s] %3d %%   %.0f of %.0f MB", bar, p, loaded / 1000000, total / 1000000))
            if (wizard) { print "image running " p " %" >>wizard; close(wizard) }
          }
          BEGIN { percent = -1 }
          !stream { if ($0 == "") stream = 1; else { size[$1] = $2; total += $2; }; next }
          !match($0, /"id":"[0-9a-f]+"/) { next }
          {
            id = substr($0, RSTART + 6, RLENGTH - 7)
            if (length(id) != 12 || (total && !(id in size))) next
          }
          /"status":"(Already exists|Download complete|Pull complete)"/ { state[id] = "done" }
          /"status":"Downloading"/ && match($0, /"current":[0-9]+/) {
            now[id] = substr($0, RSTART + 10, RLENGTH - 10)
            if (!total && match($0, /"total":[0-9]+/)) size[id] = substr($0, RSTART + 8, RLENGTH - 8)
          }
          { if (!(id in state)) state[id] = "waiting"; report() }
          END { if (tty) { printf "\r\033[K"; fflush() } }' || true
        ;;
    esac
  fi
  docker pull -q "$1" >/dev/null
}

get_image() {
  [ "$IMAGE_READY" = 0 ] || return 0
  step "Getting DocuWaves ($IMAGE)"
  if docker image inspect "$IMAGE" >/dev/null 2>&1 && [ "${DOCUWAVES_SKIP_PULL:-0}" = 1 ]; then
    ok "Using the local image"
  else
    pull_image "$IMAGE" ||
      die "Could not download $IMAGE. Is the server online? (Before the first release there is no stable channel yet: --channel latest)"
    ok "Downloaded"
  fi
  IMAGE_READY=1
}

need_value() { [ -n "${2:-}" ] || die "$1 needs a value."; }

while [ $# -gt 0 ]; do
  case $1 in
    --domain) need_value "$1" "${2:-}"; DOMAIN=$2; DOMAIN_SET=1; shift ;;
    --no-domain) DOMAIN=""; DOMAIN_SET=1 ;;
    --no-proxy) PROXY=0 ;;
    --listen) need_value "$1" "${2:-}"; LISTEN=$2; shift ;;
    --repo-url) need_value "$1" "${2:-}"; REPO_URL=$2; shift ;;
    --repo-ssh-key) need_value "$1" "${2:-}"; REPO_KEY_FILE=$2; shift ;;
    --forgejo) FORGEJO=1 ;;
    --git-domain) need_value "$1" "${2:-}"; GIT_DOMAIN=$2; FORGEJO=1; shift ;;
    --channel) need_value "$1" "${2:-}"; CHANNEL=$2; CHANNEL_SET=1; shift ;;
    --dir) need_value "$1" "${2:-}"; DIR=$2; shift ;;
    --image) need_value "$1" "${2:-}"; IMAGE=$2; CHANNEL_SET=1; shift ;;
    --no-backup-timer) BACKUP_TIMER=0 ;;
    --offsite) OFFSITE=1 ;;
    --yes | -y) YES=1 ;;
    --web) WEB=yes ;;
    --terminal) WEB=no ;;
    --web-port) need_value "$1" "${2:-}"; WEB_PORT=$2; shift ;;
    -h | --help) sed -n '2,/^set -eu/p' "$0" 2>/dev/null | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
    *) die "Unknown option: $1 (see --help)" ;;
  esac
  shift
done

if [ -n "$WEB_PORT" ]; then
  case $WEB_PORT in *[!0-9]*) die "--web-port needs a port number." ;; esac
fi

case $CHANNEL in
  stable | latest) ;;
  *) printf '%s' "$CHANNEL" | grep -Eq '^[0-9]+\.[0-9]+(\.[0-9]+)?$' ||
    die "--channel is stable, latest, or a version like 1.2 or 1.2.3." ;;
esac
[ -n "$IMAGE" ] || IMAGE="$REGISTRY_IMAGE:$CHANNEL"

say "${BOLD}DocuWaves installer${RESET}"

# ---- this server ----

step "Checking this server"
[ "$(id -u)" = 0 ] || die "Run the installer as root: curl -fsSL https://get.docuwaves.app | sudo sh"

case $(uname -m) in
  x86_64 | amd64) ARCH=amd64 ;;
  aarch64 | arm64) ARCH=arm64 ;;
  *) die "DocuWaves images exist for amd64 and arm64; this server is $(uname -m)." ;;
esac

OS_ID=unknown OS_VERSION="" OS_NAME="this system"
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  OS_ID=${ID:-unknown} OS_VERSION=${VERSION_ID:-} OS_NAME=${PRETTY_NAME:-$OS_ID}
fi
FAMILY=other
case "$OS_ID" in
  debian | ubuntu) FAMILY=debian ;;
  rocky | almalinux | rhel | centos) FAMILY=rhel ;;
  fedora) FAMILY=fedora ;;
esac
TESTED=0
case "$OS_ID:$OS_VERSION" in
  debian:12* | debian:13* | ubuntu:22.04 | ubuntu:24.04 | rocky:9* | almalinux:9*) TESTED=1 ;;
esac
if [ "$TESTED" = 1 ]; then
  ok "$OS_NAME, $ARCH"
else
  warn "$OS_NAME ($ARCH) is not one of the tested systems (Debian 12/13, Ubuntu 22.04/24.04, Rocky/Alma 9). It will most likely work if Docker does."
fi

# .unfinished is there from the first file written until DocuWaves runs.
if [ -e "$DIR/compose.yml" ] && [ ! -e "$DIR/.unfinished" ]; then
  die "DocuWaves is already installed in $DIR. To update it: docuwaves update   (To start over: docuwaves uninstall --purge)"
fi

# ---- Docker ----

install_docker() {
  case $FAMILY in
    debian)
      apt-get update -qq
      apt-get install -y -qq ca-certificates curl >/dev/null
      install -m 0755 -d /etc/apt/keyrings
      curl -fsSL "https://download.docker.com/linux/$OS_ID/gpg" -o /etc/apt/keyrings/docker.asc
      chmod a+r /etc/apt/keyrings/docker.asc
      printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/%s %s stable\n' \
        "$(dpkg --print-architecture)" "$OS_ID" "${VERSION_CODENAME:-}" >/etc/apt/sources.list.d/docker.list
      apt-get update -qq
      apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
      ;;
    rhel | fedora)
      repo=rhel
      [ "$FAMILY" = fedora ] && repo=fedora
      dnf -y -q install dnf-plugins-core >/dev/null
      # dnf 4 and dnf 5 spell adding a repository differently.
      dnf config-manager --add-repo "https://download.docker.com/linux/$repo/docker-ce.repo" >/dev/null 2>&1 ||
        dnf config-manager addrepo --from-repofile="https://download.docker.com/linux/$repo/docker-ce.repo" >/dev/null
      dnf -y -q install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
      ;;
    *)
      die "Install Docker with the Compose plugin for $OS_NAME (https://docs.docker.com/engine/install/), then run this again."
      ;;
  esac
  systemctl enable --now docker >/dev/null 2>&1 || true
}

if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo '(version unknown)'), $(docker compose version --short 2>/dev/null | sed 's/^/Compose /')"
else
  if command -v docker >/dev/null 2>&1; then
    say "Docker is installed, but without the Compose plugin (\`docker compose\`)."
  else
    say "Docker is not installed."
  fi
  [ "$FAMILY" != other ] || die "Install Docker with the Compose plugin (https://docs.docker.com/engine/install/), then run this again."
  confirm "Install Docker from Docker's official repository now?" ||
    die "DocuWaves needs Docker. Install it (https://docs.docker.com/engine/install/) and run this again."
  say "This takes a minute or two ..."
  install_docker
  docker compose version >/dev/null 2>&1 || die "Docker was installed, but \`docker compose\` does not work. Check: docker compose version"
  ok "Docker installed"
fi
docker info >/dev/null 2>&1 || die "Docker is installed but not running. Start it (systemctl start docker) and run this again."

if [ -e "$DIR/.unfinished" ]; then
  if [ -n "$(docker ps -q --filter label=com.docker.compose.project=docuwaves --filter health=healthy 2>/dev/null)" ]; then
    rm -f "$DIR/.unfinished"
    die "DocuWaves is already installed in $DIR and running. To update it: docuwaves update"
  fi
  say "An earlier installation in $DIR did not finish; starting over. $DIR/data is kept."
  docker compose --project-directory "$DIR" -f "$DIR/compose.yml" down --remove-orphans >/dev/null 2>&1 || true
  rm -f "$DIR/compose.yml" "$DIR/forgejo.yml" "$DIR/.env" "$DIR/Caddyfile"
fi

# What the docuwaves command needs besides Docker. Any server has these;
# a minimal or container image may not.
missing=""
for tool in tar gzip awk sha256sum; do
  command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"
done
if [ -n "$missing" ]; then
  packages=$(printf '%s' "$missing" | sed 's/sha256sum/coreutils/; s/awk/gawk/')
  # shellcheck disable=SC2086 # $packages: one word per package
  case $FAMILY in
    debian) apt-get install -y -qq $packages >/dev/null ;;
    rhel | fedora) dnf -y -q install $packages >/dev/null ;;
    *) die "Please install:$missing" ;;
  esac
  ok "Installed:$missing"
fi

# 16 random bytes, hex: long enough that guessing is pointless, short
# enough to type. It opens the browser wizard, and later the first account.
SETUP_TOKEN=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')

BUSY=""
for port in 80 443; do port_in_use "$port" && BUSY="$BUSY $port"; done
BUSY=${BUSY# }

# ---- questions, in the browser ----

# Offered when everything is still open; somebody who passes answers as
# options is asked for the rest in the terminal.
if [ "$WEB" = ask ]; then
  WEB=no
  if can_ask && [ "$PROXY$DOMAIN_SET$FORGEJO" = 100 ] && [ -z "$REPO_URL" ]; then
    step "How would you like to set it up?"
    say "  1  In the browser, step by step (recommended)"
    say "  2  Here in the terminal"
    web_choice=1
    ask web_choice "Your choice:" 1
    case $web_choice in 2*) ;; *) WEB=yes ;; esac
  fi
fi
if [ "$WEB" = yes ]; then
  # Behind an existing web server, DocuWaves needs a port of its own.
  if port_in_use "${LISTEN##*:}"; then
    LISTEN="${LISTEN%:*}:$(free_port 8100 8199)" || die "No free port found; choose one with --listen 127.0.0.1:PORT."
  fi
  get_image
  if ! wizard_ask; then
    can_ask || die "Nothing was installed. Run it again, or pass the answers as options (--help)."
  fi
fi

if [ "$PROXY" = 1 ]; then
  if [ -n "$BUSY" ]; then
    # The wizard itself is on 80 by now; BUSY is from before it started.
    die "Port(s) $BUSY are already taken -- another web server runs here. Either stop it, or install behind it with --no-proxy (DocuWaves then listens on 127.0.0.1:8091 for that server to forward to)."
  fi
else
  port_in_use "${LISTEN##*:}" && die "Port ${LISTEN##*:} is already taken; pick another with --listen 127.0.0.1:PORT."
fi

# ---- questions ----

if [ "$PROXY" = 1 ] && [ "$DOMAIN_SET" = 0 ] && can_ask; then
  step "Where should the documentation be reachable?"
  say "With a domain, DocuWaves gets an HTTPS certificate from Let's Encrypt automatically."
  say "The domain must already point at this server, and ports 80 and 443 must be open."
  say "Leave it empty to start on plain HTTP and add a domain later (docuwaves domain <name>)."
  ask DOMAIN "Domain (e.g. docs.example.com):" ""
fi
DOMAIN=$(printf '%s' "$DOMAIN" | sed 's#^https\{0,1\}://##; s#/.*$##')
if [ -n "$DOMAIN" ]; then
  printf '%s' "$DOMAIN" | grep -Eq '^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$' || die "$DOMAIN does not look like a domain name."
  resolved=$(getent ahosts "$DOMAIN" 2>/dev/null | awk '{print $1}' | sort -u | tr '\n' ' ' || true)
  if [ "$PROXY" = 0 ]; then
    : # the certificate is the other web server's business
  elif [ -z "$resolved" ]; then
    warn "$DOMAIN does not resolve yet. The certificate is fetched once it points at this server -- nothing else to do then."
  else
    say "${DIM}$DOMAIN points at: $resolved${RESET}"
  fi
fi

if [ "$FORGEJO" = 0 ] && [ -z "$REPO_URL" ] && can_ask; then
  step "Where should your content be kept?"
  say "DocuWaves keeps your documentation in a Git repository on this server."
  say "  1  Only there (recommended to start with; the others can be added later)"
  say "  2  Also in a Git server of your own: installs Forgejo here, connected and ready"
  say "  3  Also in a repository at GitHub, GitLab or another Git service"
  content_choice=1
  ask content_choice "Your choice:" 1
  case $content_choice in
    2*)
      FORGEJO=1
      if [ "$PROXY" = 0 ]; then
        say "The domain your web server will forward to Forgejo. Empty = none yet."
        ask GIT_DOMAIN "Domain for Forgejo (e.g. git.example.com):" ""
      elif [ -n "$DOMAIN" ]; then
        say "Forgejo needs a domain of its own that also points at this server."
        # docs.example.com -> git.example.com, but example.co.uk -> git.example.co.uk
        _git_domain=git.$DOMAIN
        case $DOMAIN in docs.*.* | doc.*.* | doku.*.* | wiki.*.* | help.*.* | docuwaves.*.*) _git_domain=git.${DOMAIN#*.} ;; esac
        ask GIT_DOMAIN "Domain for Forgejo:" "$_git_domain"
      else
        say "${DIM}Without a domain, Forgejo will be on port 3000. Add one later: docuwaves forgejo domain git.example.com${RESET}"
      fi
      ;;
    3*) ask REPO_URL "Git remote URL:" "" ;;
  esac
fi
if [ "$FORGEJO" = 1 ]; then
  [ -z "$REPO_URL" ] || die "--forgejo and --repo-url exclude each other: DocuWaves pushes to one repository."
  GIT_DOMAIN=$(printf '%s' "$GIT_DOMAIN" | sed 's#^https\{0,1\}://##; s#/.*$##')
  if [ -n "$GIT_DOMAIN" ]; then
    printf '%s' "$GIT_DOMAIN" | grep -Eq '^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$' || die "$GIT_DOMAIN does not look like a domain name."
    [ "$GIT_DOMAIN" != "$DOMAIN" ] || die "Forgejo needs a domain of its own, for example git.example.com."
    if [ "$PROXY" = 1 ] && ! getent ahosts "$GIT_DOMAIN" >/dev/null 2>&1; then
      warn "$GIT_DOMAIN does not resolve yet. The certificate is fetched once it points at this server -- nothing else to do then."
    fi
  fi
fi
if [ -n "$REPO_URL" ]; then
  case $REPO_URL in
    https://*)
      if [ -z "$REPO_TOKEN" ] && can_ask; then
        say "A token with write access to that one repository (on GitHub: a fine-grained token with Contents: Read and write)."
        ask_secret REPO_TOKEN "Token (hidden):"
      fi
      [ -n "$REPO_TOKEN" ] || die "An https:// remote needs a token: set DOCUWAVES_REPO_TOKEN, or run interactively."
      ;;
    git@* | ssh://*)
      if [ -z "$REPO_KEY_FILE" ] && can_ask; then
        say "The PRIVATE key of a deploy key with write access, as a file on this server."
        ask REPO_KEY_FILE "Path to the private key file:" ""
      fi
      if [ -z "$REPO_KEY_FILE" ] || [ ! -r "$REPO_KEY_FILE" ]; then
        die "A git@/ssh:// remote needs --repo-ssh-key FILE (a readable private key)."
      fi
      grep -q 'PRIVATE KEY' "$REPO_KEY_FILE" || die "$REPO_KEY_FILE does not look like a private key."
      ;;
    *) die "The remote URL must start with https://, git@ or ssh://." ;;
  esac
fi

# ---- the image ----

wizard_progress image running
get_image
if [ -n "$WIZ" ] && [ "$PROXY" = 1 ]; then
  # Now rather than at the end, so that the page the browser is on is only
  # gone for a moment. If it fails here, the start below tries again.
  pull_image caddy:2 2>/dev/null || true
fi
if [ "$FORGEJO" = 1 ]; then
  if docker image inspect "$FORGEJO_IMAGE" >/dev/null 2>&1 && [ "${DOCUWAVES_SKIP_PULL:-0}" = 1 ]; then
    :
  else
    step "Getting Forgejo ($FORGEJO_IMAGE)"
    # If that fails, the docuwaves command below tries Forgejo's mirror.
    if pull_image "$FORGEJO_IMAGE"; then ok "Downloaded"; fi
  fi
fi
wizard_progress image "done"

# ---- files ----

step "Writing $DIR"
wizard_progress files running
umask 077
mkdir -p "$DIR/data" "$DIR/backups"
chmod 755 "$DIR"
: >"$DIR/.unfinished"

SITE=""
[ "$PROXY" = 0 ] || SITE=${DOMAIN:-:80}
BASE_URL=""
[ -z "$DOMAIN" ] || BASE_URL="https://$DOMAIN"

{
  say "# DocuWaves settings, written by the installer on $(date -u +%Y-%m-%d)."
  say "# Every setting: https://docs.docuwaves.app/p/docuwaves/pages/environment-variables"
  say "# After a change: cd $DIR && docker compose up -d   (a restart is not enough)"
  say ""
  say "# The image updates follow -- change it with: docuwaves channel"
  say "DOCUWAVES_IMAGE=$IMAGE"
  if [ "$PROXY" = 1 ]; then
    say "# What Caddy serves: a domain (with HTTPS), or :80 -- change it with: docuwaves domain"
    say "DOCUWAVES_SITE=$SITE"
  else
    say "# Where DocuWaves listens, for your own reverse proxy to forward to."
    say "DOCUWAVES_LISTEN=$LISTEN"
  fi
  say "PUBLIC_BASE_URL=$BASE_URL"
  say ""
  say "# The code the first-run setup asks for. Not needed once the first account exists."
  say "SETUP_TOKEN=$SETUP_TOKEN"
  if [ -n "$REPO_URL" ]; then
    say ""
    say "CONTENT_REPO_URL=$REPO_URL"
    if [ -n "$REPO_TOKEN" ]; then
      say "CONTENT_REPO_TOKEN=$REPO_TOKEN"
    else
      printf 'CONTENT_REPO_SSH_KEY="'
      tr -d '\r' <"$REPO_KEY_FILE"
      say '"'
    fi
  fi
} >"$DIR/.env"
chmod 600 "$DIR/.env"
umask 022

if [ "$PROXY" = 1 ]; then
  cat >"$DIR/compose.yml" <<'EOF'
# DocuWaves, as the installer set it up. Settings are in .env next to this
# file; the `docuwaves` command manages both.
name: docuwaves

services:
  docuwaves:
    image: ${DOCUWAVES_IMAGE}
    restart: unless-stopped
    env_file: .env
    volumes:
      - ./data:/data
    # No ports: only Caddy, on the network Compose makes for the two of
    # them, talks to it.

  caddy:
    image: caddy:2
    restart: unless-stopped
    depends_on:
      - docuwaves
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    environment:
      DOCUWAVES_SITE: ${DOCUWAVES_SITE}
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - ./caddy/data:/data
      - ./caddy/config:/config
EOF
  cat >"$DIR/Caddyfile" <<'EOF'
# HTTPS for DocuWaves. DOCUWAVES_SITE (in .env) is either a domain -- Caddy
# then fetches and renews its Let's Encrypt certificate by itself and sends
# plain HTTP over to HTTPS -- or :80, for plain HTTP on any address.
{$DOCUWAVES_SITE} {
	encode zstd gzip
	reverse_proxy docuwaves:8000
}
EOF
else
  cat >"$DIR/compose.yml" <<'EOF'
# DocuWaves, as the installer set it up (without a proxy of its own -- put
# yours in front of DOCUWAVES_LISTEN). Settings are in .env next to this
# file; the `docuwaves` command manages both.
name: docuwaves

services:
  docuwaves:
    image: ${DOCUWAVES_IMAGE}
    restart: unless-stopped
    env_file: .env
    ports:
      - "${DOCUWAVES_LISTEN}:8000"
    volumes:
      - ./data:/data
EOF
fi
ok "compose.yml, .env$( [ "$PROXY" = 1 ] && printf ', Caddyfile')"

# ---- the docuwaves command ----

tmp=$(mktemp)
if docker run --rm --entrypoint cat "$IMAGE" "$CLI_IN_IMAGE" >"$tmp" 2>/dev/null && [ -s "$tmp" ]; then
  install -m 755 "$tmp" /usr/local/bin/docuwaves
elif [ -f "$(dirname "$0")/docuwaves" ]; then
  # Run from a checkout of the repository, with an image from before the
  # command was part of it.
  install -m 755 "$(dirname "$0")/docuwaves" /usr/local/bin/docuwaves
else
  rm -f "$tmp"
  die "$IMAGE does not contain the docuwaves command; it is older than this installer. Use --channel latest."
fi
rm -f "$tmp"
if [ "$DIR" != /opt/docuwaves ]; then
  printf 'DOCUWAVES_DIR=%s\n' "$DIR" >/etc/default/docuwaves
fi
ok "/usr/local/bin/docuwaves"

# ---- daily backup ----

if [ "$BACKUP_TIMER" = 1 ] && can_schedule; then
  cat >/etc/systemd/system/docuwaves-backup.service <<'EOF'
[Unit]
Description=DocuWaves backup
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/docuwaves backup --quiet
EOF
  cat >/etc/systemd/system/docuwaves-backup.timer <<'EOF'
[Unit]
Description=Daily DocuWaves backup

[Timer]
OnCalendar=*-*-* 03:30:00
RandomizedDelaySec=30m
Persistent=true

[Install]
WantedBy=timers.target
EOF
  systemctl daemon-reload
  systemctl enable --now docuwaves-backup.timer >/dev/null 2>&1
  ok "Daily backup at 03:30 (7 kept, in $DIR/backups)"
fi

# ---- Forgejo ----

# Before DocuWaves starts, so that its very first start finds the remote.
# Without Forgejo the documentation still works, so a failure here does not
# stop the installation.
if [ "$FORGEJO" = 1 ]; then
  step "Setting up Forgejo"
  wizard_progress files "done"
  wizard_progress forgejo running
  FORGEJO_PASSWORD=$(head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | head -c 24)
  if [ -n "$GIT_DOMAIN" ]; then set -- "$GIT_DOMAIN"; else set --; fi
  if FORGEJO_PASSWORD="$FORGEJO_PASSWORD" docuwaves forgejo install "$@"; then
    # The page builds the link: it knows the address this server is reached by.
    wizard_progress forgejo "done $(sed -n 's/^FORGEJO_LISTEN=.*://p' "$DIR/.env")"
  else
    FORGEJO=failed
    wizard_progress forgejo skipped
    warn "Forgejo could not be set up. The installation goes on without it; try again later with: docuwaves forgejo install $GIT_DOMAIN"
  fi
fi

# ---- start ----

start() {
  if [ -f "$DIR/forgejo.yml" ]; then set -- -f "$DIR/forgejo.yml" up -d --quiet-pull "$@"; else set -- up -d --quiet-pull "$@"; fi
  docker compose --project-directory "$DIR" -f "$DIR/compose.yml" "$@" 2>&1 |
    grep -v -E '^ *$| (Pulling|Pulled|Creating|Created|Starting|Started|Running|Waiting|Healthy) *$' || true
}

step "Starting"
wizard_progress files "done"
wizard_progress start running
if [ -n "$WIZ" ]; then
  # DocuWaves first, while the wizard can still say how it goes. Only then
  # does the wizard give its port to Caddy; the page waits for that.
  start docuwaves
  docuwaves wait 180 || die "DocuWaves did not come up healthy. See: docuwaves logs"
  wizard_progress start "done"
  sleep 4
  wizard_stop
fi
start
if docuwaves wait 180; then
  rm -f "$DIR/.unfinished"
  ok "DocuWaves is running"
else
  die "DocuWaves did not come up healthy. See: docuwaves logs"
fi

if [ -n "$DOMAIN" ]; then
  URL="https://$DOMAIN"
elif [ "$PROXY" = 1 ]; then
  URL="http://$(server_host)"
else
  URL="http://$LISTEN"
fi

# A firewall that keeps the ports closed looks exactly like a broken install.
if [ "$PROXY" = 1 ]; then
  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q '^Status: active'; then
    warn "ufw is active. If the site does not open: ufw allow 80/tcp && ufw allow 443/tcp"
  elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
    warn "firewalld is active. If the site does not open: firewall-cmd --permanent --add-service=http --add-service=https && firewall-cmd --reload"
  fi
fi

cat <<EOF

${GREEN}${BOLD}DocuWaves is installed.${RESET}

  Open         ${BOLD}$URL/admin#setup=$SETUP_TOKEN${RESET}
               ${DIM}to create your account. The setup code in the link is also in $DIR/.env.${RESET}

  Files        $DIR
  Manage       docuwaves status | update | backup | logs | help
  Off-site     docuwaves offsite setup   ${DIM}(backups to S3 or SFTP as well, encrypted)${RESET}
  Docs         https://docs.docuwaves.app/p/docuwaves/pages/installing-with-the-installer
EOF
if [ "$FORGEJO" = 1 ]; then
  forgejo_url=$(sed -n 's/^FORGEJO_URL=//p' "$DIR/.env")
  say ""
  say "${GREEN}${BOLD}Forgejo is installed, too.${RESET} DocuWaves pushes every change to it."
  say ""
  say "  Open         ${BOLD}$forgejo_url${RESET}"
  say "  Account      docuwaves"
  say "  Password     ${BOLD}$FORGEJO_PASSWORD${RESET}"
  say "               ${DIM}Keep it: it is shown only now. A new one: docuwaves forgejo password${RESET}"
  forgejo_listen=$(sed -n 's/^FORGEJO_LISTEN=//p' "$DIR/.env")
  if [ "$PROXY" = 0 ]; then
    say "  Listens on   $forgejo_listen ${DIM}(forward your web server to it as well)${RESET}"
  elif [ -n "$forgejo_listen" ]; then
    say "  Port         ${forgejo_listen##*:} ${DIM}must be open in your provider's firewall${RESET}"
  fi
fi
if [ "$OFFSITE" = 1 ]; then
  say ""
  if [ -r /dev/tty ]; then
    docuwaves offsite setup || warn "Off-site copies are not set up yet; run: docuwaves offsite setup"
  else
    warn "--offsite needs a terminal to ask for the target; run later: docuwaves offsite setup"
  fi
fi
if [ "$PROXY" = 0 ]; then
  say ""
  say "DocuWaves listens on $LISTEN. Forward your web server to it:"
  say "https://docs.docuwaves.app/p/docuwaves/pages/behind-a-reverse-proxy"
elif [ -n "$DOMAIN" ]; then
  say ""
  say "${DIM}The HTTPS certificate is fetched on the first visit; that can take a few seconds.${RESET}"
elif [ "$PROXY" = 1 ]; then
  say ""
  say "${YELLOW}Plain HTTP for now.${RESET} Passwords travel unencrypted until you add a domain: docuwaves domain docs.example.com"
fi

}

main "$@"
