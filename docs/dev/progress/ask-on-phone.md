Status: in progress

# Ask in the iPhone and iPad app without a server

Roadmap item: "Ask with Apple's on-device AI, your own AI key, or a local or cloud AI you point the app at, when no server is paired."
Built here first, then ported to Feed Me. Design: `docs/dev/research/58-ask-without-a-server.md`.

## Done
* `js/engine/askjudge.js` (twin of `app/ai/chat.py`) and `js/engine/askfood.js` (twins of `app/mcp/measures.py` and
  `app/guidance/taste.py`), pinned by `tests/data/ask_vectors.json` (`gen_ask_vectors.py`, replayed by `run_vectors.mjs`).

## Next
* `js/mock/ask_here.js`: the tools on this device's data, the cards, the runner.
* Prompt for a device without a server (`prompts.py`, `scripts/gen_own_key_prompts.py`, `scripts/build_preview.py`).
* `OwnAI.swift` (task `chat`, a typed address), `OnDeviceAI.swift` (short form), `KeysView.swift`, `mock/ai.js`, `views/ai.js`, `views/ask.js`.
* Tests, docs, handbook, page help, changelog, roadmap. Then the port.

## How to check
`python tests/data/gen_ask_vectors.py --check && node tests/js/run_vectors.mjs`
