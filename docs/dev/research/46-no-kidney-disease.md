# 46. A person with no kidney disease, and the general edition

**Asked for by the owner, 2026-12-16.** Build the general app, Feed Me, now and keep both apps current. [Two apps](../two-apps.md)
says the kidney parts come out through a general rule pack (note 14, §2.2), built here first so both apps share it.

This note picks the smallest pack that works: **"no kidney disease" as a choice in the profile.** Kidney Health gets it too.
A household often has people without kidney disease who log food with the same app. Today the app gives them kidney targets
and kidney warnings, because every profile has a CKD stage (default 3b).

## 1. What a person sees

* **Profile → Kidney disease** has a new first choice: **No kidney disease.**
* With that choice:
  * Foods show no kidney warnings and no kidney colour (green, yellow, red). The warnings for carbs and lows stay, if the
    person has diabetes.
  * Suggested targets cover calories, protein, sodium and fluid only for people with kidney disease. For this person they
    cover calories and protein, and sodium from the US Dietary Guidelines. Potassium, phosphorus and fluid get goals from
    the Dietary Reference Intakes, not kidney limits, so the meal planner can aim for every nutrient. The person can change
    or clear any of them.
  * Lab results offer HbA1c and the blood tests a person with diabetes uses. Kidney tests stay reachable from "More tests".
  * AI helpers are told "no kidney disease". The kidney-only rules in the AI guard are not used for this person. The dose ban
    and the low-treatment rules stay, always.
  * Dialysis and transplant choices are hidden.
* **New profiles keep the current default** in Kidney Health (stage not chosen, treated as 3b).

## 2. The general edition

One constant, `brand.EDITION`, is `"kidney"` in Kidney Health and `"general"` in Feed Me. In the general edition:

* every profile is "No kidney disease", and the profile does not show the kidney choices;
* the phosphate-additive scan is off, and barcode results carry no kidney flags;
* the kidney lab results, kidney function and eGFR screens are hidden;
* the handbook's kidney pages are not built (Feed Me deletes them; `UPSTREAM.md` lists them).

Feed Me changes only that constant and deletes the kidney-only content. All logic stays shared, so merges stay simple.

## 3. Safety

* No dosing, anywhere. Lows are never blocked, delayed or warned against. Both hold for every choice and in both editions,
  and the safety tests run in both.
* Every new number is cited: sodium 2,300 mg a day (Dietary Guidelines for Americans 2020–2025, the limit for adults);
  protein 0.8 g per kg (Dietary Reference Intakes, RDA for adults). Calories use the EER equations already cited in note 05.
* "Not chosen" is not "none". A person who has not chosen keeps the kidney defaults, as today. Only a person who picks
  "No kidney disease", or the general edition, gets the general rules.

## 4. Steps

1. `CkdStage` takes `"none"`. No migration: the column has no check. Twins and vectors learn it.
2. Food warnings: `brand.EDITION` and a `kidney` switch on `food_warnings` and its twin. Without kidney rules there are no
   potassium, phosphorus, protein or "avoid" warnings; sodium and carbohydrate warnings stay, and so does the colour they
   give. A hypo treatment still never gets a carbohydrate warning. The general edition uses this by default. Passing the
   switch from each person's profile in Kidney Health comes next.
3. Targets: a "none" branch in `app/targets.py` and its twin, with the cited numbers above, and vectors.
4. Screens: the profile choice, labs lists, the dialysis and transplant fields.
5. AI: condition text and guard rules follow the choice.
6. `brand.EDITION` and what it switches off. Feed Me then sets it and deletes the kidney content.
   Done so far: food warnings (step 2), and the profile. In the general edition every profile reads as "No kidney disease"
   with no dialysis or transplant, kidney fields sent to `PUT /api/profile` are not saved, and the profile screen hides the
   kidney choices (`app/profile.py` `GENERAL_EDITION_PROFILE`, its twin in `js/mock/profile.js`).
   Lab results offer only HbA1c, and the kidney function card is hidden (`js/views/labs.js`).

Each step is its own pull request, with tests and vectors.
