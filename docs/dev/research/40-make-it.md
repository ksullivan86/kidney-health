# 40 · Make it: saved meals as a menu, made one ingredient at a time

| | |
|---|---|
| Status | Part 1 built 2026-12-09 (§3 to §6). Part 2 built ([note 41](41-pantry.md)); part 4 built ([note 42](42-recipe-apps.md)). Part 3 is planned. |
| Owner's words | "choosing a saved meal or custom smoothy to have something like a menu to where you can select it and then the app directs you to add each ingredient in the best order for making the item." "I want it to be graphical so we can add our own images of the items and maybe you can make some default picture images. think an online ordering app that has photos of the items." (2026-12-09) |
| Who it is for | Anyone who makes the same breakfast or smoothie most days and weighs it: overnight oats with a protein shake and berries, a blender smoothie. It saves building the meal and weighing each item by hand every night. |
| Builds on | Saved meals and recipes ([note 16](16-recipes-that-fit.md)), the kitchen scale (ARCHITECTURE "The kitchen scale"), photo checks (`app/imagecheck.py`, note 04 §9). |

## 1. What it does

The Add tab has **Make it**. It opens a menu of the person's saved meals, each a card with a picture and its calories and
protein. Tapping one shows the meal, its picture and its ingredients in the order to add them. **Start making** then shows one
ingredient at a time. With a kitchen scale the weight fills in when it holds still, and the scale goes back to zero for the
next ingredient, so everything is weighed in the same bowl. At the end the person checks what went in and logs it for today
(eaten) or tomorrow (planned).

## 2. Safety

* Nothing is logged until **Log it**. The amounts logged are what the person put in, or typed.
* A food for treating a low stays marked as one when logged this way (`resolve_purpose`, as with any saved meal).
* No new clinical numbers: calories and protein come from the foods, as everywhere else.

## 3. The order

`js/engine/make.js` sorts the ingredients by words in their names:

* **A smoothie or shake** (the meal's name says smoothie, shake, blend): liquid first, then soft things (yogurt, banana), nut
  butter and greens, powders, fruit, frozen things, ice last. A blender works best with the liquid at the bottom.
* **Everything else** (overnight oats, a jar, a bowl): dry things first (oats, chia, powder), then the liquid, then yogurt,
  fruit and toppings.

A food the words do not match goes in the middle. The person can move any ingredient up or down; that order is kept for the meal
(§4) and wins from then on. Foods added to the meal later follow in the app's order.

## 4. Data (schema step 40)

`meal_making(meal_id, user_id, photo, photo_sha, make_order_json, updated_at)`, one row per saved meal that has a photo or an
order. It is its own table so a photo or an order is not a change of the saved meal: no row version, no sync change. It goes
with the meal and with the account (`ON DELETE CASCADE`).

## 5. API

* Saved meals show `photo` (16 characters of the photo's SHA-256, or null), `make_order` (food ids, or null), and each item's
  `serving_g`.
* `GET`, `PUT`, `DELETE /api/meals/{id}/photo`. The photo is base64 JPEG inside JSON, so the demo, the iPhone app and the
  server answer the same route. The page redraws it at most 1024 px on the long side (no location or camera data). The server
  checks and rewrites it with `check_jpeg` and keeps at most 400 KB.
* `PUT /api/meals/{id}/make-order` `{"food_ids": [...] | null}`. Every id must be a food of the meal.
* `POST /api/meals/{id}/apply` takes `amounts`: the servings put in, one per item in the meal's own order; 0 or null leaves an
  item out. It replaces the saved amounts and `scale`.
* Someone else's saved meal is 404, as for every saved-meal route.

## 6. Pictures

26 drawings in `app/static/img/make/`, made for this app: common breakfast and smoothie ingredients, and a jar, a blender cup, a
bowl and a plate for meals. They load nothing from outside, are kept for offline use by the service worker and are copied into
the demo and the iPhone app. A person's own photo replaces the drawing of a meal.

Photos stay where they were added. The iPhone app's own saved meals keep theirs on the phone, and photos are not synced or
exported yet.

## 7. Later parts (planned with the owner, 2026-12-09)

2. **The pantry**, kept in the app so the person is not tied to one app, with optional links: Grocy (stock, amounts, opened,
   barcodes; it can also weigh a jar and take off the jar's own weight) and Tandoor's "on hand" mark. Making a meal takes what
   was used out of stock.
3. **Pantry setup from a photo**: the AI labels what it sees, then the app walks through each item (scan the barcode, weigh an
   opened one, or skip). Pantry photos go only to the person's local AI, because a shelf can show a prescription label with their
   name.
4. **Meals from recipe apps**: saved recipes from Mealie, Tandoor, KitchenOwl and Grocy in the Make it menu, each ingredient
   matched to a food and checked by the person, as recipe import does now.
