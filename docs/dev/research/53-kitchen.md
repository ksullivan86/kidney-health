# 53 · Kitchen: pantry, recipes and shopping lists in one place, with prices

| | |
|---|---|
| Status | Planned 2026-12-19. Built: steps 1, 2 and 8 (0.29.0), steps 3 and 4 (prices and receipts, schema step 59). |
| Owner's words | "i would like to have the recipe apps and or grocery apps to log the pantry and be able to use receipts to add items to the pantry and keep track of what things cost and then we can track how much meals cost." "for the shopping list part id want it to share some features with anylist, i like the reminder to check the list if gps hits while you are at the store. also anyone adding to the household shopping list." "there should also be private shopping lists." "id also want to have the ability to sync with the other shopping list and recipe apps that are already in the home lab." |
| Decided | One app (2026-12-19: "we can try a single app and if its a bit much we can break it apart"). Shared work, so it is built here first and merged into Feed Me. |
| Builds on | Pantry ([note 41](41-pantry.md)), homes ([note 47](47-homes.md)), list sync and recipe import ([note 30](30-list-sync-and-recipe-import.md)), the shopping list outside the app ([note 22](22-shopping-lists-and-ordering.md)), the Kitchen Wall link ([note 44](44-kitchen-wall-link.md)). |

## 1. Finding it: one Kitchen tab

The owner worried that a recipe book and shopping lists make the app hard to find your way in. So:

* A new top tab, **Kitchen**, with three flat buttons at the top: **Pantry**, **Recipes**, **Shopping**. No menus inside menus.
* The pantry moves here from Add. Add keeps **From pantry**, which opens the same list to pick from.
* The shopping list moves here from the bottom of Plan. Plan keeps a **Shopping list** link.
* To keep six tabs, **Trends** becomes a button on Today ("See trends").
* Saved meals stay in Add and Plan. Recipes are dishes with steps; a saved meal is what you log.

## 2. Shopping lists

* A person can have several lists. Each list is **Household** (everyone in the household sees and adds) or **Just me**.
  A new list starts as Just me and can be shared later. A person with no household only has Just me lists.
* Naming (owner, 2026-12-19: the mix of "Groceries - Household" and "Lake - Household" was "not correct and uniform"): a list's
  title is its name only, such as **Home**, **Lake** or **Costco run**. One small tag under every title says who sees it:
  **Household** or **Just me**. A household starts with one list per home, named after the home; a person's first own list is
  **My list**.
* Each row: name, optional amount, optional food from the food list, who added it, ticked or not. Ticked rows go to the bottom and
  are cleared with **Clear ticked**.
* **Add from plan** adds what the plan needs for some days, less what the pantry already has in that day's home.
* The Kitchen Wall sees Household lists only, through the existing `/push/v1/kitchen/` routes.
* Lists change for everyone at once through the change feed the iPhone app and the wall already use.

### Store reminder (iPhone only, off by default)

* **Shopping → Remind me at the store** asks for the person's saved stores (pick on a map or search a name).
* The iPhone app watches those places with iOS region monitoring and shows a notification "You're at Safeway. 6 things on
  Groceries." when it enters one and a list has unticked rows.
* The location never leaves the phone. The server only stores the store's name and its centre and radius, which the person typed.
* At most 20 stores (the iOS limit for one app). Turning it off stops every region.

## 3. Prices and receipts

* A pantry item gets an optional **price** and **where bought**. Prices are kept as a history per food (`food_prices`: food,
  price, amount, store, date, source), so the app can show the last price and a typical one.
* **Add a receipt** in Pantry takes a photo, a PDF or pasted email text (Amazon order invoices, Whole Foods receipts). The AI
  reads the lines; the app matches each line to a food and to a pantry item. Nothing is saved until the person checks each line,
  as with lab reports. Lines it cannot match are shown to place or skip.
* Receipts follow the AI switch: Local by default. Cloud only after the person picks it, with the same warning as photos.
* A lab mailbox that forwards receipts to the app is a later step and needs homelab.

### Shopping photos

* While shopping, the person snaps a few photos (the pack and its shelf tag). **Add photos** reads them as a batch.
* Each photo is matched to a row on the open list: matched rows are ticked and go to the pantry with the price from the tag.
* Unmatched photos are shown to place, add to the pantry, or skip. Nothing is saved until **Save**.

## 4. Meal cost

* A saved meal, a recipe and a planned day show an estimated cost from the last price of each food, scaled by grams.
* A food with no price is listed as "no price yet", so a total reads "at least $X", never a guess.
* Cost is a number only. It does not change any nutrition advice.

## 5. Recipes

* **Recipes** lists the person's own recipes, ones Ask made, and ones imported from a web page or a linked recipe app.
* A recipe can be cooked (takes food from the pantry), planned, or turned into a saved meal for logging.
* **Missing** on a recipe lists what the pantry lacks, with **Add to list**.

## 6. Sync with the lab's apps

* Each list can link two ways to one list in Grocy, KitchenOwl or Mealie (and Tandoor's shopping list). Changes go both ways on a
  short timer and when the screen opens. If both sides changed a row, the newer change wins and the row says so.
* Recipes can be sent to Mealie or Tandoor, and imported from them (exists: `app/recipe_apps.py`).
* Grocy stock can feed the pantry (exists: `app/pantry_apps.py`).
* All outbound calls go through the SSRF-checked transport and `LIST_SYNC_ALLOWED_HOSTS`. Keys are sealed and write-only.
* Homelab is asked which of these apps run and where (lab-messages 2026-12-19-0636).

## 7. Steps

1. Kitchen tab and moves (Pantry, Shopping from Plan, Trends to Today). No new data.
2. Stored shopping lists: `shopping_lists`, `shopping_items`, Household or Just me (built, schema step 55; the wall and the change
   feed still to do).
3. Prices: `food_prices`, price on pantry items, meal and day cost.
4. Receipts by photo, PDF or pasted text, with the check step.
5. Shopping photos matched to the list.
6. Store reminder in the iPhone app.
7. Two-way list sync per list; recipes to and from Mealie and Tandoor.
8. Recipes screen with Missing and Add to list. **Built** (schema step 56, `app/recipes.py`, `js/views/recipes.js`): search,
   favourites, I can make, tags, rating, times, scaling, pantry marks, timers, cook mode, Cooked it, Missing to a list.

Each step: routes need `current_user`, rows are scoped by `user.id` or the household, not yours is 404; JS twins and vectors for
the demo; tests; docs and handbook.

## 8. Restaurant orders

DoorDash and similar services offer no API to read a person's orders. The receipt email or a screenshot goes through the same
**From a receipt** path: the AI reads the restaurant and the items. A chain's own posted nutrition is used when the food list has
it; anything else is an estimate, marked as one, and a photo of the food can improve it. It logs as one meal with its price.

## 10. Full-featured recipes and lists (owner, 2026-12-19)

Owner's words: "id want the recipes to be a full featured with all the best features of all the other apps", "same with the
shopping list", "also needs to be connected with the ask so it should be fully able to create". Compared with Paprika, Mela,
Crouton, Mealie, Tandoor, Samsung Food (recipes) and AnyList, OurGroceries, Bring! (lists).

### Recipes

* **Save from anywhere:** a web page link (exists), pasted text (exists), a photo of a cookbook page or a handwritten card (AI reads
  it, check step), a screenshot, Mealie or Tandoor (exists), and the iPhone share sheet.
* **A full recipe:** photo, servings, prep and cook time, ingredient groups ("For the sauce"), steps with their own photos, notes,
  source link, tags (cuisine, course, diet), rating, favourite.
* **Cook mode:** big text, screen stays on, one step at a time with its ingredients, tap to tick ingredients, timers found in the
  steps ("bake 20 minutes" becomes a button), several timers at once, the kitchen scale for each ingredient (Make it exists).
* **Scale and convert:** any number of servings, cups and grams both ways.
* **Numbers per serving** from the food list, with the app's own warnings (exists), and cost per serving (step 3).
* **Find:** search by name, ingredient or tag; filters; "What can I make" from the pantry; collections.
* **Use it:** add to a day or the plan (exists), **Missing** to the shopping list, take from the pantry when cooked (exists),
  "Cooked it" keeps a history and last-made date.
* **Share:** with the household, print a clean card, export as a standard recipe file, send to Mealie or Tandoor.

### Shopping lists

* Several lists, Household or Just me (§2). Rows sort by store aisle (produce, dairy, frozen…), learned from where you tick them.
* Type fast: suggestions from what you bought before, amounts and notes, the same item added twice is merged.
* Add from a recipe, from the plan (less what the pantry has), from Ask, from a barcode, and by voice (Siri on iPhone).
* Ticked rows go to the bottom; **Clear ticked**; ticked items can go straight into the pantry.
* Who added what, live for everyone; favourites and staples; store reminder (§2); prices and a running total (step 3).
* Two-way sync with Grocy, KitchenOwl, Mealie (§6), Instacart (exists), Share and Copy (exist).

### Ask can do all of it

* New Ask tools: create, change and find recipes (save_recipe exists, extended with steps, groups, tags, photo from a URL never
  fetched without a check step); make shopping lists, add and tick items; "add what this recipe needs"; plan with recipes (exists).
* Saves follow the trust setting: a card to approve unless the person trusts Ask to save.

## 9. Owner's answers

* 2026-12-19: test receipts first from Whole Foods, Safeway, Trader Joe's, Costco, Amazon and Target. Online supplement orders
  come later.
* 2026-12-19: the lab runs Grocy (grocy.sullyss.win), KitchenOwl (kitchenowl.sullyss.win), Mealie (mealie.sullyss.win) and
  Tandoor (recipes.sullyss.win), all reachable from the food apps' host (homelab, lab-messages 2026-12-19-0700).
