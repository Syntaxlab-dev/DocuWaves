"""How the content remote's token gets into its address."""
import dataclasses

import pytest

from app.services import git_content_repo


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/acme/docs.git", "https://TOKEN@github.com/acme/docs.git"),
        # The Forgejo that the installer puts into the same Docker network.
        ("http://forgejo:3000/docuwaves/docs-content.git", "http://TOKEN@forgejo:3000/docuwaves/docs-content.git"),
        ("git@github.com:acme/docs.git", "git@github.com:acme/docs.git"),
        ("ssh://git@git.example.com/docs.git", "ssh://git@git.example.com/docs.git"),
    ],
)
def test_the_token_goes_into_http_addresses_only(monkeypatch, url, expected):
    changed = _with(url, "TOKEN")
    monkeypatch.setattr(git_content_repo, "settings", changed)
    assert git_content_repo._authenticated_url() == expected


def test_without_a_token_the_address_stays(monkeypatch):
    monkeypatch.setattr(git_content_repo, "settings", _with("http://forgejo:3000/a/b.git", ""))
    assert git_content_repo._authenticated_url() == "http://forgejo:3000/a/b.git"


def _with(url, token):
    return dataclasses.replace(git_content_repo.settings, content_repo_url=url, content_repo_token=token)
