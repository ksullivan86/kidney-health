Status: in progress

# audit-leftovers: four leftovers from the 0.26.0 audit

One commit each. Tests run with the scratchpad venv: `python -m pytest -q -p no:cacheprovider <files>`.

1. Own key text limit: done. ai.js DATA_CHARS.own 80000 -> 60000 (= OwnAI.swift maxText), plain 413 "too_long" message in viaOwnKey and onPhone; pinned by tests/test_phone_own_key.py::test_the_page_and_the_phone_agree_on_the_own_key_text_limit (passes with test_phone_ai_more.py).
2. Care team name descriptions (sharing.py, app_gateway.py, openapi.json): todo
3. RecipePageFetcher waits for metrics before completion, fails closed: todo
4. asc_ci_certs.py old-runs dry run by default, `--delete` to delete: todo
