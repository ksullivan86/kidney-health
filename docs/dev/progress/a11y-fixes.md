# a11y-fixes progress

Status: in progress

Task: 12 accessibility audit fixes (tab bar at 200% zoom, labs filter, field errors, live regions,
tab order, h1s, welcome close, plan list semantics).

## Done (code edited, not yet verified in a browser)
1. Tab bar: base.css container query `tabbar` on .tablist (<720 px); below 18.5rem icons only, words sr-only.
2. labs.css: filter row wraps, select min-width min(180px,100%).
3. body.js showError(box, text, field): aria-invalid + aria-describedby on the field, cleared with the message.
4. add.js: servings/grams errors via KH.forms.fieldError under the field (no toast); cleared on open/submit.
5. settings.js: no aria-live on #set-server-sync/#set-server-changes; #set-server-sync-live one line after Sync now.
6. index.html: nav.tabs moved to the end of .topbar-inner (after header buttons); desktop keeps look via
   `order` (.brand -2, .tabs -1). Trade-off: on desktop Tab now reaches the header buttons before the tabs.
   Moving it after <main> would break the desktop header (nav is static in the header from 720 px).
7. ask.js: no "Answer received." (role=log reads the answer).
8. today.js showDateLabel / plan.js week label: written only when the text changes.
9. index.html: inner role=region dropped on set-devices-body, set-lists-body, set-reminders-body.
10. h1 per view: sr-only h1 on today/add/plan/trends/profile; labs/visit/notes/settings/admin/ask titles h2→h1.
    tests/test_test_accounts_ui.py updated.
11. welcome.js open({fromSettings}) adds #welcome-close; settings.js passes fromSettings: true.
12. plan.js: plan-day is a div role=listitem (was article).

## Next
- build: python3 scripts/build_preview.py --device /tmp/claude-0/s/432961145547/scratchpad/a11y/site
- verify with harness (a11y/h/repro.mjs), tests, a11y.py, device_mode.py; update a11y.py open note;
  CHANGELOG after "Release 0.26.2"; commit.

## Notes
- settings.js also has the 0.26.2 version bump (other agent); commit settings.js only after
  their "Release 0.26.2" commit lands.
