# 58 · iCloud sync without a server

| | |
|---|---|
| Status | Built 2026-12-24, both apps. Waits for the iCloud capability on the App IDs. Not yet run against the real iCloud. |
| Owner's words | "do everything on the roadmap" and "sync as much as you can" (2026-12-24) |
| Builds on | [Note 39](39-iphone-app-with-a-server.md): row IDs, versions, conflict cards |

## What Apple allows

* The [Developer Program License Agreement](https://developer.apple.com/support/terms/apple-developer-program-license-agreement/)
  (Program Requirements, "Content and Privacy", "Legal and Other Requirements"; read 2026-12-24) says iCloud and CloudKit may not be used
  "to create, receive, maintain or transmit any sensitive, individually-identifiable health information". It applies to TestFlight too.
* [App Review Guideline 5.1.3 (ii)](https://developer.apple.com/app-store/review/guidelines/#health-and-health-research) says apps
  "may not store personal health information in iCloud".

So weight, blood pressure, labs, symptoms, the profile, targets and entries that treated a low never go. A food log is not named by
either rule. It is a grey area, and the owner chose to sync it. Apple could read its rule more strictly at a review.

Apple Health syncs through iCloud itself. Weight and blood pressure saved there already reach the app on each device.

## Decisions

* **A treated low is held back whole.** Sent without its mark, the other device would count it like any food and could warn about it.
  An entry marked later is taken out of iCloud and stays on the device that marked it.
* **One sync at a time.** A paired server keeps everything in step, health readings too, so iCloud sync rests while one is paired.
* **The server sync's rules decide.** The same code compares versions and makes the cards. Nothing is overwritten silently.
* **Plain CloudKit calls, not CKSyncEngine.** The page already has a queue, versions and conflicts. CKSyncEngine also needs push
  notifications. The app syncs when it opens, after a change, and every 15 minutes while open.
* **A delete keeps an empty record**, saved on a version like any change. CloudKit's own delete cannot be made on a version.
* **An absent row is never a delete.** A device deletes only what is marked deleted, so a new or erased copy cannot empty a log.
* **Encrypted fields.** Content is in `encryptedValues`. Apple holds the keys unless the person turns on Advanced Data Protection.
  Apple can see that a record exists, whether it is a food, meal or entry, and when it was saved.
* **USDA and Open Food Facts foods** travel inside the entries and meals that use them.

## Left for later

Pantry, shopping lists and meal prep; weight and blood pressure through Apple Health; background sync.

## Turning it on

The iCloud capability and a container `iCloud.<bundle ID>` on the App ID, `ios/cloudkit-schema.ckdb` imported and deployed to Production,
then the entitlement and `KHICloudContainer` in Info.plist. Adding the entitlement first would stop TestFlight builds from signing.
