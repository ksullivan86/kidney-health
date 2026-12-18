# 50. Ask helps decide what to eat and does the planning

Status: accepted, building. Both apps (shared work, done here first).

## The ask

Owner, 2026-12-18:

> I want Ask to be able to create meals and recipes based off taste and past meals, and then add those items to the plan or the
> day. Ask should be able to control the app to a point so it's convenient to use. I want to be able to say I feel like something
> savory or sweet or fruity and it will help find something and do the work of adding it to the plan. It should also help plan the
> week with recipes (maybe linking to the recipe apps), but I also want it to create its own recipes and use what's in the pantry.
> This app's goal is to make logging and tracking easy, and an easy way to plan meals for the single meal, day and week. Sometimes
> it's hard to decide what to make, and I want this to help.

The owner's local model is Qwen4 35B-A3B (llama.cpp, 4-bit, 32k context). It is very good at structured output and middling at
long chains of tool calls ([Pydantic AI tool-calling results](https://pydantic.dev/models/list/qwen4-35b-a3b/pydantic_ai/):
structured output 100%, rank 1 of 52; overall 65%, rank 33).

## What exists

* Ask (`app/ai/chat.py`, note 23 and later): read tools `get_today`, `search_foods`, `check_meal`; save tools `log_food`,
  `save_recipe`, `set_food_preference`. At most 6 tool calls and 2 saves a message. Saves follow the person's trust setting
  (ask every time, this conversation, always); a taste is always a card.
* The meal engine (`app/guidance/`): next meal ideas with saved and usual meals (`/api/guidance/next-meal`), plan the rest of a
  day (`plan-day`), plan several days (`plan-days`, saved meals, usual meals, starters, built meals, repeats), fit a recipe, swaps.
  Every number comes from the rules, never from a model.
* AI meal ideas and AI recipes (`app/ai/recipes.py`): a model picks foods from candidates the rules offered; the app does every
  number and drops what does not fit.
* Saved meals ("Meals & combos" on screen), one-item meals (note 49), Make it, the pantry, recipe apps (Mealie, Tandoor and others,
  `app/recipe_apps.py`), food preferences (Like, Less often, Not for me).

So the work is mostly giving Ask the engine, not building a new one.

## Decision

Give Ask a few **big tools** that run the app's own engine in one call, so a small local model needs two or three steps for any
request. The model chooses and words; the app finds, checks, counts and saves.

### New read tools

| Tool | What it does |
|---|---|
| `find_meals` | Ideas for one meal: `date`, `meal`, `taste` (any of `savory`, `sweet`, `fruity`), `from` (any of `saved`, `usual`, `pantry`, `new`). Runs the next-meal engine, then ranks by taste and by what is in the pantry. Returns at most 5, each with an id the save tool takes. |
| `get_pantry` | What is in the pantry, by home, with amounts and best-before dates. Names only, no numbers the model must copy. |
| `find_recipes` | Searches the person's recipe apps by words and returns titles with ids. |
| `plan_days` | Runs the several-days planner for `start` and `days` (at most 7 through Ask) with the same choices as the Plan screen, plus `taste`. Returns a short plan with an id per day. |

### New save tools (all follow the trust setting, all show what will be saved)

| Tool | What it saves |
|---|---|
| `add_idea` | One idea from `find_meals` or `plan_days`, on a date and meal, eaten or planned. A saved meal is logged with `apply` (one item, note 49). |
| `add_plan` | A whole `plan_days` result as planned entries in one save (one card for the week). |
| `make_recipe` | A new recipe from the pantry and a taste, through the AI recipes pipeline (the app checks it), saved as a saved meal so Make it can walk through it. |
| `import_recipe` | A recipe-app recipe by id, through the existing import, saved as a saved meal. |

`save_recipe`, `log_food` and `set_food_preference` stay as they are.

### Taste

Taste is worked out by the app, never guessed per answer by the model:

* A food's taste comes from its name, food group and sugar (`app/guidance/taste.py`): sweet words or sugar giving at least 30%
  of the calories make it sweet (not plain milk, vegetables or tomato juice); a sweet fruit, or a sweet food named after one, is
  fruity; anything else with calories that is not a drink is savory. Ask runs only on the server, so there is no JavaScript twin.
* A saved meal's taste is the main tastes of its foods, by calories.
* The person's Like, Less often and Not for me choices still apply. "Not for me" is never offered.

### Safety and limits

* Every number the person sees comes from the app (as now). A plan or idea that does not fit is dropped, not worded around.
* Nothing about lows changes: a low is answered by the app's rules before any model is asked, and a hypo treatment food is never
  blocked or questioned.
* Ask saves at most one plan or two items per message. A week is one save with one card.
* `plan_days` through Ask is capped at 7 days so a local model's answer stays short. The Plan screen keeps its own cap.
* Pantry names and recipe titles are data, cleaned like other names (`clean_text`), never instructions.

## Steps

1. Taste table and `find_meals`, `get_pantry`, `add_idea` (this is "I feel like something savory" end to end).
2. `plan_days` and `add_plan` (plan the week).
3. `make_recipe` from the pantry, and `find_recipes` with `import_recipe` (recipe apps).
4. A live run with the owner's local model (`scripts/ai_eval.py`) and prompt tuning; Auto hands a failed local answer to the cloud
   where the admin allows it.
