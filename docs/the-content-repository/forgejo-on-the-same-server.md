---
order: 4
published: true
title: Forgejo on the same server
---

DocuWaves keeps your documentation in a Git repository. A Git host gives that repository a place to browse the files, to see who changed what, and for others to send changes as pull requests. If you would rather not use GitHub or GitLab, [Forgejo](https://forgejo.org) is a small, free Git host that runs on your own server, next to DocuWaves.

The [installer](/p/docuwaves/pages/installing-with-the-installer) sets it up for you, connected and ready:

- `docs.example.com`: DocuWaves;
- `git.example.com`: Forgejo, where the content repository lives;
- DocuWaves pushes every save to Forgejo over the server's internal Docker network, which never leaves the machine.

> [!NOTE]
> A second copy **on the same server** protects against mistakes, not against losing the server. Keep copying the backups somewhere else (see [The docuwaves command](/p/docuwaves/pages/the-docuwaves-command#backup)).

## With a new installation

In the wizard, choose **Also in my own Git server** at the *Content* step. With a domain for your docs, Forgejo needs a second one, for example `git.example.com`, that points at the same server.

When the installer has finished, it shows Forgejo's address, the account `docuwaves` and its password **in the terminal**. The password is shown only once.

From a script: `--forgejo`, or `--git-domain git.example.com`.

## In an existing installation

```bash
sudo docuwaves update
sudo docuwaves forgejo install git.example.com
```

This downloads Forgejo, creates the account and an empty private repository, and connects DocuWaves, which then pushes its whole history there. Without a domain, Forgejo is at the server's address on port 3000, without encryption.

DocuWaves pushes to one repository. If yours already goes to GitHub or elsewhere, the command says so and changes nothing. Remove the `CONTENT_REPO_` lines from `/opt/docuwaves/.env` first.

## Running it

```bash
sudo docuwaves forgejo                          # whether it runs, and where
sudo docuwaves forgejo domain git.example.com   # give it a domain, or another one
sudo docuwaves forgejo password                 # a new password for the account
sudo docuwaves logs forgejo                     # its log
sudo docuwaves forgejo remove                   # stop it; its data stays
```

- **Updates:** `docuwaves update` also fetches Forgejo's fixes. It stays on version 15, the long-term version.
- **Backups:** `docuwaves backup` includes Forgejo with its accounts, repositories and pull requests, and `docuwaves restore` brings it back.
- **More accounts:** sign in as `docuwaves` and add them under *Site administration → Identity & access → User accounts*. Strangers cannot sign up, and see nothing without an account.
- **Git access:** over HTTPS. SSH is switched off, because DocuWaves does not need it.
- **Changes made in Forgejo** arrive in DocuWaves within five minutes, or right away with *Sync now*. See [Editing in Git](/p/docuwaves/pages/editing-in-git).

## Memory

DocuWaves and Forgejo together run on a server with 1 GB of memory. Forgejo is limited to 384 MB, and features that need more (its own CI, the package registry, the full-text index) are switched off, so that your documentation always comes first.

## Behind your own web server

Installed with `--no-proxy`, there is no Caddy. Forgejo then listens on `127.0.0.1:3000`, and your web server forwards `git.example.com` there, the same way as for DocuWaves (see [Behind a reverse proxy](/p/docuwaves/pages/behind-a-reverse-proxy)).

## With your own Compose file

Without the installer, run Forgejo as a service of its own, in the same Docker network as DocuWaves, and create an empty repository and a token with the permission **repository: Read and write** in it. Then point DocuWaves at it:

```bash
CONTENT_REPO_URL=http://forgejo:3000/your-name/docs-content.git
CONTENT_REPO_TOKEN=the-token
CONTENT_REPO_BRANCH=main
```

Use the container's name, not the public address: that is the internal network, where nothing passes over the internet, so plain HTTP is fine there.
