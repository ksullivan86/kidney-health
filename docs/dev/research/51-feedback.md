# 51. Report a problem, suggest something, and the roadmap

Status: design, 2026-12-18. Asked for by Sully for both food apps and Kitchen Wall. Kitchen Wall uses the same names and
fields under `/api/v1`.

## What people get

* **A form.** Settings has a **Report a problem or suggest something** chip at the top. The form asks: is it a problem or an
  idea, a short title, and details. The app adds the screen it was sent from and the app version. Nothing else is sent.
* **From Ask.** Say "the scale keeps disconnecting" or "I wish I could…" and Ask can offer to file it. It is always a card
  with the title and details, like a taste. Nothing is filed until the person presses **Send**.
* **My reports.** The same screen lists what the person sent and where each one stands: new, accepted, declined or done, and
  the admin's note.
* **Roadmap.** Everyone sees the accepted and done ideas and problems, by title, with no names. A person can +1 one that is
  not their own.
* **Admin.** Server administration → Reports lists them by status. The admin can edit the title and details, add a note and
  set the status. Accepting can open a GitHub issue (below).

## Getting it to the builder

When the admin accepts an item and the server has a GitHub token, the server opens an issue in the app's repository:
title, details, kind and app version, label `from-app`. The issue link is kept on the item. The admin sees the exact text
first and can edit it, because kidney-health's repository is public. A person's name, email, food log or health data are
never sent.

* `GITHUB_ISSUES_TOKEN` or `GITHUB_ISSUES_TOKEN_FILE`: a fine-grained token with Issues read and write on one repository only.
* `GITHUB_ISSUES_REPO`: `owner/name`.
* Off unless both are set. Calls go through the SSRF-checked transport to `api.github.com` only.

## API (the same in Kitchen Wall under `/api/v1`)

| Route | What it does |
|---|---|
| `POST /api/feedback` | `{kind: "bug"\|"idea", title (1–120), details (0–4000), page?, app_version?}` → 201, the item. Rate limited. |
| `GET /api/feedback` | The person's own items, newest first. |
| `GET /api/feedback/roadmap` | Accepted and done items: id, kind, title, status, votes, whether I voted. No author. |
| `POST /api/feedback/{id}/vote`, `DELETE …/vote` | +1 or take it back, one per person, not on your own, only on roadmap items. |
| `GET /api/admin/feedback?status=` | Admin: every item with its author's username. |
| `PATCH /api/admin/feedback/{id}` | Admin: `{status?, admin_note?, title?, details?, open_issue?}`. Audited. |

Not-yours is 404. Every route needs `current_user`; the admin routes need an admin.

## Storage

Schema step 52: `feedback` (id, user_id, kind, title, details, page, app_version, status, admin_note, issue_url,
created_at, updated_at) and `feedback_votes` (feedback_id, user_id, primary key both). Deleting a person deletes their items
and votes.

## Safety

Text is stored as typed and shown escaped. It is never read by the meal or AI features. Ask's `file_feedback` never files on
its own: it is a card in every trust mode. A report about a low or an emergency gets the app's own cards first, as any Ask
message does.

## Steps

1. Schema, routes, form and lists, admin screen, tests.
2. Ask's `file_feedback` card.
3. GitHub issues on accept.
4. iPhone app: the form goes through the gateway allow-list (`ServerAPI.swift`).
