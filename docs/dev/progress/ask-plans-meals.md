Status: in progress

# Ask plans meals (design note 50)

Branch `claude/ask-plans-meals`. Shared work: Feed Me gets it on the next upstream port.

## Done
* Design note `docs/dev/research/50-ask-plans-meals.md`.

## Next
1. `app/guidance/taste.py`: food group → tastes table, saved meal taste by calories, tests, JS twin + vectors.
2. Tools in `app/mcp/tools.py` (or a new `app/mcp/planner_tools.py`): `find_meals` (wraps `guidance.api.what_fits` /
   `fits.saved_meals_for` / `usual_meals_for`, filtered by taste and pantry), `get_pantry`, `add_idea` (save tool through
   `run_save`, a saved meal via `meals.apply_template`).
3. Ask: add them to `CHAT_TOOLS` / `SAVE_TOOLS` in `app/ai/chat.py`, `CHAT_TOOL_NOTES` in `app/ai/prompts.py`, bump
   `PROMPT_VERSION`, golden fixtures (`tests/test_ai_golden.py`), the save card text.
4. Live evaluation needs the lab model (`scripts/ai_eval.py`): this container can't reach it. Ask homelab or Sully to run it.

## Notes
* Ask limits: `MAX_TOOL_CALLS = 6`, `MAX_SAVES = 2` (app/ai/chat.py).
* The assistant MCP server lists the same tools (`app/mcp/server.py all_tools`); decide per tool whether the MCP server offers it.
