Status: in review

# Ask in the iPhone and iPad app without a server

Roadmap item: "Ask with Apple's on-device AI, your own AI key, or a local or cloud AI you point the app at, when no server is paired."
Built here first, then ported to Feed Me. Design: `docs/dev/research/59-ask-without-a-server.md`.

## Done
* The checks and the loop: `js/engine/askjudge.js`, `js/engine/askfood.js`, pinned by `tests/data/ask_vectors.json`.
* The tools and cards on the device's data: `js/mock/ask_here.js`, compared with the server in `tests/test_ask_here.py`.
* One message with one AI, and the order of the AIs: `js/mock/ask_run.js`, `js/mock/ai.js`, tested in `tests/js/ask_run.mjs`.
* The prompts for a device with no server: `prompts.chat_system_here`, `prompts.CHAT_SHORT_PROMPT` (version 2026-12-24.3).
* The app: `AIAddress`, `AskRequest` (KidneyHealthCore), `OwnAI.swift`, `OnDeviceAI.swift`, `KeysView.swift`, the ATS ranges.
* Fixed on the way: AI on the phone failed for everyone whose profile says no kidney disease (the condition was not in
  `ai-prompts.json`), and the consent sheet could not show the request to the person's own AI.

## Next
* A try on a real iPhone, with Apple's model and with an AI at home.

## How to check
* `python tests/data/gen_ask_vectors.py --check && node tests/js/run_vectors.mjs`
* `python -m pytest tests/test_ask_here.py tests/test_ask_run.py tests/test_phone_own_key.py`
* `swift test --package-path ios/KidneyHealthCore` (runs on Linux too; the app itself needs a Mac)
