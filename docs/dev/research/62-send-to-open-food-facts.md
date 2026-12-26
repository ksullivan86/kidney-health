# 62 · Send a food's label to Open Food Facts

| | |
|---|---|
| Status | Built 2026-12-26. Off until the operator adds an account. |
| Owner's words | "is there any way to add editing open food facts for submitting custom ones that you had to edit or create?" and "you only need to add it to pages where it had to be fixed/ created and have a bardcode to scan" (2026-12-26) |
| Builds on | Barcodes ([note 03](03-barcode-and-photo.md)), Correct the numbers. |

## 1. The flow

1. A person makes or corrects a food that has a barcode. On that food's sheet, under **Not right? Correct the numbers**, there is
   **Send to Open Food Facts**. No other food and no other page has it.
2. The server reads the product as it is there now. The sheet shows each label fact, the person's own number and what is there today.
3. The person unticks what they did not read, ticks **I read these facts on the package** and taps **Send**.

## 2. Rules

* Nothing is sent by itself, and only what was on the screen can be sent. If the product changed since, the person looks again (409).
* Only facts printed on a label: name, brand, ingredients and ten nutrients. Phosphorus is left out, because US labels do not print it.
* Never an AI estimate, a homemade food, a store's own barcode, a note or an amount eaten.
* Text that is there is never replaced. Only an empty name, brand or ingredient list is filled in.
* Numbers are worked out for the amount the product uses there (a serving, 100 g or 100 ml). Its serving size is never changed.
* One write, never repeated. If the answer is lost, the app says that it may or may not have been sent.
* Test accounts cannot send.

## 3. Who it comes from

Open Food Facts needs an account for every change, and shows its name, the time and the comment to everyone. The server has one shared
account. The comment is always "Label facts read from the package" and the app name is "Food log".

Open Food Facts asks apps to send a random id for each person (`app_uuid`). It is public, and it would link everything one person ever
sent. A list of one person's foods can say a lot about their health. So this app does not send one. The cost: if one person sends
wrong facts, Open Food Facts can only block the whole account.

The app's own log says that a person sent a food, not which one, because an admin reads that log.

## 4. Settings

`OFF_ACCOUNT_USER` and `OFF_ACCOUNT_PASSWORD_FILE` (or `OFF_ACCOUNT_PASSWORD`), and Open Food Facts lookups on. Env only. The user name is
public, so it should not name a person or a home.

## 5. The iPhone app

It asks the paired server, which has the account (`services.off_send` in `GET /push/v1/about`). Without a server the button is not shown.

## 6. Testing

The real site keeps every change in public, so the tests use a stand-in and nothing in this repository writes to it. The first real send
is by a person, with a real package in hand.

## 7. Sources

* [Open Food Facts API](https://openfoodfacts.github.io/openfoodfacts-server/api/): writes, accounts, the User-Agent and `app_uuid`.
* [Terms of use](https://world.openfoodfacts.org/terms-of-use): what is sent becomes open data.
