Status: complete

# Photos of pantry items

* Built in both apps, Kidney Health first. The design and its rules are in `docs/dev/research/63-pantry-photos.md`.
* Server: `app/pantry_photos.py`, `app/off.py` (`fetch_photo`), schema step 69. Page: `app/static/js/views/pics.js`. Demo and iPhone twin:
  `app/static/js/mock/pantry.js`.
* Checks: `pytest tests/test_pantry_photos.py`, `node tests/js/run_vectors.mjs`, and by eye in Chromium at 390 and 1024 px, light and dark, on
  the demo (`scripts/build_preview.py --pages /tmp/demoK`).
* Page tests that load one view alone use `tests/js/no_photos.mjs`.
