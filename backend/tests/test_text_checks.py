"""What is reported about a page's text, and -- as important -- what is not."""
import pytest

from app.services import text_checks


def test_images_without_a_description():
    text = "![](../assets/a.png)\n![A login form](b.png)\n![b.png](b.png)\n`![](c.png)`\n```\n![](d.png)\n```"
    assert text_checks.missing_alt(text) == [(1, "a.png"), (3, "b.png")]


def test_heading_jumps():
    assert text_checks.heading_jumps("# T\n## A\n#### B\n### C\n# D") == [(3, "B"), (5, "D")]
    assert text_checks.heading_jumps("## A\n### B\n## C\n```\n#### x\n```") == []
    # The first heading of a page belongs right below its title.
    assert text_checks.heading_jumps("### A") == [(1, "A")]


def test_the_parts_of_tabs_and_folds_are_no_jump():
    assert text_checks.heading_jumps("## A\n<!-- faq -->\n#### Q\n<!-- /faq -->\n### B") == []


def test_todos():
    found = text_checks.todos("Fine.\n<!-- TODO: write this -->\nThe todo list app\ntodo: later\n`TODO`")
    assert found == [(2, "TODO: write this"), (4, "todo: later")]


@pytest.mark.parametrize(
    "line,detail",
    [
        ("key ghp_" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5", "GitHub: ghp_aB3d…"),
        ("AKIAQ7RSTUVWXYZ2345K", "AWS: AKIAQ7RS…"),
        ("-----BEGIN RSA PRIVATE KEY-----\n" + "MIIEpAIBAAKCAQEA" * 4, "private key"),
        ("DATABASE_URL=postgres://app:h7Kq29xLmP@db/app", "URL: postgres://…"),
    ],
)
def test_credentials_are_found_and_never_repeated(line, detail):
    assert text_checks.secrets(f"```\n{line}\n```") == [(2, detail)]


@pytest.mark.parametrize(
    "line",
    [
        "AKIAIOSFODNN7EXAMPLE",
        "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----",
        "ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "postgres://user:password@host/db",
        "postgresql://app:a-long-random-string@db/app",
        "postgresql://docuwaves:${DB_PASSWORD}@db:5432/docuwaves",
        "https://example.com:8080/x@y",
    ],
)
def test_stand_ins_are_not_credentials(line):
    assert text_checks.secrets(line) == []


def test_reading_ease_tells_plain_from_dense():
    plain = "The dog runs. It is a big dog. We like it. " * 20
    dense = (
        "Organisational interoperability considerations necessitate comprehensive infrastructural harmonisation "
        "notwithstanding jurisdictional particularities characterising administrative implementation methodologies "
    ) * 12
    assert text_checks.reading_ease(plain, "en")[0] > 80
    assert text_checks.reading_ease(dense, "en")[0] < 0
    assert text_checks.reading_ease(plain, "fr") is None
    assert text_checks.reading_ease("Too short.", "en") is None


def test_unwanted_words():
    rules = {"Login": "Anmeldung", "E-mail": "E-Mail", "simply": ""}
    text = "Der Login per E-Mail.\nEin e-mail Loginfeld, simply `Login`."
    assert text_checks.unwanted_words(text, rules) == [
        (1, "Login", "Anmeldung"), (2, "e-mail", "E-Mail"), (2, "simply", ""),
    ]


def test_a_link_address_is_not_a_wording():
    assert text_checks.unwanted_words("[Here](/p/x/pages/login)", {"login": "sign-in"}) == []
