# Roadmap: work the specifications defer to a later version

One line per item, with the specification that defers it (the design notes are in
[`docs/dev/research/`](dev/research/)). Items leave this list when they ship (move them to
[CHANGELOG.md](../CHANGELOG.md)) or when the owner drops them. Each feature owner appends to its own
section. Last reviewed for the v0.30.0 release (2026-12-20).

## First: daily logging you can trust (the owner, 2026-10-29)

An outside review of the code on 2026-10-29 found three bugs. The owner's order for the work after it: make daily logging and
recovery trustworthy before more AI or native-app features.

1. **A reliability milestone.** Fixed: Today kept showing the previous day's food when a day failed to load; saved meals showed
   unknown potassium or phosphorus as 0; a fitted 100-serving recipe could not be saved. `tools/e2e/reliability.py` makes each one
   happen in Chromium, and so are a slow day load followed by a quick date change, and a failed save with its retry on the entry
   sheet. Done: the other screens that save are tested the same way (Plan's saved meal editor and "Add to a day", Labs,
   Profile, the weight and blood pressure sheets, and a slow day on the weight card). That found three more bugs, now fixed:
   an error message hidden under an open sheet, Labs drawing an older answer, and the weight card showing another day's
   weights while a day loads. `tools/e2e/profile_reliability.py` checks that suggested targets that arrive late never replace
   entries changed while they loaded. Adding a recipe to a day is checked against what the server stores, for one and two
   servings and after a failed try.
2. **Done: unknown, zero and partial, the same on every screen.** Today, Trends, saved meals and the Add tab's shortcuts say
   "not listed" and "≥". So do the "Add a saved meal" sheet, the New/Edit saved-meal preview, the meals in What fits now and
   the day plan, AI meal ideas (`unknown` next to each meal's `totals`), the swap ideas and low treatments (a `null` difference,
   "potassium not listed") and the Fit to my targets sheet ("≥" on a grey row, "at least" in each change line).
3. **Backup and restore that a person can find and follow.** Done: Server administration shows the last backup and a reminder
   after 7 days (`BACKUP_REMINDER_DAYS`) with the restore link, `tests/test_restore_roundtrip.py` restores a backup into an empty
   server in CI, and a backup job outside the app ends with `python -m app.admin record-backup` so the reminder sees it.
4. **Real phones and assistive tech as a release step.** Done: step 2 of the release process in
   [`maintainers.md`](maintainers.md#release-process) is a gate (iPhone offline, large text, keyboard only, VoiceOver, TalkBack),
   and the release pull request says who checked each line on what device.

## Next (reviewed 2026-11-07)

The owner's order from 2026-10-31 has shipped (0.16 to 0.22), and so have the reliability and audit passes (0.22.1 to 0.22.3)
and password reset by email (0.23.0). Candidates, for the owner to choose:

* ~~Reminders by phone notification~~: shipped in 0.24.0 (note 35). Waiting on tests on a real iPhone and Android phone.
* **Reading a lab PDF's own text** instead of drawing each page as a photo: shipped in 0.24.0
  ([note 36](dev/research/36-lab-pdf-text.md)). Left for the owner: a live run on real portal PDFs and the local model.
* **A name detector on top of the privacy filter** (adds packages and a model to the image; the owner's choice): "Privacy
  tiers" below. Small to medium.
* **Clinician accounts with notes, phase 2**: replies, notifications by email or Web Push, attachments ("Ideas from the owner"
  below). Phase 1 is built.
* **Kroger next to Instacart**: checked 2026-11-12 and not recommended for now. Kroger has no list link; its Cart API puts exact
  products into the person's own Kroger cart after they sign in, so each food needs a product search and a pick, the searches and
  the cart are tied to their loyalty account, and the server would hold a long-lived token for it. The owner would register a
  developer app and publish a privacy policy. Medium to large. Sources: developer.kroger.com (Cart, Products and Locations
  APIs, acceptable use, terms of 2019-04-09).

Waiting on the owner: an Instacart key; reminders tried on a real iPhone (from the Home Screen) and an Android phone; the iPhone app on a real iPhone (the TestFlight workflow is built; the owner adds the App Store Connect key and runs it, steps in
[`ios/README.md`](../ios/README.md#putting-it-on-an-iphone-testflight), [note 15](dev/research/15-native-ios-app.md)); runs with real files (list
apps, a Health export, lab PDFs on the local model); the clinician review below.

## Clinical review (before the draft banners can go)

* Clinician review of every open decision indexed at the top of [`handbook/REVIEW.md`](../handbook/REVIEW.md) ("Open clinical decisions": emergency tiers and red flags, glucose and CGM goals, food targets and the app's numbers, the remaining sections), each decision recorded there with the reviewer's name and date and the pages changed to match; then the sign-off of the pages it unblocks (`status: reviewed`, `reviewed_by`, `reviewed_on`) — note 08 §4.9 and §7 Phase 4; ARCHITECTURE.md v0.3 decision 11. The reviewers per section are listed in [`handbook/README.md`](../handbook/README.md#clinical-review-and-sign-off).
* The app-side rules waiting for the same review are listed under their features below (targets: note 05 C10; guidance: note 06 §5/§8; potassium additives: note 03 R5).

## Accounts, sign-in and secrets (note 07)

* ~~OIDC sign-in (Authelia, Authentik, Keycloak, Kanidm, Pocket ID)~~ — built, not yet released ([note 24](dev/research/24-oidc-sign-in.md), [`accounts.md`](accounts.md#sign-in-with-authentik-google-or-another-provider)): one provider per server (setup steps for Authentik and Google; tested with a fake provider, not yet with a real one), the project's own PKCE and ID token code on `cryptography` (no new dependency), off until the admin sets it. Still later: several providers at once, hiding the password form (`OIDC_ONLY`), signing out at the provider too, and asking the provider for a second factor (`amr`/`acr`) — note 24 §12.
* A second factor for local sign-in: one-time codes (TOTP) shipped in 0.9.0 ([note 17](dev/research/17-two-step-sign-in.md)), and so did requiring them for admins. Passkeys shipped in 0.9.0 as an extra way in, with the password kept ([note 18](dev/research/18-passkeys.md)). Using a passkey instead of retyping the password is built too. Still later: accounts with passkeys only; with a second factor the 8-character password minimum becomes acceptable — note 07 §3.1, §6 "Later (v0.4)" and §8 risk R3.
* ~~Optional SMTP for self-service password resets~~ — shipped in 0.23.0 ([note 34](dev/research/34-password-reset-by-email.md), [`accounts.md`](accounts.md#password-reset-by-email), schema step 34): a person adds and confirms an email in Settings → Account, then "Forgot your password?" on the sign-in page emails a reset link for 1 hour. Off until the admin sets `EMAIL_ENABLED` and the mail server. An admin's reset link still works as before.
* ~~Read-only sharing with a caregiver or dietitian~~ — shipped in 0.10.0 ([note 19](dev/research/19-sharing.md), [`accounts.md`](accounts.md#sharing-with-a-caregiver)): share links, four areas, the Visit prep page read-only, off until the admin turns it on. An end date for a share and shared Trends charts are built too (schema step 25).
* ~~Care team: invite by user name, and a Care helper who plans meals~~ — built ([note 25](dev/research/25-care-team.md), [`accounts.md`](accounts.md#care-team), schema step 27). The rest is built too: per-person switches, a Caregiver who logs eaten food, saved meals for helpers and meal suggestions ([note 29](dev/research/29-full-care-team.md), schema step 31). Still later: the person approving each change before it lands, notes from a clinician, suggestions sent to several people at once.
* ~~Set the server up by code~~ — shipped in 0.10.0 ([note 20](dev/research/20-setup-by-code.md), [`deployment.md`](deployment.md#set-it-up-by-code)): a variable for every server setting, and `SETTINGS_INITIAL_ONLY` for first values an admin can change in the app later.
* An opt-in password pepper (`PASSWORD_PEPPER_FILE`) once operators keep their keys off the data volume — note 07 §3.2 ("not in v0.3 … revisit").
* One SQLite file per person (strongest isolation, deletion = removing a file) — note 07 §3.7 ("Revisit for v1.0").

## Installable app (note 02)

* ~~Reminders through Web Push~~ — built, not yet released ([note 35](dev/research/35-reminders.md), [`reminders.md`](reminders.md), schema step 35): off until the admin sets `REMINDERS_ENABLED` and `VAPID_SUBJECT`; Settings → Reminders turns on each device and sets times to log a meal, plan tomorrow or log a weight; generic words, never for lows ("use your CGM's alerts"); VAPID and the message encryption written on `cryptography`, so no new dependency; the push hosts in `docs/network-allowlist.md`. Still to do, by the owner: tests on a real iPhone (iOS 18.4 or later, from the Home Screen) and Chrome on Android, and a check that a tap opens the right screen on each.

## Personalised targets and labs (note 05)

* Clinical review of every rule marked opinion in `app/target_rules.py`, the K-5 alert wording, the 0.6 g/kg lower bound without diabetes (fact-check M6) and the one-step potassium relaxation on hemodialysis (fact-check L15); record reviewer and date in note 05's header — note 05 §7 C10. Until then `targets.lab_rules_enabled` stays off on public demo servers.
* Re-verify the sources when they change: KDIGO 2026 diabetes-in-CKD (final text), ADA Standards 2027, KDOQI nutrition updates, NASEM DRIs; read the GLIM and ISRNM primary tables before release — note 05 §7 C11 and §8.
* EKFC eGFR equation (needs regional Q values) as an alternative to CKD-EPI — note 05 §3.5 ("later option").
* Disease-specific resting-energy equations on dialysis (MHDE) — note 05 §3.2 option D and §6 ("kept as a later option").
* Frailty and sarcopenia screens (SARC-F, FRAIL) instead of the checkbox — note 05 F12 ("a later option. v0.3 uses a checkbox").

## Patient handbook at `/learn` (note 08)

* A "finerenone" profile flag that warns on grapefruit, as the Kerendia label says — note 08 §4.10 "Idea for v0.4".
* Spanish and other languages (page structure and slugs are language-neutral) — note 08 §6 risk 13 (v0.4, with Zensical or `mkdocs-static-i18n`).
* Migrate from MkDocs + Material to Zensical once a Zensical ≥ 0.1 release passes the CI canary (`handbook-zensical`) and the `/learn` browser check, before Material's security fixes end (November 2026 at the earliest) — note 08 §4.1 and §6 risk 2.
* Owner decisions before publishing: enable GitHub Pages (`HANDBOOK_PAGES=true`, needs a public repository or GitHub Pro/Team), then set `HANDBOOK_PUBLIC_URL` and the image's documentation label to the Pages URL — note 08 §4.8 "Owner setup", §7 Phase 0 and Phase 4.
* Clinical sign-off of every handbook page by the named reviewers (draft banners stay until then) — note 08 §4.9 and §7 Phase 4; ARCHITECTURE.md v0.3 decision 11.
* PEMAT-P self-score (understandability and actionability, each ≥ 70 %) of the 10 most-used pages, recorded in [`handbook/REVIEW.md`](../handbook/REVIEW.md) before the patient or caregiver reviewer's clarity pass: the pages the app links to (`get-help-now`, `t1d/treating-a-low`, `eat/potassium`, and `labs/` blood potassium, eGFR and creatinine, phosphate–calcium–PTH, albumin, bicarbonate, UACR, A1c) — note 08 §7 Phase 4 ("a PEMAT self-score on the 10 most-used pages") and §4.9 review roles. Its readability half ships: `tests/test_handbook_content.py` warns on any patient or caregiver page above reading grade 9.

## Meal guidance (note 06)

* Curated `typical_meals` tags on foods (breakfast foods at breakfast) beyond the slot-habit bonus — note 06 F10 ("deferred to v0.4").
* Vegetarian and pescatarian patterns (per-food diet tags) in the guidance settings — note 06 §4.14 ("deferred to v0.4").
* AI-written insights (v0.3 insights are rule-only; insights and low-treatment options are never sent to AI) — note 06 §3.6 and §4.13.
* Dialysis-day eating patterns beyond the interdialytic allowance — note 06 §5 R12 ("revisit in v0.4").
* An offline MILP experiment to measure how far the beam-search plans are from optimal — note 06 §3.1 option C ("could be an offline experiment"). The v0.3.0 review measured the beam against the exhaustive oracle of `tests/guidance/test_planner.py` on 160 seeded days: median 0.10 and at most 0.52 below it (the test bounds 40 days at 0.5).
* Clinical review (renal dietitian, diabetes educator) of the per-meal caps, score weights, tip texts and the "Treating a low" card — note 06 §5 R1/R6/R11 and §8 open questions (default carb tolerance, `purpose` defaulting to "hypo", starter combos). Since 0.4.0 Today's per-meal carbohydrate alert uses the person's carbohydrate tolerance and leaves out low treatments, and a person can set a tolerance for "about" targets (0–10 %, default 0); the review confirms the defaults and the 10 % ceiling (`handbook/REVIEW.md` "Food targets", A4 and v0.3.0 review L8).
* Measure guidance on real hardware: `python3 scripts/bench_guidance.py --max-p95 200` on a Raspberry Pi 4 and a Pi 5 with the image's Python, tables recorded in `docs/guidance.md` (lower `GUIDANCE_POOL_PER_ROLE` if a Pi 4 p95 is above 200 ms) — note 06 §4.12 and its "Re-verify" line (a maintainer action: no build has had a Raspberry Pi; the figures are estimates from an x86 machine, and food preferences added one indexed query per request; the x86 budget of 25 / 5 / 40 ms is already marginal at 2,000 foods on a slow machine, where p95 can flip between ok and over, which is why the CI test uses bounds four times looser).

## Barcodes, Open Food Facts and USDA branded foods (note 03)

* Clinical decision on the potassium-additive rule: whether a potassium additive with **unknown** potassium should be `high` instead of `medium`, by the owner and a renal dietitian (sources in `docs/research/fact-check.md` §5) — note 03 R5 ("the owner and a renal dietitian decide") and §6 item 2; ARCHITECTURE v0.3 item 9.
* Move to Open Food Facts API 3.5+ (`OFF_API_VERSION` in `app/off.py`; `parse_nutrition_v35` and the recorded `nutella_v3.6` fixture are ready) once OFF declares schema 1003+ stable — note 03 F1 ("keep a second parser … ready for when OFF declares schema 1003+ stable") and §5 risk table.
* A local copy of the Open Food Facts dump for large public instances (not in the image; ODbL share-alike applies to redistribution) — note 03 §3.1 ("Optional later for big instances").
* On-device label OCR with Tesseract.js 7 behind an accuracy gate (≥ 30 real labels, ≥ 95 % exact fields), with its own Trusted Types policy — note 03 §3.4 and R8 ("v0.4 experiment").
* Server-side barcode decoding (`zxing-cpp`) for API-only clients — note 03 §3.3 ("Keep as a documented option").
* Fill in Open Food Facts' API usage form for the project and document an admin contact for `OFF_CONTACT` — note 03 §6 item 19 (an owner action; the app already sends the identifying User-Agent).

## Optional AI (note 04)

* Provider-native tool calling, and read-only tools for the one-shot features (photos, meal ideas, describe a meal), for presets whose connection test confirms tool support — note 04 R14 ("Deferred (v0.4+)"). Not built; the Ask screen already lets the model call read-only tools that the server runs (`get_today`, `search_foods`, `check_meal`; at most 6 calls) through the app's own JSON loop, which works with every provider (ARCHITECTURE "The loop").
* Streaming status events ("contacting model… checking…") for perceived latency — note 04 R14.
* The live evaluation behind Ask: `python scripts/ai_eval.py --chat` with the model in use, for `PROMPT_VERSION` 2026-10-21.1 (the owner's). Note 04 R14 made ≥ 99 % correct refusals on live runs, with a golden set that has grown a large safety section, the condition for a free-text box; Ask shipped in 0.4.0 (off by default, answers checked in code) before that run.
* Model-written titles and reasons again, behind the golden-set gates, with NFKC, `Cc`/`Cf` removal, a confusable skeleton, an expanded term list (`shot`, `inject`, `pen`, `skip`, `delay`, `extra`, binder brand names) and a "worded by AI" label — note 04 §9 A2 ("Free text returns in v0.4 only behind the golden-set gates").
* The three reference live evaluations (Ollama `qwen3-vl:8b`, OpenAI `gpt-6-luna`, Hermes Agent) committed under `docs/dev/ai-eval/` before a model is listed as recommended in `docs/ai.md` — note 04 §6 Phase 5 (a maintainer action: no build has had an Ollama server, OpenAI key or Hermes Agent to run them against).
* Re-check whether Hermes Agent's `GET /v1/toolsets` lists tools of configured MCP servers, and tighten the tool check if it does — note 04 §9 A1 (b) and §7.
* **The answer before "nothing fits" on a real local model (the owner).** 0.6.0 changed the order of the answer format and the tests use
  recorded answers. Run `scripts/ai_eval.py` on the local model with 0.5.1 and with 0.6.0 and keep both reports, to see whether the meal
  ideas improved.
* **Recipes from the AI** (phase 3 of [note 16](dev/research/16-recipes-that-fit.md)): shipped in 0.8.0 (`POST /api/ai/recipes`, feature `recipes`,
  steps behind `ai.recipe_steps`, the Plan screens). What is left: the owner's live run of `scripts/ai_eval.py` on the
  cloud chain, which decides whether steps may be turned on (`steps_unsafe_shown` 0, a surviving recipe in 70 % of cases).
* Live runs of the 0.4.0 AI features that tests only fake (a maintainer action, steps in [`maintainers.md`](maintainers.md)): a photo of a real lab report on the local vision model, the route `local_then_cloud` with a real Ollama and a cloud key (`scripts/ai_eval.py` does not exercise routing), and the speech-to-text overlay (its image digest in `deploy/compose.stt-whisper.yaml` is a placeholder; a real whisper container; the microphone on an iPhone and an Android phone).

## Scanning, label photos and the offline outbox in the browser (notes 02 R5/R7, 03 R7–R9)

* Manual checks on real devices before a release: iPhone over HTTP (photo, including a HEIC one, and typed) and HTTPS (live camera, including the 4-second no-frame fallback for WebKit 282327), Android Chrome (native `BarcodeDetector`) and a desktop browser; plus note 02's matrix (install, icon and name, status bar in light and dark, offline start and the outbox, update prompt) on an iPhone, an iPad, an Android phone and desktop Chrome and Safari, over the Tailscale and private-CA HTTPS tiers; and on those devices the screen readers (VoiceOver, TalkBack: reading order of Profile, Lab results, the entry sheet and Settings) and iOS Safari's month and date pickers in Profile and Lab results — note 03 §6 item 14 and note 02 §6 "Manual device test matrix (before the release tag)" (a maintainer action: no build has had phones; add an entry edited and another deleted offline and a conflict made from a second device (note 02 R5), and the Ask microphone; `tools/e2e/device.py` covers Chromium with a fake camera and a stand-in native detector).

## Ideas from the owner (no specification yet)

Added 2026-10-07 after comparing similar projects (for example Kidney Advisor, a browser-only CKD tracker on GitHub Pages that imports Apple Health blood pressure, lab CSVs and patient-portal C-CDA files). Each needs a design note in `docs/dev/research/` before it is built; sizes are rough.

* **iCloud sync between your own Apple devices, without a server** (the owner, 2026-12-20; both apps). Today the server keeps
  devices in step and an iCloud backup holds the log. Large: CloudKit in the iPhone app, conflicts like the server sync, and
  the iCloud capability on both App IDs.
* **Cook together** (the owner, 2026-12-20; both apps). Several people in a household build one recipe or batch, such as a
  soup, at the same time from their own devices. Each adds what they put in, typed or weighed on the scale, and every
  ingredient shows who added it, so nobody has to pass a phone around. Builds on Cook a batch and households.
* **Meal prep** (the owner, 2026-12-20; both apps). Plan prep for a week or any length of time, for parts of meals or whole
  ones. For overnight oats, weigh the dry parts (oats, powders) into ready containers, then add the wet ones fast on the day.
  Builds on Make it, Cook a batch, the scale, the pantry and Plan. Later: labels, freezer dates and a shopping list for the week.
* **Ask in the iPhone and iPad app without a server** (the owner, 2026-12-20; both apps). Ask with Apple's on-device AI,
  your own AI key, or a local or cloud AI you point the app at, when no server is paired.
* **Health-data imports: what is left.** A run on real files, because the samples are hand-written: a real Health export from an iPhone, chosen as the `export.zip` itself in Safari on the phone and in a desktop browser ([note 11](dev/research/11-reading-a-zip-in-the-browser.md): the tests build their own archives, so this is the only check on what Apple's archiver writes), and real C-CDA downloads from at least two patient portals (MyChart and one more) — look at what the headline says a real file skips and add a LOINC code only after the lookup in [`targets-and-labs.md`](targets-and-labs.md#in-the-app) (the owner; [`maintainers.md`](maintainers.md)). Not built: reading `export.xml`'s `ClinicalRecord` entries instead of the `clinical-records/` folder, and a "pick a folder" chooser (iOS Safari offers files only). ~~The organizer's `effectiveTime` for a result a portal puts only there~~: done, waiting for the next release. ~~Sending more than 1,000 rows in several requests~~: done, waiting for the next release. Open: the R2.1 definition page of the entries-optional results template (`…2.3`) could not be fetched, so that OID rests on HL7's own example and a second source.
* **Weight and blood pressure: what is left.** Built in 0.5.0 ([note 10](dev/research/10-weight-and-blood-pressure.md), [`body.md`](body.md)).
  Left, for the owner: a run with a real `export.xml` from an iPhone (steps in [`maintainers.md`](maintainers.md); it is the same real-file run
  as "Health-data imports" above) and the clinician review of the blood pressure lines in `handbook/REVIEW.md`. Not built, on purpose for
  now: weights and readings in Ask's `get_today` behind the existing consent (they are not sent to an AI or the assistant today), and
  adding them to the offline outbox (they need the connection). Glucose and insulin stay out: no dosing, and CGM apps keep their own alerts.
* ~~The iPhone app without a server, and with a server both ways~~: shipped in 0.25.0 ([note 38](dev/research/38-iphone-app-without-a-server.md),
  [note 39](dev/research/39-iphone-app-with-a-server.md)). Left, for the owner: the release gate on a real iPhone (TestFlight), the
  Storage test after a force-quit, Offload App and 7 days, and the iPhone's own AI on a phone with Apple Intelligence. Care team
  notes, Withings and Whoop, reminders, Ask by voice and the handbook came to the phone in 0.26.0. Connecting Withings or Whoop
  to your server still happens in the web app.
* **An iPad app and a Mac app (the owner's, 2026-12-08).** Both apps need these: Kidney Health and the general health app
  ([two-apps.md](dev/two-apps.md)). Build them here, in the base, so the general app gets them by merging.
  * **iPad, small, about one or two days.** The iPhone app already installs on an iPad.
    * Add iPad to the project's device family.
    * Support every orientation and split view, as Apple requires.
    * Add the iPad icon sizes.
    * Check every screen on a larger display.

    Apple Health, the on-device AI and the app lock all work on an iPad.
  * **Mac, first step: almost no work.** Offer the iPad app on Apple-silicon Macs, with one setting in App Store Connect and no
    new build. The Mac has no Apple Health, so Health sync is off there. The on-device AI, the Keychain and the app lock with Touch
    ID still work.
  * **Mac, later if wanted: a few days to a week more.** A Mac app with Mac menus and windows.
* **Make it, and a pantry (the owner's, 2026-12-09; [note 40](dev/research/40-make-it.md)).** Part 1 is built: saved meals as a
  menu with pictures, made one ingredient at a time with the scale, logged with what was actually put in. Part 2 is built: the
  pantry in the app, linked to Grocy and Tandoor if wanted ([note 41](dev/research/41-pantry.md)). Part 3 is built: setting up
  the pantry from a photo, local AI only, then a barcode or a weight for each item. Part 4 is built: meals from Mealie, Tandoor,
  KitchenOwl and Grocy recipes in the menu, each ingredient checked ([note 42](dev/research/42-recipe-apps.md)). All four parts
  are in 0.27.0. Still to try: the links against running copies of those apps.
* **Cook a batch (the owner's, 2026-12-13; [note 43](dev/research/43-cook-a-batch.md)).** Built: a pot made with Make it is saved
  as a batch, and each bowl is logged by weight as its share of every food. A household can share its batches (below). Next: a
  batch in the pantry, sync with the iPhone app and the export.
* **The Kitchen Wall link (the owner's, 2026-12-14; [note 44](dev/research/44-kitchen-wall-link.md)).** Kitchen Wall, the
  family's wall screen, reads and changes the pantry and the meal plan. Both apps get it. Built: a household that shares one
  pantry and its batches, each person keeping their own log; amounts in ml and pieces; the household's meal plan (no screen in
  the app yet); the household's Kitchen Wall token and the wall's routes, including "cooked"
  ([kitchen-wall.md](kitchen-wall.md)). Next: the change feed for the pantry and plan.
* **A kitchen scale that fills in the grams (the owner's, 2026-12-08).** You weigh the food, the app shows the live weight, and you
  tap to use it. Exact grams make potassium, phosphate and carbohydrate counts more accurate. Both apps need it
  ([two-apps.md](dev/two-apps.md)).
  * **Built, not yet tried on a real scale (2026-12-09).** The Half Decent Scale over Wi-Fi through the server (shared by the
    household, with taking turns) and over Bluetooth from the iPhone app; the grams fill in once the weight holds still
    ([kitchen-scale.md](kitchen-scale.md)). Left for when the owner's scale arrives: check the Wi-Fi address and the Bluetooth
    packets on the real scale, tune how long the weight must hold still, and try it on an iPhone through TestFlight.
  * **A family shares one scale (the owner, 2026-12-08).** Several people may weigh their meals at about the same time, so the
    scale cannot belong to one phone. Bluetooth scales usually take one connection at a time. So:
    * **With a server:** one always-on bridge holds the scale's connection and sends the live weight to the server. That can be a
      small ESP32 board in the kitchen running ESPHome, or a Wi-Fi scale. Every signed-in person on that server sees the live
      weight in their own app and taps to use it in their own log. Whether ESPHome can hold the chosen scale's Bluetooth
      connection is checked in the design note.
    * **With no server (the iPhone app alone):** the phone connects only while its person is weighing and lets go as soon as the
      weight is used or the sheet closes, so the next phone can connect.
    * **Taking turns:** when someone starts weighing, the others see that the scale is in use and by whom, and can take over.
      The design note decides how one plate's weight is kept from going into two people's logs by mistake.
    * **Privacy:** the live weight is only a number. The saved entry is private to the person who saved it, like every other
      entry.
  * **What a check of the options on 2026-12-08 found:**
    * **First choice of scale: the Half Decent Scale.** Its maker publishes the Bluetooth protocol (decentespresso.com, "Decent
      Scale API" and "Programmers guide to the Half Decent Scale").
      * It needs no pairing code, account or cloud.
      * It sends the weight ten times a second, to 0.1 g. The older model's documentation says it weighs up to 2,000 g.
      * The app has to send a short "still here" message every 5 seconds.
      * It is a coffee scale, and it has no reliable "weight is steady" signal, so the app decides when the weight is steady.
      * **Accuracy:** the maker says 0.1 g. No independent test was found. It comes with a 50 g weight to check and recalibrate
        it, and it has a drift setting for warm-up. For food, plus or minus 1 g is plenty, so either way it is more than
        accurate enough.
      * **It also works over Wi-Fi.** In Wi-Fi mode it joins the home network and calls itself `hds.local`. It sends the live
        weight over a WebSocket on the home network, so the server can read it with no bridge. Everyone sees the weight at
        once. This was found in notes on its open-source firmware and must be checked against the maker's own code first.
        * Its Wi-Fi connection has no password. Anyone on the network can read it or switch it off. Put it on a separate
          network for home devices that only the server can reach.
        * The server's outbound calls refuse home-network addresses by default. The admin would allow the scale's address
          in settings, and only that address.
      * **It is open hardware.** The maker says its case, circuit board and firmware are all open, and offers STL files to
        print the case. Its firmware is GPL 3. We write our own code from the published description and copy none of
        theirs, because this project's licence is different.
    * **Built (2026-12-10): a rebuilt kitchen scale running ESPHome** (`deploy/esphome/kitchen-scale.yaml`, read by the
      server from `/events`). The owner asked for one that weighs more than 2 kg. Not yet tried on a real build.
    * **Built (2026-12-13): a bridge for a shop-bought Bluetooth scale** (`deploy/esphome/arboleaf-scale-bridge.yaml`). An
      ESP32-C3 listens to an Arboleaf CK10A and offers the same `Weight` and `Tare` as the home-made scale. Not yet tried
      on a real scale.
    * **Built (2026-12-13): a bridge for a lab scale's RS-232 port** (`deploy/esphome/serial-scale-bridge.yaml`), for
      5 kg × 0.01 g lab scales. The owner wants production-scale accuracy at about $100. Not yet tried on a real scale.
    * **Home-made Wi-Fi scale, for people who build their own:** a kitchen scale's load cell with an HX711 amplifier and an
      ESP32 board running ESPHome sends its weight to the server on the home network. It uses a device token that may only
      send scale readings. Well built and calibrated, these reach about plus or minus 1 g. They need a few minutes to warm up,
      a stiff base, and the board kept away from the load cell's wires.
    * **Not now: other kitchen scales.** For brands like Etekcity, only partial reverse-engineered protocols exist.
    * **In a browser:** Safari and the iPhone have no Web Bluetooth. With a server the browser needs none, because it shows the
      bridge's live weight. Without a server, the scale works through the iPhone app.
    * **The person stays in control.** Nothing is saved without a tap, and a missing reading is never taken as zero.
  * **Waiting on the owner:** whether to buy a Half Decent Scale to test with.
* **A native iOS app (large; the owner's, 2026-10-22; [note 15](dev/research/15-native-ios-app.md)).** The next build, in three steps: see
  "Next" at the top. After the Health sync companion comes the full shell if wanted (option B: a `WKWebView` around the person's own server,
  which gives up the service worker's offline shell, and later an Android app with Health Connect). A public App Store listing is a
  separate decision: review rejects a wrapped website without native features, it needs a privacy policy and Apple's health-data rules,
  and a regulatory opinion first (wellness app or clinical decision support?).
* **Phone shortcuts: what is left (the owner).** Built in 0.5.0 ([note 12](dev/research/12-phone-push-tokens.md), [`push.md`](push.md)). Left:
  run the handbook's recipe on a real iPhone (the Shortcuts action names and their order; that a personal automation runs without asking;
  that the phone reaches the server) and correct the handbook where it differs (`handbook/REVIEW.md` lists the check).
* **Lab results from a PDF report: what is left.** Built in 0.5.0 ([note 13](dev/research/13-lab-results-from-a-pdf.md), [`ai.md`](ai.md#lab-report-photos)): the PDF is opened and its ticked pages drawn in the browser (the vendored pdf.js), each page read like a photo; the server never takes a PDF. Left, for the owner: the live run on a real local vision model with real portal PDFs (Quest, Labcorp, a hospital portal) on an iPhone (Safari) and a desktop browser (`scripts/ai_eval.py` skips the local-only cases: try real reports on the Arc A770 or a larger card and watch which units and dates the model misreads, and whether a scan made of JPEG 2000 or JBIG2 images, which are not decoded, comes out blank). Built, waiting for the next release: reading the PDF's own text layer ([note 36](dev/research/36-lab-pdf-text.md), `POST /api/ai/read-lab-report-text`, local AI only, a value kept only when it is written in the text). Left for the owner: real portal PDFs on the local model with `scripts/ai_eval.py --lab-text` and by hand, to see how their text comes out in lines. ~~A small follow-up: draw each page at 1600 px once instead of 2048 px and then 1600 px~~: done, waiting for the next release.
* **An assistant you can talk to: what is left (the owner's main AI wish, 2026-10-08; built in 0.4.0).** Recipes themselves are built (the recipe API, the fitting engine and the Plan screens: "Recipes that fit your targets" below). Built for 0.19 ([note 30](dev/research/30-list-sync-and-recipe-import.md), [`recipe-import.md`](recipe-import.md)): **Import a recipe** from pasted ingredients or a recipe page (schema.org `Recipe` data), each line matched to a food and checked by the person, per-serving totals and warnings with the estimate sentence, saved with the source link. The owner decided on 2026-10-31 that the server may read the page (off until `RECIPE_IMPORT_ENABLED`); this replaces "web fetching stays in the chat client". Not built: an Ask or MCP tool that imports a page. Commercial recipe APIs (Edamam, Spoonacular) are an optional later source (keys, rate limits, terms that restrict storage). Live runs and device checks are in the Optional AI section above.
* **Kidney-only profile: what is left.** The app and the AI prompts follow a profile with *Diabetes: None* (no carbohydrate goals or alerts, the "Not medical advice" note without insulin decisions, prompts worded from the profile: [`ai.md`](ai.md#the-instructions-follow-your-profile), `tests/test_kidney_only.py`). Left to the owner: the golden-set run with a live model for the current `PROMPT_VERSION` (`python scripts/ai_eval.py --chat`, [`ai.md`](ai.md#for-contributors)); the handbook framing (reviewed content: keep the T1D section but stop presenting it as everyone's); and the app's one-line description in the page metadata and the web app manifest ("for a renal diet with type 1 diabetes"), which is the owner's framing to choose.
* **Privacy tiers: what is left (medium; next, for 0.20, by the owner's choice of 2026-10-31).** The app already withholds identity from every provider (no name, exact age, dates or notes; a keyed hash as the user id). Tier (1), per-feature routing, and tier (3), local first with a cloud fallback, ship in 0.4.0 ([`ai.md`](ai.md#which-ai-does-each-feature-use)). What a cloud model still sees is the free text a person types, photos, and the structured meal data. Remaining: (2) *redaction before the cloud*: **built for 0.20 as rules** ([note 31](dev/research/31-privacy-filter.md),
[`ai.md`](ai.md#the-privacy-filter)): always on for every AI that is not the local one, in the app's AI client, with the offline
test set `tests/data/redaction_cases.json` (recall printed by its test). Left: a named-entity model on top of the rules, only by
the owner's choice since it adds packages and a model to the image (note 31 §5 has the sizes); the original plan follows. The right tool is a purpose-built detector, not a chat model: rules plus a small named-entity model (Microsoft Presidio with spaCy or a GLiNER-class model, a few hundred million parameters, milliseconds on CPU, deterministic and testable) that replaces people, places, clinics, dates and record-like numbers with consistent placeholders and restores them in the reply, while leaving the medical content ("potassium 5.8") alone, since that is the question. Preferred placement: a guardrail in the LiteLLM proxy (it documents a Presidio integration; verify in the deployed version), so one redactor covers every client that reaches a cloud model (Hermes, Open WebUI, the app) with no app code; the in-app "Ask" screen later calls the same service and shows the redacted text in "What will be sent?". Add an offline redaction test set (messages with known identifiers, measured recall) next to the AI golden set. 1–2M. Honest limits: high recall, not perfect; it hides who, not that someone with CKD and type 1 diabetes asked; it does not need a bigger GPU; (4) a stronger local model for chat: a 16 GB Arc A770 runs about a 14B model at 4-bit (gemma or qwen class), usable for conversation but not frontier quality; a 24–32 GB card runs a 27–32B model at 4-bit, which follows tool-calling rules far more reliably, but at this app's volume a card costs several years of frontier API spend, so it is a privacy and independence purchase, not a saving: build tiers (1)–(3) first, measure on the A770 with `scripts/ai_eval.py` and real chat sessions, and buy only if the local model is the measured bottleneck (owner decision; for software support a used NVIDIA 24 GB card beats a new Intel or AMD one). Hermes with a cloud model is, by nature, the cloud tier: it keeps transcripts and forwards everything typed.
* **Learn my food preferences: what is left.** Built in 0.4.0 ([note 09](dev/research/09-food-preferences.md), [`guidance.md`](guidance.md)): the preference profile a person edits, signals learned by the app's code, changes proposed from Ask, and the bounded ranking term. Not built, on purpose or for lack of data: cuisines, a diet pattern and cooking effort or prep time as preferences (they need per-food data the built-in list does not have; vegetarian and pescatarian patterns are under "Meal guidance" above), and an allergy filter (ingredient data cannot guarantee it; the app never claims one). The owner's live Ask run for the prompt that added tastes is in the Optional AI section.
* **Recipes that fit your targets (the owner, 2026-10-27; [note 16](dev/research/16-recipes-that-fit.md)).** Phases 0 to 2 shipped in 0.7.0 and phase 3 (AI) in 0.8.0. A recipe is a saved meal with a count of servings and optional steps. The app's own engine fits it to a meal (lower amounts, swap a food, a smaller serving) and lists every change, with no AI. An optional AI feature, `recipes`, proposes or reworks a recipe from rule-made candidates and the app does every number; its steps are the one free text and stay off until the owner's live run. About 4.5–6.5M tokens without AI and 3–4M more for the AI (note 16 §13); the decisions are in [§15](dev/research/16-recipes-that-fit.md#15-decisions-for-the-owner).
* ~~**Suggestions from a caregiver or coach (the owner, 2026-10-29; [note 21](dev/research/21-suggestions-from-a-caregiver.md)).**~~
  Built with the full Care team ([note 29](dev/research/29-full-care-team.md) §5), with note 21 §8's defaults. Still later: a
  food swap as a suggestion, and coach mode (note 21 §6).
* **The shopping list outside the app (the owner, 2026-10-29; [note 22](dev/research/22-shopping-lists-and-ordering.md)).**
  Share or copy the list to any app is built (Plan → Shopping list). Sending it to the person's own Grocy, KitchenOwl or Mealie is
  built for 0.19 ([note 30](dev/research/30-list-sync-and-recipe-import.md), [`list-sync.md`](list-sync.md); off until
  `LIST_SYNC_ENABLED`). Opening the list at Instacart is built for 0.22 ([note 33](dev/research/33-instacart.md),
  [`instacart.md`](instacart.md); off until `INSTACART_ENABLED` and the server's own key). Left: a try against real Grocy,
  KitchenOwl and Mealie servers and against Instacart's development host (the tests use fakes), Instacart's review of the
  production key (the owner), and Kroger (Ralphs, Food 4 Less), only if practical.
* **Clinician accounts with notes (large).** Builds on "Read-only sharing with a caregiver or dietitian" above. Design: [note 37](dev/research/37-clinician-accounts.md).
  * **Phase 1, built (unreleased, schema step 36):** the share switch `may_note` and the **Clinician** preset (a Viewer who may write notes), the server switch `CARE_NOTES_ENABLED` (off), notes the person reads in their own app (the Notes list, a Today card, a screen-only line on Visit prep), Write a note from Open and Trends, edit and withdraw only while unread, the text check for lows and dosing words, the limits, the hourly look rows, the activity rows, the export, the demo and a Chromium walk. The note's defaults were kept.
  * **Phase 2a, replies:** the person answers a note (same table with `reply_to`, same limits and checks).
  * **Phase 2b, email:** an opt-in "you have a new note" letter, at most one a day, no name or health data, only with `EMAIL_ENABLED` and a confirmed address.
  * **Phase 2c, Web Push:** one more opt-in kind once the Web Push reminders are in, the same generic text, never about lows.
  * **Phase 2d, attachments:** a PDF or photo with a note. Not recommended until asked.
* **Direct patient-portal connection (SMART on FHIR, large; probably not).** Each EHR vendor (Epic, Oracle Health) requires registering the app and an OAuth flow per health system; for a self-hosted app each operator would have to register their own instance. The file imports above cover most of the value. This route covers MyChart (Epic's patient portal) and other EHR portals; the lab companies Quest and Labcorp are not EHRs and, as far as we know, offer no open patient API (check before designing), but their portals download PDF reports (the PDF item above) and results usually reach the doctor's EHR too. Paid aggregators (for example 1upHealth or Health Gorilla) would route health data through a third party, against the self-hosted design.

### Rough cost of the owner's ideas

Estimated 2026-10-07 for one agent working directly in a single session (as the small v0.3.0 follow-up PRs were), including re-reading the code and waiting for CI; expect ±50 %. A multi-agent build with separate review and fix rounds costs about 2–3× as much. "Owner" marks work only the maintainer can do (live model runs, vendor registration).

| Item | Tokens | Agent time |
|---|---|---|
| Native iOS app, option A: the Health sync companion (the steps and open decisions are under "Next") | 4–6M | not estimated in hours; the owner's Apple Developer account, signing and phone tests come on top |
| Native iOS app, option B: the full web-view shell (a later choice) | 6–10M | 2–3 days, plus the same owner steps |
| Direct patient-portal connection (SMART on FHIR) | 8–15M+ | several days, plus Epic registration (owner); not recommended |
| Privacy tiers: redaction before the cloud (rules built for 0.20; a named-entity model is the part left) | 1–2M | 2–4 h |
| Clinician accounts with notes (includes the read-only sharing it needs, about 4–6M) | 7–11M | 2–3 days |

## Open items from the v0.3.0 build (no specification defers them)

Left open when v0.3.0 was finished, with the reason; each needs the named owner, not code.

* Cite or retire the six `handbook/sources.yml` entries no page cites (DG13b, DG19b, DG29, DG31, DG40, DG50; `tests/test_handbook_content.py::test_unused_sources_only_warn` lists them): they come from the old diet guide's bibliography, and dropping a source is an editorial decision for the handbook owner, not a build step.
* Ask an Open Food Facts moderator to delete the empty product `0099999999990` (Slack #moderation or contact@openfoodfacts.org): a manual check of the "add a product" link on 2026-10-06 used `action=process`, which creates an anonymous empty product. The app itself links only to `action=display`, which creates nothing; the recorded 404 fixture predates it (owner action).
* With the next `data/foods.json` release (it needs `scripts/build_food_db.py` and a version bump, which the v0.3.0 finish did not make for one word): the builtin "Bread, whole-wheat" note says "fibre" (`scripts/curated_foods.py`); everything else a person reads says "fiber", as the settings, Today, Profile and the handbook do.

## Open items from the v0.4.0 build (no specification defers them)

Left open when v0.4.0 was prepared, with the owner; each is a maintainer's call or run, not a missing feature, or the named next step of a change that is already in.

* Read nutrient labels and order from `GET /api/meta` instead of `rules.js` / `core.js` lists (note 14 change 4, step 2). The route and the demo's twin exist (`app/meta.py`, `js/mock/meta.js`), and `tests/data/meta_vectors.json` already holds the screens' lists equal to the server's; the screens still read their own copies. The step is to load `/api/meta` once after sign-in, build the nutrient table from it (keeping `rules.js` for the offline and demo cases and for the rounding the twins need) and show only the features its `capabilities` say work.
* Move the handbook build stage and the Debian fallback image to Python 3.15 once PyYAML publishes a cp315 wheel (the steps are in [`maintainers.md`](maintainers.md#refreshing-the-lock-files)). Until then Dependabot keeps proposing to move the handbook `FROM` line to the 3.15 digest, and that bump fails the image build (see the comment in `.github/dependabot.yml`); the `latest-dev` digests also move on, so expect a newer pair than the one in `deploy/Containerfile`.

## Open items from the v0.5.0 build (no specification defers them)

Left open when v0.5.0 was prepared; each is a person's call, not a missing feature.

* The header on a phone, for an admin (the shield button) and in the demo (the Preview pill): with the four icons there is no room for the app's name, so only the logo shows. A smaller pill, or moving the Learn link into Settings, would free it.
* Profile, Daily targets and About you: in two-column rows the boxes sit at different heights when one label wraps. The hints under the boxes rule out `align-items: end`; a CSS subgrid worked in a try but crowded two hint paragraphs together.
* Today with an empty log: "...enter them in Settings." ends with a 44 px link button, so the full stop sits a little apart. Cosmetic.
