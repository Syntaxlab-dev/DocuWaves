---
order: 4
published: true
title: Callouts and code blocks
---

Two small things that make instructions easier to follow: a coloured box for
what must not be missed, and a code block that says which file it belongs in.

## Callouts

GitHub's own syntax — so the files read exactly the same on GitHub, in a
pull request or in any editor that previews Markdown:

```markdown
> [!WARNING]
> Back up the data volume before upgrading.
```

> [!WARNING]
> Back up the data volume before upgrading.

There are five kinds, each with its own colour and a label in the reader's
language:

| Kind | Use it for |
|---|---|
| `NOTE` | Background worth knowing, but skippable |
| `TIP` | A shortcut or a better way |
| `IMPORTANT` | Something the reader needs to succeed |
| `WARNING` | Something that can go wrong if ignored |
| `CAUTION` | Something that destroys data or cannot be undone |

Everything a quote can hold works inside a callout: lists, code, links,
several paragraphs. Anywhere that does not know callouts it degrades to an
ordinary quote starting with `[!WARNING]` — still readable.

A box can have a title of its own, and it can fold: `-` right after the kind
closes it, `+` leaves it open.

```markdown
> [!TIP]- For those who are in a hurry
> Skip to the last step.
```

> [!TIP]- For those who are in a hurry
> Skip to the last step.

GitHub does not know titles and shows such a box as an ordinary quote.

Use them sparingly. A page with a callout under every paragraph has taught
its readers to skip callouts.

## Code blocks with a file name

Add `title="…"` after the language:

````markdown
```python title="app/main.py"
def hello():
    return "world"
```
````

```python title="app/main.py"
def hello():
    return "world"
```

The file name is shown above the block, next to the language. A block
without one looks exactly as before, and every block has a **copy** button
either way.

The file name is not decoration: "add this to your config" is the sentence
that sends readers hunting for *which* config.

## Line numbers and marked lines

Two more things can follow the language, in any order with the title:
`showLineNumbers` puts numbers beside the lines, and `{…}` marks lines,
either one by one or as ranges.

````markdown
```python title="app/settings.py" {2,5-6} showLineNumbers
from pathlib import Path
DATA_DIR = Path("/data")  # everything lives here

def content_path(project: str) -> Path:
    """Where a project's Markdown files are."""
    return DATA_DIR / "content" / project
```
````

```python title="app/settings.py" {2,5-6} showLineNumbers
from pathlib import Path
DATA_DIR = Path("/data")  # everything lives here

def content_path(project: str) -> Path:
    """Where a project's Markdown files are."""
    return DATA_DIR / "content" / project
```

Marked lines are how a page says "this is the line that changed" without
a paragraph around it. Neither the numbers nor the marking end up in what
the copy button copies, and both are left out of a printout, where long
lines wrap.

## Added and removed lines

`ins={…}` and `del={…}` mark lines as new or gone, in any language. Unlike a
`diff` block, the code keeps its colours and no signs end up in the text.

````markdown
```python del={1} ins={2}
retries = 1
retries = 3
```
````

```python del={1} ins={2}
retries = 1
retries = 3
```

## Terminal sessions

In a `console` block, the copy button takes only the commands: not the
prompt, and not what the terminal answered.

````markdown
```console
$ docker compose pull
[+] Pulling 12/12
$ docker compose up -d
```
````

```console
$ docker compose pull
[+] Pulling 12/12
$ docker compose up -d
```
