---
title: Configuration
description: "Every environment variable kidney-health reads, with defaults: network, secrets, sign-in, proxy mode, food data, AI, guidance and the handbook."
slug: configuration
audience: [self-hoster]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [NOTE01, NOTE03, NOTE04, NOTE06, NOTE07, NOTE08, NOTE12, NOTE17, NOTE27, NOTE28, WHOOP-API, NOTE30, NOTE33, NOTE34, NOTE35, NOTE39, NOTE20, DEPLOY, SECDOC, NIST-63B4, FDC-API, OFF-API]
---

# Configuration

kidney-health reads its configuration from environment variables once, at start-up. A wrong value stops
the app with a message that names the variable; it never starts half-configured
([design note 01][NOTE01]).

## Rules that apply to every variable

- **Where to set them:** `Environment=` lines in the Quadlet unit, `deploy/.env` for compose, or `env:`
  in the Kubernetes Deployment ([deployment guide][DEPLOY]).
- **Secrets are files.** Every secret has a `NAME_FILE` form that points to a file (a Podman secret,
  compose `secrets:`, a Kubernetes Secret volume). Setting both `NAME` and `NAME_FILE` is a start-up
  error; an empty file means "unset"; trailing newlines are ignored. Environment variables leak through
  `inspect` output and crash dumps, so use files ([operator security guide][SECDOC]).
- **Set by the server means locked.** A setting given here shows in the app as "Set by the server" and
  cannot be changed in **Settings** ([design note 07][NOTE07]), unless you list it in
  `SETTINGS_INITIAL_ONLY` ([below](#set-it-up-by-code)).
- Booleans accept `true/false`, `1/0`, `yes/no`, `on/off`.

## Address and network

| Variable | Default | Purpose |
|---|---|---|
| `PUBLIC_URL` | unset | The address people type, scheme included, for example `https://food.home.example.net`. Its host passes the Host check, browsers' `Origin` must match it, and invite and reset links use it. **Set it whenever you use a host name.** |
| `ALLOWED_HOSTS` | localhost, IP literals and the `PUBLIC_URL` host | Extra host names (comma list; `*.example.org` wildcards). Any other `Host` gets `400 Unknown host` (DNS-rebinding defense). |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` | Addresses whose `X-Forwarded-For` and `-Proto` are believed. Depends on your engine ([Security](security.md)). `FORWARDED_ALLOW_IPS` is ignored. |
| `MAX_BODY_BYTES` | 1 MiB | Largest JSON request. |
| `MAX_IMAGE_BYTES` | 4 MiB | Largest photo upload (v0.3 photo features). |
| `MAX_IMPORT_BYTES` | 16 MiB | Largest file a person can import in **Settings → Account → Your data → Import from a file** (1–64 MiB). |
| `HSTS_MAX_AGE` | 31536000 | Sent only over HTTPS; `0` turns HSTS off. |
| `ENABLE_API_DOCS` | `false` | Serves `/docs`, `/redoc` and `/openapi.json` (alias `DOCS_ENABLED`). For a development machine only: they answer without a sign-in and load scripts from a CDN. |
| `PWA_ENABLED` | `true` | `false` is the kill switch for the offline service worker. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. Secrets are redacted either way. |
| `DATA_DIR` | `/data` in the image, `./data-local` outside | Where `kidney.db` lives. |
| `FOODS_JSON` | the image's `data/foods.json` | The builtin food list. |

## Secrets

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY_FILE` | auto-generated `$DATA_DIR/secret.key`, with a warning | Encrypts stored API keys. One key per line, at least 32 characters; the first line is current. Mount it from the engine's secret store, **outside** the data volume ([Backups](backups.md)). |
| `USDA_API_KEY_FILE` | unset | The shared USDA FoodData Central key; adds USDA results to the food search (free key; `DEMO_KEY` allows 30 requests an hour) ([USDA][FDC-API]). |

## Sign-in and accounts

| Variable | Default | Purpose |
|---|---|---|
| `AUTH_MODE` | `local` | `local`: accounts with passwords. `proxy`: identity from your reverse proxy. `none`: no sign-in; everything is one admin user and a red banner says so. |
| `ADMIN_USERNAME` + `ADMIN_PASSWORD_FILE` | unset | First run only: create the admin from a file instead of the setup code (GitOps). Ignored once an admin exists. |
| `APP_PASSWORD_FILE` | unset | **Deprecated** (v0.2 HTTP Basic). On the first v0.3 start with no admin it becomes the admin's password; then it is ignored. |
| `SETUP_CODE_TTL_MINUTES` | 60 | Lifetime of the first-run setup code (5–1440). |
| `SESSION_IDLE_DAYS` / `SESSION_MAX_DAYS` | 14 / 30 | Sign-in lifetime (1–30 each). |
| `REAUTH_MINUTES` | 10 | How long a password re-entry unlocks sensitive actions. |
| `BACKUP_REMINDER_DAYS` | 7 | Server administration reminds an admin when the last backup is older than this (0–365; `0` turns it off). See [Backups](backups.md). |
| `PASSWORD_MIN_LENGTH` | 15 | 8–64. Below 15 logs a warning: 15 is the NIST minimum for a password used alone ([NIST][NIST-63B4]). |
| `PASSWORD_BREACH_CHECK` | `false` | `true` checks new passwords against Have I Been Pwned (5 hash characters leave the server). |
| `PASSWORD_HASH` | `argon2id` | `scrypt` only where Argon2id is unavailable. |
| `LOGIN_IP_MAX_FAILURES` | 20 | Failed sign-ins per address per 10 minutes before a 10-minute block. |
| `ALLOW_INSECURE_HTTP` | automatic | Plain-HTTP sign-in from other machines is allowed while one account exists and refused from the second. |
| `INSTANCE_NAME` | `Kidney Health` | Shown in the app. |
| `REGISTRATION_MODE` | `invite` | `invite` (single-use links), `closed` (admin creates accounts), `open` (anyone who reaches the page; HTTPS required). |
| `AUDIT_RETENTION_DAYS` | 365 | How long security events are kept. |
| `USDA_SHARED_DAILY_LIMIT` | 200 | Shared-key USDA lookups per person per day (0 = unlimited). |
| `TEST_ACCOUNT_ENABLED`, `TEST_ACCOUNT_AI`, `TEST_ACCOUNT_PASSWORD_FILE` | `false`, `false`, unset | Two test accounts for testers, `tester` and `tester-helper`, with one password from a file. They can use the server's AI only with `TEST_ACCOUNT_AI`. See [Test accounts for testers](users-and-keys.md#test-accounts-for-testers). |

## Care team {#care-team}

| Variable | Default | Purpose |
|---|---|---|
| `SHARING_ENABLED` | `false` | The Care team (also **Server administration → Server settings**): each person may let family or a dietitian with an account here see their log or help plan meals. While off, nobody sees anyone else's data ([Care team](../app/settings-and-keys.md#sharing)). |
| `CARE_NOTES_ENABLED` | `false` | Lets someone on a person's Care team write short notes for them (also **Server administration → Server settings**). Needs the Care team on. Notes never change any data. People can be told about new notes by email when `EMAIL_ENABLED` is on, and by notification when `REMINDERS_ENABLED` is on. |

## Email for password resets {#email}

Off by default. When on, people can add an email in **Settings → Account**, confirm it, and then use **Forgot your password?**
on the sign-in page. The link works once, for 1 hour ([design note 34][NOTE34]). People can also ask for an email when they have a new note. Without email, an admin makes reset links as
before. The server sends mail only to the mail server you set here.

| Variable | Default | Purpose |
|---|---|---|
| `EMAIL_ENABLED` | `false` | Turns it on. Needs `AUTH_MODE=local` and `PUBLIC_URL` (the links use it), or the server does not start. |
| `SMTP_HOST` | unset | Your mail server, for example `smtp.example.org`. Required when on. |
| `SMTP_PORT` | 587 | Its port (465 for `tls`). |
| `SMTP_SECURITY` | `starttls` | `starttls`, `tls`, or `none`. The certificate is always checked. `none` works only with a mail server on the same machine (`localhost`, `127.0.0.1`, `::1`). |
| `SMTP_USERNAME` | unset | The user name, if your mail server asks for one. |
| `SMTP_PASSWORD_FILE` | unset | A file holding its password. `SMTP_PASSWORD` is refused: use the file. |
| `SMTP_FROM` | unset | The sender, for example `kidney@example.org` or `Kidney Health <kidney@example.org>`. Required when on. |
| `SMTP_TIMEOUT_S` | 15 | Seconds to wait at each step. A send stops after twice this. |

Check it with **Server administration → About this server → Send a test email**. It goes to your own confirmed email.

## Reminders by phone notification {#reminders}

Off by default. When on, people can turn on notifications on their phone or computer in **Settings → Reminders** and get a
reminder at a time they choose to log a meal, plan tomorrow or log their weight ([design note 35][NOTE35]). The server then sends
to the push services of Apple, Google, Mozilla and Microsoft ([Network allowlist](network-allowlist.md)). Reminders are a
convenience, never a safety alert: the app tells people to rely on their CGM's alerts for lows.

| Variable | Default | Purpose |
|---|---|---|
| `REMINDERS_ENABLED` | `false` | Turns it on. Its own switch: `PUSH_ENABLED` is phone shortcuts. Needs `PUBLIC_URL` with `https://` and sign-in, or the server does not start. |
| `VAPID_SUBJECT` | unset | How the push services can reach you: `mailto:you@example.org` or an `https://` address. Required when on. |
| `VAPID_PRIVATE_KEY_FILE` | `DATA_DIR/vapid_private.pem` | The server's push key. Made once, mode 0600, when it does not exist in the data folder. `VAPID_PRIVATE_KEY` is refused: use the file. If the key changes, people turn notifications on again. |
| `REMINDERS_TIMEOUT_S` | 10 | Seconds to wait for a push service. A send stops after twice this. |

On iPhone, notifications work only in the app added to the Home Screen, on iOS 16.4 or later.

## Proxy sign-in (`AUTH_MODE=proxy`)

| Variable | Purpose |
|---|---|
| `TRUSTED_PROXY_USER_HEADER` | The identity header your proxy sets, for example `Remote-User`. Required. |
| `TRUSTED_PROXY_SECRET_FILE` | A long random value your proxy sends as `X-Proxy-Secret`. **Required**: without it the app refuses to start. |
| `TRUSTED_PROXY_SECRET_OPTIONAL` | `true` only for `tailscale serve`, which cannot add headers; logged as a warning. |
| `TRUSTED_PROXY_GROUPS_HEADER`, `TRUSTED_PROXY_ADMIN_GROUP` | Members of the admin group become admins. |
| `TRUSTED_PROXY_NAME_HEADER` | Display name. |
| `PROXY_AUTO_CREATE_USERS` | `false`: the admin creates each account first. |
| `PROXY_LOGOUT_URL` | Where "Sign out" goes. |

Proxy mode refuses to start if `TRUSTED_PROXIES` contains `0.0.0.0/0` or `::/0`
([design note 07][NOTE07]).

## Food data

| Variable | Default | Purpose |
|---|---|---|
| `OFF_ENABLED` | `false` | Barcode lookups contact Open Food Facts. The admin can also switch it on in Settings or on the setup screen. |
| `OFF_CONTACT` | the project URL | Goes in the User-Agent, as Open Food Facts asks ([Open Food Facts][OFF-API]); an email address is better. |
| `OFF_BASE_URL` | `https://world.openfoodfacts.org` | Env only (never editable in the app); `https://` required. |
| `OFF_RATE_PER_MINUTE` | 10 (at most 15) | Server-wide lookup pace. |
| `BARCODE_NEGATIVE_TTL_HOURS` | 24 | How long "not found" is remembered. |
| `USDA_BRANDED_BARCODE` | `true` | Look barcodes up in USDA FoodData Central first (needs a USDA key). Open Food Facts is then only the backup. |

Each of these except `OFF_BASE_URL` is also a server setting an admin can change in **Settings**; setting
the variable locks it. Each person still decides whether their own scans go to Open Food Facts
(**Settings → Food data**).

([design note 03][NOTE03])

## AI

| Variable | Default | Purpose |
|---|---|---|
| `AI_ENABLED` | `false` | Master switch (also **Server administration → Server settings**). While off, every AI route answers "not found" and nothing is sent anywhere. |
| `AI_PROVIDER`, `AI_BASE_URL`, `AI_MODEL` | unset | The server's shared provider: a preset (`openai`, `openrouter`, `nous_portal`, `ollama`, `lmstudio`, `llamacpp`, `vllm`, `litellm`, `hermes`, `openai_compatible`). Admins can add more in **Server administration → AI providers**. |
| `AI_API_KEY_FILE` | unset | The shared provider's key (`AI_API_KEY` also works; `OPENAI_API_KEY_FILE` for `openai`). Never stored in the database. |
| `AI_VISION_MODEL` | empty | Set it to enable label and plate photos. |
| `AI_PROVIDER_ROLE` | unset | `local` or `cloud`: which role the `AI_PROVIDER` provider has. `local` needs a private host (listed in `AI_PRIVATE_HOSTS`, a name by name) and is checked at start-up. Each AI feature (photos, meal ideas, describing a meal, Ask) uses the local or the cloud AI, whichever you pin it to; the default is local, so a feature stays off until a local AI exists. |
| `AI_CLOUD_PROVIDER`, `AI_CLOUD_BASE_URL`, `AI_CLOUD_MODEL`, `AI_CLOUD_VISION_MODEL` | unset | A second shared provider that is **always the cloud AI**, set the same way as `AI_PROVIDER` (any preset except `hermes`). With it set, `AI_PROVIDER_ROLE` must be `local`, and the cloud role cannot be changed in the app. It may sit on your LAN (a LiteLLM proxy with a cloud-only key); it is then listed in `AI_PRIVATE_HOSTS` too, and the start stops if it is not. Without `AI_CLOUD_VISION_MODEL`, photos use `AI_CLOUD_MODEL`; set it to `off` to keep photos away from the cloud. Lab report photos never go to it. |
| `AI_CLOUD_API_KEY_FILE` | unset | Its key (`AI_CLOUD_API_KEY` also works). Never stored in the database. |
| `AI_CLOUD_UPSTREAM` | unset | **Required** when the cloud AI is a server you run (`litellm`, `vllm`, `openai_compatible` and the other non-cloud presets): the plain name of the company it forwards to, for example `Anthropic`. People are told "Goes through your admin's LiteLLM proxy to Anthropic. Anthropic receives what is sent, under its own terms; your admin can read it too." A new name asks everyone again. Ignored, with a warning, for `openai`, `openrouter` and `nous_portal`. |
| `AI_CLOUD_TIMEOUT_S`, `AI_CLOUD_MAX_TOKENS`, `AI_CLOUD_CONTEXT_TOKENS`, `AI_CLOUD_STRUCTURED_OUTPUT`, `AI_CLOUD_REASONING_EFFORT` | the preset's, `1500`, `32768`, `auto`, the preset's | Like the `AI_` variables of the same name. The prompt budget is 32,768 tokens even for a self-hosted preset such as `litellm`. |
| `AI_ROUTE_RECIPES` | unset (`local`) | AI recipes, which send a recipe's foods and amounts (never its name, note, steps or link), and the words of a web page a person asks it to read a recipe from. The same values as `AI_ROUTE_MEAL_IDEAS`. |
| `AI_RECIPE_STEPS` | `false` | Cooking steps written by AI in AI recipes. Leave it off until a live run of `scripts/ai_eval.py` on your model shows no unsafe step. |
| `AI_ROUTE_LABS` | unset (`local`) | Reading a photo of a lab report: `local` or `off` only (`cloud` and `any` stop the start): a report can show a name and a date of birth, so it is read only by your local AI and is off without one. |
| `AI_ROUTE_PHOTOS`, `AI_ROUTE_MEAL_IDEAS`, `AI_ROUTE_DESCRIBE`, `AI_ROUTE_CHAT` | unset (`local`) | Pin a feature to `local`, `cloud`, `off` or `any` (the older rule: whichever shared provider a person chose). They also take `local_then_cloud` (Auto): the local AI first, and the cloud AI only when the local AI is unreachable, slow or has an error, or its answer fails the app's checks (never when it is over quota, set up wrongly or declines; only for people who agreed to the cloud host). Ask moves to the cloud AI only when the local AI is down as a message starts. Lab reports never use the cloud AI. Leave empty to choose in **Server administration → AI providers → Which AI does each feature use?**; a value here locks the choice. A server that already had a provider keeps `any` until an admin chooses. |
| `AI_ROUTE_ALLOW` | unset (both) | Which AIs each feature may use, as JSON, for example `{"chat": "local"}` keeps Ask off the cloud for everyone. Each of `photos`, `meal_ideas`, `describe`, `chat` and `recipes` is `both`, `local` or `cloud`. Leave empty to set it with the **Local AI** and **Cloud AI** checks in **Server administration → AI providers**. |
| `AI_PERSON_ROUTE_CHOICE_ENABLED` | `true` | Lets everyone check Local, Cloud or both for their own AI features. Each feature says what it sends to the cloud. A feature you set to `off` stays off, and lab report photos always stay on the local AI. Off: everyone but admins uses your routing. |
| `AI_EVAL_REPORTS_DIR` | unset | A folder, mounted read-only, with the `*.json` reports that `scripts/ai_eval.py` writes. **Server administration → AI providers → How well each AI is doing** then says, for each feature that is on, whether the model it uses passed the evaluation for the current prompts, and the start-up log warns about each one that failed or has no report. Unset: the screen says there is no reports folder. Mount the folder with `Volume=...:ro` (Quadlet), `volumes:` (compose) or a read-only `volumeMount` (Kubernetes); see the [AI guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/ai.md#how-well-each-ai-is-doing). |
| `AI_PRIVATE_HOSTS` | empty | `host:port` list that **shared** providers may reach on private addresses, for example `ollama:11434`. No wildcard; the old `ALLOW_PRIVATE_AI_HOSTS` is refused. |
| `AI_DENY_CIDRS` | empty | Addresses AI calls may never reach: add your own public (WAN) address. |
| `AI_ALLOW_USER_KEYS` / `AI_ALLOW_USER_BASE_URL` | `true` / `false` | Whether people may add their own key, or their own (public, HTTPS, port 443) address. |
| `AI_SHARED_DAILY_LIMIT` | 30 | Shared AI calls per person per day (photos and connection tests count). |
| `AI_MAX_CONCURRENCY` | 2 | AI calls at the same time on the whole server (one per person). |
| `AI_AUDIT_RETENTION_DAYS` | 0 | How many days the text of AI requests and replies is kept. 0, the default, keeps no text: only the time, feature, AI and outcome. |
| `AI_VISION_PLATE_ENABLED` / `AI_VISION_ALLOW_AGENT` | `false` / `false` | Plate photos; photos to a Hermes agent (which must also pass its tool check before every photo). |
| `AI_CHAT_ENABLED` | `false` | The **Ask** chat (also **Server administration → Server settings**): needs AI on; people who opted in get an Ask tab where the AI looks up their own numbers and the app checks every answer. One question can use up to 7 AI calls, each counted in the daily limit. While off, the Ask tab is not shown. |
| `AI_VOICE_ENABLED` | `false` | The Ask **microphone** (also **Server administration → Server settings**): needs Ask on and a transcription server (`STT_BASE_URL`). While off, there is no microphone. |
| `STT_BASE_URL`, `STT_MODEL`, `STT_API_KEY_FILE` | unset | The speech-to-text server for the microphone: one OpenAI-compatible server (a local container such as `deploy/compose.stt-whisper.yaml`, or a cloud service), its model name and, if it wants one, its key as a file. A server on your network must be listed in `AI_PRIVATE_HOSTS`, like an Ollama host. Recordings are turned into text and deleted, never stored. `STT_TIMEOUT_S` (60), `STT_DAILY_LIMIT` (100 per person per day) and `STT_MAX_AUDIO_BYTES` (1.5 MiB) tune it. |
| `AI_HTTP_PROXY` | unset | Explicit egress proxy; `HTTP(S)_PROXY` is ignored for AI on purpose. |
| `AI_ALLOW_TRUSTED_SAVES` | `false` | Lets a person trust **Ask** to save food and recipes without asking each time (also **Server administration → Server settings**). Needs Ask on. Off: Ask shows a card and saves only when the person taps **Save**. |
| `ASSISTANT_ENABLED` | `false` | Outside AI apps (also **Server administration → Server settings**): each person may make personal tokens for a chat assistant that reads their own food log and targets and, if the person checks "Can also save food and recipes" for that token, saves food and recipes, and, if the person checks "Also let it remember tastes" for that token, remembers likes and dislikes (at most 30 changes a day per token; never anything about treating a low). While off, no token works and none can be made. |

Also `AI_TIMEOUT_S`, `AI_VISION_TIMEOUT_S` (120), `AI_MAX_TOKENS` (1500), `AI_STRUCTURED_OUTPUT` (`auto`),
`AI_REASONING_EFFORT`, `AI_CONTEXT_TOKENS`, `AI_MAX_RESPONSE_BYTES`, `AI_OPENROUTER_ZDR` and `MAX_IMAGE_BYTES`
([design note 04][NOTE04]). Setup recipes (Ollama next to the app, Kubernetes, a dedicated tool-free Hermes
Agent profile, OpenAI, OpenRouter), the address rules and troubleshooting are in the repository's
[AI guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/ai.md).

## Phone shortcuts

| Variable | Default | Purpose |
|---|---|---|
| `PUSH_ENABLED` | `false` | Phone shortcuts (also **Server administration → Server settings**): each person may make device tokens (**Settings → Account → Your data → Phone shortcuts**) for an iPhone Shortcut that adds their weight and blood pressure to their own log at `POST /push/v1/body`, or a token for the iPhone app, which can also add the food, lab results and symptoms logged on the phone at `POST /push/v1/sync`. These tokens only add; they read nothing (a token both ways is the next row). While off, the routes answer `401` to everyone. The phone must reach the server (home network or your VPN); if a reverse proxy lists the paths it passes on, add `/push/v1/`. Nothing leaves the server for it ([design note 12][NOTE12]; [From a phone shortcut](../app/weight-and-blood-pressure.md#from-a-phone-shortcut)). |
| `PUSH_APP_SYNC` | `false` | The iPhone app both ways (also **Server administration → Server settings**), under `PUSH_ENABLED`: a person may make a token **for the iPhone app, both ways**. With it the app uses this server's AI and food services as that person, through `/push/v1/api/`, and can read and change their own data there. It can never change a password, a key, a token or the account, and it is never an admin. Lab reports still go only to a local AI. Off: such tokens answer `401`, and tokens that only add keep working. If a reverse proxy lists the paths it passes on, `/push/v1/` covers it ([design note 39][NOTE39]). |
| `HOUSEHOLD_PEOPLE_LIST` | `true` | Whether people in a household pick who to invite from a list (also **Server administration → Server settings**). The list has the name and user name of everyone with an account, and nothing else. Off: they type the exact user name, and a name nobody has gets the same answer as one that exists. The list is never shown while `REGISTRATION_MODE=open`. |
| `KITCHEN_ENABLED` | `false` | Kitchen Wall (also **Server administration → Server settings**): anyone in a household may make a token for the household's Kitchen Wall in **Settings → Household**. With it the wall reads the household's pantry and meal plan at `/push/v1/kitchen/` and, if they allow it, changes them and marks a planned meal cooked. It never sees anyone's log, profile, labs or notes. Off: no token can be made, and every token answers `401`. If a reverse proxy lists the paths it passes on, add `/push/v1/kitchen/`. |
| `ASSISTANT_TOKENS_DIR`, `ASSISTANT_TOKENS_CAN_SAVE`, `ASSISTANT_TOKENS_CAN_REMEMBER` | unset, `false`, `false` | Assistant tokens set on the server, for a family assistant. The folder has one file per person, named by their username, holding a `kha_` token you made. The tokens only read unless you allow saving or remembering tastes. Each shows as "Set by the server" and cannot be revoked in the app. Needs `ASSISTANT_ENABLED=true`. Env only. |
| `KITCHEN_WALL_TOKEN_FILE`, `KITCHEN_WALL_HOUSEHOLD`, `KITCHEN_WALL_CAN_CHANGE` | unset, the only household, `false` | A Kitchen Wall token set on the server instead of in **Settings → Household**, so one value in a secret store sets up both apps. The file holds a `khk_` token you made (`KITCHEN_WALL_TOKEN` is refused). The household is named as in Settings, and may be left out when there is only one. `KITCHEN_WALL_CAN_CHANGE=true` lets the wall change the pantry and plan. It shows as "Set by the server" and cannot be removed in the app. Needs `KITCHEN_ENABLED=true`. Env only. |
| `TOKENS_ALLOW_NEVER_EXPIRING` | `true` | Whether people may choose "Never (until you remove it)" when making a token for an outside AI app or a phone shortcut (also **Server administration → Server settings**). Off: every new token expires; tokens made before keep working until revoked. |
| `DEVICES_ENABLED`, `DEVICES_SYNC_HOURS` | `false`, `4` | Withings and Whoop (also **Server administration → Server settings**): each person may connect their own Withings scale or blood pressure monitor, or their Whoop strap, in **Settings → Withings and Whoop**, and the server fetches their data every few hours. Nothing about the person is sent to Withings or Whoop ([design note 27][NOTE27]; [From a Withings scale or monitor](../app/weight-and-blood-pressure.md#from-withings)). |
| `WITHINGS_ENABLED`, `WITHINGS_CLIENT_ID`, `WITHINGS_CLIENT_SECRET_FILE` | off | Your free Withings developer app. Its return address is `<PUBLIC_URL>/api/devices/withings/callback`; the client secret only as a file. The server then talks to `wbsapi.withings.net`. Step-by-step setup in the repository's [devices guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/devices.md). |
| `WHOOP_ENABLED`, `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET_FILE` | off | Your Whoop developer app (up to 10 Whoop members without Whoop's approval). Its return address is `<PUBLIC_URL>/api/devices/whoop/callback`; the client secret only as a file. The server then talks to `api.prod.whoop.com`. Same [devices guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/devices.md); Whoop's own [developer documentation][WHOOP-API]; [design note 28][NOTE28]. |
| `LIST_SYNC_ENABLED` | `false` | Your own list app (also **Server administration → Server settings**): each person may add their own Grocy, KitchenOwl or Mealie in **Settings → Shopping list app** and send the Plan's shopping list to it. Only the foods' names and amounts are sent ([design note 30][NOTE30]; [Send it to your own list app](../app/planning-and-menus.md#send-it-to-your-own-list-app)). It also lets each person link their pantry to their own Grocy and Tandoor ([Keep track of your pantry](../app/logging.md#keep-track-of-your-pantry)). |
| `LIST_SYNC_ALLOWED_HOSTS` | empty | The home addresses a list app may be on: host names, addresses or networks, comma-separated (`grocy.lan,192.168.1.0/24`). Every other private address is refused, cloud metadata addresses always; plain `http` only to these; redirects never followed. Env only. Behind an outbound proxy, put them in `NO_PROXY` too. Setup in the repository's [list app guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/list-sync.md). |
| `KITCHEN_SCALE_URL` | empty | A kitchen scale on your home Wi-Fi: `ws://192.168.1.40/snapshot` for a Half Decent Scale, or `http://192.168.1.41` for a home-made ESPHome scale or the board that listens to an Arboleaf Bluetooth scale: everyone signed in can use it in the food entry sheet ([With a kitchen scale](../app/logging.md#with-a-kitchen-scale)). Home-network addresses only; the server connects only while someone weighs and keeps no readings. Env only. Setup in the repository's [kitchen scale guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/kitchen-scale.md). |
| `INSTACART_ENABLED` | `false` | Open the shopping list at Instacart (also **Server administration → Server settings**). Needs `INSTACART_API_KEY_FILE`. The person sees the exact lines and confirms each time; only each food's name and amount are sent ([design note 33][NOTE33]; [Open it at Instacart](../app/planning-and-menus.md#open-it-at-instacart)). |
| `INSTACART_API_KEY_FILE`, `INSTACART_BASE_URL` | unset, `https://connect.instacart.com` | The server's own key from the Instacart Developer Dashboard, as a file only (`INSTACART_API_KEY` is refused), and the host. Use `https://connect.dev.instacart.tools` with a development key while Instacart reviews your production key. Env only. Setup in the repository's [Instacart guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/instacart.md). |
| `OFF_ACCOUNT_USER`, `OFF_ACCOUNT_PASSWORD_FILE` | unset | One Open Food Facts account for the server. With it, and Open Food Facts on, a person can send the label of a food they made or corrected ([Send your numbers to Open Food Facts](../app/barcode-and-photo.md#send-your-numbers-to-open-food-facts)). The user name is public, so do not use a person's name. Env only. |
| `GITHUB_ISSUES_TOKEN_FILE`, `GITHUB_ISSUES_REPO` | unset | Lets an admin turn an accepted problem or idea into a GitHub issue. A fine-grained token with Issues read and write on one repository, and that repository as `owner/name`. Off unless both are set. Only the title and text the admin approved are sent ([Report a problem or suggest something](../app/settings-and-keys.md#feedback)). |
| `RECIPE_IMPORT_ENABLED` | `false` | Recipe pages (also **Server administration → Server settings**): a person may paste a recipe page's link in **Plan → Import a recipe**, and the server opens that page from the internet (never a private address; at most 2 MiB, 15 seconds, 3 redirects) and keeps only the link. Pasting the ingredients works without it ([Import a recipe](../app/planning-and-menus.md#import-a-recipe)). |
| `RECIPE_SEARCH_URL` | unset | Your SearXNG server (JSON answers on). People can then find recipes on the web by name, when `RECIPE_IMPORT_ENABLED` is on. Only the search words are sent to it. It may be on your home network. |
| `RECIPE_READER_URL` | unset | Optional: your Firecrawl server. It opens a recipe page that turns the app away, and gives the AI the words of a page with no recipe data. Only the link is sent to it. |
| `OIDC_ENABLED`, `OIDC_PROVIDERS`, `OIDC_ONLY` | `false`, empty, `false` | Sign in with Authentik, Google or another provider, up to four at once, and optionally only with them. See [Accounts and keys](users-and-keys.md#sign-in-with-authentik-or-google) and the operator guide for every variable. |
| `AUTH_REQUIRE_TWO_STEP_ADMINS` | `false` | Admins must use two-step sign-in (also **Server administration → Server settings**): an admin opens Server administration only after turning it on in **Settings → Account → Two-step sign-in**. You can switch it on there only once your own two-step sign-in is on. No effect with a sign-in proxy ([design note 17][NOTE17]). |

## Send reports to GitHub {#github-issues}

People report problems and ideas in the app. Connect the server to GitHub, and an admin can send one there with **Send to GitHub** in
**Server administration → Feedback**.

1. On GitHub, open **Settings → Developer settings → Personal access tokens → Fine-grained tokens** and press **Generate new token**.
2. Under **Repository access**, pick **Only select repositories** and the one repository the reports go to.
3. Under **Permissions**, set **Issues** to **Read and write**. Leave the rest alone.
4. Save the token in a file on your server, and set `GITHUB_ISSUES_TOKEN_FILE` to the file and `GITHUB_ISSUES_REPO` to the repository
   as `owner/name`.
5. Restart the app. Each report now has a **Send to GitHub** button.

You read the exact text before it goes. A person's name is never added, links lose the codes that follow the address, and screenshots stay
on your server. To hand those to someone, use **Save the screenshots**.

## Meal guidance

`GUIDANCE_ENABLED` (`true`), `GUIDANCE_POOL_PER_ROLE` (200), `GUIDANCE_BEAM_WIDTH` (16)
([design note 06][NOTE06]).

| Variable | Default | Purpose |
|---|---|---|
| `PLAN_DAYS_MAX` | 60 | The most days **Plan several days** makes at once (1–90). Each day takes about 30 ms on a laptop; lower it on a small server. |
| `PLAN_DAYS_AI_MAX` | 31 | The most days at once for a plan made with AI (1–90, never more than `PLAN_DAYS_MAX`). It has no effect yet: **Plan several days** uses no AI. |

## The handbook at `/learn`

| Variable | Default | Purpose |
|---|---|---|
| `HANDBOOK_DIR` | `/app/learn` in the image; `handbook/site` in a checkout | The built handbook, served at `/learn/` with no sign-in. Without an `index.html` there, `/learn` answers 404 and the app's **Learn** links go to `HANDBOOK_PUBLIC_URL`, or are hidden when that is not set. |
| `HANDBOOK_PUBLIC_URL` | empty | A published copy (for example on GitHub Pages), `https://` or `http://` only: where the Learn links go when this server has no handbook, and the "public copy" link in **Settings → About & privacy**. |

The image builds the handbook in a separate stage, so it needs no internet at runtime
([design note 08][NOTE08]; [Building the handbook](building-the-handbook.md)). The app reads the site
once when it starts, to compute the handbook's security policy, so restart it after rebuilding the
handbook in place. A broken build (a page that is not UTF-8, or far more inline scripts than the theme
uses) is not served: the log says why, and the food log itself keeps working. To serve the handbook
from its own host name instead, see [Security](security.md#serving-learn-from-its-own-origin-optional)
and the [operator security guide](https://github.com/ksullivan86/kidney-health/blob/main/docs/security.md#the-handbook-at-learn-its-own-policy-and-its-own-origin).

## Set it up by code

Every setting in **Server administration → Server settings** has a variable, so a script or an AI agent
can set a server up with no clicks. With `ADMIN_USERNAME` and `ADMIN_PASSWORD_FILE` the first admin is
made from a file too ([Users and keys](users-and-keys.md)).

A variable locks its setting. To give only a **first value**, list the variable in
`SETTINGS_INITIAL_ONLY` (a comma list, or `*` for all). On the first start that sees it, the server
writes the value and notes it in the activity log. After that an admin can change it in the app, and a
restart keeps their choice. If you change the variable later, the server uses the new value at its next
start, unless an admin has chosen one in the app ([design note 20][NOTE20]).

| Variable | Default | Purpose |
|---|---|---|
| `SETTINGS_INITIAL_ONLY` | empty | The variables that are first values, not locks. A name that is not a setting's variable stops the start. |
| `INSTANCE_NAME`, `REGISTRATION_MODE`, `INVITE_TTL_DAYS`, `AUDIT_RETENTION_DAYS` | Kidney Health, `invite`, 7, 365 | The server's name, who may make an account, how long an invite link works, how long the activity log is kept. |
| `USDA_SHARED_ENABLED`, `USDA_ALLOW_USER_KEYS`, `USDA_SHARED_DAILY_LIMIT` | `true`, `true`, 200 | The server's USDA key: shared or not, people's own keys allowed or not, searches per person per day. |
| `LAB_RULES_ENABLED`, `LAB_FRESH_DAYS_POTASSIUM`, `_PHOSPHATE`, `_ALBUMIN`, `_BICARBONATE`, `DEFAULT_ACTIVITY` | `true`, 90, 90, 180, 180, `inactive` | Whether lab results change suggested targets, how long each result counts, and the activity level used until a person picks theirs. |
| `UI_THEME`, `LAB_UNITS`, `WEIGHT_UNITS`, `HEIGHT_UNITS` | `system`, `us`, `lb`, `ft_in` | The theme and units for people who have not picked their own. A lock stops people picking, so list these in `SETTINGS_INITIAL_ONLY`. |

`python -m app.admin env-template` prints all of these as a `.env` file to fill in, with each one's values and
default (`--initial-only` starts it with `SETTINGS_INITIAL_ONLY=*`). Run `python -m app.admin check` in the container
before the first start: it stops on any mistake and
lists which settings are locked and which are first values. Each person's own choices, like their
targets and whether they use AI, stay theirs to make in the app.

## Example: Quadlet behind Caddy on the same host

```ini
Environment=SECRET_KEY_FILE=/run/secrets/secret_key
Environment=PUBLIC_URL=https://food.home.example.net:8443
Environment=TRUSTED_PROXIES=<address>          # the peer address the app's log shows for Caddy
Environment=AUTH_MODE=local
```

## If something goes wrong

- **The app exits at start with a message naming a variable**: fix that variable; the message says how.
- **`SECRET_KEY_FILE points to ..., which does not exist`**: create the secret, or fix its file mode.
- **A setting is grayed out in the app**: it is set here; change it here and restart, or list it in
  `SETTINGS_INITIAL_ONLY` to make it a first value.
- More: [Troubleshooting](troubleshooting.md).

## Related pages

- [Users and keys](users-and-keys.md) · [Security](security.md) · [Network allowlist](network-allowlist.md) · [HTTPS for phones](https.md)

## Sources

- [Design note 01][NOTE01] §5.5 and [design note 07][NOTE07] §4.3: the variables and their rules.
- [Design note 03][NOTE03] R10; [design note 04][NOTE04] R4; [design note 06][NOTE06] §4.14; [design note 08][NOTE08] §4.6.
- [Design note 12][NOTE12] §4.4: the `PUSH_ENABLED` switch.
- [Design note 39][NOTE39] §5.1: the `PUSH_APP_SYNC` switch.
- [Design note 20][NOTE20]: first values from the environment.
- [Design note 34][NOTE34]: password reset by email.
- [Design note 35][NOTE35]: reminders by phone notification.
- [Deployment guide][DEPLOY]; [operator security guide][SECDOC].
- [NIST SP 800-63B-4][NIST-63B4]; [USDA FoodData Central API guide][FDC-API]; [Open Food Facts API][OFF-API].
