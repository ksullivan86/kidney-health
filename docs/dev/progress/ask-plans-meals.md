Status: complete. The live check with the lab model under Next still needs the lab.

# Ask plans meals (design note 50)

Branch `claude/ask-plans-meals`. Shared work: Feed Me gets it on the next upstream port.

## Done
* Design note `docs/dev/research/50-ask-plans-meals.md`.
* `app/guidance/taste.py` + `tests/test_taste.py` (pass): sweet by sweet words or sugar ≥ 30% of kcal (not in veg/meat/fish/
  legumes/dairy/sauces unless named after a fruit), fruity = sweet + fruit group or fruit word, savory = the rest with kcal and not
  a drink; SAVORY_WORDS override. No JS twin: Ask runs only on the server (design note says twin; drop that line).

* Step 1 built: `app/mcp/planner_tools.py` (find_meals, get_pantry, add_idea → log_food via `log_args_for`), `LogArgs.group_name`,
  Ask wiring (`CHAT_TOOLS`, `SAVE_TOOLS`, rule 11, `PROMPT_VERSION` 2026-12-18.1, fixtures re-pinned with
  `KH_UPDATE_SNAPSHOTS=1 python -m pytest tests/test_ai_prompts.py`), ask.js card line "One item: <name>",
  `tests/test_ask_planner.py` (pass), docs (ai.md, assistant.md, handbook app/ai.md, ARCHITECTURE, CHANGELOG).

## Done: step 2 (branch claude/ask-plans-week, stacked on step 1)
* `plan_days` / `add_plan` in planner_tools.py, Ask card `tool: add_plan` (ask.js planPendingCard, posts 40 at a time), PROMPT_VERSION 2026-12-18.2 rule 12, tests in test_ask_planner.py.

## Done: step 3 (branch claude/ask-recipes)
* get_pantry food_id, rule 13 (pantry dish via check_meal + save_recipe), find_recipes (titles only), PROMPT_VERSION 2026-12-18.3. Import from a recipe app stays a person step in Make it.

## Next
* Old step 3 notes: `make_recipe` from the pantry, `find_recipes` / `import_recipe`.
* Live eval with the lab model (`scripts/ai_eval.py --chat`): this container can't reach it.

## Old plan notes
2. Tools in `app/mcp/tools.py` (or a new `app/mcp/planner_tools.py`): `find_meals` (wraps `guidance.api.what_fits` /
   `fits.saved_meals_for` / `usual_meals_for`, filtered by taste and pantry), `get_pantry`, `add_idea` (save tool through
   `run_save`, a saved meal via `meals.apply_template`).
3. Ask: add them to `CHAT_TOOLS` / `SAVE_TOOLS` in `app/ai/chat.py`, `CHAT_TOOL_NOTES` in `app/ai/prompts.py`, bump
   `PROMPT_VERSION`, golden fixtures (`tests/test_ai_golden.py`), the save card text.
4. Live evaluation needs the lab model (`scripts/ai_eval.py`): this container can't reach it. Ask homelab or Sully to run it.

## Plan for step 1 (decided)
* New module `app/mcp/planner_tools.py` imports `Call, Tool, _Args, ToolError, ANNOTATIONS` from `app/mcp/tools.py`; tools.py
  appends `PLANNER_TOOLS` at its bottom (late import) so `T.TOOLS` / `T.TOOLS_BY_NAME` include them (MCP server too).
* `find_meals(date, meal, taste[], limit≤5)`: `guidance.api.gate` + `load_ctx` + `fits.what_fits(ctx, meal, limit=R.MAX_LIMIT)`;
  ideas = saved/usual/starter options (`saved_meals`) + single foods (`foods`); taste per food via `taste.food_tastes` on the
  food row (`foods.fetch_food`), per meal via `taste.meal_tastes` (kcal of each item); pantry flag from `pantry.items_of`
  (food_id set). Rank: taste match required when asked, then in pantry, then the engine's score. Each idea has an `idea` id:
  `meal:<template_id>:<scale>` or `foods:<food_id>x<servings>+...`, its name, kind, tastes, in_pantry, totals (app's).
* `get_pantry`: `pantry.items_of(conn, uid)` names, amounts, best-before, home. Read only.
* `add_idea(idea, meal, date, status, name?)`: a save tool that `chat_save.run_save` turns into a `log_food` call:
  items `{food_id, amount: servings, unit: "serving"}` and `group_name` (meal's name, or `name`) when more than one item.
  Needs `LogArgs.group_name` (new, optional, 1..80): `log_food` and `_propose_log` put a group id (uuid) + name on every
  entry when there are 2+ items. This also covers note 49 step 4 ("save these as one item").
* Ask: `CHAT_TOOLS += ("find_meals", "get_pantry")`, `SAVE_TOOLS += ("add_idea",)`, notes in `prompts.CHAT_TOOL_NOTES`,
  bump `PROMPT_VERSION`, golden fixtures. ask.js card: payload is a normal `/api/log/batch` body, so no page change needed
  except showing the group name.

## Notes
* Ask limits: `MAX_TOOL_CALLS = 6`, `MAX_SAVES = 2` (app/ai/chat.py).
* The assistant MCP server lists the same tools (`app/mcp/server.py all_tools`); decide per tool whether the MCP server offers it.
