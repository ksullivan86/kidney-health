# One-item meals (design note 49)

Status: in progress. Branch `claude/meal-as-one-item`, stacked on `claude/assistant-server-tokens` (PR #266, schema step 49).

Done
* Step 1 server: schema step 50 (`m050_entry_groups.py`), `group_id`/`group_name` in Entry, LogCreate (both or neither),
  insert_entry, copy-day (new id per copied group), apply_template (groups when >1 entry), export and import (new id on import).
  OpenAPI regenerated. Tests: `tests/test_entry_groups.py`.

Next
* Step 2 web: Today and the Plan day show a group as one row (name, total, ingredients under it; Eaten and Delete act on all).
  The demo's JS twin of `apply` (js/mock) must group too.
* Step 3 iPhone: LocalLog keeps the fields; HealthWrite sends one correlation per group.
* Docs: ARCHITECTURE (schema table, log section), docs/, handbook logging page, CHANGELOG.

Check: `python -m pytest tests/test_entry_groups.py tests/test_data_import.py tests/test_openapi_snapshot.py`
