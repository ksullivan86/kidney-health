<!-- tests/test_vectors_readme.py reads this file. Keep one "## <name>_vectors.json" heading per vector file, and under it a line
"Top-level keys:" followed by a tight list that starts each item with the key in backticks. -->

# Test vectors

The `*_vectors.json` files in this folder pair inputs with the answers the server gives. Each one was made by running the server's own
code on a set of inputs and writing down what came out. They are plain JSON, so any language can read them.

They exist for two reasons.

* The demo and the preview run in a browser with JavaScript copies of some server logic. We call them twins. A twin must give the same
  answer as the server, and the vectors are how that is checked.
* Another client can check its own copy of the same rules the same way, without reading the Python. The planned iOS app is the first.

Two commands check the vectors. Both run without a network.

```bash
python -m pytest                  # each generated file is what the server gives now
node tests/js/run_vectors.mjs     # the browser twins give the answers in the files; exits 0 when every vector matches
```

## When server logic changes

1. Change the server and its twin.
2. Regenerate the file with the command in the table below, and read the diff. It should show only what you meant to change.
3. Run both commands above. Fix the twin until they pass.

Never edit a generated file by hand. If a replay fails, fix the twin or the server, not the vectors or the runner.
[CONTRIBUTING.md](../../CONTRIBUTING.md#the-parity-rule-demo-mode) has the same rule from the contributor's side.

Run the commands from the repository root.

| File | Command |
|---|---|
| `activity_vectors.json` | `python3 tests/data/gen_activity_vectors.py` |
| `ai_device_vectors.json` | `python3 tests/data/gen_ai_device_vectors.py` |
| `ai_meal_vectors.json` | `python3 tests/data/gen_ai_meal_vectors.py` |
| `apple_health_vectors.json` | `node tests/js/gen_apple_health_vectors.mjs` |
| `ask_vectors.json` | `python3 tests/data/gen_ask_vectors.py` |
| `barcode_vectors.json` | `python3 tests/data/gen_barcode_vectors.py` |
| `batch_vectors.json` | `python3 tests/data/gen_batch_vectors.py` |
| `body_vectors.json` | `python3 tests/data/gen_body_vectors.py` |
| `care_vectors.json` | `python3 tests/data/gen_care_vectors.py` |
| `device_map_vectors.json` | `python3 tests/data/gen_device_map_vectors.py` |
| `ccda_labs_vectors.json` | `node tests/js/gen_ccda_labs_vectors.mjs` |
| `entry_version_vectors.json` | `python3 tests/data/gen_entry_version_vectors.py` |
| `export_vectors.json` | `python3 tests/data/gen_export_vectors.py` |
| `fhir_labs_vectors.json` | `node tests/js/gen_fhir_labs_vectors.mjs` |
| `guidance_vectors.json` | `python3 tests/data/gen_guidance_vectors.py` |
| `glucose_vectors.json` | `python3 tests/data/gen_glucose_vectors.py` |
| `history_vectors.json` | `python3 tests/data/gen_history_vectors.py` |
| `peptide_vectors.json` | `python3 tests/data/gen_peptide_vectors.py` |
| `import_vectors.json` | `python3 tests/data/gen_import_vectors.py` |
| `kidney_function_vectors.json` | `python3 tests/data/gen_kidney_function_vectors.py` |
| `lab_import_vectors.json` | `node tests/js/gen_lab_import_vectors.mjs` |
| `left_some_vectors.json` | `python3 tests/data/gen_left_some_vectors.py` |
| `lists_recipes_vectors.json` | `python3 tests/data/gen_lists_recipes_vectors.py` |
| `menu_link_vectors.json` | none: written by hand |
| `meta_vectors.json` | `python3 tests/data/gen_meta_vectors.py` |
| `personal_target_vectors.json` | none: copied from a design note |
| `pantry_vectors.json` | `python3 tests/data/gen_pantry_vectors.py` |
| `phone_reminder_vectors.json` | none: written by hand |
| `push_vectors.json` | `python3 tests/data/gen_push_vectors.py` |
| `recipe_kitchen_vectors.json` | `python3 tests/data/gen_recipe_kitchen_vectors.py` |
| `recipe_page_vectors.json` | `python3 tests/data/gen_recipe_page_vectors.py` |
| `rules_vectors.json` | `python3 tests/data/gen_rules_vectors.py` |
| `search_rank_vectors.json` | `python3 tests/data/gen_search_rank_vectors.py` |
| `settings_vectors.json` | `python3 tests/data/gen_settings_vectors.py` |
| `shopping_vectors.json` | `python3 tests/data/gen_shopping_vectors.py` |
| `prices_vectors.json` | `python3 tests/data/gen_prices_vectors.py` |
| `recipe_vectors.json` | `python3 tests/data/gen_recipe_vectors.py` |
| `symptoms_vectors.json` | `python3 tests/data/gen_symptoms_vectors.py` |
| `targets_vectors.json` | `python3 tests/data/gen_targets_vectors.py` |
| `usda_vectors.json` | `python3 tests/data/gen_usda_vectors.py` |

What to know about the commands:

* Every generator writes the file in place. The Python ones and `tests/js/gen_apple_health_vectors.mjs` also take `--check`, which
  writes nothing and exits 1 when the file is out of date. That is what pytest runs.
* `tests/js/gen_ccda_labs_vectors.mjs`, `tests/js/gen_fhir_labs_vectors.mjs` and `tests/js/gen_lab_import_vectors.mjs` have no `--check`.
  The files hold hand-written expectations, so read `git diff` after running them.
* The generators for body, entry version, export, import, meta and symptoms start the app on a temporary database. They need the app's
  dependencies and no network.
* `personal_target_vectors.json` is not regenerated. Change `docs/dev/research/05-personalized-targets.md` first.

## How the shapes are written

In the sections below, a shape such as `{name: string, expected: object}` lists the fields of one case. `field?` is a field that
is not in every case, `a | b` means one of the two, `[x]` is a list of `x`, and `null` is JSON null. Most files have an `about` key. It is free text
saying where the file comes from, and no replay reads it.

## activity_vectors.json

The active-day calorie extra from Whoop (design note 28): the usual quiet-day level and the extra added to a day's calorie target.

* Server: `app/activity.py`.
* Browser twin: `app/static/js/engine/activity.js` (the demo uses it in `app/static/js/mock/activity.js`).
* Made by `tests/data/gen_activity_vectors.py`.

Top-level keys:

* `constants`: `window_days`, `min_days`, `percentile`, `share_default`, `share_min`, `share_max`, `ceiling_min` and `ceiling_max`.
* `quiet_cases`: `{name: string, history: [number | null | boolean], quiet_kcal: int | null}`, the lower quartile of the finished days.
* `extra_cases`: `{name, setting: {enabled, share_pct, ceiling_kcal}, target: number | {min, max} | null, burned: int | null,
  history: [int], calorie_extra: object | null, raised: number | object | null}`.
* `active_cases`: `{name, setting, targets: object, whoop: object | null, level: 0 | 1 | 2, kidney: boolean, day: object,
  active_day: object | null}`. `day` is the targets for that day, and `active_day` says why they went up. It is null when they did not.

What a replayer must get right:

* Only whole, positive numbers count as days; `true`, fractions, 0 and nulls do not.
* Sodium, potassium, phosphorus, calcium, fluid and carbs per meal never go up. Protein does not with kidney disease.
* The extra is never negative, is rounded half up to 10 kcal with whole-number arithmetic, and never passes the ceiling.
* Only the calorie target changes; both ends of a range move by the same amount.

## ask_vectors.json

Ask with no server (design note 59): the checks on every answer and the step loop.

* Server: `app/ai/chat.py`, `app/mcp/measures.py` and `app/guidance/taste.py`.
* Browser twins: `app/static/js/engine/askjudge.js` and `askfood.js`, used by `app/static/js/mock/ask_here.js` and `ask_run.js`.
* Made by `tests/data/gen_ask_vectors.py`; `--check` says whether the file is current.

Top-level keys:

* `constants`: the limits and unit lists both sides must share.
* `tools`: the names of the tools each form of Ask offers.
* `texts`: the fixed sentences the app puts in place of an answer.
* `prompts`: the words the loop sends back to the AI.
* `sources`: the regular expressions of the rules, as the server has them.
* `not_figures`: keys whose numbers are never shown as figures.
* `policy_cases`: a text, and what the dose rules leave of it.
* `quantity_cases`: a text, and the amounts found in it.
* `answer_cases`: an AI's answer with the results it had, and what is shown.
* `fmt_cases`: how a number is written.
* `history_cases`: the earlier messages, and what is kept of them.
* `numbers_cases`: tool results, and the figures shown under the answer.
* `step_cases`: one reply of the AI, read as a step.
* `safety_cases`: a message, and the card a low or an emergency gets.
* `loop_cases`: whole messages with written replies.
* `split_cases`: "2 cups rice" split into amount, unit and food.
* `quantity_text_cases`: an amount written as text.
* `measure_cases`: a food's serving words, and the measures read from them.
* `unit_cases`: a unit and a food, and how much one of it is.
* `word_cases`: the words of a food name.
* `taste_cases`: a food, and its tastes.
* `meal_taste_cases`: a meal, and its tastes.

## ai_meal_vectors.json

AI meal ideas and AI recipes on the iPhone app, for the person's own AI key and the iPhone's own model (design note 39 §6.6).

* Server: `app/guidance/ai_bridge.py` (the candidates and the meal check of an idea), `app/ai/guard.py` (the ideas judge),
  `app/ai/recipes.py` (recipe candidates and the recipes judge, with cooking steps off) and `app/ai/prompts.py` (the data blocks,
  the person block and how the condition is worded).
* Browser twin: `app/static/js/engine/aimeal.js` (used by `app/static/js/mock/ai.js`).
* Made by `tests/data/gen_ai_meal_vectors.py`, from the inputs of `gen_guidance_vectors.py`.

Top-level keys:

* `format`: the file's format number.
* `about`: where the file comes from.
* `label`: the provider named in the judged answers.
* `model`: its model.
* `foods`: the food rows, as in `guidance_vectors.json`.
* `cases`: `{id, input, call: {fn, ...}, output}`. `input` has the shape of a guidance case. `fn` is one of `condition_text`,
  `person_block`, `ai_candidates`, `ai_validate`, `ai_judge_ideas`, `ai_next_meal_data` (the data block and the fallback),
  `ai_recipe_candidates`, `ai_recipe_data` and `ai_judge_recipes`.

## ai_device_vectors.json

The server's checks on an AI answer, for the iPhone app's own AI (design note 38 §5.6). In device mode the page asks Apple's
on-device model and runs these checks on its answer itself.

* Server: `app/ai/features.py` (prefilter, serving amounts, the describe-a-meal judge), `app/ai/guard.py` (name policy),
  `app/ai/chat.py` (dose and lab words), `app/ai/prompts.py` (the data in a prompt) and `app/ai/lab_report.py`.
* Browser twins: `app/static/js/engine/aijudge.js` and `app/static/js/engine/lab_report.js` (the demo uses them in `app/static/js/mock/ai.js`).
* Made by `tests/data/gen_ai_device_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `constants`: `refused_text`, `prompt_version`, `parse_text_chars`, `units`, `max_parse_items` and `max_lab_rows`.
* `foods`: the food list of the fixed search the parse-meal cases use (a food matches when its name holds every word of the query).
* `prefilter_cases`: `{text, dose_g, red_flag: boolean, dose_reason: string | null, lab_words: boolean, medicine_question: string | null,
  output: {status, cards, ai_called} | null}`.
* `name_policy_cases`: `{text: string | null, limit: int, output: [string | null, string | null]}`.
* `serving_quantity_cases`: `{desc: string, output: [number, string] | null}`.
* `servings_for_cases`: `{amount: number | null, unit: string, food: {serving_desc, serving_g}, output: number | null}`.
* `payload_cases`: `{task: "parse_meal" | "lab_report_text", text, lines?: [string], payload: string, message: string}`. `payload` is
  the JSON between `<data>` and `</data>`; `message` the whole user message for a provider that enforces the schema.
* `parse_meal_cases`: `{answer: ParseMealAnswer, output: object}`.
* `printed_date_cases`: `{text: string | null, clean: string | null, parse: [string | null, string | null]}`.
* `numbers_in_cases`: `{text: string, numbers: [number]}`, sorted.
* `lab_judge_cases`: `{answer: LabReportAnswer, output: object}`.
* `lab_text_cases`: `{answer: LabReportAnswer, text: string, output: object}`.
* `extract_json_cases`: `{text: string, output: object | null}`: `app/ai/client.py` `extract_json` on a model's text (null when
  it finds no JSON object). For the person's own AI key (design note 39 §6.5).
* `label_cases`: `{answer: LabelAnswer, output: object}`: `features.label_draft`.
* `plate_cases`: `{answer: PlateAnswer, output: object}`: the plate judge of `features.prepare_plate`, with the fixed search.

What a replayer must get right:

* Python's patterns are Unicode-aware: `\w`, `\b`, `\d` and `\s` match letters and digits of every script.
* Servings round half to even, as Python's `round()` does.
* No case has a date near today, so "in the future" never depends on the day of the replay.

## apple_health_vectors.json

Weights and blood pressure readings read from the Health app's `export.xml`, the file the iPhone makes under "Export All Health Data".

* Server: none for the file itself, because it is read on the device and the server only sees the rows the person keeps. The row rules (ranges,
  contexts, the watch rule) are the server's in `app/body.py`. The phone-shortcut route builds the same key texts in `app/push.py`, and
  `tests/test_push.py` checks them against these vectors.
* Browser twin: `app/static/js/engine/apple_health.js`.
* Made by `tests/js/gen_apple_health_vectors.mjs`, from hand-written `export.xml` pieces and hand-written answers. The script stops if the
  reader disagrees. Only each `source_key` is computed, from the hand-written `key_input` text.

Top-level keys:

* `about`: where the file comes from.
* `limits`: constants the reader must hold. The longest start tag it reads, the upload batch size, the pounds-to-kilograms factor, the plausible ranges and the three HealthKit type names.
* `chunk_sizes`: the sizes the text of each case is cut into, and `"whole"` for no cut.
* `cases`: the main cases, below.
* `default_since`: `{today: string, since: string}`, the start of the default review period for a given day.
* `default_since_errors`: values for `today` that must be refused.
* `filter_since`: `{name: string, since: string | null, expected: [string]}`, which days of a fixed list a start date keeps.
* `filter_since_errors`: start dates that must be refused.
* `batches`: `{count: int, size: int, sizes: [int]}`, how a list of `count` rows is split into upload batches.
* `batch_errors`: batch sizes that must be refused.
* `watch`: `[sourceName, bool]` pairs, whether a source name counts as a watch.
* `upload`: `{row, expected}`, a row before and after the source name is removed for the upload.
* `sha256`: `{name: string, text?: string, repeat?: {text, count}, digest: string}`, SHA-256 examples. A digest of 32 characters is the first 32 of the SHA-256, as in a `source_key`.

A case: `{name: string, xml: string | [string | {repeat: {text: string, count: int}}], chunks?: [string], options?: {today: string}, expected: {weights: [row], readings: [row], summary: object}}`.
A `repeat` piece stands for `text` written `count` times, so a long file need not be stored. A weight row is
`{date, time, kg, context, key_input, sourceName, source_key}`. A reading row has `systolic` and `diastolic` in place of `kg`.
`summary` is `{found, kept, skipped: {unknownUnit, halfPair, outOfRange, badEntity, tagTooLong, duplicate, unreadable}, firstDate, lastDate, sourceNames}`.

What a replayer must get right:

* The reader takes decoded text and must give the same rows wherever the text is cut. Replay each case at every size in `chunk_sizes`, and at the case's own `chunks` when it has them.
* `date` and `time` are the `startDate` as written. `2026-10-19 07:15:00 -0400` gives `2026-10-19` and `07:15`. Nothing is converted to UTC.
* `source_key` is the first 32 hex characters of the SHA-256 of the UTF-8 text `key_input`. For a weight that text is
  `type|startDate|value|sourceName`, with the value as written (pounds stay pounds). For a reading it is `BloodPressure|startDate|systolic/diastolic|sourceName`.
  The web import and a native client must build the same text, so that importing the same reading twice adds nothing.
* `kg` is the value in kilograms, or pounds times `kg_per_lb`, rounded half up to 0.01 (see "Rounding" below). A reading is two records
  with the same `startDate` and source. Half a pair is skipped and counted.
* `context` comes from the time of day. The edges are in `context_cases` of `body_vectors.json`, which the runner also replays against this reader.
* Rows come out sorted by date, time and source. Types other than weight and blood pressure are ignored without being read. The cases include heart rate, steps, glucose and insulin records, which the app never takes.
* `summary.skipped` counts what was left out and why. Those counts are part of the answer.
* A HealthKit client has no XML, so the chunk and entity cases do not apply to it. The row, key, rounding, range, pairing, context and watch cases do.

## barcode_vectors.json

Barcode numbers, the cleaning of text from outside, the scan for phosphate and potassium additives, and the barcode lookup the demo answers.

* Server: `app/gtin.py`, `app/textclean.py`, `app/additives.py`, `app/off.py` and the route in `app/barcode.py`.
* Browser twin: `app/static/js/engine/gtin.js`, `app/static/js/engine/textclean.js`, `app/static/js/engine/additives.js`,
  `app/static/js/engine/off.js` and the demo route `app/static/js/mock/barcode.js`.
* Made by `tests/data/gen_barcode_vectors.py`. It is seeded, has no clock, and runs on recorded Open Food Facts and USDA answers, so it needs no network.

Top-level keys:

* `about`: where the file comes from.
* `check_digit_cases`: `{body: string, digit: int}`.
* `gtin_cases`: `{code: string, format: string, normalize?: string, classify?: string, off_code?: string, usda_candidates?: [string], error?: {reason: string, message: string}}`.
  A case has either the four answers or an `error`. `format` is one of `unknown`, `upc_a`, `upc_e`, `ean_8` and `ean_13`.
* `textclean_cases`: `{value: string, max_len: int, keep_newlines: bool, result: string | null}`.
* `additive_cases`: `{tags: [string] | null, text: string | int | null, name: string | float | null, result: {flags, findings, kidney_notes, additives, notes}}`.
* `quality_cases`: `{codes: [string], items: [{code: string, message: string}]}`, Open Food Facts data-quality tags and the notes they give.
* `pack_cases`: `{text: any, pack: {amount: number, unit: "g" | "ml"} | null}`, a pack's printed size and what the pantry reads from it.
* `demo_products`: `{fixture: string, code: string, format: string, row: object, pack: object | null, result: object}`. `row` is the stored product. `result` is the server's whole answer to `POST /api/foods/barcode`, with the food id removed.
* `off_map_cases`: `{id: string, gtin14: string, json: string, trimmed: object, mapped: object, row: object}`. `json` is an Open Food Facts
  answer as text, as the iPhone app hands it to the page. `trimmed`, `mapped` and `row` are what `KH.off.trimProduct`, `mapProduct` and `row`
  must give, from the server's `app/off.py`.
* `warning_cases`: `{usda: string | null, result: string}`. `usda` says why USDA did not answer. `result` is the note shown on an Open Food Facts food.

What a replayer must get right:

* `max_len` counts Unicode code points. It is not UTF-16 units and not what a person sees as one character.
* Some `textclean_cases` values hold lone UTF-16 surrogates, written `\ud800` in the JSON. Python and JavaScript strings can hold them. A Swift `String` cannot, so a JSON decoder there
  will fail or replace them. Decide how your client reads these before you trust the cases.
* The text is cleaned before the additive scan: NFKC, invisible characters removed, spaces folded. This is a safety step. A zero-width
  character inside "phosphate" must not hide an additive, so a client must not skip the cleaning or run the scan on raw text.
* The scan compares case-folded text the way Python's `casefold` does. `ß` and the Greek final sigma are in the cases.
* `additive_cases` also pass `null` and values that are not text. The expected answer is still a full `result`.
* `flags`, `kidney_notes` and `notes` in a `result` are shown to people word for word.
* A `gtin_cases` answer is compared as a whole: the 14-digit form, the class, the Open Food Facts code and the USDA candidates in their order.

## batch_vectors.json

Cook a batch: a bowl's share of a pot by weight, what is left, and every batch route (design note 43).

* Server: `app/batches.py`.
* Browser twin: `app/static/js/engine/batch.js` and the demo routes `app/static/js/mock/batches.js`.
* Made by `tests/data/gen_batch_vectors.py`.

Top-level keys:

* `limits`: `max_batches`, `max_grams`, `min_grams`, `max_items` and `name_max`.
* `share_cases`: `{servings: number, grams: number, total_g: number, share: number}`.
* `left_cases`: `{left_g: number, grams: number, left: number}`.
* `script`: one request script (see "Request scripts" below), with the pantry's markers for foods. A log entry's `client_id` is
  `<id>`, because each side makes its own.

## prep_vectors.json

Meal prep: every prep route (design note 56).

* Server: `app/preps.py`.
* Browser twin: the demo routes `app/static/js/mock/preps.js`.
* Made by `tests/data/gen_prep_vectors.py`.

Top-level keys:

* `script`: one request script (see "Request scripts" below), with the pantry's markers for foods. `client_id` and `group_id` are
  `<id>`, because each side makes its own, and `made_at` is `<ts>`.

## cook_vectors.json

Cook together: every pot route (design note 57).

* Server: `app/cooks.py`.
* Browser twin: the demo routes `app/static/js/mock/cooks.js`.
* Made by `tests/data/gen_cook_vectors.py`.

Top-level keys:

* `script`: one request script (see "Request scripts" below), with the pantry's markers for foods. `client_id` and `group_id` are
  `<id>`, because each side makes its own, and `made_at` is `<ts>`.

## body_vectors.json

Weight and blood pressure: units, the weight-gain alarm, 7-day averages against a goal, the six-month change, red-flag readings, the API shape of a row, and every body route.

* Server: `app/body.py` and the weight and blood pressure models in `app/models.py`.
* Browser twin: `app/static/js/engine/body.js` and the demo routes `app/static/js/mock/body.js`.
* Made by `tests/data/gen_body_vectors.py`.

Top-level keys:

* `constants`: the tables a twin must hold. `kg_per_lb`, `weight_contexts`, `blood_pressure_contexts`, `sources`, `units`, `limits` (every range and maximum), `flag_systolic`, `flag_diastolic`, `href`, `link_text` and `red_flags`.
* `unit_cases`: `[{name: string, cases: [object]}]`, three groups: pounds to stored kilograms and back, kilograms rounded to two decimals, and the number and text shown for a stored weight.
* `alarm_cases`: `{name, weights, alarm: {amount_kg, over, days}, dry_weight_kg: number | null, unit: string, expected: object | null}`. `over` is `days` or `between_sessions`.
* `week_cases`: `{name, readings, day, goal, expected}`, the 7-day averages against the person's goal.
* `six_month_cases`: `{name, weights, expected: object | null}`.
* `flag_cases`: `{systolic: int, diastolic: int, flag: object | null}`.
* `row_cases`: `{kind: "weight" | "reading", row: object, api: object}`, a stored row and the shape the API gives it.
* `summary_cases`: `{name, weights, readings, day, units, alarm, goal, dry_weight_kg, expected}`, the answer of `GET /api/body/summary`.
* `context_cases`: `{kind: string, time: string | null, minutes: int | null, context: string}`, the context a clock time gets.
* `watch_cases`: `{name: string | null, watch: bool}`, whether a source name counts as a watch.
* `script`: one request script (see "Request scripts" below). A step with `quiet: true` is set-up: compare only whether it worked.

What a replayer must get right:

* Kilograms are stored rounded half up to 0.01. A weight shown in either unit is rounded half up to one decimal. Pounds are converted with the exact `kg_per_lb`, and the result is then rounded.
* The alarm and the goal are numbers the person's care team gave them. The app never suggests either. With none set, the summary has no verdict.
* A flagged reading and a weight over the alarm carry handbook text and a link to Get help now (`red_flags`, `flag`). Show that text and keep the `prominent` setting. Do not shorten or soften it.
* `context_cases` and `watch_cases` are also replayed against the Apple Health reader, so a reading gets the same context by every way in. `minutes: null` is a reading with no time, and the server gives it the context `other`. The Apple Health reader always has a time, so the runner skips those cases for it.

## care_vectors.json

The full Care team (design note 29): the switches, the roles over them, the suggestion limits and the check of a suggestion's note.

* Server: `app/sharing.py` and `app/care_suggestions.py`.
* Browser twin: the demo's `app/static/js/mock/care.js` (`KH.mock.care`).
* Made by `tests/data/gen_care_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `constants`: `switches`, `roles`, `presets` (`{role: {switch: bool}}`), `areas`, `suggest_days`, `max_open_per_share`, `max_per_day`,
  `max_note`, `max_items`, `banned_pattern` (the source of `messages.BANNED_PATTERN`) and `texts` (each fixed sentence, for a person
  named Ana).
* `role_cases`: `{switches: object, role: string}`, every mix of the five switches.
* `note_cases`: `{note: string | null, problem: string | null}`.
* `care_notes`: notes from the Care team (design note 37, `app/care_notes.py`): `constants` (`max_body`, `max_per_day`, `max_kept`,
  `max_page`, `max_days_back`, `dosing_pattern` and `texts`), `text_cases` (`{text, clean, problem}`) and `day_cases`
  (`{today, date, problem}`).

What a replayer must get right:

* A role is shown only when the four switches match its preset exactly; anything else is `custom`.
* A note about lows is refused before the word check; the word check runs on the folded text, so full-width letters count.

## ccda_labs_vectors.json

Lab results read from a C-CDA health summary, the XML file a patient portal gives.

* Server: none, because the XML never reaches the server. `tests/test_ccda_labs.py` checks every converted value against `app/units.py` and that every importable row is accepted by `POST /api/labs/import`.
* Browser twin: `app/static/js/engine/ccda_labs.js`. It reuses the test table, units and date rule of `app/static/js/engine/fhir_labs.js`.
* Made by `tests/js/gen_ccda_labs_vectors.mjs`, from hand-written documents and hand-written answers. The script stops if the reader disagrees.

Top-level keys:

* `about`: where the file comes from.
* `limits`: `max_files`, `max_file_bytes`, `max_elements`, `max_depth`, `max_records`, `max_collect`, `max_results` and `max_problems`.
* `oids`: the identifiers of the C-CDA templates the reader looks for.
* `cases`: `{name: string, files: files, options: {tzOffsetMinutes: int, today?: string, existing?: [{analyte, taken_on, value}]}, expected: {problem, counts, results, problems, summary}}`. `existing` lists results the person already has, which are marked and not counted again.

`files` is a list of `{name: string, text: string}`. An item may instead be `{name, repeat: {prefix, item, separator, count, suffix, dates_from?}}`, a recipe for a long text:
`prefix`, then `item` written `count` times with `separator` between, then `suffix`. A `{date}` in `item` becomes the nth day counting from `dates_from`. For a pick of many files,
`files` is one object instead, `{repeat_file: {name, text, count, dates_from?}}`. It stands for `count` files, where `{n}` in `name` becomes the index and `{date}` in `text` the nth day.

What a replayer must get right:

* The runner parses the XML with `tests/js/mini_xml.mjs`, which stands in for the browser's `DOMParser`. Another client needs its own parser. A file with a DOCTYPE or an entity declaration is refused before it is parsed.
* The reader never reads a clock. `today` is given, and a date more than a day after it is refused (a day of slack for time zones).
* A date with a time and a zone becomes the day in the device's own zone, so the cases pass `tzOffsetMinutes` (minutes east of UTC) to make the answer the same on every machine. A date with no time is used as written.
* Result rows come out newest first, with `value`, `unit`, `text` and `display`. `problems` and `summary` are sentences shown to people.

## device_map_vectors.json

How Withings and Whoop answers become readings, days and workouts. The iPhone app with no server reads them on the phone with
the same rules.

* Server: `app/devices/withings.py` (`readings_from_groups`) and `app/devices/whoop.py` (`build_days`, `build_workouts`).
* Browser twin: `app/static/js/engine/device_map.js` (used in device mode by `app/static/js/mock/devices.js`).
* Made by `tests/data/gen_device_map_vectors.py`.

Top-level keys:

* `withings_cases`: `{label, groups, zone, readings: [{kind, external_id, date, time, kg} | {kind, external_id, date, time, systolic,
  diastolic, pulse}], left_out: int}`.
* `whoop_day_cases`: `{label, cycles, recoveries, sleeps, days: [ActivityDay], left_out: int, user_id: string | null}`.
* `about`: where the file comes from.
* `whoop_workout_cases`: `{label, records, workouts: [Workout], left_out: int}`.

What a replayer must get right:

* A measure is `value × 10^unit` exactly; blood pressure and pulse round half up to whole numbers.
* Times are on the person's clock: Withings gives a zone name (the group's, else the account's, else UTC); Whoop gives an offset.
* kcal = kJ ÷ 4.184, half up. A Whoop day is the date 12 hours after its cycle starts. Values out of range are null.

## email_vectors.json

How the server checks an email address for password resets, and the fixed sentences the demo repeats (design note 34).

* Server: `app/mail.py` (`check_address`) and `app/auth/email_api.py`.
* Browser twin: the demo routes in `app/static/js/mock/auth.js` (`emailAddress`, `EMAIL_TEXTS`).
* Made by `tests/data/gen_email_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `address_cases`: `[{input, ok, value | detail}]`. `value` is the stored form (trimmed, lower case); `detail` is the sentence for
  a refused address.
* `texts`: `{forgot, confirm_invalid, address_help, address_long, admin_no_email, already}`, the sentences word for word.

What a replayer must get right:

* Only plain ASCII is accepted: no spaces, line breaks or letters with accents, at most 64 characters before the `@` and 320 in
  all.
* The answer to "Forgot your password?" is the same sentence for every user name.

## entry_version_vectors.json

The version of a logged entry, the `If-Match` rule, and the `PUT` and `DELETE` routes that use them to stop one device overwriting another's edit.

* Server: `app/log.py` (`entry_version`, `version_matches` and the routes of `/api/log/{id}`).
* Browser twin: the demo route `app/static/js/mock/log.js`.
* Made by `tests/data/gen_entry_version_vectors.py`.

Top-level keys:

* `fields`: the entry fields the version is made of, in order. The nutrient values follow them in registry order.
* `cases`: `{name: string, entry: object, version: string}`.
* `match_cases`: `{name: string, header: string | null, version: string, expected: bool}`, whether an `If-Match` header allows a change.
* `script`: one request script. A step may have `if_match`, the `If-Match` header to send.

What a replayer must get right:

* `version` is 16 hex digits: FNV-1a (64 bit) over a canonical text. A missing value is `~`. A number is `n<number>;`, written without a point when it is whole, so `1` and `1.0` give one version.
  Text is `s<length in UTF-8 bytes>:<text>`. `app/log.py` has the exact rule. The cases include accents and emoji, so count bytes, not characters.
* A version is a change token and is compared exactly.
* In `script`, `{{version:N}}` in `if_match` is the `version` of step N's answer, and `{{version:N.I}}` is the version of entry I in that answer's `entries`. Take them from your own answers, not from the file.
* The entries in the file hold only the fields that are the same on both sides: `id`, `date`, `meal`, `food_name`, `servings`, `grams`, `note`, `status`, `purpose`, `kidney_rating`, `version` and `nutrients`. A `412` answer carries the entry as it now is, in `current`.

## row_version_vectors.json

The version of a row of every kind the iPhone app syncs with its server: the person's own foods, saved meals, lab results,
symptoms, weights, blood pressure readings, and entries (design note 39 §8.3).

* Server: `app/row_versions.py` (`row_version`, `canonical_text`, `version_matches`).
* Browser twin: `app/static/js/engine/row_versions.js`.
* Made by `tests/data/gen_row_version_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `fields`: each kind's field list, in order, and `meal_item`, the fields of a saved meal's item.
* `kinds`: the kinds, in order.
* `cases`: `{kind: string, name: string, row: object, text: string | null, version: string}`. `text` is the canonical text (null for
  an entry, whose text is the one of `entry_version_vectors.json`).
* `match_cases`: `{name: string, header: string | null, version: string, expected: bool}`.
* `script`: `{name: string, kind: string, method: string, path: string, body?: object, if_match?: string, answer: object}`, one
  list of requests run in order on a fresh account with no sample data. `answer` is `{ok: true, body}` or `{ok: false, status,
  detail}`, and a `412` adds `current` and `current_has_client_id`. A row in an answer holds only the fields its version is made of
  (a saved meal's items as `food_name` and `servings`) and its `version`.

What a replayer must get right:

* In `script`, `{{id:N}}` in a path or body is the id of step N's answer, and `{{version:N}}` in `if_match` is the version of that
  answer. Take both from your own answers: the API leaves versions out, so work them out from the row.
* The pieces are those of `entry_version_vectors.json`. Also: `true` and `false` are the numbers 1 and 0, and a list is its length
  as a number followed by each element.
* Every kind but an entry starts its text with the kind's name as text.
* A food's flags are sorted first. A saved meal's items are `[food_name, servings]` each, in order: the food's id is left out, because it
  differs between servers. A food's 12 nutrient values follow its fields, in registry order.
* A missing `note` of a lab result, symptom, weight or reading is the empty text, and so is a missing symptom `label`.

## export_vectors.json

The export .zip that the iPhone app with no server (and "Keep my data in this browser") builds in the page: its CSV files and README must be the server's text for the same data.

* Server: `app/account.py` `build_export`, behind `GET /api/me/export.zip`.
* Browser twin: `M.exportZip` in `app/static/js/mock/export.js`, replayed by `node tests/js/export_vectors.mjs` (not `run_vectors.mjs`).
* Made by `tests/data/gen_export_vectors.py`. It fills one account on a fresh server through the ordinary routes, then downloads the zip.

Top-level keys:

* `names`: the files in the archive, in order.
* `doc`: the `export.json` document of that archive.
* `food_sources`: `{food id: [source, source_license]}` for each food an entry uses. `log.csv` reads these from the food row.
* `files`: the text of every CSV file and of `README.txt`, by name.
* `readme_brand`: `name` and `export_format`, the words the README is written with.
* `filename`: `{username, day, name}`, the archive's file name on that day.
* `filename_cases`: `{username, safe}`, how a username is made safe for the file name.

What a replayer must get right:

* Rebuild every file from `doc` and `food_sources` and compare the text byte for byte, line ends (`\r\n`) included.
* A cell's text depends on what the server held, which JSON loses: a float is written as Python writes it (`5.0`), a bool as `True` or `False`. The twin knows each column's kind.
* Text that starts with `=`, `+`, `-`, `@`, a tab or a line break (or their full-width forms) gets a `'` in front, so a spreadsheet does not run it.
* `doc.exported_at` and the Activity times change at every run. The pytest check compares only the other keys.

## fhir_labs_vectors.json

Lab results read from FHIR JSON files, the clinical records the iPhone Health app exports.

* Server: none, because the files are read on the device. `tests/test_fhir_labs.py` checks every code and unit against `app/units.py`.
* Browser twin: `app/static/js/engine/fhir_labs.js`.
* Made by `tests/js/gen_fhir_labs_vectors.mjs`, from hand-written resources and hand-written answers. All names and values are invented.

Top-level keys:

* `about`: where the file comes from.
* `limits`: `max_files`, `max_file_bytes`, `max_depth`, `max_nodes`, `max_bundle_entries`, `max_records`, `max_collect`, `max_results` and `max_problems`.
* `loinc`: `[{code, analyte, name, ucum, unit, url}]`, the table of LOINC codes the reader accepts and the app unit each one maps to.
* `unit_aliases`: an object from a lower-case unit spelling to the app's unit.
* `cases`: `{name: string, files: files, options: {tzOffsetMinutes: int, today?: string, existing?: [{analyte, taken_on, value}]}, expected: {problem, counts, results, problems, summary}}`. `files` is written as in `ccda_labs_vectors.json`.

What a replayer must get right:

* The `loinc` table and `unit_aliases` are exact. A record with two codes for different tests, or a unit that could mean two things, is refused and counted.
* Dates and `tzOffsetMinutes` work as in `ccda_labs_vectors.json`.
* Only a final observation with a tracked code and a single number becomes a row. Every other record is counted in `counts`, and those counts are part of the answer.
* Rows come out newest first. `problems` and `summary` are sentences shown to people.

## guidance_vectors.json

Meal guidance: room left in a meal, what fits now, swaps, the Treating a low options and card, day planning, day and period insights, what the app has learned, and the check that sends a message about a low away from the AI.

* Server: the pure engine in `app/guidance/` (`budget.py`, `fits.py`, `swaps.py`, `planner.py`, `insights.py`, `hypo.py`, `rules.py` and the rest).
* Browser twin: the nine files in `app/static/js/engine/guidance/`, loaded after `rules.js` in the order `GUIDANCE_PARTS` gives in `tests/js/run_vectors.mjs`.
* Made by `tests/data/gen_guidance_vectors.py`, from the fixture in `tests/guidance/fixtures.py` and real foods from `data/foods.json`. It has no clock and no randomness.

Top-level keys:

* `format`: the layout version of this file.
* `rules_version`: the version of the guidance rules.
* `rules_hash`: a hash of the rules. Both change whenever a rule or its text changes, so compare them with your own copy first.
* `about`: where the file comes from.
* `foods`: the food rows the cases use. Ids below 101 are the fixture foods, and ids from 101 are real foods. A row is `{id, name, category, serving_desc, serving_g, nutrients, flags, source, fdc_id, kidney_notes, hidden, role}`. A `null` nutrient is unknown.
* `cases`: `{id: string, input: object, call: object, output: object | null}`.

`input` is everything a request loads for one person: `date`, `food_set` (`fixture`, `real` or `all`, which foods the case may use), `profile`, `prefs`, `tunables`, `day`,
`history`, `history60`, `planned30`, `saved_meals` and `combos`. Entries carry their nutrients already multiplied by `servings`. `call.fn` names the function and the
other fields of `call` are its arguments: `meal_room`, `what_fits`, `find_swaps`, `hypo_options`, `plan_day`, `day_insights`, `period_insights`, `learned` or `prefilter`. `output` is the JSON the API sends for that function, before the API adds `ai` and `targets`.
The replayer in `tests/js/run_vectors.mjs` (`guidanceVectors`) and the docstring of `tests/data/gen_guidance_vectors.py` are the specification.

What a replayer must get right:

* **Treating a low is never blocked, delayed or sent to an AI.** The `hypo_options` and `prefilter` cases pin this. The prefilter cases say which typed texts get the Treating a low card instead of an AI call, and which do not (`output: null`).
  The classifier is built to show the card when in doubt. A client must replay all of them, show the card text unchanged, and give a low treatment no carbohydrate warning and no limit. Do not drop or soften any of these cases.
  The options still carry their potassium, phosphorus and sodium warnings, so a person can pick the lowest-potassium one.
* Every number in `output` is already rounded by the engine. Scores use JavaScript `Math.round` semantics to two decimals, milligrams are whole numbers, and grams have one decimal, half up.
  Floats are written in their shortest round-trip form.
* `day_left` in a `meal_room` answer is `null` where the limit is unlimited. Python's infinity has no JSON form.
* The text in `output` (cards, notes, tips, `explain` blocks) is shown to people and is compared word for word.
* The runner compares guidance answers keeping the sign of zero, because Python writes `-0.0` when a small negative number rounds to zero. No case has one today.

## glucose_vectors.json

The blood sugar log (design note 54): the bands, the contexts, the limits and every route.

* Server: `app/glucose.py` and the `GlucoseCreate` model in `app/models.py`.
* Browser twin: `app/static/js/engine/glucose.js` and the demo routes `app/static/js/mock/glucose.js`.
* Made by `tests/data/gen_glucose_vectors.py`.

Top-level keys:

* `bands`: `[mg_dl, band, words, mmol_l]` for values on and around every edge.
* `contexts`: `[[key, name]]`, when a reading was taken.
* `limits`: `min_mg_dl`, `max_mg_dl`, `max_note` and `max_per_day`.
* `script`: one request script.

What a replayer must get right:

* The demo starts with no diabetes type chosen, like a fresh server's admin, so the first list answers `show: false`.

## history_vectors.json

The health history (design note 64): one number a day for everything a person recorded, the same by month, and the
foods, meals, hours and workouts behind it (note 66).

* Server: `app/history.py`. Browser twin: the demo route `app/static/js/mock/history.js`.
* Made by `tests/data/gen_history_vectors.py`.
* The arithmetic on top of these numbers runs only in the browser. Its worked examples are in `tests/js/history_engine.test.mjs`.

Top-level keys:

* `activity`: the `days` and `workouts` a Whoop account left, the `body` readings of a Withings scale, and `logged`, when each food was
  logged. Put the first three in before the script, and the times before each `/api/history/habits` step.
* `foods`: the ids the server gave the script's foods, in order. A food in an answer is compared by its place here.
* `script`: requests run in order. `{{food:N}}` is the id of the N-th food the script made. Only `/api/history` steps have an `answer`.

What a replayer must get right:

* A day with nothing recorded is left out. It is never 0.
* A third number in a food point says how many of that day's foods do not list the nutrient. A day where none lists it is left out.
* A Whoop day that is not finished gives no calories burned, strain or workout minutes.

## peptide_vectors.json

The peptide log (design note 65).

* Server: `app/peptides.py`. Browser twin: `app/static/js/engine/peptides.js` and the demo routes `app/static/js/mock/peptides.js`.
* Made by `tests/data/gen_peptide_vectors.py`.

Top-level keys:

* `fixed`: the units, the places and the limits.
* `script`: requests run in order, each with the server's `answer`, without `created_at`.

## shopping_vectors.json

Stored shopping lists (design note 53 step 2): the aisle guess, joining two amounts, the order of rows, and every route.

* Server: `app/shopping_lists.py`.
* Browser twin: `app/static/js/engine/shopping.js` and the demo routes `app/static/js/mock/shopping_lists.js`.
* Made by `tests/data/gen_shopping_vectors.py`.

Top-level keys:

* `aisles`: `[name, aisle]`.
* `names`: `[name, cleaned, key]`.
* `merges`: `[old, new, joined]`.
* `sorts`: `{items, order}`, the ids in the order they are shown.
* `again`: `{rows, on_list, limit, expect}`, the Buy again list (design note 55 step 3).
* `tables`: the aisle order, the aisle words, the limits and the most Buy again shows.
* `script`: one request script. Times are `<ts>` and who added a row is `<who>`.

What a replayer must get right:

* The first `GET /api/shopping-lists` makes **My list**. The demo has no household, so sharing a list is a 409.

## prices_vectors.json

Food prices (design note 53 step 3): cleaning a name, a printed price in cents, an amount and its unit, a day, the price of 100 g
or one piece, the last price of each food, and every route.

* Server: `app/prices.py`.
* Browser twin: `app/static/js/engine/prices.js` and the demo routes `app/static/js/mock/prices.js`.
* Made by `tests/data/gen_prices_vectors.py`.

Top-level keys:

* `texts`: `[value, limit, cleaned]`.
* `cents`: `[price, cents]`.
* `amounts`: `[amount, unit, [amount, unit]]`. Pounds, ounces and kilograms become grams; litres become millilitres.
* `days`: `[value, today, day]`.
* `per_unit`: `[cents, amount, unit, answer]`.
* `latest`: `{rows, expect}`, the id of the last price of each food.
* `tables`: the limits and the oldest day.
* `script`: one request script.

## recipe_vectors.json

The recipe book (design note 53 step 8): timers found in steps, tags, scaling, the pantry check, and every route.

* Server: `app/recipes.py`.
* Browser twin: `app/static/js/engine/recipes.js` and the demo routes `app/static/js/mock/recipes.js`.
* Made by `tests/data/gen_recipe_vectors.py`.

Top-level keys:

* `timers`: `[step, timers]`.
* `tags`: `[tags, cleaned]`.
* `numbers`: `[text, number]`.
* `scaled`: `[grams, servings_made, servings, grams for those servings]`.
* `status`: `[need_g, have_g, present, status, to_buy_g]`.
* `recipes`: `[servings_made, steps, is_recipe]`.
* `limits`: the limits the twin must equal.
* `lines`: `[text, max, cleaned]`, a food's section or note tidied (design note 55 step 2).
* `notes`: `[text, cleaned]`, the person's own notes tidied.
* `line_lists`: `[lines, foods, cleaned]`, one section and note per food, padded or cut to the number of foods.
* `script`: one request script. `{{k}}` is the id step `k` answered on that side. Ids are `<id>`, times `<ts>`, the cooked day `<day>`.

What a replayer must get right:

* A step with `"check": false` only sets things up; its answer is not compared.

## import_vectors.json

The import of an `export.json` file ("Keep my data in this browser"): every refusal in its words, the dry run, adding to an account that has data, and what the account holds afterwards.

* Server: `app/data_import.py`, behind `POST /api/me/import`.
* Browser twin: the demo route `app/static/js/mock/import.js`.
* Made by `tests/data/gen_import_vectors.py`. It builds its own files, so the cases test the rules and not one side's idea of an export.

Top-level keys:

* `constants`: `rule` (the duplicate rule, a text shown to people), `not_imported`, `imported_settings`, `skipped_sections` and `max_depth`.
* `base`: a complete export file. Most steps are small edits of a copy of it.
* `script`: one request script. A step has `edits` or `body`, and its `answer` is `{status: int, body: object}`.

An edit is `{op: "set", path: [string | int], value}`, `{op: "delete", path}` or `{op: "replace", value}`. A path mixes object keys and list positions. `replace` swaps the whole file for `value`.
Apply the edits in order to a deep copy of `base`, and send the result as the request body.

What a replayer must get right:

* Answers to `GET` steps are compared without `id`, `food_id`, `created_at`, `updated_at`, `version`, `linked_at` and `client_id`, which differ between servers.
* The `detail` of a refusal is the sentence a person sees. It is compared word for word.
* What a browser cannot hold is left out of the file: a float written `2.0` against the integer `2`, numbers past 2^53 and `Infinity`. `run_vectors.mjs` checks `Infinity` and the depth limit by hand.

## kidney_function_vectors.json

Lab units and conversions, the three eGFR equations, the G and A categories, ages, and the kidney function card.

* Server: `app/units.py` and `app/kidney_function.py`.
* Browser twin: `app/static/js/engine/kidney_function.js`.
* Made by `tests/data/gen_kidney_function_vectors.py`.

Top-level keys:

* `about`: where the file comes from, and the one tolerance rule.
* `unit_table`: `{key, label, canonical_unit, units: {unit: {mul, div, add}}, plausible: [number], fresh_days: int, decimals: int, si_unit: string}`, one row per test.
* `unit_systems`: the two unit systems, `us` and `si`.
* `conversion_cases`: `{analyte: string, value: number | "Infinity", unit: string, expect: object}`. `expect` is the stored values and the echo shown before saving, or `{error: string}`.
* `egfr_cases`: `{equation: "cr" | "cys" | "cr_cys", creatinine?: number, cystatin_c?: number, age: int, sex: string, expect: {unrounded: number, rounded: int, category: string} | {error: string}}`.
* `category_cases`: `{egfr: number, category: string}`.
* `albuminuria_cases`: `{value: number, unit: string, category: string}`.
* `age_cases`: `{birth_month: string, today: string, last_day: bool, age: int}`.
* `assess_cases`: `{name: string, today: string, profile: object, labs: [object], expect: object}`, the whole card of `GET /api/labs/kidney-function`.
* `today`: the day the generator used as "today" for the cards. Each case that needs a day also carries its own.

What a replayer must get right:

* Everything is compared exactly except `egfr_cases[].expect.unrounded`, which is compared within 1e-9 relative. The rounded integer and the category are exact.
* A stored value is `value * mul / div + add`, and a step that is the identity is skipped. Do the steps in this order. The comparison is exact, so another order can change the last digits.
* JSON has no infinity, so `"Infinity"` as a `value` stands for it.
* `error` strings, the card's `message` and the echo are shown to people and compared word for word.
* Ages come from `birth_month` as `YYYY-MM`. `last_day` counts from the last day of that month instead of the first.

## lab_import_vectors.json

Lab results read from a CSV file ("Import from a spreadsheet").

* Server: none, because the file is read on the device. `tests/test_lab_import.py` checks every conversion against `app/units.py` and that the request body is accepted by `POST /api/labs/import`.
* Browser twin: `app/static/js/engine/lab_import.js`.
* Made by `tests/js/gen_lab_import_vectors.mjs`. It writes down what the reader does, so review the diff by hand after a change.

Top-level keys:

* `about`: where the file comes from.
* `limits`: `max_chars`, `max_rows` and `max_results`.
* `cases`: `{name: string, text: string, options: {today: string, dateOrder?: string, units?: {column: unit}, existing?: [{analyte, taken_on, value}]}, expected: object}`. `expected` is
  `{problem, delimiter, rows, dateColumn, slashDates, dateOrder, dateOrderDetected, columns, ignored, results}`. `text` is the whole file. `columns` says how each column was read and `ignored` lists the headers that are not lab tests.
* `request_cases`: `{name: string, results: [object], expected: {results: [{analyte, value, unit, taken_on}]}}`, the body of `POST /api/labs/import` for the rows the person kept.
* `batch_cases`: `{n: int, sizes: [int]}`: how `n` kept rows are split into requests of at most 1,000 (`POST /api/labs/import` takes
  1 to 1,000), in order.

What a replayer must get right:

* The unit comes from the column header, or from `options.units` (the unit the person chose for a column) when the header gives none. `needsUnit` marks a column that still has no unit.
* A date written with slashes is ambiguous. It follows `dateOrder`, which is detected when a day is above 12. `dateOrderDetected` and `slashDates` say what happened.
* A value such as `<0.5` is never guessed. It is listed as not imported, with a reason.
* `display` shows the converted value as the server will store it. The conversions follow `kidney_function_vectors.json`.
* `problem` and each row's `problem` are sentences shown to people.

## left_some_vectors.json

"Left some": taking what was not eaten off a logged food (design note 52).

* Server: `app/left.py` and the `/api/log/{id}/left` routes of `app/log.py`.
* Browser twin: `afterLeftover` and the same routes in `app/static/js/mock/log.js`.
* Made by `tests/data/gen_left_some_vectors.py`.

Top-level keys:

* `texts`: the refusal messages the twin must use.
* `cases`: one call of `left.after_leftover` and its answer, or `"error": true` when it refuses.
* `script`: requests run in order on a fresh server and a fresh demo. `{{version:N}}` in a header is the version of step N's
  answer; `{{food:N}}` in a body is the `food_id` of step N's answer.

What a replayer must get right:

* Entries are compared without `food_id`, `left_food_id` and the timestamps, which differ between the two sides.

## lists_recipes_vectors.json

Your own list app and recipe import (design note 30): reading a recipe page's schema.org `Recipe` data, the ingredient-line parser,
the food search words, amounts in servings, and the words each shopping list line is sent with.

* Server: `app/recipe_import/parse.py` and `app/list_sync/api.py` (`list_item`).
* Browser twin: `app/static/js/engine/recipe_import.js` (`KH.recipeImport`) and the demo's `app/static/js/mock/lists.js`
  (`KH.mock.lists.listItem`).
* Made by `tests/data/gen_lists_recipes_vectors.py`.

Top-level keys:

* `constants`: `max_lines`, `max_line_chars`, `max_steps` and `max_step_chars`.
* `cup_cases`: an amount in cups or spoons and a food, and the number of servings it makes.
* `cup_g`: the grams in one cup of a food, by its USDA number.
* `dry_cases`: a recipe line and a food, and whether the line means the dry food (`dry`) or a pickle (`pickle`).
* `text_cases`: `{value: any, text: string}`, a page value with its tags and entities removed.
* `recipe_cases`: `{doc: any, found: bool, recipe: {name, servings_made, steps, steps_cut, lines, lines_cut} | null}`.
* `yield_cases`: `{value: any, servings: number | null}`.
* `line_cases`: `{line: string, parsed: {text, amount, unit, food_text, note}}`.
* `link_cases`: `{url: string, plain: string}`, a page's link without its tracking parts.
* `paste_cases`: `{text: string, lines: [string], cut: bool}`.
* `term_cases`: `{food: string, terms: [string]}`, the searches to try, best first.
* `serving_cases`: `{amount, unit, serving_desc, serving_g, servings: number | null}`.
* `list_text_cases`: `{food_name, servings, serving_desc, name, amount, text}`.

What a replayer must get right:

* Digits are ASCII only (`[0-9]`), as in the server's patterns.
* `1,5` is 1.5 but `1,000` is 1000; a range keeps its first number; "a" or "an" counts as 1 only before a unit.
* Servings round half up to 0.01 (`floor(x * 100 + 0.5) / 100`) and are `null` outside 0.01 to 1000: never a guess, never 0.
* Numeric entities follow HTML 5 (`&#128;` is €, `&#0;` is U+FFFD). Named ones: the twin knows the HTML 4 names, `&apos;` and the
  capital forms, and the legacy names that work without a ";" (`recipe_page_vectors.json` lists them); the server knows every HTML 5
  name.

## menu_link_vectors.json

The "Add this day to my plan" links in the handbook: reading a link, matching its foods, building the log request, and writing a link.

* Server: none for reading. The links are written by `scripts/build_handbook.py` (`menu_plan_items`), and `tests/test_menu_plan.py` runs the reader over every link it makes.
* Browser twin: `app/static/js/engine/menu_link.js`.
* Written by hand and reviewed by hand. No generator.

Top-level keys:

* `about`: where the file comes from.
* `limits`: `max_items`, `max_link_chars` and `max_servings`.
* `meals`: the one-letter meal codes in a link and their names.
* `parse_cases`: `{name: string, hash?: string, hash_repeat?: {prefix, item, count, start, same?}, expected?: object, expected_ok?: bool, expected_count?: int}`.
* `resolve_cases`: `{name: string, foods: [object] | null, items: [object], expected: {rows, skipped}}`.
* `batch_cases`: `{name: string, rows: [object], date: string, expected: [object]}`.
* `encode_cases`: `{items: [object], expected: string}`.

A link looks like `#plan-menu?items=b173905x1,l170187x0.5`: a meal letter, a food number, `x`, and the servings. A `hash_repeat` stands for `prefix`, then `item` written `count` times
joined by commas, with `{n}` replaced by `start + i` (or left as it is when `same` is true). A case with `expected_ok` checks only that the link is accepted and has `expected_count` items.

What a replayer must get right:

* A `resolve_cases` lookup matches a food number to the first built-in food that is not hidden. Rows come back in meal order, and in link order inside a meal. An item with no match goes to `skipped` as `{text, reason}`, and the reason is shown to people. The expected rows carry the matched food's `id` as `food_id`.
* `batch_cases` build planned entries, one `client_id` each. The runner hands out `id-1`, `id-2` and so on. A row that brings its own `client_id` keeps it.
* The limits in `limits` are exact.

## meta_vectors.json

The answer of `GET /api/meta` on a server with nothing optional switched on.

* Server: `app/meta.py`, over `app/nutrient_core.py` and `app/api_version.py`.
* Browser twin: the demo route `app/static/js/mock/meta.js`.
* Made by `tests/data/gen_meta_vectors.py`, from a fresh server with every switch at its default.

Top-level keys:

* `about`: where the file comes from.
* `api_version`: the integer API version.
* `capability_keys`: the keys of `capabilities`, in the server's order.
* `capabilities`: `{key: bool}`. They are all `false`, because nothing optional is on.
* `nutrients`: `[{key, label, unit, role}]`, the nutrient registry in the server's order.
* `meals`: the meal names in order.

What a replayer must get right:

* Order is part of the answer for `capability_keys`, `nutrients` and `meals`.
* `app_version` is not in the file, because it changes with every release.
* A client can compare its own nutrient list with `nutrients`. A nutrient added on one side only fails the check.

## personal_target_vectors.json

The test vectors of design note 05 section 5.1: a person's details in, daily targets out.

* Server: `app/targets.py`, checked by `tests/test_targets.py`.
* Browser twin: none of its own. `tests/data/gen_targets_vectors.py` reads this file and turns its vectors into the cases TV01 to TV23 of `targets_vectors.json`, which the twin replays.
* Copied word for word from `docs/dev/research/05-personalized-targets.md`, with hand-checked answers. Not generated.

Top-level keys:

* `about`: where the file comes from.
* `today`: the day all the vectors treat as today.
* `vectors`: `{id: string, input: object, expect: object}`. `input` holds profile fields and, for some, lab values (`potassium`, `phosphate`, `albumin`, `bicarbonate`, `uacr`). `expect` has
  `targets`, `reference_weight_kg`, `weight_basis`, `age`, `nutrition_risk` and `rules`, or `error`, and sometimes `alerts`.

What a replayer must get right:

* In this file `rules` uses the note's rule ids (`P-2`). In `targets_vectors.json` the same rule is `P-2d` or `P-2n`.
* The values are the note's. If a vector is wrong, change the note first and then this file.

## pantry_vectors.json

The pantry: grams on hand, taking what a meal used out of stock, and every pantry route (design note 41).

* Server: `app/pantry.py`.
* Browser twin: `app/static/js/engine/pantry.js` and the demo routes `app/static/js/mock/pantry.js`.
* Made by `tests/data/gen_pantry_vectors.py`.

Top-level keys:

* `limits`: `max_items`, `max_grams`, `max_packs`, `max_use`, `name_max` and `places`.
* `on_hand_cases`: `{packs: int, pack_g: number | null, open_g: number | null, on_hand_g: number | null}`.
* `take_cases`: `{name, items: [{id, packs, pack_g, open_g, best_before}], grams: number, result: {changes, unknown, short_g}}`.
* `script`: one request script (see "Request scripts" below). A step with `food: k` makes the k-th food: compare only whether it
  worked. `"{{food:k}}"` in a body or path is that food's id, and a `food_id` or `missing` id in an answer is written back as the
  marker, because the server and the demo number foods differently.

## pairing_vectors.json

The link in the QR code that pairs the iPhone app with a new phone token (design note 15 §4.3), and how the app must read it. The app
takes a link only in the exact form the server makes, so a QR code made by someone else cannot slip past its checks.

* Server: `app/pairing.py` (`link` builds it, `parse` is the reference reading).
* Native client: `ios/KidneyHealthCore` (`Pairing.parse`; `swift test --package-path ios/KidneyHealthCore`). There is no browser twin.
* Made by `tests/data/gen_pairing_vectors.py`. It needs no server.

Top-level keys:

* `about`: where the file comes from.
* `constants`: `{scheme, start, version, fields, token_prefix}`. The link is `<scheme><start>` and then the fields, which are `v`, `server` and `token`.
* `link_cases`: `{server, token, link: string | null}`. The link the server puts in the QR code, or `null` when it makes none.
* `parse_cases`: `{link, server?, token?, refused?: true}`. What the app reads from a link, or `refused`.

What a replayer must get right:

* The scheme may be in any case. Everything after it is exact: `://pair?`, no `#` anywhere, and printable ASCII with no spaces.
* Each field comes once, in any order, and there is no other field. `+` is a space and `%XX` escapes are read before the checks.
* `server` is `https://`, a host of letters, digits, dots and hyphens, and an optional port from 1 to 65535. Nothing else.
* `token` is `khd_` and 43 base64url characters, with nothing around it.

## phone_reminder_vectors.json

How the iPhone app with no server plans its own reminders for the next days (design note 35 §7). Written by hand: each case is
checked against the server's rule for when a reminder is due.

* Server: `app/reminders.py` (`is_due`).
* Browser twin: `app/static/js/mock/phone_reminders.js` (the planner), checked by `tests/js/phone_reminders.mjs` and
  `tests/test_phone_reminders.py`.

Top-level keys:

* `_about`: where the file comes from.
* `days_ahead`: int, how many days are planned.
* `max_pending`: int, the most notifications planned at once.
* `cases`: `{name, now, eaten, reminders, expect}`. `now` is the phone's local time; day bit 0 is Monday.

## push_vectors.json

What the phone route `POST /push/v1/body` makes of each row, for the iOS app. One row the route refuses makes the whole request a `400`,
so the app checks every row the same way before it sends.

* Server: `app/push.py`, with the ranges of `app/models.py` and the rules of `app/body.py`.
* Native client: `ios/KidneyHealthCore` (`swift test --package-path ios/KidneyHealthCore`). There is no browser twin.
* Made by `tests/data/gen_push_vectors.py`. It needs no server and no clock.

Top-level keys:

* `about`: where the file comes from.
* `constants`: the route's path and limits (`max_rows`, `max_body_bytes`, `max_source_chars`, the per-day limits, the ranges) and the two type names of a key text.
* `clock_cases`: `{epoch: int, zone: string, at: string, date, time, stamp}`. The `at` text to send for an instant in a time zone, and what the route reads from it.
* `at_cases`: `{at: string, date?, time?, stamp?, refused?: true}`.
* `value_cases`: `{number: float, text: string | null}`. A weight held as a double and sent as a JSON number in its shortest form, and the text the route builds its key from. `null` means the route would refuse it as text.
* `source_cases`: `{source: string, kept: string | null}`.
* `weight_cases`: `{row: {at, value, unit, source}, planned?: {date, time, kg, context, key_text, key}, refused?: string}`.
* `reading_cases`: `{row: {at, systolic, diastolic, source}, planned?: {date, time, systolic, diastolic, context, key_text, key, watch}, refused?: string}`.

What a replayer must get right:

* `refused` is the field the route names (`at`, `value`, `source`, `systolic` or `diastolic`). The checks run in the route's order, so a row
  with two problems is refused for the first one.
* `at` keeps the wall clock as written in its zone. Nothing is converted to UTC. A time without a zone is refused.
* `key_text` is `HKQuantityTypeIdentifierBodyMass|stamp|value|source` or `BloodPressure|stamp|systolic/diastolic|source`, with the cleaned
  source. `key` is the first 32 hex characters of its SHA-256. It is the key the Health export import builds, so a reading sent from the
  phone is not added again by a later import.
* The source is cleaned by NFC, removing control and format characters, and folding spaces. A tab is a control character, so it is removed, not turned into a space.
* A reading from a watch is planned with `watch: true`: the route counts it and stores nothing.
* The rows are dated far in the past or far in the future, so the "not more than one day ahead" rule holds on any day the file is replayed.

## recipe_kitchen_vectors.json

What a recipe means by an ingredient line: the food in the shipped table (`data/recipe_foods.json`), what the line weighs, and whether the
person needs to look at it.

* Server: `app/recipe_import/kitchen.py`.
* Browser twin: `app/static/js/engine/recipe_kitchen.js` (`KH.recipeKitchen`), with the table in `app/static/js/engine/recipe_foods.js`.
* Made by `tests/data/gen_recipe_kitchen_vectors.py`.

Top-level keys:

* `plain_words`: `[string]`, sorted: the words around a food that do not change which food it is.
* `line_cases`: `{line: string, read: {fdc_id: number | null, sure: bool, grams: number | null, close: bool, leave_out: bool}}`.
* `recipe_cases`: `{lines: [string], read: [as in line_cases]}`: a whole recipe, where a line without an amount may be left out.
* `each_cases`: `{line: string, lines: [string]}`: a line with one amount for several foods, and the lines it becomes.
* `serving_cases`: `{line: string, food: {name, serving_desc, serving_g}, own: bool, servings: number | null}`.

## recipe_page_vectors.json

A recipe page read on the iPhone with no server (design note 30 §3). The app fetches the page with the server's checks and the page
reads its recipe with the twin of the server's parser.

* Server: `app/recipe_import/parse.py` (`ld_json_blocks`, `find_recipe`, `recipe_from_jsonld`, `text_of`), `app/recipe_import/fetch.py`
  and `app/egress.py` (`classify_address`).
* Browser twin: `app/static/js/engine/recipe_import.js` (`ldJsonBlocks`, `pageRecipe`) and `app/static/js/mock/lists.js` (the messages).
* Native client: `ios/KidneyHealthCore` (`RecipePage.swift`): the link rule, the addresses and the charset names.
* Made by `tests/data/gen_recipe_page_vectors.py`. Every case gives the same answer on Python 3.12 to 3.15.

Top-level keys:

* `about`: where the file comes from.
* `constants`: the fetch limits, the page block limits, the server's messages, `no_recipe`, `no_lines` and the `user_agent`.
* `entities`: `{name: text}`, every named entity the twin decodes, with the server's value.
* `entity_cases`: `{value: string, text: string}`, `text_of("x " + value + " y")`.
* `page_cases`: `{name, html | build, blocks: [any], recipe: {name, servings_made, steps, steps_cut, lines, lines_cut} | null}`.
  `build` is `[[text, times]]`, joined, for a large page. In `blocks`, a text over 1000 characters is `{long_text: its length}`.
* `address_cases`: `{address: string, class: "global" | "private" | "denied"}`. Only `global` may be opened.
* `link_cases`: `{url: string, server: "ok" | code, phone: "ok" | code}`. The phone opens a link only when the server would too.
* `charset_cases`: `{content_type: string, head: string, names: [string]}`, the names the server tries, in order.

What a replayer must get right:

* The blocks come from Python's `html.parser`: a `<script>` is raw text up to `</script` followed by a space, `/` or `>`, in any case;
  `title`, `textarea`, `style` and `plaintext` hold text, not tags; a comment, a declaration or an unfinished tag hides what is in it.
* Lengths are counted in code points, not UTF-16 units, so an emoji counts once.
* `NaN` and `Infinity` are JSON to Python; the twin reads them as `null`.
* An IPv6 address that carries an IPv4 address (mapped, 6to4, Teredo, NAT64, IPv4-compatible) is judged by that IPv4 address.

## rules_vectors.json

The food rules: warnings, the red, yellow or green rating, and the rounding of nutrient values, for every built-in food and for the edges of every threshold.

* Server: `app/rules_kidney.py` (`food_warnings`, `kidney_rating`), `app/nutrient_core.py` (`round_value`, `NUTRIENT_KEYS`) and `app/nutrients.py` (`round_nutrients`).
* Browser twin: `app/static/js/engine/rules.js`.
* Made by `tests/data/gen_rules_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `foods_version`: the version of `data/foods.json` the foods came from. It changes with the food list.
* `servings`: the three amounts each food is tried at.
* `nutrient_keys`: the nutrient keys in the order of every `rounded` list.
* `foods`: `{i: int, fdc_id: int, name: string, nutrients: {key: number | null}, flags: [string], kidney_notes: string | null}`, every built-in food. `kidney_notes` is kept only when the food has the `avoid_ckd` flag.
* `food_cases`: `{food: int, servings: number, scope: string, warnings: [warning], kidney_rating: string, rounded: [number | null]}`. `food` is the `i` of a row in `foods`.
* `boundary_cases`: `{nutrients: object, flags: [string], kidney_notes: string | null, scope: string, warnings: [warning], kidney_rating: string}`, edge values around every threshold, every flag that changes a rule, unknown values and a seeded random sample.
* `edition_cases`: `{nutrients: object, flags: [string], kidney_notes: string | null, scope: string, kidney: boolean, warnings: [warning], kidney_rating: string}`, every boundary case with the kidney rules on and off (design note 46). With them off there are no potassium, phosphorus, protein or "avoid" warnings.
* `round_cases`: `{key: string, value: number, expected: number}`.

A warning is `{nutrient: string, level: string, value: number | null, flag: string | null, message: string}`.

What a replayer must get right:

* For a `food_cases` row, multiply each nutrient by `servings` as a floating-point number (an unknown stays `null`) and do not round before the rules run. Then call the rules with `scope`, and round with `round_value` to get `rounded`.
* `scope` is `per serving`, `in this entry` or `in this meal`. It changes the wording of `message`.
* Rounding is half up on the decimal text, and everything here is compared exactly. See "Rounding" below.
* **A food that treats a low gets no carbohydrate warning.** The cases with the `hypo_treatment` flag expect none, at every amount. Its potassium, phosphorus and sodium warnings stay, so a person can still pick the lowest-potassium option. Do not drop or soften these cases.
* `message` is shown to people and is compared word for word.

## search_rank_vectors.json

How food search orders what it finds. A name whose part before the first comma is what was typed comes first ("Egg, scrambled"
for "egg"), and a plural also finds its singular ("eggs" finds "Egg, scrambled").

* Server: `app/foods.py` (`search_rank`, `search_forms` and `search_terms`, used by `search_foods`).
* Browser twin: `app/static/js/mock/foods.js` (`searchRank`, `searchForms`, `searchTerms`), used by the demo, the iPhone app and `js/offline.js`.
* Made by `tests/data/gen_search_rank_vectors.py`.

Top-level keys:

* `_about`: where the file comes from.
* `rank_cases`: `{name, brand: string | null, query, words: [string], rank: int}`. 0 is first.
* `form_cases`: `{word, forms: [string]}`: the spellings a search word matches.
* `term_cases`: `{q, query, words: [string]}`: what a typed search becomes. An amount (`2`, `1.5`, `1/2`) is left out when other
  words remain.
* `order_cases`: `{q, names: [string]}`: the first 8 built-in foods (`data/foods.json`) for what was typed, for a person with no log.
  Foods are sorted by name (lower case) and then by rank, keeping that order within a rank.

## settings_vectors.json

The settings registry, how a value is checked, and which level wins when the environment, the admin and the person all set one.

* Server: `app/settings_registry.py` and `app/settings_store.py`.
* Browser twin: `app/static/js/engine/settings.js`.
* Made by `tests/data/gen_settings_vectors.py`.

Top-level keys:

* `about`: where the file comes from.
* `registry`: one row per setting: `{key, scope, default, env, label, help, type, min?, max?, options?, minLength?, maxLength?, pattern?}`. `scope` is `instance`, `user` or `user_default`.
  `type` is `bool`, `int`, `choice`, `object` or `str`. `env` is the environment variable that locks the setting, or `null`.
* `validation_cases`: `{key: string, input: any, value?: any, error?: string}`. A case has `value` when the input is accepted and `error` when it is refused.
* `precedence_cases`: `{name: string, env: object, instance: object, user: object, user_view: object, admin_view: object}`, a set of stored values and what each view shows for them.

What a replayer must get right:

* The registry keys come in the same order as the server's.
* `error` is the wording of the server's validator. A client that does not use that validator only needs to refuse the same inputs.
* In `precedence_cases`, `env` holds raw environment variable values as text, such as `"false"` and `"  Locked name "`. A blank value is not a lock, and a stored value that is not valid falls through to the next level.
* Each view entry has a `source`: `default`, `env`, `instance` or `user`.
* `label` and `help` are shown to people.

## symptoms_vectors.json

The symptoms log: the list of symptoms, severities, the handbook red flags, the API shape of a row, the Trends grouping, and every symptoms route.

* Server: `app/symptoms.py` and the `SymptomCreate` model in `app/models.py`.
* Browser twin: `app/static/js/engine/symptoms.js` and the demo routes `app/static/js/mock/symptoms.js`.
* Made by `tests/data/gen_symptoms_vectors.py`. Its `summarise_cases` are written by hand in the script, because only the browser draws Trends.

Top-level keys:

* `symptoms`: `[[key, name]]`, the fixed list.
* `severity_labels`: `{"1": string, "2": string, "3": string}`.
* `level_labels`: `{kind: {"1": string, ...}}`, the Journal's words for mood, energy and sleep (a note has "").
* `journal_kinds`: the keys that are Journal entries, not symptoms.
* `limits`: `max_label`, `max_note` and `max_per_day`.
* `href`: the path of the Get help now page.
* `link_text`: the words of the link to it.
* `red_flags`: `{symptom: {level: string, text: string}}`, the handbook's words for symptoms that call for action.
* `row_cases`: `{row: object, symptom: object}`, a stored row and the shape the API gives it.
* `script`: one request script.
* `summarise_cases`: `{name: string, symptoms: [object], groups: [object]}`, the Trends grouping: highest severity per day, most days first, then by name.

What a replayer must get right:

* A symptom with a red flag carries its handbook text and a link to Get help now. Show it. Do not drop, shorten or soften it. A flag can be `prominent`, and that is kept too.
* The request script rules below apply: `{{today:N}}`, `<ts>` and the order of steps. The "not in the future" rule is checked against today's date.
* A symptom of another person is invisible and a 404. The runner checks that after the script.
* `name`, `severity_label` and every refusal's `detail` are shown to people.

## targets_vectors.json

Daily targets for a person from their profile and lab results, with every note word for word, the refusals, the alerts, and the two formulas under them.

* Server: `app/targets.py`, with the data in `app/target_rules.py`.
* Browser twin: `app/static/js/engine/targets.js`. It needs `rules.js` and `kidney_function.js` loaded first.
* Made by `tests/data/gen_targets_vectors.py`. The cases TV01 to TV23 come from `personal_target_vectors.json`.

Top-level keys:

* `about`: where the file comes from, and the one tolerance rule.
* `tables`: named tables the twin must hold word for word: the rule catalogue, notes, refusals and the number tables.
* `reference_weight_cases`: `{weight_kg: number, height_cm: number | null, expect: {weight_kg, basis}}`.
* `eer_cases`: `{sex: string, activity: string, age: int, height_cm: number, weight_kg: number, kcal: number}`, the energy equation.
* `cases`: `{id: string, today: string, profile: object, labs: [object], settings: object, expect: object}`. `expect` is `{targets, notes, rules, derived, missing_inputs, alerts}`, or `{error: {code, message}}` for a refusal, or `{invalid: string}` for input the rules cannot use.
* `wrapper_cases`: `{args: [weight_kg, stage, dialysis, diabetes, height_cm], expect: object}`, the older `suggest_targets` call.

A lab row looks like a stored row: `{id, analyte, value, entered_value, entered_unit, taken_on}`, with `value` in the canonical unit.

What a replayer must get right:

* `notes` and every message are compared byte for byte. They cite their sources and contain typographic characters.
* `eer_cases[].kcal` is compared within 1e-9 relative. Everything else is exact.
* A case's `settings` holds the three settings the rules read: `default_activity`, `fresh_days` and `lab_rules_enabled`.
* `rules` lists catalogue keys. The API sends `{id, ...}` with the id `P-2` for the keys `P-2d` and `P-2n`.
* `alerts` are urgent and emergency messages about a lab result. A client must show them.
* The three refusals (pregnancy, under 18, an early transplant) mean the app gives no suggestion and the person enters targets by hand. A client must not suggest numbers in those cases.
* `today` is always given. Never read a clock.

## usda_vectors.json

The mapping of USDA FoodData Central answers, which the iPhone app does in the page (design note 38, step 2).

* Server: `app/foods.py` (`map_usda_record`, `usda_search_item`, `usda_provenance`).
* Browser twin: `app/static/js/engine/usda.js` (`KH.usda.mapRecord`, `row`, `searchItem`).
* Made by `tests/data/gen_usda_vectors.py`. It is seeded and runs on recorded USDA answers, so it needs no network.

Top-level keys:

* `about`: where the file comes from.
* `map_cases`: one USDA record as JSON text, with the mapped fields and the row an import stores, or an `error` the twin must throw too.
* `search_item_cases`: one search hit as JSON text, with the item `GET /api/foods/usda/search` answers.

What a replayer must get right:

* Each input is JSON text. JavaScript reads `208.0` as `208`, so no case writes a whole number as a float where the server turns it into text.

## webauthn_w3c_vectors.json

The test vectors of the W3C Web Authentication Level 3 specification (§16), copied as published: a registration and a sign-in for each
kind of key a passkey can use. They check the passkey checks in `app/auth/webauthn.py` (design note 18). There is no browser twin and no
generator: the file is the spec's own data, read by `tests/test_webauthn.py`.

Top-level keys:

* `source`: where the values come from and when they were read.
* `rp_id`: the server's name in every vector, `example.org`.
* `origin`: the web address in every vector, `https://example.org`.
* `vectors`: by name, `{expect, user_verified: {registration, authentication}, registration: {challenge, clientDataJSON,
  attestationObject, credential_id}, authentication: {challenge, clientDataJSON, authenticatorData, signature}}`, every value hex.
* `note`: why `user_verified` is there.

What a replayer must get right:

* The spec sets the authenticator flags of these vectors at random. With user verification not required, every vector whose `expect`
  is `accepted` registers and signs in, and the two `refused` ones (cross-origin, top origin) are refused. With it required, as the
  server always does, a step whose `user_verified` is false is refused.
* The stored signature counter is 0 for every sign-in.

## Replaying in another language

The recipe is the same for every file.

1. Load the file as JSON. Read numbers as doubles.
2. For each case, call your function with the case's input and compare the result with the expected answer. The section for each file names which fields those are.
3. Collect every mismatch and fail if there is one. `tests/js/run_vectors.mjs` is the reference replayer, and it is written to be read. Each `...Vectors` function in it shows what to pass for its file.

Comparison rules that hold across files:

* **Deep equality.** The same keys with the same values. Object key order does not matter. List order does. A key set to `null` and a missing key are different answers.
* **Numbers are compared by value.** Python writes `3.0` where JavaScript has `3`. A decoder that keeps integers and floats apart must not call these different. The only tolerances are
  `egfr_cases[].expect.unrounded` in the kidney function file and `eer_cases[].kcal` in the targets file: within 1e-9 relative, meaning `|got - want| <= 1e-9 * max(1, |want|)`. Everything else is exact.
* **Text is compared code point by code point.** Do not normalise it. In Swift, `==` on strings treats some different spellings of one letter as equal, so compare `unicodeScalars` or the UTF-8 bytes.
* **Rounding** is half up on the number's shortest decimal text, not on its binary value. `26.95` rounds to `27.0`, not `26.9`. This is the server's `_half_up` in `app/nutrient_core.py`, and
  the twins use `KH.rules.halfUp`. A plain `round` on a double gets some of these wrong. The vectors are full of these edge values on purpose.
* **Dates and time zones.** The cases do not depend on the real date. `today` comes with the case, or as `{{today:N}}` in a request script. A date from the Health app is the wall-clock date as written. A date in a lab record with a time and a zone is moved to the device's zone, and the cases pass `tzOffsetMinutes` so that the answer does not depend on the machine.
* **Versions and hashes** change when rules change: `rules_version` and `rules_hash` in the guidance file, `foods_version` in the rules file, `api_version` in the meta file, and the entry `version`. A client that keeps its own copy of one needs a test that fails when the copy is old.
* **Text shown to people** (warnings, notes, refusals, red flags, cards) comes from the server's code and the handbook, and the clinical numbers in it cite their sources. A client shows it word for word and does not reword it.

### Request scripts

The body, symptoms, entry version and import files each hold a `script`: a list of steps run in order against a fresh account, so later steps depend on earlier ones (ids start at 1).
A step is `{name: string, method: string, path: string, body?: any, answer: object}`.

* Send the request and compare with `answer`. An answer is `{ok: true, body}` or `{ok: false, status: int, detail: string}`, with extra fields where the server sends them. The import file uses `{status, body}`.
* `{{today:N}}` in a path or a body is the date N days from today. N is negative for earlier days. Turn a date in the answer back into its marker before comparing, so the vectors hold for any day.
* A `created_at` or `updated_at` in the answer is written `<ts>`. Compare only that the field is there.
* Details that belong to one file are in its section above.

### Safety

Some vectors carry the app's health-data rules. Treating a low (hypoglycaemia) is never blocked, delayed or sent to an AI, and gets no carbohydrate warning (`guidance_vectors.json`, `rules_vectors.json`).
Red flags and alerts are shown (`body_vectors.json`, `symptoms_vectors.json`, `targets_vectors.json`). An additive cannot hide behind an invisible character (`barcode_vectors.json`).
A client must not drop, shorten or soften these cases to make a replay pass. If one fails, the client is wrong.

### For an iOS client

The first two files to replay are `body_vectors.json` and `apple_health_vectors.json` (design note 14, change 6 in `docs/dev/research/14-reuse-map.md`).
They pin the kilogram rounding, the ranges, the contexts, the pairing of the two blood pressure numbers and the `source_key`. The `source_key` must match the one the web import builds, or the same reading will be added twice.
`push_vectors.json` adds what the phone route makes of each row. The Swift package `ios/KidneyHealthCore` replays all three
(`swift test --package-path ios/KidneyHealthCore`), and CI runs it on Linux.
