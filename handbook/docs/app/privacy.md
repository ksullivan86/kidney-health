---
title: Privacy and your data
description: "What the app stores, who can see it, what leaves the server, and how to export or delete your data."
slug: privacy
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [NOTE01, NOTE02, NOTE03, NOTE04, NOTE31, NOTE07, ARCH, GDPR, NOTE34, NOTE24, NOTE27, NOTE28, NOTE30, NOTE33, NOTE35, NOTE58]
---

# Privacy and your data

Your food log is health information. The app keeps it on one server that your admin runs, not in a
company's cloud, and it sends nothing out unless a feature that needs the internet is switched on
([design note 07][NOTE07]). This page says what is stored, who can see it, and how to take it with you
or delete it.

## What is stored, and where

| What | Where | Notes |
|---|---|---|
| Your account: user name, display name, password **hash** | server | the password itself is never stored |
| Profile, targets and lab results | server | |
| Your journal and symptoms (notes, mood, energy, sleep, symptoms, the date, how bad) | server | in your export; never sent to an AI provider or to an assistant |
| Weights and blood pressure readings you write down (the number, the date and time, when you took it, your note), and the alarm and goal you set | server | in your export; never in a log or the activity list, and never sent to an AI provider or to an assistant ([Weight and blood pressure](weight-and-blood-pressure.md)) |
| Your pantry: what is in your cupboard, fridge and freezer, and the address of your Grocy or Tandoor if you linked one | server | in your export, without the Grocy or Tandoor key ([Keep track of your pantry](logging.md#keep-track-of-your-pantry)) |
| A household's shared pantry and batches: everyone in the household sees and changes them. Your log, profile, labs and own foods stay yours | server | the items you added are in your export ([Share the pantry with your household](logging.md#share-the-pantry-with-your-household)) |
| Where a location of your household is, if someone saves it: rounded to about 100 meters | server | only people in the household can read it, and **Forget place** removes it. Where **you** are stays on your phone ([More than one location](logging.md#more-than-one-location)) |
| Every log entry, your own foods, saved meals, your food preferences (More like this, Less often, Not for me) | server | what the app learns from your log is worked out each time and not stored and never sent to an AI; the foods and groups you marked yourself go to meal ideas and Ask only if you use them ([Optional AI](ai.md)) |
| Settings, and your own API keys **encrypted** | server | keys are write-only ([Settings and keys](settings-and-keys.md)) |
| Your activity: sign-ins, password and key changes, exports | server | kept for 365 days by default |
| AI requests and answers, if you use AI | server | by default only the time, feature, AI and outcome; your admin can keep the text for some days; you can delete it ([Optional AI](ai.md)) |
| The app's own files, and the handbook pages you opened | your phone | for opening without a connection; the same for everyone, so signing out keeps them and **Clear offline data on this device** removes them |
| A copy of your recent days, your profile, the foods this phone has seen, and entries and changes waiting to sync | your phone (only for you) | removed when you sign out or tap **Clear offline data on this device** ([design note 02][NOTE02]) |
| Photos of a barcode or a label | your phone only | a barcode photo is read on the phone and never uploaded; a label photo is sent only if you ask AI to read it, and the server never keeps it ([Barcodes and label photos](barcode-and-photo.md)) |

## Who can see it

- **You**, after signing in.
- **Other people on the same server cannot.** Every request is checked against your account, and asking
  for someone else's entry gives "not found" ([architecture contract][ARCH]).
- **Your name and user name** are the exception. People in a household on the same server see them in the list of who they can invite, with nothing
  about your health. The admin can turn the list off.
- **The admin** manages accounts but has **no screen to read your log** and no button to "become" you
  in the app ([design note 07][NOTE07]). Two honest limits:
    - The admin runs the server, so they can technically open the database file and any backup. Use a
      server run by someone you trust.
    - An admin can issue a password-reset link for your account and so could sign in as you. It cannot
      be done quietly: your devices are signed out, you see "Your password was reset by an admin on …"
      when you next sign in, and it shows in your activity.
- **Your email**, if you add one for password resets or new notes, is seen only by you. The admin sees only whether you confirmed one. The
  emails hold your user name and a link, never health data ([design note 34][NOTE34]).
- **Backups** made by the admin contain everyone's data until they expire.

!!! warning "If the app says “No sign-in”"
    A red banner, "No sign-in: anyone who can open this page can see and change this data", means the
    server runs without accounts. That is meant for one person on a trusted home network only. Do not
    share that server with anyone else ([design note 07][NOTE07]).

## What leaves the server

Nothing, unless a feature that needs the internet is switched on. Your admin turns each one on for the server, and most
also wait until you set them up or agree ([design note 01][NOTE01]):

| Feature | What is sent | To |
|---|---|---|
| USDA search | your search words | USDA FoodData Central |
| Barcode lookups | the barcode digits only; Open Food Facts only after **you** agreed in **Settings → Food data** | Open Food Facts and USDA ([design note 03][NOTE03]) |
| AI ideas and photos (you must opt in and agree to each destination) | stage, targets, today's totals, candidate foods, the text or photo you send; never your name, weight or exact age. Before a cloud AI gets your text, names, places, dates and record numbers in it are replaced with labels ([design note 31][NOTE31]) | the AI provider your admin set up, or your own ([design note 04][NOTE04]) |
| Speaking to **Ask** (you agree first) | one recording, up to a minute; it is turned into text and not kept | the speech-to-text server your admin set up ([Optional AI](ai.md#talking-to-ask-optional)) |
| Breached-password check | 5 characters of a scrambled form of your new password, never the password | Have I Been Pwned |
| Sign in with Google or another provider | the one-time sign-in code; the provider knows you signed in | that provider ([design note 24][NOTE24]) |
| Email for password resets and new notes | a link, and your user name for a password reset; never health data | your admin's mail server, then your email provider ([design note 34][NOTE34]) |
| Withings or Whoop, after you connect it | nothing about you; the server fetches your readings | Withings or Whoop ([design note 27][NOTE27]; [design note 28][NOTE28]) |
| **Send** to your shopping list app | each food's name and amount | your own Grocy, KitchenOwl or Mealie ([design note 30][NOTE30]) |
| **Open in Instacart** | each food's name and amount, after you check the list | Instacart ([design note 33][NOTE33]) |
| A recipe from a web page | a request for the link you pasted | that web site |
| Reminders and new notes on your phone or computer | one encrypted message such as "Time to log lunch." or "You have a new note.", no health data | your device's push service: Apple, Google, Mozilla or Microsoft ([design note 35][NOTE35]) |
| iCloud sync on the iPhone app, after you turn it on | your food log, foods, saved meals, recipes, pantry, shopping lists, meal prep, **Journal** notes and settings, encrypted; never weight, blood pressure, lab results, symptoms, your profile or goals | your own iCloud; Apple holds the key unless you turn on Advanced Data Protection ([design note 58][NOTE58]) |

The handbook (**Learn**) loads nothing from the internet either.

## Take your data with you

- **Trends → Export CSV** saves every entry for the days on screen, for your dietitian
  ([Reports for your care team](reports-for-your-team.md)).
- **Settings → Account → Your data → Export my data (.zip)** downloads one file with everything you
  entered: profile, settings, every entry, your foods, saved meals, lab results, symptoms, food preferences, your
  pantry, AI history and activity, as JSON and CSV, plus a `README.txt` that explains the files. No passwords,
  sessions or keys are included. You may need to enter your password again first
  ([design note 07][NOTE07]).
- **Settings → Account → Your data → Import from a file** brings an export back into your account, for
  example on a new server. See the next section.

## Move to another server

1. On the old server, press **Export my data (.zip)**. The `.zip` holds `export.json`, which is what the new
   server needs, and CSV files, which are for reading in a spreadsheet. You do not need to open it.
2. On the new server, sign in (you need an account there first), then go to **Settings → Account → Your
   data → Import from a file** and choose the `.zip` itself. The app opens it on your device, reads only
   `export.json` out of it, and never sends the `.zip` anywhere. Your password is asked for again. If the
   app says your browser cannot open a `.zip` (an older browser), open the `.zip` on your device and choose the
   `export.json` inside it instead; that works everywhere.
3. The app first shows what would happen and changes nothing: what would be added, what is already there
   and left out, and any items it cannot match (each listed with the reason). A food that is not in the
   file and is not one of the app's built-in foods is listed, never guessed. A saved meal that loses a
   food this way says so in its note, so its totals do not look complete.
4. Press **Import**. Everything is added, or nothing is. While it runs, the file, choices and **Cancel**
   wait for the answer. A write already sent cannot be cancelled. If the answer fails, your file and
   choices stay here; check your data before trying again.

What comes across: your log entries, the foods you made, saved meals, lab results, symptoms, food preferences, your
pantry, and the USDA and Open Food Facts foods you used (kept as your own copies if the new server does not have
them, with their licence note). The numbers of an entry are worked out again from its food and amount, as
for any entry you log. A pantry item whose food cannot be matched comes across without its food, and is listed.

What does not come across, even if a file has it: your password and sign-in sessions, assistant tokens and
every key, your AI history and the AI providers you agreed to, and your Open Food Facts choice. You agree
to those again on the new server. Your links to Grocy and Tandoor do not come across either: link them again on the new
server. Pantry items you brought in from Grocy lose their tie to it, so a later **Bring in from Grocy** adds them again
rather than updating them.
Shopping lists, batches and meal prep are in the export but do not come across: make them again on the new server.

Two boxes, both off at first:

- **Add to my existing data.** A new account is empty, so you do not need it. If the account already has
  entries, foods, saved meals, lab results, symptoms or pantry items, the import is refused unless you tick it; then anything that
  is already there is left out, so importing the same file twice adds nothing.
- **Also replace my profile, targets and settings.** Your profile, food targets and meal-guidance
  settings are replaced by the ones in the file. They stay off by default because targets are best set
  with your kidney team, and you may already have set them on this server. Check them in **Profile**
  afterwards.

An import is limited to 16 MiB (years of entries) and to 20 tries an hour. It adds one line, "Data
imported", to your activity list.

## Delete your account

1. Export your data first if you may want it later.
2. **Settings → Account → Your data → Delete my account**.
3. Read the list of what will be deleted, enter your password and type `DELETE`.
4. Everything linked to your account is removed from the live database at once, including AI history.

The iPhone app has no account to delete. To remove everything from the phone, use **Settings → This device → Start over with an
empty log**, and tap **Remove them** when the app asks about your token and keys. Start over keeps your safety copies in the
Files app, under On My iPhone; delete them there. If you use iCloud sync, first tap **Delete the iCloud copy** in
**Settings → This device → iCloud**. Data on your own server is deleted there, in the web app.

Limits: the last admin cannot delete their own account until someone else is an admin. Copies in the
admin's backups remain until those backups expire. The automatic backup made when a server upgrades to
v0.3 is deleted 30 days after the upgrade ([design note 07][NOTE07]).

## Signing out

**Sign out** ends your session and clears the app's stored data on that device. If entries are still
waiting to sync, the app asks first (**Try to sync now**, **Stay signed in** or **Sign out and lose
them**), because they would be lost ([design note 02][NOTE02]).

## What to do

- [ ] Use a long password that you use nowhere else (a password manager helps).
- [ ] Lock your phone with a code or fingerprint; the installed app stays signed in for up to 30 days.
- [ ] Sign out on shared or borrowed devices.
- [ ] Check **Settings → Account → Signed-in devices** now and then.
- [ ] Ask your admin how backups are kept and encrypted.

## Privacy law, in short

In the EU, data protection law (GDPR) does not apply to a purely personal or household activity, such as
a family running a server for itself. A server offered to other people is different: health data is a
special category there, and people have rights to see, export and erase their data
([GDPR][GDPR], Articles 2, 9, 15, 17 and 20). The export and delete features are built with that in mind.
This is not legal advice.

## Related pages

- [Settings and keys](settings-and-keys.md) · [Optional AI](ai.md) · [Install the app](install.md)
- For admins: [Security](../self-hosting/security.md) · [Backups](../self-hosting/backups.md)

## Sources

- [Design note 07: accounts, settings and secrets][NOTE07], sections 4.5, 4.13–4.15 and the security review.
- [Design note 01][NOTE01] (outbound traffic); [design note 02][NOTE02] (data on the phone);
  [design note 03][NOTE03] (barcodes); [design note 04][NOTE04] (AI payload); [design note 31][NOTE31] (the privacy filter).
- [Project architecture contract][ARCH]: every query scoped to the signed-in person.
- [EU General Data Protection Regulation][GDPR].
