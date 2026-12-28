# docuwaves-lint

Checks a content tree against the [DocuWaves content
format](../../spec/content-format.md), without running DocuWaves. It needs
Python 3.10 or newer and PyYAML, nothing else.

```sh
pip install pyyaml
python tools/docuwaves-lint/docuwaves_lint.py path/to/repo/content
```

It prints one line per diagnostic and exits with 1 when there is an error,
so it fits into a pre-commit hook or a CI job of a docs repository:

```
guide/start/intro.md: warning: duplicate-language (intro.en.md is used)
kb/beta/setup.md: error: duplicate-page (already in category 'alpha')
1 error(s), 1 warning(s)
```

`--json` prints what it read (the model described in
[spec/conformance/README.md](../../spec/conformance/README.md)) along with
the diagnostics.

## Checking the pages too

`--pages` also looks inside the pages, in the same way the quality report in
DocuWaves does:

| Code | Level | What |
|---|---|---|
| `secret` | error | what looks like a real key or token (the value is not printed) |
| `broken-link` | error | a page, category, project or file that is not there |
| `draft-link` | warning | a link to a page readers cannot open yet |
| `missing-alt` | warning | an image without a description |
| `heading-jump` | warning | a skipped heading level, or a second title |
| `todo` | warning | `TODO`, `FIXME`, `TBD` and the like |

Addresses on other sites are not opened, and `#sections` are not checked.
`--strict` makes warnings fail as well.

In a GitHub workflow of your docs repository, findings appear beside the
changed lines of a pull request:

```yaml
name: Check the docs
on: [pull_request]
permissions:
  contents: read
jobs:
  docs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Syntaxlab-dev/DocuWaves/tools/docuwaves-lint@main
        with:
          content: content   # the default
          strict: "false"    # the default
```

## Two readers of one format

The linter shares no code with the DocuWaves backend on purpose: it is a second
reader of the spec, and both are held to the cases in
[spec/conformance/](../../spec/conformance/). Its own tests:

```sh
python -m pytest tools/docuwaves-lint
```
