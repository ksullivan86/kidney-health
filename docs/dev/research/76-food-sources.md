# 76 · Where food numbers come from, and the red Open Food Facts tag

The owner, 2026-12-31: "something to add for the food app setup, what data sources are enabled and explain what each one is good as the
the quality/ accuracy of the database. for open food facts the open food facts tag should be red for a warning it needs to be double
checked unless its one the user has confirmed in the past."

## The list of sources

One list (`js/views/food_sources.js`) says what is on, what each source is good for and how far to trust it.

* **iPhone and iPad app:** step 5 of 6 in the setup, after the server and the AI, because those decide what is on.
* **Web app:** once, right after an account is made.
* **Any time:** Settings → Food data → **What each food source is good for, and how accurate it is**.

The only switch in it is the one Open Food Facts already has.

## What it says, and why

Read on 2026-12-31.

| What the app says | Source |
|---|---|
| USDA's plain foods come from lab tests, studies and calculations | [FoodData Central, Data Documentation](https://fdc.nal.usda.gov/data-documentation/): Foundation Foods are "analytically derived"; SR Legacy is from analyses, calculations and published literature. |
| Food companies send the numbers for packaged foods | The same page: Branded Foods come from food labels. [Branded foods documentation](https://fdc.nal.usda.gov/GBFPD_Documentation/): the data providers "are therefore responsible for the data", and USDA standardizes how it is presented. |
| "Not listed" does not mean zero | The same branded foods page: a missing value "does not indicate a zero value". |
| Volunteers fill in Open Food Facts, and nobody promises it is right or complete | [Open Food Facts API introduction](https://openfoodfacts.github.io/openfoodfacts-server/api/): the data is "provided voluntarily by users", with "no assurances that the data is accurate, complete, or reliable". |
| US labels must show sodium and potassium, but not phosphorus | [Food lists](../../research/food-lists.md) and its sources (FDA's 2016 label rule, National Kidney Foundation). |
| AI estimates are a guess | They are the model's reading of a photo or of words. Nothing is measured. |

The app's own list has 900 foods. 894 are USDA records. The other 6 come from labels and Japan's food tables (`data/foods.json`).

## The tag

* **Open Food Facts: double check**, in red, on every food from there. It has words, so it does not depend on color.
* It shows in search, on a scanned food, in the pantry, recipes, saved meals, meal prep, cooking and the suggestions. Today's log does not
  show it: what is logged keeps its own numbers.
* **They match my label**, on the food, is the person's own check. The tag then says **Open Food Facts: checked**, and **Undo** takes it back.
* A check never fills in a number. The food still says which of sodium, potassium and phosphorus are not listed.
* A food the person corrected is their own food and has no red tag.
* Nothing is blocked. The food can be logged either way.

## How a check is kept

`food_checks` (schema step 79) has one row for each person and barcode, with the numbers that were checked (`mark`): the serving weight and
every nutrient, `-` for one that is not listed. If the product's numbers change, the mark no longer fits and the tag is red again.

One person's check says nothing to another, also in a household. The iPhone app keeps its checks on the device, trades them with the
server both ways, and puts them in the iCloud settings record. The newest one wins. That record has room for 200 KB, so only the newest
checks go there, up to 100 KB (roughly 300 to 500 foods). The others stay on the device and the server. The export has them (`food_checks`), and an import leaves
them out.

`GET` and `PUT /api/foods/checks` are in `app/food_checks.py`. The browser's twin is `js/engine/food_checks.js` and `js/mock/food_checks.js`.
A page asks for the checks at most once a minute, and only when it shows such a food.
