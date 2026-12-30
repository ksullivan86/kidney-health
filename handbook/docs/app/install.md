---
title: Install the app on your phone
description: "Add the app to your Home Screen on iPhone, Android or a computer, why it needs HTTPS, and what works without a connection."
slug: install
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [NOTE02, NOTE38, NOTE39, WEBKIT-26, CHROME-PWA, MDN-SECURE]
---

# Install the app on your phone

The app is a web page that you can add to the Home Screen of an iPhone, iPad or Android phone, or
install on a computer. It then opens in its own window with its own icon, like an app from a store,
but nothing comes from a store: it is your own server's page, kept on your device
([design note 02][NOTE02]).

## Before you start

- [ ] Ask your admin for **the address you will keep using**, for example
      `https://food.home.example.net`.
- [ ] Check that the address starts with `https://` and that your browser shows no warning.
- [ ] Install from that exact address. The phone treats another name, another port, or `http`
      instead of `https` as a **different app with empty storage**, so you would have to install it
      again ([design note 02][NOTE02]).

## Why HTTPS matters

Phones only let a web app work offline when the page comes over HTTPS (or from the same computer).
The browser calls this a "secure context", and the offline part of the app (its service worker)
cannot start without one ([MDN][MDN-SECURE]).

| Feature | `https://` address your phone trusts | plain `http://` on your Wi-Fi |
|---|---|---|
| Icon on the Home Screen, opens full screen | yes | yes on iPhone (iOS 26 and later); a shortcut elsewhere |
| Opens without a connection to the server | yes | no |
| Food you log without a connection waits and syncs later | yes | yes, but the app cannot be reopened until the server is back |
| "Update ready" message after an upgrade | yes | no |
| Live barcode scanning with the camera | yes | no (a photo of the barcode or typing the digits still works) |
| **Install app** button on Android and in desktop Chrome | yes | no |
| Your password travels encrypted | yes | **no**: anyone on the Wi-Fi can read it |

Plain HTTP is fine for a first look on a network you trust. For daily use, ask your admin to set up
HTTPS ([HTTPS for phones](../self-hosting/https.md)).

## iPhone and iPad

1. Open the app's address in **Safari**. (Chrome, Edge and Firefox on iOS 16.4 and later can do this
   too.)
2. Sign in if the app asks you to.
3. Tap **Share** (the square with an arrow), then **Add to Home Screen**.
4. Keep **Open as Web App** switched on. On iOS 26 every site added this way opens as a web app
   unless you switch it off ([WebKit][WEBKIT-26]).
5. Check the name ("Kidney Log") and tap **Add**.
6. Open the app from its new icon. It may ask you to sign in once more: an app on the Home Screen keeps
   its own sign-in, separate from Safari's ([design note 02][NOTE02]).

On your third visit in the browser, the app shows these steps once as a tip at the top of the page.
Tap × to close it; it does not come back, and the steps stay in **Settings → This device**.

These steps are written for iOS and iPadOS 26 and 27; installing works from iOS 17. If a button looks
different on your phone, tell your admin so this page can be corrected.

## Android

1. Open the app's address in **Chrome**.
2. Sign in if the app asks you to.
3. Tap **Install app** on the banner, or open the **⋮** menu and choose **Install app** (on some
   phones **Add to Home screen**) ([Chrome Help][CHROME-PWA]).
4. Open the app from its new icon.

In the app, **Settings → This device → Install this app** also shows an **Install app** button when Chrome
allows it.

## Computer

- **Chrome or Edge:** click the install icon at the right end of the address bar. If there is none, open the browser's menu
  and choose the item that starts with **Install** ([Chrome Help][CHROME-PWA]).
- **Safari on a Mac (macOS 14 or later):** **File → Add to Dock**.
- **Firefox:** use it in a normal tab.

## What works without a connection

Once the app has been opened online from an `https://` address, it keeps working when the phone cannot
reach your server (no signal, the server is down, a flight) ([design note 02][NOTE02]):

| Works offline | Needs your server |
|---|---|
| The app opens from its icon. | Signing in for the first time on this device. |
| **Add**, **New food**, **Mark eaten**, and **editing or deleting** an entry: they wait on the phone with a "waiting to sync" badge and are sent once, in order, when the server is back. | Changing your profile, targets or settings: the app says the change needs a connection. |
| **Today**, the last two weeks and the coming week, from the copy saved the last time you looked (the screen says so). | Barcode lookups, USDA search, AI and new meal suggestions. |
| Search among the foods this phone has seen (the builtin list is checked once a day while connected and downloaded again only when it changed). | |
| The **Treating a low** card. | |
| Handbook pages (**Learn**) you have already opened on this phone. | Handbook pages you have not opened on this phone yet: they say so. Print the ones you need away from home, such as the [Wallet cards](../reference/wallet-card.md). |

A badge at the top shows how many entries and changes are waiting ("Offline · 2 to sync"; on a phone just
the number). Tap it to open **Settings → This device**, where you can **Retry** or **Discard** an entry the
server refused when it arrived (for example because the food was deleted meanwhile)
([Logging food](logging.md#offline)).

A change to an entry that is already on your server is never allowed to overwrite another device's change
without asking. If the same entry was changed somewhere else while your phone was offline, your change is held
back, the badge says "to review", and **Settings → This device** shows what your server has next to your
change, with **Keep the saved one** and **Use mine** ([Logging food](logging.md#offline)).

Your log lives on the server, not on the phone. Removing the icon or getting a new phone does not
delete it. Only entries still "waiting to sync" live on the phone alone, and only for the person who
logged them; the app asks before you sign out if any are left, because signing out removes everything
the app kept on the phone ([design note 02][NOTE02]).

!!! danger "Lows come first, even offline"
    If your glucose is low and the app will not load, treat the low anyway and log it later. Nothing
    in the app has to work before you treat a low ([Treating a low](../t1d/treating-a-low.md)).

## The iPhone app

There is also a Kidney Health app for iPhone, for now only for testers through TestFlight. It runs the whole app on the
phone and needs no server ([design note 38][NOTE38]). The same app runs on iPad, in any direction and in split view, and
on a Mac with Apple silicon. A Mac has no Apple Health, so the Health switches do nothing there.

- The first time you open it, a short setup walks you through five steps. First it asks if you have a server. If you
  connect one, your name and profile come from it. Then **About you**, **Backups and your other devices** (iCloud backups
  include your log), and **AI features**. The AI step lists the AIs you can use. On device is the most private and gives
  simpler answers. Your server's local AI stays on your network. Its cloud AI usually answers best, and what it sends leaves
  your network. Nothing is turned on until you tap **Turn on AI**. You can run the setup again in **Settings → This device**.
- It starts empty. Everything you log stays on the iPhone unless you connect a server or turn on iCloud sync.
- **iCloud sync** keeps your own iPhones and iPads the same without a server. Turn it on in **Settings → This device → iCloud** on
  each one. Your food log, foods, saved meals, recipes, pantry, shopping lists, meal prep, **Journal** notes and settings sync. Weight, blood pressure, lab results, symptoms,
  your profile and goals stay on each device, because Apple does not let apps keep health information in iCloud. If you change the
  same entry on two devices, the app shows both and you choose. While a server is connected, the server does this work.
  In the kitchen the app never asks. If you take food from the pantry on two devices, both amounts come off. If you change the same
  shopping item on two devices, both changes are kept, and where they clash the later one stays. Pantry photos and what your household
  shares stay out of iCloud.
- After each change it saves a copy of your data that you can find in the **Files** app, under **On My iPhone**. With a
  large log, the copy is made every few minutes and when you leave the app. If you ever
  need your data back, open the app's **Settings → Account → Your data → Import from a file** and choose that copy.
  The copy before it is kept too, as **Kidney Health safety copy (previous)**. If the app is ever handed an empty log, for
  example after **Start over**, the copy with your data is first kept under a new name with the date, such as **Kidney Health
  safety copy before start over**. Delete those in the Files app when you no longer need them. If a copy cannot be saved,
  **Apple Health and server** says so.
- **Add → Scan** opens the iPhone's own scanner. Point it at a food barcode and the app looks the code up.
  Tap **Cancel** to type the digits instead.
- **Learn** links and **Settings → About & privacy → Open the handbook** open this handbook inside the app, with no internet. Tap **Done**
  to go back to where you were. A link to a source opens in Safari.
- Touch and hold the app's icon on the Home Screen for shortcuts: **Scan food**, **Add a receipt**, **Scan a recipe** and **Add to
  the pantry**.
- Siri knows them too. Say the app's name with what you want, for example "Scan my food in Kidney Health" or "Add this receipt
  to Kidney Health". They are also in the Shortcuts app. Each one opens the screen; nothing is saved until you check it.
- Siri can also log for you [without opening the app](#siri).
- **Settings → Reminders** gives you a notification at a time you choose, to log a meal, plan tomorrow or log your weight
  ([Reminders in the iPhone app](settings-and-keys.md#reminders-iphone)). They stay on the iPhone.
- Export your data now and then and keep the file somewhere safe. **Settings → Account → Your data → Export my data (.zip)** makes the same
  `.zip` a server gives: `export.json`, spreadsheet (CSV) files and a README. The share sheet opens so you choose where it goes.
  The file is made on the iPhone and nothing is sent.
- **Settings → This device → Apple Health and server** holds the phone's own settings:
  - **Apple Health**: allow weight and blood pressure, and new readings are added to the log on the phone when the app is open.
    Readings from a watch are not added. A reading you delete or change in Health stays in the log on the phone, so delete or
    change it there too.
  - **Keys and services**: look up more foods with your own free USDA key. It is off until you turn it on, and sends only the words
    you type or the barcode you scan.
  - **Your own AI**, also in Keys and services: no server is needed. See [Your own AI](#your-own-ai-on-the-iphone).
  - **Lock with Face ID or passcode**: off unless you turn it on. When it is on, the app is hidden as soon as you leave it, also in
    the app switcher, and asks for Face ID or your passcode when you come back. If you remove the iPhone's passcode, the lock turns
    itself off and the app tells you.
  - **Remove the token and every key** removes your server's token, your USDA and AI keys, and your Withings and Whoop sign-ins
    from the phone. Your log stays.
  - Connecting your own server is optional. With a token made for the iPhone app, the app sends each new row you add to your
    server when it can be reached ([Connect the Kidney Health iPhone app](weight-and-blood-pressure.md#connect-the-kidney-health-iphone-app)).
    You then see it in the web app and on your other devices, and your care team can use it.
  - A token made for **the iPhone app, both ways** does that too. It also keeps the phone and your server in step both ways,
    and lets the app use your server's food services and AI ([design note 39][NOTE39]). The server's address screen says which
    kind of token is saved. An older token keeps working for sending what you add.
- **Settings → This device** says which server the app is paired with, or that it has none. **Start over with an empty log**
  there deletes your log on the phone. Your last safety copy stays in the Files app. Weights and blood pressure readings from
  Apple Health from the last three months are added to the new log. The app then asks whether to remove your server's token and
  your keys too. The iPhone app has no account to delete. If you delete the app and install it again, it starts without the old
  token and keys.
- **Settings → This device → Your server** shows how many rows wait to be sent, when the app last synced, and any row your
  server refused. **Sync now** tries at once. With an older token, changes or deletions you make on the phone after a row was
  sent stay on the phone. The app keeps note of them and says how many there are.

### Log with Siri, hands free { #siri }

You can log food and ask about your day without opening the app or touching the iPhone. There is nothing to set up. Start with
"Hey Siri" and always say the app's name.

| Say | What happens |
|---|---|
| "Log food in Kidney Health" | Siri asks what you had. Answer in one go, such as "two eggs and a cup of coffee for breakfast". |
| "Log coffee in Kidney Health" | Logs it in one sentence. This works for foods you log often and for your saved meals. |
| "Log my usual breakfast in Kidney Health" | Siri reads out the breakfast you have most often and asks before it saves. |
| "Log my planned lunch in Kidney Health" | Marks what you planned as eaten. |
| "What's left today in Kidney Health" | Says what is left of your targets, and what is next on your plan. |
| "How much protein do I have left in Kidney Health" | The same for one nutrient, such as sodium, potassium or carbs. |
| "Log a glass of water in Kidney Health" | Or half a glass, a large glass or a bottle. |
| "Log my weight in Kidney Health" | Siri asks for the number. "Log my blood pressure" works too. |
| "Add to my shopping list in Kidney Health" | Then say one thing or several. |
| "Undo that in Kidney Health" | Takes back the last thing Siri saved. |

- **Siri says back what it saved.** When several foods fit, or the amount is not clear, it asks. If you do not answer, that food is not saved.
- **After a low**, say "4 glucose tablets for a low". Siri saves it as a low treatment and asks nothing. Treat the low first and log it later.
- **Which food it picks.** Your own foods and the ones you log most come first. Then it asks USDA, when you turned that on. No AI is used.
- **When the iPhone is locked** you can still log. To hear what is in your log, unlock it first. With **Lock with Face ID or
  passcode** on, Siri logs but never reads your log out.
- Siri turns your voice into words the way you set it up in iOS. The app gets only the words.
- The food names you log most are given to Siri on your iPhone, so it can recognize them. They are removed when you turn on the app's lock.
- The list is also in the app, under **Settings → Siri**, and in the Shortcuts app, where you can give an action a shorter phrase of your own.

### With a token both ways

- **Sync both ways.** What you or your care team add or change on your server comes to the phone, and what you change or delete
  on the phone goes to your server. This covers food you logged, your own foods, saved meals and recipes, lab results, symptoms,
  weight and blood pressure. The app syncs while it is open: after a change, when you open it, every 15 minutes, and when you tap
  **Sync now**. You can also **pull down** at the top of any main screen: let go when it says so, and it tells you how it went.
- **Your profile, targets and settings come from your server.** Your care team may set your targets there, so the phone shows
  your server's. This covers your profile, your targets, your units, your weight and blood pressure goals, and your food
  preferences. You can still change them on the phone, but only while your server can be reached: the change goes straight to
  your server. Without a connection the app says "This needs a connection to your server." Profile says when your targets were last
  checked with your server, and shows **Sync now** if they could not be read. If you change the same target on the phone and on the
  web, saving asks before it replaces the other one. The theme, the camera, the phone's
  own keys and the lock stay on the phone.
- **Your pantry, shopping lists and meal prep are your server's.** The app shows the same ones as the web app, your household's
  included. What you had on the phone before is added to your server once. In a shop with no signal you can still open your lists, tick
  and add; the app sends it when the server can be reached. The pantry and meal prep need the server. Shopping lists in the app need
  a server with 0.67 or newer.
- **"1 to review"** at the top of the screen means a row or your profile needs your choice. Tap it to see the choices. On Today,
  such an entry says **needs review**.
- **The first sync** of a phone that already has data compares each row with your server. If only one side changed a row, that
  side is kept. If both changed it, the row is listed in **Settings → This device → Your server** under **Your iPhone and your
  server differ**: choose **Keep your server's** or **Keep this iPhone's**. A row you deleted on the phone but that is still on
  your server is listed too: choose **Delete it there** or **Keep it**. Until you choose, the app shows your server's copy and
  keeps the phone's. If your profile and targets differ, one card shows both: **Keep your server's** or **Keep this iPhone's**.
  The same card comes back if you changed them on the phone while it was not connected to your server.
  A saved meal with the same name on both becomes one. Food preferences you set only on the phone are sent to your server.
- **Changed in two places.** If you change an entry on the phone and it was also changed somewhere else, the app never picks one
  for you. The row is listed with both copies side by side: **Keep the saved one** keeps your server's, **Use mine** sends yours.
  If you change something on the phone that was deleted elsewhere, the app says your change was dropped.
- **A different server or account.** If you pair the app with another server, or with another person's token, the app asks
  before anything moves: **Send this iPhone's data** there, **Replace this iPhone's data** with the server's (a copy is saved in
  the Files app first), or **Cancel**. The app checks the account again before syncing. Once it has synced both ways,
  sending waits if the server cannot confirm the account, or if the replacement token can only add.
- **Food look-ups** go through your server while it can be reached, with the key your server uses for you. A food it finds is
  saved on the phone at once, so it works offline. When your server cannot be reached, the phone uses its own keys from Keys and
  services, if you added them, and otherwise the food list it already has. No key ever moves between the phone and the server.
- **Your Care team.** Notes from your Care team show on Today, and their meal suggestions on the Plan tab, as in the web app.
  You can read, delete and answer them. **Add to my plan** adds the foods on your server, and a sync brings them to the
  phone at once. Notes are read from your server each time and are not kept on the phone; when it cannot be reached, the app says so.
  **Settings → Care team** shows who is on it. You change it in your server's web app
  ([Care team](settings-and-keys.md#sharing)).
- **AI features** use your server's AI when your server can be reached and offers the feature, with the choices and consent you
  made there. Otherwise they use your own AI key if you added one, then the iPhone's own AI where it has one, and otherwise the
  app works without AI, as before.
  **Settings → AI features** lists which AI each feature uses.
- **On device** on the AI switch in Settings → AI features keeps everything you write away from any AI but the iPhone's own,
  your own key included. With no choice to make, it is the tick box **Use only this iPhone's AI**.
- An answer from your server is shown as it is. If it says to treat a low or to get help now, the app does not ask another AI.
- A lab report goes only to an AI on your own network or on the iPhone, never to a company's AI.
- **Ask**, the AI assistant, uses your server's AI when the phone syncs both ways and your admin has turned Ask on. Otherwise it uses
  your own AI or Apple's AI on the phone, and reads the log on the phone. On the phone it always asks before it saves: tap **Save** on the card and the
  entry is saved on the phone, then sent to your server. You can also talk to Ask: the iPhone turns your words into text
  itself and sends no sound ([Talking to Ask](ai.md#talking-to-ask-optional)). When Ask cannot be used, the Ask tab says why and what to do.
- **Meal photo**, on the **Scan** camera on the Add screen, names the foods in a photo of your meal. It uses your server's AI, then your own AI key
  if you turned on photos for it, then the iPhone's own AI on iOS 27. Your server decides which of its AIs may see photos. When
  no AI can read a photo, the Add screen says so under the AI buttons. You tick each food, then choose **Eaten** or **Planned**:
  Planned puts the foods in the plan for the day you are looking at.
- **A recipe from a web page** works on the phone with or without a server. If your server reads recipe pages, it does. If not,
  or if it cannot be reached, the iPhone opens the page itself. It goes only to the link you typed, which must start with
  `https://`, and it does not open home or local network addresses. It reads the page's recipe data. The page is not shown or
  kept, and nothing else leaves the phone. Either way, the ingredients are matched with the foods on your phone.
- **Open in Instacart** and **Send to** your own list app work on the phone when your server has them turned on. Your server
  sends the list with its own keys, so they need a connection. The shopping list comes from the plan on your server, so plans you
  made on the phone show there once they are sent. You set up your list app in the web app, not on the phone. Without a token
  both ways, these buttons do not appear. Pasting ingredients for a recipe works offline.
- On an iPhone with Apple Intelligence, **Describe a meal**, **AI meal ideas**, **AI order**, **Ask AI to pick** (swaps),
  **Let AI choose** (day plans), **AI recipes** and reading the text of a lab report PDF can use Apple's AI on the phone. On iOS 27 it can also read a photo of your plate or of a label. Turn it on in
  **Settings → AI features**. Nothing you write, read or photograph leaves the iPhone, and the questions and answers are not kept.
  Apple's AI on the phone is small, so its meal ideas and recipes choose from fewer of your foods. The app checks every answer the
  same way your server would, and you check each line before anything is saved. The AI never gives insulin or medicine doses.
  On other iPhones these buttons appear only with your server's AI or your own key, and everything else works. AI swaps and AI
  day plans never go to your server's AI: they need your own key or Apple's AI on the phone.

### Your own AI on the iPhone

You can use AI features with no server at all: with a key from an AI company, or with an AI you run at home.

1. Open **Settings → Keys and services** (the first button at the top of Settings).
2. Under **Your own AI**, choose **OpenAI**, **OpenRouter**, **Nous Portal** or **An address I type**. For an address, type
   where your AI answers, like `192.168.1.20:11434`. An address outside your home must start with `https://`.
3. Enter the model's name exactly as the company or your AI writes it, and paste your key. An AI at home may not need one. Tap
   **Save**. The first time, the iPhone asks whether the app may use your local network. The key is kept on this iPhone only
   and is not shown again. **Test it** sends one short fixed question to check it.
4. In the app, turn on **Settings → AI features → Use AI features**. The first time you use it, the app shows where it will send
   your request and asks you to agree.

What it does:

- **Describe a meal**, **AI meal ideas**, **AI order**, **AI swaps**, **AI day plans** and **AI recipes** use your own AI. If you
  have a server, your server's AI is used first, and your own AI only when your server cannot be reached or does not offer it.
  AI swaps and AI day plans skip your server's AI: they work on the iPhone's own log. These features send the foods the app's
  rules chose, your targets and today's totals, as your server would. They never send your name or date of birth.
- **Photos of a meal or a label** go to your own AI only if you turn on **Also send meal and label photos to this AI**. It is off
  at first.
- **Lab reports, and anything with your name or date of birth, are never sent to it.** If you type your name in a meal
  description, the app does not send it.
- **Ask** sends your questions and what it looks up in your log to answer them, such as your targets and today's totals. This sends
  the most about you. It cannot look for recipes on the web without your server.
- The app checks every answer the same way your server would. A low, an emergency or a question about a dose gets the app's own
  card, and the AI is not asked. The AI never gives insulin or medicine doses.
- Nothing about your questions or the answers is kept on the phone. The company, or whoever runs the AI, receives what is sent.
- **Remove your own AI** deletes it from the phone. **Use only this iPhone's AI** in Settings → AI features also stops the app from
  using it.

## Updates

When the admin upgrades the server, the app notices the next time you open it and shows
**Update ready** with a **Reload** button. Tap it. Nothing you logged is lost. If you have not typed anything on the page, it
reloads by itself.

## If something goes wrong

- **The iPhone app cannot reach your server, but the browser can.** Compare the address in the browser with the one the app shows. If
  they differ, pair the app again. If the server is on the same Wi-Fi as the iPhone, the app also needs a switch that the browser does
  not. Open the iPhone's **Settings** app, tap **Apps**, tap this app, and turn on **Local Network**.
- **The icon is blank or shows a letter.** The phone could not fetch the icon. Open the address in the
  browser once, then remove the icon and add it again.
- **The app shows an old version.** Close it fully, open it again and tap **Reload** when
  "Update ready" appears.
- **"My data is gone."** Check the address. The same app at a different address starts empty. Your log
  is still on the server; open the original address.
- **It does not open without a connection.** Offline use needs HTTPS. Open the app once while
  connected, then check **Settings → This device**: *Works offline* says "Yes: the app opens without a
  connection" when it can.
- **The app keeps asking me to sign in.** The installed app has its own sign-in. Sign in once inside
  the app.

## Related pages

- [First setup](first-setup.md) · [Logging food](logging.md) · [Privacy and your data](privacy.md)
- For admins: [HTTPS for phones](../self-hosting/https.md)

## Sources

- [Design note 02: home-screen install, offline and HTTPS][NOTE02].
- [Design note 38: the iPhone app without a server][NOTE38].
- [Design note 39: the iPhone app with a server, both ways][NOTE39].
- [WebKit: Safari 26 and Home Screen web apps][WEBKIT-26].
- [Chrome Help: use web apps][CHROME-PWA].
- [MDN: secure contexts][MDN-SECURE].
