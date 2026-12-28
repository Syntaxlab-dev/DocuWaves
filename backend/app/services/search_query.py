"""What a reader typed into the search box, taken apart.

Plain words are what nearly everyone types, and they work as they always
did. On top of that, for whoever needs it:

    "exactly this"     the words next to each other, in this order
    -word  -"a b"      not on pages that say this
    title:word         only in the title (also `titel:`)
    tag:word           only pages with this tag (also `schlagwort:`)
    code:word          only inside code

The words themselves widen to their ALTERNATIVES: the other spelling of an
umlaut ("pruefen" and "prüfen", for a reader on a foreign keyboard), and the
synonyms the site lists (services/search_settings.py).

The database finds the candidates (pages_store.search); the rules above are
then checked here, on the text. That keeps one set of rules for both
databases instead of two query languages that would drift apart.
"""
import json
import re
from dataclasses import dataclass, field

from app.services import prose, search_settings
from app.services.search_suggest import fold

_TOKEN_RE = re.compile(
    r'(?P<minus>(?<!\S)-(?=[\w"]))?(?:(?P<field>title|titel|tag|schlagwort|code):)?'
    r'(?:"(?P<phrase>[^"]+)"|(?P<word>\S+))',
    re.IGNORECASE,
)
_FIELDS = {"title": "title", "titel": "title", "tag": "tag", "schlagwort": "tag", "code": "code"}
_FENCED_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)^ {0,3}\1", re.MULTILINE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_SPACE_RE = re.compile(r"\s+")

_UMLAUTS = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"))


@dataclass(frozen=True)
class Query:
    words: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    titles: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    code: tuple[str, ...] = ()
    #: word -> other words that mean the same, itself not included
    alternatives: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def needles(self) -> tuple[str, ...]:
        """Everything the page has to contain, for the full-text index."""
        return (*self.words, *self.phrases, *self.titles, *self.code)

    @property
    def filtered(self) -> bool:
        """Whether matches() has anything to check beyond the index."""
        return bool(self.phrases or self.excluded or self.titles or self.tags or self.code)

    def alternatives_of(self, needle: str) -> tuple[str, ...]:
        return self.alternatives.get(needle, ())

    def highlight(self) -> list[str]:
        """What to mark in a snippet, longest first."""
        wanted: list[str] = []
        for needle in (*self.words, *self.titles, *self.code):
            wanted += prose.terms_of(needle)
            for other in self.alternatives_of(needle):
                wanted += prose.terms_of(other)
        wanted += [phrase.lower() for phrase in self.phrases]
        return sorted(dict.fromkeys(wanted), key=len, reverse=True)

    def matches(self, title: str, markdown: str, meta: str) -> bool:
        if self.tags:
            tags = {fold(t) for t in (json.loads(meta).get("tags", []) if meta else [])}
            if not all(fold(tag) in tags for tag in self.tags):
                return False
        if self.titles:
            folded = fold(title)
            if not all(any(fold(o) in folded for o in (t, *self.alternatives_of(t))) for t in self.titles):
                return False
        if self.code:
            code = fold("\n".join([m[1] for m in _FENCED_RE.findall(markdown)] + _INLINE_CODE_RE.findall(markdown)))
            if not all(fold(c) in code for c in self.code):
                return False
        if self.phrases or self.excluded:
            # As written and as read: a phrase may run across **bold** text,
            # and a flag may stand only in the source.
            texts = [_SPACE_RE.sub(" ", fold(f"{title}\n{part}")) for part in (markdown, prose.to_prose(markdown))]
            if not all(any(_squash(p) in text for text in texts) for p in self.phrases):
                return False
            for word in self.excluded:
                # A whole word, and not a flag of that name: `-force` keeps
                # pages that show `--force`.
                pattern = re.compile(rf"(?<![\w-]){re.escape(_squash(word))}(?!\w)")
                if any(pattern.search(text) for text in texts):
                    return False
        return True


def _squash(text: str) -> str:
    return _SPACE_RE.sub(" ", fold(text)).strip()


def spellings(word: str) -> tuple[str, ...]:
    """"prüfen" for "pruefen" and the other way round. The umlaut form of a
    word that only happens to hold "ue" ("neue") exists nowhere, so it finds
    nothing and does no harm."""
    lowered = word.lower()
    spelled_out, contracted = lowered, lowered
    for umlaut, letters in _UMLAUTS:
        spelled_out = spelled_out.replace(umlaut, letters)
        contracted = contracted.replace(letters, umlaut)
    return tuple(w for w in dict.fromkeys((spelled_out, contracted)) if w != lowered)


def parse(raw: str, plain: bool = False) -> Query:
    """`plain`: a question in a sentence, not a query: nothing in it is a
    command (the documentation chat)."""
    parts: dict[str, list[str]] = {"words": [], "phrases": [], "excluded": [], "title": [], "tag": [], "code": []}
    if plain:
        parts["words"] = [w for w in (t.replace('"', "") for t in raw.split()) if w]
    else:
        for match in _TOKEN_RE.finditer(raw):
            text = (match["phrase"] or match["word"].replace('"', "")).strip()
            if not text:
                continue
            if match["minus"]:
                # One letter is a flag somebody is looking for (`tar -x`).
                parts["excluded" if len(text) > 1 else "words"].append(text)
            elif match["field"]:
                parts[_FIELDS[match["field"].lower()]].append(text)
            else:
                parts["phrases" if match["phrase"] else "words"].append(text)
        if not any(parts[name] for name in ("words", "phrases", "title", "tag", "code")):
            # Only things to leave out names nothing to look for: read it as
            # the words it is made of.
            parts["words"], parts["excluded"] = parts["excluded"], []
    synonyms = search_settings.synonyms()
    alternatives: dict[str, tuple[str, ...]] = {}
    for needle in (*parts["words"], *parts["title"]):
        others = [*spellings(needle), *synonyms.get(fold(needle), ())]
        if others:
            alternatives[needle] = tuple(dict.fromkeys(others))
    # A synonym of several words is only recognised when typed as a whole.
    whole = " ".join(parts["words"])
    if len(parts["words"]) > 1 and fold(whole) in synonyms:
        parts["words"] = [whole]
        alternatives[whole] = tuple(synonyms[fold(whole)])
    return Query(
        tuple(parts["words"]), tuple(parts["phrases"]), tuple(parts["excluded"]),
        tuple(parts["title"]), tuple(parts["tag"]), tuple(parts["code"]), alternatives,
    )


# ---- For the two full-text indexes ----


def fts5(query: Query) -> str | None:
    """`"term"*` is FTS5's prefix query: "instal" finds "installation". Search
    runs as the reader types (the quick search), and nobody types a whole
    word before looking -- with exact tokens only, every half-typed query
    found nothing. A single character stays exact: as a prefix it would match
    nearly every page. Quoted, so nothing typed can be FTS5 syntax."""
    terms: list[str] = []
    for needle in query.needles:
        for text in (needle, *query.alternatives_of(needle)):
            text = text.replace('"', "").strip()
            if text and re.search(r"\w", text):
                terms.append(f'"{text}"*' if len(text) >= 2 else f'"{text}"')
    return " OR ".join(dict.fromkeys(terms)) or None


def tsquery(query: Query) -> str | None:
    """The Postgres side of the same idea: `term:*` is a prefix match. Built
    from word characters only; needles are AND'ed, as plainto_tsquery did
    before, and the alternatives of one are OR'ed."""
    groups: list[str] = []
    for needle in query.needles:
        options = []
        for text in (needle, *query.alternatives_of(needle)):
            words = re.findall(r"\w+", text.lower())
            if words:
                options.append(" & ".join(f"{w}:*" if len(w) >= 2 else w for w in words))
        if options:
            # & binds tighter than |, so only the group as a whole needs them.
            options = list(dict.fromkeys(options))
            groups.append(options[0] if len(options) == 1 else f"({' | '.join(options)})")
    return " & ".join(groups) or None
