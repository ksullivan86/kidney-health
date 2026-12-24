# 57 · Cook together: one pot, several phones

| | |
|---|---|
| Status | Built 2026-12-24. |
| Owner's words | Several people build one recipe or batch at the same time from their own devices, and nobody has to pass a phone around (2026-12-20). |
| Builds on | Cook a batch ([note 43](43-cook-a-batch.md)), households ([note 44](44-kitchen-wall-link.md)), Make it ([note 40](40-make-it.md)). |

## 1. The flow

1. **Kitchen → Prep → Cook together**, or **Cook together** on a recipe's page. Start from a recipe, or name an empty pot.
2. Everyone in the household sees the pot under **Cooking now** and opens it.
3. **Still to add** lists the recipe's foods. Tap **Add**, then weigh it or type it. The row moves to **In the pot** with the name of
   the person who added it. **Add something else** finds a food that was not on the list.
4. **Everything is in** asks for the water and saves the pot as a batch. Each person logs their own bowl from it.

## 2. Working at the same time

* Adding, changing and taking out are one request each, for one food. Two people never overwrite each other's rows.
* The first person to add a food from the list has added it. The second is told who did, and nothing changes.
* An open pot asks for news every 3 seconds, and only while it is on the screen.
* A pot that someone finished or removed closes on the other phones.
* The kitchen scale starts only when someone taps **Use the scale**, so opening a page never takes it from another cook.

## 3. Safety

* A pot logs nothing, and there are no new clinical numbers. The batch works as it always has.
* Foods nobody added are left out of the batch, and the last screen names them.
* Only the household sees a pot. For anyone else it is not found. A person who left is not named.

## 4. Data and API

Schema step 61 and the routes are in ARCHITECTURE.md, "Cook together". At most 10 pots a person or household, and 100 foods a pot.

## 5. The iPhone app

While it is paired both ways, the phone uses the server's pots, batches and preps, as it does the server's pantry. That is what lets
a household cook together from iPhones. Without a server the phone keeps its own, and only its owner can add.

* A food is found on the other side by its name. One that is only on the server still shows, and can be cooked and logged.
* What the phone kept before it was paired is sent once.
* An open pot asks every 10 seconds on the iPhone, because the app may ask its server only 600 times an hour.
