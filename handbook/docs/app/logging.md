---
title: Logging food
description: "Search for a food or scan its barcode, log it by servings or grams, type in a label with New food, import from USDA, keep your own foods, and log while offline."
slug: logging
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-17
fact_checked: 2026-10-05
sources: [ARCH, FDC, FDC-API, FDA-label, DG38, NOTE02, NOTE03, NOTE06, A26-6]
---

# Logging food

Logging means telling the app what you ate, how much, and at which meal. It then adds up your day and
shows warnings **before** you save, so you can change the portion first ([architecture contract][ARCH]).

## Arrange the Today page

Tap **Arrange** at the top of Today. Use **Up** and **Down** to move a card, and uncheck **Show** to hide one. **Reset** puts
everything back, and **Done** closes the list. The layout is saved on this device, for you only.

Meal ideas can move but can't be hidden, because it holds **Treating a low**.

## The quick way: search

1. Tap **Add**.
2. Type a few words, for example `rice white`. Every word must match, so fewer words find more. A plural
   finds the singular too: `eggs` finds "Egg, scrambled". An amount is left out, so `2 eggs` finds eggs. The food itself comes first ("Egg, …" before
   "Egg noodles"), and among those the ones you logged lately. With the box empty you see **Recent foods**,
   the ones you log most recently, first.
3. Tap a category chip (**Fruits**, **Vegetables**, **Beverages** …) to narrow the list.
4. Tap the food. The sheet shows its warnings and the numbers **for this amount**.
5. Pick the meal (**Breakfast**, **Lunch**, **Dinner** or **Snack**) and the amount.
6. Choose **Eaten** or **Planned**. Today and past days start on Eaten, future days on Planned.
7. Tap **Add to meal**.

The builtin list has about 400 common foods from USDA FoodData Central, each with a household serving
such as "1 cup (158 g)" ([USDA FoodData Central][FDC]).

In the iPhone app you can also [log by voice with Siri](install.md#siri), without opening the app.

## Servings or grams

You can enter **servings** (steps of ¼) or **grams**. If you weigh your food, type the grams and the app
works out the servings for you.

| You ate | Food's serving | Enter | The app logs |
|---|---|---|---|
| 1 cup of cooked white rice | 1 cup (158 g) | 1 serving | 45 g carbs, 55 mg potassium |
| 100 g of the same rice, weighed | 1 cup (158 g) | 100 grams | 0.63 servings: 28 g carbs, 35 mg potassium |
| half a banana | 1 medium (118 g) | 0.5 servings | 13.5 g carbs, 211 mg potassium |

Weighing is the most accurate way to count carbohydrate ([Carb counting](../eat/carb-counting.md)).

### With a kitchen scale

If your server has a kitchen scale on your home Wi-Fi, or you use the iPhone app with a Bluetooth scale, **Use the kitchen
scale** shows under **Grams**.

1. Tap **Use the kitchen scale**. The live weight shows.
2. Put the empty plate or bowl on the scale and tap **Zero**.
3. Add the food. When the weight holds still, the grams fill in by themselves and the servings follow.
4. Check the amount, then add the food as usual. Nothing is saved until you do.

The app supports the Half Decent Scale, which weighs up to 2 kg, and a home-made Wi-Fi scale: a cheap kitchen scale rebuilt
with ESPHome, which weighs as much as the scale did. It also works with an Arboleaf CK10A Bluetooth kitchen scale, with a
small board beside it that passes the weight on, and with a lab scale that has a data port. Everyone in the household can use one scale through the server. While you
weigh, the others see your name and can tap **Take over** if you forgot to finish. Tap **Done** when you have finished, so the
next person can use it. Weights are not kept anywhere: the app only reads the scale while the panel is open.

You can also type the amount in ounces or pounds under **Or in**. For a drink or anything else whose serving size gives a
volume, such as milk at "1 cup (244 g)", you can also use mL, fl oz, cups, tablespoons and teaspoons. The app never guesses
how much a cup of something weighs, so a food whose serving gives no volume only has ounces and pounds. Whatever you type
fills in the grams, which is what is saved.

If your household has more than one scale, the app tries each one when you open the scale and lists only the ones that
answer. If only one answers, it goes straight to it. **Settings → Kitchen scales** shows your scales.

The iPhone app also talks to a Bluetooth scale itself. If you have no scale, turn off **Use a Bluetooth scale with this
iPhone** in **Settings → Kitchen scales**, and the scale button goes away. It works
with a Half Decent Scale or an Arboleaf CK10A. If your server has a scale, the app uses that at home and talks to the scale
directly when the server or its scale can't be reached, for example when you take the scale on a trip. The first
time you use the scale, the iPhone asks to use Bluetooth. If you said no, allow it in the Settings
app under Kidney Health. A Bluetooth scale talks to one phone at a time, so the app lets go of it when you close the scale
panel, when you switch to another app or lock the phone, and 10 seconds after the panel stops reading. Someone else can then
use it. The server owner's setup is in the repository's
[kitchen scale guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/kitchen-scale.md).

## Make a saved meal step by step

If you make the same breakfast or smoothie most days, save it once as a meal, then use **Make it** in the **Plan a meal** card on the **Add** tab. That card also has **Plan my
day**, and with AI on, **AI meal ideas** and **Describe a meal**.

Saved recipes are saved meals too, so they show here. If you keep a pantry in the app, the Make it menu has three groups:
**Ready to make** (you have every ingredient), **Missing a few** (one or two things) and **Need to shop**. Each card says what
it needs. With AI on, **AI ideas** makes new recipes from the foods you like, sorted into the same three groups. Nothing is
saved until you tap **Save recipe**.

1. Tap **Make it**. Your saved meals show as cards with pictures.
2. Tap a meal. You see its ingredients in the order to add them: for a smoothie the liquid first and the ice last, for
   overnight oats the oats first. Use ↑ and ↓ to change the order. The app keeps your order.
3. Tap **Start making**. The app shows one ingredient at a time with the amount you saved. With a kitchen scale, put your bowl,
   jar or blender cup on the scale first. Add the ingredient; when the weight holds still it fills in. Tap **Next** and the scale
   goes back to zero for the next one. Without a scale, type the amount or keep the saved one. **Skip** leaves an ingredient out.
4. At the end, check what went in, choose **Today** or **Tomorrow** and the meal, and tap **Log it**. Today is logged as eaten;
   tomorrow goes in your plan. Nothing is logged before you tap **Log it**.

The meal goes in your log as one item with its name, such as **Protein shake** or **Burger**. Tap it on **Today** to see each
ingredient; tap an ingredient to change or delete it. Your totals and warnings still count every ingredient. **Add meal or combo**
logs a meal as one item the same way. If the meal has your photo, Today shows it beside the item. If the iPhone app sends food to
Apple Health, Health gets one food with the meal's name, and inside it each ingredient with its own name and values.

To use your own picture, open the meal and tap **Add a photo**. The app makes the photo smaller and removes the location and
camera details before it is saved.

## Cook a pot and log each bowl

For a pot of soup, stew or chili that you eat over several meals, save it as a batch. You then log each bowl by its weight.

1. Save the recipe as a meal, then go through it with **Make it** as above, with the pot on the scale.
2. On the last screen, tap **Save it as a batch** instead of **Log it**.
3. Type the grams of water you added, and anything else that is not in the list. Water has weight but no calories, so the app
   needs it to work out a bowl. Tap **Save the batch**. Nothing is logged yet.
4. When you serve, tap **Make it** and pick the pot under **Your batches**. Put your empty bowl on the scale, tap **Zero**, and
   fill the bowl. Without a scale, type the grams.
5. The app shows what your bowl holds. Choose the day and the meal, and tap **Log the bowl**.

Stir the pot before you serve. The app counts every bowl as an even share of the pot.

If the pot cooked down with the lid off, weigh what is in it, open the batch, tap **Change the weights** and type the new
weight. Bowls you log after that use it.

A batch belongs to you, on the device or server where you made it. Someone else in your home cannot log a bowl from it yet.
When the pot is finished, open the batch and tap **Remove this batch**. What you logged from it stays.

### Bring in a recipe from your recipe app

If you keep recipes in **Mealie**, **Tandoor**, **KitchenOwl** or **Grocy**, and your shopping list or pantry is linked to that
app, the **Make it** menu shows **Bring in a recipe from** your app.

1. Tap it. Your recipes show in a list. Type in the search box to find one.
2. Tap a recipe. The app matches each ingredient to a food in your list and works out the amount where it can.
3. Check every line. Choose another food if the match is wrong, type the amount if it is empty, or leave a line out.
4. Tap **Save recipe**. It is now a saved meal and shows in the **Make it** menu.

Nothing is saved until you tap **Save recipe**, and nothing is changed in your recipe app. The numbers are estimates: they come
from the app's own food list, not from your recipe app.

In the iPhone app paired with your server, this works too once you have linked your recipe app in the web app. Your server reads
the recipe, and the phone matches each ingredient to a food on your phone. With no server, the button does not show.

## Prep meals ahead

Make a few containers at once, then grab one each day. It works well for overnight oats: weigh the dry food into five jars now, and
add the milk on the day.

1. Open **Kitchen → Prep** and tap **New prep**. You can also tap **Meal prep** on a recipe's page.
2. Pick a recipe. Or start from a food: search for it, tap **Scan a food**, or tap **From my pantry**. A scanned food is used right
   away and is not added to your pantry. Add more foods the same way, then choose how many containers. For each food, choose **Now** or
   **On the day**.
3. Tap **Prep now**. To do it another day, tap **Save for later**.
4. Tap **Weigh each container** to use a kitchen scale. Put the container on, tap **Zero**, add the food and tap **Next**. Without a
   scale, check each food off.
5. Tap **They are ready**. Choose where you keep them, a best before date if you want one, and whether to put one a day on your plan.
6. To print labels, open the prep and tap **Print labels**. This works in a browser, not in the iPhone app.
7. When you eat one, tap **Eat one**. The app shows what to add, then logs it.

For a nudge on prep day, add a **Meal prep** reminder under Settings → Reminders.

The app counts what is left. People who share your pantry share the containers, and each person's log stays their own. The app does
not say how long food keeps, so set a date you trust.

## Cook together

Several people can fill one pot, each from their own phone. The app shows who added what.

1. Share a household first, in **Settings → Household**. Without one, only you can add.
2. Open **Kitchen → Prep** and tap **Cook together**. Pick a recipe, or name an empty pot. You can also tap **Cook together** on a
   recipe's page.
3. The others open **Kitchen → Prep** and tap **Open** next to the pot.
4. Tap **Add** next to a food, weigh it or type it, and tap **It is in**. **Add something else** is for a food that is not listed:
   search, scan it, or take it from your pantry.
   To correct one, tap **Change**.
5. When it is done, tap **Everything is in**, enter the water in grams, and tap **Save the batch**.

The iPhone app shows the same pots while it is paired with your server.

Nothing is logged yet. The pot is now under **Batches** on the same page. Each person taps **Log a bowl** and weighs their own.

## Share a meal with someone eating the same thing

You logged dinner and fixed the numbers. Someone at home is eating the same dinner. They do not have to enter it again.

1. Share a household first, in **Settings → Household**.
2. On **Today**, tap **Share this meal** under the meal. Check who is eating it too, and tap **Share**.
3. They see it at the top of their **Today**. They pick **Half**, **Same**, **1½ times** or **Double**, and tap **Add to my dinner**.

Nothing goes in their log until they add it. They get the foods and your numbers for that meal, and nothing else from your log. A food
you used to treat a low is never shared. The app checks the meal against their own targets, not yours.

If your food came out of the pantry, their portion comes out too when they add it.

## Keep track of your pantry

The **Pantry** card on the **Add** tab keeps track of what is in your cupboard, fridge and freezer. **Add to pantry** opens the
camera when your AI can read the photo. **Open pantry** shows the list. Type in **Search the pantry** to find an item on the
full pantry page in **Kitchen**.

1. Tap **Scan to add** and scan the pack's barcode. A product the app finds fills in its name, food and pack size. A product it does not
   find keeps the barcode, and you name it when you check it. With no barcode, tap **Add by hand** and type a name, such as
   rolled oats. The app picks the closest food from the name and shows it, so you can change it. **Make it** uses that food to
   take what you use out of stock.
   The form shows the food's nutrition and where it comes from. If it is not right, tap **Pick another food** or **Correct the numbers**.
2. Say where it is kept and how many unopened packs you have, and the grams in a full pack, from the label. If a pack is open,
   enter the grams left in it.
   Under **More**, choose milliliters or pieces for things you count that way, such as milk or eggs. **Make it** only
   takes out what is counted in grams, so change the others by hand.

### Weigh the box to see what is left

The app can learn what a box, jar or bag weighs, so you can weigh the whole thing without emptying it. Use the kitchen scale, or
type the weight.

1. Check **Grams in a full pack**. A scan fills it in when the food database has it. If not, copy it from the label.
2. Tap **Weigh** on the item, choose **It is full** and put the full box on the scale. The app takes the food off and keeps what the
   empty box weighs. Tap **Save**.

**Log what you took.** Take what you want, tap **Weigh** and choose **I took some**. Weigh the box. The app works out how much has gone.
Pick the meal and tap **Log it**. If someone else had some, change the number first. If the app does not know what the empty box weighs,
weigh the box before you take some and again after.

**Check nobody ate some.** Tap **Weigh** and choose **Check the amount**. The app says if it matches, or how much is not recorded. Then tap
**I ate it** to log it, **Someone else did, or I don't know** to correct the pantry only, or **Leave it**. A few grams either way count
as a match.

If you forgot to weigh a full box, type what the empty box weighs once it is empty, or weigh the next full one.

### When you log a food you have

When you add a food that is in your pantry, **Take it out of the pantry** is checked. Leave it checked and the pantry goes down by what you
log. Change or delete the entry later and the pantry follows. **Weigh the box instead** fills in the grams for you.

### When you cook

When you finish **Make it**, leave **Take it out of the pantry** checked. After you tap **Log it**, the grams you used come out of
stock: from the open pack first, then from the pack with the soonest best-before date. The pantry is a count of what is on your
shelf. It does not change any nutrition number. Your pantry is in **Export my data**, and comes back with **Import from a file**
([Take your data with you](privacy.md#take-your-data-with-you)).

If your server's admin allows links to your own apps, the pantry can also work with **Grocy** and **Tandoor**. Tap **Link Grocy
or Tandoor** and enter the app's address and key.

* **Bring in from Grocy** copies your Grocy stock into the pantry. After **Make it**, what you used comes out of Grocy too, for
  things Grocy counts in grams.
* **Mark on hand in Tandoor** marks each Tandoor food that has the same name as a pantry item as on hand, or not, so Tandoor's
  shopping list leaves out what you have.

Only item names and amounts are sent. The key is kept locked on the server and never shown again.

### Add your shopping in one go

Lay your shopping on the table. **Add to pantry**, or **Scan to add** in the pantry, opens the scanner straight away.

1. Scan each barcode. In the iPhone app the camera stays open: each code is counted as it is read, and the same product scanned
   twice counts as two packs. For something with no barcode, tap **Take photo**. The camera stays open for the next one. Tap
   **Done** when you have them all. In a browser, the scanner opens again after each code. Close it when you are done.
2. Photos need your server's own AI on your home network. Tap **Read the photos**. The first time, the app asks if you agree to
   send photos to your own AI. The photos are read one at a time. **Try again** reads one that failed. **Retake** swaps a photo
   for a new one. You can also pick photos with **Choose saved photos**.
3. Tap **Check**. Everything is in one list. A scanned product is marked **Sure**. For a photo, a green edge means the AI was
   sure, amber fairly sure, and red not sure, with close matches under each one.
4. Check some, then tap **Fridge**, **Cupboard** or **Freezer** to put them there. Do the same for the rest.
5. Tap **Add now** to add everything checked at once. A product already in your pantry gets the packs added to it. Anything
   without a name opens next so you can name it. The pack size is added when the barcode has one, or when the AI could read it
   on the pack. Or tap **Check each one** to open them in turn.

The photos go only to the AI on your own network, never to a cloud AI, because a shelf can show a medicine label with your
name on it. Medicines are left out. The photos are not kept, and nothing is added until you tap.

Barcodes are read on your device. No picture is sent anywhere for one.

In the iPhone app paired with your server, the pantry is the one on your server, so the phone and the web app show the same
list. Things you added on the phone before pairing are moved there. Grocy and Tandoor work from the phone too, once you have
linked them in the web app. With no server, the pantry stays on your phone.

**Take photo** in the scanner shows in the iPhone app when it is paired with a server that offers it. The photo goes to your server's AI on
your network, and nowhere else: not to your own AI key, and not to the iPhone's own AI. With no server, you can
still scan barcodes.

### Share the pantry with your household

People who live together can share one pantry and their batches of soup. Each person keeps their own food log, profile, lab
results and their own foods. Everyone needs an account on the same server.

1. One person opens **Settings → Household**, gives it a name and taps **Start a household**.
2. Under **Invite someone** they find the other person's name and tap **Invite**. If the server does not list names, they type the
   user name.
3. The other person sees the invite at the top of **Today**, in the web app or the iPhone app, and taps **Join** or **No thanks**.
   Nothing is shared before they say yes. An invite waits for 7 days.

**To join one,** ask someone in it to invite you, as in step 2. The invite also shows in your own **Settings → Household**. Tap
**Look for an invite** there if you do not want to wait.

The iPhone app needs to be connected to the server. If it is not, or the server is older than version 0.53, **Settings → Household** says so
and has a button for it.

The person you invite can also get a notification or an email, if they turned those on and the server can send them. The iPhone app looks for
invites by itself now and then. Apple decides when, so that notification can come hours late or not at all. The invite is always there
when they open the app.

You can also tap **Use a code instead**. The other person types the code in their own **Settings → Household**. It works once,
for 2 days.

You can be in one household at a time. If you join another one, the app asks first, because you leave the one you are in.

When you start or join a household you can move your own pantry and batches into it. Anything you do not move stays yours and comes
back if you leave. Everyone in the household sees the same pantry and the same batches, and anyone can change them. A bowl from a
shared batch goes in the log of the person who eats it.

The household belongs to everyone in it, whoever started it. Anyone in it can invite people, rename it and look after its locations. Nobody
can delete it or take another person out. You can leave at any time. What you added stays in the pantry, and if it names one of
your own foods, the household keeps a copy of that food. The household ends when the last person leaves, and the pantry becomes theirs.

If your household has a Kitchen Wall screen, anyone in it can connect it in **Settings → Household → Kitchen Wall**. Tap
**Make a token** and copy the token into the wall's settings. The wall can show the pantry and the household's meal plan. If you
leave **Let it change the pantry and plan** checked, it can also add to the pantry and mark a planned meal cooked, which takes its
food out of the pantry. The wall never sees anyone's food log, profile or lab results. The admin has to turn Kitchen Wall on first.
A token stops working when the person who made it leaves the household. Someone still in it can make a new one.

The wall can also show a menu: the dishes you can make now, the ones missing a thing or two, and the ones that need a shop. Each
person decides with **Show my recipes on the menu** in the same place. It starts on for the person who made the household and off for others.

### What the household is cooking

**Plan** shows your household's meals for the week under your own. Tap **Plan a meal for the household** and pick a dish. The list says
what you can make now and what is missing from the pantry. Anyone in the household can add or remove a meal, in the app or on a
Kitchen Wall.

After dinner, **Mark cooked** takes the food out of the pantry once. With more than one location, pick which one's pantry above the meals. **Log my share** puts the portions you ate in your own log. It never
changes anyone else's.

### More than one location

Your **household** is the people. A **location** is a place you cook in, with its own name, such as Home, Lake or an address. Each
location has its own pantry.

Open **Settings → Household**, type a name under **Name of a new location** and tap **Add a location**. The pantry then has a button for
each one, in the web app and the iPhone app. Tap one to look into its pantry from anywhere. Looking does not change where you are, and
**Back to** takes you back. A new item goes in the pantry you are looking at. To move an item, open it and change **Location**.

**In the iPhone app, the pantry opens where you are.** You need a server and two locations.

1. On the pantry page, tap **Use my location**. iOS asks if the app may use it.
2. When you are at a place the app does not know yet, it asks which one it is. Tap **I am at Lake**, for example. One person does this
   once for each location.

**In a web browser, the pantry opens at your main location,** because only the iPhone app knows where you are. The first in the list is the
main one. **Make main** changes it.

**Food you use comes out of the pantry where you are.** That goes for logging a food, **Make it**, meal prep and planned meals, whatever
day they were planned for. In the iPhone app that is where the phone is. Otherwise it is the main location. The screen says which pantry
it takes from. Where you can pick another, there is a list next to it.

The app looks at your location only while it is open, and only to pick the pantry. Where you are stays on your phone. The server keeps where each
location is, to about 100 meters, for the people in your household. **Forget place** removes it. If you say no, tap the location you want.

## Change or delete an entry

On **Today**, tap the entry. Change the amount, meal, day or note, then **Save changes**, or tap
**Delete**. Planned entries have an **Eaten** button; **Mark all eaten** turns a whole meal's plan into
eaten food ([Planning meals](planning-and-menus.md)).
Closing a sheet does not undo a save you already sent.

### Take off what you did not eat

Weighed a steak and left the fat? Tap the entry, then **Left some**.

1. Put what is left on the kitchen scale, or type its weight in grams.
2. Choose **Some of the same food** (half the portion, a bone) or **Something else, like fat or skin**. For something else,
   find it in the food list. Its own numbers come off, so trimmed fat takes off more fat than the same weight of steak.
3. Tap **Take it off**.

Today then shows what was left next to the entry. Tap the entry and **Undo leftover** to put it back. Changing the amount
later clears the leftover. A number the leftover food does not list is not taken off, so a total can read a little high,
never low.

## New food: type in a label

Use **Add → New food** for a packaged food that is not in the list.

New food walks you through the pack one step at a time: **Barcode**, **Front**, **Label**, then **Check**. Tap **Scan the
barcode** first. If the food is already known, it opens ready to log. If not, you come back to New food with the barcode
filled in. Then take a photo of the front of the pack for the name and size, and one of the Nutrition Facts label. With AI on,
the app reads both for you. Nothing is saved until you check it in the last step. **Type it all in instead** goes straight to
the form, which works like this:

1. Enter the **name** and the **serving** as the label says it ("2 cakes") and its weight in grams.
2. Copy the numbers **per serving** from the Nutrition Facts label.
3. **Leave a box empty** when the label does not list that nutrient. Do not type 0: empty means
   "unknown". The food's row then says **not listed**, and every total that misses it says so: the
   bar on **Today** shows "≥ 55 / 3,500 mg" or "not listed" with **Not complete** (never a green
   **OK**) and "1 food does not list potassium, so the total may be higher", the meal line reads
   "K ≥ 55 (+ 1 not listed)", and **Trends**, **Plan** and the 7-day averages mark those days
   "not complete". A saved meal with that food shows "K ≥ 55 (+ 1 not listed)" or "K not listed" the same way, on **Plan**, in the
   shortcuts on **Add**, in **What fits now**, in a day plan and in AI meal ideas.
4. Copy the ingredient list into **Ingredients** (optional, but worth it). The app checks it as you
   type and shows "Phosphate additives" or "Potassium additives" when it finds one (for example sodium
   phosphate or potassium chloride); saving sets the same flags. You can also check them yourself under
   **Flags**, and **Counts as fluid** for drinks.
5. If the package has a barcode, type its digits into **Barcode** (optional): scanning it next time finds
   this food.
6. Enter how many servings you ate, then tap **Log it**. The food is kept as **your own food** for next
   time.

**Take a photo of the label** (or **Or choose a saved photo**) shows a picture of the label beside the form (above it on a phone), with
1×, 2× and 3× zoom, so you can copy the numbers without holding the package. The photo stays on your
phone. If your admin turned on AI and you opted in, **Read the label for me (AI)** fills in the boxes
from the photo; fields filled this way are marked "from photo" until you check and change them
([Optional AI](ai.md)).

On a US label potassium must be listed, but phosphorus does not have to be
([FDA][FDA-label]; [NKF label guide][DG38]). See [Reading a label](../eat/label-reading.md) for what
each line means.

## Scan a barcode

**Add → Scan** reads a packaged food's barcode with the camera, from a photo, or from the
digits you type. Your phone reads the code itself and sends only the number to your server. A food you
saved with that barcode is always found; other products are looked up only if your admin turned on
barcode lookups ([design note 03][NOTE03]). The details, and what to do when a product is not found,
are on [Barcodes and label photos](barcode-and-photo.md).

## One search for everything

The search box on **Add** looks through everything at once. Your recipes, saved meals and pantry come first, then
foods. Each result has a tag that says where it came from: **Recipe**, **Meal**, **Pantry**, **Food list**, **Your food**,
**Open Food Facts** or **USDA**. A red **Open Food Facts: double check** means volunteers typed in the numbers and you have not checked them
yet. [Compare them with your label](barcode-and-photo.md).

If your admin added a USDA key, results from the full USDA FoodData Central database, including branded foods, come at
the end once you stop typing. Tap one to import it and log it. **More from USDA** opens the full USDA search. Imported
foods use a 100 g serving unless USDA gives a household portion, so check the serving before you log ([architecture
contract][ARCH]). You can also add your own free USDA key in **Settings → Food data** ([USDA API guide][FDC-API];
[Settings and keys](settings-and-keys.md)). With no key, the search shows no USDA results. USDA can take a few seconds to
answer. If you search again before it does, you see only the newest results.
Importing the same USDA record at the same time from two devices still reuses one food. Only people who imported it see
it in their lists.

## Your own foods

- Builtin foods cannot be changed, and neither can foods imported from USDA or found by barcode: they
  are shared reference data that you add to **your list**. A food you add with **New food** is
  **yours** and only you can see it.
- To remove a food from your list, open it from **Add** and tap **Delete food**. If one of your own
  foods is already in your log, it is only hidden from search; your old entries keep their numbers.
- To fix a mistake in one of your foods, add it again with the right numbers and delete the old one.
- Each entry keeps a **snapshot** of the numbers at the time you logged it, so fixing a food later does
  not rewrite your history.

## Low treatments

!!! danger "Treat first, log later"
    If your glucose is under 70 mg/dL (3.9 mmol/L), treat it straight away with 15 g of fast
    carbohydrate, check again after 15 minutes, and repeat if you are still low ([ADA 2026][A26-6],
    section 6; [Treating a low](../t1d/treating-a-low.md)). Log it afterward.

- Search `glucose` to find glucose tablets, gel and liquid shots. Measured juices, lemon-lime soda,
  ginger ale, hard candy, jelly beans, honey and sugar in a treatment-sized portion are marked as low
  treatments too.
- These foods get **no carbohydrate warning**: fast carbohydrate is the point. Their potassium, sodium
  and fluid still count, so you can see which treatment suits your kidneys best
  ([Targets and warnings](targets-and-warnings.md)).
- **Used to treat a low**: the box under the warnings when you log a low-treatment food (checked for
  you), or any food if you have diabetes. A checked entry still counts toward your potassium, sodium and
  fluid for the day, but never toward the meal's carbohydrate or the meal suggestions, and the warnings
  become a plain note with the numbers. Instead of swap ideas the sheet then shows **For your next low**:
  other low treatments with at least your usual treatment amount and less potassium ([design note
  06][NOTE06]; [Meal guidance](guidance.md)).

## Offline

**Add**, **New food**, **Mark eaten** and **editing or deleting** an entry also work with no connection.
The entry, or the change, waits on your phone with a "waiting to sync" badge and is sent when you are back
online, once, even if the connection drops halfway. A badge at the top shows how many wait; tap it to see them.
Changing your profile or targets, scanning a barcode and meal suggestions still need the server, and the app says
so instead of saving it ([design note 02][NOTE02]; [Install the app](install.md)).

**Nothing you changed on one device is overwritten by another without asking.** A change you make offline is sent
together with the version of the entry you saw. If the same entry was changed on another device in the
meantime, your change is held back and **Settings → This device** shows a card: "This entry was changed on
another device while you were offline". It shows what your server has and your change side by side. Tap
**Keep the saved one** to drop your change, or **Use mine** to send it on top of what is there now. If the entry
was deleted elsewhere, the app says "This entry no longer exists" and drops your change. An entry you added
offline that has not been sent yet is changed or deleted on the phone itself. If you change or delete it just
as it is being sent, your change is sent right after it, so your server keeps what you did last. That holds
even if you opened the entry before it reached your server and save it after. Treating a low is changed and
deleted like any other entry.

Your phone also keeps a copy of the last two weeks and the coming week, so **Today** opens while you are
offline when the app was installed from an `https://` address (it says it is showing the copy saved on
this device), and search finds the foods this phone has
seen. If your server has a problem loading a day, **Today** says the day could not be loaded and
offers **Retry**. It never shows another day's food under that date. Offline, **Today** warns the same way your
server does: carbohydrate you took to treat a low is never warned about. Signing out deletes everything the app kept on
the phone, so it asks first when entries are still waiting to sync, yours or another person's. Signing out needs a
connection to your server.

On a shared browser, entries you log wait for you alone. If someone else signs in on that browser, your open tabs start
again for them and your waiting entries are not sent until you sign in again. If your sign-in ends while entries wait,
the app asks you to sign in.

If the server refuses a waiting entry when it arrives (for example, the food was deleted in the
meantime), the entry is kept as **not saved** with the reason under **Settings → This device**. Tap
**Retry** or **Discard**; nothing is thrown away without you seeing it. If you discard an entry while it is being
sent, it may have reached your server already, so the app deletes it there too. Signing out does the same, and
tells you if an entry could not be deleted.

## What to do

- [ ] Log as you go, not at the end of the day. Include drinks, sauces and low treatments.
- [ ] Weigh foods you eat often for a week, then you will know your usual portions
      ([Portions](../eat/portions.md)).
- [ ] Check the serving size on every New food and USDA import.
- [ ] Save meals you repeat ([Planning meals](planning-and-menus.md)).

## If something goes wrong

- **"No foods match."** Use fewer words or a different word ("chicken breast" instead of "grilled
  chicken"), try **New food**, or search USDA.
- **"Could not search."** The search did not work, so the old results are cleared. Tap **Retry**.
- **The numbers look far too high.** The serving is probably 100 g while you ate less, or the other way
  round. Enter grams instead.
- **A food has no potassium value.** Check the package label and add a corrected copy with
  **New food**.

## Related pages

- [Targets and warnings](targets-and-warnings.md) · [Planning meals](planning-and-menus.md) · [Barcodes and label photos](barcode-and-photo.md)
- [Carb counting](../eat/carb-counting.md) · [Reading a label](../eat/label-reading.md) · [Portions](../eat/portions.md)

## Sources

- [Project architecture contract][ARCH]: search, servings and grams, New food, USDA import, snapshots.
- [USDA FoodData Central][FDC]; [USDA API guide][FDC-API].
- [FDA: changes to the Nutrition Facts label][FDA-label]; [NKF label guide][DG38].
- [Design note 02][NOTE02] (offline logging); [design note 03][NOTE03] (barcodes, ingredients, label
  photos); [design note 06][NOTE06] (low treatments in guidance).
- [ADA Standards of Care 2026, section 6][A26-6]: treating a low.
