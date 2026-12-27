Status: in progress

# Report a problem / suggest something (design note 51)

Branch `claude/project-thread-2yfqzh` (continues `claude/feedback`). Shared with Kitchen Wall (same fields under /api/v1);
Feed Me gets it on the next upstream merge.

## Done (verified with the tests named)
* Step 1: schema step 52 (kind, title, status, admin_note, issue_url, updated_at, feedback_votes, owner-deleted trigger);
  everyone may send; ideas; roadmap + votes; admin status/note/title/details; sheet with kind choice, What you sent, Coming up;
  Settings chip; admin editor. Tests: tests/test_feedback_roadmap.py, tests/test_test_accounts.py, tests/test_test_accounts_ui.py.
* Step 3: GitHub issues (app/github_issues.py, GITHUB_ISSUES_TOKEN[_FILE], GITHUB_ISSUES_REPO), admin sees issue_preview first.
* Docs: ARCHITECTURE.md section, docs/accounts.md, deployment, network-allowlist, security, handbook pages; openapi regenerated.

## Done on branch ask-feedback (local, then pushed after #275 merges)
* Ask file_feedback (app/ai/chat_feedback.py, rule 14, PROMPT_VERSION 2026-12-18.4, fixtures, device vectors, own-key
  prompts, aijudge.js), card in ask.js; iPhone gateway routes (app_gateway ALLOWED, ServerAPI.swift, mock/lists.js);
  feedback.js kept in the device build. tests/test_ai_chat_feedback.py; test_ai_chat budget 7500 -> 7800 (the prompt grew).

## Done on branch project-thread-3l368u (2026-12-26)
* 10 screenshots: the text goes first, then one picture per request (`POST /api/feedback/{id}/screenshots`), "Send the rest"
  after a failure. One admin button (Send to GitHub, or Copy the report), Save the N screenshots, links cut at `?` and `#`.
* Checked in Chromium at 390 px: 12 pictures chosen, 10 kept, one upload cut off and sent again, saving 10, copying the text.

## Next
1. (done above) Ask's file_feedback card (like set_food_preference: chat.py SAVE_TOOLS, chat_save.py, prompts.py, ask.js, fixtures).
   Asked the kidney-health thread first because it is editing Ask.
2. iPhone gateway allow-list (ios ServerAPI.swift Route list), then show the button in device mode when paired.
3. Feed Me: merge upstream main after the PR merges.

## Checks
* `python -m pytest -q tests/test_feedback_roadmap.py tests/test_test_accounts*.py`
* `python scripts/gen_openapi.py --check`
* Full suite is slow here (~90 min); rely on CI.
