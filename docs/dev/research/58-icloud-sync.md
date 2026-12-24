# 58 · iCloud sync without a server

| | |
|---|---|
| Status | Built 2026-12-24, both apps. Waits for the iCloud capability on the App IDs. Not yet run against the real iCloud. |
| Owner's words | "do everything on the roadmap", "sync as much as you can", "symptoms - is the journal in feedme, that should sync right?" and "make sure all the settings sync" (2026-12-24) |
| Builds on | [Note 39](39-iphone-app-with-a-server.md): row IDs, versions, conflict cards |

## What Apple allows

* The [Developer Program License Agreement](https://developer.apple.com/support/terms/apple-developer-program-license-agreement/)
  (Program Requirements, "Content and Privacy", "Legal and Other Requirements"; read 2026-12-24) says iCloud and CloudKit may not be used
  "to create, receive, maintain or transmit any sensitive, individually-identifiable health information". It applies to TestFlight too.
* [App Review Guideline 5.1.3 (ii)](https://developer.apple.com/app-store/review/guidelines/#health-and-health-research) says apps
  "may not store personal health information in iCloud".

So weight, blood pressure, labs, symptoms, the profile, targets and entries that treated a low never go. A food log is not named by
either rule. It is a grey area, and the owner chose to sync it. Apple could read its rule more strictly at a review.

The Journal holds two things. Its notes are the person's own words, like the note on a food, so they go (the same grey area).
Symptoms are health information. Mood and sleep are too: Apple Health has a data type for each. Energy is kept with them. A note turned
into one of these leaves iCloud and stays on the device where it was changed.

| Settings that go | Settings that stay on each device |
|---|---|
| Units, theme, the order of Today's cards, camera first, reading answers aloud | Weight alarm, blood pressure goal, carbs that treat a low, "No grapefruit" (it tells of a medicine) |
| How I eat, other meal guidance choices, food likes, "OK to repeat", "Not this meal" | The profile's health answers and the targets |
| AI choices and tastes, Open Food Facts consent | AI and USDA keys, passwords, the server's address, the app lock |
| Name, first day of the week, how amounts are marked | Reminders, so one does not ring everywhere, and what an iPhone or iPad itself asks: camera, notifications, Health |

Apple Health syncs through iCloud itself. Weight and blood pressure saved there already reach the app on each device.

## Decisions

* **A treated low is held back whole.** Sent without its mark, the other device would count it like any food and could warn about it.
  An entry marked later is taken out of iCloud and stays on the device that marked it.
* **One sync at a time.** A paired server keeps everything in step, health readings too, so iCloud sync rests while one is paired.
* **The server sync's rules decide.** The same code compares versions and makes the cards. Nothing is overwritten silently.
* **Settings merge one by one, and the last change wins.** A question about a theme would be a nuisance. A device that joins takes what
  iCloud has and adds what only it had set.
* **Plain CloudKit calls, not CKSyncEngine.** The page already has a queue, versions and conflicts. CKSyncEngine also needs push
  notifications. The app syncs when it opens, after a change, and every 15 minutes while open.
* **A delete keeps an empty record**, saved on a version like any change. CloudKit's own delete cannot be made on a version.
* **An absent row is never a delete.** A device deletes only what is marked deleted, so a new or erased copy cannot empty a log.
* **Encrypted fields.** Content is in `encryptedValues`. Apple holds the keys unless the person turns on Advanced Data Protection.
  Apple can see that a record exists, whether it is a food, meal, entry, note or the settings, and when it was saved.
* **USDA and Open Food Facts foods** travel inside the entries and meals that use them.

## Left for later

Pantry, shopping lists and meal prep; mood, sleep, weight and blood pressure through Apple Health; background sync.

## Turning it on

The iCloud capability and a container `iCloud.<bundle ID>` on the App ID, `ios/cloudkit-schema.ckdb` imported and deployed to Production,
then the entitlement and `KHICloudContainer` in Info.plist. Adding the entitlement first would stop TestFlight builds from signing.
