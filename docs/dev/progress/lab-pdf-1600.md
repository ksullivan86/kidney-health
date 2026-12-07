Status: complete

# lab-pdf-1600: draw a PDF page once at 1600 px

Done:
* `app/static/js/engine/pdf_pages.js`: `LIMITS.MAX_EDGE` 2048 → 1600 (= `PHOTO_EDGE` in `js/views/ai.js`). `prepareJpeg` never enlarges
  (`Math.min(1, ...)`), so a page drawn at 1600 px is only re-encoded. Final sizes are unchanged (Letter 1236 × 1600 before and after;
  pages under 1600 px unchanged). MAX_AREA, MIN_EDGE, MAX_SCALE, JPEG_QUALITY 0.9, page/byte limits and the local-only route untouched.
* Why 2048 was there: only the server's `app/imagecheck.py` limit (note 13 D5), no readability reason; the drawn page has no other
  consumer (lab_photo.js passes every render() to prepareJpeg; the text path uses text(), not render()).
* Tests: `tests/test_pdf_pages.py` (new sizes, new test that MAX_EDGE equals PHOTO_EDGE), `tests/js/pdf_pages_page.mjs` grid at 1600,
  `tools/e2e/lab_pdf.py` checks the pictures are exactly 1236 × 1600.
* Docs: ARCHITECTURE "PDFs" bullet, note 13 (§4.2, §5, §6 follow-up row), ROADMAP follow-up struck. No CHANGELOG line: nothing a person sees.

Checks:
* `python -m pytest -q -p no:cacheprovider tests/test_pdf_pages.py tests/test_lab_photo_ui.py` passed.
* `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python tools/e2e/lab_pdf.py --port 8189 --ai-port 8190 --out <dir>`: 102 passed, 0 failed
  (needed `pip install playwright` in the venv).
