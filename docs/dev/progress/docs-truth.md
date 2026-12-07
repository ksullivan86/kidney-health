# docs-truth progress

Status: complete

Task: fix 19 audit items where people-facing docs disagree with the code (handbook/docs/**, docs/*.md, README.md).
Commit locally only (release PR in CI). Do not push.

## Done (all committed locally, not pushed)
- 1 install.md Ask voice on iPhone. 2 AI history default 0 (4 pages). 3 upgrades tag 0.26.
- 4+13 "Use AI features"/"AI features", tab "Ask AI", heading "AI assistant" (generic "AI ideas" kept where it means ideas, and the real label "Food preferences for AI ideas").
- 5 handbook allowlist rows (Withings, Whoop, OIDC, SMTP); docs/network-allowlist.md checked complete vs app/egress users (foods, off, ai/netpolicy, auth/oidc, auth/policy, devices/*, instacart, list_sync, recipe_import, webpush, mail).
- 6 app/index.md: iPhone row, privacy line, "New in version" replaced by a link to Upgrades.
- 7 Settings → Account → Your data everywhere (also body.md, maintainers.md, privacy.md).
- 8 Server administration → AI providers / → People (also docs/ai.md, deployment.md, privacy.md).
- 18 Chrome wording (both pages: install icon, else menu item starting "Install", from pwa.js); "About & privacy" (card heading; chip says "About"); install.md heading "## The iPhone app".

- 9 configuration.md rows: MAX_IMPORT_BYTES, TEST_ACCOUNT_*, new "## Care team {#care-team}" (SHARING/CARE_NOTES), AI_ALLOW_TRUSTED_SAVES, PLAN_DAYS_MAX/AI_MAX (AI one has no effect yet per registry help). PUSH_ENABLED row: "These tokens only add".
- 10 privacy.md rows (STT, OIDC, email, Withings/Whoop, list app, Instacart, recipe pages, reminders).
- 11 deployment.md "From v0.24 to v0.25" + :0.26 tag.
- 12 USDA steps. 14 "Outside AI apps" (heading keeps {#assistant-access} anchor), table in screen order. 15 Never token lifetime.
- 16 docs/README (roadmap, ios/README, notes 11-39, body, push), install-on-your-phone iPhone section.
- 17 labels (Copy day…, Previous week, Add to plan, Invite someone/Create invite link, Create a password reset link, OFF in Server settings, Delete my account, latest TestFlight build).

- 19 in-flight request wording cut; one line "Closing a sheet does not undo a save you already sent." kept where useful.
- last_checked 2026-12-07 on every changed handbook page.

## Checks (all passed)
- venv=/tmp/claude-0/s/432961145547/scratchpad/venv/bin/python
- $venv scripts/build_handbook.py --check
- $venv -m pytest tests/test_handbook_content.py (592 passed) and every test that reads docs/ or handbook/docs (1721 passed)
- strict build: scratch venv hbv from `scripts/lock_without.py handbook/requirements.lock <tmp> watchdog`;
  `cd handbook && mkdocs build --strict -d <scratch>`; `python3 handbook/tools/check_links.py <scratch>`: 0 broken
- Pre-existing warning, not mine: settings-and-keys.md lists NOTE28 but does not cite it.

## Commits
Three local commits: self-hosting + deployment; handbook app pages; docs/*.md + this note.
