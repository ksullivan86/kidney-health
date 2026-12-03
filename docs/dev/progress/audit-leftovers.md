Status: in progress

# audit-leftovers: four leftovers from the 0.26.0 audit

One commit each. Tests run with the scratchpad venv: `python -m pytest -q -p no:cacheprovider <files>`.

1. Own key text limit: done. ai.js DATA_CHARS.own 80000 -> 60000 (= OwnAI.swift maxText), plain 413 "too_long" message in viaOwnKey and onPhone; pinned by tests/test_phone_own_key.py::test_the_page_and_the_phone_agree_on_the_own_key_text_limit (passes with test_phone_ai_more.py).
2. Care team name descriptions: done. sharing.care_team_summary docstring, AboutCareMember.name and AboutCareTeam.team descriptions, ARCHITECTURE.md, docs/push.md; openapi.json regenerated (scripts/gen_openapi.py). Test: tests/test_app_gateway.py::test_the_care_team_name_is_the_display_name_or_else_the_user_name; test_openapi_snapshot.py passes.
3. RecipePageFetcher waits for metrics before completion, fails closed: todo
4. asc_ci_certs.py old-runs dry run by default, `--delete` to delete: todo
