"""Words this site avoids, and what to write instead: `content/_writing.yml`.

    avoid:
      Login: Anmeldung
      E-mail: E-Mail
      einfach: ""        # nothing better, just leave it out

In the content repo like the documentation it is about, so a change to the
house style is reviewed and versioned with it.
"""
import logging
from pathlib import Path

import yaml

from app.services import content_files
from app.settings import settings

log = logging.getLogger("docuwaves")

FILENAME = "_writing.yml"
_HEADER = "# Words to avoid and what to write instead (services/writing_rules.py).\n"
MAX_RULES = 1000
MAX_LENGTH = 80


def _clean(raw) -> dict[str, str]:
    rules: dict[str, str] = {}
    for word, better in list((raw if isinstance(raw, dict) else {}).items())[:MAX_RULES]:
        if better is not None and (isinstance(better, bool) or not isinstance(better, (str, int, float))):
            continue
        text = " ".join(str(word).split())
        instead = " ".join(str(better if better is not None else "").split())
        if text and len(text) <= MAX_LENGTH and len(instead) <= MAX_LENGTH and text != instead:
            rules[text] = instead
    return rules


def read() -> dict[str, str]:
    path = content_files.content_root() / FILENAME
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        log.warning("Could not read %s; no writing rules", path)
        return {}
    return _clean(data.get("avoid") if isinstance(data, dict) else None)


def write(rules: dict[str, str]) -> str:
    """Replaces the file. ValueError names the first rule that is wrong."""
    if len(rules) > MAX_RULES:
        raise ValueError(f"At most {MAX_RULES} rules.")
    for word, better in rules.items():
        if not word.strip() or max(len(word), len(better)) > MAX_LENGTH:
            raise ValueError(f"'{word[:MAX_LENGTH]}': a word or phrase of at most {MAX_LENGTH} characters.")
        if word.strip() == better.strip():
            raise ValueError(f"'{word}' would be replaced by itself.")
    path = content_files.content_root() / FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"avoid": dict(sorted(_clean(rules).items(), key=lambda r: r[0].casefold()))}
    path.write_text(_HEADER + yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return str(path.relative_to(Path(settings.content_repo_path)))
