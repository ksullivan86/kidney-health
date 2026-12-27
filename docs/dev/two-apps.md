# Two apps, one base: Kidney Health and Feed Me

| | |
|---|---|
| Status | Decided by the owner on 2026-12-08. Started on 2026-12-16 as Feed Me, in `ksullivan86/feed-me`. |
| For | Every person or AI session that works on either app, and the session that builds the general app. |
| Related | [Design note 14, the reuse map](research/14-reuse-map.md): what is kidney-only, what is shared and what to split. Read it before you start. |

## What was decided

There will be a second app: a food and health log for health-minded people in general, not only for people with kidney disease.

* **It gets its own repository.** It starts as a full copy of this one, with its history. Then the kidney parts are taken out.
  It is not a GitHub fork. It is a new private repository with this repository added as the remote `upstream`.
* **It is called Feed Me.** The owner chose the name and the repository `ksullivan86/feed-me` on 2026-12-16. Its iPhone bundle
  ID is `io.github.ksullivan86.feedme`. That repository held an older family-planner copy by mistake; it is kept on the branch
  `yuvomi-archive`. The family app is Kitchen Wall. This page still says "the general app" for Feed Me.
* **Both apps keep the same base.** They have the same structure, the same rules and the same fixes, so either is easy to build
  and maintain. The rules below keep them in step.

## How the two stay in step

1. **Kidney Health is the base.** Shared work is done here first, then merged into the general app. Shared work is anything both
   apps need:
   * security, sign-in, the server and the database;
   * the food log, food search, barcodes, recipes and plans;
   * diabetes support, sync, the iPhone app and offline use;
   * AI, the plugin system, scale support and the disk-write settings.
2. **Only general-app work stays in the general app.** That is its name and branding, its general rule pack, and plugins only it
   has.
3. **The general app merges `upstream/main` after every Kidney Health release,** and at least once a month. Its CHANGELOG says
   which Kidney Health version it includes.
   Both apps have the same version number from 0.47.0 on (the owner's choice, 26 December 2026). They are released together. If
   only one app has something new, the other skips that number.
   A schema step that only one app needs is an empty step with the same number in the other, so the numbers never drift apart.
4. **The general app has its own short handbook.** Its pages are listed in `GENERAL_PAGES` in `app/guidance/topics.py`. A page
   added or removed there needs the same change in that list. The app leaves out links to pages the list does not have.
5. **The general app lists what it removed or changed from the base in `UPSTREAM.md`.** Merges then stay mechanical. When Kidney
   Health changes a file the general app removed, the merge stops with a conflict. Keep the file removed, then ask whether the
   change was a shared fix that belongs somewhere the general app still has. If it was, carry it over in the same merge.
6. **A shared fix found in the general app goes back to the base.** Make it here too, in the same session, or open a pull request
   here with it. Never leave a shared fix in one app only.
7. **Audits cover both apps.** Every audit of Kidney Health also checks the general app for the same problem, and every audit of
   the general app also checks Kidney Health. The report names both and says what was found in each. A fix in shared code is made
   here and merged down. A fix in general-only code stays there.
8. **The rules are the same.** The general app's `CLAUDE.md` starts as a copy of this repository's. It keeps every rule on health
   data, safety, security, privacy, parity, tests, migrations and plain writing. It may add rules, but it never drops one.

## What carries over, and what comes out

Design note 14 has the details, with file and line references. In short:

* **Carries over unchanged:**
  * accounts, sign-in, passkeys, sharing and the care team;
  * settings, secrets, the audit log, export and import, and account deletion;
  * the food database, search, barcodes and USDA and Open Food Facts;
  * the log, saved meals, plans, recipes and the shopping list;
  * weight and blood pressure;
  * AI, MCP and the assistant tokens;
  * offline use, the iPhone app, Apple Health sync, the safety copy and the app lock;
  * the deployment files and every security check.
* **Diabetes carries over with all of its rules,** listed in the next section.
* **Comes out:** everything that exists only for kidney disease:
  * CKD stage and dialysis;
  * kidney function and eGFR;
  * the kidney lab results: potassium, phosphate, albumin, urine albumin-to-creatinine ratio, creatinine and cystatin C;
  * the renal targets and the kidney rating;
  * the phosphate-additive scan;
  * the kidney guidance constants, the kidney AI prompts and the kidney handbook pages.

  Keep the lab results a person with diabetes uses, such as HbA1c.
* **How to take it out:** follow note 14, section 2.2. Replace the kidney rule pack (`app/rules_kidney.py`) with a general pack,
  and move the kidney fields of the profile behind the pack. That is cleaner than deleting code in many places, and the later
  merges conflict less.

## Safety rules that travel with every piece

These rules hold in both apps and in every plugin. They are on by default, and no setting turns them off. People with type 1
diabetes will use the general app too.

* **No insulin or medicine dosing, anywhere.** The app never calculates, suggests or adjusts an amount of any medicine, insulin or
  peptide. The AI is never given a dosing task, and its guard blocks one.
* **Never block, delay or warn against treating a low.** Carbohydrate taken to treat a low gets no warning, online or offline.
  Low-treatment text never goes to an AI.
* **Every clinical number has a cited source,** or is labelled as the project's own choice.
* **The safety tests travel.** `python -m pytest -m safety` (44 test files today) must pass in the general app. Only cases that
  test a kidney-only feature may go, and `UPSTREAM.md` names each one that does.

## New work: build it in the base so both apps get it

### A plugin system

The owner wants plugins, for example to log peptides or other things.

* **What a plugin can add:** a kind of thing to log, with its fields, units, a screen, export and import, and optional reminders.
  The kidney pack could itself become a plugin later.
* **Plugins are part of the app's own code.** They are reviewed and shipped in the repository. Nothing is downloaded or run
  from elsewhere: no network from the browser, the strict CSP and no inline scripts all still hold.
* **A person or the server's admin turns each plugin on in Settings.** A plugin that is off adds no screen, route or table.
* **A plugin follows every server rule:**
  * every route needs `current_user`, and every query is scoped by `user.id`;
  * someone else's data answers 404;
  * migrations are append-only;
  * its data is in the export and goes with account deletion;
  * it has tests, and JavaScript twins have vectors.
* **Write a short design note first.** It should cover what a plugin can and cannot do, how its data is stored, and how a plugin
  that is turned off stays fully off.

**The peptide plugin records; it does not advise.** It stores what the person took, as they enter it: name, amount, unit, time,
and optionally the injection site. It must never have:
* a dose, dilution or mixing calculator, which is common in other peptide apps;
* a suggested amount or schedule;
* an AI answer about how much to take.

A reminder, if the person sets one, only says it is time to log and never states an amount. Many peptides are not approved
medicines. The app makes no claim about them.

### A Bluetooth or Wi-Fi kitchen scale

Weigh the food, and the grams fill in on their own.

* **A family shares one scale.** Several people may weigh at about the same time, and Bluetooth scales usually take one
  connection at a time. So, with a server, one always-on bridge holds the scale's connection and sends the live weight to the
  server. That can be an ESP32 board running ESPHome, or a Wi-Fi scale. Every person sees it in their own app and taps to use it
  in their own log. The iPhone app on its own connects only while its person is weighing, then lets go. The roadmap item has
  the details: taking turns, and keeping one plate out of two people's logs.
* **The first choice is the Half Decent Scale.** Its maker publishes the Bluetooth protocol. The roadmap item "A kitchen scale
  that fills in the grams" has what the 2026-12-08 check found.
* **Bluetooth goes through the iPhone app, using Core Bluetooth.** Safari and the iPhone's web view have no Web Bluetooth.
  * Many kitchen scales use their own Bluetooth formats. Find one or two models whose format is documented or well known, and
    ask the owner before buying or building for one.
  * The standard Bluetooth weight-scale service is meant for body scales.
* **Wi-Fi stays on the home network.** For example, a scale built with ESPHome, or one that Home Assistant can read, sends its
  reading to the server.
  * It uses a device token that may only send scale readings, like the existing narrow device tokens.
  * There is no vendor cloud by default. Any outbound call goes through the SSRF-checked transport.
* **The person stays in control.** The screen shows the live weight and waits for a steady reading. The person taps to use it.
  Nothing is saved without them, and a missing reading is never taken as zero.

### Disk writes and resources you can adjust

This matters on small machines and SD cards, and it saves battery on the phone.

* **Today:**
  * The server's SQLite database runs in WAL mode with SQLite's default sync setting, so every save waits for the disk.
  * `secure_delete` is `FAST`.
  * None of this can be changed in settings.
  * The iPhone app stores long lists in parts of 500 rows. With a large log, it makes its safety copy every few minutes and
    when the app goes to the background.
* **First measure:** count the disk writes on a normal day of logging, on the server and on the phone.
* **Then add settings in the settings registry** for what turns out to matter. Candidates:
  * the sync setting (`FULL` or `NORMAL` in WAL mode);
  * the size at which the WAL is checkpointed;
  * how often daily housekeeping runs;
  * how long activity and audit entries are kept;
  * how often the phone makes its safety copy.
* **The defaults stay the safe ones.** The settings page says what each choice risks. For example, `NORMAL` can lose the last
  few seconds of saves if the power fails, but never corrupts the file.

### iPad and Mac

* **A proper iPad app:**
  * add iPad to the project's device family;
  * support every orientation and split view, which Apple requires;
  * add the iPad icon sizes;
  * check every screen on a larger display.
* **The Mac:** offer the iPad app on Apple-silicon Macs. There is no Apple Health on the Mac, so Health sync is off there. The
  on-device AI, the Keychain and the app lock still work.
* Do it in the base, so both apps get it.
* **Built (2026-12-19):** both device families, every iPad orientation, the app's words name the device (`DeviceName.swift`),
  and CI runs the simulator tests on an iPad too. The one universal 1024 px icon covers iPad. The web screens already use the
  wide layout at iPad sizes. Still to do: words on the web pages that say "this iPhone" when the app runs on an iPad.

## Starting the general app

1. **The owner chooses** the app's name, the repository's name and the iPhone bundle ID. The owner creates the empty private
   repository. An AI session cannot create one.
2. **Copy this repository with its history.** Clone Kidney Health, add the new repository as `origin`, keep Kidney Health as
   `upstream`, and push.
3. **Change `app/brand.py` and `app/static/js/engine/brand.js` before the first start.** The new app is a new product, so its
   cookie names, token prefixes and database file name are its own. `tests/test_brand.py` pins them, so update its values.
4. **Write `UPSTREAM.md`** (rule 4) and copy `CLAUDE.md`, adding this page's rules.
5. **Build the general rule pack, then take out the kidney parts.** After each step, `python -m pytest`,
   `python -m pytest -m safety` and `node tests/js/run_vectors.mjs` must pass.
6. **Set up CI:**
   * Keep the repository's workflow rules: `permissions: {}`, SHA-pinned actions and `persist-credentials: false`.
   * The repository is private, so the iPhone build and TestFlight run on the owner's own Mac runner, not on GitHub's Mac. Only
     the private repository uses that runner. Kidney Health is public and must never use a self-hosted runner.
   * The App Store Connect key can be the same team key Kidney Health uses. It stays in the owner's secret store and is never
     written in the repository.
7. **Ask the owner before anything clinical.** Ask also which plugins and which scale come first.

## Open decisions for the owner

* The general app's name, repository name and bundle ID.
* The licence. The code is PolyForm Noncommercial. That is fine for personal and family use, but selling the app needs the owner
  to relicense first (note 14, risk 8).
* Which plugins come first, after peptides.
* Which scale or scales to support.
