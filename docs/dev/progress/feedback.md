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

## Next
1. Ask's file_feedback card (like set_food_preference: chat.py SAVE_TOOLS, chat_save.py, prompts.py, ask.js, fixtures).
   Asked the kidney-health thread first because it is editing Ask.
2. iPhone gateway allow-list (ios ServerAPI.swift Route list), then show the button in device mode when paired.
3. Feed Me: merge upstream main after the PR merges.

## Checks
* `python -m pytest -q tests/test_feedback_roadmap.py tests/test_test_accounts*.py`
* `python scripts/gen_openapi.py --check`
* Full suite is slow here (~90 min); rely on CI.
