# parser-hardening progress

Status: complete

Task: fix 8 fuzz findings (huge ints → 500, quadratic JS regexes, lab date ranges, surrogate in
errors, malformed USDA answers, deep JSON). Each fix gets a regression test.

## Done
1. yield_of: OverflowError on a huge int → None. Vectors: YIELDS + 10**400 (lists_recipes), page cases "a yield of 400
   digits", "an unclosed text after NaN" (recipe page; strict() writes ints beyond float as null as JS reads them).
   Test: tests/test_recipe_import.py test_yield + test_a_yield_of_hundreds_of_digits_is_no_yield (failed before: OverflowError).
3. recipe_import.js jsonLoads: string regex now always ends (`\\[\s\S]`, `(?:"|\\?$)`); `\` + newline was also quadratic.
   Differential random test vs old regex: 0 diffs in 3M (scratchpad/diff_json.mjs).
4. lab_import.js: parseCsv tracks `blank`; matchHeader uses linear nameAndUnit() equal to the old regex (2M random diffs: 0,
   scratchpad/diff_hdr.mjs). Timing: tests/js/parser_speed.test.mjs (+ tests/test_parser_speed.py); old engines time out (>90 s).

2. Huge numbers: models validate_nutrients/targets read OverflowError as inf (as JS); data_import json.loads(parse_int=
   _bounded_int) refuses |n| > 2**53 as NotFinite (JS twin mock/import.js nonFinite refuses |n| > 2**53 too; vector step
   "number beyond the database" changed; run_vectors hand check "a whole number beyond 2**53"); off._finite_number,
   foods._as_float/_finite, mcp/tools, guidance/*, meals, nutrients, rules_kidney, ai/prompts _number (non-finite → None, as JS).
   Vectors: usda + barcode "numbers_of_400_digits". Import vectors cannot hold Infinity (replay re-stringifies), so no 400-digit cases there.
5. short() replaces lone surrogates with U+FFFD (JS twin too). Test: test_a_version_with_a_lone_surrogate_is_refused_plainly.
6. foods.map_usda_answer (WRONG_SHAPE → UsdaError 502 "USDA returned an unexpected record"): usda_import, usda_record,
   usda_search (non-mapping items skipped, as JS), barcode usda_step (maps before caching; cached bad record ignored).
   Portion amount inf/nan no longer shown ("inf (30 g)") on both sides. JS mock foods.js answers 502 on PyError.
   Tests: test_api usda_answers_of_the_wrong_shape / numbers_of_hundreds; test_barcode_api two tests (all failed before).

7. fhir_labs.js dayOf (also C-CDA): time checked with or without a zone (hh<24, mi<60, ss<=60; a leap second counts as :59);
   offsets beyond 14:00 or minutes > 59 → "is not a date the app can read". Hand cases in gen_fhir_labs_vectors.mjs and
   gen_ccda_labs_vectors.mjs ("impossible times and time zones ..."); with the old engine the generator stops (+99:99 read as 2026-08-28).

8. app_gateway._only_keys catches RecursionError (403 like other bad bodies there). RecursionError added to every
   json.loads of outside data that caught only ValueError (webauthn, sync_feed, sharing, care_suggestions, off, foods, list_sync,
   instacart, withings, whoop, oidc incl. split_jws, ai transport/client/quality). Test: test_app_gateway deep body (3.11 parser
   and a stubbed json for newer Pythons; failed before).
CHANGELOG `### Fixed` and ARCHITECTURE (import 2^53 rule, twin note, FHIR/C-CDA day rule) updated.

## Final check
Full `python -m pytest`: everything passed except 42 UI page tests (body import, C-CDA page, care notes, care team).
Other agents were editing UI files in the same tree during the run. Run again on their own, all four files pass.

## Checks
node tests/js/run_vectors.mjs; node --test tests/js/parser_speed.test.mjs;
python -m pytest tests/test_recipe_import.py tests/test_phone_recipe_import.py tests/test_lists_recipes_ui.py tests/test_lab_import.py
