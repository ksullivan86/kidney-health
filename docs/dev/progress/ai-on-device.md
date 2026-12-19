# AI switch: On device (Sully, 2026-12-19 22:16Z)
Status: in progress
- Branch claude/ai-on-device (stacked on claude/receipts, #295). Retarget/merge main after #295 merges.
- Done: views/ai.js switchKeys/setChoice (Auto | On device | Local | Cloud on the phone paired both ways), phonePart uses it;
  mock/ai.js serverChoice + PUT route-choice through the gateway (ends device_only); gateway lists GET /api/me/ai and
  PUT /api/me/ai/route-choice (app_gateway.py, ServerAPI.swift, tests); tests/js/server_services.mjs 4b; docs.
- Checks: tests/test_ai_switch_ui.py, test_app_gateway.py, test_ios_app.py, test_server_services_phone.py, test_phone_own_key.py.
