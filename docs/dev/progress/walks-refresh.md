Status: complete

# walks-refresh progress

Task: fix stale checks in tools/e2e walks (parity, device, journey, sharing, cloud_env, push,
mcp_smoke, a11y, upgrade, sandbox tap targets). Commit locally only; the orchestrator pushes.

Python: /tmp/claude-0/s/432961145547/scratchpad/venv/bin/python. Logs: scratchpad/walks/mine/<script>.log.
Handbook site for journey: scratchpad/walks/site (built with scratchpad/hbvenv, mkdocs from handbook/requirements.lock).
Old v0.2 server needs httpx: scratchpad/httpx-lib plus wrapper scratchpad/py-old (pass as --server-python).

## Done (verified)

1. parity.py: client_id in IGNORE; section 12 (GIGNORE, the 12i GET /api/log calls) compares it, two random
   UUIDs counting as equal and the walk's fixed ids exactly. Demo: test_account:false on _me, app_sync_enabled:false
   on device tokens (tests/test_push_ui.py). Rerun: 7011 checks, 0 mismatches.
2. device.py: "AI features are on for you." and AI_AUDIT_RETENTION_DAYS=7.
3. journey.py: same text; [6] checks phosphorus (flagged on every seeded day); [8] waits for networkidle before
   about:blank, expects /api/foods/builtin 401 and ERR_ABORTED of batch/builtin; [4] waits for the fresh Today
   render (a stale draw showed "K 0" once under load).
4. sharing.py: pick("apple juice"). 89/0.
5. cloud_env.py: AI_ROUTE_RECIPES. 43/0.
6. push.py: 4 expiry options. 101/0.
7. mcp_smoke.py: servings_made and source_url. 36/0.
8. a11y.py: sheet_keyboard runs the keyboard walk before names/contrast. --only 375-light: 207/0.
9. upgrade.py: v3 start is now tag v0.3.0 (schema 7); 9ef9151 exists only on refs/pull/2/head. Entries expect a
   UUID client_id. tests/test_e2e_tools.py accepts a tag (committed with the CSS commit by mistake). 71/0.
   The repo was unshallowed (git fetch --unshallow --tags) for this.
10. Sandbox: email input got the field style (base.css), Care summaries 44 px on phones (touch.css), test in
    tests/test_layout_ui.py, CHANGELOG Fixed. sandbox --only top-phone-light-none --no-sweep: 0 issues.

Stray dir /device from a mistaken run (out path unset); removal was refused, left for the person.

## Final runs
journey.py 134/0 three times in a row (runs 4-6) after the [4] wait; device.py 192/0 twice.
