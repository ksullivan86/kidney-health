Status: complete

# audit-leftovers: four leftovers from the 0.26.0 audit

One commit each. Tests run with the scratchpad venv: `python -m pytest -q -p no:cacheprovider <files>`.

1. Own key text limit: done. ai.js DATA_CHARS.own 80000 -> 60000 (= OwnAI.swift maxText), plain 413 "too_long" message in viaOwnKey and onPhone; pinned by tests/test_phone_own_key.py::test_the_page_and_the_phone_agree_on_the_own_key_text_limit (passes with test_phone_ai_more.py).
2. Care team name descriptions: done. sharing.care_team_summary docstring, AboutCareMember.name and AboutCareTeam.team descriptions, ARCHITECTURE.md, docs/push.md; openapi.json regenerated (scripts/gen_openapi.py). Test: tests/test_app_gateway.py::test_the_care_team_name_is_the_display_name_or_else_the_user_name; test_openapi_snapshot.py passes.
3. RecipePageFetcher: done. RecipePageLoad holds the completion in `completed` until metrics come (`metricsSeen`) or `metricsWait` (2 s) passes; a success with no metrics is refused as blocked; failures unchanged. Test: tests/test_phone_recipe_import.py::test_the_used_address_check_waits_for_the_metrics_and_fails_closed (Swift read, not compiled here).
4. asc_ci_certs.py: done. `old-runs` only lists (count; type, created/expiry date, last 6 of serial; no names); `old-runs --delete` removes; `this-run` unchanged. testflight.yml box runs the --delete form; ios/README.md updated. Tests: tests/test_asc_ci_certs.py, tests/test_ios_app.py (both pass).
