# New food from its pack (design note 45)

Status: complete

## Done

* Server: `POST /api/vision/label?side=front` (`app/vision.py`), `features.front_draft` and `prepare_read_front`,
  `schemas.read_front_schema` and `FrontAnswer`, `TASK_LINES["read_front"]`. `PROMPT_VERSION` is `2026-12-15.1`;
  `own_key_prompts.json`, `aijudge.js`, the device vectors and the prompt pin were regenerated. OpenAPI regenerated.
* Page: Quick add as three steps (`js/scan.js`, `index.html`, `css/device.css`), opened by `openQuick({ guide: true })`
  (`js/views/add.js`) from a barcode not found, a search with no match, and the Pantry's Scan to add (`onSaved`).
  "Save, do not log" posts the food alone.
* A search hides "What fits now" and the saved meals, so the results sit under the search box.
* iPhone app: the gateway route list allows `side`; the front photo is never sent to the person's own key or Apple's model.

## Checked

* `tests/test_vision_api.py` (front answers, unit conversion, refusals), `tests/test_new_food_ui.py`, the AI, phone, gateway,
  UI, openapi and handbook suites, `node tests/js/run_vectors.mjs`.
* Chromium at 390 px, dark: the three steps in the demo, the Pantry path with an unknown barcode, and the AI buttons with
  the two routes answered by the test.

## Not done

* A live run of the new prompt with `scripts/ai_eval.py`. No vision model is reachable from the build environment.
* `tools/e2e/device.py` was updated for the new button but not run.
* A pack size on the food itself. It lives on the pantry item.
