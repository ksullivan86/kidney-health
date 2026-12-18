Status: in progress

# Report a problem / suggest something (design note 51)

Branch `claude/feedback`. Shared with Kitchen Wall (same names under /api/v1); Feed Me gets it on the next upstream port.

## Done
* Design note `docs/dev/research/51-feedback.md`.

## Found
* Send feedback already exists for test accounts (app/feedback.py, js/views/feedback.js, step 28 table `feedback`). Note 51 now extends it. DO NOT overwrite app/feedback.py.

## Next
1. m052 feedback + feedback_votes; app/feedback.py routes; Settings chip + view; admin screen; tests.
2. Ask file_feedback card (like set_food_preference, app/ai/chat_preference.py).
3. GitHub issue on accept (egress transport, GITHUB_ISSUES_TOKEN[_FILE], GITHUB_ISSUES_REPO).
4. iPhone gateway allow-list (ios ServerAPI.swift Route list).

## Handoff (2026-12-18 07:15Z)
* m052_feedback_roadmap.py written (adds kind, title, status, admin_note, issue_url, updated_at; feedback_votes). Not yet run in tests.
* Next: edit app/feedback.py (everyone may send; kind/title/details; items add status etc.; roadmap + votes; admin PATCH status/note/title/details; list status filter), update tests for the "test accounts only" 404 rule, js/views/feedback.js (button for everyone, kind choice, roadmap, admin status), auth.js header button, Settings chip, docs. A draft of route tests for the first (wrong) design is in /tmp only; write new ones.
* Kitchen Wall thread uses the same fields under /api/v1 (told via thread message).
