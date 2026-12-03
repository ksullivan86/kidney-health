Status: complete

# text-fixes: plain words on the iPhone app's new screens (after 0.26.0)

## Done (all verified)
1. Care team token place: sharing.js and mock/server_care.js now say Settings → Account → Your data → Phone shortcuts and the
   choice "The iPhone app, both ways" (label checked in settings.js PUSH_SYNC_KIND). Sync hint says Settings → This device.
2. reminders.js PHONE_ONLY: "stay on this iPhone. Open the app at least once a week" (phone_reminders.js DAYS_AHEAD = 7).
3. "Update the app to use reminders." / "Update the app to read recipe pages, or paste the ingredients."
4. ai.js window line and "No AI feature can run" next step; ask-voice.js microphone line and "Cancelled. Nothing was kept."
   The page text says "Microphone and Speech", not "Speech Recognition": tests/test_ask_voice_ui.py bans those words in shipped
   page code (a guard against the browser API). Dictation.swift keeps the full iOS name.
5. devices.js three lines.
6. KeysView.swift: "this iPhone", Save/Replace, "Remove the {name} app", callback text; Devices.swift save error.
7. CHANGELOG 0.26.0 left alone (released).
8. Handbook: upgrades.md "From v0.24 to v0.25"; weight-and-blood-pressure.md #devices-iphone cites ARCH, NOTE27, NOTE28,
   NOTE39, WHOOP-API (all existed); last_checked 2026-12-03 on ai, install, settings-and-keys, weight-and-blood-pressure,
   upgrades; settings-and-keys Reminders row says the iPhone app does not list devices.
9. README line.
CHANGELOG Unreleased → Changed: one line. ARCHITECTURE reminders sentence updated.

## Checks
- scripts/build_handbook.py --check: up to date
- pytest: test_handbook_content, test_ai_device_vectors, test_ask_voice_ui, test_connected_devices_ui, test_phone_devices,
  test_phone_dictation, test_phone_reminders, test_recipe_import_context, test_server_care_phone, test_sharing_ui,
  test_settings_ui: all pass
- node tests/js/run_vectors.mjs and tests/js/{ai_context.test,phone_reminders,recipe_import_context.test,routing_page,server_care,
  server_sync,share_question.test,shared_day_loading.test,sharing_list_loading.test,phone_devices,device_mode}.mjs: pass
- tools/e2e/device_mode.py --out <scratch>: 182 passed, 0 failed
