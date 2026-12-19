# Receipts, prices and recipe photos (design note 53 steps 3 and 4, §10 recipe photo)

Status: in progress. Branch claude/receipts (kidney-health). Owner asked 2026-12-19 21:55Z: receipts first, then recipe photos;
both apps.

## Plan
1. Schema 59 `food_prices` (per person): food_id (nullable), name, price_cents, amount+unit, store, bought_on, source.
2. `app/prices.py`: GET /api/prices, GET /api/prices/latest, POST /api/prices (batch), DELETE /api/prices/{id}. Pure rules
   twin js/engine/prices.js + tests/data/prices_vectors.json; demo mock js/mock/prices.js.
3. AI (local only, like the pantry photo): POST /api/vision/receipt (photo), POST /api/ai/read-receipt-text (PDF page or pasted
   text; a price not written in the text is dropped). Judge in app/ai/receipt.py. Status features receipt_photo, receipt_text.
4. UI: Pantry page "Add a receipt" -> sheet (photo, PDF, paste) -> lines to tick -> walk into pantry with price, or save prices
   only. Pantry rows show the last price.
5. Recipe photo: vision task that copies a recipe as text, fed to the existing text import.
6. Docs, handbook, CHANGELOG, ARCHITECTURE; port to Feed Me; release.

## Done
* Step 1-2: schema 59, app/prices.py, engine/prices.js + mock/prices.js, prices_vectors (gen + run_vectors + README),
  export food_prices (server, demo, import skips), tests/test_prices.py, isolation matrix. Verified: run_vectors, test_prices,
  test_isolation_v03, test_export_delete, test_demo_local_*.

## Step 3 done: the screens (2026-12-19 22:20Z)
- js/views/receipt.js (#sheet-receipt): Photo / PDF / Text, the lines to check, Save prices, "Then add them to the pantry"
  (KH.views.pantry.receipt walk). Pantry page: Add a receipt button, last price per card (GET /api/prices/latest).
- mock/ai.js: features.receipt_photo/receipt_text and the two gateway proxies for the iPhone app.
- Checked in the demo with a stubbed KH.ai.status/withConsent (/tmp/pw/receipt.cjs): phone and iPad, no console errors.
- tests/test_receipts_ui.py; docs: ARCHITECTURE "Prices and receipts", handbook planning-and-menus, CHANGELOG, note 53 status.
- Next: open the PR, merge when green, TestFlight + digest, port to Feed Me. Then the "This device" AI choice, recipe from a photo.
