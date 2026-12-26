# 60 · Share a meal with someone eating the same thing

| | |
|---|---|
| Status | Built 2026-12-26. |
| Owner's words | "if sue adds a meal with all the correct tuneing can we set it up so that meal can be shared, can we make it easy if 2 people for example terry and use are eating the same thing?" (2026-12-26) |
| Builds on | Households ([note 44](44-kitchen-wall-link.md)), Left some ([note 52](52-left-some.md)), Cook together ([note 57](57-cook-together.md)). |

## 1. The flow

1. Sue logs dinner and fixes the numbers. Under the meal on **Today** she taps **Share this meal**, ticks Terry and taps **Share**.
2. Terry's app says "Sue shared a meal with you" on **Add**, and shows the meal at the top of **Today**.
3. He picks **Half**, **Same**, **1½ times** or **Double**, and taps **Add to my dinner**. Or he taps **No thanks**.

The button is there only for a person in a household with someone else in it.

## 2. Rules

* Nothing goes into anyone's log until they add it. A meal nobody answers goes away after 7 days.
* The other person gets the foods, amounts and numbers of that one meal. Never a note, a target or another meal.
* A food that treated a low is never sent. It would tell the other person about the low.
* The meal is held against the other person's own targets, before they add it and after.
* The numbers are the sender's entry times the portion. So a corrected number and "Left some" come along.
* A food the sender made or corrected becomes the other person's own copy. Their next search or scan finds it. If they already have
  their own food for that barcode, a scan keeps finding theirs.
* Sharing again replaces a meal that is still waiting. A food they already added is not offered twice.

## 3. The pantry

When the sender's food came out of the pantry, the other person's portion comes out of the same item when they add it. It follows their
own entry after that, like any food taken from the pantry. A food that took nothing from the pantry takes nothing for them either: a
dinner cooked from the plan has already taken everything once.

## 4. Data and API

Schema step 68 and the routes are in ARCHITECTURE.md, "Share a meal". After an answer the row keeps only the sender's entry ids.

## 5. The iPhone app

It uses the server's offers while it is paired both ways. It names its entries by `client_id`, sends what it has first, and syncs after
adding, so Today shows the food at once.

## 6. Left out

* No email or notification. The meal waits in the app.
* A batch does not go down when a bowl from it is shared. **Log a bowl** does that.
