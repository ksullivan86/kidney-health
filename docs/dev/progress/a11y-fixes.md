# a11y-fixes progress

Status: complete

Task: 12 accessibility audit fixes (tab bar at 200% zoom, labs filter, field errors, live regions,
tab order, h1s, welcome close, plan list semantics).

## Done (all verified in Chromium with the audit harness and the repo's walks)
1. Tab bar: base.css container `tabbar` on .tablist (<720 px); at 18.5rem or less icons only, words sr-only,
   tabs >= 24 px. Threshold measured: widest word 39 px at 16 px text, so words show down to ~296 px.
2. labs.css: filter row wraps, select min-width min(180px,100%), max-width 100%.
3. body.js showError(box, text, field): aria-invalid + aria-describedby on the field, cleared with the message.
4. add.js: servings/grams errors via KH.forms.fieldError under the field (no toast); cleared on open/submit.
5. settings.js: no aria-live on #set-server-sync/#set-server-changes; #set-server-sync-live says one line after Sync now.
6. index.html: nav.tabs moved to the end of .topbar-inner (after the header buttons); from 720 px `order`
   (.brand -2, .tabs -1) keeps the look. Trade-off: on desktop Tab reaches the header buttons before the tabs.
   Moving the nav after <main> would break the desktop header (it is static in the header from 720 px).
7. ask.js: no "Answer received." (role=log reads the answer).
8. today.js loadDay / plan.js week label: written only when the text changes.
9. index.html: inner role=region dropped on set-devices-body, set-lists-body, set-reminders-body.
10. One h1 per screen: sr-only h1 on today/add/plan/trends/profile; labs/visit/notes/settings/admin/ask titles h2→h1.
11. welcome.js open({fromSettings}) adds #welcome-close; Settings passes fromSettings: true. First start unchanged.
12. plan.js: plan-day is a div role=listitem (was article).

Tests: tests/test_a11y_audit_fixes_ui.py (new), tests/test_test_accounts_ui.py (h1). tools/e2e/a11y.py: audit_fixes()
(phone widths) and the 320 px tab-word open question removed. tools/e2e/device_mode.py: Close and Sync now checks.
Docs: ARCHITECTURE.md (text size section), handbook settings-and-keys.md (bigger text), CHANGELOG Unreleased.

## Checks run
- pytest tests/test_*_ui.py tests/test_preview_build.py tests/test_admin_page.py tests/test_frontend_shell.py
  tests/test_device_*.py tests/test_server_sync_phone.py tests/test_a11y_audit_fixes_ui.py: pass
- node --test tests/js/*.test.mjs: 336 pass
- tools/e2e/device_mode.py: 202 pass
- tools/e2e/a11y.py (all configs): only failure is the entry sheet "focused control under the Moderate pill"
  (375 px), which fails the same way on 80b3cdb before these changes; not from this work.
