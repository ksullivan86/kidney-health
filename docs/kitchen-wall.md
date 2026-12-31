# Connect a Kitchen Wall

Kitchen Wall is a screen in the kitchen. It can show a household's pantry, meal plan and menu, add to the pantry, and mark a planned meal
cooked so its food comes out of the pantry. This page is for the person who sets it up and for whoever builds the wall's side.
The plan behind it is [design note 44](dev/research/44-kitchen-wall-link.md).

The menu is the dishes people can pick from, by what the pantry has: ready to make, missing one or two things, or a shop first.
Each person decides whether their saved meals and recipes are on it, with **Show my recipes on the menu** in **Settings →
Household**. It starts on for the person who made the household and off for everyone else.

The wall never sees anyone's food log, profile, lab results or notes, and it writes to no one's log. Each person still logs what
they ate in their own app.

## Turn it on

1. The admin turns on **Let households connect a Kitchen Wall** in **Server administration → Server settings**, or sets
   `KITCHEN_ENABLED=true`. It is off by default.
2. Someone starts a household in **Settings → Household** and invites the people they live with.
3. Someone in the household opens **Settings → Household → Kitchen Wall**, gives the token a name and taps **Make a token**.
   Leave **Let it change the pantry and plan** checked unless the wall should only show things.
4. Copy the token and the server address into Kitchen Wall's settings. The token is shown once. Only its fingerprint is kept.

To stop a wall, anyone in the household taps **Remove** next to its token. It stops at once. A household can have 5 tokens.

A token stops working when the person who made it leaves the household, or when the household ends. Someone still in it can make a new
one. A token set up on the server (below) belongs to nobody, so it keeps working.

## Set it up on the server instead

If both apps get their settings from a secret store (such as Infisical), the operator can make the token once and give the same
value to both. Nobody has to make a token in Settings.

1. Make a token: `python3 -c "import secrets; print('khk_' + secrets.token_urlsafe(32))"`.
2. Give kidney-health these settings:

   | Setting | What it does |
   |---|---|
   | `KITCHEN_ENABLED=true` | Turns Kitchen Wall on. |
   | `KITCHEN_WALL_TOKEN_FILE` | A file holding the token. Only a file: `KITCHEN_WALL_TOKEN` is refused. |
   | `KITCHEN_WALL_HOUSEHOLD` | The household's name, as in Settings → Household. Leave it out if there is only one household. |
   | `KITCHEN_WALL_CAN_CHANGE=true` | Lets the wall change the pantry and plan. Without it the wall can only read. |

3. Give the same token to Kitchen Wall, under whatever name it reads it from.

The household still has to exist: someone makes it in **Settings → Household**. The token works from then on, with no restart.
Until then the server logs why it does not work yet.

The token shows in **Settings → Household → Kitchen Wall** as "Set by the server". Nobody can remove it there, and it does
not count toward the 5. To change it, put a new token in the file and restart: the old one stops working. To end it, remove the
setting and restart.

## For the wall's side

Send every request with `Authorization: Bearer khk_…` and nothing else: no cookie, no `Origin` header. A request with an `Origin`
header is refused (`403`), so call the server from the wall's own server, not from a browser page. Every answer has
`Cache-Control: no-store`.

All paths are under `/push/v1/kitchen/`. The bodies and answers are the same as the app's own routes, which the
[API reference](api/README.md) describes in full.

| Method and path | What it does | Same as |
|---|---|---|
| `GET about` | The household's name, whether the token may change things (`can_change`), `locations`, the units and the API version. Use it to test a token. | |
| `GET pantry` | The household's pantry. | `GET /api/pantry` |
| `POST pantry` | Add an item. | `POST /api/pantry` |
| `PUT pantry/{id}` | Change an item. | `PUT /api/pantry/{id}` |
| `DELETE pantry/{id}` | Remove an item. | `DELETE /api/pantry/{id}` |
| `POST pantry/use` | Take grams of foods out of stock. | `POST /api/pantry/use` |
| `GET plan?start=&end=` | The meal plan for up to 62 days. | `GET /api/household/plan` |
| `POST plan` | Plan a food, a saved meal or a dish on the menu for a day and meal. | `POST /api/household/plan` |
| `PUT plan/{id}` | Move or change a planned meal. | `PUT /api/household/plan/{id}` |
| `DELETE plan/{id}` | Remove a planned meal. | `DELETE /api/household/plan/{id}` |
| `POST plan/cooked` | `{"date", "meal", "home_id"?}`: mark that meal cooked and take its grams out of the pantry. | `POST /api/household/plan/cooked` |
| `GET homes` | The household's locations, in order. The first is the main one. | `GET /api/household/homes` |
| `GET menu` | The dishes people of the household show, by what the pantry has. | |
| `GET menu/{meal_id}/photo` | A dish's photo: `{"jpeg": base64, "sha"}`. | `GET /api/meals/{id}/photo` |
| `GET changes?after=&limit=` | What changed in the pantry and the plan since the last read. | |

Things to know:

* **Locations.** A household is the people. A location is a place they cook in, such as Home, Lake or an address, and is called `home`
  in the API. Each pantry item has `home_id` and `home`; `GET pantry?home_id=` lists one location. `POST pantry/use`, `POST plan/cooked`
  and `GET menu` take an optional `home_id`: the location whose pantry is meant. Without it, it is the main one. Food is never taken from
  another location. Send it only when `GET about` has `"locations": true` (0.64); an older server answers `400`. Locations are added in the
  app and are not in `changes`: read them again when you refresh.
* **No schedule.** Until 0.63 a household could set where it was on which days. That is gone. `today` in `GET homes` is always null, and
  `GET days` always answers `{"days": []}`, so that an older Kitchen Wall keeps working.
* **Menu.** Each dish has `meal_id`, `name`, `by` (whose recipe), `meal_hint`, `ingredients`, `servings_made`, `steps`,
  `source_url`, a `picture` to draw (`plate`, `bowl`, `smoothie` or `oats-jar`) and `photo`, which changes when the photo does.
  `group` is `ready`, `few` (one or two things missing, and at most half of the dish) or `shop`, and `missing` names what is not
  there. The pantry is the one of `home_id`, or of the main location. With nothing in it, `has_pantry` is `false` and `group` is
  null. To plan a dish, send its `meal_id` to `POST plan`. The menu has no nutrition. It is not in `changes`: read it when someone
  opens it. A server from before the menu answers `404`.
* **Units.** A pantry item has `unit`: `g`, `ml` or `pcs`. `pack_g` and `open_g` count that unit. Only `g` items come out of stock
  by weight; change the others with `PUT pantry/{id}`.
* **Cooked.** A planned food takes its servings times the food's serving in grams. A planned saved meal takes each of its foods,
  scaled by the planned servings. It works once: a second call for the same meal answers `409`. Nothing planned is `404`.
  The answer has `cooked` (the planned rows) and `pantry`, which says what was used, what was not in the pantry, and what ran short.
* **Grocy.** The wall's changes stay in this server's pantry. They are never sent to anyone's own Grocy.
* **Read only.** A token without `can_change` gets `403` on every change.
* **Errors.** A missing, wrong or removed token, or Kitchen Wall turned off, is the same `401` with `WWW-Authenticate: Bearer`.
  Too many wrong tokens from one address get `429` with `Retry-After`. A row of another household is `404`.
* **Limits.** 600 requests an hour for each token. Read the pantry and plan once a minute at most.
* **Who it runs as.** Each request runs as one person in the household: the one who made the token. A
  token set on the server runs as whoever has been in it longest. The wall can add a food from the built-in list or one the household's
  pantry or plan already names, and a saved meal that is on the menu or already in the plan. Any other is `404`.
  Each change is in that person's activity list as "Kitchen Wall changed the pantry or meal plan".

## Keeping up with changes

Read the whole pantry and plan once, then ask `GET changes?after=<next>` about once a minute. People change the pantry in the app
too, so this is how the wall stays current.

```json
{"changes": [{"kind": "pantry", "id": 12, "op": "put", "row": {"id": 12, "name": "Rice", "…": "…"}},
             {"kind": "plan", "id": 7, "op": "delete"}],
 "next": "42", "more": false}
```

* `after` is the `next` of your last answer. Leave it out, or send `0`, to read everything.
* Each pantry item or planned meal comes once, as it is now, oldest change first. `put` has the row as `GET pantry` or `GET plan`
  shows it. `delete` means it is gone from the household: removed, or taken out when someone left.
* `limit` is 1 to 200 (default 200). When `more` is `true`, ask again with `next` right away.
* If the wall has not asked for 180 days, the answer is `410` with `{"resync": true}`: read everything again from `0`.
* Every read counts toward the 600 requests an hour.

## Reverse proxies

A proxy that lists the paths it passes on must also pass `/push/v1/kitchen/`.
