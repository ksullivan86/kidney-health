---
title: Settings and keys
description: "The Settings menu, shared and private API keys, daily limits, and settings that the server locks."
slug: settings-and-keys
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [NOTE07, NOTE03, NOTE04, NOTE06, NOTE02, FDC-API, NOTE17, NOTE18, NOTE19, NOTE25, NOTE28, NOTE29, NOTE30, NOTE34, NOTE35, NOTE37]
---

# Settings and keys

**Settings** (the gear icon at the top, or **Profile → Open Settings**) holds everything that is not about your body or your targets; those stay in **Profile**.
Some features need a **key**: a password-like code from an outside service such as USDA or OpenAI. Keys
can be shared by your admin or added by you ([design note 07][NOTE07]).

## What is in Settings

| Section | What you find there |
|---|---|
| **iPhone app** | on the website only, and first: **Connect the iPhone app** shows a QR code to scan with the iPhone's Camera. It shows when your admin allows phone tokens |
| **Account** | your name, user name, **Change password**, **Email for password resets** (when your admin turns email on), **Two-step sign-in**, **Passkeys**, **Signed-in devices**, **Your data** (export, import, **Phone shortcuts** for an iPhone Shortcut that sends your weight and blood pressure: [Weight and blood pressure](weight-and-blood-pressure.md#from-a-phone-shortcut); delete account), your recent sign-in activity, **Sign out**. In the iPhone app there is no sign-in, so Account holds only your name and **Your data** |
| **Care team** | family, a caregiver or a dietitian on your server who can look at your log (**Viewer**), also plan your meals (**Care helper**) or also log food you ate (**Caregiver**), with a switch for each thing; invites for you; the Care teams you are on ([Care team](#sharing)); a Clinician who may also write notes for you |
| **Preferences** | theme (match device, light, dark), the day your week starts on, **Units for lab results** (US or SI: the unit offered first), **Units for height** (feet and inches, or centimetres: how Profile shows and takes your height) |
| **Weight and blood pressure** | **Unit for weight** (pounds or kilograms: how the weight log and Profile's two weight boxes show and take a weight; the app saves kilograms either way), the weight-gain alarm and the blood pressure goal your team gave you ([Weight and blood pressure](weight-and-blood-pressure.md)) |
| **Withings and Whoop** (when your admin sets it up, and always in the iPhone app) | **Connect Withings** so the server fetches your weight, blood pressure and pulse ([Weight and blood pressure](weight-and-blood-pressure.md#from-withings)); **Connect Whoop** for calories burned, strain, recovery, HRV, sleep and workouts ([Activity and recovery](reports-for-your-team.md#activity-and-recovery)), which can also [raise your targets on active days](targets-and-warnings.md#active-day-calories); **Sync now**; **Disconnect** stops pending imports and sign-ins too. In the iPhone app: through your server, or with your own developer app ([Withings and Whoop in the iPhone app](weight-and-blood-pressure.md#devices-iphone)) |
| **Shopping list app** (when your admin turns it on) | your own **Grocy**, **KitchenOwl** or **Mealie**: its address and a key you make there, **Test**, the list the food goes to, **Remove**. The key is never shown again. Plan's shopping list then has **Send** ([Send it to your own list app](planning-and-menus.md#send-it-to-your-own-list-app); [design note 30][NOTE30]) |
| **Meal guidance** | on or off, carbohydrate tolerance, low-treatment amount, foods to leave out, your "Not for me" foods ([Meal guidance](guidance.md)) |
| **Food data** | your own USDA key, the shared key's status and today's remaining lookups, **Also use Open Food Facts** ([Barcodes and label photos](barcode-and-photo.md)) |
| **AI features** | opt in, provider, where each feature runs, **Choose the AIs for each feature** (when your admin lets you: [Choosing the AI yourself](ai.md#choosing-the-ai-yourself)), your own AI provider and key, what you agreed to send, AI activity ([Optional AI](ai.md)) |
| **Outside AI apps** (when your admin turns it on) | personal tokens for a chat assistant you connect: make one, copy it once, see when it was last used, revoke it ([below](#assistant-access)) |
| **Reminders** (when your admin turns them on, and always in the iPhone app) | turn on notifications on this phone or computer, reminders to log a meal, plan tomorrow or log your weight, **Send a test**, and the devices that get them, which the iPhone app does not list ([below](#reminders)) |
| **This device** | installed or not, "Offline ready", storage used, entries waiting to sync with **Sync now**, **Retry** and **Discard**, **Clear offline data on this device** ([Install the app](install.md)) |
| **Admin** (admins only) | a button that opens **Server administration** (below) |
| **About & privacy** | what is stored, who can see it, disclaimers, **Learn** (this handbook), data sources and licenses ([Privacy and your data](privacy.md)) |

**Bigger text.** The app has no text size setting of its own. It follows the text size you choose in your browser's settings,
and zoom works too. At twice the normal size, the screens still fit without scrolling sideways. When the words under the
tabs at the bottom do not fit, the tabs show only their icons, and a screen reader still reads each tab's name.

## Report a problem or suggest something {#feedback}

Press the speech-bubble button at the top of any screen, or **Report a problem or suggest something** at the top of Settings.

* **Something is wrong**: say what you were trying to do and what happened. Check **This looked wrong or unsafe** if anything
  blocked or warned against treating a low, or if the AI gave an insulin or medicine dose.
* **I have an idea**: give it a short title and say what it would help you do.

**Add screenshots** takes up to 10 pictures you saved, so the person who runs your server can see what you saw. Only you and
the admins can open them. They are deleted when your report is done or not planned, and you can delete one yourself under **What you
sent**. Look at each one before you send it: a screenshot of your log shows your health numbers. Your words go first, then one picture at a
time. If a picture does not arrive, press **Send the rest**.

Only what you type and add is sent, with the name of the screen, the app version and the time. Nothing from your log is added.

Below the form you see what you sent and the reply from the person who runs your server. **Coming up** lists the ideas and fixes
they said yes to, by title only. Tap **+1** on the ones you want too.

## Server administration (admins only)

Admins see a **shield button** next to the gear. It opens **Server administration**, a page of its own
with **People** (accounts, invites, reset links), **Server settings** (sign-in and registration, food
data, AI and the other server-wide switches), **Shared keys**, **Usage**, the **Activity log**, **About
this server** and **AI providers**. Members never see the button or the page, and the server refuses
every admin request from a member anyway. In the iPhone and iPad app, the same button and **Server administration** at the top of
Settings open your server's page in a sheet. Sign in there as you do on the web. The app must be connected to the server both ways. There is no page where an admin can read anyone else's log,
foods or keys.

**AI providers** is where an admin adds the shared AI and chooses which one each feature uses. Under that choice, **How well each AI
is doing** shows, for every feature that is on, how its latest calls went and whether the model passed the live evaluation. It shows
counts only, never what anyone asked. A caution there means most recent calls gave no usable result, or the model has no passing
evaluation report for the current prompts ([setup](../self-hosting/configuration.md#ai)).

## Shared keys and your own keys

| | Shared key (from your admin) | Your own key |
|---|---|---|
| Who pays or signs up | the admin | you |
| Daily limit in the app | yes: by default 200 USDA lookups and 30 AI calls per person per day | no app limit (the service's own limit still applies) |
| Who can read it back in the app | nobody, once saved | nobody, once saved, the admin included |
| If it stops working | ask the admin | replace it; the app **never** switches you to the shared key without asking |

The app uses **your own key first**. If you have none, it uses the shared key while your admin allows it
and today's limit is not used up. Otherwise the feature says what to do: "Add your own key in Settings →
Food data", or "Today's shared lookups are used up" ([design note 07][NOTE07]).

For AI, a failing own key is never replaced by the shared provider, because that would send your data
somewhere you did not agree to ([design note 04][NOTE04]).

## Add your own USDA key

A USDA FoodData Central key is free. It allows 1,000 requests an hour; USDA's public `DEMO_KEY` allows
only 30 an hour and 50 a day ([USDA API guide][FDC-API]).

1. Sign up at the USDA "Get an API key" page (linked from the [API guide][FDC-API]) with your email.
2. Copy the key from the email.
3. In the app: **Settings → Food data → USDA FoodData Central**, then **Add a key** (or **Replace**).
4. Paste the key and tap **Test and save**. **Save** keeps it without a test. The app asks for your password again if
   you have not entered it in the last 10 minutes.

## How keys are shown

Keys are **write-only**: after you save one, the app never shows it again, to you or anyone else.

- **Set**: "Set · ends in 9xQz · updated 3 Oct", with **Replace** and **Remove**.
- **Replacing**: an empty box (never pre-filled), **Test** and **Save**.
- **Set by the server**: the admin fixed it in the server's configuration. You see no buttons and
  cannot change it.
- **"Please enter your key again"**: the server can no longer read the stored key (for example after a
  restore without its encryption key). Add it again.

Keys are stored encrypted on the server. They are not included in your data export or in log files.

## Settings the server locks

Each setting comes from the first of these that has a value ([design note 07][NOTE07]):

1. **The server's configuration** (an environment variable). Shown as "Set by the server" and read-only.
2. **Your own choice**, for settings you are allowed to change.
3. **The admin's choice** for everyone on this server.
4. **The app's default.**

So if a switch is grayed out with "Set by the server", only the person who runs the server can change it
([Configuration](../self-hosting/configuration.md)).

## Password and devices

- **Change password**: needs your current password; at least 15 characters (unless your admin chose
  another minimum). Your other devices are signed out.
- **Signed-in devices**: lists your sessions. **Sign out** one you do not recognize, or
  **Sign out everywhere else**.
- Sensitive actions (changing a password, an email or a key, turning two-step sign-in on or off, adding or removing a passkey, making an assistant token,
  exporting, deleting your account) ask for your password again if you entered it more than 10 minutes ago. If you have a
  passkey, **Use a passkey instead** answers with your fingerprint, face or PIN.
- If your admin asks you to change your password while you are doing something else, change it first, then start again.

## Email for password resets {#email}

If your admin has turned email on, you can add an email address in **Settings → Account → Email for password resets**. It is
optional. The app uses it to send you a link if you forget your password, and to tell you about new notes if you ask for that ([design note 34][NOTE34]).

1. Type your address and tap **Save and send a link**. The app asks for your password again.
2. Open the email and its link within 24 hours. The address then shows as confirmed.
3. Until you confirm it, it shows "Not confirmed yet" and gets no reset emails. **Send the link again** if the first one did
   not come.

If you forget your password, tap **Forgot your password?** on the sign-in page and type your user name. If your account has a
confirmed email, a link comes within a few minutes. It works once, for 1 hour. Choosing a new password signs you out on your
other devices and removes your passkeys and links to a sign-in provider. Two-step sign-in still asks for your code.

- Nobody else sees your address. Your admin sees only that you have a confirmed email.
- **Change** or **Remove** it at any time. Removing it needs no email. Without one, your admin can still make you a reset link.
  Changing or removing it also ends reset links already requested for that address. An email may still arrive, but its link
  no longer works.
- The email holds your user name and the link. It holds no health data.
- An email you did not ask for? Ignore it. Your password stays the same. If it happens often, tell your admin.

## Reminders {#reminders}

If your admin has turned reminders on, **Settings → Reminders** can send a notification to your phone or computer at a time you
choose: "Time to log lunch.", "Time to plan tomorrow's meals.", "Time to log your weight." or "Time to prep your meals." ([design note 35][NOTE35]).

!!! warning "Not for low blood sugar"
    Reminders are a convenience. Do not rely on them for low blood sugar; use your CGM's alerts. A notification can come late
    or not at all, for example when the phone is on Do Not Disturb or the server is down.

1. **On an iPhone or iPad**, add the app to your Home Screen first and open it from there: in Safari, tap **Share**, then
   **Add to Home Screen** ([Install the app](install.md)). Notifications do not work in a Safari tab.
2. Tap **Turn on notifications on this device**. Your phone asks whether to allow notifications. Tap **Allow**.
3. Tap **Add a reminder**. Choose what, the time and the days, then **Save reminder**. The time is your phone's time.
4. Tap **Send a test** to see what a reminder looks like.

- Turn it on on each phone or computer you want reminders on. The list at the bottom shows them, with **This device** on the one
  in your hand. **Remove** stops reminders to a device.
- A meal reminder is skipped when you already logged food for that meal today.
- Each reminder comes at most once a day. If the server was off at that time, it does not come late.
- The words never include food names, numbers or anything about your health. Tapping the notification opens the app.
- Turned off notifications by mistake? Allow them again in your phone's or browser's settings for this site.

### In the iPhone app {#reminders-iphone}

The iPhone app has reminders too, with no server. They are the iPhone's own notifications.

1. **Settings → Reminders → Turn on notifications on this iPhone**. Your iPhone asks whether to allow them. Tap **Allow**.
2. Tap **Add a reminder**, choose what, the time and the days, then **Save reminder**.
3. Tap **Send a test**. It comes in a few seconds.

- Reminders set here are for this iPhone only. They are not sent to your server, even when the app is connected to one.
- The time is your iPhone's time, wherever you are.
- A meal reminder is skipped when you already logged food for that meal today. The app plans the next 7 days each time you
  open it or save something, so open it at least once a week.
- Tapping a reminder opens the right screen: Add for a meal, Plan, or Today for your weight.
- Said **Don't Allow** by mistake? Open **Settings** on your iPhone, tap **Notifications**, then **Kidney Health**, and turn on
  **Allow Notifications**. The app's **Open iPhone Settings** button takes you there.
- The warning above stays true here: do not rely on reminders for low blood sugar. Use your CGM's alerts.

## Two-step sign-in

Two-step sign-in means a password alone is not enough to get into your account. After your password, the app asks
for a 6-digit code from an **authenticator app** on your phone, such as Aegis, 2FAS, Google Authenticator,
Microsoft Authenticator, 1Password or Bitwarden. The code changes every 30 seconds and works only once. Someone who
learns your password still cannot sign in. It is off until you turn it on ([design note 17][NOTE17]).

To turn it on:

1. **Settings → Account → Two-step sign-in → Turn on two-step sign-in**. The app asks for your password again.
2. In your authenticator app, add an account and scan the QR code. On the phone you are using, tap
   **Open it in your authenticator app** instead. If neither works, type the key shown under the QR code.
3. Type the 6-digit code the app shows, and tap **Turn on**.
4. The app shows **ten recovery codes**, once. Tap **Download**, or copy them into a password manager, and keep them
   away from your phone. Each one works once instead of a code, if you lose your phone.

Your other devices are signed out, and you sign in on them again with your password and a code. Phone shortcut and
assistant tokens keep working.

- **New phone:** turn two-step sign-in off and on again, and scan the new QR code with the new phone.
- **Lost phone:** sign in with a recovery code, then turn it off and on again with your new phone.
- **Running low on codes:** **Make new recovery codes**. The old ones stop working.
- **No phone and no recovery codes:** ask your admin. They can remove two-step sign-in from your account, and you
  then sign in with your password alone.
- A password reset link from your admin sets a new password but does not sign you in: you still need a code.
- **Admins:** your server can ask every admin to use two-step sign-in. Until you turn it on, Server administration shows only a
  note that sends you here.

## Passkeys

A passkey lets you sign in with your fingerprint, your face or your phone's PIN, with no password and no code to type. The
passkey stays on your phone or computer, and it only works on your own server's address, so nobody can guess it or trick you
into typing it on a fake page ([design note 18][NOTE18]). Your password keeps working too. If you set a new password with a reset
link, your passkeys and links to a sign-in provider are removed, in case someone else added one. Add yours again after you
sign in.

To add one:

1. **Settings → Account → Passkeys**. Give it a name if you like, such as "My phone", and tap **Add a passkey**. The app may ask
   for your password again.
2. Your phone or computer asks to save a passkey. Confirm with your fingerprint, face or PIN.

To sign in with it, tap **Sign in with a passkey** under the sign-in form and confirm on your device. On many phones and
computers you can also tap the user name box: your passkey is listed there, and picking it signs you in.

- Add one on each phone or computer you use. A passkey saved to iCloud Keychain or Google Password Manager also works on your
  other devices signed in to that account; the list then says "synced".
- **Lost or stolen device:** sign in with your password and **Remove** its passkey. If you cannot, ask your admin to remove your
  passkeys.
- Passkeys need your server's name, like `kidney.example.org`. If you open the app by a number address, Settings says so; ask
  your admin.

## Care team {#sharing}

Your **Care team** is family, a caregiver or a dietitian who has their own account on your server. You choose what each person
can see and do, and you can change it or stop it at any time ([design notes 19][NOTE19], [25][NOTE25], [29][NOTE29] and
[37][NOTE37]). Your admin turns the Care team on first ([`SHARING_ENABLED`](../self-hosting/configuration.md#care-team)); until then, Settings says so. **Profile → Open Care team** takes you
there too.

There are four roles. A role is a quick way to set what someone may do:

- A **Viewer** can look at the parts you tick: your food log, lab results, weight and blood pressure, symptoms, activity and
  recovery (from Whoop). They never change anything.
- A **Care helper** can also plan your meals and use your shopping list.
- A **Caregiver** can also log food you ate. They can mark planned food as eaten, and fix or remove eaten food they added
  themselves. They never change food you logged yourself.
- A **Clinician** can look, like a Viewer, and write notes for you. Your admin must turn notes on first. "Clinician" is your
  word for them: the app does not check who someone is.

Two more things are off unless you turn them on for someone: **Use my saved meals** and **Suggest meals and swaps for me**. A
coach or dietitian can be a Viewer who may suggest meals. When the switches match no role, the role says **Custom**.

Nobody on your Care team ever changes your targets, labs, profile, medicines or settings. Nobody changes, removes or moves a low
treatment, whoever logged it. A Caregiver may log a low treatment you had, because writing down what happened is never blocked.
Nothing in the app warns against treating a low.

To add someone:

1. **Settings → Care team → Add someone**. Type their user name on this server, pick a role, check what they can see and pick
   how long: until you stop it, a week, 30 days, 90 days or a year. Tap **Send invite**. The app may ask for your password again.
2. They see your invite in their own **Settings → Care team** and tap **Accept** or **Decline**. Nothing changes until they do.
   Your invite waits 7 days under **Waiting for an answer**, where you can cancel it.
3. If you do not know their user name, open **Make a link instead**, make a link and send it to them. It works once, for 7 days.
   Send it only to them: whoever opens it first can accept it.

They never see your recipes, your food preferences, your AI settings, your keys or your sign-in activity, and they see your saved
meals only if you turn that on. They see the weight in your profile only if you shared weight and blood pressure. If you share your
food log, they also see the note you wrote on each entry.

- **Your Care team** lists each person, their role and what they may do, until when, when they last looked, and what they changed
  in your plan or logged that day. Change the role in the list, or open **What they may see and do** and change one switch.
  Each change is saved at once. **Remove** ends it at once.
- Turning on planning, logging, saved meals or suggestions needs your food log. The app asks first, then shares it.
- Food someone on your Care team added says **Added by** and their name on your Today. You can change or remove it like any
  of your food.
- Your activity shows invites, answers, role and switch changes, once a day that someone changed your plan or logged food, and
  each suggestion.
  Changes sent at the same time are all counted, with one daily entry per helper for planning and one for logging food.
- A share with an end date stops by itself on that day.

**Suggestions from your Care team.** If you turned on **Suggest meals and swaps for me** for someone, their suggestions wait at the
top of your **Plan** tab. Each one shows who sent it, the day and meal, the foods, what it adds to that day against your targets,
and their note. **Add to my plan** adds it as planned food of your own, which you can change like any other. **No thanks** says
no. They see which one you chose, never why. A **swap** says which
planned food it would replace. **Swap it** puts the new food in its place. A suggestion goes away by itself after 14 days. Suggestions never hold a food for
treating a low, and a note about lows, insulin, doses, medicines or lab results cannot be sent. Turning the switch off keeps
what was already sent; removing the person closes them.

**Notes from your Care team.** If someone may write notes for you (a Clinician, or **Write notes for me** turned on), Today
shows a small card when there is a new one, such as "1 new note from Dee". Tap **Read**. You also find them under **Notes from
your Care team** in Settings → Care team and on Visit prep.

- Each note shows who wrote it, when, what it is about (tap it to open that day, or your lab results) and the text.
- Opening a note marks it read. The writer then sees that you read it.
- **Reply** sends an answer to the person who wrote the note. Nobody else sees it. You can change it until they read it, and delete
  it any time.
- **Delete** removes a note for good, for both of you, with your replies to it.
- A note is a message, not a medical record. It never changes your targets, labs, medicines or log. Notes cannot be about lows,
  insulin or doses: talk to your care team about those. For anything urgent, call your care team.
- Only you and the writer see a note. Other people on your Care team do not, and neither does the AI.
- While someone may write notes, your activity shows each part they looked at, once an hour.

**Hear about new notes.** Under **Tell me about new notes** in Settings → Care team, check email, notifications or both. Both start
off, and a checkbox shows only when your server can send that way. You get at most one of each a day. It says that you have a new note
and nothing else: no name and nothing about your health. Email goes to the address you confirmed under
[Email for password resets](#email). If you write notes for someone, the same checks tell you about their replies.

**In the iPhone app.** A Care team lives on a server, so the iPhone app shows yours only when it is paired with your server by a
token **both ways** ([The iPhone app](install.md#with-a-token-both-ways)). Then Today shows new notes, the Plan tab shows
suggestions, and you can read, delete and answer them as in the web app. You choose how to hear about new notes in the web app. **Settings → Care team** lists who is on your Care team
and whose Care team you are on, but you change it in your server's web app. Notes are read from your server each time and are not
kept on the phone. When your server cannot be reached, the app says so. Without a server there is no Care team in the app.

**When you are on someone's Care team**, they are under **Care teams you are on**. **Open** shows their summary page, **Trends**
their charts; **Leave** ends it. Their weight chart uses their dry weight, never yours. If a part cannot load, tap **Retry**.

**Helping someone with meals.** Tap **Plan meals** (or **Log food**, or **Suggest a meal**), or choose their name under
**Planning for** at the top of the Plan tab. A banner says whose food you are changing. **Back to my own plan** takes you back;
your own plan is never mixed with theirs. What you see follows what they allow:

- Pick a day to see what they ate and what is planned. **Add food** searches the foods they can use. If you may log food, choose
  **Planned** or **Eaten**.
- If you may plan: change an amount and tap **Save**, or **Remove** a planned food. **Plan several days** makes a plan that
  follows their targets; look it over, then tap **Add to plan**. **Clear planned days** takes planned food off; eaten food
  and a planned low treatment always stay. Their **shopping list** works like yours; checks stay on your device.
- If you may log food: **Mark eaten** on a planned food, and change or remove eaten food you added.
- If you may use their saved meals: each one has **Add to plan** and **Add as eaten**, and **Plan several days** can use them.
  You never change their saved meals.
- If you may suggest meals: **Suggest a meal** takes a day, a meal, foods and a short note (up to 280 characters). After you
  send it, the app shows how it fits their day. **Suggestions you sent** shows their answers.
- A low treatment says only they change it.
- Helping someone needs a connection to your server. Changes for them never wait on your phone.

**Writing notes for someone.** If they let you write notes, their summary (**Open**) and their **Trends** have **Write a note**.
The day and the part you are looking at are filled in; change or clear them if you like. Write up to 1,000 characters and tap
**Send**. A note about lows, insulin or doses cannot be sent. **Notes**, next to their name, lists what you wrote and whether they
read it. You can change or withdraw a note until they read it; after that, write a new one. This is their personal app, not a
clinic's record: keep your own record as your clinic requires.

## Outside AI apps {#assistant-access}

When your admin turns this on, **Settings → Outside AI apps** makes personal **tokens** for a chat
assistant you connect. A token lets that assistant read your own food log and targets; it cannot change
anything, and it never sees anyone else's data, unless you check **Can also save food and recipes** when you make
it. Then the assistant can also add food to your log and save recipes as saved meals (it still cannot edit or
delete anything). The box is off by default, and a token's choice cannot be changed later: make a new token. The
list says **Read only**, **Read and save**, **Read and tastes** or **Read, save and tastes** for each token, and your
activity lists what an assistant saved.

A second box, **Also let it remember tastes (likes and dislikes)**, is separate and also off by default. Checked, the
assistant can remember that you like a food or a kind of food, want it less often or do not want it, or forget one of
these, after it asks you. It cannot do anything else with that box, and it never changes **Treating a low**. Each
change is listed in your activity, and a food it set shows in **Settings → Meal guidance → Your food preferences** as
"from your assistant", where you can remove or change it.

- Give the token a name (the app or device it is for) and choose when it expires: 30 days, 90 days, 1 year, or **Never (until you remove it)** unless your admin turned that off.
- The token is shown **once**, with **Copy token**. Paste it into the assistant straight away: it is not shown
  again. If it is lost, **Revoke** it and make a new one.
- You can have 5 at a time. **Revoke** ends one at once. Changing your password, a password reset, or your
  account being disabled revokes all of them, and so does an admin who uses **Revoke tokens** on your
  account (your activity says so). That ends your phone shortcut tokens too. If your admin changes how the
  server signs people in, every token ends and you make new ones.
- If an assistant retries a save, it is not saved twice: the app answers the repeat with what was saved the first time.
- If its access ends while a save is waiting, nothing from that save is kept. Food, recipes and tastes already saved stay in the app.
- Treat a token like a password: never send it by text message or email.

## What to do

- [ ] Check **Food data**: do you have shared lookups, or do you need your own USDA key?
- [ ] Look at **Signed-in devices** after you get a new phone, and sign out the old one.
- [ ] Turn on **Two-step sign-in**, and keep the recovery codes somewhere safe.
- [ ] Add a **passkey** on the phone you use most, so signing in is a fingerprint or a glance.
- [ ] If your server has email, add and confirm an **email for password resets**.
- [ ] Never send a key by text message or email to anyone; paste it only into the app.

## If something goes wrong

- **"Key rejected" after Test.** Copy it again, without spaces, and check you used the right service.
- **"Today's shared lookups are used up."** Wait until tomorrow, use the builtin foods and New food, or
  add your own key.
- **No reset email came.** Check your spam folder. The link only goes to a confirmed address, at most 3 times an hour. Or ask
  your admin for a reset link.
- **"Please enter your password again."** This is normal for sensitive actions; enter it and the app
  carries on.
- **"That code is not right."** The codes depend on the phone's clock. Set the phone's date and time to set
  automatically, wait for a new code, and try again. Or type a recovery code.

## Related pages

- [Privacy and your data](privacy.md) · [Optional AI](ai.md) · [Logging food](logging.md)
- For admins: [Users and keys](../self-hosting/users-and-keys.md) · [Configuration](../self-hosting/configuration.md)

## Sources

- [Design note 07: accounts, settings and secrets][NOTE07], sections 4.11, 4.12 and 4.17.
- [Design note 02][NOTE02] (This device); [design note 03][NOTE03] (barcode settings); [design note 04][NOTE04] (AI keys);
  [design note 06][NOTE06] (guidance settings).
- [Design note 19][NOTE19]: read-only sharing. [Design note 25][NOTE25]: the Care team. [Design note 29][NOTE29]: switches,
  the Caregiver, saved meals and suggestions. [Design note 37][NOTE37]: notes from a Clinician on your Care team.
- [USDA FoodData Central API guide][FDC-API]: free keys and rate limits.
- [Design note 34][NOTE34]: password reset by email.
- [Design note 35][NOTE35]: reminders by phone notification.
