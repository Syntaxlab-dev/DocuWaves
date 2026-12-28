---
order: 2
published: true
title: Installing with the installer
---

On a fresh Linux server, one command sets up a running instance with HTTPS:

```bash
curl -fsSL https://get.docuwaves.app | sudo sh
```

Press Enter, and the installer prints a link. Open it in your browser: a wizard takes you through the rest, step by step. At the end, a button leads to DocuWaves, where you create your account. Continue with [The first run](/p/docuwaves/pages/the-first-run).

![The setup wizard at the step "Where will your docs live?", with the choices own domain, behind an existing web server, and without a domain](../assets/setup-wizard.png)

Would you rather stay in the terminal? Answer `2` at the start, or press Ctrl+C while the installer waits for the browser. It then asks the same questions there.

Prefer to read a script before you run it as root? Download it first:

```bash
curl -fsSLO https://github.com/Syntaxlab-dev/DocuWaves/releases/latest/download/install.sh
curl -fsSLO https://github.com/Syntaxlab-dev/DocuWaves/releases/latest/download/install.sh.sha256
sha256sum -c install.sh.sha256
less install.sh
sudo sh install.sh
```

## What you need

- **A Linux server**, amd64 or arm64, that you have root on. Tested on Debian 12 and 13, Ubuntu 22.04 and 24.04, Rocky Linux 9 and AlmaLinux 9. Other distributions work if Docker runs on them; the installer says so and carries on.
- **For HTTPS, a domain** whose DNS record already points at the server, and **ports 80 and 443** open to the internet. Let's Encrypt needs both to issue the certificate. If they are not ready yet, install without a domain and add it later.
- **Docker** with the Compose plugin. If it is missing, the installer offers to install it from Docker's official repository (Debian, Ubuntu, Rocky, Alma, RHEL, Fedora). On anything else, install Docker yourself first.

## The wizard, step by step

1. **Your server.** What the installer found: system, Docker, memory, disk space and whether ports 80 and 443 are free.
2. **Address.** Your own domain with HTTPS, the server's IP address for now, or behind a web server that is already there. A domain is checked right away: if its DNS record is missing or leads elsewhere, the wizard shows which record to create.
3. **Content.** On this server only, also in a Git server of your own, or also pushed to GitHub, GitLab or another service. Your own Git server is Forgejo, which the installer sets up and connects; see [Forgejo on the same server](/p/docuwaves/pages/forgejo-on-the-same-server). For another service the wizard creates a key; you add it to the repository as a deploy key with write access, and test the connection.
4. **Backups and updates.** The nightly backup, and whether to follow stable releases or the latest state.
5. **Install.** A summary, then the progress. When DocuWaves answers at its address, the page says so.

Behind an existing web server, the wizard ends with the settings for nginx, Caddy and Apache, ready to copy.

### The link does not open

The wizard runs on port 80, or on 8090 if port 80 is taken; `--web-port` picks another one. If your provider's firewall blocks it, open it through SSH from your own computer. The installer prints the exact command:

```bash
ssh -L 8090:127.0.0.1:80 root@your-server
```

### Is that safe without HTTPS?

There is no certificate yet, so the wizard asks for nothing secret. The password is chosen later, in DocuWaves itself, and only the public half of the Git key is shown. The code in the link is never sent: browsers keep the part after `#` to themselves, and the page only uses it to sign its requests. The wizard runs in a container of its own that can do nothing but collect the answers, and it is removed before the installation is finished.

Without a domain, DocuWaves itself has no HTTPS either, and your password then travels unencrypted. For real use, choose a domain.

## What it sets up

Everything lives in one directory, `/opt/docuwaves`:

| Path | What it is |
|---|---|
| `compose.yml` | The containers: DocuWaves, and Caddy in front of it |
| `.env` | Every setting, including secrets. Readable by root only |
| `Caddyfile` | The HTTPS proxy's configuration |
| `data/` | Your documentation (the content repository), the database and the session secret |
| `backups/` | Daily backups; the newest seven are kept |
| `caddy/` | Caddy's certificates |
| `forgejo.yml`, `forgejo/` | Forgejo and its data, if you chose it |

Outside of it:

- the `docuwaves` command, in `/usr/local/bin`. See [The docuwaves command](/p/docuwaves/pages/the-docuwaves-command);
- a systemd timer that runs `docuwaves backup` every night around 03:30.

DocuWaves itself is not reachable from outside. Only Caddy publishes ports (80 and 443), and it gets and renews the certificate on its own.

## The setup code

Between the installation and your first visit, anyone who finds the address could create the administrator account. The installer prevents that with a random **setup code**. The first-run screen asks for it, and without it no account is created.

The code is part of the link that the installer prints, so usually you never have to type it. It is also stored as `SETUP_TOKEN` in `/opt/docuwaves/.env`. Once the first account exists it is not used again; `docuwaves status` says when it can be removed.

## Options

For scripts, or to skip the questions:

```bash
curl -fsSL https://get.docuwaves.app | sudo sh -s -- --domain docs.example.com --yes
```

| Option | Effect |
|---|---|
| `--web` | Ask in the browser, without offering the terminal |
| `--terminal` | Ask in the terminal, without offering the browser |
| `--web-port PORT` | The wizard's port, if not 80 or 8090 |
| `--domain NAME` | Serve on `NAME`, with HTTPS |
| `--no-domain` | Plain HTTP on port 80 for now. Add a domain later with `docuwaves domain NAME` |
| `--no-proxy` | No Caddy. DocuWaves listens on `127.0.0.1:8091` for your own reverse proxy. See [Behind a reverse proxy](/p/docuwaves/pages/behind-a-reverse-proxy) |
| `--listen ADDR:PORT` | With `--no-proxy`: listen somewhere else, e.g. `0.0.0.0:8091` |
| `--repo-url URL` | A Git remote for the content. For `https://`, the token is asked for, hidden, or read from `DOCUWAVES_REPO_TOKEN` |
| `--repo-ssh-key FILE` | The private deploy key for a `git@…` or `ssh://` remote |
| `--forgejo` | Install Forgejo too, a Git server of your own, and push the content there. See [Forgejo on the same server](/p/docuwaves/pages/forgejo-on-the-same-server) |
| `--git-domain NAME` | The domain for Forgejo, e.g. `git.example.com`. Without it, Forgejo is on port 3000 |
| `--channel NAME` | Which images updates follow: `stable` (default), `latest`, or a version such as `1.2` |
| `--dir PATH` | Install somewhere other than `/opt/docuwaves` |
| `--no-backup-timer` | No nightly backup |
| `--offsite` | Also copy every backup, encrypted, to S3 or SFTP; asks for the target. See [offsite](/p/docuwaves/pages/the-docuwaves-command#offsite) |
| `--yes` | Ask nothing. Anything not given is left at its default: no domain, no remote |

The token and the key are written to `.env` and nowhere else. They are never printed.

## Already a web server on the machine?

The wizard notices when ports 80 or 443 are taken and offers to run DocuWaves behind the server that is already there. It is then reachable on `127.0.0.1:8091`, or on the next free port from 8100 if that one is taken.

In the terminal, the installer stops in this case. Either stop the other server, or install with `--no-proxy`. Name the address readers will use with `--domain`, or later as `PUBLIC_BASE_URL` in `.env`.

## Running it again

If an installation stopped half way, run the installer again: it starts over and keeps `data/`.

It never touches a finished installation. On a server that already has one, it stops and points you to `docuwaves update`. To start from scratch, run `docuwaves uninstall --purge` first. That deletes your data, backups included.

## Without the installer

The installer only writes a Compose file and starts it. If you would rather do that yourself, see [Installing with Docker](/p/docuwaves/pages/installing-with-docker). Both kinds of installation run the same image.
