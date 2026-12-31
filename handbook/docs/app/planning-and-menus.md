---
title: Planning meals and using the menus
description: "Plan meals ahead, plan several days at once, reuse saved meals, import a recipe, copy a day, make a shopping list, send it to your list app or open it at Instacart, and put the handbook's sample menus into the app."
slug: planning-and-menus
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [ARCH, NOTE06, NOTE08, NOTE25, NOTE29, NOTE30, NOTE33, INSTACART-IDP, SCHEMA-NUTRITION, FDC, Q20, A26-5, K24, DG23, JBDS22]
---

# Planning meals and using the menus

Planning means logging food **before** you eat it, marked **Planned**. The app then shows what your day
or week will look like "if you eat what's planned", so you can swap a food while there is still time
([architecture contract][ARCH]).

## Why plan

- **Carbohydrate stays steady.** If you take fixed insulin doses, eating a similar amount of
  carbohydrate at similar times helps your glucose and lowers the risk of lows ([ADA 2026][A26-5],
  Rec 5.28). That is easier when the meal is decided ahead.
- **Potassium, sodium and fluid count per day.** A plan shows a high day before it happens.
- **Phosphorus and protein count on the weekly average.** The week view shows the whole picture
  ([KDOQI 2020][Q20]; [Targets and warnings](targets-and-warnings.md)).

## Plan a meal

1. On **Add**, pick a future day (or today) and a food.
2. In the sheet, choose **Planned**. The sheet title changes to "Plan food" and the button to
   "Plan for dinner" (or your meal).
3. Save. On **Today** the entry has a dashed outline and a "planned" badge.

What changes on **Today**:

- Each nutrient bar shows the eaten total, plus a lighter part for what is planned.
- Under the eaten alerts you see, in gray, lines such as "If you eat what's planned, potassium reaches
  104 % of today's limit (2,600 / 2,500 mg)".
- Each meal shows "Planned: +32 g carbs" separately from what you have eaten.

When you eat it, tap **Eaten** on the entry, or **Mark all eaten** for the meal. Change the amount first
if you ate more or less.

## The week: Plan

**Plan** shows 7 days from your chosen week start (side by side on a computer, as cards on a phone). Each
day shows projected potassium, phosphorus, sodium, protein, carbohydrate and fluid (when you have a fluid
target), colored by how close they are to your targets, and how many items are planned or eaten.

- Tap a day to open it on **Today**.
- The arrows either side of the week (**Previous week** and **Next week**) move through the weeks.
- On hemodialysis, your dialysis days are marked.

## Saved meals

A saved meal is a list of foods and amounts you eat often, such as "Usual breakfast".

| To… | Do this |
|---|---|
| Save a meal you just logged | **Today** → the meal's **Save as meal** |
| Build one from scratch | **Plan** → **Meals & combos** → **New meal or combo**, then search and add foods |
| Put it on a day | **Plan** → the meal → **Add to a day**: pick the date, the meal, Planned or Eaten, and how much to add; the sheet shows what it does to that day first |
| Add it while logging | **Today** → **Add meal or combo**, or tap it in the shortcuts on **Add** |
| Change or delete it | **Plan** → **Meals & combos** → **Edit** or **Delete** |

Each saved meal shows its total carbohydrate and potassium, and the worst rating of its foods.
If a save fails, your open draft is kept so you can try again. Closing a sheet does not undo a save you already sent.
The preview while creating or editing a meal says **not listed** for a missing nutrient amount and
**≥** for a partial amount. Changing **Makes** divides the known amounts between the servings.

### Recipes

A recipe is a saved meal that makes more than one serving, or has steps. Put the amounts for the whole pot in the foods, and the number of
servings in **Makes**. You can also keep the cooking steps and a link to where the recipe came from. The app opens that link
only when you import a recipe from the page ([below](#import-a-recipe)). Ask or a connected assistant can save a recipe for you
too.

#### The recipe book

**Kitchen** has its own menu. On an iPad or a computer it is down the left side; on a phone, the buttons at the top pick
**Recipes**, **Shopping** or **Pantry**, and the title above the recipes picks which ones you see.

**Recipes** shows every recipe as a card with its photo. Search by name, food or tag, sort them, or pick **Favorites**,
**Want to try**, **Cooked lately**, **I can make now** or one of your collections. Each card says how much of it your pantry
holds. Tap a card to open the recipe:

- **Favorite** and the stars mark the ones you like.
- **−** and **+** change the servings, and every amount follows.
- Each food says **Have**, **Some** or **Need**, from your pantry. **Put what I need on the list** adds what is missing to a
  shopping list, less what the pantry holds.
- A step that names a time, like "bake 20 to 25 minutes", has a timer button. Several timers can run at once.
- **Cook** shows one step at a time in big text, with the foods that step uses, and keeps the screen on. Swipe, or press the
  arrow keys, to move between steps. Tap a food to check it off.
- On an iPad or a computer, the recipe shows the foods on the left and the steps on the right. Cook mode fills the screen, with
  every step beside the one you are on: tap any step to go there.
- **Cooked it** asks first. Check **Take what it uses out of the pantry** if you want that too. The recipe then shows when you
  last made it.
- Foods can be grouped under a heading, such as Dough or Sauce, and each can have a short note, such as "finely chopped".
- **My notes** shows your own notes for next time.

#### Make or change a recipe

**New recipe** and **Edit** open the recipe on one page. Fill in what you like:

- a photo, the name and a line about it;
- what meal it is for, how many servings it makes, and the prep and cook minutes;
- tags, and the link to where it came from;
- the collections it is in, and **Want to try**. Type a name and tap **Add** to start a new collection;
- the foods, with the amount for the whole recipe. Each food can have a section and a note. **↑** and **↓** move it;
- the steps, one thing to do in each. A step that names a time gets a timer;
- **My notes**, which only you see.

**Save** keeps it all. **Delete recipe** asks first. A collection's page has **Rename** and **Delete collection**; deleting a
collection keeps its recipes.

The list shows a recipe's numbers for one serving, and **What fits now** offers it one serving at a time.
**Add to a day** asks for **Servings to add**, starting at 1. Enter 2 for two recipe servings, or 0.5 for half a serving.
The preview shows the amounts you will add. Plain saved meals still use Scale: 1 is the meal as saved.

### Fit to my targets

**Plan** → a saved meal → **Fit to my targets** checks one serving against the room you have for a meal today, or against
what is left today. If it does not fit, the app tries these in order and stops at the first that works:

1. Less of one food at a time, never below half the recipe's amount. It never takes away protein this way.
2. Swap a food for a similar one with less of what is over (at most 2 swaps). A food you use to treat a low is never
   changed.
3. A smaller serving: ¾, then ½.

Every change is listed with the app's figures. If a food in the recipe does not list a value, the numbers count only the
other foods, so they say "at least" or "≥" and the row is gray, not green. A value no food lists says "not listed".
Nothing changes until you choose:

* **Save as a new recipe** keeps your recipe and adds "<name> (fitted)". A smaller serving is saved as more servings from
  the same pot, so one saved serving is the size that fits. A recipe makes at most 100 servings: when more would be needed,
  the amounts are made smaller instead and it still makes 100.
* **Replace this recipe** asks first and shows the carbohydrate per serving before and after. You can undo it.

Undo belongs to the recipe you replaced.

Cooking, soaking and draining are not counted, and seasonings that are not in your food list are not counted. The app says
so under every result.

### Recipes from AI (optional)

If your server has the optional AI and you turned it on, **Kitchen** → **Recipes** shows **Suggest recipes with AI**, and the Fit to my targets
sheet shows **Rework with AI**. Pick the meal, the kind of dish and how many servings, and tap **Ask AI for recipes**.

* The AI may use only foods the app's rules chose, and gives the amount of each for the whole pot. The app works out every
  number from your food list.
* The app then fits each recipe the same way as Fit to my targets, and lists what it changed. A recipe that still does not
  fit is not shown. If the AI put more than 3 servings of a food in one serving, the app makes it smaller and you see
  **"The app made a portion smaller so the recipe fits your targets."** If it swapped that food for another one instead, it
  says **"The app changed a food so the recipe fits your targets."**
* The title is made by the app from the main foods, such as "Rice and chicken breast stir-fry". A recipe it reworked keeps
  your name with "(reworked)". Your recipe's name, note, steps and link are never sent.
* **Save recipe** adds it to your saved meals. **Add to plan** adds one serving to the meal. Nothing is saved until you tap.
* **Other recipes** (or **Another way** when reworking) asks again without the main foods already shown. Oil, flour and the
  like can still be used. Each ask counts as one AI call.
* Cooking steps from AI appear only if your admin turned them on. The app removes any step about medicines, a low,
  nutrients or amounts. The rest are marked "Steps written by AI. The app checked them for medicine talk and nutrient claims,
  not for cooking times or food safety. Check them before you cook."

See [Optional AI](ai.md) for what is sent and where.

### Import a recipe

**Kitchen** → **Recipes** → **Import a recipe** turns a recipe you found into a saved recipe the app can count
([design note 30][NOTE30]).

1. **Paste the ingredients**, one on each line, with how many servings the recipe makes. This always works, and nothing leaves
   your server. If your server can read recipe pages, you can paste the **link of a recipe page** instead: your server opens
   the page (your phone does not), reads its ingredients and steps, and keeps only the link. In the iPhone app with no server,
   or when your server cannot be reached, the iPhone opens the page itself. Only the link goes to that site, and the sheet says
   the page was read on this iPhone ([install the app](install.md)).

   If your server has a recipe search, type what you want to cook under **Find a recipe on the web**, then tap a result.
   **Make it** has the same search under **Find on the web**. You can also ask the AI assistant to find a recipe on the web.
   Only the search words leave your server. If the app cannot find the recipe on a page, it offers **Read it with AI**: the AI
   copies the ingredients and steps, and you check them as usual.

   When your server's AI can read photos, you can also take a **photo of a recipe**, such as a cookbook page or a recipe card.
   Tap **Read the photo**. The AI copies the ingredients and the steps, and the app then reads each line as if you had pasted
   it. The photo follows your AI choice for photos, like a label photo, and is not kept.
2. The app chooses a food and works out the weight for each line. A line it is sure of is one row, such as "Carrot, raw, 171 g".
   Look the rows over, and tap **Change** if one is wrong. Seasoning with no amount, such as "salt to taste", is left out, and the
   row says so. So is something to serve with the meal, such as "white rice" with no amount. Meat and fish with no amount are asked about.

   The app opens only the lines it is not sure of, and says why. For each of those:
   * pick a suggestion, or **Search for another food…**. When the app does not know the food, tap **Find this food**. If your list
     does not have it, the app looks at USDA when it can, or tap **Add as a new food** and copy the numbers from the label;
   * type the amount if the box is empty. You can type it in the recipe's own unit (such as teaspoons), grams or ounces. Meat with bones is counted without them.
     When the app cannot tell how much of it is bone, it asks;
   * or choose **Leave this out**. A line left out is not counted, and the recipe's note names it.
   * If the food and the amount are already right, check **Checked**. **Save recipe** works when no line is left open.
   * If the recipe left something out, tap **Add an ingredient**.

   **AI can fill in the open lines** when your server has an AI for recipes. Tap **Let AI fill in …** and choose Local or Cloud. It
   sees only those lines, and nothing about you. It names the food and its weight, and the numbers still come from the app's food list.
   Each line it fills in is marked **AI**, so look at those before you save. Once you have agreed, it runs by itself.

   "Closest food in the list" means USDA does not list that food, so the app counts one that is much like it.
3. Under the lines you see one serving's numbers and kidney warnings. A food that does not list a value makes the number
   "at least" (or "not listed"); it is never counted as 0.

**These numbers are estimates.** Recipe pages rarely list potassium or phosphorus: the standard recipe data that sites use has
no place for them ([schema.org][SCHEMA-NUTRITION]). So the app works every number out from its own food list. Cooking, soaking
and draining change what ends up on the plate, and the app does not count that. A food you use to treat a low stays marked as
one in the recipe, as in any saved meal.

## Copy a day

**Plan** → **Copy day…** copies one day's entries onto another day. Choose which meals, and whether to copy
everything, only what was eaten, or only what was planned. The copies arrive as **Planned**, with
numbers worked out again from the foods. A good habit: copy a day that went well onto a day next week.

## Plan several days

**Plan → Plan several days…** plans up to 60 days at once from your own foods, so shopping and ordering are easier
([architecture contract][ARCH]; [design note 06][NOTE06]).

1. Choose the **First day** and how many **Days**, or tap **Rest of this week**, **7 days**, **14 days**, **30 days** or
   **60 days**. **Start tomorrow** sets the first day to tomorrow.
2. The app plans breakfast, lunch and dinner on every day that has nothing logged for them yet. Check meals if you want only
   those, on every day. Check **Plan a snack too** for a snack. It is off at first, and the app remembers your choice.
3. Check the preview. Each day shows its meals and what the day adds up to with the plan. A food that does
   not list a value shows **not listed**, and a total that misses some shows **≥**. It is never shown as 0.
4. Below the days is a **shopping list** for those days, with **Copy list** and **Share list**. Each food is on one line
   with the total, so a long plan gives a short list.
5. Tap **Add to plan**. The app asks first, then adds the foods as **planned**. Nothing is marked as eaten.

Each day is planned against your own targets, with the food you already logged that day. The days are
planned in order and see each other: phosphorus counts on the week's average, and on hemodialysis the days
between sessions add up.

### Meals that repeat

The same meal is not planned two days in a row unless nothing else fits. The preview then says "Same as a day before:
nothing else fits."

If you like the same breakfast every day, check **Breakfast** under **Meals that may repeat**. You can check lunch, dinner or
snack too. The app remembers your choice.

You can also mark one saved meal or one food as **OK to repeat**: tap **OK to repeat** on a saved meal in the preview, or
open a food's **⋯** menu. A plan may then use it every day. **Foods and meals OK to repeat** in the sheet lists what you
marked, with **Remove**. **Settings → Meal guidance** has the same choices.

### Today's meals that are already past

When the plan starts today, the app looks at the time. It uses these usual times: breakfast 08:00, lunch 12:30, snack
15:30 and dinner 18:30.

- A meal more than 2 hours past its time is not planned for today. The sheet says so, with **Start tomorrow**.
- A meal less than 2 hours past its time is asked about, for example "Lunch was at 12:30. Plan it anyway?" Tap **Plan it**
  or **Skip**.

This never touches a low treatment you logged. Treat a low as you always do.

### Dialysis days

The app keeps one set of daily targets, the same on every day. Dialysis days are marked in the preview. The guidelines
the app uses give daily targets, not separate ones for dialysis days ([KDIGO 2024][K24]; [KDOQI 2020][Q20]). Fluid is
about 1,000 mL a day plus your urine ([DaVita][DG23]). Advice for dialysis days is about glucose and insulin, which your
team sets ([JBDS 2022][JBDS22]). What the app does count is the gap between sessions: potassium, sodium and fluid add up
from one session to the next. If your care team gives you other limits for dialysis days, check them against the preview.

### Undo and Clear planned days

**Undo**, right after adding, takes off only the foods that plan added. **Clear planned days…** is a reset: it takes every
planned food off the days you chose, also food you planned yourself. It never takes off food you ate, or a planned low
treatment.

Targets can change after a blood test or a clinic visit. Plan again after that, so the plan uses your new targets.

## Shopping lists

Your shopping lists are in the **Kitchen** tab. **Plan** has an **Open in Kitchen** button for them.

* **Pick a list** from the Kitchen menu, or with the buttons at the top on a phone. A list's name is just its name, such as Home, Lake or Costco run. Under it you
  see **Household**, which everyone in your household sees and adds to, or **Just me**.
* **Add an item** by typing its name, and an amount if you like. The app suggests things you added before. If the item is
  already on the list, the amounts are joined instead of adding a second row.
* Items are grouped by aisle, such as Fruit and vegetables or Dairy and eggs. **Edit** an item to fix its name, amount or
  aisle. The app remembers the aisle you chose for next time.
* A bar under the list's name shows how much is in the cart.
* Beside the list, or under it on a phone, are quick ways to fill it:
  * **Buy again** shows what you buy most, from the shops you checked off. Tap one to add it.
  * **Running low in the pantry** shows pantry items with no packs left and a quarter or less in the open one.
  * **From a recipe** adds what a recipe needs, less what your pantry holds.
* On a Household list you see who added each item.
* **Check** items as you shop. **Put checked in the pantry** adds them to your pantry and takes them off the list.
  **Clear checked** just takes them off. Both ask first.
* **New list** makes another one. **Rename or share** changes its name, makes it Household or Just me, or deletes it.

A household starts with one list for each home, named after the home. On your own you start with **My list**.

### What the plan needs

Under your lists, **What the plan needs** adds up every **planned** food in the week **Plan** shows: how many
servings, how many grams, and on how many days. **Add to my list** puts them on the list you have open, less what your pantry
already has. Check items here as well. These checks stay on this device only; **Clear checks** removes them.

**Share list** (on a phone) and **Copy list** send what is not checked yet as plain text, one food a line, to any list app:
Reminders, Google Keep, Bring!, or a family list app such as KitchenOwl or Grocy. Nothing is sent anywhere until you choose
where it goes. Where the browser does not allow copying, the list appears as text to select and copy yourself.

### Send it to your own list app

If you run **Grocy**, **KitchenOwl** or **Mealie** and your server allows it, add it once in **Settings** → **Shopping list app**:
the app, its address, and a key you make in that app. Press **Test** and pick the list the food should go to. The key is kept
locked on the server and is never shown again.

Then **Kitchen** → **What the plan needs** → **Send to Grocy** (or your app) shows the exact lines first, one per food. Foods you already
checked start unchecked. Uncheck what you have, then press **Send**. Only the foods' names and amounts are sent, nothing else
about you ([design note 30][NOTE30]). Sending again adds the lines again.

A list app on your home network works only if the person who runs your server allowed its address.

### Open it at Instacart

If the person who runs your server turned it on, **Kitchen** → **What the plan needs** has **Open in Instacart**. Instacart is a grocery
delivery service in North America; Costco's same-day delivery runs through it too.

1. Press **Open in Instacart**. The app shows the exact lines it will send, one per food. Foods you already checked start
   unchecked. Uncheck what you have.
2. Read the note: Instacart is another company, and its own terms and privacy policy apply on its page.
3. Press **Send to Instacart**. The app sends Instacart only each food's name and amount, nothing else about you
   ([design note 33][NOTE33]).
4. Instacart's page opens in a new tab ([Instacart Developer Platform][INSTACART-IDP]). If it does not, press **Open the list
   at Instacart** in the sheet. Pick a store, check each item, and pay there. Nothing is bought in this app.

Instacart searches its stores by the food's name, so check what it picked. For a kidney diet, look at the label of the product it
chose: the same food can come with added salt or phosphate ([Reading labels](../eat/label-reading.md),
[Phosphate additives](../eat/phosphate-additives.md)).

The link works for 7 days. The app does not keep it. Press the button again to make a new one.

## Planning for someone on your Care team

If someone on your Care team lets you plan, log food or suggest meals for them, the Plan tab shows **Planning for** at the top.
Choose their name to see their week, with a banner that says whose food you are changing. What you can do follows what they
allow: add, change and remove planned food, plan several days and use their shopping list (a **Care helper**); also log food they
ate and mark planned food eaten (a **Caregiver**); add their saved meals; or send them a meal suggestion. A low treatment stays
as it is. **Back to my own plan** takes you back. Food you add shows "Added by" and your name on their day
([Care team](settings-and-keys.md#sharing), [design notes 25][NOTE25] and [29][NOTE29]).

**Clear planned days** clears the dates shown in its question. If adding several days stops part way through, some food may
already be there: choose **Review the plan** before making another plan.

**Suggestions for you.** When someone on your Care team suggests a meal, it waits at the top of your own Plan tab with what it
adds to that day. **Add to my plan** adds it as planned food of your own; **No thanks** says no. Nothing changes until you choose.
They can also suggest a swap for a food you planned. **Swap it** puts the new food in its place.

**Suggest a swap for someone else.** Under **Planning for**, tap **Suggest a swap** next to a food they planned, pick a food and send it.
Their plan stays the same until they tap **Swap it**.

## Kitchen

The **Kitchen** tab keeps the food in your house in one place: **Recipes**, **Shopping** and **Pantry**, each a full page with
its own menu. Each page has its own address, so the browser's Back button goes back where you were. Your other meals and combos
stay in **Plan**.

## Pantry

**Kitchen** → **Pantry** shows the whole pantry as cards, grouped by where it is kept.

* Search it, sort it, or pick **Cupboard**, **Fridge**, **Freezer**, **Use soon**, **Running low** or **Not linked**.
* **Use soon** at the top lists what is past its best-before date or reaches it in the next 3 days.
* **Ready to eat** lists the batches and prepped containers that are left. Tap one to open **Prep** and log it.
* **−** and **+** take a pack off or add one. **Weigh** tells how much is left in an open box
  ([Weigh the box](logging.md#weigh-the-box-to-see-what-is-left)). **To the list** puts the item on your shopping list.
* **Edit** opens the item to change its name, packs and grams, or to remove it, which asks first.
* **Scan to add** and **Add by hand** add new items. **Scan to add** takes many barcodes and photos in a row.
* In a household with more than one home, the buttons at the top pick the home.
* A card shows the last price you paid for that food, the store and the day.

### Add a receipt

**Add a receipt** shows when your server's own AI can read one. Your server's admin turns it on with photos.

1. Pick **Photo** for a paper receipt, **PDF** for an invoice, or **Text** to paste an order email.
2. Tap **Read it**. Your own AI lists the food lines and their prices. It never goes to a cloud AI, because a receipt can show
   your card number or your name.
3. Check each line. Fix the name or the price, pick the food it is, or uncheck it. Paper towels and bags can stay unchecked.
4. Tap **Save prices**. Check **Then add them to the pantry** first if you want each one to open as a new pantry item.

A line whose price the AI could not find in the text is left out, and the screen says how many were.

**Pantry** on **Add** still opens the quick pantry list. Each item finds its own food from its barcode or its name, so Make it
can take what you use out of stock.

If you open another item while an earlier Add, Save or Remove is still being answered, that reply leaves your new draft in
place. If an earlier save fails, the app says so without putting its error on the new item.

## Using the handbook's sample menus

The handbook has 7-day sample menus for each stage, built with the same targets and the same food list as
the app ([Sample menus](../eat/menus/index.md); [design note 08][NOTE08]). Every food on a menu is a
builtin food, with the **same name** in the app, and amounts are given in household measures and grams
([USDA FoodData Central][FDC]).

The quickest way is the link under each day on a menu page: **Add this day to my plan**. The app opens
(and asks you to sign in first if you are signed out). It lists the day's foods with its own numbers and shows
what the day adds up to with anything you have already planned. Choose the date, uncheck any food you do not
want, and press **Add to plan**. The foods go in as **planned**, so you can mark each one eaten later. Nothing
is saved until you press **Add to plan**, and the link only names foods from the app's own list and how many
servings: the app works out every number itself. If the link does not open your app, for example on another
device, use the steps below.

To put a menu day into your plan by hand:

- [ ] Open the menu for your stage, for example [Stage 3](../eat/menus/g3.md).
- [ ] On **Add**, choose the day, search each food by its name, and enter the **grams** from the menu.
      Choose **Planned**.
- [ ] After the first meal, use **Save as meal** so next time it is one tap.
- [ ] Repeat for the other meals, then **Copy day…** the day to other days you want it.
- [ ] Open **What the plan needs** for the week, and compare it with the menu's
      [grocery list](../eat/grocery-lists.md).

The menus are built for a 70 kg example adult. Scale the protein foods and starches to your own targets,
and ask your dietitian which days suit you.

!!! tip "Let the app plan the rest of the day"
    **Plan → Plan a day…** (or **Plan the rest of my day** on **Today**) builds the remaining meals from
    your saved meals, your usual meals and the food list, within the day's room for potassium,
    phosphorus, sodium and carbohydrate. **Show another** gives a different option; you review it and tap
    **Use this plan**, which adds the meals as planned food. Nothing is saved before that
    ([Meal guidance](guidance.md); [design note 06][NOTE06]).

## Example: a dialysis week

Your sessions are Monday, Wednesday and Friday. On Sunday evening:

1. Copy last Tuesday (a good day) onto this Tuesday and Thursday.
2. Add your "Dialysis-day lunch" saved meal to Monday, Wednesday and Friday.
3. Check Saturday and Sunday on **Plan**: before the long gap, potassium, sodium and fluid add up across
   both days ([Dialysis days](../eat/dialysis-days.md)).
4. Open the shopping list and go.

## If something goes wrong

- **Planned food is counted as eaten.** It is not: eaten totals and alerts use eaten entries only; the
  gray "if you eat what's planned" line and the lighter bar show the plan.
- **The shopping list is empty.** It lists **planned** entries only, for the week on screen.
- **Send to my list app is missing.** The person who runs your server has not turned it on, or you have not set it up in
  **Settings** → **Shopping list app**. **Test** says what is wrong: the address, the key, or an address the server may not reach.
- **Open in Instacart is missing.** The person who runs your server has not turned it on. If it says Instacart did not accept
  the key, tell them: the key is theirs, not yours.
- **An imported recipe matched the wrong food.** Pick another suggestion or search for the right one before you save. After
  saving, change it like any saved meal.
- **I added a plan by mistake.** Tap **Undo** in the sheet, or use **Plan several days… → Clear planned days…**
  for those days. Food you ate and planned low treatments stay.
- **A saved meal shows a hidden food.** You deleted that food; the meal still works with the stored
  numbers.

## Related pages

- [Logging food](logging.md) · [Meal guidance](guidance.md) · [Reports for your care team](reports-for-your-team.md)
- [Sample menus](../eat/menus/index.md) · [Grocery lists](../eat/grocery-lists.md) · [Recipes](../eat/recipes/index.md) ·
  [Carb counting](../eat/carb-counting.md)

## Sources

- [Project architecture contract][ARCH], v0.2: planned entries, saved meals, copy day, shopping list; planning several days.
- [Design note 08][NOTE08]: the sample menus; [design note 06][NOTE06]: the plan builder (v0.3); [design note 25][NOTE25]: the
  Care team; [design note 29][NOTE29]: the Caregiver, saved meals and suggestions; [design note 30][NOTE30]: importing a recipe
  and sending the list to your own list app; [design note 33][NOTE33] and the [Instacart Developer Platform][INSTACART-IDP]:
  opening the list at Instacart.
- [schema.org NutritionInformation][SCHEMA-NUTRITION]: recipe pages have no standard place for potassium or phosphorus.
- [USDA FoodData Central][FDC]: the food list behind the app and the menus.
- [KDOQI 2020 nutrition guideline][Q20]; [ADA Standards of Care 2026, section 5][A26-5], Rec 5.28.
- [KDIGO 2024 CKD guideline][K24], [DaVita: hemodialysis fluid intake][DG23] and [JBDS 2022][JBDS22]: no separate daily
  targets for dialysis days.
