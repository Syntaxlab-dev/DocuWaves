"""What can be said about one page from its Markdown alone.

Every check returns findings as (line, detail): the line in the text as the
editor shows it, and the words that point at the place. What to do about it
is said in the admin area, in the reader's language, not here.

A check that cries wolf gets ignored together with the ones that do not. So
each one only reports what is nearly always worth a look, and samples in code
are left alone except for credentials, which leak from samples most of all.
"""
import re
from collections.abc import Iterator

_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?[^)]*\)")
_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_INLINE_CODE_RE = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
_COMMENT_RE = re.compile(r"<!--.*?-->")
_WORD_RE = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
# As people write a note to themselves: capitals, or with a colon. "Todo
# list" as the name of a feature is neither.
_TODO_RE = re.compile(r"\b(?:TODO|FIXME|XXX|TBD|TBC|Lorem ipsum)\b|\btodo:", re.UNICODE)

Finding = tuple[int, str]


def lines(markdown: str) -> Iterator[tuple[int, str, bool]]:
    """(number, text, is code), the fences themselves counted as code."""
    fence: str | None = None
    for number, line in enumerate(markdown.split("\n"), start=1):
        match = _FENCE_RE.match(line)
        if fence is not None:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                fence = None
            yield number, line, True
            continue
        if match:
            fence = match[1]
        yield number, line, match is not None


def _prose(markdown: str) -> Iterator[tuple[int, str]]:
    for number, line, is_code in lines(markdown):
        if not is_code:
            yield number, _INLINE_CODE_RE.sub(lambda m: " " * len(m[0]), line)


def missing_alt(markdown: str) -> list[Finding]:
    """Images nobody described: silent for a reader who cannot see them. A
    description that is only the file name says no more than none."""
    found = []
    for number, line in _prose(markdown):
        for alt, source in _IMAGE_RE.findall(line):
            name = source.rsplit("/", 1)[-1].split("?")[0]
            text = alt.strip().lower()
            if text in ("", "image", "bild", "screenshot", name.lower(), name.rsplit(".", 1)[0].lower()):
                found.append((number, name))
    return found


def heading_jumps(markdown: str) -> list[Finding]:
    """A heading more than one level below the one before it, and a second
    title. The page's own title is the h1, so its text starts at h2; tabs,
    folding text and the like name their parts with any level they want."""
    found: list[Finding] = []
    previous = 1
    titles = 0
    group = 0
    for number, line, is_code in lines(markdown):
        if is_code:
            continue
        marker = re.match(r"^<!--\s*(/?)(details|faq|tabs)\s*-->$", line.strip(), re.IGNORECASE)
        if marker:
            group = max(0, group + (-1 if marker[1] else 1))
            continue
        match = _HEADING_RE.match(line)
        if not match or group:
            continue
        level = len(match[1])
        if level == 1:
            titles += 1
            # One repeats the page's title at the top; the renderer drops it.
            if titles > 1:
                found.append((number, match[2]))
        elif level > previous + 1:
            found.append((number, match[2]))
        previous = level
    return found


def todos(markdown: str) -> list[Finding]:
    found = []
    for number, line in _prose(markdown):
        # Also inside a comment: it is in the file a public repository shows.
        match = _TODO_RE.search(line)
        if match:
            found.append((number, line[match.start() : match.start() + 80].strip().removesuffix("-->").strip()))
    return found


# ---- Credentials ----

_SECRETS = {
    "AWS": r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "GitHub": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b",
    "GitLab": r"\bglpat-[A-Za-z0-9_-]{20,}",
    "Anthropic": r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    "OpenAI": r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}",
    "Stripe": r"\b[sr]k_live_[A-Za-z0-9]{20,}",
    "Slack": r"\bxox[abprs]-[A-Za-z0-9-]{20,}|https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{20,}",
    "Google": r"\bAIza[A-Za-z0-9_-]{35}",
    "npm": r"\bnpm_[A-Za-z0-9]{36}\b",
    # With the start of the key itself: the line on its own is how a guide
    # shows what goes where.
    "private key": r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----(?:\\n|\s)*[A-Za-z0-9+/]{40}",
    # A password inside an address, unless it is plainly a stand-in.
    "URL": r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:(?![^\s:/@]*(?:pass|pw|secret|geheim|token|change|random|xxx|\*\*|\.\.\.|\$|<|\{|your|dein|mein))[^\s:/@]{6,}@",
}
_SECRETS_RE = [(name, re.compile(pattern)) for name, pattern in _SECRETS.items()]
_STAND_IN_RE = re.compile(r"example|xxxx|1234567890|abcdefgh|0000000", re.IGNORECASE)


def secrets(markdown: str) -> list[Finding]:
    """What looks like a real key or token, in code as well. Told by its
    kind and first characters only: the report must not become a second
    place the secret can be read."""
    found = []
    all_lines = markdown.split("\n")
    for number, line in enumerate(all_lines, start=1):
        if "PRIVATE KEY" in line:
            line = "\n".join(all_lines[number - 1 : number + 1])
        taken: list[tuple[int, int]] = []
        for name, pattern in _SECRETS_RE:
            for match in pattern.finditer(line):
                value = match[0]
                if any(a < match.end() and match.start() < b for a, b in taken):
                    continue
                if name != "private key" and (_STAND_IN_RE.search(value) or len(set(value[8:])) < 6):
                    continue
                taken.append(match.span())
                shown = value.split("://")[0] + "://…" if name == "URL" else value[:8] + "…"
                found.append((number, "private key" if name == "private key" else f"{name}: {shown}"))
    return found


# ---- Words ----


def plain(markdown: str) -> str:
    """The sentences of a page: no code, comments, tables or link targets."""
    out = []
    for _, line, is_code in lines(markdown):
        if is_code or line.lstrip().startswith("|"):
            continue
        text = _COMMENT_RE.sub(" ", _LINK_RE.sub(r"\1", _INLINE_CODE_RE.sub("x", line)))
        heading = _HEADING_RE.match(text)
        # A heading or a list item is a sentence of its own.
        if heading or re.match(r"^\s*(?:[-*+]|\d+[.)])\s", text) or not text.strip():
            out.append("\n\n")
        out.append(re.sub(r"[*_~>#]", "", heading[2] if heading else text))
        if heading:
            out.append("\n\n")
    return "\n".join(out)


def word_count(markdown: str) -> int:
    return len(_WORD_RE.findall(plain(markdown)))


_VOWELS = {
    "de": re.compile(r"[aeiouyäöü]+", re.IGNORECASE),
    "en": re.compile(r"[aeiouy]+(?!\b)|[aiouy]+\b|(?<=l)e\b|ee\b", re.IGNORECASE),
}
_MIN_WORDS = 120


def reading_ease(markdown: str, language: str) -> tuple[int, int] | None:
    """(Flesch reading ease, words per sentence); the higher the easier. The
    German formula is Amstad's. None for other languages, whose formulas are
    different ones, and for texts too short for an average to mean anything."""
    vowels = _VOWELS.get(language)
    if vowels is None:
        return None
    text = plain(markdown)
    words = _WORD_RE.findall(text)
    if len(words) < _MIN_WORDS:
        return None
    sentences = [s for s in re.split(r"[.!?:]+(?:\s|$)|\n\s*\n", text) if _WORD_RE.search(s)]
    per_sentence = len(words) / max(1, len(sentences))
    syllables = sum(max(1, len(vowels.findall(w))) for w in words) / len(words)
    score = 180 - per_sentence - 58.5 * syllables if language == "de" else 206.835 - 1.015 * per_sentence - 84.6 * syllables
    return round(score), round(per_sentence)


def unwanted_words(markdown: str, rules: dict[str, str]) -> list[tuple[int, str, str]]:
    """(line, as written, suggestion) of every word the site avoids. The
    suggestion may only differ in capitals ("Email" -> "email"): then the
    right spelling is not reported."""
    if not rules:
        return []
    found = []
    folded = {word.casefold(): better for word, better in rules.items()}
    longest_first = sorted(rules, key=len, reverse=True)
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, longest_first))})(?!\w)", re.IGNORECASE)
    for number, line in _prose(markdown):
        for match in pattern.finditer(_LINK_RE.sub(r"\1", line)):
            better = folded.get(match[0].casefold(), "")
            if match[0] != better:
                found.append((number, match[0], better))
    return found


def paragraphs(markdown: str) -> list[str]:
    """Paragraphs long enough that two pages do not share one by accident."""
    out = []
    for block in re.split(r"\n\s*\n", plain(markdown)):
        text = " ".join(block.split()).casefold()
        if len(text) >= 160:
            out.append(text)
    return out
