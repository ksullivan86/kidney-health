Status: complete (PR open)

# Ask adds to shopping lists (design note 53 §10)

Branch `claude/ask-shopping-lists`, stacked on `claude/shopping-lists` (#288). Retarget to main after #288 merges.

## Done
* Server: `app/ai/chat_shopping.py` (`add_to_list`, card-only, writes nothing), `chat.py` CARD_ONLY_TOOLS/SAVE_TOOLS + confirm text,
  `chat_save.py` branch, prompt rule 15, PROMPT_VERSION 2026-12-19.1 (aijudge.js, own_key_prompts.json, fixtures re-pinned,
  ai_device_vectors.json regenerated). Chat budget test context 7800 → 8000.
* Screen: `js/views/ask.js` listPendingCard / listSavedCard / undoList; wrappers in `js/views/ai.js` KH.ai.api; phone mapping in
  `js/mock/ai.js` cardHere; CSS in `css/ask.css`.
* Tests: `tests/test_ai_chat_shopping.py`, `tests/test_ask_list_ui.py` + `tests/js/ask_list_page.mjs`.
* Docs: ARCHITECTURE (Shopping lists), CHANGELOG, handbook app/ai.md.

## Checks run
`python -m pytest -q tests/test_ask_list_ui.py tests/test_ask_taste_ui.py tests/test_ask_ui.py tests/test_delete_asks_first.py
tests/test_ai_chat_shopping.py tests/test_server_ask_phone.py tests/test_ai_prompts.py tests/test_ai_chat.py tests/test_ai_chat_save.py
tests/test_ai_golden.py`, `node --test tests/js/ask_phone.test.mjs tests/js/ask_late_reply.test.mjs`, `ruff check app tests`.
