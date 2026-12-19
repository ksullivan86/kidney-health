Status: complete

# Scanner and New food (2026-12-19)

Done, checked with `python -m pytest tests/test_scan_qr_new_food.py tests/test_kitchen_scale_ui.py tests/test_ios_app.py
tests/test_ios_native_fixes.py tests/test_device_ui.py tests/test_scan_late_reply.py tests/test_food_entry_lifecycle.py
tests/test_preview_build.py tests/test_vision_api.py` and `node tests/js/run_vectors.mjs`:

* `KH.gtin.fromScan` takes the product number out of a GS1 Digital Link or element string. The link is never opened.
* The web camera and the iPhone scanner read QR and Data Matrix codes.
* The camera view has an X, a frame, a moving line and a line of help. The iPhone scanner has a Close button and a frame.
* A code read by the iPhone scanner is looked up at once and the sheet says so.
* "Quick add" is "New food". It has "Use the kitchen scale" under Servings (`js/views/scale.js` `bind`).

Next: port to Feed Me.
