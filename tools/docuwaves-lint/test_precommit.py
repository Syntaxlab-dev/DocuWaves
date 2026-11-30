"""The docuwaves-lint pre-commit hook must be installable from the repo root."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / ".pre-commit-hooks.yaml"
README = ROOT / "tools" / "docuwaves-lint" / "README.md"


def test_precommit_hooks_yaml_exists():
    assert HOOKS.is_file(), f"{HOOKS} is missing"


def test_precommit_hooks_yaml_is_valid():
    data = yaml.safe_load(HOOKS.read_text(encoding="utf-8"))
    assert isinstance(data, list) and data
    hooks = {h["id"]: h for h in data[0]["hooks"]}
    hook = hooks["docuwaves-lint"]
    assert hook["id"] == "docuwaves-lint"
    assert hook["entry"] == "docuwaves-lint"
    assert hook["language"] == "python"
    assert hook["pass_filenames"] is False
    assert hook["args"] == ["content"]
    assert data[0]["repo"] == "https://github.com/Syntaxlab-dev/DocuWaves"
    assert data[0]["rev"] == "<release-tag>"


def test_precommit_snippet_in_readme():
    text = README.read_text(encoding="utf-8")
    assert "Use it from pre-commit" in text
    assert "id: docuwaves-lint   # runs: docuwaves-lint content" in text
    assert "rev: <release-tag>" in text
