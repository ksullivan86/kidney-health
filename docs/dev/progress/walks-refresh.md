# walks-refresh progress

Status: in progress

Task: fix stale checks in tools/e2e walks (parity, device, journey, sharing, cloud_env, push,
mcp_smoke, a11y, upgrade, sandbox tap targets). Commit locally only; the orchestrator pushes.

Python: /tmp/claude-0/s/432961145547/scratchpad/venv/bin/python

## Done

## Next
- 1 parity: client_id ignored except section 12 (fixed ids exact, two random UUIDs equal); demo gets
  test_account:false in _me and app_sync_enabled:false on device tokens; tests/test_push_ui.py covers both.
  parity.py rerun: 7011 checks, 0 mismatches.
- Handbook site for journey built at scratchpad/walks/site with scratchpad/hbvenv.
- Note: a mistaken run wrote a stray /device directory (device.py --out /device); deleting it was refused, left for the person.
