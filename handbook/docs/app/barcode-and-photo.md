---
title: Barcodes and label photos
description: "Scan a packaged food's barcode, where the numbers come from, what the additive warnings mean, and how to use a photo of the label."
slug: barcode-and-photo
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [NOTE03, NOTE04, ARCH, OFF-API, ODBL, FDC-API, DG12, LEON13, SHERMAN09, FRIDOLFSSON25, A26-6]
---

# Barcodes and label photos

Scanning a barcode fills in a packaged food for you, so you do not have to type the label. A photo of
the label helps when the barcode is not found: you see the picture next to the form while you copy the
numbers, and nothing is uploaded ([design note 03][NOTE03]).

## The Scan button

**Scan** on **Add** is the camera button. It opens the camera straight away, and a barcode is read by itself.

When your server's AI can read photos, the camera also has **Meal photo** and **Label photo**. Tap one and the photo is
read at once. To use a photo you already took, tap the **X** on the camera, then **Meal**, **Nutrition label** or
**Barcode** under **Use a saved photo**. In the iPhone app, **Saved photo** is at the bottom of the camera.

Scan is only for food you eat. Receipts, recipes and pantry photos have their own buttons in **Kitchen**.

## Three ways to enter a barcode

On **Add**, tap **Scan** next to the search box and choose one:

1. **Camera → Use the camera**: point it at the barcode. Hold still until it reads the same code twice;
   the camera then stops by itself. Live scanning needs HTTPS ([Install the app](install.md)). On HTTPS
   the camera starts as soon as you open Scan; switch off **Start the camera when I open Scan** in
   **Settings → Food data** if you would rather choose each time.
   Tap the **X** on the camera picture to close the camera and use a saved photo or type instead.
   A **QR code** on a pack works too when it holds the product number. The app reads the number from
   the code and looks it up. It never opens the link.
2. **Use a saved photo**: choose or take a picture; the phone reads the code. This also works over
   plain HTTP, and the photo never leaves your phone.
3. **Type the barcode**: type the numbers under the lines and tap **Look up**. This also works with a
   USB or Bluetooth scanner and with a screen reader.

Your phone reads the code itself and sends **only the digits** to your server ([design note 03][NOTE03]).
If you close Scan while a lookup is still running, nothing opens when the answer comes.

## Where the numbers come from

The server looks in this order and stops at the first match:

| Order | Source | Needs |
|---|---|---|
| 1 | Foods you already saved with this barcode, and products you scanned before | nothing |
| 2 | Products someone on your server looked up before | the same as 3 or 4: you get them only if you could look them up yourself |
| 3 | **USDA FoodData Central, branded foods** (US products) | a USDA key, shared by the admin or your own |
| 4, the backup | **Open Food Facts**, a free database that anyone can edit | the admin allows it **and** you turn on **Also use Open Food Facts** |

**Open Food Facts is off until your admin switches it on** in **Server administration → Server settings** or on the
first-run setup screen ([architecture contract][ARCH], v0.3 item 8), and then each person decides for their own scans
with **Also use Open Food Facts**, at the top of Scan and first in **Settings**. While yours is off it is never used, not even as a
backup: a scan tells you USDA does not have the barcode, or could not be reached, and you can add the food from its label. Its data is shared under the Open Database License,
and the app shows "Product data © Open Food Facts contributors (ODbL)" on those foods
([Open Food Facts][OFF-API]; [ODbL][ODBL]). USDA data is public domain ([USDA API guide][FDC-API]).

USDA is asked first, because its numbers come from the maker ([design note 03][NOTE03]). Open Food Facts is only the backup, for
a product USDA does not have. The app never mixes the two: a number USDA does not list shows as unknown. A food from Open Food Facts
shows a warning that it is not from USDA and can be wrong.

Its tag is red and says **Open Food Facts: double check**. Compare the numbers with the label on your package. If they are right, tap
**They match my label** on the food, and the red goes away. The app remembers it for that food. If the numbers change later, the tag turns
red again. A number that is not listed is still unknown, not zero.

To see which sources are on and how accurate each one is, open **Settings → Food data → What each food source is good for, and how accurate
it is**. The app also shows this when you set it up.

## Check before you save

Community data can be wrong. The entry sheet shows:

- **"Potassium: not listed"** or **"Phosphorus: not listed"** instead of 0 when the source has no number.
  Unknown is not zero: your day's totals then say "not listed" and **Not complete**, because they may be
  higher.
- **"Community data. Check it against the package"** on every Open Food Facts food.
- A note when the calories do not add up, when sodium was worked out from "salt" (salt ÷ 2.5 = sodium),
  or when the values are for the "prepared" food.
- The serving. If the source has no serving size, the app uses 100 g. Change the amount to what you ate.
- For a food with values only **as prepared** (a boxed macaroni made with milk and butter), there is no
  **Grams** box: the serving weight on the box is the dry product, so log it in **servings** ("1 cup
  prepared" is one serving).
- A drink sold by volume counts toward your fluid limit.

## The additive warnings

The app reads the ingredient list and the additive codes and sets flags by itself:

| It finds | For example | What you see |
|---|---|---|
| A phosphate additive | sodium phosphate, phosphoric acid, E338–E341, E450–E452 | **red** for phosphorus, whatever the number says |
| A potassium additive and **no potassium number** | potassium chloride (E508), potassium lactate (E326) | a **medium** warning: "contains a potassium additive; potassium not listed" |
| A potassium additive **with** a potassium number | the same | the normal potassium thresholds |
| A salt substitute | "lite salt", or potassium chloride as the first ingredient | **avoid** with kidney disease |

Why it matters: the body absorbs nearly all the phosphorus from additives, much more than from natural
foods ([Kalantar-Zadeh 2010][DG12]). In one Ohio study, 44 % of best-selling grocery products had
phosphorus additives ([León 2013][LEON13]). Meat and poultry "enhanced" with potassium salts held up to
930 mg of potassium per 100 g, and 8 of 25 such products did not list the additives
([Sherman and Mehta 2009][SHERMAN09]). The potassium-additive rule is waiting for review by a renal
dietitian ([architecture contract][ARCH], v0.3 item 9).

If the scan finds no ingredient list, read it on the package. See
[Phosphate additives](../eat/phosphate-additives.md) and [Reading a label](../eat/label-reading.md).

## When nothing is found

The app offers **Add this food**. It also offers **Add it from its pack** when a food search finds nothing. Both open
three short steps, with the barcode filled in:

1. **The front of the pack.** Take a photo that shows the name and the size, then type the name and how much a full
   pack holds. The pack size is for the pantry and can be left empty.
2. **The nutrition label.** Take a photo of the Nutrition Facts panel.
3. **Check and save.** Fill in the numbers and check them against the pack. **Log it** saves the food and logs it.
   **Save, do not log** keeps it for another day.

This is the way to add a shop's own pack that no database has. From the pantry's **Scan to add**, the last button is
**Save and add to the pantry**, and the pantry form opens with the name, barcode and pack size filled in.

If your admin has switched on AI, each photo step has a button that reads the photo for you: **Read the pack for me
(AI)** for the name and the pack size, **Read the label for me (AI)** for the numbers. Check what it filled in.

The plain **New food** button opens the same form without the steps:

1. Tap **Take a photo of the label**. The camera opens: take a clear, flat picture. To use a picture you already have, tap **Or choose a saved photo**.
2. The photo stays on your phone and appears above the form (beside it on a wide screen). Use the
   **1×, 2×, 3×** buttons, or pinch, to zoom.
3. Copy each number per serving. Leave a box empty if it is not on the label.
4. Type or paste the **ingredients** so the app can set the additive flags.
5. Save. The new food keeps the barcode, so the next scan finds it at once.

### Correct a food's numbers

Labels change, and a database can be wrong. Some Open Food Facts pages have the amount for a whole serving where the amount in 100 g belongs.
When the app sees signs of that, it leaves the number out and says so. When you add a food or change an entry, tap **Not right? Correct the numbers** under its
nutrients. In the pantry it is next to the food. Copy the numbers from the label and tap **Save the correction**.

It is saved as your own food. The next scan and search find yours, and no database changes it back. Days you already logged keep
the numbers they had. If you were changing an entry, that entry gets the new ones.

### Send your numbers to Open Food Facts

If your server is set up for it, a food you made or corrected that has a barcode shows **Send to Open Food Facts** under its numbers.
Open Food Facts is a free, public food list. Sending your numbers there helps the next person who scans that package.

1. Tap **Send to Open Food Facts**. The app shows each fact next to what the list has now. Nothing is sent yet.
2. Uncheck anything you did not read on the package.
3. Check **I read these facts on the package**, then tap **Send**.

What you send is public and stays public. It comes from your server's account. Your name, notes and log are not sent.

**Optional: let AI read the label.** If your admin switched on AI with photos and you opted in, tap **Scan** on
**Add**, then **Label photo**, or **Read the label for me (AI)** under the photo in New food, sends the photo to
the AI ([Optional AI](ai.md)). Your phone first redraws it, which
removes the location and camera data, and the server removes any that remain. The AI only copies printed
numbers and leaves missing ones empty; the app works out sodium from salt and marks values it estimated
from the % Daily Value. You get a draft with every field the AI filled marked "from photo". Check each one
against the label, correct the ingredients if needed, then tap **Save as my food**: saving checks the
ingredients you confirmed for phosphate and potassium additives. The app never saves it for you
([design note 04][NOTE04]). If you remove the photo, choose another one or close New food before the AI
answers, its answer is dropped, so it cannot overwrite numbers you typed.

## Photo of a plate (optional, AI only)

If your admin enables it, tap **Scan** on **Add**, point the camera at your plate and tap **Meal photo**. It can suggest
**which foods** are on your plate and a rough weight. If the photo can't show something, write it in **Tell the AI more**,
for example "brown rice, I ate half", and tap **Read again**. Eating out? Tap **Add a menu photo** and take a photo or a screenshot of the menu. The AI lists the dishes it
can read. Tap the one you had, and its name and description go into **Tell the AI more**, where you can change them. A bad photo? Tap **Retake** under it. With a kitchen scale,
tap **Weigh a food on the kitchen scale**, pick the food and put it on the scale: its servings fill in. The app matches each one to foods in your own list and works out servings from the weight;
the AI never supplies nutrient numbers. Foods the AI was unsure about start unchecked, and nothing is added
until you tap **Add selected** (as planned, unless you choose eaten). Portions from photos are
rough: in a 2025 test the best AI models were off by about 36 % on average, and they guessed too low for
large portions ([Fridolfsson 2025][FRIDOLFSSON25]). On a 60 g carbohydrate meal, that is about 20 g too
many or too few. Weigh or measure when it matters.

The answer says which AI gave it, such as **Answer from Local AI**. Each other AI you checked has its own **Try** button, on the same
photo. If the packet has a barcode, tap **Ignore barcodes** in the iPhone app's camera first.

!!! warning "Do not count carbohydrate for insulin from a photo estimate alone"
    Use the label, a scale or your usual measured portion. If you are unsure and your glucose drops,
    treat the low straight away ([ADA 2026][A26-6], section 6; [Treating a low](../t1d/treating-a-low.md)).

## If something goes wrong

- **"Live scanning needs HTTPS."** Use **Use a saved photo** or **Type the barcode**, or ask the admin
  for HTTPS.
- **The camera shows a black picture.** Use the photo button instead.
- **"Barcode lookups are off."** Ask your admin to switch on Open Food Facts, or use New food.
- **"USDA does not list this barcode."** Tap **Find it in USDA by name**. The same product in another package, such as a single bottle, may
  be there. Check its numbers against your label before you save it. Or tap **Add this food** and enter it from the label once. Or turn on **Also use Open Food
  Facts** at the top of Scan, and the app looks there too.
- **"This is a store barcode for a weighed item."** Deli, meat and produce labels printed in the shop are
  only unique inside that shop, so the app does not look them up. Use New food.
- **"Try again in a minute."** Open Food Facts allows each server 15 product lookups a minute, so
  the server spaces them out ([Open Food Facts][OFF-API]).
- **The product is wrong or the numbers look odd.** Compare with the package. If they differ, use
  **Add this food**; your own copy wins next time.

## Related pages

- [Logging food](logging.md) · [Targets and warnings](targets-and-warnings.md) · [Optional AI](ai.md) · [Settings and keys](settings-and-keys.md)
- [Reading a label](../eat/label-reading.md) · [Phosphate additives](../eat/phosphate-additives.md) · [Potassium](../eat/potassium.md)

## Sources

- [Design note 03: barcodes, Open Food Facts and label photos][NOTE03]; [design note 04: optional AI][NOTE04].
- [Project architecture contract][ARCH], v0.3 items 8 and 9.
- [Open Food Facts API documentation][OFF-API]; [Open Database License][ODBL]; [USDA FoodData Central API guide][FDC-API].
- [Kalantar-Zadeh 2010][DG12]; [León 2013][LEON13]; [Sherman and Mehta 2009][SHERMAN09]: additives.
- [Fridolfsson 2025][FRIDOLFSSON25]: AI estimates from food photos.
- [ADA Standards of Care 2026, section 6][A26-6]: treating a low.
