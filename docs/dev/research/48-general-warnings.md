# 48 · Warnings for everyone: the general edition's food warnings

| | |
|---|---|
| Status | Planned 2026-12-17. Not built. |
| Owner's words | "its ok to have to potassium badges and others but they dont need to directly used for kidney related use" "for the warning it shouldnt be based on kidney health, if there is any risk of repeat exposure in the diet you can give a warning for that if its a documented problem" (2026-12-16) |
| Who it is for | Feed Me, the general edition ([note 46](46-no-kidney-disease.md)). Kidney Health keeps its renal warnings unchanged. |
| Builds on | `food_warnings` and its twin `evaluateWarnings`, `brand.EDITION`, food flags, the day's alerts. |

## 1. The rule

In the general edition a food gets a warning only for a problem an official body documents for the general public, with the
source in the handbook bibliography. Nutrients without such a warning (potassium, phosphorus, protein, calcium) still show as
numbers and as optional goals (note 46, step "every nutrient as a goal"). Nothing here uses a kidney threshold.

## 2. Per serving: the Nutrition Facts "20 % rule"

FDA: "5% DV or less of a nutrient per serving is considered low. 20% DV or more ... is considered high" (FDA, *Lows and Highs:
Percent Daily Value*, current as of 2024-03-05). Daily Values (FDA, *Daily Value on the Nutrition and Supplement Facts Labels*):
sodium 2,300 mg, saturated fat 20 g, added sugars 50 g.

| Nutrient | High (20 % DV or more) | Source |
|---|---|---|
| Sodium | 460 mg or more a serving | FDA %DV; NASEM 2019 CDRR 2,300 mg a day |
| Saturated fat | 4 g or more a serving | FDA %DV; Dietary Guidelines 2025-2030: under 10 % of calories |
| Added sugars | 10 g or more a serving, when the food lists added sugars | FDA %DV; Dietary Guidelines 2025-2030: no meal over 10 g |

Only "high" is used: the FDA rule names low and high, not a middle level. The app has no added-sugars value today (it has total
sugars); that row waits until foods carry `added_sugar_g`.

Carbohydrate notes for people with diabetes stay as they are (carb choices, high glycaemic index), and only for a person whose
profile says they have diabetes. Low treatment is never warned against.

## 3. Repeat exposure: mercury in fish

FDA and EPA, *Advice about Eating Fish* (revised October 2021): for people who are or may become pregnant, who breastfeed, and
for children 1 to 11.

* **Choices to avoid** (highest mercury): king mackerel, marlin, orange roughy, shark, swordfish, tilefish from the Gulf of
  Mexico, bigeye tuna. A food flag `mercury_avoid`.
* **Good choices**: one serving a week. Bluefish, buffalofish, carp, Chilean sea bass, grouper, halibut, mahi mahi, monkfish,
  rockfish, sablefish, sheepshead, snapper, Spanish mackerel, striped bass (ocean), Atlantic tilefish, albacore tuna (canned or
  fresh), yellowfin tuna, weakfish, white croaker. A food flag `mercury_weekly`.
* **Best choices**: 2 to 3 servings a week in total. No warning.

How the app uses it:

* The flags are set on built-in foods by name, and on a scanned or USDA food when its name matches the list (like the additive
  check, `KH.additives`). A person can change the flag on their own foods.
* For a person whose profile says pregnant or breastfeeding, a `mercury_avoid` food gets a high warning: "Highest mercury. FDA
  and EPA advise avoiding it while pregnant or breastfeeding." For everyone else it is a plain note on the food.
* Repeat exposure: when a person logs or plans a second `mercury_weekly` serving in seven days, the day shows a note: "Second
  serving of a higher-mercury fish this week. FDA and EPA advise one a week while pregnant or breastfeeding, choosing from the
  best choices the rest of the week." Shown as a warning when pregnant or breastfeeding, as a note otherwise.
* Children: the app has no child profiles; the handbook page links the FDA chart for parents.

## 4. Not included, and why

* Potassium and phosphorus per serving: no general-public limit from food (NASEM 2019 set no UL for potassium; the phosphorus
  UL is 4,000 mg a day and food rarely comes near it).
* Protein: no UL (IOM 2005).
* Arsenic in rice: FDA's action level is for infant rice cereal, not adults' food. Revisit if FDA publishes advice for adults.
* Vitamin A from liver: a documented UL (IOM 2001, 3,000 µg retinol a day), but the app does not track vitamin A. Revisit if
  it does.

## 5. Build order

1. Rules: a general threshold table (`GENERAL_THRESHOLDS`, sodium and saturated fat), used when `brand.EDITION` is general, in
   `food_warnings` and its JS twin; vectors for both editions.
2. Flags `mercury_avoid` and `mercury_weekly`: the flag list, built-in foods, name matching for scanned and USDA foods, food
   editor.
3. The weekly mercury note in the day's alerts (server and demo twin), using the profile's pregnant or breastfeeding answer.
4. Handbook: a "Food warnings" page for Feed Me with the sources; Kidney Health's page unchanged.

## Sources

* FDA. Lows and Highs: Percent Daily Value on the Nutrition Facts Label. https://www.fda.gov/food/nutrition-facts-label/lows-and-highs-percent-daily-value-nutrition-facts-label
* FDA. Daily Value on the Nutrition and Supplement Facts Labels. https://www.fda.gov/food/nutrition-facts-label/daily-value-nutrition-and-supplement-facts-labels
* FDA and EPA. Advice about Eating Fish (revised October 2021). https://www.fda.gov/food/consumers/advice-about-eating-fish
* NASEM 2019. Dietary Reference Intakes for Sodium and Potassium (already NASEM19 in the handbook).
* USDA and HHS. Dietary Guidelines for Americans 2025-2030 (January 2026).
