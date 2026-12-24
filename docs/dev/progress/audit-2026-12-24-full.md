Status: complete

# Full audit of 2026-12-24 (both apps)

Asked by the owner after the roadmap work: "after you have all the road map done you need to do another full audit".

## How it was checked

* In each app, every page was opened at 360, 820 and 1280 px, in light and dark, and every button that does not delete was pressed.
  Looked for page errors, failed requests, sideways scrolling, "null" or "undefined" on the screen, and buttons with no name.
* The same pages with the connection cut, at 320 to 820 px.
* The scripted walks in `tools/e2e`. Many had not kept up with the new layout: they expected the app to open on Today. `khserver.py`
  now starts them there, and the ones below were brought up to date.
* The server code added since the security audit was read for who may see what: meal prep, cook together and the household menu.

* Every `/api` route got 12 broken requests, with a household, a prep and a pot in place: 4,176 requests in each app.

## Found and fixed

| What | Where | Kidney Health | Feed Me |
| --- | --- | --- | --- |
| With no connection, the header was wider than a 360 to 390 px phone. Settings and the edge of every sheet were cut off. | `css/base.css` | fixed | fixed |
| Profile did not offer to review targets after a new lab result while it held unsaved changes. | `js/views/profile.js` | fixed | fixed |
| The AI quality card showed the word "null" while AI was off. `tests/test_no_null_text.py` missed it and now looks at more calls. | `js/views/ai_quality.js` | fixed | fixed |

## Read and found sound

`app/preps.py`, `app/cooks.py`, `app/menu.py`: each route needs a signed-in person, each row is limited to them or their household,
and another person's row is 404. The menu holds no nutrition or notes.

No broken request caused a server error in either app. The only failed requests on the pages were for recipes that do not exist.

## Not checked

* A real iPhone, iPad, camera, Bluetooth scale or label printer. Live AI answers, live USDA search and the lab itself.
* `tools/e2e/journey.py` (Learn, second person, export) and `ask.py`, `prefs.py`, `recipes_ai.py`, `route_choice.py`, `fallback.py` and
  `device_mode.py` still expect older screens. Each stops at a renamed or moved control. The same features passed in `python -m pytest`.
