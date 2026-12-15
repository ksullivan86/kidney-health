# 41 · The pantry

The owner's wish (2026-12-09): know what is in the pantry, fridge and freezer, so making a meal can take what was used out of
stock, and so the person is not tied to one app. This is part 2 of the plan in [note 40 §7](40-make-it.md). Setting up the pantry
from a photo is part 3 (§8), and meals from recipe apps are part 4.

## 1. What the pantry holds

Each item is one thing on a shelf: a bag of oats, a carton of milk, a jar of peanut butter.

| Field | Meaning |
|---|---|
| `name` | What the person calls it. 1 to 120 characters. |
| `food_id` | The food it is, or null. Making a meal takes stock only from items that name a food. |
| `place` | `cupboard`, `fridge` or `freezer`. |
| `packs` | Unopened packs, a whole number from 0 to 999. |
| `pack_g` | Grams in one full pack, or null when not known. |
| `open_g` | Grams left in the open pack, or null when none is open. |
| `tare_g` | Grams the empty container weighs, or null. Used when an open pack is weighed. |
| `best_before` | A date, or null. |
| `barcode` | 8 to 14 digits, or null. |

Grams on hand (`on_hand_g`) is `packs × pack_g + open_g`. It is null when there are unopened packs of unknown size. Grams are
kept to 0.1 g.

The pantry holds no clinical numbers and changes no nutrition total. It only counts what is on the shelf.

The item editor keeps each opening separate. If Add, Save or Remove finishes after the person moved to another item,
its reply leaves the new draft in place. A failed earlier write is announced rather than left in an editor no longer shown.

## 2. Taking stock out

`POST /api/pantry/use` takes `{"items": [{"food_id": 12, "grams": 40}, …]}`. For each food:

1. The person's items for that food are used in this order: an open pack first, then the soonest best-before date, then the
   oldest item.
2. Grams come out of the open pack. When it runs out and there is an unopened pack of known size, that pack is opened.
3. An item with unopened packs of unknown size and no open pack is left as it is and counted under `unknown`.
4. When every item runs out, what could not be taken is reported as `short_g`. Stock never goes below 0.

The answer lists each item changed with the grams taken and the grams left. A food with no item is listed under `missing`. The
same steps run in the demo and the iPhone app (`js/engine/pantry.js`), checked against the server by
`tests/data/pantry_vectors.json`.

The Make it done screen offers **Take it out of the pantry** when any food of the meal is in the pantry. It is on by default and
takes stock only after the meal is logged or planned.

## 3. Weighing an open pack

With a kitchen scale, the edit screen has **Weigh it**. The person puts the open pack on the scale and the weight fills in once it
holds still. The open grams are that weight less `tare_g`. Without a scale, the person types the grams.

## 4. Whose pantry

Each person's pantry is their own, like the rest of their log: every query is scoped by `user.id` and someone else's item is 404.
A family that shares a kitchen can share stock through Grocy (§5). Paired both ways with a server, the iPhone app uses the
server's pantry; without a server it keeps its own on the phone.

The pantry is in the person's data export: `export.json` has `pantry` (the items as stored, oldest first, with the food's name)
and `pantry_links` (only `app` and `base_url`, never a key), and the archive has `pantry.csv`. The import brings the items back,
checked like `POST /api/pantry`. An item's food is found the way a log entry's is; when it cannot be, the item comes back
without its food and the answer lists it. On "Add to my existing data", an item with the same name, food, place, amounts, date
and barcode is left out. The Grocy fields (`link_app`, `link_id`, `link_unit`) are dropped: the Grocy link itself, with its key,
is not moved, and taking stock out of Grocy by a product id that may belong to another Grocy would change the wrong stock. The
cost is that **Bring in from Grocy** on the new server adds those products as new items rather than updating them. Links are
set up again by hand.

## 5. Links to other apps (parts 2b and 2c)

The person may link the pantry to Grocy and to Tandoor. Both use the same checked connection as the shopping list link
([note 30](30-list-sync-and-recipe-import.md)): the admin lists home addresses in `LIST_SYNC_ALLOWED_HOSTS`, plain `http` only
reaches those, redirects are refused, and the key is sealed and never shown again. Nothing about the person is sent, only item
names and amounts.

Checked against each project's own source on 2026-12-10:

* **Grocy** ([`grocy.openapi.json`](https://github.com/grocy/grocy/blob/master/grocy.openapi.json)).
  * **Bring stock in.** `GET /api/stock` lists `product_id`, `amount`, `amount_opened`, `best_before_date` and the product, with
    its stock unit `qu_id_stock`. `GET /api/objects/quantity_units` names the units, and `GET /api/objects/product_barcodes` gives
    barcodes. An amount in grams or kilograms becomes grams. Any other unit becomes a count of packs of unknown size. A Grocy
    item already brought in is updated, not added twice.
  * **Take used amounts out.** `POST /api/stock/products/{id}/consume` with `{"amount": …, "transaction_type": "consume",
    "exact_amount": true}` for items whose Grocy unit is grams. With `exact_amount`, Grocy treats the amount as the food itself,
    even for a product weighed with its container.
* **Tandoor** ([`cookbook/serializer.py`](https://github.com/TandoorRecipes/recipes/blob/develop/cookbook/serializer.py),
  [`cookbook/views/api.py`](https://github.com/TandoorRecipes/recipes/blob/develop/cookbook/views/api.py)).
  * **On hand.** `GET /api/food/?query=<name>` finds a food by name (paged, `results`). `PATCH /api/food/{id}/`
    `{"food_onhand": true|false}` sets whether it is on hand. Tandoor then leaves on-hand foods off its shopping list. Only an
    exact name match (ignoring case) is changed.

Neither link is tried against a real server here. Each request shape is pinned by a fake of each app in the tests.

## 6. Data (schema step 41)

`pantry_items(id, user_id → users ON DELETE CASCADE, name, food_id → foods ON DELETE SET NULL, place, packs, pack_g, open_g, tare_g,
best_before, barcode, link_app, link_id, created_at, updated_at)`. `link_app` and `link_id` name the Grocy product an item came
from. The same step adds `pantry_links(user_id, app, base_url, key_enc, key_id, last_test_at, last_test_error, last_sync_at,
created_at, updated_at)`, one row per person and app (`grocy` or `tandoor`), with the key sealed as the list app's key is.

## 7. API

Every route needs a signed-in person and is scoped to them.

* `GET /api/pantry` → `{"items": [...]}`, by place and then name.
* `POST /api/pantry` → the new item (201). `PUT /api/pantry/{id}` replaces an item. `DELETE /api/pantry/{id}` → 204.
* `POST /api/pantry/use` → `{"used": [...], "missing": [...], "unknown": [...], "short": [...]}`.

## 8. Setting up from a photo (part 3)

The owner's rule (2026-12-10): a photo of the pantry goes to the local AI only. A shelf can show a prescription label with a
name on it, and the app cannot take that out of a photo.

* **Where it goes.** `POST /api/vision/pantry` sends the photo to the shared provider that holds the role `local`, pinned to
  the private network (`app/ai/routing.py resolve_local_photo`). Never the cloud AI, never a person's own provider, and never
  as a fallback, whatever the photos route says. It follows the photos switch: when photos are off, so is this. The person
  agrees to send photos to that host (consent purpose `photos`), as for any photo.
* **What comes back.** The AI lists the foods and drinks it sees, each with a short search name, how many packs it sees and
  whether one is open. The prompt tells it to leave out medicines, anything with a pharmacy label and anything that is not food,
  and never to copy a name, address or number. It gives no weights and no nutrients. The app drops names that fail the text
  rules and repeats, and adds up to three of the person's own foods that match each search name. An item the AI was not sure
  of starts unticked.
* **What is kept.** Nothing. The answer is a list to walk through; no item is added without a tap. The activity row keeps the
  photo's fingerprint and counts only, never the answer (`keep_response=False`).
* **The walk-through** (`js/views/pantry.js`). The person says where the photo is of, takes it, and ticks what to add. Each
  ticked item then opens as a new item: "Item 2 of 5, from your photo", with the matching foods to tap, the packs seen, **Weigh
  it** for an open one, and **Read a barcode photo** (read on the device, never sent). **Add and next**, **Skip** or **Stop**.
* **The iPhone app.** Paired both ways with a server that offers it (`features.pantry_photo`), the phone sends the photo to the
  server's own route through the gateway, and nowhere else: not to the person's own AI key and not to Apple's model. The consent
  question is the server's. The matching foods are named by the phone's own foods of the same name and brand; one the phone does
  not have is left out, so an item is never linked to another food.
* **Not yet.** The demo, and the iPhone app with no server, do not offer it.
