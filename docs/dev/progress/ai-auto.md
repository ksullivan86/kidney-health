Status: complete

# Auto AI: local first, cloud when local is down

Branch `claude/ai-auto-switch`.

## Done

* `local_then_cloud` (Auto) now also covers a local AI that is down: `routes.LOCAL_DOWN` is `dns_failed`,
  `connect_failed`, `timeout`, `http_5xx`. A wrong set-up (401, 403, 404, 429), quota and a refusal never move to the cloud.
* Ask takes Auto too. It moves only when the first model call of a message fails with a `LOCAL_DOWN` error, before any
  tool ran or anything was saved (`run_chat`, `_chat_for`).
* Admin table: **All features** buttons (Local, Cloud, Auto). They fill the table and skip lab reports and rows the
  environment sets. Nothing is saved until Save.
* Lab reports stay local only. Every cloud request still goes through the privacy filter and needs the person's consent
  for that host. Tests for both are in `tests/test_ai_fallback.py`.
* Docs: `docs/ai.md`, `docs/privacy.md`, `ARCHITECTURE.md` tier 3, the handbook configuration page, the changelog.

## Not done

* A person's own one-press switch. People still pick Local or Cloud per feature in Settings (note 32).
* The kept cloud answer (10 minutes) shows the "checks" line again even when the first fallback was for a local AI that
  was down.
* No run against a real local and cloud AI. `tools/e2e/fallback.py` has the updated strings but was not run.

## Checks

```
python -m pytest tests/test_ai_*.py tests/test_lab_photo*.py tests/test_settings*.py tests/test_openapi_snapshot.py tests/test_vision_api.py
node tests/js/run_vectors.mjs
python tests/data/gen_settings_vectors.py --check
python scripts/gen_openapi.py --check
```
