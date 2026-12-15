# 45. A new food from its pack

**Asked for by the owner, 2026-12-14.** Some packs are in no food database. A warehouse shop sells its own sizes, and its own
brand, that other shops do not carry. Quick add could already take such a food, but it was one long form. The owner asked for
"a simple step that guides you through", using a photo of the front and of the back so that AI can pick up the details.

## 1. What a person sees

**Add a new food** is Quick add shown as three steps, one at a time.

1. **The front of the pack.** A photo, the food's name, and how much a full pack holds.
2. **The nutrition label.** A photo of the Nutrition Facts panel.
3. **Check and save.** The Quick add form, with the label photo above it or beside it.

Each photo is shown so the person can copy from it. It stays on the device. When the server offers AI to this person, each
step has a button that sends that one photo to be read, with the same consent and the same "What will be sent?" as before.
Every step works by typing alone. Nothing is saved before step 3.

Step 3 has two buttons on the Add screen: **Log it**, as Quick add always had, and **Save, do not log**, which keeps the food
for another day. Opened from the Pantry it has one, **Save and add to the pantry**, and the meal fields are left out.

It opens from three places:

* a barcode that was not found (**Add this food**, which replaces "Enter from the label");
* a food search with no match (**Add it from its pack**);
* the Pantry's **Scan to add**, when the barcode is not known. The saved food comes back to the pantry form with its name,
  barcode and pack size filled in. **Use this barcode** still keeps the number alone.

The plain **Quick add** button is unchanged.

## 2. Reading the front of a pack

`POST /api/vision/label?side=front`. It is the label feature's second photo, not a new feature: the same switch, vision model,
consent for photos, daily limit, order of refusals and activity rows (`read_label`). `side=back`, the default, is the label as
before.

The model copies what is printed (`schemas.read_front_schema`): the product name, the brand, the printed net amount as text,
one amount with its unit, and a count of pieces. It is told not to convert or work anything out, and never to give nutrients.
The server converts the amount to grams or millilitres (`features.front_draft`), with the exact factors from NIST Handbook 44,
Appendix C: 1 oz = 28.349523125 g, 1 lb = 453.59237 g, 1 US fl oz = 29.5735295625 mL. An amount above 100 kg or 100 L is not
one pack and is left empty. The answer is `{status, front: {name, brand, pack_text, pack_amount, pack_unit, count}, from_photo,
needs, notice}`. Nothing is saved.

The page puts the brand after the name in brackets, unless the name already says it. Foods are found by name, and the log
shows names.

## 3. Limits

* **The iPhone app.** The front photo is read through the person's server only. The person's own AI key and the iPhone's own
  model know the label prompt, not this one, so they are not asked. Without a server that offers it, step 1 is typed.
* **No pack size on the food.** The pack size is handed to the pantry form and saved on the pantry item. A food has no pack
  size of its own.
* **No live evaluation yet.** The new prompt has unit tests with a fake provider. It has not been run against a real vision
  model with `scripts/ai_eval.py`.

## 4. Safety

No clinical number is new. The model gives no nutrients from the front of a pack, and the numbers from the label are checked by
the person, as before. The low-treatment flag on a food is kept by **Save, do not log**.
