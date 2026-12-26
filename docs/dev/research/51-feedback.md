# 51. Report a problem, suggest something, and the roadmap

Status: built, 2026-12-18 (steps 1 and 3 in PR #275; steps 2 and 4 after it). Asked for by Sully for both food apps and Kitchen Wall. Kitchen Wall uses the same fields under
`/api/v1`.

## Start from what exists

**Send feedback** already exists, for test accounts only (design note 26 §6, schema step 28, `app/feedback.py`,
`js/views/feedback.js`): a sheet asks what the tester was trying to do, what happened, whether the screen was useful and
"this looked wrong or unsafe"; the server adds the screen name, app version and time; admins read, filter, mark done, export
CSV and delete what is done. This note opens it to everyone and adds ideas, statuses, a roadmap and GitHub issues. Nothing
that exists is taken away.

## What people get

* **A button for everyone.** The header's Send feedback button shows for every signed-in person (still on every screen),
  and Settings gets a **Report a problem or suggest something** chip at the top. The sheet first asks: **Something is wrong**
  or **I have an idea**.
  * Something is wrong: what you were trying to do, what happened, "this looked wrong or unsafe" (as today).
  * An idea: a short title and details.
* **From Ask.** Ask can offer to file one ("the scale keeps disconnecting", "I wish I could…"). It is always a card, like a
  taste: nothing is filed until the person presses **Send**.
* **My reports** under the form: what I sent, its status (new, accepted, declined, done) and the admin's note.
* **Roadmap.** A list everyone can open: accepted and done items by title, with no names. A person can +1 one that is not
  their own.
* **Admin.** Server administration → Feedback gains a status, a note, and editing of the title and text, besides what is
  there. Mark done stays (it sets the status to done).

## Getting it to the builder

When the admin accepts an item and the server has a GitHub token, the server can open an issue in the app's repository:
title, text, kind and app version, label `from-app`. The link is kept on the item. The admin sees and can edit the exact
text first, because kidney-health's repository is public. A person's name, email, log or health data are never sent.

* `GITHUB_ISSUES_TOKEN` or `GITHUB_ISSUES_TOKEN_FILE`: a fine-grained token with Issues read and write on one repository.
* `GITHUB_ISSUES_REPO`: `owner/name`. Off unless both are set. Through the SSRF-checked transport, `api.github.com` only.

## API

Existing routes keep their fields; new fields are optional, so old pages and the iPhone app keep working.

| Route | Change |
|---|---|
| `POST /api/feedback` | Everyone, not only test accounts. New: `kind` (`bug` default, or `idea`), `title` (≤ 120, required for an idea), `details` (the same as `happened`). `screen` stays (Kitchen Wall calls it `page`). |
| `GET /api/feedback` | Everyone. Each item adds `kind`, `title`, `status`, `admin_note`, `issue_url`, `votes`. |
| `GET /api/feedback/roadmap` | New: accepted and done items: id, kind, title, status, votes, voted, mine. |
| `POST`/`DELETE /api/feedback/{id}/vote` | New: +1 a roadmap item, one per person, not your own. |
| `GET /api/admin/feedback` | Adds `status=new\|accepted\|declined\|done` next to `state`. |
| `PATCH /api/admin/feedback/{id}` | Adds `status`, `admin_note`, `title`, `details`, and later `open_issue`. `done` stays. Audited. |

## Storage

Schema step 52 adds to `feedback`: `kind`, `title`, `status` (old rows: `done` if `done_at` is set, else `new`),
`admin_note`, `issue_url`, `updated_at`; and a `feedback_votes` table (feedback_id, user_id, created_at; primary key both;
`ON DELETE CASCADE`).

## Screenshots (step 67, owner 2026-12-26)

"it should also be able to include a saved screenshot of an error/bug". Kitchen Wall does the same.

* Up to ten saved pictures, for a problem or an idea (three until 0.50; owner, 2026-12-26: "allow up to 10 screen shots"). The text goes
  first and each picture in its own request, `POST /api/feedback/{id}/screenshots`, so no body limit is reached and one that failed can be
  sent again. The page redraws each as a JPEG of at most 2,000 px and 900 KB; the server
  checks and rewrites it again (`imagecheck.check_jpeg`), so no metadata is kept.
* A picture can show health data and kidney-health's repository is public. So a picture is for the sender and the admins only, it is
  never on the roadmap and never sent to GitHub. The issue says only "2 screenshots are kept in the app."
* It is deleted when the item is done or declined, when the sender deletes it, and with the sender's account, even when the item
  stays on the roadmap. Resetting a test account deletes its screenshots and keeps the text.
* `POST /api/feedback` takes `screenshots` (base64). Items carry `screenshots: [{id}]`. `GET` and `DELETE
  /api/feedback/{id}/screenshots/{n}` are the sender's; `GET /api/admin/feedback/{id}/screenshots/{n}` is the admins'.
* `GET /api/feedback` says `max_screenshots`, so a newer iPhone app hides the button when its server is older.
* Ask files a report without a picture.

## Safety

Text is stored as typed and shown with textContent. It is never read by the meal or AI features. Ask's `file_feedback` is a
card in every trust mode. A message about a low or an emergency gets the app's own cards first, as any Ask message does.

## Steps

1. Step 52, everyone can send, ideas, statuses, roadmap and votes, admin changes, the sheet and Settings chip, tests.
2. Ask's `file_feedback` card.
3. GitHub issues on accept.
4. iPhone app: the routes through the gateway allow-list (`ServerAPI.swift`).
