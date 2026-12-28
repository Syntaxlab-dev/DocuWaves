"""`--pages`: what is wrong inside the pages, and where."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from docuwaves_lint import annotation, lint, main
from page_checks import check

TOKEN = "ghp_" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5"


def page(body: str, published: bool = True, extra: str = "") -> str:
    return f"---\ntitle: T\npublished: {str(published).lower()}\n{extra}---\n{body}\n"


@pytest.fixture
def content(tmp_path):
    root = tmp_path / "content"
    files = {
        "docs/_project.yml": "name: Docs\n",
        "docs/_redirects.yml": "pages:\n  old: other\n",
        "docs/guide/_category.yml": "name: Guide\n",
        "docs/guide/other.md": page("Fine.", extra="aliases: [second]\n"),
        "docs/guide/draft.md": page("Fine.", published=False),
        "docs/assets/a.png": "x",
        "docs/guide/right.md": page(
            "[a](/p/docs/pages/other#x) [b](/p/docs/pages/old) [c](/p/docs/pages/second) [d](/p/docs/c/guide)\n"
            "![A form](../assets/a.png) [e](https://example.org) [f](#here) [g](/p/{{name}}/pages/x) [h](/p/docs)\n"
            "`[i](/p/none)`\n```\n[j](/p/none)\n```\n## A\n<!-- faq -->\n#### Q\n<!-- /faq -->"
        ),
        "docs/guide/wrong.md": page(
            f"[a](/p/docs/pages/none) [b](/p/none)\n[c](/p/docs/pages/draft)\n![](../assets/a.png) ![x](../../../../x)\n"
            f"#### Deep\nTODO: this\n```\n{TOKEN}\n```"
        ),
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def test_findings(content):
    found = check(content, lint(content)["model"])
    assert {d["path"] for d in found} == {"docs/guide/wrong.md"}
    assert [(d["line"], d["code"], d["detail"]) for d in found] == [
        (5, "broken-link", "/p/docs/pages/none"),
        (5, "broken-link", "/p/none"),
        (6, "draft-link", "/p/docs/pages/draft"),
        (7, "broken-link", "../../../../x"),
        (7, "missing-alt", "../assets/a.png"),
        (8, "heading-jump", "Deep"),
        (9, "todo", "TODO: this"),
        (11, "secret", "GitHub"),
    ]


def test_exit_codes_and_output(content, capsys, monkeypatch):
    assert main([str(content)]) == 0
    assert main([str(content), "--pages"]) == 1
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    main([str(content), "--pages"])
    out = capsys.readouterr().out
    assert TOKEN not in out
    assert f"::error file={content.as_posix()}/docs/guide/wrong.md,line=11::secret: GitHub" in out
    (content / "docs/guide/wrong.md").write_text(page("TODO"), encoding="utf-8")
    assert main([str(content), "--pages"]) == 0
    assert main([str(content), "--pages", "--strict"]) == 1


def test_a_finding_cannot_write_another_annotation():
    line = annotation({"level": "error", "code": "todo", "path": "a,b.md", "detail": "x\n::error::y"}, Path("c"))
    assert "\n" not in line and "file=c/a%2Cb.md" in line


def test_versions(tmp_path):
    root = tmp_path / "content"
    for name, text in {
        "docs/_project.yml": "name: Docs\n",
        "docs/_versions.yml": "default: '1.0'\nversions:\n  - id: '1.0'\n",
        "docs/current/guide/_category.yml": "name: G\n",
        "docs/current/guide/new.md": page("[a](/p/docs/pages/new) [b](/p/docs/current/pages/new)"),
        "docs/1.0/guide/_category.yml": "name: G\n",
        "docs/1.0/guide/start.md": page("[a](/p/docs/pages/start) [b](/p/docs/2.0/pages/start)"),
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    assert [d["detail"] for d in check(root, lint(root)["model"])] == ["/p/docs/2.0/pages/start", "/p/docs/pages/new"]
