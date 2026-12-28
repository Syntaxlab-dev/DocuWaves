---
order: 2
published: true
title: Approval before publishing
---

A project can require that **nothing goes live without a second person's
approval**. Off by default; switch it on in the project's settings under
**Approval → Approval required**, or in the file:

```yaml title="content/handbook/_project.yml"
name: Handbook
review: required
```

## What changes for authors

**A published page keeps its live text while somebody works on it.** Saving
in the editor stores a *proposed version* next to the page; readers keep
reading the live one. The editor says so after every save.

**A draft goes live through an approval.** The publish switch is off for
drafts in such a project; submit the page instead.

When the text is ready: **Submit for approval**, optionally with a note for
the reviewer ("please check the second paragraph"). Until somebody decides,
you can **withdraw** the submission, or **discard** the proposed changes
entirely — the live page never had them.

## What reviewers do

**Approvals** in the admin sidebar lists everything waiting, with a counter.
An entry opens the page in its editor, where the review panel shows:

- who submitted it, when, and their note,
- **Show changes** — the proposed text against the live one, line by line,
- **Approve**, and **Request changes** with a comment.

Approving publishes in one step: the proposal replaces the live text (one
commit), and the approver's name and the date are written as the page's
[review note](/p/docuwaves/pages/review-notes). Requesting changes sends the
page back to its author with the comment; they edit and submit again.

## Comments on passages

A comment can point at the exact words it is about. Select a passage in the
editor (Markdown or visual) and press **Comment on selection**, then write
what should change. The review panel lists each comment under the passage it
quotes:

- Clicking the quote selects that passage in the Markdown editor, or finds it
  on the page in the visual editor.
- **Done** marks a comment as dealt with, and **Reopen** opens it again. Anyone
  who may review can do either: the author answering "fixed" and the reviewer
  agreeing are both normal.
- Only the person who wrote a comment can delete it.
- When the passage has been rewritten since, the comment says so and its quote
  is struck through. It stays in the list until somebody marks it done.

Comments work while there is something under review: a draft, or proposed
changes to a live page. They do not take a submission back, because a comment
changes no word of the text. **Read** accounts can comment too.

An approval clears them along with the rest of the review state. The commits
that added them stay in the history.

## Four eyes

**Whoever last changed the text cannot approve it** — not the person who
submitted it, the person who *wrote* it. The Approve button is disabled for
them, and says why. Editing a submitted text takes the submission back, so
nothing changes under a reviewer's eyes.

**Read** accounts can approve, request changes and comment, and nothing else.
Reviewing is reading, and the right reviewer is often somebody who should
not be editing.

## Assistants and synced docs

[AI assistants](/p/docuwaves/pages/the-mcp-endpoint) go through the same
door: in such a project, an assistant's change to a live page — or
`published: true` on a new one — is submitted for approval automatically,
and a person approves it.

Projects whose pages come from a code repository
([docs-as-code](/p/docuwaves/pages/docs-as-code)) are approved where they
are written: the pull request is the review.

## Telling a channel

Two optional [webhook](/p/docuwaves/pages/webhooks) events,
`review_requested` and `review_decided`, announce submissions and decisions
in a team channel. They carry no page text — what waits for approval is not
published yet.

## Where it lives

In the content repository, like everything else: the review state is a few
lines of front matter on the text under review (`review_comments:` holds the
comments on passages), and a proposal is a file in `<category>/_pending/`. The queue survives a reindex, a restore from backup
and a fresh clone.

## Proposals as Git branches

If your team already reviews in GitHub or GitLab, set `REVIEW_BRANCHES=on`.
Every proposal is then **also** kept as a branch in the content repository,
pushed to its remote when there is one:

```
docuwaves/proposal/<project>/<category>/<page>
```

(with the version and the language in the name where there are any). The
branch is one commit on top of the current state that applies the proposal
to the live page, so the host shows it as an ordinary diff and you can open
a pull request for it. It moves along with every new edit and is deleted
when the proposal is approved, discarded or folded into a draft. The editor
names the branch under the proposal banner.

The proposal in `_pending/` stays the record: approving in DocuWaves works
exactly as before. Merging the branch on the host instead does the same to
the text (it updates the page and removes the `_pending/` file), and the
next sync picks it up. A branch that could not be written or pushed is
logged and never fails the save.
