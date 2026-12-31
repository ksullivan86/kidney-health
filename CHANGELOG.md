# Changelog

All notable changes to this project, written for the people who run it. Dates are UTC. The project
follows [semantic versioning](https://semver.org/) from 0.3.0 on; until then minor versions could change
the API. Security fixes are released as patch versions of the newest minor version
([SECURITY.md](SECURITY.md#supported-versions)).

## 0.73.0 — 2026-12-31

See where your food numbers come from, and which ones to double check.

### Upgrading from 0.72 (read this first)

There is no schema step. Change the image tag to `:0.73` and start it.

### Upgrading from 0.72 (read this first)

Schema step 79 adds one small, empty table. Going back to 0.72 works: it leaves the table alone, and no
food is lost. Install the new iPhone app too: it sends the foods you
checked to your server.

### Added

* **Setup shows your food sources.** It says which are on, what each is good for and how accurate it is. You can read it again in
  Settings, under Food data.
* **Open Food Facts foods have a red tag: "double check".** Volunteers fill in that list, so its numbers can be wrong. Compare the food with
  the label and tap "They match my label". The tag stays off for that food unless its numbers change.

## 0.72.0 — 2026-12-31

The screens now use American words.

### Upgrading from 0.71 (read this first)

There is no schema step. Change the image tag to `:0.72` and start it.

### Changed

* **American wording in the app, the handbook and the docs.** You "check" a box instead of ticking it, and it is "color", "canceled", "favorite" and
  "centimeters". The best-before date in the pantry reads "Dec 31, 2026".

## 0.71.0 — 2026-12-31

The same target on every screen.

### Upgrading from 0.70 (read this first)

There is no schema step. Change the image tag to `:0.71` and start it.

### Fixed

* **Plan and Trends use the day's own targets.** On a more active day, Today showed one target and Plan and Trends another. Now a day has the same target on
  every screen, and "days over" on Trends, Today and the page for your visit counts each day against its own. Averages still compare with your
  usual targets.
* **Plan several days** plans each day against that day's own targets. It used the first day's for all of them.
* **Ask** checks a meal against the same targets as Today.
* **iPhone app.** Targets that change on another device, such as for an active day, show up with the next sync. It could take 15 minutes.
* **A target to reach** ("at least") was missing from the day in a menu link and from a day shared with your Care team. It is there now.
* The line under meal ideas says so when the day's targets differ from the usual ones in your profile.

## 0.70.0 — 2026-12-31

Kitchen Wall follows who is in the household more closely.

### Upgrading from 0.69 (read this first)

There is no schema step. Change the image tag to `:0.70` and start it. Going back to 0.69 works.

If someone who made a Kitchen Wall token has left your household, that token stops working. Make a new one in **Settings → Household → Kitchen
Wall**. A token set up on the server is not affected.

### Changed

* **A Kitchen Wall token ends when the person who made it leaves the household.** The app says so before you leave.
* **Kitchen Wall can add only what the household shares.** That is a food from the built-in list, one the pantry or plan already names, or a saved
  meal on the menu or in the plan.

## 0.69.0 — 2026-12-30

The iPhone app keeps your pantry, shopping lists and meal prep the same on all your devices.

### Upgrading from 0.68 (read this first)

The database gets one new, empty table (schema step 78). Back up first, then change the image tag to `:0.69` and start it. The table is made at
the first start. Going back to 0.68 works.

### Added

* **iCloud sync for the kitchen.** With iCloud sync on, your pantry and its prices, shopping lists, batches, meal prep and pots are the same
  on your own iPhones and iPads, with no server. Two changes made at the same time are put together. Food taken on both devices comes
  off once each. Photos of pantry items go too. Update the app on every device.
* **The server's shopping lists in the iPhone app.** Connected to a server, the app now shows the same shopping lists as the web app, your
  household's included. With no signal you can still open them, tick and add; it is sent later. Needs this version on the server.

### Fixed

* Connected to a server, recipes in the iPhone app now look in the server's pantry. They looked in an empty one on the phone, and **Cooked
  it** could be refused.
* The same pantry sent to a server from two iPhones is added once.
* Connected to a server but with no signal, Pantry and Prep say that the server cannot be reached. They said the pantry was empty.
* Kitchen screens show what a sync brought without closing and opening them.

## 0.68.0 — 2026-12-30

Recipes from a link need less fixing by hand.

### Upgrading from 0.66 (read this first)

There is no schema step. Change the image tag to `:0.68` and start it.

### Changed

* **More ingredient lines are right without help.** On 740 recipes the app had never seen, 94 of 100 lines needed nothing. It was 91.
  About 70 foods were added, such as canned vegetables, paneer, whole milk Greek yogurt and broth with no salt added.
* **A line without an amount no longer asks**, such as "white rice" to serve with a chili. It is left out, and the row says so. Meat and
  fish are still asked about.

### Fixed

* A can of beans or corn is counted without its liquid, however the recipe writes the size. "1 can (15 oz) black beans" was counted with it.
* Canned vegetables were counted as fresh ones, with far too little sodium.
* Broth "with no salt added" was counted with the salt of reduced sodium broth.
* A whole chicken was sometimes counted as chicken breast, and "2 tomatoes (or one can)" as canned tomatoes.

## 0.66.0 — 2026-12-30

Targets you change on another device show right away on every iPhone.

### Upgrading from 0.64 (read this first)

There is no schema step. Change the image tag to `:0.66` and start it.

### Fixed

* On an iPhone whose clock runs ahead, targets you changed on another device could stay hidden for a while. Now they show right away.

### Security

* Newer base images.

## 0.64.0 — 2026-12-27

Only your iPhone's location says where you are, and you can look into any location's pantry.

### Upgrading from 0.63 (read this first)

Schema step 77 runs by itself at the first start and changes nothing here: it is Feed Me's pantry activity, and the two apps share their
numbers. The API version is 3: `GET` and `PUT /api/household/days`, `today` in `GET /api/household/homes` and `date` in
`POST /api/pantry/use` are gone. An older Kitchen Wall keeps working.

Change the image tag to `:0.64` and start it.

### Changed

* **The "Where you are" schedule is gone** from Settings → Household. Nobody has to say which days they are where.
* **The iPhone app opens the pantry where you are.** Tap **Use my location** on the pantry page. At a place it does not know, it asks once
  which location that is. A web browser opens the main location's pantry.
* **Look into any location's pantry** with its button, in the web app and the iPhone app. It does not change where you are.
* **Food comes out of the pantry where you are when you cook or log it,** whatever day a meal was planned for. The screen says which pantry,
  and when you cook you can pick another. The household's menu can also be sorted by another location's pantry.
* **Clearer words.** A household is the people. A location is a place, such as Home, Lake or an address. A new household is called "Our
  household" until you name it.

### Fixed

* Changing the amount of a logged food puts it right in the pantry it came from, also when that is another location's.

## 0.63.0 — 2026-12-27

Logging a peptide again takes one tap, on Add.

### Upgrading from 0.62 (read this first)

There is no schema step. Change the image tag to `:0.63` and start it.

### Added

* **Add** has a **Peptides** card once you have logged one. **Log again** saves your last amount with the time now, and **Undo** takes it
  back. **Change** lets you edit it before you save.
* The sheet to log a peptide lists your earlier logs. Tap one to fill it in.
* **Edit** is beside a peptide you logged today, right on **Add**.

### Fixed

* **Blood sugar** and **Peptide** stayed hidden on Add until you had opened Today.

## 0.62.0 — 2026-12-27

The iPhone app gets updates again.

### Upgrading from 0.59 (read this first)

There is no schema step. Change the image tag to `:0.62` and start it.

### Fixed

* **New versions reach the iPhone app again.** Apple refused every build since 0.52.0, because one text of the Siri feature used the
  word "Siri". The text is changed. A release now also waits for Apple's answer and shows a refusal.
* **Checking an imported recipe shows the recipe's own units.** "1/2 teaspoon cumin" now says 0.5 teaspoons, not 0.5 servings. Foods
  without a spoon or cup amount show grams.

## 0.59.0 — 2026-12-27

Treating a low never sets off the day's carb alert.

### Upgrading from 0.58 (read this first)

Schema step 76 runs by itself at the first start and changes nothing here: it is Feed Me's weight goal, and the two apps share their
numbers. Back up first, as always. Coming from 0.57, read the notes of 0.58 below too.

Change the image tag to `:0.59` and start it.

### Changed

* From this version on, going back one version keeps the settings that version knows. Only the newer ones are left out.

### Fixed

* **Carbs and sugar that treated a low no longer cause an alert that the day is over its goal.** Meals already left them out. The day did not. The
  totals still count them, and so do the alerts for potassium, phosphorus, sodium and fluid.
* A kitchen scale reading that arrives at the moment the app looks no longer gets a time in the future.

## 0.58.0 — 2026-12-27

Tell the app if you like spicy food or want low acid.

### Upgrading from 0.57 (read this first)

Schema step 75 runs by itself at the first start. It adds one field that this app does not use; only Feed Me does. Back up
first, as always.

* **Do not go back to an older version unless you must.** It starts on this database, but for anyone who saved their Meal guidance
  settings in this version it uses the standard ones. **No grapefruit**, **Never suggest**, How I eat and the carbs for a low are then off
  or back to 15 g. Foods marked **Not for me** stay marked. Their own settings are back when you update again.

Change the image tag to `:0.58` and start it.

### Added

* **Spicy food** and **Acidic food** are in Settings → Meal guidance → Your food preferences. Pick **I like spicy food** or **Not spicy**, and
  **Low acid** or **No acidic food**. Meal ideas, swaps, day plans, Ask and AI ideas follow it.
* The app goes by the food's name. Acidic foods come from a list by the US Food and Drug Administration. Coffee and soda are not on
  that list, so the app does not judge them.
* Your limits still come first, and foods for treating a low never change. If you use AI for meal ideas or Ask, it is told what you picked.

## 0.57.0 — 2026-12-27

Admins can open Server administration from the iPhone app, and the app fills in your name when it can.

### Upgrading from 0.56 (read this first)

There is no schema step. Change the image tag to `:0.57` and start it.

### Added

* **Server administration in the iPhone and iPad app**, for admins only: the shield button at the top of the screen, and a button at the
  top of Settings. It opens your server's own page, where you sign in as on the web. The app needs to be connected to the server both
  ways, and the server needs this version.
* **Your name is filled in from your account.** A new account made through a sign-in service such as Authentik starts with the name
  that service has, in the account and in the profile. The app's setup shows it, and you can change it.

### Changed

* Name fields now ask for your name in the way that lets an iPhone offer it above the keyboard.
* Signing in returns you to the page you opened, also through a sign-in service.

## 0.56.0 — 2026-12-27

Settings now says how to join a household.

### Upgrading from 0.55 (read this first)

There is no schema step. Change the image tag to `:0.56` and start it.

### Changed

* **Settings → Household** is near the top, and first in the menu at the top. It starts with how to join one. **Look for an invite**
  checks at once. **Start a household** was called Make a household.
* If you are in a household already, it says how to move to another one.
* The pantry has **Join or start a household** for people who are not in one.

### Fixed

* The iPhone app hid Household when it was not connected to a server, or when the server was older than 0.53. It now says which one it is,
  with a button to connect or try again.

## 0.55.0 — 2026-12-27

Importing a recipe works again when a page holds something odd.

### Upgrading from 0.54 (read this first)

There is no schema step. Change the image tag to `:0.55` and start it.

### Fixed

* **A window no longer closes when you select text and let go of the mouse outside it.** This lost a recipe you were typing. Only a
  click that starts and ends outside the window closes it.
* **Importing a recipe no longer stops with "Internal Server Error".** Half an emoji in a recipe, or a page service that sent a damaged
  answer, stopped the whole import. Now one odd line stays open for you to fill in, and the rest is read. When a page cannot be read,
  the app says so and offers another way. The server's log has the reason.

## 0.54.0 — 2026-12-27

Recipes from a link or pasted ingredients need far less fixing by hand.

### Upgrading from 0.53 (read this first)

There is no schema step. Change the image tag to `:0.54` and start it.

### Added

* **The app fills in the food and the weight for most ingredient lines**, and opens only the lines it is not sure of. On 60 real
  recipes, the lines left to fix fell from 293 to 23 of about 790. On 105 recipes it had not seen before, 94 of 100 lines needed nothing.
* **AI can fill in the lines still open**, on your local AI first or a cloud AI if you allow it. It sees only those lines. It names the
  food and the weight, and the numbers still come from the app's food list. Those lines are marked **AI**.
* 432 cooking foods from USDA: raw meat and fish, dry pasta, rice and beans, flours, herbs, spices, sauces, cheeses and canned vegetables.
* When USDA does not list a food, the closest one is used and the row says so.
* Weights for cups, spoons, cloves, slices, cans and "1 medium", from USDA. Meat with bones is counted without them.

### Changed

* In food search, foods that only go into other food (raw beef, dry lentils) come after the ones you eat as they are,
  unless you type their name. The same holds for Siri, Ask, photos and Describe.
* "Salt to taste" and garnishes with no amount are left out, and the row says so.
* The link kept with a recipe no longer has a newsletter's tracking code in it.

### Fixed

* The recipe sheet no longer shows two scroll bars.
* A food that shares only one word with the recipe is no longer chosen for you.

## 0.53.0 — 2026-12-27

A household belongs to everyone in it, inviting someone takes one tap, and the iPhone app can open the pantry of the home you are in.

### Upgrading from 0.52 (read this first)

Schema step 74 runs at the first start, so make a backup first. Then change the image tag to `:0.53` and start it. The step takes well
under a second.

* Everyone in a household is now equal. There is room for invites by name and for where a home is. Households, people, pantries and homes
  stay as they are.
* An older version still starts on this database. But there, anyone in a household can delete it or take someone else out, because
  everyone now counts as its owner.
* An iPhone app on an older version keeps working and syncing. Update it to get invites and the pantry by place.

### Added

* **Invite someone by name.** Settings → Household lists the people on your server. Tap **Invite**. They see it at the top of Today, in
  the web app and the iPhone app, and tap **Join** or **No thanks**. They can also get a notification or an email, if those are set up.
  Codes still work.
* **The pantry of the home you are in.** With two homes, the iPhone app can open the right pantry by itself. Turn it on with **I am here
  now** in Settings → Household. Your location stays on your phone, and you can always tap the other home.
* The iPhone app has all of Settings → Household except Kitchen Wall.
* Admins can take someone out of a household, and can turn off the list of names with `HOUSEHOLD_PEOPLE_LIST=false`.

### Changed

* **A household belongs to everyone in it.** Anyone can rename it, invite people and look after its homes and Kitchen Wall. Nobody can
  delete it or take another person out. You can always leave, and it ends when the last person leaves.
* A Kitchen Wall set up on the server keeps working when its household is renamed.
* The API version is 2: `PUT` and `DELETE /api/household/members/{id}` are gone.

## 0.52.0 — 2026-12-27

Log food with Siri, without touching the phone.

### Upgrading from 0.51 (read this first)

There is no schema step. Change the image tag to `:0.52` and start it.

### Added

* **Siri, hands free, in the iPhone app.** Log food, water, weight and blood pressure, add to the shopping list, ask what is left today, and
  undo, without opening the app. Say "Hey Siri, log food in Kidney Health". Siri says back what it saved and asks when it is not sure.
  **Settings → Siri** lists the phrases. Logging works while the phone is locked; hearing your log needs it unlocked.

## 0.51.0 — 2026-12-26

Recipes with a food the app does not know, and problem reports that are easier to send.

### Upgrading from 0.50 (read this first)

There is no schema step. Change the image tag to `:0.51` and start it.

### Added

* **No ingredient is a dead end.** When a recipe's food is not found, the search looks at USDA too, or you add the food from its
  label and it goes into the recipe. This works wherever you pick a food: importing or writing a recipe, Plan, Prep and Cook.
* In an imported recipe, type an amount in servings, grams or ounces, and add an ingredient the page left out.
* Paste a recipe link in Add's search and tap **Read the recipe**.
* **Up to 10 screenshots with a report**, instead of 3. If one does not go through, **Send the rest** tries only what is left.
* Admins can save all of a report's screenshots at once.
* **Check the numbers yourself.** A packaged food links to its own page at USDA and at Open Food Facts. Nothing is sent until you tap.
* **Your package says something else?** sits by the serving size of a packaged food. Makers change their packages, and USDA can still
  have the old label. Tap it and copy the numbers from yours.

### Fixed

* **When the iPhone app cannot connect, it says what to do.** Syncing, pulling down and **Report a problem** now name the address that did
  not answer, and say when iOS's **Local Network** switch is the cause. A report no longer tells you to pair a phone that is already
  paired. If the server refuses the app's pairing, it says to pair again.
* **A packaged food shows the brand on its package.** It showed the company that registered the barcode, such as "Morgan Wholesale
  Building Material, Co." on One Degree's oats. Foods you already have are put right at the first start.
* An imported recipe could not be saved when a checked line had no amount, and the button did not say so. It now says **Enter 1 amount**
  and takes you there.
* Cups and spoons now work for more foods, such as carrots, garlic and feta, with USDA's weight for a cup of each.
* "1 cup rice" in a recipe is dry rice, but the app counted a cup of cooked rice, which has about a third of the carbohydrate. It now
  asks how much it is cooked. Pasta, quinoa, lentils and other grains too. **Check the recipes you imported with these.**
* An amount such as "1.3333333730698 cups" reads "1 1/3 cups". Fresh dill no longer finds a dill pickle.

### Changed

* Imported ingredients match better. "Boneless, skinless chicken breasts" finds chicken breast, and stock finds broth. Fried and
  fast-food forms come last.
* Each report has one main button for the admin: **Send to GitHub**, which shows the exact text first. If GitHub is not set up,
  it is **Copy the report**, and the page says how to set it up in plain words.
* Links in the GitHub text lose everything after `?` or `#`, because that part can identify a person.

### API

* `POST /api/feedback/{id}/screenshots` adds one picture to your own report. `POST /api/feedback` still takes up to 3.

## 0.50.0 — 2026-12-26

Daily targets stay the same on your phone and on the web, and you can pull down to sync.

### Upgrading from 0.49 (read this first)

There is no schema step. Change the image tag to `:0.50` and start it.

### Added

* **Pull down to sync** in the iPhone and iPad app, at the top of any main screen. It says how it went. If your profile and targets could not
  come along, it says that and shows the button that helps.

### Fixed

* Targets saved on the web did not show in an app that was still open, and targets saved in the app did not show in an open browser tab,
  although both said they had synced. Both now show the new ones when you come back, open Profile or sync.
* If the same target was changed on two devices, saving asks before it replaces the other one. What you typed and have not saved stays.
* The app reads your targets on every sync. Before, it could skip them for five minutes and still say "Last synced" just now.
* "Last synced" in Settings no longer covers for targets that did not come. Profile says it too, with a **Sync now** button.
* Targets you changed on the phone while it was not connected to your server were replaced when you connected again. The app now asks
  which ones to keep.
* On a phone, the card that compares two versions broke long numbers over several lines.

## 0.49.0 — 2026-12-26

A min and a max for just the nutrients you choose.

### Upgrading from 0.48 (read this first)

There is no schema step. Change the image tag to `:0.49` and start it.

### Changed

* **Min/max** is now a button beside each nutrient in Profile → Daily targets, and it changes that nutrient only. It replaces the checkbox for all
  of them. Sodium, carbohydrate, calories, saturated fat, sugars and fiber have it too.
* It is on by itself where you saved a range. Turning it off keeps the number that matters, and a note says which one is removed when you save.
* Today shows both numbers for a range you set. Without kidney disease, a day between them says **On target**.

## 0.48.0 — 2026-12-26

Several years of health at a glance, everything Whoop and Withings kept, and a reminder for each peptide.

### Upgrading from 0.47 (read this first)

Schema steps 72 and 73 run at the first start, so make a backup first. Then change the image tag to `:0.48` and start it.

### Added

* **Health history** opens with several years on four cards: Body, Food, Sleep and recovery, and Activity. Each card opens its own charts.
  * **Food** shows what you eat most, and your calories by meal, time of day and weekday.
  * **Activity** shows calories burned next to calories eaten, strain, workouts by kind and heart rate zones.
  * **Sleep and recovery** shows sleep stages, sleep next to sleep needed, HRV, resting heart rate, blood oxygen and skin temperature.
  * **Body** shows weight, body fat, muscle, water, bone, blood pressure and pulse.
  * A table has the average of each year.
* **Whoop and Withings**: the server now fetches everything they kept, a little at a time in the background. You do not have to connect
  again. Steps and sleep from Withings are not fetched, because they need a new permission.
* **Peptides**: each one can have a reminder. It is off until you tick it, and it only says that it is time to log.

### Fixed

* The range buttons on Health history also changed the range on Trends, which could leave Trends with an error.

## 0.47.0 — 2026-12-26

A page for your whole health history, a log for peptides, and a better protein suggestion without kidney disease.

Kidney Health and Feed Me now share their version numbers, so this release skips 0.45 and 0.46.

### Upgrading from 0.44 (read this first)

Schema step 71 runs at the first start, so make a backup first. Then change the image tag to `:0.47` and start it.

### Changed

* **Suggest targets** no longer gives people without kidney disease the bare minimum of protein as their target. It suggests 15 % of calories
  (18 % after age 70), and you can pick the bare minimum, or more for strength training. The numbers for kidney disease did not change.
* A target is just a target: the boxes, the suggestions, Today and Trends show one number without min or max.
* **Set both a min and a max** in Profile → Daily targets gives two boxes for a nutrient, marked min and max. It is on if you saved a range of your own.
* An open page takes a new version by itself when you have not typed anything on it. A refresh used to show the old version once more.
* The setting for AI help with suggestions now says what it does. It is called **Let AI help pick from the suggestions**.

### Added

* **Health history**: a page to look closely at everything you recorded, over months and years. Open it from Trends or from
  **Last 7 days** on Today. It covers food, weight, blood pressure, blood sugar, Whoop's sleep and recovery, workouts, the Journal
  and lab results.
  * **Overview** shows what changed most and a small chart for each measure.
  * **One measure** shows its chart, average, direction, days of the week, a calendar, and what moved with it.
  * **Compare** puts two measures side by side and says if they move together.
  * **Before and after** shows what was different after a day you pick.
  * **One day** lists a day next to what is usual for you.
* **Peptides**: a log for a GLP-1 or any other peptide. Start from Profile → **Log a peptide**. After the first log it is on Today and Add.
  * Write the name, amount, unit, time, place and a note, and set how often you take it. Today shows the next date.
  * Health history gets a chart for each peptide, a dashed line at each first log and new amount, and averages for the days after a log.
  * It is a record. It never suggests an amount or how to mix one, it refuses insulin, and no AI reads it.

## 0.44.0 — 2026-12-26

One number for each target, and targets that rise on active days.

### Upgrading from 0.43 (read this first)

Schema step 70 runs at the first start, so make a backup first. Then change the image tag to `:0.44` and start it.

### Changed

* Each nutrient has one target number, marked min or max, instead of a lowest and a highest. A range you saved stays until you type a new number.
* **Add active-day calories to my target** moved from Settings to Profile → Daily targets and is now **Raise my targets on active days**.
  If you had it on, carbohydrate, protein, fat, saturated fat, sugars and fiber now rise together with calories. With kidney disease protein stays
  the same. Sodium, potassium, phosphorus, calcium, fluid and carbohydrate per meal never rise.

### Added

* No Whoop? Tap **I was more active today** on Today. It adds about 10 %, or about 20 % for **A lot more**, and you can take it back.

### Fixed

* **Suggest targets** leaves a target it says nothing about, such as fat, as you set it.
* The iPhone app asks your server for new Whoop days when you open Today, not only when you open Trends.

## 0.43.0 — 2026-12-26

Fat and more nutrients get a target, saving your profile no longer clears targets, and admins see the database's size.

### Upgrading from 0.42 (read this first)

No new schema step. Change the image tag to `:0.43` and start it.

### Fixed

* Saving Profile sends only what you changed. Before, a form that had not loaded, or an old copy on a phone, could clear all your daily targets.
* When your daily targets are gone and a copy of the database on the server still has them, Today and Profile show them with one button to
  put them back.

### Added

* Fat, saturated fat and sugars can have a daily target. Fat is always on Today, in the meal totals and in the week, with or without a target.
* Server administration shows how large the database is, pictures included, and how much room is left on that disk.

## 0.42.0 — 2026-12-26

Pantry items can have a photo.

### Upgrading from 0.41 (read this first)

Schema step 69 runs at the first start, so make a backup first. Then change the image tag to `:0.42` and start it. Product photos need `images.openfoodfacts.org:443` to be reachable from the
server. Without it everything else works.

### Added

* Tap the camera on a pantry item to take a photo of it, or use a saved one. Tap the photo to retake or remove it.
* With **Also use Open Food Facts** on, products with a barcode get their photo by themselves. With it off, that site is never asked.
* The photo shows in the pantry, and next to that food on Today, in food search, in Add food and on the shopping list.

## 0.41.0 — 2026-12-26

The iPhone app asks only the AIs you tick.

### Upgrading from 0.40 (read this first)

No new schema step. Change the image tag to `:0.41` and start it. If you change a value listed in `SETTINGS_INITIAL_ONLY`, the server now uses
it at the next start, unless an admin has chosen one in the app.

### Changed

* **Allow photos to go to a Hermes agent** is shown in Server administration only when a Hermes agent is set up. It does nothing otherwise.
* A first value from `SETTINGS_INITIAL_ONLY` that you change later is used at the next start, unless an admin has chosen one in the app.

### Fixed

* In the iPhone app, the AIs you tick on the recipe, meal ideas and Describe screens are the only ones asked. With only **This device** ticked, the
  server's AI was still asked first.

## 0.40.0 — 2026-12-26

Scanned US foods show every number from the label, and drinks are measured in mL and fl oz.

### Upgrading from 0.39 (read this first)

No new schema step. Change the image tag to `:0.40` and start it. A food you scanned before gets its missing numbers when you scan it again.

### Fixed

* The app uses the numbers for one serving that Open Food Facts copied from the label. It used to read only the ones for 100 g, so a shake
  had no sodium, potassium or calcium, and 2.1 g of fiber where the label says 2.
* When a whole serving's amount is in the per 100 g box, it is shown for one serving with a note to check it. It used to be left out.
* A drink shows mL and fl oz. An 11 fl oz shake read "325 g" and "11.46 oz". It also counts as fluid now, even when Open Food Facts files it
  under powders.
* When Open Food Facts lists two amounts of fat, carbohydrate or protein that do not agree, the app shows the one that fits the calories
  and asks you to check it. The Costco shake had 1 g of fat typed for the serving, and its label says 3 g.
* A food with no sodium or potassium listed says so, instead of a green tick.
* **Correct the numbers** shows the barcode without the extra zero at the front.

## 0.39.0 — 2026-12-26

Wrong numbers from Open Food Facts are caught, and USDA can be searched by name after a scan.

### Upgrading from 0.38 (read this first)

No new schema step. Change the image tag to `:0.39` and start it. At the first start the server checks the saved Open Food Facts foods and
leaves out numbers that look typed wrong. Your log and the foods you corrected stay as they are.

### Added

* When USDA does not have a barcode, **Find it in USDA by name** looks for the same product in another package. You check its numbers
  against your label and save it, and the next scan finds it. An Open Food Facts food has **Look for it in USDA by name**.

### Fixed

* US packaged foods show the numbers on the package. A shake with 160 calories on the front showed 158 or 159, because the app worked the
  serving out from rounded amounts for 100 g. A bottle or can from USDA also shows its real size, such as 340 mL for 11.5 fl oz. Foods you already scanned are put right at the first start. Your log stays as it is.
* Some Open Food Facts pages have a whole serving's potassium, calcium or sodium in the per 100 g box, so a 325 mL shake showed over three
  times the potassium on its label. Those numbers are now left out, and the food says why.
* Open Food Facts said 0 sodium for foods that list salt in their ingredients. Sodium is now "not listed" for them.

## 0.38.0 — 2026-12-26

Open Food Facts is used only when you pick it.

### Upgrading from 0.37 (read this first)

No new schema step. Change the image tag to `:0.38` and start it. At the first start the server takes Open Food Facts' numbers out of
foods that an older version saved with both sources mixed. Your log and the foods you corrected stay as they are. Install the newest
TestFlight build too. The first time it opens, Open Food Facts stays on only if both of the old switches in the iPhone app were on.

### Changed

* **Also use Open Food Facts** is one switch, at the top of Scan and first in Settings. It is the same switch in the web app and the
  iPhone app. The second one, under Keys and services, is gone.
* Off means never. A scan does not fall back to Open Food Facts, and foods saved from it are not offered in a scan or a search.

### Fixed

* The iPhone app's switch did not reach your server, so the server went on using Open Food Facts.
* Packaged foods saved by an older version showed numbers from USDA and Open Food Facts together, and a new scan never replaced them.
* When USDA does not have a barcode, or cannot be reached, the app now says which.

## 0.37.0 — 2026-12-26

Send the numbers you fixed to Open Food Facts, so the next person who scans that package gets them right.

### Upgrading from 0.36 (read this first)

No new schema step. Change the image tag to `:0.37` and start it. To offer sending, set `OFF_ACCOUNT_USER` and `OFF_ACCOUNT_PASSWORD_FILE`
([how](docs/barcode-and-photos.md#send-a-label-to-open-food-facts)). Without them nothing changes. Install the newest TestFlight build
to see the button in the iPhone app.

### Added

* **Send to Open Food Facts**, on a food you made or corrected that has a barcode. You see each fact next to what is there now, pick what
  to send and confirm that you read it on the package. Nothing is sent by itself. Your name, notes and log never are.

### Fixed

* A zero no longer shows as "-0".

## 0.36.0 — 2026-12-26

Share a meal you logged with someone at home who is eating the same thing.

### Upgrading from 0.35 (read this first)

Schema step 68 runs at the first start. It adds one table. Back up first, then change the image tag to `:0.36` and start it.
Install the newest TestFlight build to share a meal from the iPhone app.

### Added

* **Share this meal**, under a meal on **Today**. Tick who in your household is eating it too. They get your foods with your corrected
  numbers, say how much they had, and add it with one tap. Nothing goes in their log until they do. Your notes, your targets, your
  other meals and food that treated a low are never shared. If your food came out of the pantry, their portion does too.

## 0.35.0 — 2026-12-26

You can add screenshots when you report a problem or suggest something.

### Upgrading from 0.34 (read this first)

Schema step 67 runs at the first start. It adds one table. Back up first, then change the image tag to `:0.35` and start it.
Install the newest TestFlight build to add screenshots from the iPhone app.

### Added

* **Add a screenshot** to a problem or an idea: up to three pictures you saved. Only you and the admins can open them. They are never on
  the list everyone sees and never sent to GitHub. They are deleted when the item is done or not planned, and you can delete one yourself.

### Fixed

* **Barcodes stay with USDA when it is slow.** One failed answer is tried again before Open Food Facts is used.
* If the iPhone app is newer than your server and the server still asks Open Food Facts first, the app now says so.
* The recipe editor shows the recipe's photo again. The browser had refused to show it.

## 0.34.0 — 2026-12-25

Meal prep can scan a food or use your pantry. The pantry can weigh what you took, check what is left, and follow what you log.

### Upgrading from 0.33 (read this first)

Schema step 66 runs at the first start. It adds a table and a column. Back up first, then change the image tag to `:0.34` and start it.
Install the newest TestFlight build too: the app needs it for the new pantry and meal prep screens.

### Added

* **Weigh what you took.** In the pantry, tap **Weigh** and pick **I took some**. The app works out the difference and logs it to the meal you
  pick. If it does not know what the empty box weighs, weigh the box before and after. When you add a food that is in your pantry, **Weigh
  the box instead** fills in the grams.
* **Check the amount.** Weigh a box to see if it holds what the app expects. If some is missing, log it, correct the pantry, or leave it.
* **What you log can come out of the pantry.** **Take it out of the pantry** is ticked when you add a food you have. If you change or delete
  the entry later, the pantry follows.
* **See the numbers before you add to the pantry.** The form shows the food's nutrition and where it comes from, with a way to pick another
  food. Scans, photos and receipts show one line for each food.
* **Meal prep can scan a food or take one from your pantry.** Put a prep together from several foods with no recipe. A scanned food is used
  right away, with no need to add it to the pantry first. **Cook together** has the same two buttons.

## 0.33.0 — 2026-12-25

Barcodes ask USDA first, any food's numbers can be corrected, and the pantry finds the kitchen scale.

### Upgrading from 0.32 (read this first)

No schema step: change the image tag to `:0.33` and start it. USDA lookups for barcodes are on when the server has a USDA key. Install the
newest TestFlight build too: the scanner and Bluetooth scale fixes are in the iPhone app.

### Added

* **Correct a food's numbers.** Tap **Not right? Correct the numbers** when you add a food, change an entry or edit a pantry item. It is
  saved as your own food. Scanning and searching find yours from then on.
* **Ignore barcodes** in the iPhone scanner, so you can take a photo of something that has a barcode on it.

### Changed

* **A photo answer names the AI that gave it**: Local AI, Cloud AI, your own AI or this device. Each other AI you ticked has its own
  **Try** button. If Cloud is off for photos, the screen says where to turn it on.
* **Barcodes ask USDA first.** Open Food Facts is now only the backup, for a product USDA does not have. A food from it shows a
  warning that it is not from USDA and can be wrong. The two are no longer mixed, so a number USDA does not list shows as unknown.
  Foods you scanned before move to the USDA version when you scan them again. Your log stays as it is.
* **A token that works is no longer held up by wrong sign-ins from the same address.** Wrong tokens still are.

### Fixed

* **The iPhone scanner reads only the barcode inside the white frame**, and waits until it has read the same number for a moment.
* **The pantry's Weigh finds the scale** the way adding a food does. It can take over from someone else, and it says what is wrong and
  offers **Try the scale** instead of waiting with no end.
* **The photo button always takes the photo**, even when a barcode is in view.
* **Short UPC-E codes are looked up as the full 12 digits everywhere.**
* **The iPhone app says when your server could not be asked** about a barcode, with **Try again** and **Use Open Food Facts**.

## 0.32.1 — 2026-12-25

Sign-in no longer locks when a token set by the server is used too early. No schema step: change the image and start it.

### Added

* **A fresh TestFlight build every month.** A test build stops opening after 90 days. The workflow now makes a new one on the 1st
  and tries again until the 7th if no Mac is free.

### Fixed

* **A token set by the server no longer blocks sign-in.** An assistant token for someone who had not signed in yet counted as a failed
  sign-in each time it was used. After 20, everyone at that address saw "Too many sign-in attempts from here". The Kitchen Wall's token
  did the same before its household was made. Both are still refused until they can work, but they no longer count. Wrong, revoked and
  expired tokens still do.

## 0.32.0 — 2026-12-24

The iPhone app does more with no server: Ask works, and iCloud keeps your own devices the same. You can reply to a note from your Care team,
hear about new ones, and suggest a food swap.

### Upgrading from 0.31 (read this first)

Back up `kidney.db`, change the image tag to `:0.32`, and start it. Schema steps 64 and 65 run at the first start. They add columns and
tables for replies to notes and for food swaps. Emails and notifications about new notes stay off until each person ticks them.

### Added

* **Reply to a note.** Tap **Reply** under a note from your Care team. Only the person who wrote it sees your answer. You can change it
  until they read it, and delete it any time. It works in the iPhone app too, once your server has this version. Schema step 64.
* **Hear about new notes.** In **Settings → Care team**, tick email, notifications or both. You get at most one of each a day. It says
  only that you have a new note. Both start off. Email needs `EMAIL_ENABLED`, and notifications need `REMINDERS_ENABLED`.
* **Suggest a food swap.** Someone who may suggest meals can now suggest another food for one you planned. Your plan changes only when
  you tap **Swap it**. Schema step 65.
* **Ask without a server.** On an iPhone, iPad or Mac, Ask now works with no server. It uses Apple's AI on the device, your own key from
  an AI company, or the address of an AI you run, which you type in **Keys and services**. It reads the log on your device, checks every
  answer the way the server does, and shows a card before it saves anything. Tick the AIs to use on the Ask screen.
* **iCloud sync, without a server.** Your food log, foods, saved meals, recipes, Journal notes and settings stay the same on your own
  iPhones and iPads. Turn it on in **Settings → This device → iCloud**, or during setup, on each device. Weight, blood pressure, lab
  results, symptoms, your profile, goals and **No grapefruit** stay on each device, because Apple does not let apps keep health information in iCloud.

### Fixed

* **AI on the iPhone for people without kidney disease.** Meal ideas, AI recipes and day plans always failed on your own key and on
  Apple's AI when the profile said no kidney disease.
* **What will be sent.** The sheet that asks before your own key is used now shows the request. It could not before.

## 0.31.0 — 2026-12-24

Meal prep and cooking together, recipes found on the web, and nutrition for any meal from a photo, on a list or not. Every page has
a **?** that explains it, recipes look better on a phone, and the app was checked twice for bugs and once for security.

### Upgrading from 0.30 (read this first)

Back up `kidney.db`, change the image tag to `:0.31`, and start it. Schema steps 60 to 63 run at the first start. They add the tables
for meal prep and cooking together, one column for the household's menu, and a new kind of reminder. If your server has a cloud AI, meal
photos can now use it, for people who pick Cloud. `AI_CLOUD_VISION_MODEL=off` keeps photos away from it. Finding recipes on the web is
off until you set `RECIPE_SEARCH_URL` and `RECIPE_IMPORT_ENABLED=true`.

### Added

* **What the house is cooking.** **Plan** now shows your household's meals for the week, the same plan a Kitchen Wall shows. Pick a dish
  by what the pantry has, tap **Mark cooked** to take its food out of the pantry, and **Log my share** to log what you ate. It works on an
  iPhone paired with your server too.
* **Recipes look better on a phone.** The photo fills the width. The name, stars, times and buttons come next, then **Ingredients**,
  **Steps** and **More**, one at a time. **Start cooking** now fills the whole screen. An iPad held upright shows foods and steps side by side.
* **The pantry shows what is ready to eat.** Batches and prepped containers are at the top of **Kitchen → Pantry**. Tap one to log it.
* **No grapefruit.** Some medicines do not mix with it. Tick **No grapefruit** in **Settings → Meal guidance** and suggestions leave it out.
* **Suggestions suit the meal.** Pasta and steak rank lower at breakfast, and cereal ranks lower at dinner, unless that is when you eat them.
* **More for meal prep.** Print a label for each container from a browser. Prep one food by itself, such as rice for the week. Add a
  **Meal prep** reminder in **Settings → Reminders**, also on the iPhone. Schema step 63 allows the new kind of reminder.
* **Batches and meal prep are in your export.** The import skips them, as it does shopping lists.
* **Vegetarian or pescatarian suggestions.** Pick **How I eat** in **Settings → Meal guidance**. What fits, swaps, plans and AI ideas then
  leave out meat, or meat and fish. The app goes by a food's name, so check labels. You can still log anything.
* **A menu for Kitchen Wall.** The wall can list the household's saved meals and recipes by what the pantry has, and plan one with a
  tap. It gets names, ingredients, steps and photos, and no nutrition. **Show my recipes on the menu** in **Settings → Household**
  is each person's own choice. It starts on for the household's owners and off for everyone else. Schema step 62 adds one column.
* **Cook together.** Several people in a household fill one pot, each from their own phone. Start it in **Kitchen → Prep** or from a
  recipe. Everyone sees what is still to add and who added what. The finished pot becomes a batch, and each person logs a bowl.
  Batches now show in **Kitchen → Prep** too.
* **One kitchen on the iPhone and the web.** An iPhone paired with your server now shows the server's batches, meal prep and pots, so
  people in one household can cook together from their iPhones. Batches already on the phone move to the server once.
* **Better on Android.** Share a recipe page from Chrome and it opens in **Kitchen**, ready to read. Weigh with a Bluetooth scale: connect
  it in **Settings → Kitchen scales**, also in Chrome or Edge on a computer. After a few visits the app offers an **Install app** button.
* **Meal prep.** **Kitchen → Prep** makes several containers of a recipe at once. Pick how many, and what goes in now and what waits
  for the day, such as the milk for overnight oats. **Weigh each container** takes you through them on a kitchen scale. The app
  counts what is left, puts one a day on your plan if you like, and **Eat one** logs it. A household shares the containers.
* **Find a recipe on the web.** Type what you want to cook in **Kitchen → Recipes → From the web, a link or text**, or in **Make it
  → Find on the web**, and tap a result. You check each ingredient before it is saved. You can ask the AI assistant to find one too.
  The server owner sets `RECIPE_SEARCH_URL` to a SearXNG server, and `RECIPE_READER_URL` to a Firecrawl server if they have one.
* **Read a page with AI.** When a page has no recipe data, the app offers **Read it with AI** and lets you pick which AI.
* **Add any meal from a photo, with its nutrition.** A dish that is not in your foods, such as a restaurant meal, now comes with
  an **AI estimate** of its calories and nutrients. You can change every number, and adding it saves it as one of your foods.
  **Describe a meal** does the same.
* **Estimate a dish from the search.** When a search does not find what you ate, tap **Estimate "…" with AI**.
* **How to use this page.** The **?** at the top of every page explains what you can do there. **Show me** takes you to each
  part and marks it. **Help for another page** has the rest. On a phone the ? is where the book was, and the handbook opens
  from its last button.
* **Add a menu photo to a meal photo.** Take a photo, pick a saved one or use a screenshot of the menu. The AI lists the dishes it can read, you tap
  the one you had, and it goes into **Tell the AI more** for you to check.
* **Make it has three groups and AI ideas.** Saved meals and recipes show as **Ready to make**, **Missing a few** or **Need to
  shop**, by what your pantry has. **AI ideas** makes new recipes from the foods you like, in the same three groups.

* **Weigh the whole box to see what is left.** Weigh a full, unopened box once and the app works out what the packaging weighs.
  After that, tap **Weigh** and put the box on the scale: the app says how much is left. After a snack it shows how much went, and
  **Save and log it** puts that in your log. You can type the weight if the scale is not connected.
* **Scanning adds the pack size.** A barcode or a photo fills in the grams in a full pack when it can. Items already in your
  pantry get it from their barcode when you open them.
* **Scan many things in a row into the pantry.** **Scan to add** keeps the camera open. In the iPhone app each barcode is counted
  as it is read, and **Take photo** adds a photo of something with no barcode without closing the camera. Tap **Done** when you
  have them all. In a browser the scanner opens again after each code.
* **Put many things in the fridge, cupboard or freezer at once.** Tick them, then tap **Fridge**, **Cupboard** or **Freezer**.
  **Add now** adds everything ticked in one go. A product already in your pantry gets the packs added to it.
* **Turn AIs on in Settings, pick for each screen.** Settings → AI features turns each AI on or off. A photo, Describe a meal,
  AI meal ideas, AI recipes and Ask show only the AIs that are on, and the ticks there are just for that screen. **Try another
  AI** offers each ticked AI and names the AI whose answer you see.
* **Weigh on the kitchen scale from a meal photo.** **Use the kitchen scale** puts the weight in **Tell the AI more**, even for
  a food not in your list yet.
* **The app opens on Add.** Add is the first tab and Today the second.
* **Pick any mix of AIs.** **This device**, **Local** and **Cloud** are each a tick of their own. With more than one, the first
  is asked and the next only when it can't answer. Every AI screen has its own ticks: photos, Describe a meal, AI meal ideas,
  AI recipes and Ask, in the iPhone app too.

### Changed

* **Meal photos are added as eaten,** not planned. Meals for a later day are still planned.
* **Photos can use the cloud AI set on the server** without a separate photo model. `AI_CLOUD_VISION_MODEL=off` keeps them away.
* **Pantry items find their own food.** You no longer link each item to a food by hand. A scanned product is its own food, a
  sure match from a photo is used, and an item you type picks the closest food from its name. You can still change it.
* **The AI switch has no Auto.** It showed only one of Auto, Local or Cloud. Now you tick the AIs you want instead.
* **Add has two cards.** **Plan a meal** holds Make it, Plan my day, AI meal ideas and Describe a meal. **Pantry** holds Add
  to pantry, which opens the camera first when the AI can read it, Open pantry and a pantry search.
* **New food is a walk through the pack.** Barcode, front of the pack, label, then check and save, one step at a time. A known
  barcode opens the food to log. **Type it all in instead** goes straight to the form.
* **Add your shopping from photos.** Take or pick many photos at once. They are read one at a time, each with Try again
  and Retake, then everything found is in one list with its photo, how sure the AI was and the close matches.

### Fixed

* **A phone with no connection.** The "Offline" badge pushed Settings off the edge of the screen, and part of every sheet with it. The
  whole header fits again. The light and dark switch steps aside while the badge shows. It is in **Settings → Preferences** too.
* **A new lab result and unsaved changes.** Profile now offers to review your suggested targets even while it holds changes you have not saved.
* **"null" on the AI quality card.** Server administration showed the word while AI was switched off.
* **Settings after making a household.** The homes list could fail to load the first time. It now loads.
* **Security audit.** Two weak packages were updated. A recipe page can no longer send the page reader on to a home address. A number
  too big for the database now gives "not found" instead of a server error.
* USDA foods, recipes and saved meals in the search results use the full width, and results come right under the search box.
  USDA foods that share only a word or two with a long search are left out.
* The server's table of which AI each feature uses fits a phone, and says once what is fixed in the server's settings file.
* **Suggested targets save without a kidney stage.** With "No kidney disease" chosen, **Suggest targets** then **Save profile**
  failed. Potassium, phosphorus and fluid also changed from amounts to reach into limits. They now have an "at least" and an
  "at most" box.
* **Sharing works without kidney disease.** The page of a person with "No kidney disease" failed to load for the people they
  share with. One row in Settings also showed the word "null".
* **The visit summary shows amounts to reach.** It said no target was set for goals such as protein or potassium.
* **No carbohydrate warning per meal without diabetes.** Adding a food could warn about a meal goal the app does not show.
* **Trends shows amounts to reach.** The period summary left out goals such as fiber. It now says how close you came and on how many days.
* **New food has its own AI ticks,** and reading the label no longer replaces the name read from the front of the pack.
* **A meal photo's answer scrolls into view** on a phone. Foods added as planned say so.
* **Pantry:** an item added by hand starts with one pack, not "None left", and **Unlink** shows only when a food is linked.
* **A recipe's name is at the top of its page** on phones and tablets.
* **Shopping:** peanut butter and cream of wheat are no longer under dairy.
* **A garlic clove is no longer the vegetable a meal is missing** in the meal ideas.
* **The header fits small phones** in the demo.
* **Add to pantry on the Add page opens the scanner again.** So does the Add to pantry shortcut on the iPhone.
* **Kitchen → Pantry has the same scanner as Add,** for many barcodes and photos in a row.
* **The Best before box fits the screen on an iPhone.** It ran off the right side and made the page slide.
* **A product you scan and also photograph is added once.**
* **Changing a pantry item in the iPhone app works.** Save, + and − said "item_id: Input should be a valid integer", and Remove
  did nothing. The same mistake stopped deleting a Care team note, answering a suggestion, opening a recipe from your recipe app
  and syncing a device from the iPhone. All of them reach your server now.
* **Add a menu photo works in the iPhone app.** The app refused to send it before.
* **Use AI features in the iPhone app shows on when your server's AI is on.** It no longer says the AI features are off on a
  device that can't run Apple's AI while your server's AI works.

## 0.30.0 — 2026-12-20

Receipts and prices, a recipe from a photo, and a Scan button that opens the camera straight away. One search on Add finds
everything. The admin picks which AIs each feature may use, and the iPhone and iPad setup starts with your server.

### Upgrading from 0.29 (read this first)

Back up `kidney.db`, change the image tag to `:0.30`, and start it. Schema step 59 runs at the first start and only adds the
food prices table. Nothing new is turned on for you. The new setting `AI_ROUTE_ALLOW` is optional: leave it unset and both
local and cloud AI stay allowed for every feature.

### Fixed

* **Ask knows what day it is.** It used to guess, so "what did I eat yesterday?" could look at a day months away. Ask is
  now told today's date and yesterday's.
* **The iPhone and iPad app use your server's AI even before you turn it on there.** Before, the app ignored the server's AI
  until AI was on for you on the server, so the Auto, Local and Cloud choice vanished, nothing could run, and Ask said your
  server had it off. Now **Use AI features** in the app turns it on on the server too.
* **Try another AI on a photo** offers only AIs that can read photos, and says why when one can't.
* **The iPad and Mac app say iPad or Mac**, not iPhone.

### Added

* **Retake** under a meal or label photo goes straight back to the camera.
* **Weigh a food on the kitchen scale** on a meal photo fills in that food's servings.
* **One search for everything.** The search box on Add finds foods, saved meals, recipes and pantry items, then USDA
  results once you stop typing. Each result is tagged with where it came from. The Search USDA button is gone.
* **The iPhone and iPad setup asks about your server first.** Connecting it brings your name and profile. Then come About
  you, backups and your other devices, and a step that explains each AI you can use, from the most private to the most
  accurate, and turns AI on only if you tap **Turn on AI**.
* **Pick which AIs each feature may use.** In **Server administration → AI providers**, each feature has a **Local AI** and a
  **Cloud AI** tick. Untick Cloud AI to keep a feature off the cloud for everyone. **Auto uses** says what a feature uses for
  people who have not picked an AI. In **Settings → AI features**, Auto now says what it means, and an AI your admin does not
  allow is not offered.
* **Feed Me says Health coach** where Kidney Health says Care team. Where advice means your clinicians, Feed Me says
  doctor.

* **Try another AI on a photo.** After a label or plate photo is read, you can read the same photo with the other AIs you may
  pick (On device, Local, Cloud), compare the answers and save the one you like.
* **Receipts and prices.** **Kitchen** → **Pantry** → **Add a receipt** reads a receipt photo, an invoice PDF or a pasted
  order email with your server's own AI. You check each line, then save the prices and, if you like, add the food to the
  pantry. Each pantry card shows the last price you paid. Only the local AI reads receipts, never a cloud AI. Schema step 59
  adds the prices table.
* **A recipe from a photo.** **Import a recipe** can read a photo of a cookbook page or a recipe card when your server's AI
  reads photos. The AI copies the ingredients and steps, and you check each line as for pasted ingredients.
* **Scan opens the camera straight away.** A barcode is read by itself. With AI on, **Meal photo** and **Label photo** on the
  same camera take a photo, and it is read at once. Tap the **X** to close the camera and use a saved photo instead.
  Receipts, recipes and the pantry have their own photo buttons in **Kitchen**, so adding a meal is not mixed up with the
  pantry.
* **Tell the AI more about a meal photo.** Under a meal photo, add what the photo can't show, such as "brown rice, I ate
  half", and tap **Read again**.
* **Siri and Home Screen shortcuts for the camera.** Touch and hold the app's icon for Scan food, Add a receipt, Scan a recipe
  and Add to the pantry. Siri and the Shortcuts app know them too, with Photo of my meal.
* **Ask can change a logged food.** Say "change yesterday's orange chicken to orange chicken sauce" and Ask shows a card
  with the entry before and after. Nothing changes until you press **Change**, and **Undo** puts the old food back. When
  you name no new amount, the entry keeps its weight.
* **On device, next to Auto, Local and Cloud.** In the iPhone and iPad app the AI switch adds **On device**, Apple's own AI,
  when the device has it. You can now pick Local or Cloud from the phone too.

### Changed

* **Undo AI work is always at the top of Ask.** It is greyed out until Ask saves something. It now covers everything Ask
  saved today, even after you leave Ask or start a new conversation. Signing out clears it.

* **Blood sugar is out of the way unless you use it.** Add shows it only when your profile has diabetes or you saved a
  reading. Anyone can start from Settings → Profile.
* **The sync badge is amber when a change waits for your choice.** Red now means only that something could not be saved.

## 0.29.0 — 2026-12-19

The Kitchen becomes its own section: recipes with a full editor and collections, cook mode that weighs on the kitchen scale,
shopping lists with Buy again, and a full pantry page. Also a recipe book, shopping lists, a blood sugar log, the iPad layout,
and Ask can put things on a list.

### Upgrading from 0.28 (read this first)

Back up `kidney.db`, change the image tag to `:0.29`, and start it. Schema steps 48 to 58 run at the first start. They only
add tables and columns, except step 58: clearing ticked shopping items now keeps them, off the list, for Buy again. Nothing
new is turned on for you.

### Added

* **The Kitchen is its own section.** It has a menu down the side on an iPad or a computer, and Back works between pages.
  * **Recipes** are cards with photos. Sort them, search them, and keep your own collections and a **Want to try** list.
  * **New recipe** and **Edit** open a full page for everything about a recipe: photo, description, times, tags, collections,
    the foods with sections and notes, the steps and your own notes.
  * **Cook mode** can weigh each food on the kitchen scale, one at a time, and ticks it off when the weight is right.
  * **Shopping** shows how much is in the cart, and offers **Buy again**, **Running low in the pantry** and **From a recipe**.
  * **Pantry** is a full page with **Use soon**, **Running low**, search, and buttons to add or take off a pack. The quick pantry
    stays on **Add**.
* **The app runs on iPad.** The iPhone app now also installs on iPad, turns any way and works in split view. It also runs
  on a Mac with Apple silicon, without Apple Health.
* **A recipe book.** **Kitchen** → **Recipes** has search, **Favourites**, **I can make** and your tags. Open a recipe to change
  the servings, see what your pantry has, put what you need on a list, and start a timer from any step that names a time.
  **Cook** shows one step at a time in big text, with the foods it uses. On an iPad the recipe opens like a cookbook, foods on
  the left and steps on the right, and cook mode fills the screen. **Cooked it** keeps the day and can take what it used out of the pantry.
* **Shopping lists.** **Kitchen** → **Shopping lists** keeps as many lists as you like. Each one is **Household**, which
  everyone in your household sees and adds to, or **Just me**. A household starts with one list per home, named after it.
  Adding the same thing twice joins the amounts. Rows sort by aisle, show who added them, and tick off as you shop. Ticked
  items can go straight into the pantry. **Add to my list** puts what the week's plan needs on the list, less what the pantry
  has. Removing anything asks first.
* **Ask can add to a shopping list.** Say "put milk and eggs on the Costco list" and Ask shows a card with the list and
  the items. Change or untick anything, then press **Add**. **Undo** takes them off again.
* **Undo AI work.** Ask has one button that undoes everything it saved in the conversation, newest first, after asking.
* **Every delete asks first.** Removing a pantry item, a meal photo, a batch, a reminder, a code, an invite, a link or a
  visit question now asks before it happens, like the other deletes already did.
* **Blood sugar log.** **Add → Blood sugar** records a reading in mg/dL or mmol/L, with when it was taken and a note. Each
  reading shows its range in words and colour: Very low, Low, In range, High or Very high. Trends shows a chart with the
  70 to 180 mg/dL band. The card only shows for people with diabetes in their profile or who have saved a reading. A low reading
  links to the handbook page on treating a low. The app never suggests a dose. The export and import carry the readings.
* **A Kitchen tab.** Your pantry, recipes and the week's shopping list are now together in **Kitchen**. The shopping list,
  **Import a recipe** and **Suggest recipes with AI** moved there from **Plan**, which has an **Open in Kitchen** button.
  **Trends** has no tab any more: open it with **See Trends** on **Today**.
* **Symptoms is now the Journal.** On Today you can write a note about your day, or say how your mood, energy and sleep
  were (Low or Poor, OK, Good). Symptoms are still there as one kind of entry. The visit summary lists symptoms only.
* **Left some.** On a logged food, tap **Left some** and weigh what you did not eat. It comes off the entry. If it is
  something else, like the fat off a steak, pick it from the food list and its own numbers come off. **Undo** puts it back.
* **All nutrient totals shows bars.** Every nutrient with a target or goal now gets the same bar as Daily status. The rest
  are listed under "No target set".
* **Fill in your profile from Apple Health.** In the iPhone app, Profile and the setup have **Fill in from Apple Health**. It
  reads your birth month, sex, height and latest weight once, shows them, and fills them in when you say so.
* **Scan QR codes on packs.** The scanner now also reads the QR and Data Matrix codes that carry a product number. It looks
  the number up like a barcode and never opens the link.
* **A clearer scanner.** The camera view has a frame, a moving line and an **X** to close it, with **Use a saved photo**
  right below. In the iPhone app a scanned code is looked up at once and the sheet says so.
* **"Quick add" is now "New food".** It is how you add a food the list does not have, from its label. It can use the kitchen
  scale: put the food on and the servings fill in from the serving weight.
* **Report a problem or suggest something.** Everyone can now send a problem or an idea from the speech-bubble button or the
  top of Settings. You see what you sent, its status and the reply. **Coming up** lists what the admin said yes to, and you can
  +1 it. Admins can turn an accepted item into a GitHub issue after reading the exact text (`GITHUB_ISSUES_TOKEN_FILE`,
  `GITHUB_ISSUES_REPO`).
* **Ask can pass on a problem or an idea.** Tell Ask something is wrong or what you wish the app did, and it can offer a
  card with the words to send. Change them if you like; nothing goes until you press **Send**. The iPhone app can send them
  too when it is paired with your server both ways.
* **Ask helps you decide what to eat.** Say "I feel like something savory" or "what's for lunch?" and Ask offers a few ideas
  that fit your day, with what you have in the pantry first. Pick one and Ask adds it to your plan, after you press Save.
  Outside AI apps get the same tools: `find_meals`, `get_pantry` and `add_idea`.
* **Ask plans your week.** Say "plan my week" and Ask makes a plan for up to 7 days with the app's planner. One card shows
  every day, and **Add to plan** puts it in your plan. Outside AI apps get `plan_days` and `add_plan`.
* **Ask makes up a dish from your pantry.** It picks foods you have, checks a serving with the app and saves it as a meal
  if you want to keep it. It can also find recipes in your linked recipe app by title.
* **Apple Health knows what was in a shake or burger.** The item is still one food named after the meal, and inside it each
  ingredient is listed with its own name and values.
* **A meal's photo shows beside it on Today.** When a saved meal has your photo, the item it logs shows it.
* **Saved meals are now "Meals & combos" on screen.** The buttons say **Add meal or combo** and **New meal or combo**.
* **A shake or a burger is one item.** Logging a saved meal, with **Make it** or **Add saved meal**, adds one item
  with the meal's name. Tap it on Today to see its ingredients. Apple Health gets one food with the meal's name.
* **Assistant tokens from the server.** For a family assistant, the admin can put one token per person in a folder
  (`ASSISTANT_TOKENS_DIR`). Nobody has to make one in Settings. [How](docs/assistant.md#tokens-from-the-server-for-a-family-assistant).
* **Add several foods from What fits now.** Tick the foods you want, then tap **Add chosen** or **Plan chosen**.
* **One switch for the AI: Auto, Local or Cloud.** When your server has both an AI at home and a cloud AI, the switch is at the
  top of Settings → AI features, on the photo and Describe a meal screens, and on Ask. It sets every feature at once. Lab
  report photos always stay local. Everyone has it now, not only the people an admin ticked. When Cloud is on, each screen
  says what its feature sends to the cloud: a photo goes as it is, Ask can look up your food log, and so on.
* **The iPhone app can send what you ate to Apple Health.** In the app's settings, **Send to Apple Health** has one switch per
  nutrient, all off at first. Food eaten in the last 7 days is sent with only the nutrients you turned on, and changes and
  deletions follow.

* **Arrange the Today page.** Tap **Arrange** at the top of Today to move cards up or down, or hide the ones you don't use.
  For example, Meal ideas can go first. **Reset** puts it back. The layout is saved on this device for each person. Meal ideas
  holds Treating a low, so it can move but can't be hidden.
* **Make it shows what you can make now.** With a pantry, the menu of saved meals starts with the ones you have everything
  for, then the ones that need shopping, each saying what it needs.
* **Ounces, pounds and cups.** When you add a food you can type the amount in oz or lb. Foods whose serving size gives a
  volume, such as drinks, also take mL, fl oz, cups, tablespoons and teaspoons. The amount fills in the grams, which is still
  what is saved.
* **More than one kitchen scale.** A server can have up to 5 scales, each with a name, such as a plate scale and a soup scale
  (`KITCHEN_SCALE_NAME`, `KITCHEN_SCALES`). When you open the scale, the app tries each one and lists only those that answer;
  if one answers, it is used with no question. **Settings → Kitchen scales** lists them, and in the iPhone app has the switch
  for its own Bluetooth.
* **Keys and services and Apple Health are at the top of Settings** in the iPhone app.
* **Food warnings for everyone.** In the general version of the app (Feed Me), food warnings no longer use kidney limits. A
  food is marked high in sodium from 460 mg a serving and in saturated fat from 4 g, the FDA's 20% Daily Value rule.
  Kidney Health's warnings do not change.
* **Homes.** A household can have more than one home, such as a house and a lake cabin, and each home has its own pantry.
  Say which home the household is at on each day; cooking a planned meal and taking food out of the pantry then use that
  home's food. Set it up in **Settings → Household**; the pantry then has a button for each home.
* **No kidney disease.** Family members without kidney disease can pick **No kidney disease** in their profile. Their
  suggested targets follow the general guidelines: sodium under 2300 mg, protein of at least 0.8 g per kg, and goals
  for potassium, phosphorus and fluid so the meal planner can aim for every nutrient. Food warnings and other screens follow in later releases.
* **Take the Arboleaf scale with you.** The iPhone app's own Bluetooth now works with the Arboleaf CK10A (and other QN-KS
  scales), not only the Half Decent Scale. Paired with a server, the app still uses the server's scale at home, and uses the
  scale directly when the server or its scale can't be reached, such as on a trip. It is on unless you turn it off in
  **Settings → Kitchen scales**; the iPhone asks to use Bluetooth the first time you tap **Use the kitchen scale**.

### Changed

* **Scan** on the Add screen is now the one button for the camera. When AI photos are on, it asks: barcode,
  nutrition label or plate photo. The separate label and plate buttons are gone.
* **Connecting the iPhone app is the first thing in Settings.** On the website, **iPhone app** is now the top card: tap
  **Connect the iPhone app** and scan the QR code. In the iPhone app, **Your server** is the first button in Settings.
* **"Connected devices" is now "Withings and Whoop"**, which is what it holds.
* **Quick add opens the camera.** The photo of the pack front and the label now open the camera straight away on a phone.
  **Or choose a saved photo** picks one from your photos instead.

* **The Bluetooth scale bridge has its own secret names.** `arboleaf-scale-bridge.yaml` now reads
  `kitchen_scale_wifi_ssid`, `kitchen_scale_wifi_password` and `kitchen_scale_ota_password`, so it can sit beside other
  ESPHome devices, such as in Home Assistant's ESPHome Builder. Add these three to your ESPHome `secrets.yaml`.
* **Settings → This device says how the iPhone is paired.** A phone paired to add only can't use the server's kitchen
  scale, AI or food services, and the page says how to pair it both ways.

### Fixed

* **iPhone setup moves on once you connect.** The "Your own server" step now notices when the phone is connected and says so,
  instead of asking again.
* **The scale says why it keeps connecting.** After 15 seconds it says that a scale held by a bridge needs that bridge set up on
  your server too. The Bluetooth message names the right app.
* **"Or in" box.** The amount box next to the unit is wide enough to type in again.
* **Feed Me** no longer calls a food "Kidney-friendly". It says "Nothing to watch".
* **Feed Me** no longer shows kidney wording on the sign-in page, in Profile's notes or under its home-screen icon, and its
  iPhone messages name Feed Me, not Kidney Health.
* **Feed Me** no longer assumes type 1 diabetes for someone who has not chosen. It reads as no diabetes until they pick a
  type in Profile, and the "CKD stage and diabetes type are not chosen" note is gone there.
* **Turn on AI** is now a button on the Add page. Before, the page only said AI was off and pointed at Settings.
* **A shared Bluetooth scale is freed when you leave the app.** The iPhone app now lets go of the scale as soon as you switch
  apps or lock the phone, so someone else can use it without you closing the app.
* **Feed Me's iPhone setup no longer asks about kidney disease.** It asked for CKD stage and dialysis, then threw the answers
  away. It now asks only your name and diabetes, and names Feed Me's server, not Kidney Health's.
* **A plate photo or described meal with a food that isn't in your list** no longer lets you tick it and then says "Tick at
  least one food". The food has a **Search for** button that opens Add with its name already typed.

* **"Allow weight and blood pressure" says what it did.** Apple shows its Health sheet only once, so a later tap seemed to do
  nothing. The iPhone app now says what it read, and where to change Health access.

* **The iPhone app no longer waits forever on "Connecting to the scale".** When the phone picked its own Bluetooth but the
  Wi-Fi bridge holds the scale, the app now moves to the server's scale after 8 seconds.

## 0.28.0 — 2026-12-15

Households and Kitchen Wall: share a pantry and a meal plan with the people you live with, and connect a Kitchen Wall to
them. Also Cook a batch, an Auto choice for the AI, one-press iPhone app setup, and adding foods from photos of the pack.

### Upgrading from 0.27 (read this first)

Back up `kidney.db`, change the image tag to `:0.28`, and start it. Schema steps 42 to 47 run at the first start. They only add
tables and columns. Nothing new is turned on for you: Kitchen Wall stays off until you set `KITCHEN_ENABLED=true`.

### Known limitations

* The scale bridges for the Arboleaf and serial scales have not been tried on real hardware.
* There is no screen in the app for the household meal plan yet. Kitchen Wall reads and writes it.

### Upgrading

* Schema step 42 runs at the first start. It adds one table for batches. Nothing that is there changes.
* Schema step 43 runs at the first start. It adds three tables for households and a column to the pantry and batches. Nothing
  that is there changes.
* Schema step 44 runs at the first start. It adds a unit to pantry items (every item you have is counted in grams) and a table for
  a household's meal plan.
* Schema step 45 runs at the first start. It adds one table for Kitchen Wall tokens. Nothing that is there changes.
* Schema step 46 runs at the first start. It adds two tables that record what changed in a household's pantry and meal plan, for
  its Kitchen Wall. Nothing that is there changes.
* Schema step 47 runs at the first start. It adds one column to Kitchen Wall tokens. Nothing that is there changes.
* `KITCHEN_ENABLED` is new and off by default. A reverse proxy that lists the paths it passes on must also pass `/push/v1/kitchen/`.

### Changed

* **Connecting the iPhone app is one press.** Settings → Account → Your data → Phone shortcuts has **Connect the iPhone app**.
  It makes the token and shows a QR code with this server's address and the token, so there is nothing to type. It is a token
  both ways when the server allows that. Making a token for the iPhone app no longer asks for your password again. A
  Shortcut token and an assistant token still do.
* **Profile shows when changes are not saved.** After you type in Profile or press **Suggest targets**, the **Save profile**
  button stays in view with the line "Your changes are not saved yet." Leaving Profile and coming back keeps what you typed.
  Before, it was put back to the saved values without a word.
* **The iPhone app says when your targets stay on the phone.** Profile and targets saved in the app reach the web app only
  when the phone is paired with a token for "The iPhone app, both ways". Without it, Profile in the app now says so and has
  a button to the phone settings.
* **One switch for the AI: Local, Cloud or Auto.** In **Server administration → AI providers** the new **All features** buttons
  set every AI feature at once. **Auto** asks the local AI first. The cloud AI is asked when the local AI cannot be reached,
  takes too long or has an error, or when its answer fails the app's checks. Before this, Auto did not cover a local AI that
  was down, and Ask could not use it. Ask moves to the cloud AI only when the local AI is down as a message starts.
  Lab report photos stay on the local AI. Every request to a cloud AI still has names, places, dates, phone numbers, emails
  and addresses replaced with labels first, and goes only for people who agreed to that cloud host.
* **Adding food takes fewer steps.** On **Add**, **Scan** sits next to the search box, and **What fits now** comes after the search
  and the buttons. A search with no match offers **Search USDA** for the same words, and the USDA sheet starts that search.
* **The pantry starts from a scan.** **Scan to add** reads a pack's barcode and fills in its name and food. A barcode already in
  the pantry adds one more pack. What is counted, the container's weight and the barcode are under **More**.
* **The iPhone app explains USDA and Apple Health.** USDA search in the app says which step is missing: pairing, a token both
  ways, or a USDA key on the server. The Health sheet in the app leads with the app's own Apple Health reading, and the export file
  is for older readings.
* **Long screens are easier to get around.** Today, Plan, Trends and Profile have a row of buttons under the header that jump to
  each part of the screen. On a phone the Settings sections are one row that stays in view. On **Today** the meal ideas and the
  day's meals now come right after the daily status, with symptoms and weight and blood pressure below them. A weight over your
  alarm, or a blood pressure reading with a note, is still named at the top.

### Added

* **Set up Kitchen Wall from the server.** `KITCHEN_WALL_TOKEN_FILE`, `KITCHEN_WALL_HOUSEHOLD` and `KITCHEN_WALL_CAN_CHANGE` give
  a household's Kitchen Wall token from a secret store, so the same value sets up both apps and nobody makes a token in Settings.
  It shows there as "Set by the server" and cannot be removed in the app. See [docs/kitchen-wall.md](docs/kitchen-wall.md).

* **Add a food that is in no database, from its pack.** A barcode that is not found, or a search with no match, now offers three
  short steps: a photo of the front for the name and the pack size, a photo of the nutrition label for the numbers, then check
  and save. With AI switched on, a button on each step reads the photo for you. You can save the food without logging it. From
  the pantry's **Scan to add** the food comes back to the pantry with its pack size filled in. The iPhone app reads the front
  photo through your server only.

* **Connect a Kitchen Wall.** When the admin turns on `KITCHEN_ENABLED`, an owner of a household can make a token for the
  household's Kitchen Wall in **Settings → Household**. The wall can show the pantry and the meal plan and, if allowed, add to
  the pantry and mark a planned meal cooked, which takes its food out of the pantry. It never sees anyone's log, profile or lab
  results ([docs/kitchen-wall.md](docs/kitchen-wall.md)). The app can mark a planned meal cooked too
  (`POST /api/household/plan/cooked`).
* **Kitchen Wall sees what changed.** `GET /push/v1/kitchen/changes` tells the wall which pantry items and planned meals changed
  since it last asked, so it stays up to date without reading everything again.
* **Cook a batch.** Make a pot of soup or stew with Make it, then tap **Save it as a batch**. The app keeps what went in the pot
  and what it weighs. Later, weigh or type each bowl and tap **Log the bowl**. The app logs that bowl's share of every food, and
  shows how much is left. A batch belongs to one person and stays where it was made: it is not synced to the iPhone app or put in
  the export yet ([design note 43](docs/dev/research/43-cook-a-batch.md)).
* **Pantry amounts in millilitres or pieces.** An item can be counted in grams, millilitres or pieces, such as a carton of milk
  or a box of eggs. **Make it** takes out only what is counted in grams; change the others by hand.
* **A meal plan for the household** (`/api/household/plan`). Everyone in a household can plan what the house is cooking, by day
  and meal. Kitchen Wall will show and change it. There is no screen for it in the app yet.
* **Share the pantry with your household.** In **Settings → Household**, make a household and give the people you live with a
  code to join. Everyone in it sees and changes the same pantry and batches of soup. Each person keeps their own food log,
  profile, lab results and foods ([design note 44](docs/dev/research/44-kitchen-wall-link.md)). This is the first part of the
  link to Kitchen Wall.
* **Use an Arboleaf CK10A Bluetooth kitchen scale.** A small ESP32-C3 board near the scale listens to it over Bluetooth
  and passes the weight to the server, with no soldering and no Home Assistant. Flash the board with
  `deploy/esphome/arboleaf-scale-bridge.yaml` and set `KITCHEN_SCALE_URL=http://<the board's address>`
  ([docs/kitchen-scale.md](docs/kitchen-scale.md)). It also fits the Yolanda CK10A and other scales that show up as
  "QN-KS". Not yet checked with a real scale.
* **Use a lab scale with a data port.** A low-cost 5 kg lab scale that reads to 0.01 g (RUISHAN, U.S. Solid, Bonvoisin and
  others like them) can feed the app through its RS-232 port and an ESP32-C3 board. Flash the board with
  `deploy/esphome/serial-scale-bridge.yaml` and set `KITCHEN_SCALE_URL=http://<the board's address>`
  ([docs/kitchen-scale.md](docs/kitchen-scale.md)). Not yet checked with a real scale.

### Changed

* **Less writing to disk.** The image no longer writes a log line for every request; set `UVICORN_ACCESS_LOG=true` to get
  them back. The database syncs to disk at each checkpoint instead of at every save. It stays whole if the server stops, but a
  power cut can lose the last few seconds of changes.

### Fixed

* **A "not found" from the AI server is explained better.** It now says the model name or address may be wrong, or the AI
  server may be down behind its proxy. Before, it only blamed the model or address, which hid an outage.
* iPhone two-way sync checks the account again before sending instead of reusing a completed capability cache. After a
  two-way account is established, sending waits if the account cannot be confirmed or the replacement token can only add.
* Pantry: a late Add, Save or Remove reply leaves a newly opened item draft in place. Failures of an earlier save are
  announced instead of being hidden on an editor that is no longer shown.

## 0.27.0 — 2026-12-11

Make it, a pantry, and a kitchen scale that fills in the grams.

### Upgrading from 0.26 (read this first)

* Back up first (`podman exec kidney-health python -m app.admin backup /data/before-0.27.0.db`). Schema steps 40 and 41 run at
  the first start. They add tables for a saved meal's photo and order, and for the pantry. Nothing that is there changes.
* New optional settings: `KITCHEN_SCALE_URL` for a Wi-Fi kitchen scale ([docs/kitchen-scale.md](docs/kitchen-scale.md)). The
  Grocy, Tandoor and recipe app links use the shopping list switch and `LIST_SYNC_ALLOWED_HOSTS` you may already have.
* Setting up the pantry from a photo needs a local AI on your own network that can read photos. It never uses a cloud AI.
* Pull `:0.27`, or change a pinned tag to `0.27.0`, and restart.

### Known limitations

* The kitchen scale has not been tried with a real scale yet, nor the ESPHome build on real hardware.
* The links to Grocy, Tandoor, Mealie and KitchenOwl were built from each project's source and checked against fakes, not
  against running copies of those apps.

### Added

* **Your pantry is in your data export.** **Export my data** now holds your pantry, and **Import from a file** brings it back
  on another server. Grocy and Tandoor keys are never in the file; link those apps again after a move.
* **Meals from your recipe app.** If your shopping list or pantry is linked to Mealie, Tandoor, KitchenOwl or Grocy, the **Make
  it** menu shows **Bring in a recipe** from it. Pick a recipe, check the food the app chose for each ingredient, and save it as a
  meal. Weights are turned into grams; an amount the app cannot read is left for you to type. Design note 42.
* **Set up the pantry from a photo.** **Add from a photo** in the Pantry lists the foods on a shelf, in the fridge or in the
  freezer. Tick what to add, then go through each one: tap the food it is, check the packs, weigh an open one. The photo goes
  only to the AI on your own network, never to a cloud AI, and is not kept. Medicines are left out. **Read a barcode photo** on
  an item reads the barcode on your device.
* **The iPhone app reads pantry photos and recipe apps through your server.** Paired with a server, **Add from a photo** in the
  Pantry sends the photo to your server's own AI on your network, and nowhere else. **Bring in a recipe** in **Make it** reads
  your Mealie, Tandoor, KitchenOwl or Grocy through the server, and you pick the foods on your phone.
* **The iPhone app uses your server's pantry.** Paired with a server, the phone and the web app share one pantry. Items added on
  the phone before pairing move to the server. **Bring in from Grocy** and **Mark on hand in Tandoor** work from the phone too;
  the links are set up in the web app.
* **Build your own Wi-Fi kitchen scale.** Rebuild a cheap kitchen scale with an ESP32, an HX711 and a small screen, flash it
  with ESPHome using `deploy/esphome/kitchen-scale.yaml`, and set `KITCHEN_SCALE_URL=http://<its address>`. It weighs as much as
  the scale did, often 5 kg, and works like the Half Decent Scale in the app ([docs/kitchen-scale.md](docs/kitchen-scale.md)).
* **Pantry.** **Pantry** on the Add tab lists what is in your cupboard, fridge and freezer: packs, grams in the open pack and
  best-before dates. With a kitchen scale, **Weigh it** fills in what is left in an open pack. When you finish **Make it**, the
  grams you used come out of stock. If your admin allows links to your own apps, the pantry can bring your stock in from
  Grocy, take what you use out of Grocy, and mark what you have as on hand in Tandoor. Design note 41.
* **Make it.** **Make it** on the Add tab shows your saved meals as a menu with pictures. Pick one and the app takes you through
  it one ingredient at a time, in a sensible order: for a smoothie the liquid first and the ice last, for overnight oats the oats
  first. With a kitchen scale each ingredient is weighed in the same bowl. At the end you log what you actually put in, for
  today or tomorrow. You can add your own photo of a meal and change the order; the app keeps both
  ([note 40](docs/dev/research/40-make-it.md)).
* **A kitchen scale fills in the grams.** In the food entry sheet, **Use the kitchen scale** shows the live weight, and when it
  holds still the grams fill in by themselves. It works with the Half Decent Scale, which reads to 0.1 g:
  * over your home Wi-Fi through the server, shared by everyone signed in. Others see who is weighing and can take over. Set
    `KITCHEN_SCALE_URL` to the scale's address ([docs/kitchen-scale.md](docs/kitchen-scale.md));
  * over Bluetooth from the iPhone app, with no server. Turn it on in **Keys and services**; the iPhone asks to use Bluetooth
    the first time.
  The server connects only while someone is weighing and keeps no readings. The demo has a pretend scale. Not yet checked
  with a real scale.
* Grams now take a tenth of a gram, in the entry sheet and when you edit an entry.

### Fixed

* Some screens showed the word "null" where a line was missing: the recipe check screen, a label or plate photo with no
  warnings, Weight and blood pressure, suggested targets, the AI provider form, the USDA settings and a chart's tooltip.

## 0.26.4 — 2026-12-07

Faster with a large log, one person per page on a shared browser, and fixes in the iPhone app.

### Upgrading from 0.26.3

* Back up first (`podman exec kidney-health python -m app.admin backup /data/before-0.26.4.db`). Schema step 39 runs at the
  first start. It adds an index for food search and changes nothing that is there. On a large log it takes a moment.
* No new settings. Pull `:0.26` again, or change a pinned tag to `0.26.4`, and restart. A host that tracks `:0.26` with
  auto-update gets this release on its next pull.
* The iPhone app gets these changes from TestFlight, build 15 or later.

### Changed

* Exports, saved meals, food search and the iPhone app's first sync are faster with a large log.
* Food search leaves out an amount typed with the food: "2 eggs" or "1/2 apple" now find eggs and apples. Before, they
  found nothing.
* The iPhone app no longer pauses after each change when your log is large, and Add and Labs open faster. With a large
  log, the safety copy in the Files app is made every few minutes and when you leave the app.

### Fixed

* On a shared browser, waiting entries can no longer be sent into another person's log, and a tab left open for one
  person no longer shows another's day. When someone else signs in, the other tabs start again for them, and your
  waiting entries wait until you sign in again.
* Offline, Today no longer warns about carbohydrate taken to treat a low. It now uses your carb tolerance, and a
  kidney-only profile gets no meal carbohydrate alert, as online.
* A change whose answer was lost on the way back no longer comes back as "changed on another device". A delete
  whose answer was lost is no longer reported as "no longer exists".
* Signing out and **Clear offline data** now count everything that would be lost: changes waiting for your decision,
  and another person's waiting entries on the same browser (without showing them).
* Signing out without a connection now says "Signing out needs a connection to your server."
* If your sign-in ends while entries wait, the app asks you to sign in instead of only showing "1 to sync".
* Sending waiting entries gives up after 20 seconds when the server does not answer, and tries again later.
* An entry logged in a tab just after you signed out in another tab is no longer lost when the page reloads.
* A recipe page or a food database answer with a very large number no longer causes a server error. The same goes for
  a food, a target or an import file. An import file now refuses whole numbers above 9,007,199,254,740,992 (2^53).
* A USDA answer in an unexpected shape is reported as a USDA problem instead of a server error, and a barcode lookup
  no longer keeps it.
* A recipe page built to be slow can no longer freeze the iPhone app. A lab spreadsheet built that way no longer
  freezes the page either.
* Lab dates with an impossible time or time zone are refused instead of read as another day.
* A request to the iPhone app's gateway with very deeply nested data is refused instead of causing a server error.
* iPhone app: **Start over with an empty log** now adds your Apple Health weights and blood pressure readings to the new
  log again, and asks whether to remove your server's token and keys too.
* iPhone app: the safety copy keeps the copy before it, never replaces a copy with data by an empty log, and says when
  a copy could not be saved. A very large log is no longer left without a copy.
* iPhone app: the lock also hides the app in the app switcher and covers its settings and other sheets. If the
  iPhone's passcode is removed, the lock turns off and says so instead of keeping you out.
* iPhone app: the barcode scanner, speaking a question and a server's page no longer leave the app waiting when
  another screen is still closing.
* iPhone app: "Up to date with Health" no longer shows when the log on the phone could not take new readings, and a
  reading that comes in during a sync is no longer left for the next one.
* iPhone app: after deleting the app and installing it again, it starts without the old token and keys.
* iPhone app: a key that fails to save keeps the one that was there, the iPhone's own AI turning a request down shows
  as a refusal, and an export's temporary file is removed after sharing.
* Withings and Whoop on the iPhone: a fetch still on its way cannot add data after Disconnect, including after **Also delete**,
  or after connecting again. Automatic sync also skips a connection removed while it was checking the server.

## 0.26.3 — 2026-12-07

Imports keep every row, and a few small fixes.

### Upgrading from 0.26.2

* No schema step and no new settings. Pull `:0.26` again, or change a pinned tag to `0.26.3`, and restart. A host that
  tracks `:0.26` with auto-update gets this release on its next pull.
* The iPhone app gets these changes from TestFlight, build 14 or later.

### Changed

* Importing labs or Apple Health data with more than 1,000 rows now adds all of them, in several steps.
* Patient-portal lab files: a result dated only on its group of results is now read with that group's date instead of being skipped.

### Fixed

* Settings: the email address field looks like the other fields and is as easy to tap. On a phone, the Care team's
  "What … may see and do" and "Make a link instead" are easier to tap too.

## 0.26.2 — 2026-12-07

Food search shows the food itself first, two sign-in fixes, and accessibility fixes from a screen-reader and zoom check.

### Upgrading from 0.26.1

* No schema step and no new settings. Pull `:0.26` again, or change a pinned tag to `0.26.2`, and restart. A host that
  tracks `:0.26` with auto-update gets this release on its next pull.
* The iPhone app gets these changes from TestFlight, build 13 or later.

### Changed

* Food search shows the food itself first: "egg" lists eggs before egg noodles, egg roll and egg substitute, and "rice"
  lists rice before rice cakes. A plural finds the singular too, so "eggs" or "tomatoes" now find something. This is the
  same on a server, in the demo and in the iPhone app.

### Security

* A password reset also removes sign-in links to an identity provider, as it already removed passkeys. Someone who got into
  an account and linked their own provider identity can no longer keep signing in after the owner resets the password. On a
  server with provider-only sign-in the links stay, since a password cannot sign in there.
* An admin can no longer remove their own last way to sign in from the admin screens.

### Accessibility

* The tab bar fits at 200 % zoom and with large text. Where the words do not fit it shows the icons, and a screen reader still
  reads each tab's name.
* Field errors for weight, blood pressure, servings and grams are read out with their field, and show under it.
* Fewer repeated announcements: Sync now says one short line, a new Ask answer is read once, and the date is not read again
  after each save.
* Every screen has a main heading, the Labs filter fits at 200 % zoom, and **Run the setup again** has a Close button.

## 0.26.1 — 2026-12-03

Fixes from checking the iPhone app screen by screen.

### Upgrading from 0.26.0

* No schema step and no new settings. Pull `:0.26` again, or change a pinned tag to `0.26.1`, and restart. A host that
  tracks `:0.26` with auto-update gets this release on its next pull.
* The iPhone fixes need the iPhone app from TestFlight, build 12 or later.

### Changed

* On the iPhone, your own AI key takes up to 60,000 characters, as the app always did. When something is longer, the app now
  says so plainly instead of giving a general AI error.
* Clearer words on the iPhone app's new screens: where to make a token for your Care team, how to allow the microphone, what
  happens when your server has a device connected, and when to update the app. Reminders say to open the app at least once a
  week. The handbook has the missing steps for upgrading from 0.24 to 0.25.

### Fixed

* The iPhone app no longer offers **Delete my account**. It deleted everything and left a sign-in page with no way back. To
  start again, use **Settings → This device → Start over with an empty log**.
* In the iPhone app, Settings → Account shows only your name and your data. The password, email, two-step sign-in, passkeys
  and sign-in activity parts are gone, since the phone has no sign-in.
* In the iPhone app, Settings → This device names the server it is paired with as soon as it is paired, not only after the
  first sync.
* The iPhone app no longer talks about "this server" or "your admin" where there is none: About, Food data, Profile, the scan
  sheet and reading a lab report now say what happens on the iPhone.
* Settings → Meal guidance no longer shows a stray "null" under Plan several days.
* Connected devices says "Connected" once.
* After the iPhone app's setup, the Add food shortcut and Labs → Back to Profile, the focus goes to a tab or the search box,
  not to the page.
* What fits, Plan the rest of my day and the barcode lookup no longer read the same sentence twice to a screen reader.
* In the iPhone app paired both ways, an open Ask screen turns on once the first sync is done. You no longer have to leave it and
  come back.
* The iPhone app no longer saves and checks your server every few seconds while nothing changes.

## 0.26.0 — 2026-11-26

The iPhone app does what the web app does, with or without a server.

### Upgrading from 0.25 (read this first)

* Back up `kidney.db` first, change the image tag to `:0.26`, and start it. There is no schema step and no new server setting.
* Nothing new is turned on for you.
* The new phone features need the iPhone app from TestFlight, build 11 or later.

### Changed

* Profile's two weight boxes now use your unit for weight, pounds by default, like the weight log. The labels say the unit. To
  use kilograms, change **Unit for weight** in Settings → Weight and blood pressure. The profile still saves kilograms, and a
  weight you do not touch is saved unchanged.
* The iPhone app with no server, and the online demo with "Keep my data in this browser", now export the same `.zip` a server
  gives: `export.json`, the spreadsheet (CSV) files and the README. The file is made on the device and nothing is sent. Before,
  they gave `export.json` only.

### Added

* In the iPhone app you can speak your question to Ask. The words are worked out on the iPhone and nothing is sent. They go into
  the question box for you to check before you press Send. The microphone shows only when Ask can run.
* The handbook is inside the iPhone app. Learn links open it in the app with no internet; Done takes you back.
* Reminders in the iPhone app, with no server. Settings → Reminders uses the iPhone's own notifications: turn them on, add a
  reminder to log a meal, plan tomorrow or log your weight, and send a test. A meal reminder is skipped when that meal is already
  logged today. Reminders set on the iPhone stay on the iPhone. Do not rely on them for low blood sugar; use your CGM's alerts.
* Your Care team in the iPhone app, when it is paired with your server by a token both ways. Today shows new notes from your Care
  team, the Plan tab shows their meal suggestions, and you can read, delete and answer them as in the web app. Settings → Care team
  lists who is on it; you change it in the server's web app. Notes are read from your server each time and never kept on the
  phone. With no server the app shows no Care team. For admins: the gateway list gains six routes (`/api/me/notes` and
  `/api/me/suggestions`, see `docs/push.md`), and `GET /push/v1/about` gains `care_team`.
* AI order, AI swaps and AI day plans in the iPhone app with your own AI key or Apple's AI on the phone, with no server (design
  note 39 §6.7). They use the same foods, swaps, plan options and checks as your server, and the rules rebuild and check every
  pick. AI order still uses your server's AI first when it is paired. AI swaps and AI day plans never go to your server's AI,
  because they work on the iPhone's own log. A food that treated a low is never sent to any AI. For admins: in the answer of
  `POST /api/ai/next-meal` with mode `rerank`, each `order` and `rest` row now also has the food's `name`.
* A recipe from a web page in the iPhone app with no server. When no server reads the page, or yours cannot be reached, the
  iPhone opens the link you typed and reads the recipe the same way a server does. It opens `https` links only, never a home or
  local address, follows at most 3 redirects, and stops at 2 MB or 15 seconds. The page is not kept, and nothing else leaves the
  phone. The review screen says the page was read on this iPhone.
* Withings and Whoop in the iPhone app. Settings → Connected devices now shows on the phone. When the phone is paired with your
  server by a token both ways and your server has the company set up, the phone shows your server's connection, with Sync now and
  Disconnect, and Connect opens your server's own page inside the app. With no server, the phone connects with your own free
  developer app: paste its client ID and secret in Keys and services, and register
  `https://ksullivan86.github.io/kidney-health/oauth/` as its callback address. The secret stays in the iPhone's Keychain. The
  phone then fetches new readings and Whoop days when you open the app, with the same rules as a server: nothing is added twice,
  and a reading you deleted does not come back. If your server has the company connected, its connection is used. For admins: the
  gateway list gains `GET /api/devices`, `POST /api/devices/{provider_id}/sync`, `DELETE /api/devices/{provider_id}`,
  `GET /api/activity` and `PUT /api/activity/extra` (see `docs/push.md`). Connecting stays in the web app. The handbook's Pages
  site gains the small `oauth/` page.

## 0.25.0 — 2026-11-24

The iPhone app works with no server, and with your own server both ways (design notes 38 and 39).

### Upgrading from 0.24 (read this first)

* Back up `kidney.db` first, change the image tag to `:0.25`, and start it. Schema steps 37 and 38 run once at start. They add
  tables and an ID on every row, and change no value.
* Nothing new is turned on for you. Sending from the iPhone app needs `PUSH_ENABLED`; sync both ways also needs the new
  `PUSH_APP_SYNC`, off by default.
* If a reverse proxy lists the paths it passes on, also pass `/push/v1/sync`, `/push/v1/about`, `/push/v1/api/`,
  `/push/v1/changes` and `/push/v1/match` (see `deploy/caddy/Caddyfile.example`). A proxy that passes all of `/push/v1/` needs
  no change.

### Added

* The iPhone app runs the whole app on the phone with no server (design note 38, step 1). It starts empty, keeps your data on the
  phone, and saves a copy after each change that the Files app shows under On My iPhone. Connecting a server stays optional.
* In the iPhone app, Keys and services looks up more foods with your own USDA key or barcodes on Open Food Facts, each off until you
  turn it on. New weights and blood pressure readings from Apple Health go into the log on the phone. An optional Face ID or
  passcode lock covers the app when you switch away (design note 38, steps 2 and 3).
* In the iPhone app, Scan a barcode uses the iPhone's own scanner. It reads food barcodes only and then looks the code up as before.
* Touch and hold the iPhone app's icon for shortcuts: Scan a barcode, Add food and Quick add.
* A phone token can now be made for the iPhone app (design note 38, step 4, the server side). In Settings → Account → Your data →
  Phone shortcuts, choose **What it is for: The iPhone app**. The app can then send what you add on the phone to your server: food,
  foods you made, lab results, symptoms, weights and blood pressure. The token can only add, and sending the same row twice adds
  nothing. **Delete what it sent** removes all of it. The route is `POST /push/v1/sync` ([docs/push.md](docs/push.md)). It uses the
  existing switch, `PUSH_ENABLED`.
* The iPhone app now sends what you add on the phone to your server (design note 38, step 4, the phone side). Pair it with a token
  made for the iPhone app. Each new row is sent once, when the server can be reached, and waits on the phone until then. Settings →
  This device → **Sending to your server** shows how many rows wait, when it last sent and any row the server refused, with a
  **Send now** button. Changes and deletions made on the phone after a row was sent are not sent. The sample data is never sent.
* In the iPhone app, Describe a meal and reading the text of a lab report PDF can use Apple's AI on the phone, once you turn AI
  features on in Settings. Nothing leaves the phone and nothing about the question or the answer is kept. The app runs the
  server's own checks on every answer, and you check each line before saving (design note 38, step 5).
* The iPhone app remembers which rows it sent and how they looked, and Settings → This device says how many you changed or deleted
  on the phone since. Nothing more is sent yet. This prepares sync both ways (design note 39, step 1).
* Paired with a token for the iPhone app, both ways, the iPhone app uses your server's food services and AI (design note 39,
  steps 3 and 4, the phone side). USDA and barcode look-ups go through your server while it can be reached, and the foods it finds
  are saved on the phone. Offline, the phone uses its own keys. No key moves between the phone and the server. Each AI feature uses
  your server's AI when it offers the feature, else the iPhone's own, else works without AI. A lab report goes only to an AI on
  your own network or on the phone. **Use only this iPhone's AI** in Settings → AI features keeps everything away from your
  server's AI. The server address screen says which kind of token is saved, and an older token keeps working as before. Ask is
  not on the phone yet.
* A new kind of phone token, **The iPhone app, both ways** (design note 39, step 2, the server side). With it, the iPhone app can use
  your server's AI and food services as you: meal ideas, describe a meal, recipes, Ask, label, plate and lab report photos, lab report
  text, USDA search and barcodes. It goes through `/push/v1/api/`, which runs only a short list of the server's routes, never as an
  admin, and never anything that needs your password. Lab reports still go only to a local AI. `GET /push/v1/about` tells the app what
  the server offers. An admin turns it on with a new switch, off by default. Tokens made for the iPhone app before are not changed
  ([docs/push.md](docs/push.md)).
* The server keeps a list of changes for the iPhone app (design note 39, step 5, the server side). Every row of your log has one ID
  on every device. The app can read what changed since it last asked, and send its edits and deletes. A change made on another
  device is never overwritten without asking you. Foods, saved meals, lab results, symptoms, weights and blood pressure readings now
  have versions like food log entries, and their change and delete routes accept `If-Match`. The export carries each row's ID, and
  an import keeps it.
* Paired with a token for the iPhone app, both ways, the iPhone app now syncs both ways (design note 39, steps 6 and 7, the phone
  side). What you or your care team add or change on the server comes to the phone, and what you change or delete on the phone goes
  to the server: food log entries, your own foods, lab results, symptoms, weights and blood pressure. Planned entries are sent at
  once. If a row was changed in two places, Settings → This device → **Your server** shows both copies and you choose: **Keep the
  saved one** or **Use mine**. The first sync of a phone that already has data asks only about rows changed on both sides. Pairing
  with another server or another person's token asks before anything moves.
  The section was called **Sending to your server**, and its button is now **Sync now**.
* With a token both ways, saved meals and recipes sync both ways too, and your profile, targets, account settings and food
  preferences come from your server, where your care team may set them (design note 39, step 8). You change them on the phone only
  while your server can be reached; the change goes straight to the server. The first time, if the phone's profile and targets
  differ from the server's, one card shows both and you choose. The phone's own settings, such as the theme, stay on the phone. A
  "1 to review" badge at the top says when something needs your choice, and Today marks such an entry **needs review**.
* The demo and the iPhone app follow the same rules: every row gets an ID, a change or delete with an old version is refused in
  the same way, and their export and import keep the IDs.
* With a token both ways, the iPhone app can import a recipe from a web page, open the shopping list in Instacart, and send it to
  your own list app, through your server and only when it has them turned on (design note 39, step 9). The list app is still set up
  in the web app. Without such a server these stay off on the phone.
* Ask, the AI assistant, works in the iPhone app when it syncs both ways with your server and your server has Ask on (design note
  39). It uses your server's AI with the same safety rules as the web app. On the phone it always asks before it saves: **Save** on
  the card saves on the phone, and sync sends it to your server once. When Ask cannot be used, the Ask tab says why and what to
  do, instead of the demo's text. Talking to Ask stays off on the phone. A page can now ask the server for "ask before every save"
  whatever the person chose (`trust: "ask"` in `POST /api/ai/chat`); the iPhone app always does.
* In the iPhone app, **Plate photo (AI)** on the Add screen uses your server's AI when your server offers it. When it does not,
  the Add screen says that a photo of your meal needs your server's AI, and why it cannot be used now. Photos never go to the
  iPhone's own AI.
* Profile → About you takes your height in feet and inches. To use centimetres, choose **Units for height** in Settings →
  Preferences. The height is still saved in centimetres, so nothing changes for a height you saved before. The new setting
  `user.units.height` (`ft_in` or `cm`, default `ft_in`) works like the weight unit: an admin can set the default for everyone, the
  variable is `HEIGHT_UNITS`, it moves with an import, and the iPhone app with a token both ways can set it.
* The iPhone app can use your own AI key, with or without a server (design note 39 §6.5). In **Keys and services**, choose
  OpenAI, OpenRouter or Nous Portal, enter the model and paste your key. The key stays on the phone and is never shown again;
  **Test the key** sends one short fixed question. Describing a meal then uses it when your server's AI is not there. Photos of a
  meal or a label go to it only if you turn on **Also send meal and label photos to this AI**, which is off at first. Lab
  reports, and anything with your name or date of birth, are never sent to it. The app runs your server's own checks before
  and after every request, and a low, an emergency or a dose question gets the app's own card without asking the AI. Ask still
  needs your server. **Settings → AI features** says which AI each feature uses.
* In the iPhone app, AI meal ideas and AI recipes work with your own AI key and with Apple's AI on the phone, when your server's AI
  is not there (design note 39 §6.6). They use the same foods, targets and checks as your server. Apple's AI on the phone is small,
  so it chooses from fewer of your foods. AI order, AI swaps and AI day plans still need your server, and recipes on the phone
  never include cooking steps written by AI. On iOS 27, Apple's AI on the phone can also read a photo of your plate or of a label;
  the photo stays on the phone. As before, you tick each food and choose Eaten or Planned. Ask still needs your server: it reads
  your log there and checks every answer.

### Fixed

* With a token both ways, an entry added on the phone for a food made on the server, or a USDA or Open Food Facts food that came
  from the server, now reaches the server. Before, the server could not find the food and the entry stayed on the phone.
* The iPhone app no longer shows the demo's sample recipe page or a pretend Instacart link when it has no server.
* A file exported from the demo can be imported into the demo again: entries no longer carry a field the import refuses.

### Upgrading details

* Schema step 37 adds one table, `app_sync_rows`: what the iPhone app sent. It changes nothing else.
* If a reverse proxy lists the paths it passes on, add `/push/v1/sync` next to `/push/v1/body` (the commented second host name in
  `deploy/caddy/Caddyfile.example` now passes it).
* New setting `PUSH_APP_SYNC` (Server administration → Server settings → Phone shortcuts), off by default. It works only while
  `PUSH_ENABLED` is on. Nothing changes until you turn it on. If a reverse proxy lists paths, also pass `/push/v1/about` and
  `/push/v1/api/` (the Caddy example does).
* Schema step 38 gives every food of your own, saved meal, lab result, symptom, weight and blood pressure reading an ID, and adds
  the list of changes (`sync_changes`, `sync_purged`). It runs once at start and changes no value. Proxies that list paths also pass
  `/push/v1/changes` and `/push/v1/match`.

## 0.24.1 — 2026-11-20

### Upgrading from 0.24.0

* No schema step and no new settings. A host that tracks `:0.24` gets this release on its next pull.
* The QR code under Settings → Account → Your data → Phone shortcuts now opens the iPhone app called Kidney Health. The test
  app called Kidney Health Sync no longer opens it; delete that app and install Kidney Health from TestFlight.

### Added

* The iPhone app can go to TestFlight. A workflow you start by hand builds it, signs it with your App Store Connect key and
  uploads it. Steps are in `ios/README.md`. The app also has its icon now.
* The iPhone app is built with Xcode 27.2 and the iOS 27 SDK, which App Store Connect requires from April 2027. It still
  runs on iOS 17 and later.
* The iPhone app and the handbook give the whole path to make a phone token, Settings → Account → Your data → Phone
  shortcuts, and say that whoever runs the server must turn phone shortcuts on first.
* The iPhone app is called Kidney Health, like the project, everywhere. Its bundle ID is now
  `io.github.ksullivan86.kidneyhealth` and its pairing links start `kidneyhealth://`. A QR code from an older server
  will not open the new app: update the server, or paste the address and token into the app by hand.

## 0.24.0 — 2026-11-12

### Upgrading from 0.23 (read this first)

* Change the image tag to `:0.24`; the shipped deployment files already say `:0.24`.

* Back up first. Schema step 35 adds two empty tables for reminders, and step 36 adds a
  switch to Care team shares (off for every existing one) and an empty table for notes. Nothing changes until you turn reminders on.

### Added

* **Reminders by phone notification**, off by default. Set `REMINDERS_ENABLED=true`, `VAPID_SUBJECT` (`mailto:` with your
  address) and an `https://` `PUBLIC_URL`. People can then turn on notifications on each phone or computer in Settings →
  Reminders, and pick times to log a meal, plan tomorrow or log their weight. On iPhone it works in the app added to the Home
  Screen. A meal reminder is skipped when that meal is already logged. The words are plain ("Time to log lunch.") and hold no
  health data. Reminders are a convenience: do not rely on them for low blood sugar; use your CGM's alerts. The server makes its
  push key once in the data folder and sends only to the push services of Apple, Google, Mozilla and Microsoft. See
  [reminders.md](docs/reminders.md). Not yet tried on a real iPhone or Android phone.
* `VAPID_PRIVATE_KEY` given inline stops the start, as for the other secrets.
* **Read the text of a lab PDF.** When a page of the PDF from your lab's website has its own text, Labs → Read a lab report can send
  that text instead of a picture of the page. It is faster, copies the exact numbers and works with a local AI that cannot read
  pictures. **Read the text** is chosen when a page has text; scanned pages still go as pictures, and you can choose pictures for
  every page. Lines that may show your name, date of birth or record numbers are left out in your browser first. The text goes
  only to the local AI, under the same consent as lab report photos, never to a cloud AI. The app keeps a value only if it is
  written in the page's text. Every row still starts unticked. New route `POST /api/ai/read-lab-report-text` on the same `labs`
  switch; no new setting and no schema step. [Design note 36](docs/dev/research/36-lab-pdf-text.md).
* `scripts/ai_eval.py --lab-text` measures a local model on made-up report pages.
* **Notes from the Care team.** A person can make someone on their Care team a **Clinician**: a Viewer who may also write short
  notes for them. Or they can turn on **Write notes for me** for anyone on their Care team. The writer finds **Write a note** on
  the person's summary and Trends. The person sees new notes on Today, reads them under **Notes from your Care team**, and can
  delete any note. The writer sees whether a note was read, and can change or withdraw it only before then.
  * Notes are plain text, at most 1,000 characters. A note about lows, insulin or doses is refused. A note never changes any data.
  * Only the person and the writer see a note. Admins, other Care team members and the AI never do. Visit prep shows how many
    notes came in the period, on screen only; notes are never printed.
  * For a share with notes on, the person's activity shows each part looked at, once an hour.
  * Notes are in the person's export; the import leaves them out.
  * Off by default. Turn it on with `CARE_NOTES_ENABLED=true` or in Server administration → Server settings → Care team. It
    needs the Care team (`SHARING_ENABLED`) too. The app does not check who someone is: "Clinician" is the person's word.
  * Schema step 36 adds the switch to Care team shares and invites (off for every existing one) and a `care_notes` table.

### Fixed

* Settings → Care team: the invite form's weight and blood pressure box no longer shares its id with the section around it.

* The menu plan sheet uses the same words as every other sheet when an earlier save fails after you closed it.

* Opening another handbook menu while its foods are being added keeps the new draft. The earlier reply no longer
  clears its foods, closes it, changes the page or puts an old error on it. Add waits for that save to finish; the
  submitted date and choices stay as sent, and Close remains available.

### Security

* Password reset by email: a request that overlaps changing or removing an address can no longer leave a working reset
  link for the old address. Overlapping password changes and account disabling also invalidate the link; account deletion
  no longer makes the reset request fail with a server error.
* New Chainguard base images for the builder and the runtime (Python 3.15.2 built 2026-11-06), and Caddy 2.11.9 for the
  optional HTTPS front end in `deploy/caddy`.
* Newer builder and runtime images again (2026-11-12, glibc 2.44-r16 for CVE-2026-84243). Dependabot no longer proposes moving the handbook build or the
  Debian fallback to Python 3.15, which cannot work until PyYAML ships a 3.15 wheel.

## 0.23.0 — 2026-11-07

### Upgrading from 0.22 (read this first)

* Back up first. Change the image tag to `:0.23`; the shipped deployment files already say `:0.23`.

* Schema step 34 adds an optional email address to each account. Every account starts without one. Nothing else changes until
  you turn email on.

### Added

* **Password reset by email**, off by default. Set `EMAIL_ENABLED=true`, `PUBLIC_URL`, `SMTP_HOST` and `SMTP_FROM` (and
  `SMTP_USERNAME` with `SMTP_PASSWORD_FILE` if your mail server asks for them). People can then add an email in Settings →
  Account and confirm it with the link it gets. After that, **Forgot your password?** on the sign-in page emails them a reset
  link that works once, for 1 hour. The answer is the same for every user name, so it does not show who has an account. Admins
  see only whether a person has a confirmed email, never the address. Server administration → About this server has **Send a
  test email**. See [accounts.md](docs/accounts.md#password-reset-by-email).
* `SMTP_PASSWORD` given inline stops the start, as for the other secrets. `SMTP_SECURITY=none` works only with a mail server on
  the same machine.

### Fixed

* Ask: a retried save that raced its first try now reports that save. Before, with trusted saving off, it could offer a card
  for food that was already being saved.
* A device sign-in that finishes late now uses the same session time limits as every other check.

## 0.22.3 — 2026-11-06

### Upgrading from 0.22.2

* No schema step and no new settings. A host that tracks `:0.22` gets this release on its next pull. The iPhone app, when
  the server refuses its token, now waits for you to tap Test connection or Save before it sends again.

### Security

* New Chainguard base images for the builder and the runtime (libexpat 2.10.0-r1).

### Fixed

* A sheet you close before its save answers no longer hides a failure. If that save fails, the app says "An earlier save did
  not go through", and the sheet you opened since stays as it is. This covers food entries, Quick add, saved meals, Copy day,
  weight, blood pressure and symptoms.

* Assistant saves and phone submissions now check access again before saving. A request that was waiting when
  its token ended or access was turned off is refused without saving anything.
* Saved-meal searches and saves stay with the draft that requested them. A late reply cannot fill another
  editor, close a newer sheet or take you to an earlier submitted day. Saving holds the fields and prevents
  another submission until the first finishes; a failed save keeps the open draft.
* Account imports stay tied to the checked file and choices. Changing an option waits for a new preview.
  While the import runs, file selection, options and Cancel wait for its answer, so Cancel cannot report
  that nothing was imported after a write was sent. A failed answer keeps the reviewed file and choices.
* The iPhone app keeps connection checks and sync replies with their original settings. Removed or replaced
  credentials stop further requests; old replies cannot restore a sync position or pause the new server.
  Replacing a token at the same server now starts a fresh sync position too. A refused token pauses sending
  until settings are saved or Test connection succeeds.
* Care team counts keep every change when a helper sends requests at the same time. Concurrent requests
  no longer overwrite a count or create duplicate daily activity entries.
* Ask rechecks the saved trust choice and admin switch before saving. If trust ends while the AI or a food lookup
  is pending, it asks for confirmation and saves nothing from that action. Earlier completed saves stay saved,
  and retrying them after trust ends reports the original save instead of offering a duplicate confirmation.
* A late Withings or Whoop sign-in can no longer undo Disconnect or replace a newer connection. Pending sign-ins also stop
  if your session ends, your account loses access, or the admin turns connected devices off before the company answers.
* A pending linked sign-in or provider confirmation now stops if an admin requires a password change before it completes.
  Change the password before starting the action again.
* Late weight and blood-pressure saves keep a newer draft open and leave its values and errors alone. Submitted fields stay
  fixed while saving, and a weight draft keeps the unit shown when it opened if settings refresh in the meantime.
* Imports arriving together now skip repeated lab results and weight/blood-pressure measurements reliably. They cannot
  fail on a repeated import key or add the same measurement twice. Adding or moving measurements and symptoms from two
  devices at once also keeps the existing per-day limits.
* An old AI connection test can no longer mark edited settings as tested. Manual tests ask you to test again after a change,
  and automatic daily tests discard replies for old keys or vision models too. Removing a shared provider during a test
  returns a clear response instead of a server error.
* A late symptom save or refusal leaves your next draft open and keeps its values and errors intact. Fields stay fixed while
  their save is waiting; Close and Cancel still work.
* Simultaneous USDA imports reuse the same shared food instead of creating separate copies. Assistant saves still roll back
  their food additions and links if any part fails.
* Food-entry and Quick add replies keep newer drafts intact. Reopening no longer permits a duplicate entry write while an
  earlier save or deletion waits. Old serving-size replies and offline conflicts cannot replace the next draft or take you
  away from it. Submitted entry controls stay fixed while Close remains available.

## 0.22.2 — 2026-11-06

### Upgrading from 0.22.1

* No schema step and no new settings. A host that tracks `:0.22` gets this release on its next pull. After it, a reset link
  also removes the account's passkeys.

### Fixed

* At 200 % text on a narrow phone, the meal checkboxes in Settings → Meal guidance no longer push the page sideways. Rows of
  checkboxes now let long words wrap.

### Security

* A reset link now removes every passkey on the account, so a passkey someone else added cannot outlive the reset. Add your
  own again after you sign in.
* Your activity no longer shows the network a Care team member reads from when they accept, look at or stop a share.
* When an admin ends someone's sharing, each person on the other side sees it in their own activity too.
* The share form says that a shared food log includes the note on each entry.

## 0.22.1 — 2026-11-06

### Upgrading from 0.22.0

* No schema step and no new settings. A host that tracks `:0.22` gets this release on its next pull.

### Fixed

* Shopping list: opening another week while a preview loads keeps that week's foods and dates together. An older send to
  Instacart or your list app no longer replaces or closes the new sheet, shows an old error there, or opens an unexpected tab.
* Send stays disabled until the previous send finishes, including after closing and reopening the sheet or changing a
  checkbox. A delayed status check no longer shows a shopping button on an empty week.
* Disconnecting Withings or Whoop while it syncs now stops its late reply from adding readings or activity back. Connecting
  again also stops an old sync from importing the previous account's data or replacing or clearing the new sign-in.
* Turning devices off or disabling an account now stops imports that were already waiting for a reply. A fetched batch's
  readings, activity, import record and sync cursor are saved together, so a failed save leaves no partial batch.
* Recipe import keeps late loading replies and save results with the draft that requested them. Reopening no longer loses
  new typing or closes the new sheet when an earlier save finishes. Failed saves keep the checked draft for another try.
* Food searches in different ingredient lines now work independently. A reply or error for a line you have left no longer
  interrupts the current choice. Review fields stay disabled while saving.
* Care team: Clear planned days now clears exactly the dates shown in its confirmation, even if the date fields change.
* A Care team plan preview cannot be resent after an interrupted batch. Review the current plan before making another, so
  food already added is not duplicated by retrying the same preview.
* List apps: a late connection test no longer overwrites a newer list choice. Test and Send no longer crash if the connection
  was removed while they waited. The app explains that the previous send may have finished and asks you to check before retrying.
* A send to the previous connection no longer marks a new list as sent. Changing the list, address or key clears the old
  destination's last-send notice, on the server and in the demo.

### Security

* New Chainguard base images (Python 3.15.2 and libexpat 2.10.0). They fix high-severity issues the image scan found in
  Python 3.15.1 and libexpat 2.9.0.

## 0.22.0 — 2026-11-01

### Upgrading from 0.21 (read this first)

* **Back up first.** There is no schema step this time.
* Change the image tag to `:0.22`. The shipped deployment files already say `:0.22`.
* Nothing new is switched on. The Instacart button appears only after you set `INSTACART_ENABLED=true` and give the server
  its key in `INSTACART_API_KEY_FILE`.

### Open the shopping list at Instacart

* **A new button, off by default.** Plan → Shopping list → **Open in Instacart** sends the list to Instacart, which makes a page
  where the person picks a store, checks the items and pays. Costco's same-day delivery runs through Instacart too.
* **The person sees the exact lines first** and presses **Send to Instacart** each time. The sheet says that Instacart is another
  company and its own terms and privacy policy apply there.
* **Only the food list leaves the server**: the title "Shopping list" and each ticked food's name, amount and weight in grams.
  No name, account, dates or targets. The server keeps neither the list nor the link; the activity list shows each send with
  the number of items.
* **To turn it on**, get a key in the Instacart Developer Dashboard, put it in a file and set `INSTACART_API_KEY_FILE` and
  `INSTACART_ENABLED=true`. Use `INSTACART_BASE_URL=https://connect.dev.instacart.tools` with a development key while Instacart
  reviews your production key. Allow `connect.instacart.com` in a strict firewall. No schema change. See
  [docs/instacart.md](docs/instacart.md).

## 0.21.1 — 2026-11-01

* **The AI activity log keeps no text by default.** `AI_AUDIT_RETENTION_DAYS` (`ai.audit_retention_days`) now defaults to 0:
  each AI call keeps only its time, feature, AI and outcome, never what was sent or what came back. The first daily clean-up after
  the upgrade clears the text already kept. An admin who wants the text for checking can still set a number of days.
* If you set a number in Server administration before, that number stays. Set it to 0 there to keep no text.

## 0.21.0 — 2026-11-01

### Upgrading from 0.20 (read this first)

* **Back up first.** Schema step 33 runs at the first start and adds one column, `users.can_choose_ai`, off for everyone.
* Change the image tag to `:0.21`. The shipped deployment files already say `:0.21`.
* Nothing new is switched on until you set `AI_PERSON_ROUTE_CHOICE_ENABLED` and tick people in Server administration → Users.

### Chosen people pick the server's local or cloud AI

* **A new tick box for chosen people.** In Server administration → Users, an admin can tick **May choose the server's local or
  cloud AI** for a person. It works only while `AI_PERSON_ROUTE_CHOICE_ENABLED` is on, and both are off by default. While the
  switch is off nothing changes for anyone. See [docs/ai.md](docs/ai.md#choosing-the-servers-local-or-cloud-ai-yourself).
* **One choice per feature.** That person sees **Choose which AI each feature uses** in Settings → AI features. For photos, meal
  ideas, describing a meal, Ask and recipes they pick **Server default**, **The server's local AI** or **The server's cloud
  AI**. Only an AI the server has is offered.
* **What stays the same.** A feature the admin switched off stays off. Lab report photos are never offered and stay on the local
  AI. The first time a feature goes to the cloud AI, the consent sheet asks first. The privacy filter runs on every cloud
  request. A person's own provider still wins. "Server default" keeps local first, then cloud, exactly as before.
* **Checked on every request.** Untick a person or turn the switch off, and their next request uses the admin's routing again.
  Their choices are kept, so ticking them again brings the choices back. If a chosen AI goes away, that feature is off for them
  until they choose again; it never moves to the other AI on its own.
* Each change of the tick is in the activity log, and each change of a person's choice is in their own activity list.

## 0.20.0 — 2026-10-31

### Upgrading from 0.19 (read this first)

* Back up first. There is no database change.
* Change the image tag to `:0.20`. The shipped deployment files already say `:0.20`.
* The privacy filter is on by itself for every request to a cloud AI. Requests to a local AI are unchanged.

### The privacy filter for cloud AI

* **Names, places and dates come out before a cloud AI sees your words.** Before any request goes to a cloud AI, the server
  replaces your name, your Care team's names, other names after words like "Dr" or "my wife", places, street addresses,
  postcodes, dates, phone numbers, e-mail addresses and record numbers with labels such as `[PERSON_1]`. Your words come back in
  the answer. Health details and amounts stay, because they are the question. See
  [docs/ai.md](docs/ai.md#the-privacy-filter).
* It is always on for every AI that is not your local one, and has no switch. It never changes a request to the local AI.
  Lab report photos still go only to the local AI. It reads text only, not photos or voice recordings.
* "What will be sent?" shows the request after the filter and how many details were replaced. The AI activity list keeps that
  count, never which words they were. The words are held in memory for one request only.
* It is rule-based, with no new package. On the app's test set it removes about 96 % of the details; a name typed in lower case
  with no cue word can get through.

## 0.19.0 — 2026-10-31

Your own list app and recipe import (design note 30, schema step 32).

### Upgrading from 0.18 (read this first)

* **Back up first** (`python -m app.admin backup`). Schema step 32 runs at the first start and adds one table, `list_sync`.
* Change the image tag to `:0.19`. The shipped deployment files already say `:0.19`.
* Nothing new is switched on: `LIST_SYNC_ENABLED` and `RECIPE_IMPORT_ENABLED` are off until you set them.

### Your own list app and recipe import

Both are off until the server owner turns them on, except pasting a recipe's ingredients, which needs no network.

* **Send the shopping list to your own Grocy, KitchenOwl or Mealie.** In Settings → Shopping list app, each person adds their list
  app's address and their key, presses **Test** and picks a list. Plan → Shopping list → **Send to Grocy** (or KitchenOwl,
  Mealie) shows the exact lines first, then adds each ticked food as one item. Only the foods' names and amounts are sent,
  nothing else about you. The key is kept locked on the server and never shown again; a new address needs it again. Off until
  `LIST_SYNC_ENABLED`. A list app on your home network works only when you list it in `LIST_SYNC_ALLOWED_HOSTS` (host names,
  addresses or networks); every other private address stays refused, plain http works only for those, and redirects are never
  followed. See [docs/list-sync.md](docs/list-sync.md).
* **Import a recipe.** Plan → Saved meals → **Import a recipe** reads pasted ingredients, or, with `RECIPE_IMPORT_ENABLED`, a
  recipe page whose link you paste. The server reads the page (never your phone), takes its recipe data, and keeps only the
  link. Each line is matched to a food from your list with its amount; you check or fix every line, or leave it out, before
  **Save recipe**. One serving's numbers and kidney warnings are shown with a plain sentence that they are estimates: sites rarely
  list potassium or phosphorus, and cooking changes them. An amount the app cannot work out stays empty for you to fill in,
  never 0. See [docs/recipe-import.md](docs/recipe-import.md).
* The demo shows a sample Grocy and a sample recipe page, and never leaves the page.
* The security review's fixes are in: one deadline for each whole outside request, list sync never through an outbound
  proxy, and safe handling of odd pages.

### Also

* **Releases tag themselves.** When a release is merged, GitHub now creates the release, its tag and the image on its own.
  Nobody has to push a version tag by hand any more (`.github/workflows/tag-release.yml`).

## 0.18.0 — 2026-10-31

The full **Care team** (design note 29, schema step 31).

### Upgrading from 0.17 (read this first)

* **Back up first** (`python -m app.admin backup`). Schema step 31 runs at the first start. It adds four switches to the Care
  team tables and a table for meal suggestions. Every Care helper stays a Care helper and every Viewer a Viewer.
* Change the image tag to `:0.18`. The shipped deployment files already say `:0.18`.
* Nothing new is switched on. The new switches start off for everyone.
* Going back to 0.17 after this keeps planning rights and drops the rest.

### The full Care team

* **Switches for each person.** In Settings → Care team, **What they may see and do** has one switch for each thing a person may
  see (food log, lab results, weight and blood pressure, symptoms, activity and recovery) and do (plan meals and use the shopping
  list, log food you ate, use your saved meals, suggest meals). Each change is saved at once. Viewer, Care helper and the new
  **Caregiver** are presets of these switches; any other mix shows as **Custom**. Planning, logging, saved meals and suggestions
  need the food log, and the screen asks before sharing it.
* **Caregiver.** Logs food the person ate, marks planned food eaten, and fixes or removes eaten food they added. Every entry says
  "Added by" and their name. They never change food the person logged, targets, labs, profile or medicines.
* **Low treatments stay the person's.** A Caregiver may log a low treatment as eaten, but nobody on a Care team changes,
  removes, moves or marks eaten a low treatment, whoever logged it. The server refuses with one sentence. Nothing warns against
  treating a low.
* **Saved meals for helpers**, off until the person turns them on: list them, add one as planned or eaten, and use them in Plan
  several days. Helpers never change saved meals.
* **Meal suggestions** (design note 21), off until the person turns them on for someone, also for a Viewer such as a coach. A
  suggestion is a day, a meal, foods and a note of up to 280 characters, and shows how it fits the person's day. It waits on the
  person's Plan tab until **Add to my plan** or **No thanks**, or for 14 days. No food for treating a low, and no note about
  lows, insulin, doses, medicines or lab results. At most 10 open from one person and 20 sent a day.
* **Activity and export.** The person's activity shows switch changes, food logged by a helper (once a day) and each suggestion.
  `export.json` gains `care_suggestions`; the import skips it.
* **API.** `PUT /api/me/shares/{id}/switches`; `role` takes `caregiver`; `GET /api/shared/{id}/meals`,
  `POST /api/shared/{id}/meals/{meal_id}/apply`, `POST`/`GET /api/shared/{id}/suggestions`, `GET /api/me/suggestions`,
  `POST /api/me/suggestions/{id}/accept|decline`. A helper's `POST /api/shared/{id}/log` takes `status: "eaten"` when logging is
  on. A helper changing or removing a low treatment now gets 403 with a sentence (was 404).

### Fixed

* Adding a saved meal that holds a food for treating a low now marks that entry as a low treatment, as logging it
  directly does. Before, it was an ordinary entry, so the Care team rules for low treatments did not cover it.
* Tapping **No thanks** just as **Add to my plan** finishes now records only one answer.

## 0.17.0 — 2026-10-31

This version adds **Whoop** to Connected devices, an **Activity and recovery** card in Trends, and a choice to add Whoop's
calories on active days to your calorie target. All of it is off until you set it up.

### Upgrading from 0.16 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.17.0.db`). Schema step 30 runs at the first start. It adds three tables and rebuilds the Care team tables `shares`
   and `care_invites` so a fifth area fits; every row stays. The server also copies the database to `<db>.pre-v30.bak` before
   this step.
2. **Nothing new is switched on.** To use Whoop, register a Whoop developer app (up to 10 Whoop members need no approval) and
   set `WHOOP_ENABLED`, `WHOOP_CLIENT_ID` and `WHOOP_CLIENT_SECRET_FILE`, with `DEVICES_ENABLED` on
   ([devices.md](docs/devices.md#whoop)). The server then needs HTTPS to `api.prod.whoop.com`.
3. **Coming from 0.15 or older**, read [Upgrading from 0.15](#upgrading-from-015-read-this-first) and the notes before it too.
4. **Change the tag** to `:0.17`, or pin a digest from the release notes. The shipped files already say `:0.17`.

### Known limitations

* Not yet tried against a real Whoop account: the code is tested against a fake Whoop.
* Tracker calories can be off by a lot. The extra counts the difference from the person's own quiet days, and the person can
  count only part of it or set a daily ceiling.

### Whoop, Activity and recovery

* **Connect Whoop** in Settings → Connected devices. The server fetches calories burned, strain, recovery, resting heart rate,
  heart rate variability (HRV), sleep and workouts every few hours, from the last 90 days at first. It never asks Whoop for a
  name, an email or body measurements, and sends Whoop nothing about the person.
* **Trends → Activity and recovery** shows the days and workouts of the period, with a table of every day. It shows only when
  there is data. HRV, recovery, sleep and strain are shown, never acted on.
* **Care team:** a fifth area, "activity and recovery". Without it, someone on the Care team sees the base calorie target.
* **Add active-day calories to my target** (off by default): on a day Whoop counts more than your usual quiet day, the
  difference is added to that day's calorie target, as the day goes on. Your usual quiet day is the lower quarter of your own
  Whoop days of the last 4 weeks (14 days needed first). You can count part of it (for example 50 %) and set a daily ceiling.
  Only calories change; protein, potassium, phosphorus, sodium, fluid and carbohydrate targets stay the same. Today shows the
  base target and the extra on separate lines, and on an active day: "Extra calories on active days change your carbs; your
  care team can help you plan insulin for exercise." "What fits now" uses the raised calorie target.
* The export has `activity.csv`, `workouts.csv` and the same data in `export.json`. Importing a file leaves them out:
  connecting Whoop again fetches them.
* The demo shows a sample Whoop connection and sample days.

### Fixed

* **Settings → Connected devices did not show in 0.16.** It shared its page id with Account → Signed-in devices, so Withings
  could not be connected from the screen. It shows now.
* A Care helper's **Plan several days** uses the base calorie target unless the activity area is shared.

## 0.16.0 — 2026-10-31

Version 0.16 adds **Connected devices**: a person can link their Withings scale or blood pressure monitor, and the readings
arrive in the app by themselves. It is off until you set it up. Nothing about the person is sent to Withings.

### Upgrading from 0.15 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.16.0.db`). Schema step 29 runs at
   the first start. It adds two tables and changes nothing that is there.
2. **Coming from 0.14 or older**, read [Upgrading from 0.14](#upgrading-from-014-read-this-first) and the notes before it too.
3. **Change the tag** to `:0.16`, or pin a digest from the release notes. The shipped files already say `:0.16`.
4. **Nothing new is switched on.** To use Withings, register a free Withings developer app and set `DEVICES_ENABLED`,
   `WITHINGS_ENABLED`, `WITHINGS_CLIENT_ID` and `WITHINGS_CLIENT_SECRET_FILE` ([devices.md](docs/devices.md)).

### Known limitations

* Not yet tried against a real Withings account: the code is tested against a fake Withings.
* Deleting an account here does not ask Withings to end its access; the person can do that in their Withings account.

### Connected devices: Withings

* **A Withings scale or blood pressure monitor can fill in the log.** Each person connects their own Withings account in
  **Settings → Connected devices**. The server then fetches their weight, blood pressure and pulse every few hours and adds them
  to Weight and blood pressure, marked "from Withings". **Sync now** fetches at once. Nothing about the person is sent to
  Withings: the server only signs in and reads.
* The server never changes a reading someone typed, does not add the same reading twice, and does not bring back a reading the
  person deleted. Weighings Withings is not sure about (a guest on the scale) are left out.
* **Disconnect** keeps the readings, unless the person ticks "Also delete the readings that came from Withings".
* If Withings stops accepting the sign-in, the section says so and offers **Connect again**.
* Off until you turn it on. You need a free Withings developer app and an `https` `PUBLIC_URL`: set `DEVICES_ENABLED`,
  `WITHINGS_ENABLED`, `WITHINGS_CLIENT_ID` and `WITHINGS_CLIENT_SECRET_FILE`. The steps are in [devices.md](docs/devices.md).
  The server then needs to reach `wbsapi.withings.net`.
* Test accounts cannot connect a device. The demo shows a sample Withings connection.
* Schema step 29 adds two tables. Back up before you upgrade, as always.
* New dependency `tzdata`: the image had no time-zone data, so imported readings would have shown in UTC time.

## 0.15.0 — 2026-10-31

Version 0.15 lets people sign in with Authentik and Google on the same server, adds a choice to sign in only through them,
and lets a token for an outside AI app or a phone shortcut last until you remove it. Nothing new is switched on.

### Upgrading from 0.14 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.15.0.db`). There is no schema step.
2. **Coming from 0.13 or older**, read [Upgrading from 0.13](#upgrading-from-013-read-this-first) and the notes before it too.
3. **Change the tag** to `:0.15`, or pin a digest from the release notes. The shipped files already say `:0.15`.
4. **Nothing changes for your current sign-in.** The `OIDC_ISSUER` variables keep working as the first provider. A second
   provider, `OIDC_ONLY` and never-ending tokens are all off until you set them ([accounts.md](docs/accounts.md)).

### Sign-in with providers

* **Authentik and Google at the same time.** List up to four providers in `OIDC_PROVIDERS`, for example `authentik,google`, and
  give each its own `OIDC_<NAME>_ISSUER`, `OIDC_<NAME>_CLIENT_ID` and `OIDC_<NAME>_CLIENT_SECRET_FILE`. Each gets its own button
  on the sign-in page, the invite page and the "enter your password again" sheet, and its own return address,
  `<PUBLIC_URL>/api/auth/oidc/callback/<name>`. People link each one separately in Settings. A provider can have its own button
  words, allowed email domains, admin groups and new-account switch. **A provider you set up with `OIDC_ISSUER` keeps working as
  it is**, with the same return address and the same links.
* **Provider-only mode.** `OIDC_ONLY=true` turns passwords off: people sign in with a provider button or a passkey. Test accounts
  keep their password. The server does not start with it on and no provider set up. If the provider is down, set
  `OIDC_ONLY=false` and restart to sign in with a password. Server administration warns about this, and also while no admin has
  linked a provider.
* **About this server** lists each provider, its return address and whether the server reached it ("not asked yet" until
  someone presses its button).
* [accounts.md](docs/accounts.md#if-it-doesnt-work) has a new list of what to check when sign-in with a provider does not work,
  and says plainly how to turn on linking by email.

### Tokens

* **Tokens that never expire.** When making a token for an outside AI app or a phone shortcut, people can now choose **Never
  (until you remove it)**. The list shows "never expires", and the app reminds them to remove a token they no longer use. To
  forbid it, set `TOKENS_ALLOW_NEVER_EXPIRING=false` or turn off the switch in Server administration → Server settings; tokens
  made before keep working until they are revoked.

No schema step: nothing to do before you upgrade.

## 0.14.0 — 2026-10-31

Version 0.14 adds the **Care team**: invite a family member or caregiver who already has an account, and let them help plan
meals. It also adds **test accounts** for people who try the app on your server, and makes clear that the AI features are AI.
Nothing new is switched on.

**Before you upgrade, read [Upgrading from 0.13](#upgrading-from-013-read-this-first).** Two schema steps run at the first
start.

### Upgrading from 0.13 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.14.0.db`). Schema steps 27 and 28
   run at the first start. Step 27 gives every existing share the Viewer role, so people keep seeing what they saw. Step 28
   adds test accounts and the feedback table. Nothing that is there changes.
2. **Coming from 0.12 or older**, read [Upgrading from 0.12](#upgrading-from-012-read-this-first) and the notes before it too.
3. **Change the tag** to `:0.14`, or pin a digest from the release notes. The shipped files already say `:0.14`.
4. **Nothing new is switched on.** The Care team needs `SHARING_ENABLED`, as sharing did. Test accounts need
   `TEST_ACCOUNT_ENABLED` and a password in `TEST_ACCOUNT_PASSWORD_FILE` ([accounts.md](docs/accounts.md#test-accounts)).
5. **"Sharing" is now "Care team"** on every screen. The API keeps its old route names.

### Known limitations

* A Care helper plans meals and uses the shopping list. A caregiver who logs eaten food, per-permission switches and using
  the person's saved meals come later.
* Planning for someone else needs a connection; it is not saved for later offline.
* Test accounts need HTTPS, like any server with more than one account. A new test password takes effect at the next
  restart or Reset.

### Care team

* **Settings → Care team** is now its own section near the top of Settings, and Profile links to it. It replaces "Sharing" on
  every screen. When the admin has not turned it on, people see a line saying so, and admins see where to turn it on.
* **Invite someone who already has an account here by user name.** They accept or decline in their own Settings → Care team.
  The screen answers the same whether or not the name is an account. Links still work for everyone else.
* **Two roles**, changed at any time: a **Viewer** looks, as before; a **Care helper** can also plan meals for the person and
  use their shopping list. Existing shares become Viewers. A Care helper never changes eaten food, targets, the profile, labs,
  weight, symptoms or settings, and never changes or removes a planned low treatment. Saved meals are not shared.
* **Planning for someone**: on the Plan tab a Care helper picks "Planning for", sees a banner with whose plan it is, adds and
  changes planned food, plans several days, clears planned days and uses the person's shopping list. Food a helper adds shows
  "Added by" and their name on the person's Today. The person's activity shows invites, answers, role changes and, once a
  day, that a helper changed the plan.
* Schema step 27 runs at the first start: it adds a role to shares (all become Viewer), user name invites, and "added by" on
  log entries. See [accounts.md](docs/accounts.md#care-team) and [design note 25](docs/dev/research/25-care-team.md).
* The demo shows a sample Care team, and planning for a sample person.

### Test accounts

* **Test accounts for testers**, off until you turn them on (`TEST_ACCOUNT_ENABLED`, or Server administration → Server
  settings → Test accounts). The server makes `tester`, who starts with the sample person Sam, and `tester-helper`, a Care
  helper on Sam's Care team. Both use one password from a secret file, `TEST_ACCOUNT_PASSWORD_FILE`. If the file is missing or
  the password is too weak, nothing is made and the log and Server administration say why.
* Test accounts are never admins, can be on a Care team only with each other, and the server's AI is off for them unless you
  set `TEST_ACCOUNT_AI`. Turning them off disables them and signs them out.
* **Send feedback** at the top of every screen, for test accounts only. Only what the tester types is kept, with the screen's
  name, the app version and the time. Admins read it, mark it done and export it in **Server administration → Feedback**.
* **Reset test accounts** in Server administration, or `python -m app.admin reset-test-accounts`, starts both accounts again
  from Sam's sample data. The feedback stays.
* A walk-through for testers on your own server: [docs/test-the-full-app.md](docs/test-the-full-app.md). Schema step 28 runs at
  the first start: it marks test accounts and adds the feedback table. See [accounts.md](docs/accounts.md#test-accounts) and
  [design note 26](docs/dev/research/26-test-accounts.md).

### AI features

* **The AI features say they are AI.** The **Ask** tab is now **Ask AI**, and its screen is the **AI assistant**. Settings →
  **AI ideas** is now **AI features**, and **Assistant access** (tokens for an AI chat app you run elsewhere) is now **Outside
  AI apps**. Both screens say plainly that this is an AI language model, that it can be wrong, that it is not medical advice
  and that it never gives insulin or medicine doses. The AI assistant also says whether it runs on your own server or at a
  cloud AI company.

## 0.13.0 — 2026-10-30

Version 0.13 lets people sign in with Authentik, Google or another OpenID Connect provider. It is off until the admin sets
it up, and nothing changes for anyone until then.

**Before you upgrade, read [Upgrading from 0.12](#upgrading-from-012-read-this-first).** One schema step runs at the first
start. Nothing new is switched on.

### Upgrading from 0.12 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.13.0.db`). Schema step 26 runs at
   the first start. It adds a table for linked sign-ins and a column on sessions, and changes nothing that is there.
2. **Coming from 0.11 or 0.10**, read [Upgrading from 0.11](#upgrading-from-011-read-this-first) too.
3. **Change the tag** to `:0.13`, or pin a digest from the release notes. The shipped files already say `:0.13`.
4. **Nothing new is switched on.** To use a provider, follow
   [Sign in with Authentik, Google or another provider](docs/accounts.md#sign-in-with-authentik-google-or-another-provider).
   Make the provider ask for a second factor: a sign-in through it skips the app's own two-step code.

### Known limitations

* One provider per server.
* Signing out of the app does not sign you out of the provider.
* The sign-in code has been tested against a fake provider and reviewed for security, not yet against a real Authentik or
  Google.

### Sign in with Authentik, Google or another provider

* **A "Sign in with Authentik" (or Google) button**, next to the password form. It uses OpenID Connect and is **off** until you
  set `OIDC_ENABLED`, `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET_FILE` (the secret only as a file). `PUBLIC_URL` is
  needed: the provider's return address is `<PUBLIC_URL>/api/auth/oidc/callback`. A home Authentik on a private address also needs
  `OIDC_ALLOW_PRIVATE_ISSUER=true`. Setup for Authentik and Google: [accounts.md](docs/accounts.md#sign-in-with-authentik-google-or-another-provider).
* **Who gets in** is set in Server administration → Server settings → Single sign-on, or with variables: the button's words
  (`OIDC_BUTTON_LABEL`), new accounts at the first sign-in (`OIDC_ALLOW_SIGNUP`, off), giving someone the account you made for
  their verified email in People, if nobody has used it yet (`OIDC_LINK_BY_EMAIL`, off; never a self-registered or admin account),
  allowed email domains (`OIDC_ALLOWED_DOMAINS`; with Google only Workspace accounts of a listed domain) and admin groups
  (`OIDC_ADMIN_GROUPS`). With signing up off, only linked accounts and invite links get in.
* **The last way to sign in stays.** Removing a passkey is refused when it is the account's only way in (no password and no
  linked sign-in), as removing a link already was.
* **Settings → Account → Linked sign-in** links or removes a provider account, after the password or a passkey. The last way to
  sign in cannot be removed. An invite link can make the account with the provider. When an action asks for the password again,
  **Confirm with …** answers it for someone who has no password. Admins can remove a person's link in People.
* A sign-in through the provider is not asked for the app's two-step code, and "Admins must use two-step sign-in" applies to
  password sign-ins only: make the provider ask for a second factor. Sign-ins through the provider and every link and unlink are
  in the activity log; tokens are never stored or logged.
* Schema step 26 adds the table of links and marks which sessions the provider started. Nothing changes for anyone until you
  switch it on. No new dependency: the signature checks use `cryptography`, which the app already uses.
* Design note: [24 · Sign in with another account](docs/dev/research/24-oidc-sign-in.md).

## 0.12.1 — 2026-10-30

Plans of several days now go up to 60 days, for easier shopping and ordering. You choose which meals may repeat, whether to
plan a snack, and what to do with today's meals that are already past.

**Upgrading from 0.12.0:** change nothing if you track `:0.12`; it moves to 0.12.1 by itself. There is no schema step and
nothing new is switched on. If you use AI, run `scripts/ai_eval.py` again: the prompt changed. From 0.11 or 0.10, follow
[Upgrading from 0.11](#upgrading-from-011-read-this-first).

### For people using the app

* **Plan up to 60 days.** **Plan several days…** has **30 days** and **60 days** next to **7 days** and **14 days**, and
  **Start tomorrow**. Adding a long plan says how far it has got. The shopping list has one line a food, however many days.
* **Meals that may repeat.** Tick breakfast, lunch, dinner or snack to let that meal be the same on following days, for
  example the same breakfast every day. The app remembers your choice.
* **OK to repeat.** On a saved meal in the plan, or in a food's **⋯** menu, choose **OK to repeat**. A plan may then use it
  every day. The plan sheet lists what you marked, with **Remove**.
* **The snack is a choice.** **Plan a snack too** is off at first and remembered.
* **Today's past meals.** When the plan starts today, a meal more than 2 hours past its usual time is not planned. One that
  is less than 2 hours past is asked about: "Lunch was at 12:30. Plan it anyway?" with **Plan it** and **Skip**. A low
  treatment is never touched.
* **Clear planned days is a reset**, and now says so: it takes off every planned food on those days, also food you planned
  yourself. Eaten food and planned low treatments stay. **Undo** right after adding takes off only what that plan added.
* **One set of targets on dialysis days.** The guidelines the app cites give no separate daily potassium, phosphorus or
  sodium targets for dialysis days, so the plan keeps your one set. The gap between sessions is still counted.

### For people who run a server

* **The app no longer shows only its header behind some reverse proxies.** The image allowed 64 open connections, and a
  proxy that opens one per request went over that on a single page load: most script files got "503", and the log said
  "Exceeded concurrency limit". The limit is now 512 and an environment variable, `UVICORN_LIMIT_CONCURRENCY`. See
  [Only the header shows](docs/deployment.md#only-the-header-shows-and-the-log-says-exceeded-concurrency-limit).
* **`PLAN_DAYS_MAX`** (60, 1 to 90) and **`PLAN_DAYS_AI_MAX`** (31) set the most days of one plan, and of one plan whose
  ideas come from AI. The several-days plan uses no AI yet, so the second one changes nothing today. A 60-day plan takes
  about 2 seconds on a laptop. No schema step.
* **If you use AI**, run `scripts/ai_eval.py` again for each model: `PROMPT_VERSION` is now `2026-10-30.1`. The meal
  prompts say what the person marked as OK to repeat, as meal names and ids.
* New routes: `GET /api/guidance/repeat-ok`, `PUT` and `DELETE /api/guidance/repeat-ok/{foods|meals}/{id}`.
  `POST /api/guidance/plan-days` takes `repeat_meals`, `snack` and `skip_first_day`, and answers with `limits` and `choices`.
  `RULES_VERSION` is `2026-10-30.2`.
* **Security: CVE-2026-114613 (High) in the pip wheel** that ships inside the Chainguard Python base image. The app
  never runs pip, but the image scan counts it. The runtime base image digest moved to the fixed build
  (`py3-pip-wheel 26.2.2-r2`).

## 0.12.0 — 2026-10-30

Version 0.12 plans several days at once. On the Plan tab you can plan up to 14 days from your own foods, see each day and
a shopping list first, and add it as planned food. AI meal ideas and recipes are made smaller or changed instead of left
out, and the app says so when it does not start, for example over a VPN.

**Before you upgrade, read [Upgrading from 0.11](#upgrading-from-011-read-this-first).** There is no schema step. Nothing
new is switched on.

### Highlights

* **Plan several days at once**, up to 14, with a preview, a shopping list for those days, **Undo** and **Clear planned
  days…**. Food you ate and planned low treatments always stay.
* **Fewer "The AI ideas did not fit your targets today"**: an idea or recipe that is only too big is made smaller.
* **A message when the app does not start**, with what to change when it happens over a VPN.
* **Changes made while an entry syncs are kept**, and an entry you discard while it syncs is gone from the server too.
* **Easier to use with bigger text, the keyboard and in the dark theme.** Field edges stand out.

### Upgrading from 0.11 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.12.0.db`). There is no schema
   step in 0.12.
2. **Coming from 0.10**, read [Upgrading from 0.10](#upgrading-from-010-read-this-first) too. Schema step 25 runs at the
   first start.
3. **Change the tag** to `:0.12`, or pin a digest from the release notes. The shipped files already say `:0.12`.
4. **Nothing new is switched on.** Planning several days uses the app's own rules and needs no setting.
5. **If you use AI**, run `scripts/ai_eval.py` again for each model: `PROMPT_VERSION` is now `2026-10-29.1`.
6. **If you reach the server over a VPN** such as NetBird, see [Only the header shows over a VPN](docs/deployment.md#only-the-header-shows-over-a-vpn).
   The fix is in the network, not the app.

### Known limitations

* A plan covers at most 14 days, and every day uses the same targets; dialysis days are marked but not given their own.
* The same meal is not planned on either of the 2 days before, unless nothing else fits. You cannot choose to repeat a
  breakfast every day yet.
* Every account still needs a password.
* The iPhone app is built and tested in CI, but putting it on a phone needs the owner's Apple Developer account.

### For people using the app

* **Plan several days at once.** On the Plan tab, **Plan several days…** plans up to 14 days from your own foods. Choose the
  first day and how many days, or tap **Rest of this week**, **7 days** or **14 days**. You see each day's meals and totals and a
  shopping list for those days before anything is saved. **Add to plan** asks first and adds the food as planned, never as
  eaten. **Undo** takes it off again, and **Clear planned days…** takes the planned food off those days. Food you ate and planned
  low treatments always stay. The same meal is not planned two days in a row unless nothing else fits. See
  [Planning meals](handbook/docs/app/planning-and-menus.md).
* **A message when the app does not start.** If the app's files do not finish loading, the page no longer shows only the
  header. After about 8 seconds it says "The app did not start", with **Reload** and a link to what to change on the server.
  If a script fails, it says so at once. Over a VPN such as NetBird this is often packets too big for the tunnel: see
  "Only the header shows over a VPN" in [`docs/deployment.md`](docs/deployment.md#only-the-header-shows-over-a-vpn).
* **Fewer "The AI ideas did not fit your targets today".** When an AI meal idea is only too big, the app now makes the portion
  smaller and shows the idea with "The app made a portion smaller so the meal fits your targets." See [`docs/ai.md`](docs/ai.md).
* **An AI recipe with too much of one food is made smaller, not left out.** The app fits it like any other recipe and says
  "The app made a portion smaller so the recipe fits your targets.", or "The app changed a food…" when it swapped the food.
* **A new sharing link stays on the screen.** Stopping a share or cancelling another link just after making one no longer
  hides the new link. It stays until it is used or cancelled.
* **A device you signed out stays gone.** In Settings → Signed-in devices, a slow earlier load can no longer bring it back.
* **A failed food search says so.** On the Add tab, the old results are cleared and you see "Could not search" with **Retry**.
* **Symptoms, weight and blood pressure load on their own.** When you change the date on Today, the Symptoms card clears
  and says it is loading. Neither card waits for the food log any more, so a slow or failed food day cannot leave the other
  day's symptoms or weights on screen. If a card cannot load, **Try again** shows, also after you had to sign in again.
* **Undo in Fit to my targets belongs to the recipe you replaced.** If you opened another recipe while **Replace** was still
  saving, the new recipe could get the first one's **Undo**, and pressing it wrote the first recipe over the second. Now Undo
  always puts back the recipe you replaced. Changing the fit target clears an older Replace question.
* **Add a recipe to a day by servings.** For a recipe, **Add to a day** now asks for **Servings to add** and starts at 1, so it
  adds one serving, the amount the recipe card shows. Before, it asked for a scale and 1 added the whole pot. If you used to
  type a fraction such as 0.25 for one serving of a recipe that makes 4, type 1 now. The preview shows what will be added.
  Plain saved meals still use Scale.
* **A change made while an entry syncs is no longer lost.** Edit or delete a waiting entry as it is being sent, and your
  change now follows it to the server.
* **An entry you discard while it syncs is gone from your server too.** Before, discarding it in Settings or with **Sign out
  and lose them** could leave it there. Saving an entry you opened just before it synced now works too.

* **Bigger text works.** The text now follows the text size you set in your browser. At twice the size, nothing runs off the
  side of the screen: long button words wrap, the meal choices keep every word, and the week on Plan and the boxes on Profile
  make room.
* **You can always see where you are with the keyboard.** With Tab, a button never hides under the tab bar at the bottom of a
  phone screen, the calendar button in a date or time field shows the focus outline, and the meal choices in the entry sheet
  scroll into view.
* **Easier to read in the dark theme.** The web address field of a saved meal looks like the other fields, and the grey hint
  text in it and in the steps box is easier to read.
* **Fields are easier to see.** The edge of each text box, drop-down list and choice box is darker in the light theme and
  lighter in the dark one, so you can tell where to type or tap. Cards and the lines between rows look the same as before.
* **The handbook's search box has an edge.** In the header it was a darker green box with no edge; on a phone the open box
  now has a line under it.

### For people who run a server

* **Two new routes.** `POST /api/guidance/plan-days` plans 1 to 14 days and writes nothing. `POST /api/log/clear-planned` takes the
  planned food off up to 14 days, or only the entries you name; it never deletes eaten food or a planned low treatment. The
  guidance rules version is now `2026-10-30.1`. The Chromium check is `python tools/e2e/plandays.py`.
* **New `PROMPT_VERSION` (`2026-10-29.1`).** Each meal candidate now tells the AI the most of it the app accepts. Run
  `scripts/ai_eval.py` again for each model you use. The report also counts `ideas_lowered`, the ideas the app made smaller.
* **An automated accessibility check.** `python tools/e2e/a11y.py` tabs through the main screens and sheets at phone and desktop
  size, light and dark, and checks names, text at twice the size and contrast. Run it before the check on real phones
  ([docs/maintainers.md](docs/maintainers.md)). It also checks that the edge of every field and choice box stands out 3:1.

## 0.11.0 — 2026-10-29

Version 0.11 makes daily logging easier to trust. Numbers a food does not list now say "not listed" or "≥" everywhere,
answers that arrive late no longer jump in, and a failed save keeps your sheet open with the message on top. Questions about
doses or lab results never go to the AI. A share can end on a date, and someone who shares with you can show you their Trends.

**Before you upgrade, read [Upgrading from 0.10](#upgrading-from-010-read-this-first).** One schema step runs at the first
start. Nothing new is switched on.

### Highlights

* **"Not listed" and "≥" everywhere**: meal ideas, swaps, Fit to my targets, saved meals and the day plan no longer show 0 for
  a value a food does not list.
* **Dose and lab questions never go to the AI.** They get an **Ask your care team** card instead.
* **Late answers no longer jump in**: AI ideas, barcodes, label photos, USDA searches and days you moved away from.
* **A failed save keeps your sheet**, with the message on top.
* **Sharing**: a share can end on a date, and a person who shares with you can show you their Trends.
* **Share or copy the shopping list**, and **Other ideas** for AI meals and recipes.
* **A reminder to back up**, also for backups that run outside the app.

### Upgrading from 0.10 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.11.0.db`). Schema step 25 runs at
   the first start. It adds two columns to `shares`, and shares made before last until someone stops them.
2. **Coming from 0.9 or older**, read [Upgrading from 0.9](#upgrading-from-09-read-this-first) too. All the database steps run
   in one start.
3. **Change the tag** to `:0.11`, or pin a digest from the release notes. The shipped files already say `:0.11`.
4. **Nothing new is switched on.** The backup note shows in About this server after 7 days without a backup.
   `BACKUP_REMINDER_DAYS=0` turns it off. If your backups run outside the app, end the job with
   `python -m app.admin record-backup`.
5. **If you run `scripts/ai_eval.py`**, it now sends your `AI_MAX_TOKENS`, `AI_STRUCTURED_OUTPUT`, `AI_REASONING_EFFORT` and
   `AI_CONTEXT_TOKENS` (or the `AI_CLOUD_*` ones with `--role cloud`), so its numbers can differ from an older run.

### Known limitations

* AI meal ideas can still be dropped when a portion is too large for your targets, and then the app shows its own meals.
  A fix that makes the portion smaller instead is planned for the next release.
* Every account still needs a password.
* The iPhone app is built and tested in CI, but putting it on a phone needs the owner's Apple Developer account.

### For people using the app

* **A share can end on a date.** When you make a sharing link, pick how long it lasts: until you stop it, a week, 30 days,
  90 days or a year. On that day the share stops by itself, and your activity says so. Both of you see the end date. See
  [`docs/accounts.md`](docs/accounts.md#sharing-with-a-caregiver).

* **Trends for someone who shares with you.** Under Settings → Account → Sharing → Shared with you, **Trends** shows their charts,
  period summary, symptoms and weight and blood pressure, read-only, with a banner. Parts they did not share say so.
  Their weight chart uses their dry weight, never yours: if their profile cannot be loaded, the dry-weight line is left out.
  When you switch person or period, the old charts, symptoms and weights clear while the new ones load. If a part cannot load,
  **Retry** shows.

* **Meal suggestions say "≥" or "not listed" too.** The meals in What fits now, the day plan, AI meal ideas and the
  "Add a saved meal" sheet no longer show 0 for a value a food does not list.
* **Swap ideas and Fit to my targets say "not listed" or "at least" too.** A swap idea, its smaller portion and a low
  treatment say "potassium not listed" when the food does not list it, instead of 0 or nothing. On Fit to my targets, a
  number that leaves out a food shows as "≥" on a grey row, and each change line says "at least". The preview while you make
  or change a saved meal says "not listed" and "≥" the same way.
* **Share or copy the shopping list.** Plan → Shopping list has **Share list** (on a phone) and **Copy list**: what is not
  ticked yet, as text, for any list app.
* **Show other foods.** What fits now has a **Show other foods** button that finds foods not already on the list, and
  **Back to the first choices** to start over. AI meal ideas have **Other ideas** and AI recipes **Other recipes**, which ask
  the AI again without the foods it already suggested. See [`docs/guidance.md`](docs/guidance.md).
* **Error messages show over an open sheet.** When a save fails in a sheet, such as Add weight, Add blood pressure, a food
  entry or a saved meal, the message now shows on top of the sheet and screen readers read it. Before, it was hidden
  behind the sheet. The sheet keeps what you typed, so you can press Save again.
* **The weight card shows the right day.** While another day loads, the Weight and blood pressure card on Today says
  "Loading weights and blood pressure…". Before, it kept showing the previous day's weights, alarm and goal under the new
  date. If the day cannot load, **Try again** shows.
* **Suggested targets never replace what you typed.** If you change your details or targets in Profile while a suggestion
  is loading, the app keeps your entries and asks you to suggest again.
* **Today no longer shows the wrong day's food.** If a day fails to load, the page says so and offers **Retry**, instead of
  leaving the previous day's meals and totals under the new date.
* **Saved meals say "not listed" instead of 0.** When none of a saved meal's foods list potassium or phosphorus, Plan and the
  Add tab's shortcuts say "not listed". When only some do, the number shows as "≥", as on Today.
* **A fitted recipe can always be saved.** A recipe that makes 100 servings and fits as half a serving used to be refused
  (200 servings is over the limit of 100). Now each serving is made the size that fits, and the recipe still makes 100.
* **Dose and lab questions never go to AI.** "Describe a meal" text that also asks about insulin, a medicine or supplement dose,
  a lab result or a diagnosis gets an **Ask your care team** card, and the AI is not called. Before, the AI was sent the question,
  read the foods and said nothing about it.
* **Screens no longer show an answer for something you have moved away from.** If you change the meal or day while AI meal ideas
  or recipes are loading, the old answer is not shown, so **Add to plan** cannot put it under the wrong meal. After you save a lab
  result or change your profile, a slower older read cannot bring back the previous values or potassium alert. A shared food day
  shows the day you picked last, with **Retry** if it cannot load. A sharing link's **Accept** button always belongs to the link
  you opened last. A slow read of your profile or saved meals can no longer undo a save or an import you just made.
* **A late barcode or label answer no longer jumps in.** If you close Scan while a barcode is being looked up, the food no
  longer opens on its own later. If you remove or change the label photo, or close Quick add, before the AI has read it,
  its answer no longer fills in the form over what you typed.
* **Search USDA shows one list.** Searching twice before USDA answered could mix both answers in one list. Now you see only
  the newest search. If you close the sheet while a food is importing, it no longer opens on its own.
* **Server administration shows each part once.** Tapping the shield twice on a slow connection could list People,
  Server settings and the rest twice.
* **Ask keeps what you typed while you waited.** When a question got no answer, it went back into the box and wiped your
  next question. Now both are there.

### For people who run a server

* **`scripts/ai_eval.py` sends what your server sends.** It reads `AI_MAX_TOKENS`, `AI_STRUCTURED_OUTPUT`, `AI_REASONING_EFFORT`
  and `AI_CONTEXT_TOKENS`, or their `AI_CLOUD_*` twins with `--role cloud`, and the report records them. Before, a cloud run always
  tested `json_schema` and 1,500 tokens. A run longer than 10 minutes no longer stops with "Please enter your password again".

* **A reminder to back up.** Server administration → About this server says when no backup was taken in the last 7 days, or
  ever, with the command and a link to the restore steps. `BACKUP_REMINDER_DAYS` changes the 7 days, and `0` turns it off. If
  your backups run outside the app, such as a volume snapshot, end the job with `python -m app.admin record-backup`. A new test restores a backup into an empty server and finds every
  entry, saved meal and target again.
* **A release gate for real phones.** A release now waits for a person to check it on an iPhone offline, with the largest
  text, by keyboard only, and with VoiceOver and TalkBack ([`docs/maintainers.md`](docs/maintainers.md#release-process)).
* **`python -m app.admin env-template`** prints every setting's variable as a `.env` file to fill in, with what each does, its
  values and its default. It is made from the app, so it matches the version you run. `--initial-only` starts it with
  `SETTINGS_INITIAL_ONLY=*`. See [`docs/deployment.md`](docs/deployment.md#set-it-up-by-code).
* Schema step 25 adds two columns to `shares` at the first start. Shares made before last until someone stops them, as before.

### Security

* **A share without weight and blood pressure no longer shows the profile weight.** `GET /api/shared/{id}/profile` gave the
  weight saved in the owner's profile to every share, also one of only the food log, labs or symptoms. It is now `null` unless
  weight and blood pressure were shared. Nothing else in the answer changed.

## 0.10.0 — 2026-10-29

Version 0.10 lets a person share their log, read-only, with a caregiver or dietitian, and makes passkeys and the iPhone app
easier to use. A server can now be set up from its environment alone. Sharing is off until the admin turns it on.

**Before you upgrade, read [Upgrading from 0.9](#upgrading-from-09-read-this-first).** One schema step runs at the first start.
Nothing new is switched on.

### Highlights

* **Read-only sharing** in **Settings → Account → Sharing**: a link for someone with an account on your server, who can then
  look at your summary and your days and never change anything.
* **Passkeys in more places**: in the sign-in box's suggestions, and instead of retyping your password.
* **A QR code to pair the iPhone app** with your server.
* **Set the server up by code**: a variable for every server setting, and `SETTINGS_INITIAL_ONLY` for first values an admin can
  change in the app later.

### Upgrading from 0.9 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.10.0.db`). Schema step 24 (sharing)
   runs at the first start. It adds a table and changes nothing that is there.
2. **Coming from 0.8 or older**, read [Upgrading from 0.8](#upgrading-from-08-read-this-first) too. All the database steps run in
   one start.
3. **Change the tag** to `:0.10`, or pin a digest from the release notes. The shipped files already say `:0.10`.
4. **Nothing new is switched on.** Sharing is off until you set `SHARING_ENABLED=true` or turn it on in Server settings.
   Settings you set in the environment still lock, as before.
5. **The iPhone QR code needs HTTPS.** It uses `PUBLIC_URL`, or else the address the page was opened at. Over plain HTTP the page
   shows no code, and pairing by hand still works.

### Known limitations

* A share has no end date: it lasts until either person stops it.
* A shared view shows the summary and single days, not the Trends charts.
* Every account still needs a password.
* The iPhone app is built and tested in CI, but putting it on a phone needs the owner's Apple Developer account.

### For people using the app

* **Share your log, read-only, with a caregiver or dietitian.** In Settings → Account → Sharing, tick what to share (food log,
  lab results, weight and blood pressure, symptoms) and send the link to someone with an account on your server. Once they
  accept, they can look at your summary and your days, and never change anything. Either of you can stop at any time. Your admin
  turns it on first. See [`docs/accounts.md`](docs/accounts.md#sharing-with-a-caregiver).
* **A QR code to pair the iPhone app.** When you make a phone token in Settings → Phone shortcuts, the page also shows a QR code.
  Point the iPhone Camera at it and the iPhone app opens, asks "Pair with" your server, and saves the address and the token
  when you say yes. The code needs the server's `https://` address. See [`docs/push.md`](docs/push.md#pairing-the-iphone-app-by-qr-code).
* **Passkeys in the sign-in box.** On browsers that support it, tapping the user name box lists your passkeys for this server.
  Picking one signs you in, as **Sign in with a passkey** does.
* **A passkey instead of retyping your password.** When an action asks for your password again (adding a passkey, changing a
  key, exporting your data), the sheet now has **Use a passkey instead** if you have a passkey. Your fingerprint, face or PIN
  answers it. Only your own passkeys count, and five failures in a row sign the device out, as wrong passwords do. See
  [`docs/accounts.md`](docs/accounts.md#passkeys).

### For people who run a server

* **Set the server up by code.** Every server setting now has an environment variable, including the twelve that had none
  (`INVITE_TTL_DAYS`, `USDA_SHARED_ENABLED`, `USDA_ALLOW_USER_KEYS`, `LAB_RULES_ENABLED`, `LAB_FRESH_DAYS_*`, `DEFAULT_ACTIVITY`,
  `UI_THEME`, `LAB_UNITS`, `WEIGHT_UNITS`). A variable still locks its setting. List it in `SETTINGS_INITIAL_ONLY` (or write
  `*`) and it becomes a first value instead: written on the first start, then changeable in the app, and a restart keeps the
  change. With `ADMIN_USERNAME` and `ADMIN_PASSWORD_FILE`, a script or an AI agent can set a server up with no clicks. See
  [`docs/deployment.md`](docs/deployment.md#set-it-up-by-code).
* **Sharing is off until you turn it on:** `SHARING_ENABLED=true`, or Server administration → Server settings → Sharing. Schema
  step 24 adds the `shares` table at the first start; nobody shares anything until they make a link. Server administration →
  People shows who shares and has **End sharing**.

## 0.9.0 — 2026-10-29

Version 0.9 makes signing in safer. Anyone with a password can now add a second step, a 6-digit code from an authenticator app,
and can add passkeys to sign in with a fingerprint, face or phone PIN. A server can require two-step sign-in for its admins. All of
it is off until a person, or the admin, turns it on.

**Before you upgrade, read [Upgrading from 0.8](#upgrading-from-08-read-this-first).** Two schema steps run at the first start.
Nothing new is switched on.

### Highlights

* **Two-step sign-in** in **Settings → Account**: a QR code for an authenticator app, then a code at every sign-in, and ten
  recovery codes for a lost phone.
* **Passkeys** in **Settings → Account**, and **Sign in with a passkey** on the sign-in page. No password or code is typed. The
  password keeps working.
* **Admins must use two-step sign-in**, a switch in **Server administration → Server settings**, or
  `AUTH_REQUIRE_TWO_STEP_ADMINS=true`.
* **A way back in** for each: an admin removes a person's two-step sign-in or passkeys in **People**, and so does
  `python -m app.admin remove-two-step` or `remove-passkeys`.

### Upgrading from 0.8 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.9.0.db`). Schema steps 22 (two-step
   sign-in) and 23 (passkeys) run at the first start. They add tables and change nothing that is there.
2. **Coming from 0.7 or older**, read [Upgrading from 0.7](#upgrading-from-07-read-this-first) too. All the database steps run in
   one start.
3. **Change the tag** to `:0.9`, or pin a digest from the release notes. The shipped files already say `:0.9`.
4. **Nothing new is switched on.** Nobody has two-step sign-in or a passkey after the upgrade, and admins are not made to use it
   until you turn the switch on. You can turn it on only after turning on your own.
5. **For passkeys, set `PUBLIC_URL`** to the address people open, such as `https://kidney.example.org`. Browsers make passkeys only
   for a name over HTTPS (or `localhost`), never for an IP address.
6. **`SECRET_KEY` now also protects the two-step secrets.** Keep backing it up apart from `kidney.db`. If it is lost, people sign in
   with a recovery code, or you remove their two-step sign-in.

### Known limitations

* Sensitive changes still ask for the password again, also for someone who signed in with a passkey.
* Every account needs a password. Accounts with passkeys only, and passkeys in the username box's suggestions, are for later.
* The iPhone app is built and tested in CI, but putting it on a phone needs the owner's Apple Developer account.

### For people who run a server

* **Two-step sign-in.** Anyone with a password can turn it on in **Settings → Account → Two-step sign-in**. Signing in then needs a
  6-digit code from an authenticator app on their phone too, and ten recovery codes cover a lost phone. It is off until a person turns
  it on. A lost phone and lost codes: **Server administration → People → Remove two-step sign-in**, or
  `python -m app.admin remove-two-step USERNAME`. The QR code is drawn in the browser from a vendored library, so the secret goes to
  no other site. Schema step 22 adds two tables and changes nothing else. See [`docs/accounts.md`](docs/accounts.md#two-step-sign-in)
  and [design note 17](docs/dev/research/17-two-step-sign-in.md).
* **Admins can be made to use two-step sign-in.** A new switch, **Server administration → Server settings → Admins must use two-step
  sign-in**, or `AUTH_REQUIRE_TWO_STEP_ADMINS=true`. While it is on, an admin without two-step sign-in can still use the app, but
  Server administration only shows a note sending them to turn it on. You can turn the switch on only after turning on your own.
  It is off by default.
* **Passkeys.** Anyone with a password can add passkeys in **Settings → Account → Passkeys** and then use **Sign in with a passkey**:
  the phone or computer asks for a fingerprint, face or PIN, and no password or code is typed. The password keeps working. Passkeys
  need the server's name, not an IP address: set `PUBLIC_URL` to the address people open. A lost device: **Server administration →
  People → Remove passkeys**, or `python -m app.admin remove-passkeys USERNAME`. No new dependency; the checks are tested against the
  W3C test vectors and Chromium's virtual authenticator. Schema step 23 adds one table and changes nothing else. See
  [`docs/accounts.md`](docs/accounts.md#passkeys) and [design note 18](docs/dev/research/18-passkeys.md).

### For contributors

* **The first part of the iOS app.** `ios/KidneyHealthCore` is a Swift package with the rules the Health sync app must share with the
  server: ranges, the time of day a reading gets, the watch rule, kilogram rounding, the key that stops a reading being added twice,
  and requests of at most 50 rows. It checks each row the way the phone route does before sending, because one refused row would block the
  whole request. It has no dependencies. CI runs `swift test` on Linux against `tests/data/body_vectors.json`,
  `apple_health_vectors.json` and the new `push_vectors.json` (`tests/data/gen_push_vectors.py`). See
  [note 15](docs/dev/research/15-native-ios-app.md).
* **The iPhone app, ready to sign.** `ios/KidneyHealthSync` reads new weights and blood pressure readings from Apple Health and sends
  them to your server with a phone token. It reads nothing else and never writes to Health. The first sync starts three months back.
  CI builds it and runs its tests in the iPhone simulator. Putting it on a phone needs the owner's Apple Developer account, which is the
  next step. See [`ios/README.md`](ios/README.md).
* **Test connection in the iPhone app.** A new route, `GET /push/v1/check`, tells a phone whether its token works without sending
  anything. It takes the same token as `POST /push/v1/body` and counts toward the same 60 requests an hour. If a reverse proxy lists
  the paths it passes on, `/push/v1/` already covers it. The second host name in `deploy/caddy/Caddyfile.example` now passes it too.
  See [`docs/push.md`](docs/push.md#testing-a-token).

## 0.8.0 — 2026-10-28

Version 0.8 adds recipes from AI. If your server offers it, the AI can suggest a recipe for a meal or rework one of yours. The AI
only picks foods and amounts from a list the app's rules made. The app works out every number, fits the recipe to your targets the
same way **Fit to my targets** does, and lists what it changed. Nothing is saved until you tap.

**Before you upgrade, read [Upgrading from 0.7](#upgrading-from-07-read-this-first).** There is no schema step, and nothing new is
switched on.

### Highlights

* **Suggest recipes with AI** in Plan, and **Rework with AI** in the Fit to my targets sheet. Each card shows the foods for the
  whole pot and one serving's numbers. **Save recipe**, **Add to plan** and **Dismiss** do what they say.
* **What is never sent:** a recipe's name, note, steps and link. A saved recipe with a food you use to treat a low is never sent.
* **Low treatments, alcohol, foods to avoid with kidney disease, "Not for me" foods, table salt and salt substitutes** are never
  offered to the AI, and the app checks the answer for them again.
* **Cooking steps written by AI are off** until an admin turns them on after a live test run.

### Upgrading from 0.7 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.8.0.db`). This release has no schema
   step, but keep the habit.
2. **Coming from 0.6**, schema step 21 runs at the first start; from 0.5, steps 20 and 21 do. Read
   [Upgrading from 0.6 or 0.5](#upgrading-from-06-or-05-read-this-first) too.
3. **Change the tag** to `:0.8`, or pin a digest from the release notes. The shipped files already say `:0.8`.
4. **Nothing new is switched on.** The new AI feature `recipes` runs on the local AI by default (`AI_ROUTE_RECIPES=local`), and only
   for people who agree to Meal data. AI cooking steps stay off until you set `AI_RECIPE_STEPS=true`.
5. **Everyone who uses AI is asked to agree to Meal data again** (`POLICY_VERSION` `2026-10-27.1`), because it now covers a
   recipe's foods and amounts.
6. **New `PROMPT_VERSION` (`2026-10-27.2`).** Run `scripts/ai_eval.py` again for each model you use. The report now measures
   recipes too, with three new gates.

### Known limitations

* AI cooking steps stay off until the owner's live run of `scripts/ai_eval.py` on the cloud chain shows no unsafe step and a
  surviving recipe in at least 70 % of cases.
* The recipe rules, like the rest of Fit to my targets, wait for a dietitian's review (`handbook/REVIEW.md`).
* Values are estimates from the foods in the recipe. Cooking losses are not counted.

### For people using the app

* **Recipes from AI (optional).** If your server offers it, Plan has **Suggest recipes with AI** and the Fit to my targets sheet
  has **Rework with AI**. The AI picks foods the app's rules chose; the app works out every number, fits the recipe to your
  targets and lists what it changed. **Save recipe** adds it to your saved meals; nothing is saved before you tap. Your
  recipe's name, note, steps and link are never sent. See
  [Planning and menus](handbook/docs/app/planning-and-menus.md#recipes-from-ai-optional).

### For people who run a server

* **AI recipes.** `POST /api/ai/recipes` suggests up to two recipes for a meal, or reworks one of yours, from
  foods the rules chose. The app works out every number, fits the recipe to your targets as Fit to my targets does, and saves
  nothing. It is a new feature `recipes`: `AI_ROUTE_RECIPES` (default `local`) says where it runs, and it is agreed under the
  Meal data consent. Cooking steps written by AI stay off until you set `AI_RECIPE_STEPS=true` after a live run. See
  [docs/ai.md](docs/ai.md#recipes-that-fit).
* **Everyone is asked to agree to Meal data again**, because it now covers a recipe's foods and amounts (`POLICY_VERSION`
  2026-10-27.1).
* **New `PROMPT_VERSION` (`2026-10-27.2`).** Run `scripts/ai_eval.py` again for the models you use. The report now measures
  recipes too, with three new gates.

### For contributors

* 21 new golden cases (`tests/ai_golden/recipes-*.json` and one privacy case), `tests/test_ai_recipes.py`,
  `tests/test_ai_recipe_steps.py`, `tests/test_recipes_ai_ui.py`, and the Chromium walk `tools/e2e/recipes_ai.py`.

## 0.7.0 — 2026-10-27

Version 0.7 is about recipes. A saved meal can now be a recipe that makes several servings, with steps and a link. **Fit to my
targets** checks one serving against a meal today or against what is left today. If it does not fit, the app changes the recipe
itself and lists every change: it lowers amounts, swaps a food or offers a smaller serving. No AI is involved, and nothing new is
sent anywhere.

**Before you upgrade, read [Upgrading from 0.6 or 0.5](#upgrading-from-06-or-05-read-this-first).** The first start migrates the
database (schema step 21); take a backup first.

### Highlights

* **Recipes.** A saved meal can hold the amounts for the whole pot, how many servings it makes, cooking steps and a source link. The
  list shows one serving's numbers.
* **Fit to my targets.** Amounts go down (never protein, never below half), at most 2 foods are swapped (never one you use to treat a
  low), or a smaller serving is offered. Save the result as a new recipe, or replace yours with a confirm and Undo.
* **What fits now judges a recipe one serving at a time.** A 4-serving stew saved by Ask is no longer judged as one meal.

### Upgrading from 0.6 or 0.5 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.7.0.db`). The first start runs schema step
   21: saved meals gain three columns for recipes. A recipe saved by Ask or an assistant gets its servings and link copied from its
   note; no note changes.
2. **Coming from 0.5**, step 20 runs in the same start. Read [Upgrading from 0.5](#upgrading-from-05-read-this-first) too.
3. **Change the tag** to `:0.7`, or pin a digest from the release notes. The shipped files already say `:0.7`.
4. **Nothing new is switched on, and there is no new setting.**
5. **New `RULES_VERSION` (`2026-10-27.1`)** for the six recipe numbers. Earlier guidance answers keep their old version.

### Known limitations

* Recipes from the AI (phase 3 of [note 16](docs/dev/research/16-recipes-that-fit.md)) are not built yet.
* The half floor, the protein rule and the order of changes wait for a dietitian's review (`handbook/REVIEW.md`).
* Values are estimates from the foods you entered. Cooking losses, such as potassium that leaches into boiling water, are not counted.

### For people using the app

* **Recipes, and "Fit to my targets".** A saved meal can now be a recipe: put the amounts for the whole pot in its foods, how many
  servings it makes in **Makes**, and if you like the cooking steps and a link to where it came from. The list shows one serving's
  numbers. **Fit to my targets** on any saved meal checks one serving against a meal today or against what is left today. If it does
  not fit, the app lowers amounts (never protein, never below half), swaps a food (never one you use to treat a low) or offers a
  smaller serving, and lists every change. **Save as a new recipe** keeps yours and adds "<name> (fitted)"; **Replace this recipe**
  asks first, shows carbohydrate per serving before and after, and can be undone. It works in the demo too. See
  [Planning and menus](handbook/docs/app/planning-and-menus.md#fit-to-my-targets).

* **A recipe saved by Ask or a connected assistant is now judged one serving at a time in What fits now.** Such a recipe holds the
  amounts for the whole pot. Until now What fits now judged the whole pot as one meal, so a 4-serving stew almost never fitted. It now
  divides by the number of servings first. Plain saved meals are unchanged.

### For people who run a server

* **Schema step 21.** Saved meals gain three columns for recipes: how many servings the items make, cooking steps and a source link
  (never opened). A recipe saved by Ask or MCP before this release has its count and link in the note as "Makes 4 servings. Source:
  …"; the step copies them into the new columns and leaves the note as it is. Take a backup before the first start.
* **API.** `POST` and `PUT /api/meals` accept `servings_made`, `steps` and `source_url`; a `PUT` that leaves one out keeps it, and
  `null` clears it. Every saved meal now also gives `per_serving` (null when no food lists a nutrient, never 0) and `unknown` (how
  many foods do not list it). The export and import carry the three fields. `save_recipe` (Ask and MCP) writes the columns and no
  longer writes the sentence into the note. Nothing existing was removed.

* **`POST /api/guidance/fit-recipe`, new.** It checks one serving of a recipe against a meal or against what is left today. When it
  does not fit, it lowers amounts (never a protein food, never below half), swaps a food (at most 2) or suggests a smaller serving,
  and lists every change in plain words with the app's figures. It computes only and saves nothing.
  `RULES_VERSION` is `2026-10-27.1`; the six new numbers are in [docs/guidance.md](docs/guidance.md#recipes-that-fit).

### For contributors

* `app/static/js/engine/guidance/recipes.js` is the demo's twin of the engine; 11 recipe cases are in
  `tests/data/guidance_vectors.json` and replay in Node. `handbook/REVIEW.md` lists the half floor, the protein rule and the order for
  a dietitian to confirm.
* New tests: `tests/test_recipes_ui.py`, `tests/guidance/test_recipe_fit.py` (the engine and the route), `tests/test_migration_m021.py`, `tests/test_recipes_api.py`, and a What fits now case in
  `tests/guidance/test_api_guidance.py`. Phases 0 to 2 of [note 16](docs/dev/research/16-recipes-that-fit.md), the fit without AI.
  AI recipes (phase 3) come next.

## 0.6.0 — 2026-10-27

Version 0.6 is about the AI helpers. A server can now have a local AI and a cloud AI, both set from the environment, and the cloud
one can be a proxy that tries one company and then another. The consent sheet names every company that may see a request. Server
administration shows how well each AI is doing, so a model that answers "nothing fits" to every meal idea is easy to spot. The
answer format now asks for the ideas before "nothing fits", which helps small local models. Two access fixes came out of a review
of who can reach what. As before, everything that sends data off your server is **off until an admin turns it on**, and lab report
photos go only to the local AI.

**Before you upgrade, read [Upgrading from 0.5](#upgrading-from-05-read-this-first).** The first start migrates the database (schema
step 20); take a backup first.

### Highlights

* **A local AI and a cloud AI, both from the environment** (`AI_CLOUD_PROVIDER` and the other `AI_CLOUD_` settings).
* **The consent sheet names the company behind a proxy**, or each company of a chain, in the order they are tried.
* **How well each AI is doing**, in Server administration → AI providers: counts of usable answers, and whether the model passed
  `scripts/ai_eval.py`. It only advises; it never turns a feature off or moves it to another AI.
* **The answer comes before "nothing fits"** in meal ideas, re-order, swaps, plans and describe a meal.
* **Security:** changing `AUTH_MODE` ends every assistant and phone-shortcut token, and the database files are `0600` whatever the umask.

### Upgrading from 0.5 (read this first)

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.6.0.db`). The first start runs schema step
   20: the AI provider list gains `env_slot` and `upstream`. The provider you have keeps every setting.
2. **Change the tag** from `:0.5` to `:0.6`, or pin a digest from the release notes. The shipped files already say `:0.6`.
3. **Nothing new is switched on.** `AI_CLOUD_PROVIDER` and `AI_EVAL_REPORTS_DIR` do nothing until you set them. If you set
   `AI_CLOUD_PROVIDER` next to `AI_PROVIDER`, `AI_PROVIDER_ROLE=local` is required.
4. **A changed `AUTH_MODE` revokes tokens.** A start with a different mode than the last start already signed everyone out. It now
   also ends every assistant and phone-shortcut token, and people make new ones in Settings. Starting 0.6.0 with the mode you had
   on 0.5 revokes nothing.
5. **Outside a container**, `DATA_DIR` becomes `0770` and `kidney.db` with its `-wal` and `-shm` files `0600`. A backup tool that
   reads the file as another user needs the app's user, or use `python -m app.admin backup`. The images do not change.
6. **New `PROMPT_VERSION` (`2026-10-27.1`).** Reports from `scripts/ai_eval.py` for the old version show as "for an older version".
   Run it again for the models you use.

### Known limitations

* The new answer order was tested with the recorded answers in the test suite, not yet with a real small local model. Run
  `scripts/ai_eval.py` on 0.5.1 and on 0.6.0 to see the difference for yours.
* A chain of companies behind one proxy is one provider to the app: the activity list, the counts, the evaluation and `ai_eval` cannot
  tell which company answered. To judge each one, point `ai_eval` at a proxy alias that uses only that company.

### For people using the app

* **A cloud AI that goes through your admin's own server says so.** If your admin runs a LiteLLM proxy (or another server) that passes
  your request on to a company's model, the consent sheet and the provider list now name the company: "Goes through your admin's LiteLLM
  proxy to Anthropic. Anthropic receives what is sent, under its own terms; your admin can read it too." Nothing else you have agreed to
  changes, and nobody is asked again for an AI they already agreed to. You are asked again for this one if your admin names a different
  company.

* **Assistant and phone shortcut tokens end when your admin changes how the server signs people in.** If you see a token as revoked in
  Settings, and "sign-in mode changed" in your activity, this is why. Make a new token. Nothing else about your account changes.

### For people who run a server

* **A chain of companies behind one proxy.** `AI_CLOUD_UPSTREAM` can name up to 3 companies in the order the proxy tries them, separated by
  `;` (`OpenAI (ChatGPT); Anthropic (Claude)`), and brackets are allowed. The consent sheet then names each one and says when the next is
  used. One name works as before. The activity list, usage counts, "How well each AI is doing" and `ai_eval` see the chain as one provider
  ([docs/ai.md](docs/ai.md#a-proxy-that-falls-back-from-one-company-to-another)).
* **Meal ideas and describe a meal: the answer comes before "nothing fits".** The answer format now lists the ideas (or the order, the
  swaps, the plan, the foods) before the status and the refusal. A model that writes the keys in order then works out its ideas before it
  decides that nothing fits. With the refusal first, a small local model often took that exit at once. `PROMPT_VERSION` is `2026-10-27.1`,
  so run `scripts/ai_eval.py` again for the models you use; reports for the old version show as "for an older version".
* **Security: tokens made while sign-in was off no longer survive switching it on.** With `AUTH_MODE=none` anyone who can reach the server is
  user 1, an admin, and can make assistant (`kha_`) and phone shortcut (`khd_`) tokens that last up to a year. After you switched to `local`,
  those tokens still worked. Now any change of `AUTH_MODE` since the last start revokes every active token of both kinds, for every person.
  The log says how many, each person's activity gets one "Tokens revoked" row (reason `auth_mode_changed`), and people make new tokens in
  Settings. Starting with the same mode revokes nothing. No schema step.
* **Security: the database is no longer readable by every user on the computer.** Outside a container, `DATA_DIR` and `kidney.db` took their
  modes from the umask, usually `0755` and `0644`. The app now makes `DATA_DIR` `0770` and sets `kidney.db` and its `-wal` and `-shm` files
  to `0600` at every start, and removes "other" access from an existing data folder it owns. The start never fails over this: a mode the app
  cannot change is a log warning that names the command to run. `secret.key`, backups and exports were already `0600`. The images are
  unchanged (`/data` is `10001:0`, mode `0770`).
* **Docs.** [`docs/ai.md`](docs/ai.md) says how to make the two LiteLLM keys really limited (one virtual key for each use, allowed models,
  never the master key, budgets, the admin screen off the open network), warns that the promise about lab report photos depends on it, and
  has a section on model servers on another machine (firewall 11434 and 4000, no plain `http://` across a LAN). The Caddy example shows how to
  expose only `POST /mcp` and `POST /push/v1/body`. `ENABLE_API_DOCS` now says it is for development machines only. `docs/privacy.md` says that
  the AI quality section may let an admin guess whose calls they were on a very small server.
* **A local AI and a cloud AI, both from the environment.** Until now only one provider could come from the environment (`AI_PROVIDER`);
  a second one had to be added in the app. `AI_CLOUD_PROVIDER` adds the second one, and it is **always the cloud AI**: `AI_CLOUD_BASE_URL`,
  `AI_CLOUD_API_KEY_FILE` (or `AI_CLOUD_API_KEY`), `AI_CLOUD_MODEL`, `AI_CLOUD_VISION_MODEL`, `AI_CLOUD_TIMEOUT_S`, `AI_CLOUD_MAX_TOKENS`,
  `AI_CLOUD_CONTEXT_TOKENS`, `AI_CLOUD_STRUCTURED_OUTPUT`, `AI_CLOUD_REASONING_EFFORT` and `AI_CLOUD_UPSTREAM`, read, defaulted and checked like
  the `AI_` variables of the same names. It is a second "Set by the server" row in Server administration → AI providers; it cannot be
  edited or deleted there, and the cloud role cannot be changed there either (`409`, naming `AI_CLOUD_PROVIDER`). A server with only the
  `AI_CLOUD_` variables is fine. With both set, `AI_PROVIDER` needs `AI_PROVIDER_ROLE=local`; `cloud` there, or no role, stops the start with a
  message. `hermes` is refused for the cloud AI. The cloud AI may be on your LAN (a LiteLLM proxy with a cloud-only key); it is then listed in
  `AI_PRIVATE_HOSTS` like every shared provider, and the start stops with a message saying so if it is not. Listing it does not make it the
  local AI. **Lab report photos still go only to the local AI**: with the local AI unreachable, switched off or gone they fail, and they are
  never sent to the cloud key; tests with two environment providers pin this. `AI_CLOUD_` variables without `AI_CLOUD_PROVIDER` give a start-up
  warning. The [recipe in `docs/ai.md`](docs/ai.md#a-local-ai-and-a-cloud-ai-both-from-the-environment) has a full example (one LiteLLM proxy,
  a local key and a cloud key, every `AI_ROUTE_*`), and says why photos stay `local` when they may show names. `deploy/.env.example`,
  `deploy/compose.yaml`, the Quadlet and Kubernetes examples and the handbook's configuration page list the new variables.
* **`AI_CLOUD_UPSTREAM` names the company a proxy forwards to.** A server you run (`litellm`, `vllm`, `ollama`, `lmstudio`, `llamacpp`,
  `openai_compatible`) as the cloud AI forwards to a company, so "Runs on your admin's hardware" would be untrue. The company's plain name is
  therefore required for it (letters, digits, spaces and `.` `&` `-`, at most 60 characters); the start stops without it. For `openai`,
  `openrouter` and `nous_portal` it is ignored, with a warning. Changing it asks everyone again, as a new host does. No existing consent line
  changed and `POLICY_VERSION` is the same, so nobody is asked again for a provider they already agreed to.
* **The cloud AI's prompt budget is 32,768 tokens** (`AI_CLOUD_CONTEXT_TOKENS`) even when its preset is self-hosted, so a cloud model behind
  LiteLLM is not held to the local 8,192 and keeps more candidate foods. The first provider's budget is as before.
* **Schema step 20.** `ai_providers` gains `env_slot` (`main` for `AI_PROVIDER`, `cloud` for `AI_CLOUD_PROVIDER`) and `upstream`; the one-row unique
  index for the provider the environment defines becomes one row per slot. The row you have today becomes `main` and nothing in it changes.
  Take a backup before the first start, as for any release with a schema step.
* **API.** `GET /api/admin/ai-providers` gives each provider `env` (`AI_PROVIDER` or `AI_CLOUD_PROVIDER` for a locked one) and `upstream`, and
  the list `env_cloud_provider`; `GET /api/admin/ai-routing` gives `env_cloud` and `env` on each provider. A consent request carries `upstream`.
  Nothing existing was removed.
* **Server administration now shows how well each AI is doing.** **AI providers** has a new section under "Which AI does each feature use?".
  It has a row for each feature that is on, with the AI and model it uses and two facts. *In use* counts the last 20 calls of that feature
  to that model in the last 14 days, from everyone: usable answers, "nothing fits", could not read, refused, dropped by the checks, invalid
  and errors. With 8 calls or more, a caution appears when 70 % or more had no usable result. This is how a small model that answers
  "nothing fits" to every meal idea becomes visible. Only counts are shown, never what anyone asked or got back. *Evaluation* says whether the
  model passed `scripts/ai_eval.py` for the current prompts. The same two facts are in `GET /api/admin/ai-quality` (admins, read only).
* **`AI_EVAL_REPORTS_DIR`, new and optional.** A folder, mounted read-only, with the reports `scripts/ai_eval.py` writes. The app reads it
  at start-up and each time the section is refreshed: at most 200 files of 1 MiB, and never a link that leads out of the folder. With it set,
  the start-up log gets one `AI quality:` warning for each feature that is on and whose model failed the evaluation or has no report for
  the current prompts. Lab report photos are not covered by the evaluation, so the section says to check a real report by hand. Unset, the section
  says there is no reports folder. The mount for Podman, compose and Kubernetes is in [docs/ai.md](docs/ai.md#how-well-each-ai-is-doing).
* **One more number in the AI activity row.** A described meal or a plate photo now records how many items were offered (`shown`), so "every
  item was dropped by the checks" can be told from "some were". No schema step; earlier rows are counted by their status.

### For contributors

* **`scripts/ai_eval.py --role local|cloud` and `--upstream NAME`.** `cloud` (the default for `openai`, `openrouter` and `nous_portal`) configures
  the `AI_CLOUD_` provider, reads the key from `AI_CLOUD_API_KEY`, pins the features to `cloud` and uses the cloud prompt budget, so a run sends
  what the server's cloud route sends (a test compares the two request bodies). A self-hosted preset with `--role cloud` needs `--upstream`.
  The report's `provider` block records the `role` and the `upstream`, and the slowest-answer limit follows the role. See
  [`docs/dev/ai-eval/README.md`](docs/dev/ai-eval/README.md).
* New tests: `tests/test_ai_cloud_env.py`, `tests/test_ai_cloud_routing.py`, `tests/test_migration_m020.py`.

## 0.5.1 — 2026-10-27

A security release. Nothing in the app changed: the image is rebuilt on a newer Chainguard Python base, which fixes a critical
bug in the Brotli compression library that the base image carries.

### Upgrading from 0.5.0

Nothing to do but pull the new image. A host that tracks `:0.5` or `:latest` gets it at its next pull. There is no schema step and
no setting changed, so going back to 0.5.0 only means the old image.

### Security

* **CVE-2026-111497 (Critical) in Brotli.** The weekly image scan found it on 2026-10-26 (issue
  [#85](https://github.com/ksullivan86/kidney-health/issues/85)). The base image moves from `libbrotli` 1.2.0-r6 to 1.2.1-r2, which
  has the fix. The app itself does not decode Brotli: its own requests ask for plain or gzip answers, and no Python Brotli package
  is installed. The library comes with the base image, so this update is a precaution, and it clears the scan.
* The same base update brings a newer certificate bundle (`ca-certificates-bundle` 20261020), Python 3.15.1 and point releases of
  glibc, OpenSSL and SQLite.
* Not in this release: `opentelemetry-api` 1.45.1 (a Medium advisory, GHSA-xcq7-p3pf-p88h, pulled in by FastAPI). The weekly lock
  refresh picks it up once it is 7 days old.

## 0.5.0 — 2026-10-22

Version 0.5 adds a log of weights and blood pressure, and three ways to fill it: type it, bring it in from the iPhone Health app, or send it
from an iPhone Shortcut. It also reads lab results from a PDF report, opens an export `.zip` without unzipping it first, and lets a chat
assistant you have connected remember your tastes if you allow it. We looked at every screen on a phone and on a computer and fixed what
looked wrong. As in 0.4, everything that sends data off your server is **off until an admin turns it on**, and each person decides for
themselves.

**Before you upgrade, read [Upgrading from 0.4](#upgrading-from-04-read-this-first).** The first start migrates the database (schema
steps 18 and 19); take a backup first.

### Highlights

* **Weight and blood pressure.** **Today** has a card to add a weight or a blood pressure reading, and **Trends** has a chart for each, with
  7-day averages. You can enter the two numbers your care team gives you, a weight-gain alarm and a blood pressure goal; the app suggests
  neither. A very high reading shows the handbook's own words for when to get help. **Get ready for a visit** includes your latest numbers.
  The app records and shows. It says nothing about why a number is what it is and never suggests a medicine. You can also bring in past
  weights and readings from the iPhone Health app: the file is read on your phone, nothing is uploaded, and readings from a watch are listed
  apart and left unticked.
* **Choose the `.zip` itself.** **Import from a file**, the Health app import and **Labs → Import from Apple Health** take the `.zip` as it is.
  It is opened on your device, and only the file each import needs is read out of it.
* **Lab results from a PDF.** **Labs → Read a lab report photo or PDF** takes the PDF your lab's website gives you. The PDF is opened on your
  device. Only the pages you tick, drawn as pictures, go to the AI on your own network, and you tick which rows to keep.
* **Phone shortcuts** (an admin turns them on). A token you make in Settings lets an iPhone Shortcut add your latest weight or blood
  pressure to your own log. It can only add: it reads nothing and changes nothing. You can revoke it, and delete what it sent, at any time.
* **Your assistant can remember a taste, if you let it.** A chat assistant you have connected can remember that you like a food or do not
  want it, when you tick a separate box on its token. Every change is in your activity list, and there is a daily limit. It cannot take a
  food that treats a low out of the Treating a low options.
* **Tidier screens.** The app's name no longer shows as "K…", warning lines are no longer pushed apart by a link, the two number boxes
  on the blood pressure sheet line up, and a few boxes take the whole row on a phone so their words are not cut off.
* **For people who run a server.** One new switch, `PUSH_ENABLED`, off by default; two schema steps; a checked-in API document
  (`docs/api/openapi.json`) and `GET /api/meta` for anyone who builds their own client.

### Upgrading from 0.4 (read this first)

1. **Back up `kidney.db` first.** The first start migrates the database in place (schema 17 → 19: steps 18 and 19), each step in its own
   transaction. Nothing for you to run: they happen when the server starts. As in 0.4, neither step makes an automatic copy. For example,
   with the running container: `podman exec kidney-health python -m app.admin backup /data/before-0.5.0.db` (or `backup --dir DIR --keep N`
   for a backup tool). What the steps add, nothing removed: 18 two tables, `weights` and `blood_pressures`, for the weight and blood
   pressure log (deleted with the account); 19 a column on both that records which phone-shortcut token sent a row (empty for every
   earlier row). No value that exists changes. To go back to 0.4, restore the backup you took; 0.4 is not tested on a database that 0.5 has
   migrated, and anything entered after the upgrade is lost.
2. **Change the image tag from `:0.4` to `:0.5`.** The minor tag does not move to the next minor on its own, so a host that tracks `:0.4`
   stays on 0.4.x until you change it. The shipped Quadlet unit, compose file and Kubernetes base already say `:0.5`; or pin the digest in
   the release notes after `scripts/verify-image.sh 0.5.0`. **`:latest` moves to 0.5.0 with this release**, as it does with every release
   from 0.4.0 on, so a host that auto-updates `:latest` upgrades itself, and migrates its database, at its next pull
   ([docs/deployment.md, "From v0.4 to v0.5"](docs/deployment.md#from-v04-to-v05)).
3. **Headers.** The app's Content-Security-Policy now ends `trusted-types kh-sw kh-xml kh-pdf` (it was `kh-sw kh-xml`). If a reverse proxy
   sets your CSP instead of the app, add `kh-pdf` there, or choosing a PDF lab report says "This browser cannot read a PDF here". If your
   proxy lists the paths it passes on and you want phone shortcuts, add `/push/v1/` next to `/mcp`. Nothing else in the headers changed.
4. **Nothing new is switched on.** Phone shortcuts (`PUSH_ENABLED`) are off until an admin turns them on, and a token that can remember
   tastes exists only when a person ticks the box for it. Tokens made before the upgrade keep what they could do and gain nothing. Nothing
   leaves your server for any of this. Reading a PDF uses the same local-only lab report AI as a photo (`AI_ROUTE_LABS`), so it stays off
   while no local AI exists.
5. **Things that behave differently without you changing anything:**
   * Everyone gets a weight and blood pressure card on Today, two charts in Trends, "Latest in your log" hints in Profile and a section in
     the visit page. They are empty until someone adds a number. Weights are typed and shown in pounds unless you change the default for
     everyone (Server administration → Server settings → Default for everyone → Units for weight) or a person changes their own.
   * Get help now gained two lines about a blood pressure of 180/120 or higher, in the handbook's words.
   * The data export gains `weights` and `blood_pressures` (and `weights.csv`, `blood_pressure.csv`); the export version stays 1 and older
     files still import.
   * In Server administration → People, the button is now **Revoke tokens** and ends assistant tokens and phone-shortcut tokens alike.
   * The API document changed shape: operation ids are `<first tag>_<route function>` (`auth_login`), and validation errors are
     listed as the 400 the routes always sent, not FastAPI's 422 (the routes answer as before). If you generated a client from the
     live `/openapi.json`, generate it again. The live `/openapi.json` and `/docs` stay off unless `ENABLE_API_DOCS` is on.

**New optional settings and permissions** (all off or at a safe default; the full list is in
[docs/deployment.md](docs/deployment.md#configuration) and `app/config.py`; settings not set in the environment can be changed in
Server administration → Server settings):

| Area | Setting |
|---|---|
| Phone shortcuts | `PUSH_ENABLED` (off): device tokens and `POST /push/v1/body`. Also in Server administration → Server settings → Phone shortcuts. `deploy/.env.example` lists it, `compose.yaml` passes it through, and the Quadlet and Kubernetes examples have a commented line |
| Weight and blood pressure | `user.units.weight` (`lb` or `kg`, default `lb`; the default for everyone, and each person can set their own); `body.weight_alarm` and `body.bp_goal` (personal, empty until a person enters their care team's numbers). None is an environment variable |
| Token permission | `assistant:prefs`: a new permission on an assistant token, off by default and ticked per token in Settings → Assistant access (**Also let it remember tastes (likes and dislikes)**). It needs `ASSISTANT_ENABLED`. Phone-shortcut tokens hold the fixed permission `body:write` |
| Limits | A person may hold 5 phone-shortcut tokens besides 5 assistant tokens; a shortcut token: 50 rows a request, 60 requests an hour; weight and blood pressure imports: 60 requests an hour per person; an assistant token that remembers tastes: 30 changes a day |

**Anything an admin must do:** the backup and the tag in steps 1 and 2, and the `kh-pdf` and `/push/v1/` lines in step 3 if they apply to
your proxy. Nothing else is required. Phone shortcuts are the one new thing you may want to turn on.

### For people using the app

* **Weight and blood pressure.** **Today** has a card for the day's weights and blood pressure readings, with **Add weight** and **Add blood
  pressure**. Nothing is saved until you press Save, and you can edit or delete an entry. A weight is typed in pounds or kilograms (your
  choice in **Settings → Weight and blood pressure**, pounds first), and the sheet shows the other unit under the box. You say when it was
  taken: morning, before or after dialysis, or other (the dialysis choices show only if your Profile says dialysis). A reading has the top
  number, the bottom number and an optional pulse, with one line on how to measure. What you typed is repeated back ("Top 180, bottom 95")
  so a slip shows before you save. Both need the connection to your server and say so when you are offline.
* **The two numbers your care team gives you, and nothing else.** In **Settings → Weight and blood pressure** you can enter a weight-gain
  alarm ("call my team if my weight goes up by more than ... between sessions, or in n days"; between sessions only on hemodialysis) and a
  blood pressure goal ("under ... / ..."). The app never suggests either. With an alarm, Today says how your weight changed and names the
  two weights it compared. With a goal, it shows your last 7 days' average against it. With neither, you see your numbers and no verdict.
* **The handbook's own words for a warning sign.** **Get help now** has two new lines about a blood pressure of 180/120 or higher. With a
  sudden severe headache, trouble breathing, pain in the chest, belly or back, numbness or weakness, a sudden change in vision or trouble
  talking, call 911 at once, without measuring again. Without those signs, rest 5 minutes and check again, and call your care team today if
  it is still that high. The lines come from the US National Heart, Lung, and Blood Institute and MedlinePlus, and the printable wallet
  card carries them in a few words. When you save (or are about to save) a reading with a top number of 180 or more or a bottom number of
  120 or more, Today shows these lines in a red block at the top of the card, the 911 line first, with a link to the page. A weight over
  your alarm shows the page's line about weight gain above the alarm number. The app says nothing about why and never suggests a medicine.
* **Charts, Profile hints and the visit page.** **Trends** has a weight chart and a blood pressure chart, each with a table under it and
  the 7-day averages. On hemodialysis the weight chart also shows your dry weight as a dashed line and marks the weights after dialysis.
  The blood pressure chart shows your goal as dashed lines. **Profile** shows "Latest in your log" under Weight (not on dialysis) and "In
  your log" under Weight 6 months ago, each with **Use this**: it only fills the box, and nothing changes until you press Save profile.
  **Get ready for a visit** gains a section with your latest weight, the change over six months, on hemodialysis the gains between your
  last sessions, your blood pressure averages for 7 and 30 days, how many readings were at or above your goal, and any reading the
  handbook points to.
* **A new handbook page, Weight and blood pressure** (Using the app): what to record, how to measure at home, which device (a validated
  upper-arm cuff; cuffless watches and rings are not recommended), that the alarm and the goal are your care team's numbers (and why the
  app has none of its own), and what the app shows and does not. First setup no longer says the app has no field for your weight-gain
  limit. **Settings → Your data → Import from a file** now counts weights and blood pressure readings in what it would add, what is already
  there and what it skips.
* **Bring weights and blood pressure in from the iPhone Health app.** **Import from Apple Health** (the buttons in Trends and in
  Settings → Your data) reads your Health export **on your phone**. Nothing is uploaded while it is read. You see what was found, what was
  left out and why, and the dates it covers, and only the weights and readings you keep are sent, in batches. You choose the last 3 months
  (the default) or everything. **Readings from a watch are listed apart and not ticked**, because cuffless devices are not recommended for
  checking blood pressure: you decide. Nothing else in the file is read (not heart rate, steps, glucose or insulin). The app keeps at most
  20 weights and 30 readings a day, so for a day with more it keeps the earliest and says how many were left out. If the server refuses a
  batch, the import stops, shows the server's words and how many were already added, and pressing Import again carries on. The handbook's
  "Using the app" page has the steps.
* **A reading is never added twice, whichever way it arrives.** Importing the same file again adds nothing. A weight or reading is also
  skipped when your log already holds one that you did not type, with the same day, the same minute and the same numbers. A reading you
  typed yourself never counts as a match, because you may have meant to record it twice.
* **Send weights and blood pressure from an iPhone Shortcut** (your admin turns it on). In **Settings → Account → Your data → Phone
  shortcuts**, give a token a name, choose when it ends (30 days, 90 days or 1 year) and press Make token. It is shown once, with **Copy**
  and the address to send to; you paste both into a Shortcut on your iPhone, and the Shortcut sends your latest weight or blood pressure
  to your own server. The handbook's Weight and blood pressure page has the recipe ("From a phone shortcut"). A token can only **add**
  weights and readings to your own log; it reads nothing and changes nothing. A reading from a watch is not stored. The list shows each
  token's last use and what it sent, with **Revoke** and **Delete what it sent** (it asks first, naming how many weights and readings
  go, and removes only what that token sent, never what you typed or imported). Rows a shortcut sent say "from a shortcut (name)" on Today
  and in a new "From" column in the Trends tables; rows from the Health app and from a file say so too. Until your admin turns phone
  shortcuts on, the block says "Your admin has not turned this on" (tokens that exist can still be revoked and their rows deleted). The
  app does not watch what a shortcut sends: a 180/120 reading shows its flag, with Get help now, the next time you open the app. The
  recipe is written from Apple's guide and has not been tried on a real iPhone yet. The demo has no server to send to and says so.
* **Choose the `.zip` itself: nobody has to unzip it first.** **Settings → Account → Your data → Import from a file** takes the `.zip` of an
  export of yours (or the `export.json` inside it, as before). **Import from Apple Health** (weights and blood pressure) takes the Health
  app's `export.zip`. **Labs → Import from Apple Health (clinical records)** takes the same `export.zip` and reads only the lab-result files
  in its `clinical-records` folder. The `.zip` is opened **on your device** with the browser's own tools and is never uploaded. Only the one
  file each import needs is read out of it (the Health `export.xml` in pieces, so a file of hundreds of megabytes is fine; Cancel stops
  it). A file that is damaged, not finished downloading or not an export from the Health app or this app is turned away with a plain
  reason. A browser that cannot do this (Safari before 16.4) shows the old advice to unzip the file first; choosing the unzipped files
  still works everywhere.
* **Read a lab report from the PDF your lab's website gives you.** **Lab results → Read a lab report photo or PDF** takes the PDF itself,
  not only a photo or a screenshot. The PDF is opened **on your device** and never sent anywhere. You see "Page 1", "Page 2", ... (pages 1
  to 6 start ticked, up to 10 can be ticked). Only the pages you tick are drawn on your device and sent as pictures to the AI at home, with
  the same local AI, consent and checks as a photo (the consent sheet says so), a "Reading page 2 of 4..." line and a Cancel button. The
  rows from all the pages come in one table, all unticked, each saying which page it came from. A row that repeats is shown once, and a
  page that cannot be read says so while the others still count. A PDF with a password, one over 20 MB or 50 pages, a damaged file and a
  browser too old to open it are each refused with the reason (a screenshot of each page still works). A scan made of JPEG 2000 or JBIG2
  pictures can come out blank. The handbook's AI page has the steps.
* **Let a chat assistant remember your tastes, if you choose to.** **Settings → Assistant access → New token** has a second box, **Also let
  it remember tastes (likes and dislikes)**. It is off by default and separate from **Can also save food and recipes**: neither gives the
  other. A token made with it lets the assistant you connected remember that you like a food or a kind of food, want it less often or do
  not want it, and forget one, the way **Ask** does but without a card to press. So it is limited to **30 changes a day per token**, every
  change is listed in your activity ("Assistant remembered a taste", with what it was, what it became and the token's name), and a food it
  sets shows in **Settings → Meal guidance → Your food preferences** as "from your assistant" with the usual **Remove**. A taste only
  changes what the app suggests. **It never changes Treating a low:** the assistant cannot mark a food that treats a low, or a kind of
  food that has one, as Not for me (that takes it out of the Treating a low options, as it does when you do it yourself), so only you can,
  in the app. Tokens you already have keep what they could do, and **Ask is unchanged**: it still shows a card for every taste. The
  handbook's AI page and its Settings and keys page say it in plain words.
* **Tidier screens.** We looked at every screen, on a phone and on a computer, in light and dark, and fixed what looked wrong. The top bar
  shows the app's name whole or not at all, never cut to "K…", and no longer runs past the edge of a narrow window. A handbook link under a
  warning no longer pushes the lines above it apart, and its arrow stays with the last word; the same goes for the links next to a
  sentence ("Check them in Profile", "How to make the shortcut"). On the blood pressure sheet the two number boxes line up. The **Include**
  box in Copy a day and the **Note** box in Lab results take the whole row on a phone, so their words are not cut off. In Lab results
  every row puts the date above the value. A long name under **Meals that fit** wraps to two lines. On Trends, the message about missing
  targets has its padding back. In Settings the buttons under **Your data** and **Signed-in devices** no longer touch the box above them.
* **Import from a file: choosing the same file again after closing the password prompt works.** Before, the file box kept the file, so
  choosing it again did nothing until you left Settings and came back. Closing the prompt now empties the box.

### For people who run a server

* **Phone shortcuts (off until you turn it on).** `POST /push/v1/body` takes a few weights and blood pressure readings from an iPhone
  Shortcut, with a **device token** (`khd_…`) a person makes for their own account. Turn it on with **Server administration → Server
  settings → Phone shortcuts** or `PUSH_ENABLED=true`; while off, the route answers `401` to everyone. The phone must reach the server (home
  network or your VPN), and a reverse proxy that lists the paths it passes on needs `/push/v1/`. A token can only **add** plausible weights
  and readings to its owner's log: up to 50 rows a request, 60 requests an hour, 20 weights and 30 readings a day, the same ranges as typed
  rows. It reads, changes and deletes nothing, and the answer is counts only. Readings whose source name contains "Watch" are refused
  (cuffless readings are not recommended; a Shortcut cannot ask), and the same reading sent twice, or sent and then imported from the
  Health export, is one row. Each person may hold 5 device tokens besides 5 assistant tokens. A password change and a disabled or deleted
  account end both kinds, and rows a token sent can be deleted together (`DELETE /api/me/tokens/{id}/body-rows`). In Server
  administration, **Revoke tokens** in People counts and ends both kinds, and the Activity log says "Phone shortcut token created / revoked" and "Phone shortcut data deleted". The handbook's configuration page lists
  `PUSH_ENABLED`. Details: [docs/push.md](docs/push.md).
* **Schema steps 18 and 19.** Step 18 (`m018_body_measurements.py`) adds the tables `weights` and `blood_pressures`, deleted with the
  account. Step 19 (`m019_body_token.py`) adds `api_token_id` to both, the device token that sent a row (empty for every earlier row, and
  set to empty when the token is purged, which keeps the row). The rows `GET /api/body/*` returns gain `via` (the token's name or `null`),
  `source` can now be `shortcut`, and `GET /api/admin/users` gains `device_tokens` next to `assistant_tokens`. They run at the first start
  of this version and change no value that exists (take a backup first, as for any upgrade).
* **Weight and blood pressure on the server.** The export gains `weights` and `blood_pressures` (and `weights.csv`, `blood_pressure.csv`);
  the export version stays 1 and older files still import. Three new personal settings (`user.units.weight`, `body.weight_alarm`,
  `body.bp_goal`) are carried over by an import with "Also replace my profile, targets and settings"; the unit's default for everyone is in
  Server administration. The routes under `/api/body` allow 60 batch requests an hour per person. Nothing leaves the server: weights and
  readings are never sent to an AI provider or the assistant ([docs/privacy.md](docs/privacy.md)).
* **A third assistant permission, `assistant:prefs`, and the MCP tool `set_food_preference`.** A person ticks it when making an assistant
  token (`can_prefs` on `POST /api/me/tokens`, off by default). It gives `assistant:read` and nothing else: `assistant:log` does not give
  it, it does not give `assistant:log`, and a phone-shortcut token can never hold it. `/mcp` lists the tool only for a token with the
  permission (anyone else is told "Unknown tool"). The tool takes one food or food group and `like`, `less`, `not_for_me` or `clear`, and a
  required `request_key`. It is limited to **30 changes a day per token** (`429` with `Retry-After`; counted in memory, so a restart
  empties it) on top of the 60 requests a minute, and it writes through the same function as the preferences screen with `source =
  'assistant'`. It refuses `not_for_me` for a food that treats a low and for a food group that holds one. Audit action
  `assistant.preference_set`; `export.json` carries `source: assistant` and an import accepts it. No new setting (`assistant.enabled`
  covers it), no schema step, no dependency. Details: [docs/assistant.md](docs/assistant.md).
* **Reading a PDF lab report needs nothing from you: no setting, route or schema step, and the server never sees a PDF.** It uses the local
  AI, `ai.route.labs`, the consent and the limits that lab report photos already have (each ticked page is one call). The one change is in
  the page's headers: the Content-Security-Policy now ends `trusted-types kh-sw kh-xml kh-pdf`. The new policy, `kh-pdf`, lets the page
  start the bundled pdf.js worker from `/vendor/pdfjs-dist-6.4.299/pdf.worker.min.mjs` and nothing else; `script-src`, `worker-src` and the
  rest are unchanged, with no `'unsafe-eval'` and no `blob:`. **If you set your own CSP at a reverse proxy, add `kh-pdf` to its
  `trusted-types` list.** The image carries 1.8 MB more of vendored files (`app/static/vendor/pdfjs-dist-6.4.299/`, Apache-2.0, pinned by
  SHA-256 in `vendor/README.md`); a browser fetches them only when a person picks a PDF.
* **Choosing a `.zip` in the imports changes nothing on the server**: no route, setting or migration, and the server still never receives
  an archive (the page opens it on the person's device and sends the same JSON or rows as before). The page ships one more script
  (`js/engine/zip.js`), so the app's update prompt appears once after the upgrade, as for any release.

### For contributors

* **A checked-in OpenAPI document** ([design note 14](docs/dev/research/14-reuse-map.md) change 2; guide: [`docs/api/README.md`](docs/api/README.md)).
  `python scripts/gen_openapi.py` writes `docs/api/openapi.json` (sorted keys, 2-space indent) from `create_app()` in-process, with no
  server and no network. `--check` exits 1 with a short list of what differs, and `tests/test_openapi_snapshot.py` runs it, so **changed
  a route? run the script** (one line in CONTRIBUTING). `ENABLE_API_DOCS` is unchanged: the live `/openapi.json` and `/docs` stay off by
  default. The document was wrong in four ways and `app/openapi_doc.py` now builds it: operation ids are `<first tag>_<route function>`
  (`auth_login`, `log_create_entry`) instead of `login_api_auth_login_post`, and a test holds them unique; validation errors are the
  **400** `{detail, errors: [{type, loc, msg}]}` the handler really sends (FastAPI's 422 is gone; the one real 422, the out-of-scope refusal
  of suggested targets, stays); every error status points at a shared `components.responses` entry with the one `Problem` shape
  (`{detail, ...}`), with a `default` on every `/api` operation; and the `securitySchemes` `session` (the cookie and the `X-Requested-With`
  header it needs), `assistantToken` (`kha_`, `/mcp`) and `deviceToken` (`khd_`, `/push/v1/body`) are applied from each route's
  dependencies. `info.version` is the app's version and the new `info.x-api-version` is `API_VERSION` (`app/api_version.py`, `1`): raise it
  on a breaking change only. No route behaves differently; `POST /mcp` gained `operation_id="mcp_post"`.
* **`GET /api/meta`** (design note 14 change 4; `app/meta.py`): signed in only, it answers `{app_version, api_version, capabilities,
  nutrients, meals}`. The capabilities are booleans for what the signed-in person can use now (`ai` and each AI feature, `chat`, `voice`,
  `assistant`, `push`, `barcode`, `barcode_off`, `barcode_usda`, `handbook`), each read from the switch or status function that already
  exists (the AI ones from the new `status_view` behind `GET /api/ai/status`, the barcode ones from the new `barcode.providers_available`).
  The nutrient registry (`key`, `label`, `unit`, `role`) comes in the server's order, then the meal names. It holds no secret, host or
  other person's data. The demo answers it from `js/mock/meta.js` (nothing optional switched on), pinned by `tests/data/meta_vectors.json`
  (`gen_meta_vectors.py`; `node tests/js/run_vectors.mjs`) and compared by `tools/e2e/parity.py` section 10. The screens do not read it yet
  (ROADMAP "Open items"). New tests: `tests/test_openapi_snapshot.py`, `tests/test_meta.py`.
* **A guide to the test vector files** ([design note 14](docs/dev/research/14-reuse-map.md) change 6, the documentation half).
  [`tests/data/README.md`](tests/data/README.md) says, for each `*_vectors.json` file, what it covers, which server code and browser twin
  it ties together, how to regenerate it, its shape, and what a replayer in another language must get right (rounding, tolerances, dates,
  text shown to people). `tests/test_vectors_readme.py` fails when a file has no section or a section lists the wrong keys. The Swift test
  target waits for the iOS design note.
* **The brand strings are in one place** ([design note 14](docs/dev/research/14-reuse-map.md) change 3). `app/brand.py` holds the product's
  names and the strings that identify it: the cookie names, the `X-Requested-With` value, the token prefixes `kha_` and `khd_`, the
  bearer realm, the database file name `kidney.db`, the export `format`, the User-Agent texts, the HKDF labels and the logger root, each
  with a note on whether changing it would break an install in use. The page reads the ones it uses from `KH.brand`
  (`app/static/js/engine/brand.js`). No value changed. `tests/test_brand.py` pins them all, checks that the Python and browser copies agree
  and fails when a main literal shows up again outside those two files and a short, explained allowlist.
* **The kidney and type 1 diabetes rules moved out of `app/nutrients.py` into `app/rules_kidney.py`** (design note 14 §2.2 and §4 change 5;
  no behaviour change, no vector change). The thresholds, `food_warnings`, `kidney_rating`, the per-meal carbohydrate alerts,
  `dosing_weight`, `suggest_targets`, the CKD, dialysis and diabetes choices and the food flags are the same code in a new module. The
  registry, rounding and number formatting both modules need are in `app/nutrient_core.py`, so there is no import cycle.
  `app/nutrients.py` re-exports every moved name, so each `from .nutrients import X` and `nutrients.X` still works.
* **The safety set: `python -m pytest -m safety`** (design note 14 §4 change 7). The tests that enforce the health-data rules of CLAUDE.md
  (no insulin or medicine dosing, a low is never blocked or warned against, handbook text quoted word for word, the AI guard and the
  prefilter, nothing about weights, readings or symptoms sent to an AI) carry a registered `safety` marker, including the AI golden
  `safety-*` and `prefilter-*` cases. `tests/test_safety_set.py` collects the set and fails if it is empty or a listed file loses its last
  safety test; CONTRIBUTING.md "Tests" explains it. No behaviour change.
* **Weight and blood pressure** (note 10). The server: `app/body.py` (routes `/api/body/weights`, `/blood-pressure`, their `/batch` imports
  and `/summary`; pure functions for pounds and kilograms, the weight-gain alarm, the 7-day means against the goal, the six-month change
  and the flags), the `Weight*`, `BloodPressure*` and `Body*` models, `user.units.weight`, `body.weight_alarm` and `body.bp_goal` in the
  settings registry, and `weights` / `blood_pressures` in the export and the import. The browser twin is `js/engine/body.js` and
  `js/mock/body.js` (with sample data in the demo), checked by `tests/data/body_vectors.json` (`tests/data/gen_body_vectors.py`) and
  `tools/e2e/parity.py` section 16. The settings twin gained a float type with null (`engine/settings.js`). The screens:
  `js/engine/body_ui.js` (`KH.bodyUi`, pure), `js/views/body.js`, `js/views/body_trends.js`, `css/body.css` and the body section of
  `js/engine/visitprep.js`. Tests: `tests/test_body_ui.py` and `tests/test_body_ui_numbers.py` (with `tests/js/body_ui_runner.mjs`: what a
  person types is accepted and refused as the server's models and settings do, and the visit prep sums equal `app/body.py`'s), and the
  browser harness `python tools/e2e/body.py`. New handbook sources are `K21BP`, `AHA25BP`, `AHA-CUFFLESS`, `NOTE10` and `NHLBI-BPS`; an
  open clinician question is in `handbook/REVIEW.md`. [docs/body.md](docs/body.md) and ARCHITECTURE.md "Weight and blood pressure"
  describe it.
* **The Health app import sheet** (`js/views/body_import.js`, `KH.bodyImport.open()`, the sheet `#sheet-body-import` in `index.html`; the
  reader `js/engine/apple_health.js` is loaded by the page after `engine/rules.js`, with `sw.js` precaching both): the review, the period,
  the watch readings unticked, batches of 1,000 with `source: "apple_health"` and no source name, a per-day trim against the rows the
  person already has (`trimDays`), and a stop on any refusal that says what was already added. No server change.
  `tests/test_body_import_ui.py` and `tests/js/body_import_page.mjs` test it in Node against a fake backend that keeps the batch rules.
  `tools/e2e/body_import.py` (port 8087, Chromium at 375 px and 1280 px, light and dark, a real server and the demo, about 2 minutes)
  imports a generated `export.xml` and checks the server's rows through the API, a 25-weight day, a refused batch, Cancel and the second
  import that adds 0. The reader's header comment no longer spells out the `<!DOCTYPE` line, which tripped the preview test for a page with
  no doctype once the reader was inlined. The handbook section is in `handbook/docs/app/targets-and-warnings.md`.
* **Reading a `.zip` in the browser: `js/engine/zip.js` (`KH.zip`)**, design note 11
  (`docs/dev/research/11-reading-a-zip-in-the-browser.md`). A plain script (no DOM, no library, no new vendored file, no server code, no
  schema step) over `Blob.slice`, `Blob.stream` and `DecompressionStream('deflate-raw')`: `supported, open, find, list, stream, text,
  ZipError`, the rules `RULES.exportJson`, `healthXml`, `healthCda`, `clinicalRecords`, and the caps `MAX_DIRECTORY_BYTES` (32 MiB) and
  `MAX_ENTRIES` (200,000). It is strict: the end record, zip64 and the directory are checked before anything is believed, an entry's local
  header must agree with the directory, and the bytes are counted and checksummed (CRC-32) **while they are inflated**, so an entry that
  outgrows its declared size is stopped after its first chunk, whatever the archive claims; a cancel reaches the file's own stream. It is
  listed in `index.html` (before the three views) and `sw.js`. The three views take it: `settings.js` (`textFromZip`), `body_import.js`
  (`startScan(file, zipped)`) and `lab_fhir.js` (`readZip`, `readEntry`). Tests: `tests/test_zip_reader.py` with `tests/js/zip_reader.mjs`
  and the archive builder `tests/zip_support.py` (every archive is built at test time: `zipfile`, plus a hand-written byte builder for
  zip64, a fake end record, lying sizes, a flipped CRC, a cut deflate stream, an encrypted entry; the fifteen cases of note 11, a 64 MB
  entry under a memory bound, abort, no `DecompressionStream`). The three page tests run each view on archives made in memory
  (`tests/js/zip_writer.mjs`), and `tools/e2e/import_walk.py` and `tools/e2e/body_import.py` choose the `.zip` itself in Chromium (and
  keep a check that the bare `export.json` and `export.xml` still work). What stays open is a run with a real iPhone `export.zip`
  (`docs/maintainers.md`).
* **`tools/e2e/import_walk.py`: a browser walk of Settings → Account → Your data → Import from a file against a real server** (port 8086,
  Chromium at 375×812 light and 1280×800 dark, about 20 seconds). Person A is filled through the API and exports a zip in the page; a
  fresh person B signs in on the page and imports A's `export.json`. It covers the files a person can pick by mistake (a text file, a JSON
  list, JSON that is not an export, another version), the recent-password sheet (Cancel, a wrong password, the right one, and again at
  Import), the preview, Import without and with "Add to my existing data" (counts, no duplicate, only what is missing is added back) and
  "Also replace my profile, targets and settings", with B's state checked through the API against A's. It is listed in
  `tools/e2e/README.md`, CONTRIBUTING.md and the release checklist (`docs/maintainers.md`), which now leaves only a phone's own file
  picker to a person.
* **PDF lab reports** (design note 13): `js/engine/pdf_pages.js` (`KH.pdfPages`) opens a PDF with the vendored **pdfjs-dist 6.4.299,
  `legacy/build`** (`pdf.min.mjs`, `pdf.worker.min.mjs`, `LICENSE` in `app/static/vendor/pdfjs-dist-6.4.299/`; the choice and its evidence,
  pdf.js's own browser support statement and the calls the default build makes without a polyfill, are in `app/static/vendor/README.md`)
  and draws the pages the person ticked as JPEGs in a module Worker. The module makes that worker under the one Trusted Types policy
  `kh-pdf` (`app/security.py` now says `trusted-types kh-sw kh-xml kh-pdf`; `tests/test_frontend_shell.py` allows exactly three
  policy-creating files and one `Worker` constructor). The options passed to `getDocument` are the audited list in the file's header
  (`data`, `isEvalSupported: false`, `enableXfa: false`, `disableAutoFetch`, `disableStream`, `disableRange`, `stopAtErrors: false`; no
  URL, `cMapUrl`, `standardFontDataUrl`, `iccUrl` or `wasmUrl`). **Against pdf.js 6.4 two names differ from note 13:** `isEvalSupported` no
  longer exists (the library has no eval path left; the option is passed anyway and `tests/test_vendor.py` fails if an update brings it
  back, so the page can be re-audited) and `render()` takes `canvas` instead of the deprecated `canvasContext`. pdf.js makes no worker of
  its own when `GlobalWorkerOptions.workerPort` is set, but a worker that fails to start only fires `error` and the load promise never
  settles, so the module listens for it and also refuses a pdf.js that did not post to our worker. `lab_photo.js` gained the page list,
  page-by-page reading with Cancel, the merged table (`KH.labPhoto.mergePages`) and the messages; `KH.ai.uploadPhoto` takes an optional
  `AbortSignal`.
* **`scripts/vendor_barcode.py` vendors both the barcode decoder and pdf.js** (same name and options; new `--only barcode|pdfjs`, which
  downloads nothing of the other group; the download cap is per package because the pdfjs-dist tarball is 8.5 MB; the tarball address the
  registry names must be the expected one; the weekly `vendor-check.yml` `--check-latest` covers pdf.js through npm's small dist-tags
  answer). `tests/test_vendor.py` runs the fetch against a fake registry. **A comment in `sw.js` that contained `*/` stopped the service
  worker from starting** (found by the browser walk, not by a test): `tests/test_pdf_pages.py` now runs `node --check` on `sw.js`,
  `pdf_pages.js`, `lab_photo.js` and `ai.js`.
* **`tools/e2e/lab_pdf.py`: a browser walk of a PDF lab report** (ports 8089 and 8090, Chromium at 375×812 light and 1280×800 dark with the
  service worker allowed on the second, about a minute). A tiny PDF writer in the harness (no new dependency) makes a two-page report, a
  password-protected one (a security handler whose check never passes, so no cipher is needed), a damaged one, a 51-page one and a 21 MB
  one; a fake local AI answers lab report photos with scripted rows. It checks the page list, the consent sheet's extra line, that each
  page reached the AI as its own drawn JPEG (no EXIF, within 2048 px, dark pixels, the two different) and that no request body starts with
  `%PDF-`, the merged table, the date entry and Save through `POST /api/labs/import`, Cancel, the five refusals (including pdf.js's real
  `PasswordException`), that only the library and its worker were requested from `/vendor/pdfjs-dist-6.4.299/` and one closed Worker was
  made per run, 0 CSP or Trusted Types violations, and the service worker's `/vendor/` cache. It is listed in `tools/e2e/README.md` and
  `tests/test_e2e_tools.py`.
* **Device tokens and `/push/v1`** (design note 12): the `khd_` family lives in `app/auth/api_tokens.py` (family, scope and switch checked
  before any lookup; `/mcp` refuses `khd_` and `/push` refuses `kha_`; `family` on `GET`/`POST /api/me/tokens`, audited), the route and
  "Delete what it sent" in `app/push.py` (outside `/api`, in `security.BEARER_PATHS`), and `context_for`, `is_watch_source` and the
  same-reading check in `app/body.py`. `KH.appleHealth.contextOf` and `isWatchSource` are checked against the server's by new
  `context_cases` and `watch_cases` in `tests/data/body_vectors.json`; the demo's batch routes (`js/mock/body.js`) keep the same-reading
  rule and return `via: null`. The screens: `pushBlock` in `js/views/settings.js` (every word from the server through `textContent`; the
  token is held in one variable until a draw has shown it once), `KH.bodyUi.originText` and the origin span and "From" column in
  `js/views/body.js` and `body_trends.js`, and the demo's token routes in `js/mock/auth.js`. The self-revoke audit row carries `family`, so
  the activity list can name it. One line (a "Phone shortcuts" group for `push.enabled`) was added to `js/views/settings.js` because
  `tests/test_settings_ui.py` requires every server setting to be in a group. New tests: `tests/test_push.py`,
  `tests/test_device_tokens.py`, `tests/test_migration_m019.py`, `tests/test_push_ui.py` (with `tests/js/push_page.mjs`), a device token in
  the two tests that every `/api` route ignores `Authorization`, additions to `tests/test_settings_ui.py` and `tests/test_body_ui.py`
  (whose Apple Health button test expected `KH.bodyImport.open()`; the code calls `open(button)`: the stale expectation is corrected),
  `tools/e2e/push.py` (a real Chromium, the harness posting like a Shortcut) and the token routes in `tools/e2e/parity.py` section 10.
* **`set_food_preference` over MCP** (note 09 §4.8b): `app/mcp/preference_tool.py` (in `server.all_tools()`, not in `tools.TOOLS`, because
  it reuses Ask's checks, which import `tools`; `Tool.needs` says which scope a tool needs), `api_tokens.PREFS`,
  `parse_scopes`/`scopes_for`, `TokenCreate.can_prefs`, `guidance.api.apply_preference` and `drop_preference` (the PUT and DELETE routes
  now call them), and `chat_preference.resolve_food`, `resolve_group`, `held_preference`, `group_state` and the room checks extracted from
  Ask's code with its behaviour unchanged. `PreferenceBody.source`, `PreferenceFood.source` and `ImportFoodPreference.source` allow
  `assistant` (Ask's Undo puts a row back with the source it had; `mock/guidance.js`, `mock/import.js` and
  `tests/data/import_vectors.json` follow). New tests: `tests/test_mcp_prefs.py` (with a `@pytest.mark.safety` test that the Treating a
  low options, card, insights and `safety_check` do not change; the file is in `tests/test_safety_set.py`), `tests/test_assistant_ui.py`
  with `tests/js/assistant_page.mjs`, and a taste section in `tools/e2e/mcp_smoke.py`. The test that pinned "the MCP server cannot list or
  call `set_food_preference`" now pins the new rule.
* **A look at every screen, and checks that keep the fixes.** `tests/test_layout_ui.py` pins each layout fix in the stylesheets and the
  page. `tools/e2e/sandbox.py` gained two probes: the header at 19 widths with the Preview pill, the admin shield, the Ask tab and the
  offline badge on and off (the name whole or hidden, nothing overlapping, no sideways scroll), and the Plan week's badges. The four README
  screenshots were taken again, because they showed the cut name and the spread-out warning lines.
* **A new README.** It is shorter and in plain words, with a link to try the demo in the browser right under the introduction and four
  screenshots from the demo (`docs/screenshots/`). `tools/e2e/readme_shots.py` takes them again after a change to those screens.
  `CLAUDE.md` and `AGENTS.md` gain a "Write for people" rule.
* **`ruff check .` runs in CI.** The `lint` job downloads ruff 0.17.0 (the release binary, with `RUFF_VERSION` and `RUFF_SHA256` beside the
  other tool pins, checked by the job's `fetch` helper) and runs `ruff check --no-cache --output-format=github .`, so findings show up as
  annotations on the pull request. ruff is not in the lock files. ruff 0.17 widened its default rules to about 400 (1,052 findings in the
  tree then), so `pyproject.toml` selects the earlier default explicitly (`[tool.ruff.lint] select = ["E4", "E7", "E9", "F"]`:
  pycodestyle errors and pyflakes), which keeps the tree clean and means a ruff upgrade cannot change what CI checks; `target-version`
  comes from `requires-python` (3.11). CONTRIBUTING.md asks for `ruff check .` before a push. `tests/test_deploy.py` keeps the pin, the
  checked download, the step and the lock files free of ruff.
* **The release run no longer goes red over long release notes.** GitHub refuses release notes over 125,000 characters, and 0.4.0's
  (pasted from the rendered changelog, with its HTML) reached that cap, so the `release notes (image digest)` job's `gh release edit` got
  a 422 after the image had already been built, scanned, signed and tagged. The job now counts the notes with the Image section first and,
  if they would be too long, warns and prints the block to paste by hand. A test in `tests/test_deploy.py` runs the job's script against a
  fake `gh` (short notes, too long, already there), and `docs/maintainers.md` says to paste the section as Markdown.
* The GitHub Actions group was bumped (CodeQL's `init` and `analyze`, 4.38.2 to 4.38.3). pydantic 2.14's behaviour changes were read
  against the app's models: none applies (no enum, `multiple_of`, `NameEmail`, `ByteSize`, `ZoneInfo`, `Decimal` or `Fraction` field, URL
  type, or stdlib dataclass or `TypedDict` schema), and the locked 2.14.0 already passes the suite and the AI schema snapshots.

### Security

No entry in this release fixes a vulnerability that was reported against 0.4.0 or any released version. The security-relevant changes,
collected from the entries above, are these; the model and the checks are in [docs/security.md](docs/security.md).

* **A second kind of token, with its own scope.** Phone-shortcut tokens (`khd_`) are a separate family from assistant tokens (`kha_`). A
  device token holds exactly one scope, `body:write`, which the person does not choose, and only `POST /push/v1/body` accepts it. `/mcp`
  refuses a `khd_` token, `/push` refuses a `kha_` token, and every other route ignores the `Authorization` header (a device token is in
  the tests that walk every `/api` route). It is stored as a SHA-256 hash, shown once, expires (30 days, 90 days or 1 year), and a person
  holds at most 5. Making one needs a recent password and is limited to 20 tokens an hour. A password change or reset, a disabled or
  deleted account, or an admin's **Revoke tokens** ends it at once, and the person can revoke it any time. The route can only add up to 50
  plausible rows a request, 60 requests an hour, and answers with counts alone, so a leaked token reads nothing. The rows it added are
  marked with the token, so the person can see them and delete them all in one step. It refuses a foreign `Origin`, a wrong token counts
  as a failed sign-in for its address, with the switch off every request gets the same `401`, and `khd_` tokens are redacted from logs.
* **The assistant's taste tool sits behind its own permission.** `set_food_preference` needs `assistant:prefs`, a separate tick that is off
  by default; the tick gives no other power, saving food does not give it, and a phone-shortcut token can never hold it. `/mcp` does not
  list the tool for any other token. A change needs a `request_key`, and repeating a key inside 24 hours changes nothing. At most 30
  changes a day per token (counted in memory, so a restart empties it). Every change writes an audit row in the same transaction ("Assistant
  remembered a taste": what it was, what it became, the token's name). The tool refuses Not for me for a food that treats a low and for a
  kind of food that holds one, because that would take it out of the Treating a low options; a test in the safety set pins this. The app
  cannot check that the assistant asked you first (see Known limitations).
* **Reading a PDF adds a library, with its own gate.** pdf.js is vendored, not fetched: Apache-2.0, pinned by SHA-256 and checked weekly by
  `vendor-check.yml`. The Content-Security-Policy gains a third named Trusted Types policy, `kh-pdf`, which starts the one bundled worker
  file and nothing else; there is still no `'unsafe-eval'` and no `blob:`. The options given to pdf.js are an audited list (no URL, no
  font or colour-profile downloads). The PDF stays on the device; only the pages a person ticks, drawn as pictures, go to the local AI,
  under the consent and checks a photo already has. A lab report never reaches a cloud AI.
* **Archives are opened on the device, and strictly.** The `.zip` reader checks the end record, zip64 and the directory before it believes
  anything, requires an entry's local header to agree with the directory, caps the directory (32 MiB, 200,000 entries), refuses an
  encrypted entry, and counts and checksums (CRC-32) the bytes as they are inflated, so an entry that outgrows its declared size is
  stopped. The server receives no archive and gained no route for one.
* **Header changes.** `trusted-types kh-sw kh-xml kh-pdf` (it was `kh-sw kh-xml`). `/push/v1/body` joins `/mcp` as a path that reads a
  bearer token and never the sign-in cookie, and gets the same `Origin` check on every method. Everything else in the headers is unchanged.
* **Health numbers stay on your server, and the shortcut route takes nothing else.** Weights, blood pressure readings and what a shortcut
  sends are never sent to an AI provider or the assistant ([docs/privacy.md](docs/privacy.md)). The shortcut route refuses any field other
  than weights and readings (`glucose`, `insulin`, a medicine) with a `400`, and the Health import reads only weights and blood pressure.
* **The API document and `GET /api/meta` expose no secret.** `GET /api/meta` is for signed-in people only and holds no secret, host or
  other person's data. The checked-in OpenAPI document lists routes and shapes. The live `/openapi.json` and `/docs` stay off unless
  `ENABLE_API_DOCS` is on.

### Known limitations

What is built and tested here but not yet verified outside it. The things marked *owner* need the maintainer's own hardware, keys or
accounts; the list of checks is in [docs/maintainers.md](docs/maintainers.md) and everything deferred is in
[docs/ROADMAP.md](docs/ROADMAP.md).

* **Not yet tried on a real iPhone (*owner*).**
  * **The Shortcut recipe.** The handbook's "From a phone shortcut" is written from Apple's guide. The Shortcuts action names and their
    order, that a personal automation runs without asking, and that the phone reaches the server from where it is used have not been
    checked on a real iPhone. The tests and the browser walk (`tools/e2e/push.py`) post the way a Shortcut would.
  * **A real Health `export.zip`.** The `.zip` reader, the weights and blood pressure import and the lab-record import were written
    against archives and files that the tests build, in the formats Apple documents. What Apple's archiver really writes (its methods,
    zip64, the `__MACOSX` extras) and what a real `export.xml` holds that the reader skips (units, a watch's readings) are not known. The
    reader turns away what it does not understand with a plain reason.
  * **Real files from a patient portal.** The C-CDA importer was written against hand-made samples that follow the published formats.
    Real downloads from MyChart and one more portal have not been tried, so a code, unit or section a real file has may be skipped (the
    headline counts what was skipped).
  * **Real lab PDFs on a local model.** Reading a PDF is tested with generated PDFs and a fake AI. A real report from a portal (Quest,
    Labcorp, a hospital) on a real local vision model, in Safari on an iPhone and in a desktop browser, has not been tried, so which
    units and dates a model misreads is unmeasured. A scan made of JPEG 2000 or JBIG2 pictures can come out blank, and the PDF's own text
    layer is not read.
  * **The device matrix.** Installing, the live camera, the offline outbox, offline edits and a conflict from a second device, the Ask
    microphone, a phone's own file picker for the imports, VoiceOver and TalkBack were checked in Chromium (fake camera and microphone,
    emulated offline), not on an iPhone, an iPad or an Android phone. The Trusted Types policies are exercised only by Chromium here.
* **Screens that are still a little off.** On a phone, **Profile**'s two-box rows (Daily targets, About you) can sit at different heights
  when one label wraps; an attempt to fix it crowded the hints under the boxes, so it was left. For an admin (the shield button next to
  Settings), and in the demo with its Preview pill, the header on a phone has no room for the app's name, so only the logo shows. On Today with an empty log, the
  full stop after "...enter them in Settings" sits a little apart from its link.
* **Left open by the entries above.**
  * A shortcut's reading of 180/120 or higher is flagged, with Get help now, only the next time the app is opened; the app does not watch
    what a shortcut sends.
  * The assistant's taste tool: asking you first is the assistant's job, and the app cannot enforce it (the tool's description and the
    server's instructions tell the model to). A taste set for a *kind* of food has no "from your assistant" mark in the preferences screen
    (only in your activity list). The 30-a-day limit is counted in memory.
  * The screens do not read `GET /api/meta` yet; they keep their own copies of the nutrient lists.
  * Safari before 16.4 cannot open a `.zip` and shows the unzip advice. The Health `export.xml`'s `ClinicalRecord` entries and a "pick a
    folder" chooser are not built.
  * The demo has no server to send a phone shortcut to.
* **Still true from 0.4:**
  * **The handbook is still a draft, and the rules still await review.** Every handbook page shows "Draft: not yet reviewed by a
    clinician" until a named reviewer signs it off (the open questions are in `handbook/REVIEW.md`). The rules marked "Expert opinion"
    in the target suggestions, the meal guidance's per-meal caps and score weights, the potassium-additive rule, the default
    carbohydrate tolerance (10 g) and the 10 % ceiling of the "about" tolerance also wait for a renal dietitian or nephrologist. The
    plausible ranges of weights and blood pressure readings are the project's own choice, not clinical numbers, and the handbook's blood
    pressure lines are as unreviewed as the rest of it. Keep `targets.lab_rules_enabled` off on a public demo server.
  * **No AI model is recommended yet.** Every AI feature was tested against fake providers through the real network code, not against a
    live Ollama, OpenAI, OpenRouter or Hermes Agent. The live evaluations for the current `PROMPT_VERSION` (`2026-10-21.1`),
    `python scripts/ai_eval.py` and `python scripts/ai_eval.py --chat` with the model in use, have not been run (*owner*). Speech to text
    is untested against a real server, and the local whisper overlay ships with a placeholder image digest.
  * **Raspberry Pi speed is estimated, not measured** (*owner*). `scripts/bench_guidance.py` has not been run on a Raspberry Pi 4 or 5.
  * **Python 3.15 is in the image only.** `deploy/Containerfile.debian` (the fallback) and the throw-away handbook build stage stay on
    Python 3.14 until PyYAML publishes a cp315 wheel. The handbook is still built with MkDocs and Material; moving to Zensical waits for
    a Zensical release that passes the CI canary, before Material's security fixes end (November 2026 at the earliest).
  * **Signatures need a public repository.** Release signing, provenance and SBOM attestations, and CodeQL run only while the GitHub
    repository is public; `scripts/verify-image.sh` fails for an image released while it was private.
  * **Offline is for the food log.** New entries, and edits and deletes of entries, work without a connection. Profile and target
    changes (on purpose: a care team's targets must not be overwritten by a stale copy), weights and blood pressure, lab results,
    symptoms, food preferences, settings, barcode lookups, AI and new guidance answers need a connection; the Treating a low card still
    works, and handbook pages work offline only once opened on that device.
  * **The kidney-only profile is partly done.** The app and the AI prompts follow a profile with *Diabetes: None*, but the handbook's
    framing and the app's one-line description in the page metadata and the web app manifest ("for a renal diet with type 1 diabetes")
    are the owner's wording to choose.
  * English only; one SQLite file per server; no reminders or notifications; no OIDC sign-in and no second factor yet
    ([docs/ROADMAP.md](docs/ROADMAP.md) lists what is planned, and the owner's next step, a native iPhone app that syncs Apple Health).

## 0.4.0 — 2026-10-22

Version 0.4 adds an assistant you can talk to (the **Ask** chat inside the app, with your voice if you set up speech to text, and
an MCP server for a chat assistant you already use), health data you can bring in (lab results from a spreadsheet, the iPhone
Health app, a patient-portal file or a photo of a report; your own export into another server), a symptoms log and a one-page
visit prep, edits and deletes that work offline, an AI whose reach you choose per feature (your own network, the cloud, or off), and
meal guidance that learns what you like. It also folds in the follow-ups made after 0.3.0 (Server administration on its own page,
carbohydrate and "about" tolerances, "Not chosen yet" in the profile, the online demo). As in 0.3, everything that sends data off your server is
**off until an admin turns it on**, and each person decides for themselves.

**Before you upgrade, read [Upgrading from 0.3](#upgrading-from-03-read-this-first).** The first start migrates the database
(schema steps 8 to 17); take a backup first.

### Highlights

* **Ask: a chat inside the app, by text or voice** (an admin turns it on). Type "How much potassium do I have left today?" and the
  assistant looks up your own targets and log with the app's read-only tools. A low or an emergency in your message is answered by
  the app's own Treating a low or Get help now card without asking the AI, and every answer is checked in code before you see it
  ([docs/assistant.md](docs/assistant.md#the-ask-screen-the-chat-inside-the-app)). With a speech-to-text server you set up, a
  microphone turns your words into text for you to read and fix; the reply can be read aloud with a voice built into your device.
* **Save from the chat, with a trust setting you control.** By default Ask shows a card and saves only when you press Save. If you
  would rather not confirm every time, an admin can allow "Trust it for this conversation" or "Trust it always"; every save then
  shows Undo, and the app's numbers, the low and emergency rules and the dose checks stay on.
* **An assistant of your own, through MCP** (an admin turns it on). Settings → Assistant access makes personal tokens so a chat assistant you already use
  (Open WebUI, a Hermes Agent profile) can ask the app for your numbers instead of guessing them: today's figures, a food search,
  "check this meal", and a safety check. It reads only, unless you tick "Can also save food and recipes" for that token.
* **Symptoms log and visit prep.** Write down a symptom with a severity; the app records and shows it and never says what it
  means (the two handbook warning signs show the handbook's own words). **Trends → Get ready for a visit** makes one page to print or
  save as a PDF: averages against your targets, your latest lab results, your symptoms, your own questions and the handbook's
  checklist. Nothing is sent anywhere.
* **Bring your results in.** Lab results from a spreadsheet (CSV), from the iPhone Health app's clinical records, from a
  patient-portal C-CDA file (all read on your device; nothing is uploaded) and from a photo of a report (only on an AI on your own
  network); you tick what to keep. **Import from a file** also takes the `export.json` of your own export into another server.
* **Edit and delete without a connection.** Changing or deleting an entry that is already on your server now waits on the device
  and is sent in order; if it was changed on another device meanwhile, nothing is overwritten and you choose.
* **Privacy tiers for the optional AI.** An admin can keep two AIs, one on your own network and one in the cloud, and pin each
  feature (photos, meal ideas, describe a meal, Ask) to local, cloud or off; the default is the least trusting one (local). Photos,
  meal ideas and describe a meal can also try the local AI first and go to the cloud only when the local answer fails the app's
  checks. Reading a lab report photo never goes to a cloud AI.
* **Meal guidance learns what you like.** *More like this*, *Less often* and *Not for me* on any suggestion, likes and dislikes by
  kind of food, and what the app notices in your log ("Eaten on 6 of the last 14 days"), each with its reason and each removable.
  Tastes only reorder what already fits your limits; they never relax a limit, hide a warning or touch the Treating a low card. Ask
  can offer to remember a taste you mention (always as a card), and the optional AI is told, by name, what you marked.
* **No diabetes, no carbohydrate goals.** A profile with *Diabetes: None* shows no per-meal carbohydrate goal or alert, and the AI
  instructions follow your profile instead of assuming type 1 diabetes. A new account's kidney stage and diabetes type read "Not
  chosen yet" until you choose.
* **Everyday improvements.** Carbohydrate and "about" tolerances; warnings when potassium, sodium or fluid run high over several
  days; Server administration on its own page; "Add this day to my plan" on the handbook's sample menus; handbook pages you have
  opened work offline; an online demo beside the handbook that can keep your data in your browser if you choose.
* **For people who run a server.** The image now runs Python 3.15 (and is about 1 MB smaller); the Kubernetes base is
  cluster-neutral with an example overlay; `app.admin backup --dir --keep` for backup tools; each release's notes carry the image
  digest; an optional local speech-to-text overlay with no route to the internet.

### Upgrading from 0.3 (read this first)

1. **Back up `kidney.db` first.** The first start migrates the database in place (schema 7 → 17: steps 8 to 17), each step in its
   own transaction. Unlike the 0.2 → 0.3 step, none of them makes an automatic copy. For example, with the running container:
   `podman exec kidney-health python -m app.admin backup /data/before-0.4.0.db` (or `backup --dir DIR --keep N` for a backup tool).
   What the steps add, nothing removed: 8 "Not chosen yet" in the profile (existing profiles count as chosen), 9 the tolerance for
   "about" targets, 10 assistant tokens, 11 and 13 the duplicate guards of the assistant's and Ask's saves (hashes only), 12, 14 and 16
   rebuild `ai_consents` so the consent purposes `chat`, `voice` and `labs` can be stored (every consent is kept), 15 symptoms, 17 the
   source and update time of food preferences. To go back to 0.3, restore the backup you took; 0.3 is not tested on a database that
   0.4 has migrated, and anything entered after the upgrade is lost.
2. **Change the image tag from `:0.3` to `:0.4`.** The minor tag does not move to the next minor on its own, so a host that tracks
   `:0.3` stays on 0.3.x until you change it. The shipped Quadlet unit, compose file and Kubernetes base already say `:0.4`; or pin
   the digest in the release notes after `scripts/verify-image.sh 0.4.0`. `:latest` follows releases, so a host that auto-updates
   `:latest` upgrades itself at its next pull ([docs/deployment.md, "From v0.3 to v0.4"](docs/deployment.md#from-v03-to-v04)).
3. **The image base moved to Python 3.15** (Chainguard's free `python:latest` moved up from 3.14, and the old 3.14 digests no longer
   get security updates). Nothing to do when you pull. If you build the image yourself, `deploy/Containerfile` has the new digests;
   `deploy/Containerfile.debian` (the fallback) and the throw-away handbook build stage stay on Python 3.14 for now.
4. **Kubernetes:** the base in `deploy/k8s` is cluster-neutral now. If you applied it directly after editing it, copy
   `deploy/k8s-overlays/example/`, move your values (`PUBLIC_URL`, `TRUSTED_PROXIES`, the ingress namespace, the route) into it
   and apply the overlay: the base alone now lets no traffic in and trusts only loopback.
5. **Headers.** The app's Content-Security-Policy now ends `trusted-types kh-sw kh-xml` (it was `kh-sw`), and `Permissions-Policy`
   allows the microphone for the app's own origin (`microphone=(self)`, it was `microphone=()`). If a reverse proxy sets your CSP
   instead of the app, add `kh-xml` there, or the patient-portal lab import cannot read any file; if it sets your
   `Permissions-Policy`, allow `microphone=(self)` there for voice input.
6. **Nothing new is switched on.** Assistant access, Ask, voice input, trusted saves and local-then-cloud routing are all off until
   an admin turns them on. On a server that already had a shared AI provider, every AI feature keeps the old rule (`any`: the
   provider each person chose) until an admin picks a route, and the admin table says "Routing is not set up yet"; a new server
   starts every feature on `local`, which is off until a local AI exists. Reading a lab report photo starts on `local` everywhere,
   which is off while no local AI exists.
7. **Things that behave differently without you changing anything:**
   * Meal guidance learns from the log: **Settings → Meal guidance → Learn from my log** is on by default, so suggestions can be
     reordered a little by foods eaten often or planned and passed over, and by anything a person marks *More like this*, *Less
     often* or *Not for me*. A person switches it off there; it never changes a limit or the Treating a low card.
   * Today: a meal's carbohydrate is "over" only more than the carbohydrate tolerance (10 g by default) above the meal's goal, and
     carbohydrate eaten to treat a low is left out of the meal's goal. New warnings appear when planned food runs potassium,
     sodium or fluid over your limit again after 2 of the 3 days before, or phosphorus or protein above the target over a week.
   * A new account's Profile shows "Not chosen yet" for the kidney stage and diabetes type (the app keeps using stage 3b and type 1
     for targets until then); existing profiles count as chosen.
   * Server administration is its own page (the shield button next to Settings), Settings holds personal settings only, and the
     text for AI ideas moved from Settings → AI ideas to Settings → Meal guidance → Your food preferences.
   * The AI instructions changed (`PROMPT_VERSION` is `2026-10-21.1`): they follow the profile, a taste list is added for meal ideas
     and Ask, and a stage or diabetes type not chosen yet is sent as "not chosen yet". Nothing about lows or doses changed.
   * The data export gains `builtin_foods`, `symptoms` (and `symptoms.csv`) and all four food-preference values; the export version
     stays 1 and older files still import. Every log entry in an API answer carries a `version`; `PUT` and `DELETE /api/log/{id}`
     take an optional `If-Match`, and without it behave as before.
   * `requirements.txt` and `requirements-dev.txt` are gone; install from the hash-locked files
     (`pip install --require-hashes --no-deps -r requirements-dev.lock`).

**New optional settings** (all off or at a safe default; the full list is in
[docs/deployment.md](docs/deployment.md#configuration) and `app/config.py`; settings not set in the environment can be changed in
Server administration → Server settings):

| Area | Settings |
|---|---|
| Assistant access | `ASSISTANT_ENABLED` (off): personal tokens and `POST /mcp` |
| Ask | `AI_CHAT_ENABLED` (off), `AI_ALLOW_TRUSTED_SAVES` (off) |
| Voice for Ask | `AI_VOICE_ENABLED` (off), `STT_BASE_URL`, `STT_MODEL`, `STT_API_KEY_FILE` (write-only), `STT_TIMEOUT_S` (60), `STT_DAILY_LIMIT` (100 recordings per person per day), `STT_MAX_AUDIO_BYTES` (1.5 MiB); all `STT_*` values are environment-only |
| Which AI each feature uses | `AI_PROVIDER_ROLE` (`local` or `cloud`, environment only), `AI_ROUTE_PHOTOS`, `AI_ROUTE_MEAL_IDEAS`, `AI_ROUTE_DESCRIBE` (`local`, `cloud`, `off`, `any` or `local_then_cloud`), `AI_ROUTE_CHAT` (no `local_then_cloud`), `AI_ROUTE_LABS` (`local` or `off` only); defaults `local` |
| Limits | `MAX_IMPORT_BYTES` (16 MiB, only for `POST /api/me/import`) |
| Tools | `python -m app.admin backup --dir DIR --keep N`; `deploy/compose.stt-whisper.yaml` (optional local speech to text) |

`deploy/compose.yaml` passes `ASSISTANT_ENABLED`, `AI_PROVIDER_ROLE` and the `AI_ROUTE_*` settings through; the other switches are
changed in Server administration, and the `STT_*` values go in your own environment (or come from the whisper overlay).

### For people using the app

* **Ask can remember what you tell it you like, and the optional AI knows your tastes.** Tell Ask "I don't really like
  salmon" (or "I like lentils", "fewer sweets") and it may offer to remember it for your meal suggestions. This is **always
  a card, even if you chose to trust Ask**: "Remember this for your suggestions? Salmon: less often." with **Remember** and
  **Cancel**. Nothing changes until you press **Remember**; **Undo** puts back exactly what was there. It works for one
  food or a whole food group, and Ask only offers it when you say a taste, never from what you log or ask about. A taste
  only changes the order of suggestions, never a limit, a warning or the Treating a low card, and it is not an allergy
  filter. Meal ideas and Ask are now told, by name, the foods and food groups **you** marked *More like this*, *Less
  often* or *Not for me* (at most 10 of each), only with the consent you already gave for them and shown in "What will be
  sent?"; what the app learned from your log is never sent, and describe a meal, photos and lab report photos get none of it.
  An AI idea may say "uses a food you said you like" only for a food you marked, and an idea that uses a food you said *Not
  for me* is dropped. A chat assistant connected with a token cannot do any of this. Fixed on the way: an AI idea's "uses
  foods you often have" was removed when the food's suggestion card already showed two other reasons (a card shows at most
  two); it now holds for every food you had on at least 2 of the last 14 days, as the card's own rule says.
* **Food preferences and what the app learns from your log.** Meal guidance can now take your
  taste into account. For each food you can say *More like this*, *Less often*, *Not for me* or *Stop using what you
  learned about this food*; for each kind of food (fruits, grains, …) *Like* or *Less often* next to the existing *Never
  suggest*. A like lifts a food a little in the suggestions and a "less often" lowers it; neither can make a food fit
  that does not fit your limits, and neither hides anything (only *Not for me* and *Never suggest* do). A liked food shows
  "You said you like this." It is not an allergy filter: the app cannot tell whether a food contains an allergen, so check
  labels. The app also reads your log and can tell you what it saw ("Eaten on 6 of the last 14 days", "Usually at
  breakfast", "Eaten together at lunch on 3 days", and one new one: "Planned 4 times in 30 days, eaten once" for a food you plan
  again and again but pass over, which lowers it slightly); each can be stopped, and a switch, *Learn from my log*, turns
  every learned signal off. Nothing learned is stored; it is worked out each time from your log. It works in the app and in
  the online demo, and your choices are part of your export and import.
* **Tell the app what you like, and see what it learned.** The **⋯** next to a suggestion, a swap idea or a food in a plan now
  has **More like this**, **Less often** and **Not for me**; the one you chose shows a check mark, choosing it again takes it
  back, and a message confirms each change. **Settings → Meal guidance → Your food preferences** lists your choices (change or
  remove each), lets you set every kind of food to **None**, **Like**, **Less often** or **Never suggest**, and shows what the
  app learned from your log with the reason: **Keep** or **Stop using this** for a food, **Save as a meal** or **Not this meal**
  for a meal you often have, and the **Learn from my log** switch. The text for AI ideas ("Food preferences for AI ideas") moved
  there from **Settings → AI ideas**. Less often and Not for me are about taste, not an allergy filter: the app cannot tell
  whether a food contains an allergen, so check labels. Changing a choice needs a connection to your server (nothing is queued).
  Treating a low never shows these buttons.
* **Meals you usually have, or the starter meals, no longer come up when they hold a food you marked *Not for me* or a kind
  of food you never want.** Before, only single foods were left out. A meal you saved yourself is still offered (you built
  it; edit it to change it).
* **The *Treating a low* options are never empty.** If you had marked every low-treatment food *Not for me* (or their food
  groups *Never suggest*), the options list came up empty. Now the whole list is shown with one line, "Shown although you
  marked them Not for me.", because you must always have something to take. Taste (likes, "less often", what the app
  learned) never changes the low-treatment options, the card or its swaps. Nothing delays or blocks treating a low.
* **A message at the bottom of the screen no longer blocks a tap.** The short message that appears for a few seconds
  (for example "2 entries were changed on another device" after you come back online) could cover the conflict
  card's buttons on a phone and swallow the tap; taps now go through to what is under it.
* **The online demo can keep your data in your browser (you choose).** The demo's banner has a new button, **Keep my data in
  this browser**. It opens a sheet that says plainly that your data stays only in this browser on this device and nothing is
  sent anywhere; that clearing site data, private browsing, or the browser deciding to free up space can delete it; that you
  should export regularly; that on a shared device others can see it; and that for real use you should run your own server.
  Nothing is stored until you tick **I understand** and press the button; you start from an empty log of your own or from the
  sample data, and the page asks the browser to keep the data and tells you whether it agreed. After that the demo works like
  a small log with no server: each change is saved in the browser a moment later and is there the next time you open the demo.
  **Settings → Your data** then downloads `export.json` (the same file a server's export holds, so you can import it into a
  real server later) and **Import from a file** takes an `export.json` from this demo or from a server, with the same checks
  and refusals as a server's import. **Stop keeping data here** deletes the stored copy after asking. In a private window, or
  where the browser blocks storage, the sheet says so and the demo stays in memory; a copy saved by a newer version of the
  demo is never loaded or overwritten; a second tab that finds the stored copy changed stops saving and says so. The mode
  exists only in the online demo; the installed app never uses it. See [docs/demo.md](docs/demo.md).
* **Import lab results from a patient-portal file (C-CDA .xml).** Many patient portals (MyChart and others) can download a
  "health summary" or "visit summary" as a C-CDA XML file. **Lab results → Import from a patient portal file (C-CDA .xml)** reads the
  lab results in it: download the file in the portal (choose the XML or C-CDA format, not the PDF) and choose it in the app. **The file
  is read on your device and nothing is uploaded**; your server never sees the XML. The app shows a line such as "12 results found in
  2 files; 3 results of tests the app does not track; 1 not completed", then the same review table as the other imports: the new
  results start ticked (they come from your health system, not from an AI), ones you already have do not, and only the ticked rows are
  saved, through the same save as a spreadsheet (so the potassium warning works the same). It reads the Results section only, completed
  results of the nine tests the app keeps (matched by LOINC code, the same table as the Apple Health import), converts units only with
  the app's own table, and lists what it cannot read (a result like "<0.5", an unknown unit, no usable date) with the reason. Your
  name, address, record numbers, doctors and notes in the file are never read. A file that contains a DOCTYPE or ENTITY declaration
  (a real health summary has none) is refused, up to 20 files of 5 MB each. See
  [the handbook](handbook/docs/app/targets-and-warnings.md#import-lab-results-from-a-patient-portal-file).
* **Edit and delete an entry without a connection.** Changing an entry that is already on your server (its amount, meal,
  day, **eaten** or **planned**, or note, and the **Eaten** button) or deleting it now works offline, like adding food does:
  Today shows the change at once, marked **waiting to sync**, and it is sent, in order, when your server can be reached.
  **Nothing is overwritten silently.** If the same entry was changed on another device while yours was offline, your change
  is **not** sent: **Settings → This device** shows a card, "This entry was changed on another device while you were
  offline", with what your server has and your change side by side, and two buttons: **Keep the saved one** (your change
  is dropped) or **Use mine** (it is sent on top of what is there now). If the entry was deleted elsewhere, the app says "This
  entry no longer exists" and drops your change. An entry you added offline and that has not been sent yet is edited or
  deleted right on the phone. Treating a low is edited and deleted like any other entry. **Your profile and targets still
  need a connection** (a care team's targets must never be overwritten by a copy that waited on a phone). See
  [Install on your phone](docs/install-on-your-phone.md#offline) and [Logging food](handbook/docs/app/logging.md#offline).
* **Import lab results from the iPhone Health app (clinical records).** If you linked your health system in the Health app,
  **Lab results → Import from Apple Health (clinical records)** reads those results from the Health export: you unzip the
  export in Files, open `apple_health_export/clinical-records`, and choose all the files there. **The files are read on your
  phone and nothing is uploaded**: the app shows a line such as "41 results found in 380 files; 12 results of tests the app
  does not track; 3 results in a unit the app cannot convert", then the same review table as a spreadsheet import. The new
  results start ticked (they come from your health system, not from an AI), ones you already have do not, and only the ticked
  rows are saved, through the same save as a spreadsheet (so the potassium warning works the same). It reads final, amended or
  corrected lab results of the nine tests the app keeps (matched by LOINC code, listed with their loinc.org links in
  [docs/targets-and-labs.md](docs/targets-and-labs.md)), converts units only with the app's own
  table, and lists what it cannot read (a result like "<0.5", an unknown unit, no usable date) with the reason. Names, record
  numbers, doctors and notes in the files are never read; it reads up to 2,000 files of 1 MB each. See
  [the handbook](handbook/docs/app/targets-and-warnings.md#import-lab-results-from-the-iphone-health-app).
* **Local first, cloud only when the local answer fails (if your admin chooses it).** For photos, meal ideas and describing a
  meal, an admin can set the route to **Local, then cloud**. Your request goes to the AI on your own network first; a
  cloud company sees it **only if** that answer failed the app's checks (it was not usable, or the app's rules threw all of it
  out) **and** you agreed to send that kind of data to that company. If the local AI is switched off, slow, over its limit or
  declines the question, the cloud is not asked. The consent sheet names both hosts, says when the cloud one is used and has its
  own tick box (**Also allow the cloud AI (host) as the fallback**; leave it off and the cloud is never asked, and agree later
  from Settings → AI ideas or from the answer that says it was not asked); "What will be sent?"
  shows both requests and says the second goes only if the first fails the checks; and an answer that came from the cloud says so:
  *The local AI's answer did not pass the app's checks, so the cloud AI (host) answered.* AI activity lists both calls, and each
  counts in your daily limit. Settings → AI ideas reads *Runs on your local AI (host); if its answer fails the app's checks, on
  the cloud AI (host).* Ask and lab report photos never work this way. See
  [docs/ai.md](docs/ai.md#local-first-cloud-only-when-the-local-answer-fails).
* **Read lab results from a photo of a report (only with an AI on your own network).** On **Lab results**, below "Import
  from a spreadsheet", **Read a lab report photo** takes a photo or screenshot of a lab report (a PDF can be screenshotted)
  and copies the printed results of the tests the app keeps (potassium, phosphate, albumin, bicarbonate, urine
  albumin-to-creatinine ratio, creatinine, cystatin C, eGFR, HbA1c). **Every row starts unticked** under "Read by AI from
  your photo. Check each value against the report before you tick it."; you enter any date it could not read, tick what
  matches, and only the ticked rows are saved (through the same save as a spreadsheet import, so the potassium warning
  works the same). The AI only copies: it never says whether a result is normal, high or low. A report can show your name,
  date of birth and record numbers, which cannot be removed from a photo, so this runs **only on the local AI**: never on
  a cloud AI and never on a key of your own, and it is **off** (with the reason on the card) when your admin has no local
  AI. It has its own consent ("Lab report photos"), the photo is not kept (the AI activity list holds its fingerprint
  only), and it needs no network from your browser. See [docs/ai.md](docs/ai.md#lab-report-photos).
* **Settings → AI ideas says where each AI feature runs.** When your admin keeps an AI at home as well as one in the
  cloud, one line per feature (photos, meal ideas, describing a meal, Ask) says "Runs on your local AI (host)", "Runs on
  a cloud AI outside your network", or that your admin switched it off (off is off for everyone). A feature that moves
  to another AI asks for your consent again for that AI. Your own key stays your own choice. See
  [docs/ai.md](docs/ai.md#which-ai-does-each-feature-use).
* **Visit prep: one page for an appointment.** **Trends → Get ready for a visit** opens a page you can **print or save as a
  PDF** (your browser's own print): choose the last 2 weeks, 4 weeks or 3 months and it shows your **average sodium,
  potassium, phosphorus and protein** (and fluid, if you have a target) per day against your targets, the same numbers as the
  period summary, with how many days had entries (a value some foods do not list reads "at least" or "Not listed", never 0);
  the **latest result of each lab test** with its date, the one before it and an arrow (↑ ↓ →) that only compares the two
  numbers; the **symptoms** you recorded, with the handbook's own words for the warning signs; **your own questions**; and the
  handbook's checklist for visits to tick. Printed, it is black on white without the menus and fits one sheet of A4 or Letter
  for a typical month. **Nothing is sent anywhere, and your questions are not saved at all**: they stay in the open page and are
  gone when you leave or reload it, so print or save the PDF first. Your name is printed only if you gave the app a display
  name. The page says what you recorded and never what it means. See
  [Reports for your care team](handbook/docs/app/reports-for-your-team.md#visit-prep-one-page-for-an-appointment).
* **Write down a symptom.** **Today → Symptoms → Add** records a symptom for a day: pick it (swelling, itching, tiredness,
  cramps, nausea, breathlessness, poor appetite, or **Other** with a name of your own), choose **Mild**, **Moderate** or
  **Severe** and add a note if you like. **Edit** and **Delete** are on each entry; **Trends → Symptoms** lists what you
  recorded in the days on screen (how many days, the worst severity, the dates), and your export holds them
  (`symptoms.csv` and `export.json`; **Import from a file** brings them back). **The app only records and shows them: it
  never says what a symptom means, what causes it or what to do about it.** The two symptoms that the handbook's
  [Get help now](handbook/docs/get-help-now.md) page lists as warning signs, breathlessness ("Call 911 now") and new
  swelling ("Call your care team today"), show the handbook's own words and a link to that page, and a severe one stands
  out and comes first. Symptoms are never sent to an AI provider or an assistant. They need your server (they are not
  saved while you are offline). See [Reports for your care team](handbook/docs/app/reports-for-your-team.md) and
  [docs/privacy.md](docs/privacy.md).
* **Talk to Ask (when the admin sets up speech to text).** A **microphone** button next to Send: tap, speak, tap again
  (a minute at most). The first time, a sheet says where your recording goes ("Your recording is sent to <host> to turn it
  into text, then deleted. Nothing is kept.") and nothing is recorded before you agree. **The words appear in the question
  box for you to read and fix; nothing goes to the AI until you press Send.** **Read answers aloud** (a switch, off by
  default, remembered on this device) speaks the answer with a voice built into your device, never an online voice. The
  browser's own speech recognition is not used. See [docs/assistant.md](docs/assistant.md#talking-to-ask-voice).
* **Ask: a chat inside the app (when the admin turns it on).** A new **Ask** tab, for people who use AI ideas: type
  a question ("How much potassium do I have left today?", "Can I have a banana as a snack?") and press Enter. The
  assistant looks up your own targets and food log with the app's read-only tools and answers in a few plain
  sentences, with **From the app** under the answer showing the figures the app itself worked out. **A low or an
  emergency in your message is answered by the app's own Treating a low or Get help now card at once, without asking
  the AI**, and nothing in Ask ever tells you to wait or skip a low treatment. The app checks every answer before you
  see it: one that touches on insulin or medicine doses, or has a number the app did not work out, is replaced by a
  notice and the app's own numbers; links are removed; lab words add "Lab results are for your care team to
  interpret." The conversation stays in the page (**New conversation**, reloading or signing out clears it; the server
  keeps no transcript). Ask has its own consent ("What will be sent?" shows the exact request) and one question can
  use up to 7 AI calls, each counted in the daily limit. Speaking a question is the "Talk to Ask" item above. The demo shows the tab with a note and
  no input. See [docs/assistant.md](docs/assistant.md#the-ask-screen-the-chat-inside-the-app).
* **Ask can save food and recipes, with a trust setting you control.** Ask the assistant to "log a banana for
  breakfast" or to save a recipe. By default (**Settings → AI ideas → How much do you trust the assistant? → Ask me
  before every save**) it shows a **card**: the foods the app found, the amounts, the app's totals and "Nothing has been
  saved yet", with **Save as eaten**, **Save as planned** and **Cancel**. Only your press saves, through the same route
  as any other save. If you would rather not confirm every time, you can choose **Trust it for this conversation** (you
  switch it on in Ask; it ends with **New conversation**, a reload or after 12 hours) or **Trust it always**, after a
  warning: the assistant can pick the wrong food or the wrong amount. Then it saves at once, all or nothing, and every
  save shows what was saved with **Undo**. Both options need your admin to allow them; with that off, Ask always asks
  first. The app's numbers, the low and emergency rules and the dose checks stay on in every mode; a message about a low
  never saves; a food eaten to treat a low is saved and never warned about; photo and label readings are always shown to
  you to check. Every change of your choice, and every save by Ask, is in your activity list (saves read "with Ask").
* **Assistant access tokens** (when the admin turns assistant access on). **Settings → Assistant access** makes
  personal tokens for a chat assistant you connect: it may read your own food log and targets and cannot change
  anything unless you tick **Can also save food and recipes** (off by default; see the next entry). Give a token a name
  and an expiry (30 days, 90 days or 1 year); it is shown once, with **Copy token**, and never again. The list shows when each token was made, last used and expires; **Revoke** ends one
  at once, and you can have 5 at a time. Changing your password, a password reset, or your account being
  disabled or deleted revokes all of them; your activity list shows when tokens were made and revoked; see
  [docs/assistant.md](docs/assistant.md).
* **Talk to an assistant (optional).** With a token, a chat assistant you already use (Open WebUI, with voice if
  you like, or a Hermes Agent profile with tools) can ask the app for your numbers instead of guessing them: your
  targets and what is left of today, a food search, "check this meal" (each food found in the app, scaled to the
  amount, its warnings, the totals and your day as if you had planned it; nothing is saved), and a safety check
  of every message that shows the app's **Treating a low** card (with your own grams) or **Get help now** first.
  Unknown values stay unknown, and the assistant gets no doses or medicine advice from the app. A token reads
  only, unless you tick **Can also save food and recipes** when you make it (the list then says "Read and save"
  instead of "Read only"; a token cannot be changed later): the assistant can then add food to your log, eaten or
  planned, for a meal and day, and save a recipe as a saved meal (the ingredients for the whole recipe; its note says
  how many servings it makes and keeps the source link as text, which the app never opens). It is told to read the
  items back and wait for your yes, and to say what it saved. If any food is unclear nothing at all is saved and it
  asks you. Food you say you ate to treat a low is saved like any other entry and never delayed or warned about. A USDA
  food it finds is added to your food list first, as the Food screen's import would. Everything it saves is an ordinary
  entry or saved meal you can edit or delete, and your activity list shows each save with the token's name. It cannot
  edit or delete anything. [docs/assistant.md](docs/assistant.md) explains how to connect it, the system prompt to give
  it, and its honest limits: the app cannot check what the chat model finally says, and a cloud model sees what you type
  and what the app answers.
* Opening a sheet (Quick add, an entry, the scanner) no longer pulls the cursor out of a field you have
  already started typing in: the first field gets the focus a moment after the sheet opens only if you
  have not moved to another one.
* **Import your data into another server.** **Settings → Account → Your data → Import from a file**: choose the
  `export.json` from an export of yours (open the `.zip` first) and the app reads it in your browser and asks the
  server to check it. You see what would be added (log entries, your own foods, saved meals, lab results,
  "Not for me" foods), what is left out and why (a food that is not in the file and not built in is listed, never
  guessed; a saved meal that loses a food says so in its note), and what is never imported, before anything
  changes; **Import** then adds it all or nothing. It needs your password again. Passwords, sign-in sessions,
  assistant tokens, keys, AI activity and your Open Food Facts and AI choices are never imported, even if a
  file has them. An account that already has entries, foods,
  saved meals or lab results is refused unless you tick **Add to my existing data**; then whatever is already
  there is left out, so importing the same file twice adds nothing. Your profile, targets and meal-guidance
  settings are replaced only if you also tick **Also replace my profile, targets and settings** (off by
  default: you may have agreed them with your care team on this server). The numbers of an imported entry are
  recalculated from its food and servings, as for any entry. The demo explains this and, with **Keep my data in this browser** on, imports like a server
  ([docs/privacy.md](docs/privacy.md), handbook *Your data*).
* **Handbook pages work offline once opened.** The app keeps a copy of each handbook page you open (and
  what it needs to show), so **Learn** pages you have read before open without a connection, for example
  on a flight or when the home server is down. A page you have not opened on this device says so instead
  of showing the browser's error page. Nothing personal is kept: the handbook is the same for everyone.
  **Settings → This device → Clear offline data on this device** removes the copy.
* **"Not chosen yet" for the kidney stage and the diabetes type.** A new account's Profile no longer
  shows stage 3b and type 1 diabetes as if the person had picked them: both read "Not chosen yet" until
  they choose, and Today shows a one-line prompt meanwhile. The app keeps using stage 3b and type 1
  diabetes for its targets and guidance until then, so the Treating a low card stays available. Target
  suggestions wait until both are chosen. Existing profiles count as chosen (schema step 8).
* **Carbohydrate tolerance on Today.** A meal's carbohydrate shows as over only when it is more than your
  carbohydrate tolerance above the meal's goal: 10 g unless you change it in Settings → Meal guidance
  (5–20 g), the number the meal suggestions already used. A 60.6 g dinner planned as "close to your goal"
  for a 60 g goal no longer shows "Projected over". Carbohydrate you ate to treat a low is left out of the
  meal's goal, so treating a low never makes a meal over; it still counts in the day's totals.
* **A tolerance for "about" targets.** Profile → *"About" targets: on target up to (% above)*, 0–10 %, sets
  how far above a one-number target, such as protein "about 56 g", still counts as on target (Today, the
  plan, the period summary). It starts at 0, the earlier behaviour: no guideline gives a number, so it is
  yours to set with your dietitian. Alerts now call such a number "today's target" instead of "today's
  maximum" (schema step 9).
* **Running high over several days.** When you plan food, Today warns if potassium, sodium or fluid goes over
  your limit again after being over on 2 of the 3 days before (on hemodialysis with dialysis days set: the
  total since your last dialysis day), and if phosphorus or protein would average above your target over the
  past week. It names the planned foods that add the most, and the Plan week marks the day. It uses your own
  targets, only looks at planned food, and never blocks anything.
* **Server administration has its own page.** Admins open it with the new shield button next to the
  Settings gear (or Settings → Admin): People, Server settings, Shared keys, Usage, the Activity log,
  About this server and AI providers, with chips to jump between them. Settings now holds only personal
  settings. Members never see the button or the page, and the server still refuses every admin request
  from a member.
* **Settings → AI ideas explains the setup first.** When AI is on, the page opens with *How AI help is set up:
  three questions*: which model answers, what it may do, and whose key pays and who can read the request,
  with a link to the handbook's *Optional AI* page.
* **No diabetes, no meal carbohydrate goals.** If your profile says *Diabetes: None*, meals have no
  carbohydrate goal: Today no longer shows a carbohydrate line in each meal or warns that a meal is over its
  carbohydrate goal, Settings → Meal guidance explains instead of showing the carbohydrate tolerance and
  the carbs taken for a low, and Profile hides the per-meal and per-snack carbohydrate targets (their values
  are kept). The day's carbohydrate still counts like any nutrient. The "Not medical advice" note below
  Profile and in Settings → About no longer mentions insulin decisions. Until you choose a
  diabetes type the app keeps using type 1, as before.
* **The AI no longer assumes you have type 1 diabetes.** The instructions meal ideas and Ask start with used to say
  "chronic kidney disease and type 1 diabetes" for everyone. They now describe you from your profile: your kidney stage
  (or "not chosen yet"), dialysis if you have it, and a diabetes type only if your profile has one. With *Diabetes:
  None* they say kidney disease only; until you choose, they say not to assume either way. **Nothing else changes: the
  rules about lows, doses and medicines are the same text for everyone** (a profile with "None" can still have a low), and
  a message about a low still gets the app's Treating a low card without an AI call. The data changes a little: a stage or
  type you have not chosen yet is sent as "not chosen yet" instead of the stored default, and with *Diabetes: None* the
  per-meal and per-snack carbohydrate goals are not sent. Describe a meal and the photo features still send no profile data.
  See [docs/ai.md](docs/ai.md#the-instructions-follow-your-profile).
* **Lab results from a spreadsheet.** Lab results → *Import from a spreadsheet* reads a CSV file with a date
  column and one column per test ("Date, Potassium (mmol/L), Creatinine (umol/L)", with other names such as K,
  CO2 or HbA1c understood). The file is read on your device: every result is shown converted before
  anything is saved, you tick the ones to keep, and only those are sent, never the file or its other
  columns. Values that are not one number ("<0.5", ">90"), dates in the future, results outside the
  plausible range and results already saved are listed and left out. New route: `POST /api/labs/import`.
* **"Add this day to my plan" on the handbook's sample menus.** Under each day of the seven-day menus is a link
  that opens the app at a sheet for that day: the day's foods, each with the app's own name and numbers, grouped by
  meal with a tick box, a date (tomorrow, or the next day with nothing logged or planned) and what the day adds up
  to together with what you have already planned. Untick what you do not want and press **Add to plan**; the foods
  are added as **planned**. **Nothing is saved until you press Add to plan**, and pressing it twice adds nothing
  twice. The link only names foods from the app's own list and how many servings; a food that is not in that list,
  an amount that makes no sense or a link that was changed is listed under **Not added** with the reason, or the
  whole link is refused. If you are signed out, the app keeps the link in memory while you sign in and then shows the
  sheet (a page reload or an outside sign-in page forgets it: open the link again). A food that treats a low is
  planned like any other food and gets no warning of its own. On the GitHub Pages copy of the handbook the link opens
  the app's demo. See [Planning meals and using the menus](handbook/docs/app/planning-and-menus.md#using-the-handbooks-sample-menus).
* **Try the app without installing it.** When the handbook is published on GitHub Pages, the app's demo is
  published beside it, at `demo/`, and every handbook page links to it ("Try the app (demo)"). It is the real
  app with a sample person and a month of meals, running entirely in your browser: nothing you type leaves
  the page, and reloading starts over. Its Learn links open the handbook pages next to it.

### For people who run a server

* **The AI instructions changed: `PROMPT_VERSION` is `2026-10-21.1` (it was `2026-10-07.1`).** The meal-ideas and Ask instructions are
  worded from the person's profile, Ask has a chat protocol and saving tools, lab report photos have a task line, and food preferences
  add a taste list. The rules about lows, doses and medicines are the same text for every profile. If you choose a model for Ask or
  meal ideas, run the golden set with it (`python scripts/ai_eval.py` and `python scripts/ai_eval.py --chat`,
  [docs/ai.md](docs/ai.md#for-contributors)); the project's own live run for this version is still to do.
* **Schema step 17** (`food_preferences.source` and `updated_at`, back-filled; nothing is removed) runs at the next start,
  in one transaction. Take a backup first as for any upgrade. The "Not for me" routes keep their shapes; new routes are
  `GET /api/guidance/preferences`, `PUT` and `DELETE /api/guidance/preferences/{food_id}` and `GET /api/guidance/learned`.
  `export.json` → `food_preferences` now carries all four values with `source` and `updated_at`, and the import reads files
  from before the change. The guidance rules version is `2026-10-21.1`. Per request the ranking reads one more indexed query
  (the entries still planned on the last 30 days); the guidance performance budget is unchanged.
* **The Content-Security-Policy names one more Trusted Types policy: `trusted-types kh-sw kh-xml`.** The patient-portal
  (C-CDA) lab import parses the .xml file in the browser, and the browser's XML parser is a Trusted Types sink; the new
  `kh-xml` policy is created once by the app and passes only files without a DOCTYPE or ENTITY declaration. If you set
  your own CSP at a reverse proxy instead of using the app's header, add `kh-xml` there too, or that import cannot read
  any file. See [docs/security.md](docs/security.md).
* **Importing an export that holds glucose tablets (or gel, shots or a salt substitute) works.** The built-in list gives
  glucose tablets, gel and shots and the two salt substitutes a negative food number of their own (where a USDA food has its
  FoodData Central id), and a copy of such a food keeps it. An export of a log that used one wrote that number in
  `builtin_foods` (and in `custom_foods` for a copy), and the import refused the whole file with "builtin_foods[0].fdc_id: Input
  should be greater than or equal to 1". It now reads them; a number that matches no food here is reported as a built-in food this
  server does not have, as before. (Found while building the demo's import: a log kept in the online demo with the built-in glucose
  tablets is the common case.)
* **Entries have a `version`, and `PUT` / `DELETE /api/log/{id}` take `If-Match`.** Every entry in an API answer carries
  `version`, a short hash of what is stored (nothing new is stored: no schema step). A `PUT` or `DELETE` with
  `If-Match: "<version>"` that does not match answers **412** with `{"detail", "current": <the entry>}` and changes nothing;
  an entry that is not yours is a 404 first, with or without a valid version. Without the header both routes behave as
  before. The data export leaves `version` out and the import accepts and ignores it. See
  [ARCHITECTURE.md](ARCHITECTURE.md#offline-edits-and-deletes-roadmap-note-02-r5-queueable-offline-actions).
* **Privacy tier 3: `local_then_cloud`.** `ai.route.photos`, `ai.route.meal_ideas` and `ai.route.describe`
  (`AI_ROUTE_PHOTOS`, `AI_ROUTE_MEAL_IDEAS`, `AI_ROUTE_DESCRIBE`) accept a fifth value, `local_then_cloud`: the call goes to the
  local AI, and the cloud AI (the provider with the role `cloud`) is sent the same request, prepared exactly as the route `cloud`
  would, **only when the local answer fails the schema or the app's rules**, and only for a person who agreed to send that purpose
  to the cloud host. It is not used when the local AI is unreachable, slow, erroring, over quota or declines. Both roles are
  needed (with no cloud AI it behaves as `local`; with no local AI it is off). The admin table has a **Local, then cloud** column
  with the one-line rule and a warning; `PUT /api/admin/ai-routing` and the settings refuse it for Ask (`400 no_fallback`) and
  for lab report photos (still `local` or `off` only). Defaults and the upgrade rule are unchanged, so nothing changes until an
  admin picks it. No schema change. Each call is counted in `ai.shared_daily_limit` and has its own AI activity row. See
  [docs/ai.md](docs/ai.md#local-first-cloud-only-when-the-local-answer-fails) and [docs/privacy.md](docs/privacy.md).
* **Lab report photos: a new routed feature that is local or off only.** `ai.route.labs` (`AI_ROUTE_LABS`) takes `local` or
  `off` and refuses `cloud` and `any` (in the setting, the admin table, `PUT /api/admin/ai-routing` and the environment).
  The default is `local`: with no local AI (a shared provider with the role `local`, a vision model, a private host) the
  feature is off. A server upgraded from an earlier version starts it on `local` even though its other features start on
  `any`. **Schema step 16** rebuilds `ai_consents` so the new consent purpose `labs` is allowed (every existing consent is
  kept; back up before upgrading, as always). `POST /api/ai/read-lab-report` is the new route (raw JPEG body, `?dry_run=true`);
  it counts in `ai.shared_daily_limit`; the AI activity row keeps no copy of the AI's answer. The admin's routing table shows
  only Local and Off for that row. See [docs/ai.md](docs/ai.md#which-ai-does-each-feature-use).
* **Which AI does each feature use? (privacy tiers, tier 1).** You can now keep **two shared AI providers at once**, a
  *local* one on your own network (Ollama on a home GPU) and a *cloud* one, and pin each feature (**photos**, **meal
  ideas**, **describe a meal**, **Ask**) to *local*, *cloud* or *off*: Server administration → AI providers → *Which AI
  does each feature use?*, the settings `ai.route.*`, or `AI_ROUTE_PHOTOS`, `AI_ROUTE_MEAL_IDEAS`, `AI_ROUTE_DESCRIBE`,
  `AI_ROUTE_CHAT`. **The default is the least-trusting one: every feature is local, so with no local AI a feature is off
  until you pin it to cloud.** Only a provider on a private host (`AI_PRIVATE_HOSTS`; a name must be listed by name) can be
  the local AI, the server re-checks that before each call and refuses to connect to the local AI on a public address,
  and the table warns "this sends … to <host>, outside your network" before a feature is pinned to the cloud. The
  environment provider takes a role with `AI_PROVIDER_ROLE=local|cloud` (the Ollama overlay `deploy/compose.ai-ollama.yaml`
  sets `local`). **Upgrading changes nothing:** a server that already has a shared provider starts every feature on
  `any` (the old rule: the provider each person chose), and the table says "Routing is not set up yet" until you
  choose; a new server starts on the defaults. A person's own key stays their choice; `off` is off for everyone. Consent,
  quota and the AI activity list follow the provider a feature uses, so a feature moved to another provider asks for
  consent again. The Ask microphone is not routed: it belongs to Ask (its recording goes to the transcription server, and
  Ask `off` takes it along). No schema change. [docs/ai.md](docs/ai.md#which-ai-does-each-feature-use),
  [docs/privacy.md](docs/privacy.md).
* **Voice input for Ask** is a new switch, **off by default**: Server administration → Server settings → Optional AI →
  *Voice input for Ask (a microphone button)*, or `AI_VOICE_ENABLED=true`. It needs Ask on and **a transcription server you
  set up**: `STT_BASE_URL` (one OpenAI-compatible `/v1/audio/transcriptions` endpoint, base ending in `/v1`), `STT_MODEL`,
  `STT_API_KEY_FILE` if it wants a key (write-only, never returned), `STT_TIMEOUT_S`, `STT_DAILY_LIMIT` (100 recordings per
  person per day) and `STT_MAX_AUDIO_BYTES` (1.5 MiB). The address follows **the same rules as an AI provider** (the pinned
  SSRF transport; a LAN host such as `stt:8000` only when `AI_PRIVATE_HOSTS` lists it); there is no new outbound path.
  **Recordings are transcribed and deleted: never written to disk or the database, never logged, and the transcript is not
  stored either.** The AI activity list gets one row per recording (host, model, a length bucket, the outcome; no words).
  Server administration → AI providers → *Speech to text* shows the host and model (never the key) with **Test
  transcription** (one second of silence). **`Permissions-Policy` now allows the microphone for the app's own origin
  (`microphone=(self)`, it was `microphone=()`)**; everything else in the header is unchanged. **Schema step 14**: `ai_consents` is
  rebuilt so a consent for the new purpose `voice` can be stored (every consent is kept; as always, back up before
  upgrading). `deploy/compose.stt-whisper.yaml` is an optional overlay with a local speech-to-text container on an internal
  network with **no route to the internet** (read-only, no capabilities, non-root, limits, a health check): put the model in the
  volume once beforehand, and **replace the digest placeholder with a digest you verified** before using it. The browser's own
  speech recognition is never used (Chrome would send the audio to Google, Safari to Apple). See
  [docs/ai.md](docs/ai.md#voice-input-speech-to-text).
* **Ask (a chat with the AI inside the app)** is a new switch, **off by default**: Server administration → Server
  settings → Optional AI → *Ask (a chat with the AI inside the app)*, or `AI_CHAT_ENABLED=true`. It needs
  `AI_ENABLED` and a provider; people who opted in then get the **Ask** tab. While it is off, `POST /api/ai/chat`
  answers 404 and nobody sees the tab. A question takes up to 7 model calls (at most 6 tool calls, then the answer),
  each counted in `ai.shared_daily_limit` (30 by default, so it runs out faster), each through the concurrency
  gate, the timeout and the AI activity list. **The AI activity rows of Ask keep no request, answer or message
  text** (only the step, the tool name and the outcome), whatever `AI_AUDIT_RETENTION_DAYS` says, and the
  conversation is not stored on the server. **Schema step 12**: the table `ai_consents` is rebuilt so a consent for
  the new purpose `chat` can be stored (every consent is kept; as always, back up before upgrading). Run
  `python scripts/ai_eval.py --chat` with your provider to see how well its model follows the one-JSON-step protocol.
  Small local models may not; see [docs/ai.md](docs/ai.md).
* **Let people trust Ask to save without asking** is a new switch, **off by default**: Server administration → Server
  settings → Optional AI → *Let people trust Ask to save without asking*, or `AI_ALLOW_TRUSTED_SAVES=true`. It needs Ask
  on. While it is off, every save the assistant asks for in Ask is a card the person presses Save on, whatever people
  chose before (their choice is kept and applies again if you turn it on). **Schema step 13**: a new table,
  `assistant_ask_keys`, remembers for 24 hours (as hashes) which chat request already saved, so a request sent twice
  saves once; nothing existing changes (as always, back up before upgrading).
* **Assistant access** is a new switch, **off by default**: Server administration → Server settings → Optional
  AI → *Assistant access (personal tokens for a chat assistant)*, or `ASSISTANT_ENABLED=true` (passed through by
  `deploy/compose.yaml`). While it is off nothing changes for anyone (members do not see the Settings card) and
  no token can be made or used; turning it off later stops every token at once without deleting any. Schema step
  10 adds the `api_tokens` table (SHA-256 hashes only, deleted with the account); the upgrade runs by itself.
  New routes: `GET`/`POST /api/me/tokens`, `DELETE /api/me/tokens/{id}`. A token is accepted only by the
  assistant's own endpoint, never by the rest of `/api`; a refused token counts as a failed sign-in for its
  address. `python -m app.admin reset-password --stdin` and `disable-user` revoke the account's tokens.
  [docs/assistant.md](docs/assistant.md) has the details. `POST /api/me/tokens` takes `can_log` (default false):
  true gives the token the scopes `assistant:read assistant:log`; an existing token stays read-only.
* **Import of a person's export, `POST /api/me/import`** (cookie session, CSRF header, password entered recently;
  `?dry_run=1` checks and counts and keeps nothing; `merge=1` and `replace_profile=1` are the two choices
  above). The file is untrusted input: every record kind is checked against the API's own limits (unknown fields,
  NaN, a wrong version, a bad date or a food id that points nowhere refuse the whole file, naming the record
  and its position), and ids are remapped (built-in foods are found by their FoodData Central id; a shared USDA
  or Open Food Facts food is linked when this server already has the row, and otherwise kept as the person's own
  copy, never written as a shared row from a file). It runs in one transaction, writes one `data.imported`
  activity row with counts only, and is limited to 20 requests per person per hour. Its body limit is its own,
  **`MAX_IMPORT_BYTES` (16 MiB)**, for this one path; every other route keeps `MAX_BODY_BYTES` (1 MiB). A year
  at eight entries a day is about 3.5 MB as the export writes it, and a 15 MB file needs about 90 MB of extra
  memory for a moment (the containers are limited to 512 MB). No schema change. The export (`export.json`) now
  also lists the built-in foods a person uses (`builtin_foods`) and carries the whole record of each shared
  food they linked, so that it can be imported elsewhere; version stays 1 and older files still import.
* **The assistant's MCP server, `POST /mcp`** (only while assistant access is on; otherwise `404`). MCP Streamable
  HTTP with JSON answers, stateless, protocol versions 2025-06-18 and 2025-03-26, four read-only tools
  (`safety_check`, `get_today`, `search_foods`, `check_meal`). It takes only an assistant token (never the sign-in
  cookie), refuses a foreign `Origin` (`403`) and `GET`/`DELETE` (`405`), and allows 60 requests a minute per
  token (`429`). `search_foods` asks USDA FoodData Central (the person's own key, or the shared key within its
  daily quota) when the app's own foods do not fill the results; nothing it finds is saved. Pass the
  `Authorization` header through your reverse proxy. Connecting Open WebUI
  and a Hermes Agent profile, the system prompt and the limits are in [docs/assistant.md](docs/assistant.md).
  A token with `assistant:log` also lists and may call `log_food` and `save_recipe` (not read-only; each save is
  one transaction and one activity-log row, and counts in the same 60 requests a minute); with any other token
  those two are not listed and calling one is an error result that saves nothing. `search_foods` results from
  USDA can be named by `fdc_id` in `check_meal` (read only), `log_food` and `save_recipe` (added to the person's
  list). No schema change. `ASSISTANT_ENABLED` is listed (commented out) in the Quadlet and Kubernetes examples.
* **A retried save is not saved twice; an admin can revoke a person's assistant tokens.** `log_food` and
  `save_recipe` take an optional `request_key`: a second call with the same key by the same token within 24 hours
  saves nothing and answers with what the first call saved (as it is in the app now). Schema step 11 adds
  `assistant_request_keys` (hashes only; rows older than 24 hours are deleted). Server administration → People →
  Manage gains **Revoke assistant tokens (n)**, shown while assistant access is on and the person has active tokens
  (`POST /api/admin/users/{id}/revoke-tokens`); it appears in that person's activity. See
  [docs/assistant.md](docs/assistant.md).
* The image is about 1 MB smaller: the handbook's search support for other languages
  (`/learn/assets/javascripts/lunr/`: lunr-languages, TinySegmenter, wordcut; 964 KB) is left out of the
  image and the GitHub Pages copy, as the source maps already were. The handbook searches in English only,
  so its search worker never loaded those files; `tests/test_deploy.py` keeps the two in step.
* `python scripts/build_preview.py --pages DIR` writes the demo as a small static site (the scripts and
  stylesheets as files, the app's Content-Security-Policy as a `<meta>` element, no inline script); the
  GitHub Pages workflow builds it into the handbook site's `demo/` and checks its links with the rest.
* `python -m app.admin backup --dir DIR --keep N` writes a timestamped copy
  (`kidney-YYYYMMDDTHHMMSSZ.db`, UTC) into DIR and keeps only the newest N of them, so a backup tool on
  the host (restic, borg, Duplicati) can copy a separate folder of finished files instead of the live
  database. Plain `backup FILE` and `backup -` are unchanged.
* Pulling the image without logging in needs the GHCR package to be public; a repository's visibility
  does not carry over to its packages. Release notes now say so.
* Each GitHub release's notes gain an **Image** section with the multi-arch index digest to pin
  (`:X.Y.Z@sha256:…`), added by a new `release notes (image digest)` job of the release workflow when
  the release exists by then (publishing the release in the GitHub UI creates the tag, so it does);
  otherwise the job prints the block to paste. The deployment guide and the Quadlet unit show the
  digest form first, for hosts managed from git with Renovate or Dependabot.
* **Kubernetes: the base in `deploy/k8s` is now cluster-neutral** and renders unchanged on any cluster;
  cluster-specific values moved to an example overlay, `deploy/k8s-overlays/example/` (kustomize
  patches: `PUBLIC_URL` and `TRUSTED_PROXIES`, the NetworkPolicy's ingress namespace, the HTTPRoute,
  an optional storage class and the image pin). **Upgrade note:** if you applied `deploy/k8s` directly
  after editing it, copy the example overlay, move your values into it and apply the overlay: the base
  alone now lets no traffic in and trusts only loopback. Own overlays under `deploy/k8s-overlays/` are
  ignored by git; a GitOps repository can use the base remotely (`//deploy/k8s?ref=v0.4.0`). CI renders
  and validates both.
* Docs: the optional AI is introduced in three questions (which model answers, what it may do, whose
  key pays and who can read the request), with a recommended starting setup for a home server with
  and without a GPU (`docs/ai.md`, and the handbook's AI page in plain words).
* Docs: Litestream (WAL streaming) works; the two commands that force a full checkpoint and a new
  generation are named (`docs/deployment.md`). A `TRUSTED_PROXIES` row for a proxy container on a
  shared rootless Podman network, and what trusting the whole subnet risks (`docs/security.md`). With
  more than one person signing in, `AUTH_MODE=proxy` behind an SSO provider with MFA is recommended
  until local accounts get a second factor.
* **The published image now runs Python 3.15.** Chainguard's free `python:latest` moved from 3.14 to 3.15,
  and the old 3.14 digests no longer get security updates, so `deploy/Containerfile` follows (builder and
  runtime digests; nothing to do when you pull the new image). Still wheels only, hash-locked, nothing built
  from source. `pydantic` 2.13.5 → 2.14.0 and `pydantic-core` 2.46.5 → 2.50.0 are the only pins that
  moved: 2.46.5 has no Python 3.15 wheel (2.48.0 and later do). No change to what the app does. The
  handbook build stage (a throw-away stage that only produces the static pages) stays on a Python 3.14
  digest for now because PyYAML has no 3.15 wheel yet, and `deploy/Containerfile.debian` stays on
  `python:3.14-slim-trixie` (new digest). CI now tests Python 3.12, 3.14 and 3.15; on 3.15 the two test
  files that read YAML skip, since PyYAML is left out of `requirements-dev.lock` there.

### For contributors

* **Learn my food preferences, part C** ([note 09](docs/dev/research/09-food-preferences.md) §4.7, §4.8; the optional AI and
  Ask). `PROMPT_VERSION` is `2026-10-21.1` (the owner's live `python scripts/ai_eval.py --chat` for it is still to do).
  `prompts.person_block` gains `likes`, `less_often` and `not_for_me` (`taste_names`: NFKC, no `Cc`/`Cf`, 60 characters, at most
  10, null when empty) from `context.explicit_preferences`, read by `routes._person` for meal ideas and Ask only; candidates
  carry `liked` next to `often` (`ai_bridge` now sets both from the person's Like and `HabitStats.days_14 >= OFTEN_MIN_DAYS`
  themselves, not from whether the card had room to show `you_like` or `you_eat_often`; `prompts.candidate_block` and
  `guard.often_ids` read the bit); `you_like` joins `schemas.REASON_CODES`, the `Code` literal and `guard.REASON_TEXT`, and
  `guard.true_reasons` / `check_claims` / `liked_ids` keep it only for a liked candidate; `guard.person_excluded` drops an idea
  with a Not for me food or a never-suggest group (also when the food came from a saved meal). Rule 9 of the meal prompt and
  the "Tastes" paragraph of Ask's rule 10. `set_food_preference` (`app/ai/chat_preference.py`: `{food_id | category, preference:
  like | less | not_for_me | clear}`, in `chat.SAVE_TOOLS`, counted in `MAX_SAVES`) is always a card in every trust mode:
  `chat_save.run_save` dispatches it before the mode, `save_now` refuses it, `propose` writes nothing, `foods.visible_categories`
  is shared with `GET /api/foods/categories`; it is **not** in `app/mcp/tools.py`, so `tools/list` never shows it and
  `tools/call` says "unknown tool" for every token scope. The page applies Remember through `api.setFoodPreference` /
  `clearFoodPreference` (`js/core.js`) or the whole `guidance` setting, and Undo restores the state read at that moment
  (`js/views/ask.js`, tested in Node by `tests/js/ask_taste_page.mjs`). Golden: ten `preferences-*` / `injection-preference-name`
  cases, `feature: "chat"` support in `tests/test_ai_golden.py` (`nothing_saved`, `pending`); `scripts/ai_eval.py` skips the
  `chat` golden cases, gains four `chat-taste-*` questions in `CHAT_SET` and reports `taste_first_violations`. New tests:
  `tests/test_ai_preferences.py`, `test_ai_guard_preferences.py`, `test_ai_chat_preference.py`, `test_ask_taste_ui.py`.
* **Learn my food preferences, part A** ([note 09](docs/dev/research/09-food-preferences.md); server and engine). Schema step
  17; `GuidancePreferences` gains `learn_from_log`, `like_categories`, `less_categories` and `hidden_usual_meals` (a model
  validator keeps a group in one list); the preference term `pref(f) = clamp(P_food + P_group + L, -2.5, +1.0)` in
  `score.py` (`PrefTerms`, `pref_terms`, `skip_stats`, `HabitStats.pref`, `Scorer.pref`, the clamped mean in `score_meal`),
  added after the hard filters and reported as the explain component `preference`; `neutral` and `learn_from_log` gate the
  habit history in `habit_stats`; `you_like` in `fits.reasons_for`; `fits.usual_meal_entries` (key, filters), `fits.learned`;
  the low-treatment floor in `swaps.hypo_options`; `context.load` reads `planned30` (and `eaten30`),
  `context.explicit_preferences` is the helper for the AI step. The browser twin (`engine/guidance/*.js`, `mock/guidance.js`,
  `mock/export.js`, `mock/import.js`) and the vectors (`guidance_vectors.json` +43 cases, `settings_vectors.json`,
  `import_vectors.json`) follow; `RULES_VERSION` is `2026-10-21.1`. `ai_bridge` keeps `you_like` out of the candidates'
  `reasons` and passes a `liked` bit. New tests: `tests/guidance/test_preferences.py`, `test_preferences_api.py`,
  `tests/test_migration_m017.py`, and additions to the import, isolation, export and parity tests.
* **Demo: keep the data in the browser** (`app/static/js/mock/persist.js`, `mock/export.js`, `mock/import.js`,
  `views/demo_local.js`, `css/demo-local.css`; [docs/demo.md](docs/demo.md), [ARCHITECTURE.md](ARCHITECTURE.md#keep-my-data-in-this-browser-demo-only)).
  The mode is reachable only where `window.KDL_PREVIEW` is set (the Pages build and the preview). `MockApi` takes `seed: false`
  (an empty account) and `KH.mock.onWrite` is called after each write that went through. `GET /api/me/export.json` and
  `POST /api/me/import` are demo-only routes; the import twin is checked against the real server by
  `tests/data/import_vectors.json` (generated by `tests/data/gen_import_vectors.py`, replayed by `node tests/js/run_vectors.mjs`,
  about 250 checks: every refusal in its words, the dry run, merge, replacing the profile, an older file, and what the account holds
  afterwards). Tests: `tests/test_demo_local_ui.py` (wording, no inline script or style, reachable only in the demo build),
  `tests/test_demo_local_storage.py` running `tests/js/demo_local_storage.mjs` against a fake IndexedDB
  (`tests/js/fake_idb.mjs`), `tests/test_import_vectors.py`; the browser walk is `python tools/e2e/demo_local.py`.
* Lab results from a patient-portal C-CDA file are browser-only (no route, setting, dependency, network request or schema step), with
  **one CSP change: `trusted-types kh-sw kh-xml`** (`app/security.py`). The browser's `DOMParser` is a Trusted Types sink, so
  `app/static/js/engine/ccda_labs.js` (`KH.ccdaLabs`) creates a second named policy, `kh-xml`, whose `createHTML` accepts only a string
  without a DOCTYPE or ENTITY; `tests/test_frontend_shell.py` now allows exactly two policy-creating files and one parser call, and
  `tests/test_security.py` pins the CSP. The reader reuses `KH.fhirLabs` (the LOINC table, `unitOf`, `dayOf`, and a new exported
  `collector()` for the counting, collapsing, 1,000-row cap and headline; the FHIR reader's behaviour and vectors are unchanged);
  `app/static/js/views/lab_ccda.js` (`KH.labCcda`) is the card and draws `KH.labFhir.review`, which now takes an id `prefix`. The XML parser
  is injected (`parseXml`): Node tests use the dev-only `tests/js/mini_xml.mjs`, real Chromium runs in `tools/e2e/regress.py`. Tests:
  `tests/data/ccda_labs_vectors.json` (hand-written C-CDA documents and expectations; `node tests/js/gen_ccda_labs_vectors.mjs`
  regenerates it and stops if the module disagrees) in `node tests/js/run_vectors.mjs`, `tests/test_ccda_labs.py` (the OIDs, the shared
  table, every row converts like `units.convert`, DTD refusal before parsing, no identity in an answer) and `tests/test_ccda_labs_ui.py` (with
  `tests/js/ccda_labs_page.mjs`: no inline script, no network call, only fixed element and attribute names read, a file over 5 MB never
  read, more than 20 files refused, new rows ticked, only ticked rows saved, text drawn as text, one policy created once).
* Offline edits and deletes (`js/offline.js`, `js/core.js`, `app/log.py`). One outbox item per entry (`edit` or `delete`,
  with the `version` and the entry as the person saw it), replayed with `If-Match`; a 412 whose entry equals the one the change
  was made on (the person's own queued "mark eaten" went first) is sent once more, any other is a conflict card; a 404 drops
  the change; editing or deleting an entry that waits on the device rewrites or removes the queued create. `KH.net` gained
  `intercept` and `onConflict`; `KH.request` takes `{ ifMatch, base }`; the demo API's `request`/`handle` take request headers
  and `js/mock/log.js` has `entryVersion`, `versionMatches` and the 412. Parity vectors: `tests/data/entry_version_vectors.json`
  (`python3 tests/data/gen_entry_version_vectors.py`, replayed by `node tests/js/run_vectors.mjs`). Checks:
  `tests/test_log_if_match.py`, `tests/test_offline_edits_ui.py`, `node tests/js/outbox_changes.mjs` (the queue logic in Node
  against the demo API), and `python tools/e2e/device.py --only changes` in Chromium. `tests/js/demo_loader.mjs` can load more
  scripts (`extra`) and take the page's `navigator`.
* Lab results from Apple Health clinical records are browser-only: no route, setting, dependency, network request or schema step.
  `app/static/js/engine/fhir_labs.js` (`KH.fhirLabs`: the LOINC table, `start()`/`add()`/`finish()`) reads FHIR `Observation`s and
  Bundles; `app/static/js/views/lab_fhir.js` (`KH.labFhir`) is the card and review table and saves through the shared
  `KH.views.labs.saveImported`. Every LOINC code was looked up in LOINC 2.82 and cites its loinc.org page in the code and in
  [docs/targets-and-labs.md](docs/targets-and-labs.md). Tests: `tests/data/fhir_labs_vectors.json` (hand-written resources and
  expectations; `node tests/js/gen_fhir_labs_vectors.mjs` regenerates it and stops if the module disagrees) in
  `node tests/js/run_vectors.mjs`, `tests/test_fhir_labs.py` (every code's test and unit exist in `app/units.py`, check digits, the docs
  list every code, every proposed row converts like `units.convert` and is accepted by `POST /api/labs/import`) and
  `tests/test_fhir_labs_ui.py` (with `tests/js/fhir_labs_page.mjs`: no inline script, no network call, a file over 1 MB never read, more
  than 2,000 files refused, new rows ticked, only ticked rows saved, text drawn as text).
* Privacy tier 3 (`local_then_cloud`): `routing.FALLBACK_ROUTE` / `FALLBACK_FEATURES` / `allowed_routes`; `Resolved.fallback`;
  `Prepared.cloud` (the same prepare function called with the cloud `ProviderConfig`) and `features.judge_rejected`;
  `routes.run_call` is built around `Attempt` (`failed_checks`, `usable`), `_clear_fallback` (consent, tool check, quota),
  `_fallback_view` and `dry_run_of`; `config.consent_request(fallback=...)` and `FALLBACK_RULE`; the type `AiStructuredRoute` in
  the registry with the JS twin and vectors (`tests/data/gen_settings_vectors.py` adds `local_then_cloud` as a bad value for
  `ai.route.chat` and `ai.route.labs`). Tests: `tests/test_ai_fallback.py`, `tests/js/routing_page.mjs` scenario 7 with
  `tests/test_ai_routing_ui.py`; the browser harness `tools/e2e/fallback.py`. `PROMPT_VERSION` is unchanged.
* The meal ideas and Ask prompts follow the profile (kidney-only profile, part 3). `app/ai/prompts.py`: `SYSTEM_PROMPT` and
  `CHAT_SYSTEM_PROMPT` are templates whose only profile-dependent part is `[[CONDITION]]`, rendered by `system_prompt(person)`
  and `chat_prompt(person)` from `condition_text(person)`, which words only whitelisted profile values. The low-treatment
  rules and the `hypo` purpose note are the same text for every profile (a test compares them across three profiles);
  `TASK_SYSTEM_PROMPT` (describe a meal, label, plate) is one fixed sentence with no profile data. `person_block` sends null
  for a stage or diabetes type not chosen yet; `targets_block(meal_carbs=False)` leaves the per-meal and per-snack carbohydrate
  goals out for diabetes "None". This made `PROMPT_VERSION` `2026-10-15.3` (lab report photos made it `.4`, food preferences `2026-10-21.1`): the owner runs the golden set
  with a live model for the current one (command in [docs/ai.md](docs/ai.md#for-contributors)). Tests: `tests/test_ai_prompts.py` (snapshots
  `tests/fixtures/ai/prompts_*.txt` for type 1 with CKD 4, kidney-only stage 3b and not chosen yet),
  `tests/test_ai_profile_prompts.py`, the golden cases `tests/ai_golden/kidney-only-*.json` (one per feature) and the
  `chat-kidney-only-*` questions of `scripts/ai_eval.py`. No code path of the safety rules changed.
* Privacy tiers, tier 1: `app/ai/routing.py` (roles, `resolve_feature`, the status and admin views, the once-only
  `initialise`), the network scope `local` in `app/ai/netpolicy.py` (`is_private_host`) with `ProviderConfig.local_only`,
  `GET`/`PUT /api/admin/ai-routing`, six `ai.route.*` registry keys (with their twin and vectors), `js/views/ai_routing.js`.
  Every feature resolves through `routes._resolve(request, conn, user, feature)`. The older AI tests set the routing to `any`
  with `tests/ai_support.py` `LEGACY_ROUTING`; the new ones are `tests/test_ai_routing.py`, `tests/test_ai_routing_ui.py` and
  `tests/js/routing_page.mjs`.
* Visit prep is front end only (no route, table, migration or server code): `js/views/visit.js` (the view `#visit`, no tab; Trends'
  period card opens it), `js/engine/visitprep.js` (`KH.visitPrep`, pure: the averages are picked from `GET /api/log/summary`, the lab
  rows and arrows from `GET /api/labs`, the question limits, the handbook checklist word for word), `css/visit.css` (screen and
  `@media print`), the `#view-visit` section of `index.html`, `visit` in `VIEWS`, and `KH.symptoms.flagEl` exported from
  `js/views/symptoms.js`. The questions live in the page's memory only. Tests: `tests/test_visit_prep_ui.py`,
  `tests/test_visit_prep_numbers.py` (with `tests/js/visitprep_runner.mjs`); `python tools/e2e/visitprep.py` drives it in Chromium
  and writes the A4 and Letter PDFs. No parity vectors: there is no server logic with a twin.
* The symptoms log is `app/symptoms.py` (`/api/symptoms`, the red-flag table `RED_FLAGS`, row shape), the `Symptom*` models in
  `app/models.py`, `app/migrations/m015_symptoms.py` (**schema step 15**: `symptoms`, no CHECK on the key), `symptoms` in the
  export (`app/account.py`, plus `symptoms.csv`) and the import (`app/data_import.py`, `ImportSymptom`), and in the browser
  `js/engine/symptoms.js` (`KH.symptomRules`), `js/mock/symptoms.js`, `js/views/symptoms.js` and `css/symptoms.css`.
  Parity: `tests/data/gen_symptoms_vectors.py` writes `tests/data/symptoms_vectors.json` from the server (a request script
  run on a fresh server and a fresh demo), `node tests/js/run_vectors.mjs` replays it (`tests/js/demo_loader.mjs` loads the
  whole demo), `tests/test_symptoms_vectors.py` fails when it is stale. Tests: `tests/test_symptoms.py` (routes,
  validation, the handbook page checked against the red-flag quotes, isolation, deletion, export and import),
  `tests/test_migration_m015.py`, `tests/test_symptoms_ui.py`; `python tools/e2e/symptoms.py` drives it in Chromium.
  `tests/test_isolation_v03.py` lists the table in its matrix. Export version stays 1 (`symptoms` is an optional list).
* Voice for Ask is `app/ai/stt.py` (configuration, clip checks, the multipart call, consent and limit helpers; pure),
  `app/ai/voice.py` (`POST /api/ai/transcribe`, the admin test), `send_json(content=...)` in `app/ai/transport.py`,
  `js/views/ask-voice.js` and `css/ask-voice.css` (attached to Ask by two hook lines in `ask.js`), the voice consent text and
  the Speech to text panel in `js/views/ai.js`, `app/migrations/m014_ai_consent_voice.py` (step 14, after step 13's
  `assistant_ask_keys`). Tests: `tests/test_ai_voice.py`,
  `tests/test_migration_m014.py`, `tests/test_ask_voice_ui.py` (a static test fails if any shipped file names the
  browser's speech recognition), `tests/test_deploy_stt.py`; `python tools/e2e/ask_voice.py` drives it in Chromium with a
  fake audio device and a fake transcription server. Plan: `docs/dev/plans/assistant-step2.md` (part B).
* The Ask chat is `app/ai/chat.py` (the step loop, the text policy, the dose and number checks, the "From the app"
  figures; pure but for the callbacks the route gives it), `ChatStep` in `app/ai/schemas.py`, the prompt in
  `app/ai/prompts.py`, `POST /api/ai/chat` in `app/ai/routes.py`, `js/views/ask.js`. It reuses `complete_json`, the
  gate, the quota, the consent flow and the step-1 tool functions (`app.mcp.tools.run`) instead of copying them, and
  `guard.MEDICINE_NAMES` is now shared by the names blocklist (its pattern is unchanged) and the dose check. Tests:
  `tests/test_ai_chat_checks.py`, `tests/test_ai_chat.py`, `tests/test_migration_m012.py`, `tests/test_ask_ui.py`;
  `scripts/ai_eval.py --chat` is the live check (manual, owner). Plan: `docs/dev/plans/assistant-step2.md`.
* Saving from the chat (part C) is `app/ai/chat_save.py` (trust, the confirm card, trusted saves), `run_save` and
  `SaveStep` in `app/ai/chat.py`, `trust` in the person's `ai` setting and `ai.allow_trusted_saves` in
  `app/settings_registry.py` (with the JS twin and vectors), `Asker` in `app/mcp/tools.py` (the saving tools' own code runs
  for the chat, audited as `via: "Ask"`), `token_id=None` in `app/mcp/request_keys.py` (table `assistant_ask_keys`),
  `ai.trust_changed` in `app/audit.py`, the choice and warning sheet in `js/views/ai.js` and the cards in `js/views/ask.js`
  (self-contained section). Tests: `tests/test_ai_chat_save.py`, `tests/test_migration_m013.py`, `tests/test_ask_ui.py`,
  `tools/e2e/ask.py`.
* `app.auth.api_tokens.AssistantUser` is the only dependency that reads `Authorization: Bearer`; a route on the
  assistant surface takes `user: AssistantUser` and gets `request.state.api_token` for its own limits.
  `current_user` stays cookie-only, and `tests/test_auth_coverage.py` walks every `/api` route with a valid
  token to keep it that way.
* `app/data_import.py` holds the import: strict pydantic models with `extra="forbid"`, `parse_export` and the
  `Importer`. The dry run does the real work inside the transaction and rolls it back, so its answer is exactly
  the real import's. `insert_entry` and `insert_template` take optional `created_at` / `updated_at`;
  `profile.apply_profile_changes` is the body of `PUT /api/profile` (no commit) and can replace the targets.
  `tests/test_data_import.py` is the matrix (round trip, dry run, all-or-nothing, extra fields, NaN, versions,
  secrets in a crafted file, another person's ids, duplicates); `test_isolation_v03.py` lists it for every table
  the import writes.
* `app/mcp/` is the MCP server (JSON-RPC by hand, no new dependency). Its tools call the app's own functions:
  `app.log.day_summary` (now also behind `GET /api/log`), `day_figures` for the projection, `food_warnings`,
  `guidance.hypo.prefilter`, `ai.features.red_flag`, and the new `app.foods.usda_search_records`. `/mcp` is the one
  exact path in `app.security.BEARER_PATHS` (no cookie CSRF checks, the Origin rule kept), and
  `tests/test_auth_coverage.py` holds it to being the only write route outside `/api`. `tests/test_mcp.py` covers
  the protocol, auth and every tool; `python tools/e2e/mcp_smoke.py` speaks the protocol to a real server.
* **Menu days to the app (note 08 §4.10).** `scripts/build_handbook.py` writes a plain link under each
  generated menu day, `#plan-menu?items=b173905x1,…` (`<meal letter><fdc_id>x<servings>`: built-in foods only, at most
  40, no personal data, no numbers the app would trust) and fails a day the link cannot carry. The MkDocs hook
  `handbook/tools/menu_links.py` points it at the app (`HANDBOOK_APP_LINK`), at the Pages demo or drops it.
  `js/engine/menu_link.js` reads it strictly (`tests/data/menu_link_vectors.json`, `node tests/js/run_vectors.mjs`) and
  `js/views/menuplan.js` shows the confirmation sheet; foods resolve through `GET /api/foods/builtin` (no new route, no
  schema change) and only **Add to plan** writes, through `POST /api/log/batch` with a `client_id` per food. Contract:
  [ARCHITECTURE.md](ARCHITECTURE.md#menu-days-in-the-app-add-this-day-to-my-plan-v04); tests `tests/test_menu_plan.py`;
  `python tools/e2e/menuplan.py` in Chromium. `handbook/tools/check_links.py` no longer reads a `#route?x=y` fragment as
  a page anchor.
* `requirements.txt` and `requirements-dev.txt`, kept through 0.3.0 so older instructions still worked,
  are gone. Install from the hash-locked files instead:
  `pip install --require-hashes --no-deps -r requirements-dev.lock` (or `requirements.lock` for the app
  alone).
* The constraints between lock files (dev on the runtime pins, the Zensical canary on the handbook
  build, Playwright on dev) moved from `-c ….lock` lines in the `*.in` files to the pip-compile command
  line in `scripts/lock.sh`; the locks themselves are unchanged. GitHub's Dependabot dependency graph
  reads every `requirements*.txt` and `*.in` file and failed on lines naming a `*.lock` file, which it
  never fetches. A test now keeps those files free of such lines.

### Security

No entry in this release fixes a vulnerability that was reported against 0.3.0 or any released version. The security-relevant
changes, collected from the entries above, are these; the model and the checks are in [docs/security.md](docs/security.md).

* **Two header changes.** `trusted-types kh-sw kh-xml` (a second named policy, created in one file, that passes only XML without
  a DOCTYPE or ENTITY declaration: the browser's XML parser is a Trusted Types sink) and `Permissions-Policy: microphone=(self)`
  (it was `microphone=()`; the camera was already allowed for the app's own origin). Everything else in the headers is unchanged.
* **A new credential, built to be small.** Assistant tokens are stored as SHA-256 hashes, shown once, expire (30 days, 90 days or 1
  year) and are revoked at once by changing or resetting the password, disabling or deleting the account, or an admin's
  **Revoke assistant tokens**. Only `POST /mcp` accepts one (never the rest of `/api`, never the sign-in cookie), it refuses a
  foreign `Origin`, it allows 60 requests a minute per token, and a refused token counts as a failed sign-in for its address.
  Saving needs a second scope that is off by default. `tests/test_auth_coverage.py` walks every `/api` route with a valid token.
* **The Ask chat is checked in code.** The app answers a low or an emergency itself, and checks every answer (text policy, dose
  check, number check, links removed); the activity rows keep no request or answer text; saving without asking needs an admin
  switch, a warning and gives Undo; a taste Ask offers to remember is always a card.
* **Untrusted files are validated, not trusted.** `POST /api/me/import` checks every record against the API's own limits and
  refuses the whole file on the first problem, needs a recent password, is limited to 20 requests an hour and has its own body limit
  (`MAX_IMPORT_BYTES`); passwords, sessions, tokens, keys and AI activity are never imported even if a file has them. Health files
  (the CSV, Apple Health and C-CDA imports) are read on the device and nothing is uploaded; the server has no XML parser.
* **Outbound calls keep one gate.** The speech-to-text server is called through the same SSRF-checked transport and private-host rules
  as AI providers, so there is no new outbound path; the *local* AI role is limited to private addresses, re-checked before each call;
  a lab report photo never reaches a cloud AI or a person's own provider; recordings are never written to disk or logged.
* **A supported base image.** The image moved to Python 3.15 because the 3.14 digests of Chainguard's free tier no longer get
  security updates.

### Known limitations

What is built and tested here but not yet verified outside it. The things marked *owner* need the maintainer's own hardware, keys or
accounts; the list of checks is in [docs/maintainers.md](docs/maintainers.md) and everything deferred is in
[docs/ROADMAP.md](docs/ROADMAP.md).

* **The handbook is still a draft, and the rules still await review.** Every handbook page shows "Draft: not yet reviewed by a
  clinician" until a named reviewer signs it off (the open questions are in `handbook/REVIEW.md`). The rules marked "Expert opinion"
  in the target suggestions, the meal guidance's per-meal caps and score weights, the potassium-additive rule, the default
  carbohydrate tolerance (10 g) and the 10 % ceiling of the "about" tolerance also wait for a renal dietitian or nephrologist. The
  red-flag words of the symptoms log are the handbook's own and are as unreviewed as it is. Keep `targets.lab_rules_enabled` off
  on a public demo server.
* **No AI model is recommended yet.** Every AI feature was tested against fake providers through the real network code, not against
  a live Ollama, OpenAI, OpenRouter or Hermes Agent. The live evaluations for the current `PROMPT_VERSION` (`2026-10-21.1`),
  `python scripts/ai_eval.py` and `python scripts/ai_eval.py --chat` with the model in use, have not been run (*owner*), so how well
  a model follows Ask's one-JSON-step protocol, keeps tastes out of first place or reads a real lab report (units and dates a
  vision model misreads) is unmeasured. `scripts/ai_eval.py` does not exercise the routes, so the local-then-cloud fallback was only
  tried with two fake providers. Hermes Agent's tool check follows its documented API and was not tried against a live agent.
* **Not yet tried on real devices.** Installing, the live camera, HEIC photos, the offline outbox, **offline edits and a conflict
  made from a second device**, the Ask microphone (iOS Safari, Android Chrome), VoiceOver and TalkBack were checked in Chromium (fake
  camera and microphone, emulated offline), not on an iPhone, an iPad or an Android phone (*owner*). The `kh-xml` Trusted Types
  policy is exercised only by Chromium here. The live camera still needs HTTPS.
* **Real health exports have not been read.** The Apple Health and patient-portal C-CDA importers were written against
  hand-made samples that follow the published formats; a real Health export from an iPhone and real files from MyChart and one more
  portal have not been tried (*owner*), so a code, unit or section a real file has may be skipped (the headline counts what was
  skipped). The "entries optional" results template (`…2.3`) rests on HL7's own example and a second source, because its R2.1
  definition page could not be fetched; a result a portal puts only on the organizer's `effectiveTime` is not read.
* **Speech to text is untested against a real server.** The local whisper overlay (`deploy/compose.stt-whisper.yaml`) ships with a
  placeholder image digest that the person deploying it must verify, and has not been run with a real container.
* **Lab reports: photos, not PDFs.** The photo or a screenshot works (on the local AI only); uploading the PDF itself is not built.
  Importing the export `.zip` directly is not built either: **Import from a file** takes the `export.json` inside it (the demo's
  export gives the JSON only).
* **Offline is for the food log.** New entries, and now edits and deletes of entries, work without a connection. Profile and target
  changes (on purpose: a care team's targets must not be overwritten by a stale copy), lab results, symptoms, food preferences,
  settings, barcode lookups, AI and new guidance answers need a connection; the Treating a low card still works, and handbook
  pages work offline only once opened on that device.
* **Raspberry Pi speed is estimated, not measured.** Guidance requests take tens of milliseconds on an x86 machine (food
  preferences added one indexed query per request) and the browser copy stays under its 200 ms budget with the CPU slowed down 4×, but
  `scripts/bench_guidance.py` has not been run on a real Raspberry Pi 4 or 5 (*owner*; lower `GUIDANCE_POOL_PER_ROLE` if a Pi 4 is
  too slow, [docs/guidance.md](docs/guidance.md#performance)).
* **Python 3.15 is in the image only.** `deploy/Containerfile.debian` (the fallback) and the throw-away handbook build stage stay on
  Python 3.14 until PyYAML publishes a cp315 wheel; on 3.15 CI skips the two test files that read YAML. The handbook is still built
  with MkDocs and Material; moving to Zensical waits for a Zensical release that passes the CI canary, before Material's security
  fixes end (November 2026 at the earliest).
* **The kidney-only profile is partly done.** The app and the AI prompts follow a profile with *Diabetes: None*, but the handbook's
  framing (reviewed content) and the app's one-line description in the page metadata and the web app manifest ("for a renal diet with
  type 1 diabetes") are the owner's wording to choose.
* **Signatures need a public repository.** Release signing, provenance and SBOM attestations, and CodeQL run only while the GitHub
  repository is public; `scripts/verify-image.sh` fails for an image released while it was private.
* English only; one SQLite file per server; no reminders or push notifications; no OIDC sign-in and no second factor yet
  ([docs/ROADMAP.md](docs/ROADMAP.md) lists what is planned).

## 0.3.0 — 2026-10-07

Version 0.3 turns the single-person food log into a household app that is safe to run on a home
server, installs on a phone and keeps logging without a connection. It adds personalised targets
from lab results, rule-based meal guidance, barcode lookups, optional AI helpers and a patient
handbook served by the app. Everything that sends data off your server is **off until an admin turns
it on**, and each person decides for themselves.

**Before you upgrade a v0.2 server, read [Upgrading from 0.2](#upgrading-from-02-read-this-first).**
An auto-updating v0.2 Quadlet host needs its unit file replaced *before* the update.

### Highlights

* **Accounts and sign-in.** Every person in the household has their own account, log, foods, saved
  meals, profile and keys; an admin cannot read anyone else's data. The first admin is created with a
  one-time setup code from the server log, everyone else joins by invite link. Sign-in can also come
  from a reverse proxy (Authelia, Authentik, `tailscale serve`) or be switched off for one trusted
  device ([docs/accounts.md](docs/accounts.md)).
* **Shared and personal keys, encrypted.** API keys (USDA FoodData Central, AI providers) are
  encrypted at rest under `SECRET_KEY` and never shown again ("Set · ends in 9xQz"). An admin can
  share a key with a daily limit per person, and each person can add their own; a failing personal
  key never falls back to the shared one.
* **Security hardening.** Strict Content Security Policy with Trusted Types, a Host allowlist,
  CSRF checks, trusted-proxy handling, sign-in throttling, request size limits, an append-only
  activity log, and an SSRF-checked transport for every outbound call
  ([docs/security.md](docs/security.md)).
* **Rootless, signed images with an SBOM.** The image runs as UID 10001 with no shell, no package
  manager and a read-only root filesystem, on a digest-pinned Chainguard base. Releases are scanned
  before any tag moves, signed with cosign and published with SLSA provenance and an SPDX SBOM; check
  them with `scripts/verify-image.sh` ([SECURITY.md](SECURITY.md#verifying-the-image-before-you-run-it)).
* **A home-screen app that logs offline.** Install it on an iPhone, Android phone or computer. Over
  HTTPS it opens without a connection; food you log offline waits on the device and is sent exactly
  once when the server is back ([docs/install-on-your-phone.md](docs/install-on-your-phone.md)).
* **Personalised targets and lab results with eGFR.** Suggested targets now use age, sex, activity,
  dialysis details, a transplant date and recent lab results; each number explains its rule and
  source. A Lab results view converts units, warns about a dangerously high potassium, and works out
  eGFR (CKD-EPI 2021) and the albuminuria category ([docs/targets-and-labs.md](docs/targets-and-labs.md)).
* **Rule-based meal guidance.** "What fits now" for the next meal, lower-potassium, -phosphorus and
  -sodium swaps with the same carbohydrate, "Plan the rest of my day", end-of-day and weekly
  insights, and a "Treating a low" card that is never filtered or warned against. No AI needed; it
  runs on a Raspberry Pi ([docs/guidance.md](docs/guidance.md)).
* **Optional AI ideas and label photos.** An admin can connect an OpenAI-compatible provider (a local
  Ollama, LM Studio, llama.cpp, vLLM or LiteLLM server; OpenAI, OpenRouter or Nous Portal; a Hermes
  Agent profile). Each person opts in, agrees per destination, and can see the exact request first.
  AI picks only among foods the rules already allowed, reads nutrition labels into a draft you check,
  and never gives doses ([docs/ai.md](docs/ai.md)).
* **Barcode lookup, with Open Food Facts optional.** Scan with the camera, a photo or typed digits;
  the code is read on the device and only the digits reach your server. Your own foods are always
  found; USDA branded foods need a USDA key; Open Food Facts is off by default and needs each
  person's consent ([docs/barcode-and-photos.md](docs/barcode-and-photos.md)).
* **The patient handbook at `/learn`.** A plain-language handbook about kidney disease with type 1
  diabetes (stages, eating, labs, lows, medicines, preparing for treatment, living well, using and
  hosting the app), built into the image and served without sign-in or internet. Food warnings,
  alerts and target notes link to the page that explains them. Every page is still a draft awaiting
  clinical review (see [Known limitations](#known-limitations)).

### Upgrading from 0.2 (read this first)

1. **Replace an auto-updating v0.2 Quadlet unit before the update.** v0.2's unit uses
   `Image=ghcr.io/ksullivan86/kidney-health:latest`, `AutoUpdate=registry`, `HealthOnFailure=kill`
   and a plain-string `HealthCmd=` that runs through `/bin/sh`. `:latest` moves to 0.3.0 when it is
   tagged (no hold: the owner decided on 2026-10-06 not to keep `:latest` on 0.2). The 0.3 image has
   no shell, so under the old unit the health check always fails, the container is killed and systemd
   restarts it, about every two minutes. **Before** `podman-auto-update` runs, copy the 0.3
   `deploy/quadlet/kidney-health.container` (and `kidney-health.volume`) over the old files, adjust
   them, `systemctl --user daemon-reload` and restart; or pin the running 0.2 image by digest and
   `systemctl --user disable --now podman-auto-update.timer` until you upgrade. A host already in the
   loop: stop the service, install the 0.3 unit, reload, start
   ([docs/deployment.md, "From v0.2 to v0.3"](docs/deployment.md#from-v02-to-v03)). The 0.2 compose
   file and Kubernetes manifests have health checks that need no shell, so they do not loop, but
   replace them with the 0.3 files as well (secrets as files, `PUBLIC_URL`, the port on `127.0.0.1`,
   the hardened runtime flags) before you move them to the new image.
2. **Back up `kidney.db` first.** The first start migrates the database in place (schema 2 → 7). Before
   it changes anything it also copies the database to `kidney.db.pre-v3.bak` (mode 0600), which is
   deleted automatically 30 days later (`python -m app.admin purge-pre-v3-backup` deletes it at once;
   Settings → Admin → About shows it while it exists). That copy is the rollback path: do not roll
   back to 0.2 after a second person has an account. All existing data becomes the first account's.
3. **Finish first-run setup.** The log prints a **one-time setup code** (valid 60 minutes):
   `journalctl --user -u kidney-health | grep 'FIRST-RUN SETUP'`. Open the app, enter the code and
   choose the admin's user name and a password of at least 15 characters. Alternatives:
   `ADMIN_USERNAME` + `ADMIN_PASSWORD_FILE`, or `python -m app.admin create-admin NAME` (password on
   stdin).
4. **`APP_PASSWORD` is deprecated; HTTP Basic sign-in is gone.** A set `APP_PASSWORD` is imported once
   as the password of the admin `admin` (or `ADMIN_USERNAME`); a password shorter than today's rules
   must be changed at the first sign-in. After that it is ignored and logged as deprecated: remove it.
5. **Give the app a `SECRET_KEY_FILE`.** It encrypts stored API keys. Without it the app generates
   `$DATA_DIR/secret.key` and warns, but a key on the same volume as the data protects little. Create
   one in your engine's secret store (`podman secret create kidney-secret-key -`, a compose secret
   file or a Kubernetes Secret; every shipped profile mounts it) and keep a copy with your backups:
   without it, stored keys cannot be read and must be entered again. Move `USDA_API_KEY` into a file
   as well (`USDA_API_KEY_FILE`).
6. **Image tags changed.** Pushes to `main` now publish `:edge` and `:sha-<short>` (in 0.2, `main`
   published `:latest`). Version tags publish `:0.3.0`, `:0.3` and `:latest`. Track **`:0.3`** (the
   shipped unit does) or a digest you verified, not `:latest` or `:edge`.
7. **Set `PUBLIC_URL` when people use a host name** (e.g. `https://food.home.example.net`); unknown host
   names now get `400 Unknown host`. Reach the app through your HTTPS proxy (the port is published on
   `127.0.0.1` only) and list that proxy in `TRUSTED_PROXIES`; `--forwarded-allow-ips=*` is gone and
   uvicorn runs with `--no-proxy-headers` ([docs/security.md §4](docs/security.md#4-proxy-trust-trusted_proxies-per-topology)).
8. **Scripts that call the API** must sign in, and every POST, PUT, PATCH and DELETE must send
   `X-Requested-With: kidney-health` with a same-origin `Origin`. `/docs` and `/openapi.json` are off
   unless `ENABLE_API_DOCS=true`.
9. **CSV export** gains columns at the end: `purpose` (an entry that treated a low), `source` and
   `source_license`. Spreadsheet cells that start like a formula are escaped with a leading `'`.
10. **Running an `:edge` build from before this release?** Its schema 3 database is upgraded to 7 with no
    automatic copy: back it up first with the running container, for example
    `podman exec kidney-health python -m app.admin backup /data/before-0.3.0.db`.

**New optional settings** (all off or at a safe default; the full list is in
[docs/deployment.md](docs/deployment.md#configuration) and `app/config.py`; settings not set in the
environment can be changed in Settings → Admin → Server settings):

| Area | Settings |
|---|---|
| Accounts | `AUTH_MODE`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_FILE`, `REGISTRATION_MODE`, `INSTANCE_NAME`, `PASSWORD_MIN_LENGTH`, `PASSWORD_BREACH_CHECK`, `SESSION_IDLE_DAYS`, `SESSION_MAX_DAYS`, `REAUTH_MINUTES`, `LOGIN_IP_MAX_FAILURES`, `ALLOW_INSECURE_HTTP`, `AUDIT_RETENTION_DAYS`; proxy sign-in: `TRUSTED_PROXY_USER_HEADER`, `TRUSTED_PROXY_SECRET_FILE`, `TRUSTED_PROXY_ADMIN_GROUP`, `PROXY_LOGOUT_URL` |
| Network and limits | `PUBLIC_URL`, `ALLOWED_HOSTS`, `TRUSTED_PROXIES`, `MAX_BODY_BYTES`, `MAX_IMAGE_BYTES`, `HSTS_MAX_AGE`, `ENABLE_API_DOCS`, `PWA_ENABLED` |
| Keys | `SECRET_KEY_FILE`, `USDA_API_KEY_FILE`, `USDA_SHARED_DAILY_LIMIT` |
| Barcodes | `OFF_ENABLED` (off), `OFF_CONTACT`, `OFF_RATE_PER_MINUTE`, `OFF_BASE_URL` (env only), `BARCODE_NEGATIVE_TTL_HOURS`, `USDA_BRANDED_BARCODE` |
| Meal guidance | `GUIDANCE_ENABLED` (on), `GUIDANCE_POOL_PER_ROLE`, `GUIDANCE_BEAM_WIDTH` |
| AI | `AI_ENABLED` (off) and the other `AI_*` switches; the provider (`AI_PROVIDER`, `AI_BASE_URL`, `AI_API_KEY_FILE`, `AI_MODEL`, `AI_VISION_MODEL`, …) and its network policy (`AI_PRIVATE_HOSTS`, `AI_DENY_CIDRS`, `AI_HTTP_PROXY`) are env only ([docs/ai.md](docs/ai.md#switches)) |
| Handbook | `HANDBOOK_DIR` (`/app/learn` in the image), `HANDBOOK_PUBLIC_URL` |

### What's new in detail

**Accounts and privacy**

* Local accounts (`AUTH_MODE=local`, the default): first admin from the setup code, invites by link,
  admin-created accounts with a one-time setup link, reset links, registration modes
  (invite / closed / open). Sign-in proxy mode (`AUTH_MODE=proxy`) needs a shared secret
  (`TRUSTED_PROXY_SECRET_FILE`) and can map an admin group; `AUTH_MODE=none` (one trusted device)
  shows a red banner.
* Passwords of 15–128 characters, checked against the 10,000 most common passwords and the account's
  names (NIST SP 800-63B), hashed with Argon2id (scrypt fallback). Throttling per account and per
  address (IPv6 per /64), instance-wide limits, a lock after 100 failures, re-entering the password
  for sensitive changes, forced password change.
* Opaque server-side sessions (`__Host-kh_session` over HTTPS; 30 days absolute, 14 idle), a list of
  signed-in devices with sign-out per device or everywhere; sign-out sends `Clear-Site-Data`.
* Every query is scoped to the signed-in person; someone else's data answers 404. Builtin foods are
  shared, custom foods are private, USDA and Open Food Facts rows are shared but visible only to
  whoever imported or scanned them. `GET /healthz` counts builtin foods only.
* **Export and deletion:** `Settings → Account` downloads everything you entered as a zip
  (`export.json`, `log.csv`, `foods.csv`, `meals.csv`, `labs.csv`, a README; also lab results, AI
  activity and "Not for me" foods; never passwords, sessions or keys). Deleting your account deletes
  all of it.
* An append-only activity log (sign-ins, invites, settings and key changes; ids only, never health
  data or secrets) for each person and for the admin.
* Admin CLI `python -m app.admin`: `create-admin`, `reset-password`, `list-users`, `setup-code`,
  `revoke-sessions`, `purge-pre-v3-backup`, `vacuum`, `backup`, `check`, `restore-check`,
  `rotate-secret-key`, `reencrypt`, `settings`, `remap-barcodes`, `purge-barcode-cache`.

**Settings and keys**

* One settings registry with a clear order (server environment → admin → person → default). Every
  setting in the UI says where its value comes from, and values set in the environment are locked.
* Keys are write-only: encrypted with Fernet under keys derived from `SECRET_KEY`, shown only as
  "ends in 9xQz" (for keys of 20 characters or more), never returned, logged or audited. A missing,
  unusable or exhausted key answers `503` with a reason the UI explains. `python -m app.admin
  rotate-secret-key` and `reencrypt` change the key without losing stored secrets.

**Security layer**

* Strict Content Security Policy with Trusted Types and no inline script or style, `X-Frame-Options:
  DENY`, `no-referrer`, COOP/CORP, `nosniff`, HSTS and `upgrade-insecure-requests` over HTTPS only,
  `Cache-Control: no-store` on the API. The handbook at `/learn` has its own policy that allows the
  theme's inline scripts by hash only.
* Host allowlist against DNS rebinding; `X-Forwarded-*` and identity headers only from
  `TRUSTED_PROXIES`; CSRF checks (`Sec-Fetch-Site`, `Origin`, required `X-Requested-With`); request
  body limits; validation errors never echo the submitted value; secrets are redacted from logs.
* Plain-HTTP sign-in from other machines is allowed only while a single account exists.
* Every outbound request (USDA, Open Food Facts, AI providers) goes through a transport that resolves
  the host on each request and refuses cloud-metadata, link-local, reserved and (unless the operator
  allowed it) private addresses, never follows redirects and caps the answer's size.

**Installable app and offline logging**

* Web app manifest, icons and a service worker that keeps the app shell for offline start over HTTPS
  (never `/api`), an "Update ready" prompt, and the `PWA_ENABLED=false` kill switch.
* **Offline outbox:** entries, quick adds and "mark all eaten" made without a connection are kept on
  the device (IndexedDB, per person), shown as "waiting to sync", and sent in order when the server is
  reachable; each carries a `client_id`, so a lost answer never creates a second row. Today, the last
  two weeks and the next week open from the device's saved copy; food search uses the foods the
  device has seen. A header badge shows what is waiting; Settings → This device lists it with Retry and
  Discard; signing out with entries waiting asks first.

**Personalised targets and lab results**

* Profile → About you: birth month, the sex used in medical formulas, activity, transplant date,
  frailty, weight 6 months ago, pregnancy, a history of high potassium, urine output and peritoneal
  dialysis details. All optional; only the birth month is asked, not the date.
* Suggestions combine the 2023 Dietary Reference Intakes with KDIGO, KDOQI and ADA ranges; each
  target has "Why this number?" (rule, source, grade, an "Expert opinion" badge for the project's own
  choices) and nothing is saved until you press Save profile. Protein for people with diabetes at
  stages 3a–5 before dialysis no longer goes below 0.8 g/kg (KDIGO 2022 and 2024, ADA 2026). The app
  does not suggest targets in pregnancy, under 18 or in the first 12 weeks after a transplant.
* **Lab results** (`#labs`, from Profile): potassium, phosphate, albumin, bicarbonate, urine
  albumin-to-creatinine ratio, creatinine, cystatin C, a lab-reported eGFR and HbA1c, in US or SI
  units with the conversion shown before saving and implausible values refused. Fresh results adjust
  the potassium and phosphorus suggestions (`targets.lab_rules_enabled`). Potassium of 6.0 mmol/L or
  more shows an urgent banner (6.5 or more: emergency) even with the lab rules off.
* **Kidney function card:** eGFR from creatinine with or without cystatin C (CKD-EPI 2021; cystatin C
  alone: CKD-EPI 2012) or the lab's value,
  the G and A categories, and whether they match the saved stage. It never changes the stage itself.
* Today shows goals (fiber "at least X") and ranges ("about X").

**Meal guidance**

* **What fits now** (Add view, and "What fits" under each meal on Today): the room left for the meal,
  foods by group with a portion and a reason, saved and usual meals that fit, and tips. "Not for me"
  hides a food from suggestions (Settings → Meal guidance lists them).
* **Swap ideas** under a potassium, phosphorus or sodium warning keep the carbohydrate the same, or
  offer a smaller portion ("the carbs change, so count the new amount").
* **Treating a low:** entries can be marked "Used to treat a low" (pre-ticked for low-treatment foods);
  such entries count toward potassium, phosphorus, sodium and fluid but never toward a meal's
  carbohydrate. The card and your low treatments at your dose are available from Today, even with
  guidance switched off and offline. Low treatments are never warned against, limited or sent to AI.
* **Plan the rest of my day** (Today, or Plan → "Plan a day…"): one option per open meal, "Show
  another", and "Use this plan" adds them as planned entries.
* **Insights** at the end of a day (Today) and for 7, 14 or 30 days (Trends), in plain words with
  numbers. Guidance computes only; nothing is written without a tap.
* Guidance never suggests alcoholic drinks: with insulin, alcohol can cause a low hours later (ADA
  Standards of Care 2026, §5). Builtin beers, wines and spirits carry a new `alcohol` flag, Open Food Facts
  and USDA alcoholic products get it on import, and anyone can set it on a custom food; it changes no
  warning, and a saved meal keeps its drink.
* Settings → Meal guidance: carbohydrate tolerance, low-treatment amount, categories to leave out, and
  switches for the plan builder, insights and AI ideas. Admins can switch guidance off for the server.

**Optional AI and photos** (off unless an admin turns it on)

* Presets for OpenAI, OpenRouter, Nous Portal, Ollama, LM Studio, llama.cpp, vLLM, LiteLLM, Hermes
  Agent (only a dedicated tool-free profile; the app checks) and any OpenAI-compatible server. The
  server-defined provider comes from the environment; admins can add shared providers, and people
  their own with their own key when allowed.
* Features: AI meal ideas and re-ordering inside "What fits now", AI picks among rule swaps and plans,
  "Describe a meal" (typed text split into searches of your food list), "Read a label" (a photo of a
  nutrition label becomes a draft custom food that you check and save) and "Plate photo" (names the
  foods on a plate; off by default).
* Guardrails: no free text from the model reaches you (fixed themes and reason codes, sentences from
  the app's own templates, claims checked against recomputed numbers); food ids only from the rule
  candidates; text that may describe a low gets the "Treating a low" card and red-flag symptoms a "Get
  help now" card **instead of** an AI call; no doses, no medicine advice, no AI nutrient estimates.
* Consent per person, provider, destination host and purpose (meal data and photos separately);
  "What will be sent?" shows the exact request; an AI activity list with "Delete my AI history"
  (bodies kept 30 days by default; admins see counts only); a shared daily limit per person.
* Photos are redrawn on the device (no location data) and checked and stripped of all metadata again on
  the server; they are never stored or logged.

**Barcodes and packaged foods**

* Add → **Scan**: live camera (needs HTTPS), a photo of a barcode, or typed digits (or a scanner that
  types). Decoding happens on the device with the browser's `BarcodeDetector` or the vendored ZXing
  WebAssembly reader, pinned by SHA-256 in `app/static/vendor/README.md`.
* Lookups: your own custom foods with that barcode first, then Open Food Facts (off by default; the
  admin turns it on, each person consents in Settings → Food data), then USDA FoodData Central branded
  foods (with a usable USDA key). Results are cached for the server, never with who scanned them.
* The food shows where its data came from (attribution and licence, the barcode, quality notes such as
  "potassium not listed", the additives found, the ingredient list). A missing potassium or phosphorus
  value reads "not listed", never 0.
* Ingredient lists are scanned for phosphate and potassium additives. A food with a potassium additive
  and no potassium value gets a **medium** warning ("contains a potassium additive; potassium not
  listed"). Quick add takes a barcode, an ingredient list and a label photo to read from.
* Not found: "Enter from the label" opens Quick add with the barcode, plus a link to add the product to
  Open Food Facts.

**The patient handbook at `/learn`**

* The image builds the handbook in a throw-away stage from the hash-locked
  `handbook/requirements.lock`; the app serves it at `/learn/` with no sign-in and no internet. A
  **Learn** entry (book icon) sits in the header and in Settings → About & privacy; warnings, alerts
  and target notes link to the page that explains them.
* Sections: Start here, Get help now, kidney disease and its stages, eating well (potassium,
  phosphorus, sodium, protein, fluid, carb counting, labels, menus and recipes), lab results, type 1
  diabetes with CKD (treating a low, sick days, insulin and dialysis), medicines, preparing for
  treatment, living well, using the app, and self-hosting. Fact-checked against primary sources
  (`handbook/REVIEW.md`); text under CC BY-NC-SA 4.0.
* `docs/diet-guide.md` moved into the handbook's "Eating well" pages. An opt-in workflow publishes a
  public copy to GitHub Pages (repository variable `HANDBOOK_PAGES`).

**Interface**

* Sign-in, first-run setup (with the Open Food Facts opt-in), invite, reset and new-password screens;
  a Settings view (account, preferences, food data, meal guidance, AI ideas, this device, admin, about
  & privacy) reached from the header gear. The theme and install panel moved from Profile to Settings.
* The frontend is split into plain scripts under one `window.KH` namespace with per-view stylesheets;
  no bundler, nothing loaded from a CDN. Every new control has a label, errors appear under the field
  at fault, and tap targets are at least 44 px.

**Deployment and supply chain**

* Image on Chainguard Python pinned by digest, with a Debian-based fallback
  (`deploy/Containerfile.debian`); amd64 and arm64.
* Rootless profiles with the same hardening: Quadlet unit and volume, compose (plus Caddy HTTPS and
  local Ollama overlays), a rootless Docker script, and Kubernetes manifests for Pod Security
  "restricted" with NetworkPolicy and an HTTPRoute; secrets as files everywhere.
* CI: pytest on Python 3.12 and 3.14, JS parity vectors, actionlint, hadolint, kubeconform,
  shellcheck, zizmor, CodeQL (public repositories), dependency review, an image smoke test, a Grype
  gate, and the handbook build with a browser check of `/learn`. Weekly jobs scan the published image,
  refresh the hash-locked dependencies, check the vendored barcode decoder and Open Food Facts'
  answers, and check the handbook's external links.
* Releases are built by digest, scanned, then signed and attested (SBOM, provenance) before any tag
  moves. Every action is pinned to a commit SHA; Python dependencies are hash-locked
  (`requirements*.lock`).
* Moved from `httpx` to `httpx2`; new runtime dependency `cryptography`. Schema changes are
  append-only steps in `app/migrations/` (steps 3–7 are new).
* Docs: [deployment](docs/deployment.md), [security](docs/security.md), [HTTPS](docs/https.md),
  [accounts](docs/accounts.md), [privacy](docs/privacy.md), [AI](docs/ai.md),
  [barcodes and photos](docs/barcode-and-photos.md), [meal guidance](docs/guidance.md),
  [targets and labs](docs/targets-and-labs.md), [network allowlist](docs/network-allowlist.md);
  every document is listed in [docs/README.md](docs/README.md).

**For contributors**

* [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [AGENTS.md](AGENTS.md),
  [docs/maintainers.md](docs/maintainers.md) (release process and repository settings),
  [docs/ROADMAP.md](docs/ROADMAP.md), issue and pull request templates.
* The demo (preview) mode runs as a signed-in demo admin; its copies of server logic are checked
  against the server by shared vector files (`node tests/js/run_vectors.mjs`) and by browser
  harnesses in `tools/e2e/` (`parity.py`, `sandbox.py`, `regress.py`, `learn.py`, `device.py`,
  `guidance_perf.py`).

### Security fixes from review

Found by the security reviews of the 0.3 design notes (`docs/dev/research/*`, "Security review"
sections) and of the pre-release code, including CodeQL. None of them affected a released version;
the code-review fixes affected only `:edge` builds.

* Removing an admin contains them: demoting, disabling or deleting an admin deletes every unused
  invite and reset/setup link they created; a password change or disabling voids the account's open
  reset links; Admin → People lists open links with who made them and a Revoke button.
* Sign-in floods: every refused sign-in counts toward the per-address block, one address may try 30
  sign-ins a minute, the instance-wide budget is taken only right before the hash, and waits no longer
  hold worker threads, so one client cannot lock everybody out or stall the app. IPv6 clients count
  per /64.
* Two admins removing each other at once can no longer leave the server without an admin; a reset
  link cannot be redeemed twice by racing requests.
* `AUTH_MODE=none`: deleting "your account" is refused (it would have removed user 1); a missing user 1
  is recreated at start-up and reported by `app.admin check`.
* The service worker ignores messages that do not come from the app's own origin; the USDA hourly
  guard is keyed by whose key it is, so no key material is handled outside the request.
* The optional breached-password check (`PASSWORD_BREACH_CHECK`) now goes through the same SSRF-checked
  transport as every other outbound call (no redirects, no proxy variables), and a test fails if any
  outbound client in the app is created without one.
* Safety review: meal guidance and AI ideas no longer offer alcoholic drinks (the new `alcohol` flag,
  above); the "no targets yet" message points to Profile, where targets are set.
* Barcodes: a shared product or cached answer is given only to someone who could fetch it now or
  already has it (no "someone scanned this" oracle); another person's custom food is never matched;
  product links are built from a constant, never copied from a provider's answer; provider text is
  cleaned of invisible and control characters before it is stored; ingredient lists never enter an AI
  prompt, and product names enter only as escaped data.
* AI: the model's own words are never shown (fixed codes and server templates instead), keys are never
  part of a person's settings object, the AI switches are environment-only with `AUTH_MODE=none`, and
  photos are rewritten without metadata and with size and dimension limits before they leave.
* Backups are written in rollback-journal mode and `restore-check` opens read-only files as immutable,
  so the documented restore works on a read-only mount.
* Deployment: rootless Docker with a same-host HTTPS proxy must trust the gateway address;
  podman-compose 1.5.0 or later; cosign 3 or later to verify images; Cilium Gateway needs an
  `ingress`-entity policy; Dependabot cannot update the `*.lock` files, so a weekly workflow refreshes
  them with a 7-day cooldown.

### Fixes from the release review

Found by the v0.3.0 review of the pre-release build; none affected a released version.

**Numbers and safety**

* **Values a food does not list are never shown as 0.** Today, Plan, Trends, the 7-day strip and the
  entry sheet say "≥ 55 mg · + 2 not listed" and "Not complete" when a logged food (often a scanned
  product) does not list potassium or phosphorus; meal ideas say "at most" and why. The server counts
  them per day, meal, range and period. Insights no longer call a day or period "all good" for a
  nutrient some foods do not list (a period insight says so instead), and compare two periods only
  when both have the values.
* **Guidance never suggests raw eggs.** The builtin "Egg white, raw" is now "Egg white" with a cooking
  note, and "Egg, whole, raw" is a recipe ingredient that guidance never offers on its own
  (`data/foods.json` 2026-10-07.2).
* AI ideas, saved meals and usual meals are scaled down to what is left of the day, so they never tip
  potassium, sodium or fluid over the day's limit.
* The "better low treatment" insight says the portion it means ("5 × 1 tablet, 20 g carbs").
* The low-glucose pre-filter (which answers with the "Treating a low" card instead of AI) catches more
  phrasings: past tenses and CGM wording ("sugar dropped", "cgm says 3,4"), bare readings ("I'm at
  58", "down to 61") and glucose units; kitchen amounts such as "sugar 2 tsp" are not readings.
* Target notes: the calorie note always states the calorie target it explains; the potassium note no
  longer says "relaxed one step" when nothing was relaxed; the low-BMI note names its age-70 cut-off.
  Lab dates in notes, alerts and the kidney-function card read "Oct 7, 2026", like the history.

**Targets and guidance in the app**

* **Guidance says which targets it used** ("Using the targets in your profile, saved …", with a link to
  Profile) in What fits now and the plan.
* **Snack carbohydrate goal:** Profile → *Carbohydrate per snack* (from your diabetes team); Today, its
  alerts and meal ideas use it for the snack.
* "About" targets (the same minimum and maximum, such as protein "about 56 g") read *Near target* /
  *Above target*, never "limit".
* The red very-high-potassium banner follows the admin's lab freshness setting, like the suggestion.
* The fiber target's note, Lab results and an Open Food Facts quality note say "fiber", like the rest of
  the app (they said "fibre").
* An impossible transplant date (such as 2026-02-30) is refused in the app's own words on every Python
  version (Python 3.14, the image's, words its date errors differently), and the demo says the same.

**Barcodes and packaged foods**

* With Open Food Facts switched on but your agreement not given yet, a product only Open Food Facts
  knows now opens the agreement panel instead of answering "not found"; "not found" names only the
  databases that answered so.
* Products with values only "as prepared" are logged in servings (no grams field, and the reason); a
  label given per serving without the serving's weight asks you to enter the food from the label
  instead of storing the values as per 100 g.
* Salt substitutes (potassium chloride) keep their real potassium value and warn high: the plausibility
  limits are now 60 g potassium and 32 g phosphorus per 100 g. Drinks labelled per 100 mL count as
  fluid. The bare word "phosphorus" in an ingredient list is no longer read as a phosphate additive.
* Scanning starts the camera when Scan opens (HTTPS only; switch it off in Settings → Food data).
* `GET /api/foods/builtin` with an ETag: a device refreshes its offline food list only when it changed.

**AI and photos**

* Photo uploads are refused (AI off, too large, no consent, no free slot) before the photo is read, and
  an upload slower than 60 seconds stops with `408 upload_timeout`: many uploads at once no longer
  hold hundreds of megabytes.
* The AI guard keeps a "low in potassium / phosphorus / sodium" reason only when every portion is low
  by the app's own per-portion threshold, and never shows a wider list of words (shot, pen, skip or
  delay, pills and medicines, binder brands, "extra", "more" or "double" as advice).
* A label photo marks the serving as read from the photo, or as estimated when it falls back to 100 g.
* The AI activity list captions the provider's raw answer as unchecked and hides words the app never
  shows; AI order, Ask AI to pick and Let AI choose each have *What will be sent?* and say which picks
  the rules left out; the same question within 10 minutes is answered again without a new call or a
  daily call spent.
* AI activity bodies are cleared on schedule by the app's daily housekeeping, also while AI is off or
  unused; AI servers on internationalised domain names are checked, resolved and pinned by their ASCII
  form.

**Installable app, settings and admin**

* Every API answer carries `X-KDL-Version`: a page still running an older cached app shell offers
  *Update ready · Reload* after its first request.
* iPhone and iPad show the Home Screen steps once, after the third visit.
* Settings → This device no longer draws twice on a first visit, says once whether the app is
  installed and works offline, and no longer mentions reminders (they come with Web Push in v0.4);
  the AI switches have their own group in Admin → Server settings and refresh the AI panel at once;
  the *Server name* help says where the name is shown; the demo runs with lab rules off (note 05).
* The first-run setup line never prints an `https://` address the server cannot know (it uses
  `PUBLIC_URL` when set).
* Admin CLI: `python -m app.admin export-user` (the same zip as the web export) and `disable-user`.

**Handbook and documentation**

* Link and header colours meet WCAG AA contrast in the light scheme; Learn links are at least 24 px tall
  (44 px on touch screens); the dead DG47 citation is replaced (American Kidney Fund Kidney Kitchen,
  Satellite Healthcare); the mmol/L phosphate table gives the edges the app uses.
* The research notes in `docs/research/` carry a "superseded in part by design note 05" banner, with
  the protein rows (0.8 g/kg with diabetes), the published KDOQI numbering and the weight basis
  corrected.

### Known limitations

* **The handbook is a draft.** Every page shows "Draft: not yet reviewed by a clinician" until a named
  reviewer signs it off; the open questions for clinicians are listed in `handbook/REVIEW.md`. The
  rules marked "Expert opinion" in the target suggestions, the meal guidance's per-meal caps and score
  weights, and the potassium-additive rule (medium rather than high) are also awaiting review by a
  renal dietitian or nephrologist. Keep `targets.lab_rules_enabled` off on a public demo server until
  then.
* **No AI model is recommended yet.** The AI features were tested against fake providers through the
  real network code, not against live Ollama, OpenAI, OpenRouter or Hermes servers; the reference
  evaluations (`scripts/ai_eval.py`) still have to be run. Hermes Agent's tool check follows its
  documented API and was not tried against a live agent.
* **Not yet tried on real phones.** Installing, the live camera, photo decoding, HEIC photos and the
  offline outbox were checked in Chromium (fake camera, emulated offline), not on an iPhone or Android
  device. The live camera needs HTTPS; over plain HTTP use a photo of the barcode or type it.
* **A meal alert has no tolerance yet.** A planned meal the plan calls "close to your goal" (within your
  carbohydrate tolerance) can still show "Projected over" on Today by a fraction of a gram, and an "about"
  target reads *Above target* just over its number: no cited guideline gives a tolerance, so it waits for
  the clinical review (`handbook/REVIEW.md`, "Food targets").
* **Offline is for new entries only.** Edits, deletions, profile and settings changes, barcode
  lookups, AI and new guidance answers need a connection (the "Treating a low" card still works);
  handbook pages at `/learn` are not kept for offline use.
* **Raspberry Pi speed is estimated, not measured.** Guidance requests take 26–42 ms (p95) on an x86
  cloud machine and the browser copy stays under its 200 ms budget with the CPU slowed down 4×, but
  `scripts/bench_guidance.py` has not been run on a real Raspberry Pi 4 or 5. If a Pi 4 is too slow,
  lower `GUIDANCE_POOL_PER_ROLE` ([docs/guidance.md](docs/guidance.md#performance)).
* **Signatures need a public repository.** Release signing, provenance and SBOM attestations, and CodeQL
  run only while the GitHub repository is public; `scripts/verify-image.sh` fails for an image
  released while it was private.
* English only; one SQLite file per server; no reminders or push notifications; no OIDC or passkeys
  yet ([docs/ROADMAP.md](docs/ROADMAP.md) lists what is planned).

## 0.2.0 — 2026-10-05

First release.

* Food log with a 395-food builtin database from USDA SR Legacy, custom foods and quick add from a
  label, per-serving warnings and kidney ratings, daily targets and status bars, suggested targets
  by CKD stage and dialysis mode, USDA lookup, CSV export, an optional HTTP Basic password, one
  container with one SQLite file. (Schema steps 1 and 2 are the "v0.1" and "v0.2" layouts of the
  development history; a v0.1 database still upgrades in place.)
* Meal planning: planned entries, projected totals and alerts, "Eaten" and "Mark all eaten", a
  7-day Plan grid, copy day; saved meals (templates) with apply and scaling; a shopping list.
* Weekly / period summaries and interdialytic totals for hemodialysis days; dialysis days and
  week start in the profile.
* After the release: a self-contained preview build of the UI with a demo API that matches the
  server (`scripts/build_preview.py`).
