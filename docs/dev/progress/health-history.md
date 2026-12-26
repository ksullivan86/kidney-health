Status: in progress
# Health history and peptides

Asked by Sully 2026-12-26: detailed analytics over everything recorded, and tracking for peptides, in both apps.

Done:
* `GET /api/history` (`app/history.py`), its demo twin (`js/mock/history.js`), the arithmetic (`js/engine/history.js`) and the page
  (`js/views/history.js`, `css/history.css`). Walked in a real browser with 400 days of made-up data at phone, iPad and desktop size.

Next:
1. Tests: vectors, worked examples for the arithmetic, server tests, page tests. Gateway route, help, docs, handbook.
2. Peptides (schema step 71, design note 65). They are a record only: see `docs/dev/two-apps.md`.
3. Feed Me takes both by merging upstream.
