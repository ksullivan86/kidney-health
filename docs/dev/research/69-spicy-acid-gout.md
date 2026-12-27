# 69 Spicy food, acidic food and gout

The owner, 2026-12-27: "in food preferences can we add spicy/ nonspicy and also non acidic or low acid. also maybe just diabetes we can
add gout".

**Gout is in Feed Me only** (the owner, 2026-12-27: "I wanted that in feedme only"). It was in the 0.58.0 code of Kidney Health by mistake and reached nobody. Its Profile does not
ask, `app/profile.py` neither keeps nor shows it (`GENERAL_ONLY_FIELDS`), and the empty column stays. The rules below stay in the shared
code for Feed Me.

## What it does

| Choice | Where | What changes |
|---|---|---|
| **Spicy food**: No preference, I like spicy food, Not spicy | Settings → Meal guidance → Your food preferences | "I like" adds 1 point to a food whose name says it is spicy. "Not spicy" leaves those foods out of suggestions. |
| **Acidic food**: No preference, Low acid, No acidic food | the same place | "Low acid" takes 1 point off an acidic food. "No acidic food" leaves those foods out of suggestions. |
| **Gout** (Feed Me only): No, Yes | Profile, next to Diabetes | "Yes" takes half a point off meat, organ meat, poultry and fish. Nothing is left out. |

What fits, swaps, plans, starter and usual meals, Ask and AI ideas all follow it, because they all use the same score and the same list of
foods to leave out. Search and the log do not change. Neither do meals the person saved.

## What always wins

* **Limits.** The points join the preference term, which is added after every limit on potassium, phosphorus, sodium, fluid and
  carbohydrate. A food that does not fit still does not fit. The term stays between −2.5 and +1.
* **A low.** A food for treating a low is never left out and never gets points. **Treating a low** reads no preference at all.
* **Targets.** Gout changes no target. It never lowers protein and never says to drink more: many people with kidney disease have a fluid
  limit or a protein target.
* **No medicine advice.** The app says nothing about gout medicines. The AI is told the same.

## What the evidence says, and who paid

The rule for a health number or a food list in this project: read who paid for it and what the authors declared. Company money, or not
being able to find out, keeps it out.

### Used

* **USDA and NIH: Database for the Purine Content of Foods, Release 3.0 (September 2026).** Two US government bodies paid for it and
  their staff made it. It says meat and organ meat have more purines than dairy, beans and vegetables. High-purine vegetables are not
  linked to gout. The studies that link food to gout only observe people, the certainty is low, and there is no US advice on how much
  purine to eat. It does not say to stop eating all meat and seafood.
* **FDA: Approximate pH of Foods and Food Products (April 2007).** A government list. **21 CFR 114.3** draws the line for an acid food at pH 4.6.

### Left out

| Source | Why |
|---|---|
| NICE gout guideline NG219 (2022) | It finds too little evidence for any one diet, which agrees with what we do. But its register lists gout drug company payments to an adviser and a member. |
| Major 2018 (BMJ), diet and urate | Authors declared money from several gout drug companies. |
| Zhang 2012, purines and gout attacks | Paid for by foundations that take company money. We could not find out how much. |
| American College of Rheumatology gout guideline 2020 | Authors with drug company ties. |
| American College of Gastroenterology reflux guideline 2022 | Authors with drug and device company ties. It calls the advice on trigger foods low quality. |
| Reddy 2016, pH of drinks | We could not confirm who paid for it. |

## Gout: why one small step for all meat and fish

We looked for a fair way to treat some meats differently and did not find one. In the USDA data, cooked beef liver has 211 mg of purines
in 100 g, cooked chicken breast 369, cooked salmon 172, canned sardines 399 and cooked shrimp 85. Older tables put roast chicken at half that.
So the app has no purine number for a food and never shows one. It moves the whole group down by half a point.

Half a point is the size of "planned but not eaten". A person with kidney disease on dialysis needs protein, so a bigger step could do harm.
Beans, vegetables, eggs and dairy do not move. Sugary drinks are also linked to gout, but they treat lows, so the app leaves them alone.
Alcohol is never suggested to anyone.

## Acidic food: what counts

A food counts when the middle of the FDA's range is 4.6 or below. Some examples:

| Counts | FDA range | Does not count | FDA range |
|---|---|---|---|
| Lemon juice | 2.00–2.60 | Banana | 4.50–5.20 |
| Vinegar | 2.40–3.40 | Buttermilk | 4.41–4.83 |
| Pineapple | 3.20–4.00 | Soy sauce | 4.40–5.40 |
| Apple | 3.30–4.00 | Tomato soup | 4.62 |
| Orange | 3.69–4.34 | | |
| Tomato | 4.30–4.90 | | |
| Cream cheese | 4.10–4.79 | | |

* Tomato has a middle of exactly 4.6 and counts.
* Salsa, marinara, spaghetti sauce, vinaigrette and lemonade count because they are made from foods on the list.
* **Coffee, soda, wine, kiwi and sports drinks are not on the list.** The app does not judge them, and the screen says so.
* The app goes by the food's name, so a dish with tomato in it that does not say so is missed.

This is about taste and the stomach. It is not the "acid load" kidney teams talk about, which is about what the body makes from food after
eating it. Fruit is acidic here, yet eating more fruit and vegetables lowers the acid load. The handbook page on bicarbonate covers that.

## Spicy food: what counts

Words in the name: chili, jalapeño, salsa, curry, kimchi, hot sauce and others (`_SPICY` in `app/guidance/pattern.py`). "Mild" in the name
clears it. There is no measure of heat behind this, and the screen says so.

## Where it is kept

* `guidance.spice` (`any`, `like`, `none`) and `guidance.acid` (`any`, `less`, `none`) are settings of the person. They sync, iCloud included.
* `gout` is in the profile (`user_profiles.gout`, schema step 75). It is health information, so it never goes to iCloud. It is not shown to
  the care team.
* AI meal features and Ask are told, in the same sentence as the other preferences. That is new information about the person, so the
  Profile screen, [ai.md](../../ai.md) and [privacy.md](../../privacy.md) say it.

An older server ignores `gout` and does not know the two settings. The iPhone app leaves the settings out while they are at "No preference".

## Not built

* A way to mark one food as spicy or acidic by hand. **Not for me** and **Less often** already do that job for a food.
* Reading ingredient lists. Most foods in the list have none.
