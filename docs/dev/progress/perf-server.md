# perf-server progress

Status: complete

Task: make six server paths faster with identical answers (saved meals list, log CSV export, export.zip and `_half_up`,
the iPhone change feed and its hourly limit, a log index for food search, plan-days pools).

## Measuring

Heavy account (27,384 entries over 5 years, 2,395 foods, 300 saved meals): scripts in
`/tmp/claude-0/s/432961145547/scratchpad/pf/` (gen.py → heavy-export.json, seed.py → heavy-data, prep.py adds a sync token,
golden-data is the copy every run starts from). `bench.py <tree> <port> <label>` starts that tree's server on a fresh copy,
times the routes over HTTP and saves each answer to `out-<label>/`. `walk.py`, `exp.py`, `plan.py`, `inproc.py` time the same
work in-process and dump it for `cmp`. Trees: `pf/base` (git archive of c4a83756) and `pf/after` (git archive of 70c1dba2).
The machine was shared with other agents (load 3–4), so numbers move ±15 %.

| Route (HTTP, p50) | Before | After |
|---|---|---|
| GET /api/meals (300 meals, 737 KiB) | 93–101 ms | 36 ms |
| export.csv, 5 years | 5,052–5,556 ms | 609 ms |
| export.zip | 3,103–3,556 ms | 2,921 ms (in-process build 3.3 s → 1.9 s) |
| foods?q=chicken / ch / rice | 22–36 ms | 11–14 ms |
| plan-days 28 | 647–699 ms | 587 ms (pools 272 → 61 ms profiled) |
| feed walk from 0, in-process | 74 pages, 4.0 s | 2.6 s |
| feed walk from 0, HTTP | 6.3–6.9 s, page p50 82–85 ms | 6.3 s, page p50 72 ms |
| a second walk at once | 429 after 46 pages | all 74 pages |

Every saved answer is byte-identical before and after (meals, both CSVs, 5 searches, plan-day, plan-days 7 and 28, all 74 feed
pages, every file of export.zip except `exported_at` and the activity list of the run's own sign-ins).

## Done (each verified as above, plus the tests named)

1. `app/meals.py`: `MealItems` reads the foods of many meals in one `IN` query and builds each (food, servings) once; each item is
   a fresh dict. `templates_of` for the list route and the export. Test: `tests/test_same_answers_faster.py` (one foods query,
   same JSON as row by row, deleted food and an id beyond 64 bits).
2. `app/log.py` export.csv yields 500 rows a piece (`CSV_CHUNK_ROWS`). Test: same bytes for piece sizes 1, 2, 5, 6; empty export.
3. `app/nutrient_core.py`: `_half_up` and `round_value` behind `lru_cache` (65,536); zero skips the cache because 0.0 == -0.0
   but they round to themselves with their sign. Checked against the old module on 100k values × every key. `app/account.py`
   reads the log once; `entry_fields(row, warnings_cache)` shares warnings of equal values (a -0.0 value is never a key).
4. `app/sync_feed.py`: `Reader.rows` reads each kind of a page in one query, foods in one more (via `MealItems`); `row` is
   `rows` of one. Limit: `push_changes_more`, 1,000 an hour, for the next page of a read (the cursor this token was just given
   with `more`, kept per token in `FeedWalks` on `app.state`, one use). The wire format is unchanged: the phone stores a food
   only from the page whose rows use it (`server_changes.js` `resolveFood`); in `meals` mode it skips entries, so their foods are
   never stored, and a later page could need them. Tests in `tests/test_sync_feed.py` (own limit, replay counts as a read, the
   more-limit holds, one-by-one = together, two foods queries).
5. `app/migrations/m039_log_food_index.py`: `log_user_food_created`. Plans of other log queries checked with EXPLAIN: only
   `DISTINCT food_id`, the import's dedupe read (a Counter) and app_sync's `LIMIT 1` lookup (lowest rowid either way) change index.
   Test `tests/test_migration_m039.py`.
6. `app/guidance/planner.py`: `PoolOrder` sorts the eligible foods once per plan-days request; each day re-ranks only the foods
   in `prev2`, the day's foods and their families, merges them with the first `pool_size` untouched foods. Falls back to
   `build_pools` when the habit differs in more than `prev2`. JS twin unchanged (answers are identical, vectors pass).
   Test `tests/guidance/test_pool_order.py` (60 random days × 2 preference sets; whole plan with and without).

Docs: ARCHITECTURE (migration rows 38 and 39, the feed's limits), `docs/push.md`, note 39 "as built", CHANGELOG Unreleased.

## Checks

```
python -m pytest tests/guidance tests/test_planning.py tests/test_export_delete.py tests/test_export_vectors.py \
  tests/test_saved_meal_lifecycle.py tests/test_sync_meals.py tests/test_sync_feed.py tests/test_app_sync.py \
  tests/test_migration_m039.py tests/test_migrations_framework.py tests/test_same_answers_faster.py tests/test_api.py
node tests/js/run_vectors.mjs
```
