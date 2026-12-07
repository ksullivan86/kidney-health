# parser-hardening progress

Status: in progress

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

## Next
2, 5, 6, 7, 8; CHANGELOG at the end.

## Checks
node tests/js/run_vectors.mjs; node --test tests/js/parser_speed.test.mjs;
python -m pytest tests/test_recipe_import.py tests/test_phone_recipe_import.py tests/test_lists_recipes_ui.py tests/test_lab_import.py
