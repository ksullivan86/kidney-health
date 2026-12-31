# Documentation index

Every document in the repository, one line each. The patient handbook (served by the app at `/learn`,
source in [`handbook/docs/`](../handbook/docs/index.md)) is the plain-language guide for the people
using the app; the pages below are for the people who run, maintain and check it.

## Start here

* [README](../README.md): what the app is and is not, features, quick start, licenses.
* [CHANGELOG](../CHANGELOG.md): what changed in each version, upgrade notes, known limitations.
* [ROADMAP](ROADMAP.md): the owner's order of work (reliable daily logging first), the candidates for next, and work the design notes defer to later versions, with the section that defers it.
* [SECURITY](../SECURITY.md): how to report a vulnerability, supported versions, verifying the image.
* [LICENSE](../LICENSE) (code, PolyForm Noncommercial 1.0.0) and [handbook/LICENSE](../handbook/LICENSE)
  (handbook text, CC BY-NC-SA 4.0); the data and third-party licenses are listed in the
  [README](../README.md#licenses).

## Running a server

* [Deployment](deployment.md): rootless Podman (Quadlet), compose, rootless Docker, Kubernetes; every
  setting; first run; backups, restore and upgrades; troubleshooting.
* [HTTPS](https.md): HTTPS for a homelab (own domain + Caddy, Tailscale, a private CA, cert-manager), so
  phones can install the app.
* [Security guide](security.md): threat model, the defaults and why, `TRUSTED_PROXIES` per topology,
  checklists per runtime, secrets, residual risks.
* [Accounts](accounts.md): sign-in modes, first start, passwords, adding people, lost passwords, keys,
  admin commands.
* [Privacy](privacy.md): what the server stores, who can see it, export, import and deletion.
* [Network allowlist](network-allowlist.md): every outbound host the app, the image build, CI and the
  development environment need, and when.
* [Deployment assets](../deploy/README.md): what each file in `deploy/` is for.
* [The iOS app](../ios/README.md): the iPhone app, with or without a server: how it is built, what lives where, and TestFlight.

## Features (for operators and anyone checking the reasoning)

* [Install on your phone](install-on-your-phone.md): installing on iPhone, Android and computers;
  the iPhone app; offline logging; updates (written for the people using the app).
* [Personalized targets and labs](targets-and-labs.md): how each suggested target is worked out, what lab
  results change, the eGFR card, open clinical review.
* [Weight and blood pressure](body.md): the log of weights and blood pressure readings: the tables, routes and settings, what the app works out
  (kilograms and pounds, the weight-gain alarm, the 7-day means against the goal), the handbook's words for a warning sign, export and import,
  the screens, the demo's twin and its checks.
* [Symptoms](symptoms.md): recording symptoms, loading another day, retrying a failed request and the Trends list.
* [Meal guidance](guidance.md): what fits now, swaps, treating a low, plan the day, insights; every rule
  and number with its source; performance.
* [Optional AI](ai.md): what AI does and never does, what is sent, consent, providers and recipes,
  the SSRF policy, limits, turning it off.
* [Barcodes and photos](barcode-and-photos.md): scanning, Open Food Facts and USDA lookups, what leaves
  the device, licenses; label and plate photos.
* [The assistant](assistant.md): a chat assistant that reads your own food log and targets: personal access tokens,
  the MCP server at `/mcp` and its tools, connecting Open WebUI or a Hermes Agent profile, the system prompt template,
  the **Ask** screen inside the app with saving and a trust setting, voice, and the honest limits.
* [Withings and Whoop](devices.md): a Withings scale or blood pressure monitor, or a Whoop strap, sends each person's data to their own log and Trends; the active-day calorie extra; how the server owner sets up each company's app
* [Your own list app](list-sync.md): send the Plan's shopping list to your own Grocy, KitchenOwl or Mealie; the address rules and `LIST_SYNC_ALLOWED_HOSTS`
* [A kitchen scale](kitchen-scale.md): the grams from a Half Decent Scale, over your home Wi-Fi through the server (shared by the household) or over Bluetooth from the iPhone app; `KITCHEN_SCALE_URL` and the rules the server follows
* [Open the list at Instacart](instacart.md): send the Plan's shopping list to Instacart and open the page it makes; the server's own key, the development host and what is sent
* [Import a recipe](recipe-import.md): from a recipe page (the server reads its schema.org data) or pasted ingredients; every match checked by the person
* [Reminders by phone notification](reminders.md): Web Push to a person's phone or computer at times they choose; the switch, the
  push key, the push hosts, what is sent, and why not to rely on it for lows
* [Phone shortcuts](push.md): device tokens that let an iPhone Shortcut add weights and blood pressure readings to your own log
  (`POST /push/v1/body`), tokens for the iPhone app that add what is logged on the phone, and, when the admin allows it, tokens
  for the iPhone app both ways that also read and change the person's own data: turning each on, the limits, what a leaked token can do.
* [Connect a Kitchen Wall](kitchen-wall.md): a household's token for its Kitchen Wall screen, made by an owner; the routes under
  `/push/v1/kitchen/` for the pantry and the meal plan, "cooked", the switch and the limits.
* [The online demo](demo.md): the Pages demo, and **Keep my data in this browser** (IndexedDB, off until you choose it): what is
  stored, export and import of `export.json`, when it cannot work.
* [Try the app: a walk-through for people who know kidney disease](try-it-for-ckd.md): 45 minutes in the demo, with questions to answer. For testers who are not developers.
* [Test the full app](test-the-full-app.md): about an hour on your own server with the two test accounts (tester and tester-helper):
  turning them on, then everything from Today to the Care team, offline use and Send feedback. For testers who are not developers.
* [Diet guide (moved)](diet-guide.md): a pointer from the old diet guide's sections to the handbook pages.

## Contributing and maintaining

* [CONTRIBUTING](../CONTRIBUTING.md): setup, tests, the parity rule, harnesses, migrations, safety and
  security rules, how to add a food, a handbook page, a guidance rule, an AI preset or a setting, and the
  clinical-content policy.
* [Code of Conduct](../CODE_OF_CONDUCT.md): Contributor Covenant 2.1.
* [Maintainers](maintainers.md): the release process, verifying signatures and the SBOM, `HOLD_LATEST`,
  the repository settings to turn on, refreshing the lock files.
* [ARCHITECTURE](../ARCHITECTURE.md): the contract every change follows (API, data model, rules, the
  v0.3 decisions, the later sections and file ownership).
* [AGENTS](../AGENTS.md) and [CLAUDE](../CLAUDE.md): the short rules for AI coding agents.
* [The HTTP API document](api/README.md): `docs/api/openapi.json`, the checked-in OpenAPI document (regenerate it with
  `python scripts/gen_openapi.py`), the API-version rule, and what clients such as the iOS app generate from.
* [Progress notes](dev/progress/README.md): how build agents record interrupted work (condensed and removed at each release).
* [End-to-end harnesses](../tools/e2e/README.md): the browser checks run by hand before a release.
* [Vendored files](../app/static/vendor/README.md): the barcode decoder and the PDF reader (pdf.js) the browser uses, their licenses
  and SHA-256 pins, and how to update it.
* [Handbook README](../handbook/README.md): building and checking the handbook, editing a page, citing a
  source, house style, clinical review and sign-off.
* [Handbook review log](../handbook/REVIEW.md): the fact-check findings per section and the open
  decisions for clinicians.
* [Live AI evaluations](dev/ai-eval/README.md): how `scripts/ai_eval.py` reports are made and judged.
* Test fixtures: [AI golden set](../tests/ai_golden/README.md),
  [Open Food Facts](../tests/fixtures/off/README.md), [USDA](../tests/fixtures/usda/README.md).

## Design notes (the specifications behind the contract)

* [01 Rootless containers, image hardening and supply chain](dev/research/01-rootless-and-security.md)
* [02 Installable app (PWA), service worker, offline, HTTPS](dev/research/02-ios-pwa.md)
* [03 Barcodes, Open Food Facts, USDA branded, label and plate photos](dev/research/03-barcode-and-photo.md)
* [04 Optional AI on top of rule-based guidance](dev/research/04-optional-ai.md)
* [05 Personalized targets (age, sex, activity, labs, eGFR)](dev/research/05-personalized-targets.md)
* [06 Rule-based meal guidance](dev/research/06-meal-guidance.md)
* [07 Accounts, settings and secrets](dev/research/07-accounts-settings-secrets.md)
* [08 The patient handbook site at `/learn`](dev/research/08-handbook-site.md)
* [09 Learn my food preferences](dev/research/09-food-preferences.md)
* [10 Weight and blood pressure](dev/research/10-weight-and-blood-pressure.md)
* [11 Reading a .zip in the browser](dev/research/11-reading-a-zip-in-the-browser.md)
* [12 Sending weights and blood pressure from an iPhone](dev/research/12-phone-push-tokens.md)
* [13 Lab results from a PDF report](dev/research/13-lab-results-from-a-pdf.md)
* [14 Reuse map: this code as a base for other apps](dev/research/14-reuse-map.md)
* [15 A native iOS app](dev/research/15-native-ios-app.md)
* [16 Recipes that fit your targets](dev/research/16-recipes-that-fit.md)
* [17 Two-step sign-in with an authenticator app](dev/research/17-two-step-sign-in.md)
* [18 Passkeys](dev/research/18-passkeys.md)
* [19 Read-only sharing with a caregiver or dietitian](dev/research/19-sharing.md)
* [20 Set the server up by code](dev/research/20-setup-by-code.md)
* [21 Suggestions from a caregiver or coach](dev/research/21-suggestions-from-a-caregiver.md)
* [22 The shopping list outside the app](dev/research/22-shopping-lists-and-ordering.md)
* [23 Planning several days at once](dev/research/23-multi-day-planning.md)
* [24 Sign in with another account (OpenID Connect)](dev/research/24-oidc-sign-in.md)
* [25 Care team: invites by user name and a Care helper](dev/research/25-care-team.md)
* [26 Test accounts and Send feedback](dev/research/26-test-accounts.md)
* [27 Withings and Whoop](dev/research/27-connected-devices.md)
* [28 Whoop, activity and recovery](dev/research/28-whoop-activity.md)
* [29 The full Care team](dev/research/29-full-care-team.md)
* [30 Your own list app, and recipes from a web page](dev/research/30-list-sync-and-recipe-import.md)
* [31 The privacy filter before a cloud AI](dev/research/31-privacy-filter.md)
* [32 Choosing the local or cloud AI per feature](dev/research/32-choose-local-or-cloud-ai.md)
* [33 Open the shopping list at Instacart](dev/research/33-instacart.md)
* [34 Password reset by email](dev/research/34-password-reset-by-email.md)
* [35 Reminders by phone notification](dev/research/35-reminders.md)
* [36 Reading a lab PDF's own text](dev/research/36-lab-pdf-text.md)
* [37 Clinician accounts with notes](dev/research/37-clinician-accounts.md)
* [38 The iPhone app without a server](dev/research/38-iphone-app-without-a-server.md)
* [39 The iPhone app with a server, both ways](dev/research/39-iphone-app-with-a-server.md)
* [40 Make it: saved meals as a menu, made one ingredient at a time](dev/research/40-make-it.md)
* [41 The pantry](dev/research/41-pantry.md)
* [42 Meals from recipe apps](dev/research/42-recipe-apps.md)
* [43 Cook a batch: a pot that bowls are logged from by weight](dev/research/43-cook-a-batch.md)
* [44 The Kitchen Wall link](dev/research/44-kitchen-wall-link.md)
* [45 A new food from its pack](dev/research/45-new-food-from-its-pack.md)
* [46 A person with no kidney disease, and the general edition](dev/research/46-no-kidney-disease.md)
* [47 Locations: a pantry in each, one meal plan](dev/research/47-homes.md)
* [48 Food warnings for everyone in the general edition](dev/research/48-general-warnings.md)
* [49 A shake or a burger is one item in the log](dev/research/49-one-item-meals.md)
* [50 Ask helps decide what to eat and plans](dev/research/50-ask-plans-meals.md)
* [51 Report a problem, suggest something, and the roadmap](dev/research/51-feedback.md)
* [52 Left some: take off what you did not eat](dev/research/52-left-some.md)
* [53 The Kitchen: pantry, recipes, shopping lists and prices](dev/research/53-kitchen.md)
* [54 Blood sugar](dev/research/54-blood-sugar.md)
* [55 The Kitchen, rebuilt](dev/research/55-kitchen-redesign.md)
* [56 Meal prep](dev/research/56-meal-prep.md)
* [57 Cook together](dev/research/57-cook-together.md)
* [58 iCloud sync](dev/research/58-icloud-sync.md)
* [59 Ask without a server](dev/research/59-ask-without-a-server.md)
* [61 Share a meal](dev/research/61-share-a-meal.md)
* [62 Send a food's label to Open Food Facts](dev/research/62-send-to-open-food-facts.md)
* [63 Photos of pantry items](dev/research/63-pantry-photos.md)
* [64 Health history](dev/research/64-health-history.md)
* [65 Peptides](dev/research/65-peptides.md)
* [66 Several years at a glance, and the full history from Whoop and Withings](dev/research/66-years-of-health.md)
* [67 Siri, hands free](dev/research/67-hands-free-siri.md)
* [68 Shared households](dev/research/68-shared-households.md)
* [69 Spicy food, acidic food and gout](dev/research/69-spicy-acid-gout.md)
* [76 Where food numbers come from, and the red Open Food Facts tag](dev/research/76-food-sources.md)

## Research behind the numbers

* [CKD diet research brief](research/ckd-diet.md): renal nutrition for an adult with type 1 diabetes,
  from KDOQI, KDIGO and ADA.
* [Type 1 diabetes on a renal diet](research/t1d-and-ckd.md): carb counting, lows and the kidney diet.
* [Food lists](research/food-lists.md): eat / limit / avoid lists for stages 3b–5 with USDA values.
* [Fact-check of the research drafts](research/fact-check.md): the adversarial review and its
  corrections.
* [`targets_by_stage.json`](research/targets_by_stage.json): the fact-checked target table the app's
  suggestions are tested against.
