# Deployment guide (v0.13)

How to run the Kidney Health food log on **rootless** Podman, rootless Docker or Kubernetes
(Talos), set it up on first start, keep its database safe, and upgrade it. Everything the app needs
is in one container image; all state is one SQLite database.

Read with it: [`security.md`](security.md) (what the defaults protect, per-runtime checklists, the
`TRUSTED_PROXIES` table), [`https.md`](https.md) (HTTPS so phones can install the app) and
[`network-allowlist.md`](network-allowlist.md) (outbound hosts). The design behind this page is
[`docs/dev/research/01-rootless-and-security.md`](dev/research/01-rootless-and-security.md).

Contents:
[What you are deploying](#what-you-are-deploying) ·
[Before you start](#before-you-start) ·
[Configuration](#configuration) ·
[First run](#first-run) ·
[Rootless Podman with Quadlet](#rootless-podman-with-quadlet-recommended) ·
[Compose](#compose-podman-compose-or-docker-compose) ·
[Rootless Docker](#rootless-docker) ·
[Kubernetes (Talos)](#kubernetes-talos) ·
[Sign-in modes](#sign-in-modes) ·
[Backups and restore](#backups-and-restore) ·
[Upgrades](#upgrades) ·
[Building the image yourself](#building-the-image-yourself) ·
[Local development run](#local-development-run) ·
[Troubleshooting](#troubleshooting)

## What you are deploying

| Fact | Value |
|---|---|
| Image | `ghcr.io/ksullivan86/kidney-health` (linux/amd64 + linux/arm64), based on Chainguard Python (no shell, no pip, no package manager). Pulls need no login once the GHCR package is public; if a pull asks for credentials (`401`, `denied`), the package is private: its owner sets it public under the package's *Package settings* (a repository's visibility does not carry over to its packages). |
| Tags | `0.73` = the current 0.73.x release (**track this**); `0.73.0` = one release; `latest` = the newest release; `edge` and `sha-<short>` = every push to `main` (testing only) |
| Verify | `scripts/verify-image.sh 0.73.0` checks the signature and attestations and prints the digest to pin ([`SECURITY.md`](../SECURITY.md)) |
| Listens on | TCP **8000**, plain HTTP: put HTTPS on a reverse proxy ([`https.md`](https.md)) |
| Runs as | UID **10001**, GID 10001 (works with any UID whose GID is 0, too); no capabilities |
| Writes | only `/data` (`kidney.db`, its `-wal`/`-shm` files) and `/tmp`; the root filesystem can be read-only |
| Secrets | files: `SECRET_KEY_FILE`, `USDA_API_KEY_FILE`, ... (never environment variables) |
| Health | `GET /healthz` → `{"status":"ok","foods":900}`; in the image: `python -m app.healthcheck` |
| Admin CLI | `python -m app.admin backup|check|restore-check|rotate-secret-key|reencrypt|settings|create-admin|reset-password` (no shell needed) |
| Patient handbook | built into the image and served at **`/learn/`** (no sign-in, no internet needed); the app's **Learn** entry opens it |
| Outbound network | none until you turn a feature on ([`network-allowlist.md`](network-allowlist.md)) |
| Footprint | about 60–100 MB RAM; the shipped limits are 512 MiB and 128 PIDs |
| License | PolyForm Noncommercial 1.0.0 (personal and noncommercial use) |

**Rules that follow from SQLite:** exactly one container per database (never two containers or
two pods on the same volume), a `ReadWriteOnce` volume, and a `Recreate` rollout on Kubernetes. The
shipped files already do this.

## Before you start

### Rootless prerequisites (Podman or Docker)

1. **Subordinate IDs.** `grep "^$USER:" /etc/subuid /etc/subgid` must show a range of at least
   65 536 IDs. Otherwise:
   `sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 "$USER"`, then
   `podman system migrate`. Also install `newuidmap`/`newgidmap` (package `uidmap` or `shadow-utils`).
2. **Linger**, so the container runs without an open login and starts at boot:
   `sudo loginctl enable-linger "$USER"`.
3. **cgroup v2** (`stat -fc %T /sys/fs/cgroup` prints `cgroup2fs`). systemd delegates the **memory**
   and **pids** controllers to users by default, which is what the shipped limits use. CPU limits
   (`--cpus`) need the cpu controller delegated too:

   ```ini
   # /etc/systemd/system/user@.service.d/delegate.conf, then: sudo systemctl daemon-reload
   [Service]
   Delegate=cpu cpuset io memory pids
   ```
4. **Networking (Podman).** pasta is the rootless default since Podman 5.0 (Podman 6 removed
   slirp4netns). On Podman 4.9 (Ubuntu 24.04) install the `passt` package; the Quadlet unit sets
   `Network=pasta` because slirp4netns would show every client as `10.0.2.100`.

### User namespaces: keep the default

Under rootless Podman your UID is container root and container UID *n* maps to a subordinate UID.
The app's UID 10001 is therefore an unused subordinate UID on the host: **not root and not you**.

* **Do not use `--userns=keep-id`** (or `UserNS=keep-id`) for this app outside development: it maps
  *your own* UID to 10001, so an escaped process could read `~/.ssh`, your other containers and any
  agent keys. Older versions of this guide recommended it; that advice is withdrawn.
* `--userns=auto` (Quadlet `UserNS=auto`) gives the container its own slice of your subordinate
  range, which also isolates it from your other containers. Use it with a named volume, or with
  `:U` on a bind mount. It is an advanced option because the `podman unshare chown` recipes below
  no longer apply.

### Volumes, `:U` and `:Z`

* A **named volume** that starts empty is populated from the image's `/data` (owner 10001, group 0,
  mode 0770): nothing to chown. This is the default everywhere.
* A **bind mount** must be writable by 10001: either `podman unshare chown -R 10001:0 DIR`, or the
  `:U` volume option (chowns it to the container user on every start; `/data` is small, so that is
  cheap). On SELinux hosts (Fedora, RHEL, Alma) add `:Z`. Example: `-v ~/kidney-data:/data:Z,U`.
  **Never** use `:U` or `:Z` on `$HOME` itself or a system directory.
* Never use `--security-opt label=disable`.

### Plan HTTPS and the URL first

Phones need HTTPS for offline mode, the barcode camera and secure sign-in. Pick the address people
will type **before** anyone installs the app on a phone; changing it later creates a new, empty app
on every phone. The four options are in [`https.md`](https.md).

**Reaching it over a VPN** (NetBird, Tailscale, WireGuard). The VPN is part of your network, not of the app: the app
answers whatever reaches it and cannot change how the tunnel carries packets. If the server sits behind a NetBird
routing peer, set up MSS clamping on that peer, or run NetBird on the server itself, when you install it. Otherwise
large files can stall over the VPN and only the header shows. If you open the app by a NetBird name, add that name to
`ALLOWED_HOSTS`. Details and checks: [Only the header shows over a VPN](#only-the-header-shows-over-a-vpn).

## Configuration

Set these as environment variables (Quadlet `Environment=`, `deploy/.env` for compose, `env:` in
Kubernetes). Every **secret** is given as a file through its `*_FILE` variable; setting both `NAME`
and `NAME_FILE` is a start-up error, an empty file means "unset", and trailing newlines are ignored.
A server setting set here is **locked**: the Settings screen shows it as "set by server". To give
only a **first value** that an admin can change in the app later, list the variable in
`SETTINGS_INITIAL_ONLY` ([Set it up by code](#set-it-up-by-code)). An **empty** value counts as
unset, so `deploy/.env` can leave a key blank and an admin still chooses in the app. The complete
list with defaults is at the top of [`app/config.py`](../app/config.py) and in
[`app/settings_registry.py`](../app/settings_registry.py).

**Outbound connections.** Meal guidance and everything else in the app work with no internet access.
Each feature that contacts the internet is off until you switch it on and then reaches only its own host:
USDA search (`api.nal.usda.gov`, when a USDA key is set), Open Food Facts (`world.openfoodfacts.org`, and `images.openfoodfacts.org` for product photos),
the AI provider you configure, and the breached-password check (`api.pwnedpasswords.com`). Every
request goes through the app's address check (no private, loopback or metadata addresses unless
listed). Firewall rules per host: [network-allowlist.md](network-allowlist.md); the Kubernetes
NetworkPolicy and the compose, Quadlet and `.env.example` comments name the same hosts.

| Variable | Default | Purpose |
|---|---|---|
| `PUBLIC_URL` | unset | The URL people type, e.g. `https://food.home.example.net`. Its host passes the Host check, browsers' `Origin` must match it, and invite/reset links and the setup line use it. **Set it whenever you use a host name.** |
| `ALLOWED_HOSTS` | localhost, IP literals and the `PUBLIC_URL` host | Extra host names (comma list, `*.example.org` wildcards). Any other `Host` gets `400 Unknown host` (DNS-rebinding defense) and one log line naming it. |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` | Addresses whose `X-Forwarded-For`/`-Proto` are believed. **Depends on your engine**: see [`security.md` §4](security.md#4-proxy-trust-trusted_proxies-per-topology). |
| `UVICORN_ACCESS_LOG` | `false` | Writes one line per request to the container's output. Off by default, because the engine keeps that output on disk and a page load is about 120 requests. Turn it on to look into a problem. |
| `UVICORN_LIMIT_CONCURRENCY` | `512` | Most open connections; beyond it the server answers 503. A page load asks for about 120 files at once, so keep it well above that. Before 0.12.1 the image had 64, which a reverse proxy that opens one connection per request could hit: only the header showed. |
| `AUTH_MODE` | `local` | `local` (accounts with passwords), `proxy` (identity from Authelia, Authentik or `tailscale serve`), `none` (no sign-in). See [Sign-in modes](#sign-in-modes). |
| `SECRET_KEY_FILE` | auto-generated `/data/secret.key` with a warning | Encrypts stored API keys. One key per line, ≥ 32 characters. Every shipped profile mounts it from the engine's secret store, **outside** the data volume. |
| `USDA_API_KEY_FILE` | unset | Adds USDA results to the food search (free key: <https://fdc.nal.usda.gov/api-key-signup>; `DEMO_KEY` allows 30 requests per hour). |
| `ADMIN_USERNAME` + `ADMIN_PASSWORD_FILE` | unset | First run only: create the admin from a file instead of the setup code (GitOps). |
| `TRUSTED_PROXY_USER_HEADER`, `TRUSTED_PROXY_SECRET_FILE` | unset | `AUTH_MODE=proxy`: the identity header (`Remote-User`) and the shared secret the proxy sends as `X-Proxy-Secret`. |
| `ALLOW_INSECURE_HTTP` | automatic | Plain-HTTP sign-in from other machines is allowed while only one account exists, refused once there are two. |
| `SESSION_IDLE_DAYS`, `SESSION_MAX_DAYS` | 14, 30 | Sign-in lifetime. |
| `LOG_LEVEL` | `INFO` | `DEBUG` shows more; secrets are redacted from logs either way. |
| `MAX_BODY_BYTES`, `MAX_IMAGE_BYTES` | 1 MiB, 4 MiB | Request size limits (JSON; photos). |
| `MAX_IMPORT_BYTES` | 16 MiB | Size limit of `POST /api/me/import` only (a person's own `export.json`; a year at eight entries a day is about 3.5 MB). A file at the limit needs about 90 MB of extra memory for a moment. |
| `HSTS_MAX_AGE` | 31536000 | Sent only over HTTPS; `0` disables it. |
| `ENABLE_API_DOCS` | `false` | `/docs`, `/redoc` and `/openapi.json`, with a relaxed CSP on those paths only. **Development machines only.** They answer without a sign-in, and `/docs` and `/redoc` load scripts from a CDN (`cdn.jsdelivr.net`), which breaks the rule that the browser loads nothing from outside the server. The app logs a warning at start-up when it is on. |
| `PWA_ENABLED` | `true` | `false` is the kill switch for the offline service worker. |
| `DATA_DIR` | `/data` in the image | Where `kidney.db` lives. |
| `HANDBOOK_DIR` | `/app/learn` in the image; `handbook/site` in a checkout | The built handbook served at `/learn/`. Without an `index.html` there, `/learn` answers 404 and the app's Learn links use `HANDBOOK_PUBLIC_URL`, or are hidden. The app reads the site once at start: restart it after rebuilding the handbook in place. |
| `HANDBOOK_PUBLIC_URL` | unset | A published copy of the handbook (for example GitHub Pages), `http(s)://` only: where Learn links point when this server has no handbook, and the "public copy" link in Settings → About & privacy. |
| `PASSWORD_BREACH_CHECK` | `false` | Refuse new passwords found in the Have I Been Pwned list (only the first 5 characters of the password's SHA-1 leave the server, to `api.pwnedpasswords.com`). |
| `OFF_ENABLED`, `OFF_CONTACT` | off; the project URL | Open Food Facts barcode lookups (only the barcode digits go to `world.openfoodfacts.org`, and only for people who agreed in Settings → Food data) and the contact sent in their `User-Agent`. `OFF_RATE_PER_MINUTE` (10, at most 15), `BARCODE_NEGATIVE_TTL_HOURS` (24) and `USDA_BRANDED_BARCODE` (`true`: with a USDA key, a barcode is looked up in USDA's branded foods first, and Open Food Facts is the backup) tune them. See [barcode-and-photos.md](barcode-and-photos.md). |
| `OFF_ACCOUNT_USER`, `OFF_ACCOUNT_PASSWORD_FILE` (or `OFF_ACCOUNT_PASSWORD`) | unset | One Open Food Facts account for the server. With it, and Open Food Facts on, a person can send the label of a food they made or corrected, by hand, one at a time. The user name is public there, so do not use a person's name or an email address. See [barcode-and-photos.md](barcode-and-photos.md#send-a-label-to-open-food-facts). |
| `GUIDANCE_ENABLED` | `true` | Rule-based meal guidance (What fits now, swaps, Plan the rest of my day, insights). It runs on the server and sends nothing out. `GUIDANCE_POOL_PER_ROLE` (200) and `GUIDANCE_BEAM_WIDTH` (16) make planning cheaper on a small server. See [guidance.md](guidance.md). |
| `PLAN_DAYS_MAX`, `PLAN_DAYS_AI_MAX` | 60; 31 | The most days **Plan several days** plans at once (1 to 90), and the most when its ideas come from AI (never more than `PLAN_DAYS_MAX`; each day costs AI calls). Today the several-days plan uses only the app's own rules, so `PLAN_DAYS_AI_MAX` changes nothing yet. A 60-day plan takes about 2 seconds on a laptop; lower `PLAN_DAYS_MAX` on a small server such as a Raspberry Pi. Also in Server administration → Server settings. See [guidance.md](guidance.md#several-days-at-once). |
| `AI_ENABLED` and the other `AI_*` | AI off | Optional AI features. `AI_ENABLED` is the server-wide switch (also in Server administration); the provider is env-only: `AI_PROVIDER`, `AI_BASE_URL`, `AI_MODEL`, `AI_VISION_MODEL`, `AI_API_KEY_FILE`, `AI_PRIVATE_HOSTS` for a server on your LAN. `AI_CLOUD_PROVIDER` with `AI_CLOUD_BASE_URL`, `AI_CLOUD_MODEL`, `AI_CLOUD_VISION_MODEL` and `AI_CLOUD_API_KEY_FILE` adds a second provider that is always the cloud AI (for a LiteLLM proxy or another server you run, `AI_CLOUD_UPSTREAM` names the company it forwards to). `AI_CHAT_ENABLED` (off by default) adds the Ask chat screen. `AI_PROVIDER_ROLE=local` marks the first provider as your local AI, and each feature (photos, meal ideas, describe a meal, Ask) uses the local or the cloud AI you pin it to (`AI_ROUTE_*`; default local, so off until a local AI exists); reading a photo of a lab report (`AI_ROUTE_LABS`) is local or off only. Each person still opts in. Full list and recipes: [ai.md](ai.md), among them [a local AI and a cloud AI, both from the environment](ai.md#a-local-ai-and-a-cloud-ai-both-from-the-environment); a local Ollama: `deploy/compose.ai-ollama.yaml`. |
| `AI_EVAL_REPORTS_DIR` | unset | A folder with the `*.json` reports `scripts/ai_eval.py` writes, mounted **read-only** (Quadlet `Volume=...:/ai-eval:ro,Z`, compose `volumes:`, Kubernetes `volumeMounts` with `readOnly: true`). Server administration → AI providers then says, per feature, whether the model in use passed the evaluation, and the start-up log warns about each one that failed or has no report. The mount recipes and what is read are in [ai.md](ai.md#how-well-each-ai-is-doing). |
| `STT_BASE_URL`, `STT_MODEL`, `STT_API_KEY_FILE`, `AI_VOICE_ENABLED` | voice off | Speech to text for the Ask **microphone**: one OpenAI-compatible transcription server (`{STT_BASE_URL}/audio/transcriptions`, the base ends in `/v1`), its model name and, if it wants one, its key as a file. The address follows the AI rules: a LAN host must be in `AI_PRIVATE_HOSTS`. `AI_VOICE_ENABLED` (off by default; also in Server administration; needs Ask) switches the button on; each person agrees on first use. `STT_TIMEOUT_S` (60), `STT_DAILY_LIMIT` (100 per person per day) and `STT_MAX_AUDIO_BYTES` (1.5 MiB) tune it. Recordings are transcribed and deleted, never stored; the browser's own speech recognition is never used. A local container: `deploy/compose.stt-whisper.yaml`. See [ai.md](ai.md#voice-input-speech-to-text). |
| `ASSISTANT_ENABLED` | `false` | Assistant access: each person may make personal tokens (Settings → Outside AI apps) for a chat assistant that reads their own food log and targets and, if the person checks "Can also save food and recipes" for that token, saves food and recipes, and, if the person checks "Also let it remember tastes" for that token, remembers likes and dislikes (at most 30 changes a day per token; never anything about treating a low). Also in Server administration → Server settings. Nothing leaves the server for it. See [assistant.md](assistant.md). |
| `ASSISTANT_TOKENS_DIR`, `ASSISTANT_TOKENS_CAN_SAVE`, `ASSISTANT_TOKENS_CAN_REMEMBER` | unset, `false`, `false` | One assistant token per person set by the server, for a family assistant: a folder with one file per person, named by their username, each holding a `kha_` token. See [assistant.md](assistant.md#tokens-from-the-server-for-a-family-assistant). Env only. |
| `TOKENS_ALLOW_NEVER_EXPIRING` | `true` | Whether a person may choose "Never (until you remove it)" when making a token for an outside AI app or a phone shortcut. Off: every new token expires after 30, 90 or 365 days; tokens made before keep working until they are removed. Also in Server administration → Server settings. |
| `PUSH_ENABLED` | `false` | Phone shortcuts: each person may make device tokens (Settings → Account → Your data → Phone shortcuts) that an iPhone Shortcut uses to add weights and blood pressure readings to that person's own log at `POST /push/v1/body`. A token can only add: it reads nothing. Also in Server administration → Server settings. The phone must reach the server (home network or your VPN); a reverse proxy that lists paths needs `/push/v1/`. Nothing leaves the server for it. See [push.md](push.md). |
| `SHARING_ENABLED` | `false` | The Care team: each person may add family, a caregiver or a dietitian with an account on this server, by user name or with a link. A Viewer reads the parts that were checked (food log, lab results, weight and blood pressure, symptoms, activity and recovery) and never changes anything; a Care helper can also plan meals and use the shopping list. Either side can stop it at any time. Also in Server administration → Server settings → Care team. Nothing leaves the server for it. See [accounts.md](accounts.md#care-team). |
| `CARE_NOTES_ENABLED` | `false` | Notes from the Care team. Needs `SHARING_ENABLED`. A person can make someone on their Care team a Clinician, or turn on **Write notes for me**, and that person can write short notes the person reads in their own app. Only the two of them see a note. Notes never change any data, and the app does not check who someone is. Also in Server administration → Server settings → Care team. See [accounts.md](accounts.md#care-team). |
| `DEVICES_ENABLED`, `DEVICES_SYNC_HOURS` | `false`, `4` | Withings and Whoop: each person may connect their own Withings scale or blood pressure monitor, or their Whoop strap, in Settings → Withings and Whoop, and the server fetches their data every `DEVICES_SYNC_HOURS` hours (1 to 24). Nothing about the person is sent to either company. Also in Server administration → Server settings → Withings and Whoop. Needs Withings or Whoop set up (next rows). See [devices.md](devices.md). |
| `WITHINGS_ENABLED`, `WITHINGS_CLIENT_ID`, `WITHINGS_CLIENT_SECRET_FILE` | off | Your free Withings developer app ([setup](devices.md#set-it-up-server-owner)). Needs `PUBLIC_URL`; the app's return address is `<PUBLIC_URL>/api/devices/withings/callback`. The client secret **only as a file** (`WITHINGS_CLIENT_SECRET` stops the start). Env only, never changed in the app. The server then talks to `wbsapi.withings.net`. |
| `WHOOP_ENABLED`, `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET_FILE` | off | Your Whoop developer app ([setup](devices.md#whoop)); up to 10 Whoop members without Whoop's approval. Needs `PUBLIC_URL`; the app's return address is `<PUBLIC_URL>/api/devices/whoop/callback`. The client secret **only as a file** (`WHOOP_CLIENT_SECRET` stops the start). Env only, never changed in the app. The server then talks to `api.prod.whoop.com`. |
| `LIST_SYNC_ENABLED`, `LIST_SYNC_ALLOWED_HOSTS` | `false`, empty | Your own list app: each person may send the Plan's shopping list to their own Grocy, KitchenOwl or Mealie, with its address and their key in Settings → Shopping list app. Only the foods' names and amounts are sent. A list app on a home address (`192.168.x.x`, `grocy.lan`, a container name) is refused unless `LIST_SYNC_ALLOWED_HOSTS` lists its host name, address or network (comma list; env only); plain `http` only to such an address. The switch is also in Server administration → Server settings. See [list-sync.md](list-sync.md). |
| `KITCHEN_SCALE_URL` | empty | A kitchen scale on your home Wi-Fi, such as `ws://192.168.1.40/snapshot` (a Half Decent Scale with firmware 3.0 or later). Everyone signed in can then use it in the food entry sheet. It must be a home-network address: a public one is refused at every connection. The server connects only while someone has the scale panel open and keeps no readings. Env only. See [kitchen-scale.md](kitchen-scale.md). |
| `KITCHEN_SCALE_NAME` | Kitchen scale | The name the app shows for the `KITCHEN_SCALE_URL` scale, up to 40 characters. |
| `KITCHEN_SCALES` | empty | Up to 4 more scales, as `Name=address` pairs separated by `;`, such as `Soup scale=http://soup-scale.home.arpa`. Each address is checked like `KITCHEN_SCALE_URL`. See [kitchen-scale.md](kitchen-scale.md#more-than-one-scale). |
| `INSTACART_ENABLED`, `INSTACART_API_KEY_FILE`, `INSTACART_BASE_URL` | `false`, unset, `https://connect.instacart.com` | Open the shopping list at Instacart: Plan → Shopping list → **Open in Instacart** shows the exact lines, and on the person's OK the server sends Instacart each food's name and amount and opens the page it makes. Needs the server's own Instacart Developer Platform key, as a file only (`INSTACART_API_KEY` is refused). `INSTACART_BASE_URL=https://connect.dev.instacart.tools` with a development key while Instacart reviews your production key. The switch is also in Server administration → Server settings. See [instacart.md](instacart.md). |
| `GITHUB_ISSUES_TOKEN_FILE` (or `GITHUB_ISSUES_TOKEN`), `GITHUB_ISSUES_REPO` | unset | Lets an admin turn an accepted problem or idea into a GitHub issue from Server administration → Feedback. The token is a fine-grained GitHub token with Issues read and write on one repository; the repository is `owner/name`. Off unless both are set. Only the title and text the admin approved go out, with the app version: never a name or anything from the log. See [accounts.md](accounts.md#report-a-problem-or-suggest-something). |
| `EMAIL_ENABLED`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD_FILE`, `SMTP_FROM`, `SMTP_TIMEOUT_S` | `false`, unset, `587`, `starttls`, unset, unset, unset, `15` | Password reset by email: people add and confirm an email in Settings → Account, then use **Forgot your password?** on the sign-in page (a link for 1 hour). People can also ask for "you have a new note" emails. Needs `AUTH_MODE=local`, `PUBLIC_URL`, `SMTP_HOST` and `SMTP_FROM`, or the server does not start. `SMTP_SECURITY` is `starttls`, `tls` or `none` (`none` only to a mail server on this machine). The password **only as a file** (`SMTP_PASSWORD` stops the start). Env only. The server then talks to your mail server. See [accounts.md](accounts.md#password-reset-by-email). |
| `REMINDERS_ENABLED`, `VAPID_SUBJECT`, `VAPID_PRIVATE_KEY_FILE`, `REMINDERS_TIMEOUT_S` | `false`, unset, `$DATA_DIR/vapid_private.pem`, `10` | Reminders by phone notification: people turn on notifications on their phone or computer in Settings → Reminders and choose times to log a meal, plan tomorrow or log their weight. People can also ask to be told about new notes from their Care team. Its own switch (`PUSH_ENABLED` is phone shortcuts). Needs `PUBLIC_URL` with https (http only for localhost), `VAPID_SUBJECT` (`mailto:` or `https:`) and a sign-in mode other than `none`, or the server does not start. The push key is made once, mode 0600, in `DATA_DIR`; give your own **only as a file** (`VAPID_PRIVATE_KEY` stops the start). Env only. The server then sends to the push services of Apple, Google, Mozilla and Microsoft. See [reminders.md](reminders.md). |
| `RECIPE_IMPORT_ENABLED` | `false` | Recipe pages: a person may paste a recipe page's link in Plan → Import a recipe, and the server opens that page from the internet (never a private address; 2 MiB, 15 seconds, 3 redirects) and reads its recipe data. Pasting the ingredients works without it. Also in Server administration → Server settings. See [recipe-import.md](recipe-import.md). |
| `RECIPE_SEARCH_URL` | unset | Your SearXNG server (JSON answers on). People can then find recipes on the web by name, when `RECIPE_IMPORT_ENABLED` is on. Only the search words are sent to it. See [recipe-import.md](recipe-import.md#find-recipes-on-the-web-server-owner). |
| `RECIPE_READER_URL` | unset | Optional: your Firecrawl server. It opens a recipe page that turns the app away, and gives the AI the words of a page with no recipe data. Only the link is sent to it. |
| `TEST_ACCOUNT_ENABLED`, `TEST_ACCOUNT_PASSWORD_FILE`, `TEST_ACCOUNT_AI` | `false`, unset, `false` | Two accounts for people who test the app on your server: `tester` (the sample person Sam, with a month of food, lab results and weights) and `tester-helper` (a Care helper on Sam's Care team). Their one password **only as a file** (`TEST_ACCOUNT_PASSWORD` stops the start); a missing or weak file makes nothing and says why in the log and in Server administration → Test accounts. They are never admins, are on a Care team only with each other, and the server's AI is off for them unless `TEST_ACCOUNT_AI=true`. Turned off, they are disabled and signed out. Needs `AUTH_MODE=local` and HTTPS. Also in Server administration → Server settings → Test accounts. Reset puts both back to the start. See [test-the-full-app.md](test-the-full-app.md). |
| `OIDC_ENABLED`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET_FILE` | off | Sign in with Authentik, Google or another OpenID Connect provider ([setup](#sign-in-with-a-provider-authentik-or-google)). Needs `AUTH_MODE=local` and `PUBLIC_URL`. The issuer exactly as the provider names it; the client secret **only as a file** (`OIDC_CLIENT_SECRET` stops the start; leave it out for a public client). The provider's return address is `<PUBLIC_URL>/api/auth/oidc/callback`. Env only, never changed in the app. |
| `OIDC_SCOPES`, `OIDC_ALLOW_PRIVATE_ISSUER` | `openid email profile`, `false` | The scopes asked for (must include `openid`), and whether the server may reach a provider on a private address (a home Authentik on the LAN or a VPN). Off, every address the provider's names resolve to must be public; metadata and link-local addresses are always refused. |
| `OIDC_PROVIDERS` | empty | More providers next to (or instead of) the one of `OIDC_ISSUER`, up to four in all: a comma list of names, for example `authentik,google`. Each needs `OIDC_<NAME>_ISSUER` and `OIDC_<NAME>_CLIENT_ID`, and may have `OIDC_<NAME>_CLIENT_SECRET_FILE`, `_SCOPES`, `_ALLOW_PRIVATE_ISSUER`, `_BUTTON_LABEL` (default "Sign in with" and the name), `_ALLOWED_DOMAINS`, `_ADMIN_GROUPS` and `_ALLOW_SIGNUP` (unset: the server-wide setting below). Its return address is `<PUBLIC_URL>/api/auth/oidc/callback/<name>`. Env only. ([accounts.md](accounts.md#authentik-and-google-together)) |
| `OIDC_ONLY` | `false` | Turn passwords off: only the provider buttons and passkeys sign people in (test accounts keep their password). The server does not start without a provider. If the provider is down, set it to `false` and restart to sign in with a password ([accounts.md](accounts.md#only-sign-in-with-the-provider-oidc_only)). Env only. |
| `OIDC_BUTTON_LABEL`, `OIDC_ALLOW_SIGNUP`, `OIDC_LINK_BY_EMAIL`, `OIDC_ALLOWED_DOMAINS`, `OIDC_ADMIN_GROUPS` | `Sign in with single sign-on`, `false`, `false`, empty, empty | Who may get in through the provider: the button's words, an account at the first sign-in of someone new, linking a verified email to the account with that username (never an admin), a comma list of email domains, and a comma list of provider groups whose members are admins. Also in Server administration → Server settings → Single sign-on. With `OIDC_PROVIDERS`, they apply to every provider that has no `OIDC_<NAME>_…` of its own; the button's words are only for the provider of `OIDC_ISSUER`. |
| `AUTH_REQUIRE_TWO_STEP_ADMINS` | `false` | Admins must use two-step sign-in (a code from an authenticator app) before they can open Server administration; an admin without it still uses the app and turns it on in Settings → Account. Also in **Server administration → Server settings**, where you can turn it on only after turning on your own. No effect with a sign-in proxy or no sign-in ([accounts.md](accounts.md#two-step-sign-in)). |
| `INSTANCE_NAME`, `REGISTRATION_MODE`, `INVITE_TTL_DAYS`, `AUDIT_RETENTION_DAYS` | Kidney Health, `invite`, 7, 365 | The name shown in the app, who may make an account (`invite`, `closed`, `open`), how many days an invite link works, and how long the activity log is kept. |
| `USDA_SHARED_ENABLED`, `USDA_ALLOW_USER_KEYS`, `USDA_SHARED_DAILY_LIMIT` | `true`, `true`, 200 | Whether people use the server's USDA key, whether they may add their own, and the shared key's searches per person per day (0: no limit). |
| `LAB_RULES_ENABLED`, `LAB_FRESH_DAYS_POTASSIUM`, `_PHOSPHATE`, `_ALBUMIN`, `_BICARBONATE`, `DEFAULT_ACTIVITY` | `true`, 90, 90, 180, 180, `inactive` | Whether lab results change suggested targets, how many days each result counts, and the activity level used until a person picks theirs. See [targets-and-labs.md](targets-and-labs.md). |
| `UI_THEME`, `LAB_UNITS`, `WEIGHT_UNITS`, `HEIGHT_UNITS` | `system`, `us`, `lb`, `ft_in` | The theme and units for everyone who has not picked their own. A lock here also stops people picking, so list these in `SETTINGS_INITIAL_ONLY`. |
| `SETTINGS_INITIAL_ONLY` | empty | A comma list of the variables above (or `*` for all) that are first values, not locks. See [Set it up by code](#set-it-up-by-code). |

Every server setting in Server administration has a variable here, except which shared AI provider is the local one and which
is the cloud one: those name a provider made in the app. A provider from the environment gets its role from
`AI_PROVIDER_ROLE` and `AI_CLOUD_PROVIDER`.

`APP_PASSWORD` (v0.2's HTTP Basic auth) is **deprecated**: on the first v0.3 start with no admin
it becomes the admin's password, then it is ignored. HTTP Basic is no longer accepted.

## First run

On the first start of an empty (or v0.2) database the app creates no account by itself. It prints a
**one-time setup code** to its log, valid for 60 minutes:

```
FIRST-RUN SETUP: open https://food.home.example.net/#/setup and enter the code 7KQ2-M9XD-PL4R-T6WN (valid 60 min; restart or run "python -m app.admin setup-code" for a new one)
```

Read it with `journalctl --user -u kidney-health | grep 'FIRST-RUN SETUP'` (Quadlet),
`podman logs kidney-health 2>&1 | grep 'FIRST-RUN SETUP'` (compose, Docker: `docker logs`), or
`kubectl -n kidney-health logs deploy/kidney-health | grep 'FIRST-RUN SETUP'`. Open the app, enter
the code, and choose the admin's user name and password (at least 15 characters). The setup screen
also offers to switch on Open Food Facts barcode lookups (off by default). Until setup is done,
every API call except the setup screen answers `503 Setup required`.

Alternatives: `ADMIN_USERNAME` + `ADMIN_PASSWORD_FILE` (GitOps, Kubernetes), or
`python -m app.admin create-admin` inside the container (the password is read from stdin). After
setup, invite the other people in your household from Server administration → People.

## Set it up by code

You can set a server up without opening Server administration, for example from a script, GitOps, or an
AI agent that writes the files for you. Write every choice in one place:

1. **Secret files** in `deploy/secrets/` (or Podman secrets, or a Kubernetes Secret): `secret_key` (one
   line of 32 characters or more), `admin_password`, and any API keys.
2. **The settings**, in `deploy/.env` for compose, `Environment=` lines for Quadlet, or `env:` for
   Kubernetes. Set `PUBLIC_URL`, `ADMIN_USERNAME` with `ADMIN_PASSWORD_FILE`, and the features you want.
   `python -m app.admin env-template` prints every setting's variable as a `.env` file to fill in, each with
   what it does, the values it takes and its default. It is made from the app itself, so it always matches
   the version you run. Add `--initial-only` to start with every value a first value.
3. **Choose what stays changeable.** A setting's variable locks it. Name the ones an admin may change
   later in `SETTINGS_INITIAL_ONLY`, or write `*` to make every one a first value. On the first start
   that sees a first value, the server writes it and notes it in the activity log. After that the app
   owns it: an admin can change it or put it back to the default, and a restart keeps that. If you
   change the variable later, the server follows it only while nobody has chosen a value in the app. A value an admin had already chosen is never overwritten.
4. **Check before you start.** `python -m app.admin check` inside the container stops on any mistake and
   lists which settings are locked and which are first values.

For example, in `deploy/.env`:

```sh
PUBLIC_URL=https://food.home.example.net
INSTANCE_NAME=Our kitchen
REGISTRATION_MODE=invite
SHARING_ENABLED=true
PUSH_ENABLED=true
ASSISTANT_ENABLED=true
SETTINGS_INITIAL_ONLY=SHARING_ENABLED,PUSH_ENABLED,ASSISTANT_ENABLED
```

Here the name and the sign-up rule are locked. Sharing, phone shortcuts and assistant access start
switched on, and an admin can switch them off in the app. `deploy/compose.yaml` passes the common
variables. Add a line in the same form for any other one you set. People's own choices, like their
targets and whether they use AI, are theirs to make in the app. See [design note
20](dev/research/20-setup-by-code.md).

## Rootless Podman with Quadlet (recommended)

Quadlet turns [`deploy/quadlet/kidney-health.container`](../deploy/quadlet/kidney-health.container)
into a systemd user service with auto-start, health-based restarts and auto-update. It needs Podman
4.9 or later (`Notify=healthy` needs 5.0).

```bash
mkdir -p ~/.config/containers/systemd
cp deploy/quadlet/kidney-health.container deploy/quadlet/kidney-health.volume ~/.config/containers/systemd/

# The encryption key for stored API keys, kept by Podman's secret store (not on the data volume).
python3 -c "import secrets; print(secrets.token_urlsafe(32))" | podman secret create kidney-secret-key -
# Optional USDA key: create the secret, then uncomment the two USDA lines in the unit.
#   printf '%s' "$USDA_KEY" | podman secret create kidney-usda-key -

$EDITOR ~/.config/containers/systemd/kidney-health.container     # Image= (see below), PUBLIC_URL, TRUSTED_PROXIES
/usr/libexec/podman/quadlet -user -dryrun >/dev/null && echo unit OK  # Debian/Ubuntu: /usr/lib/podman/quadlet
systemctl --user daemon-reload
systemctl --user start kidney-health
sudo loginctl enable-linger "$USER"
systemctl --user enable --now podman-auto-update.timer               # daily pulls of the :0.73 tag
```

**Which image to run.** Each GitHub release's notes carry the multi-arch index digest of that
release. For a host managed from git (GitOps), pin it: `Image=ghcr.io/ksullivan86/kidney-health:0.73.0@sha256:<index digest>`
and drop `AutoUpdate=registry`; Renovate or Dependabot then open a change that bumps tag and digest
together, which you review and apply, and `scripts/verify-image.sh 0.73.0` checks the signature and
attestations of exactly that digest. The shipped unit instead tracks `:0.73` with `AutoUpdate=registry`
(patch releases arrive on their own, breaking changes never do): simpler, with the pull happening
outside your review.

What the unit sets, and why, is commented line by line in the file: `127.0.0.1` publishing,
`ReadOnly=true` with a `noexec` tmpfs on `/tmp`, `DropCapability=all`, `NoNewPrivileges=true`,
`PidsLimit=128`, `--memory=512m`, a `noexec,nosuid,nodev` data volume, `Secret=` mounted as
`/run/secrets/secret_key` (owner 10001, mode 0400), and the health check in exec form (the image has
no shell). Check the result:

```bash
podman info --format '{{.Host.Security.Rootless}}'        # true
podman top kidney-health user huser                       # 10001  <subordinate UID>
podman inspect kidney-health --format '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}}'
podman healthcheck run kidney-health && echo healthy
```

Status and logs: `systemctl --user status kidney-health`, `journalctl --user -u kidney-health -f`.
Typos make `daemon-reload` skip the unit silently: run the `quadlet -dryrun` line above.

**A local Ollama or Hermes on the same host.** pasta maps `host.containers.internal` to the host
(169.254.1.2, Podman ≥ 5.3), but a host service that listens only on `127.0.0.1` (the default for
Ollama and Hermes) stays unreachable, which is good. Do not "fix" that with `pasta:--map-gw`, which
exposes every loopback service on the host to the container. Run Ollama as a container next to the
app instead (`deploy/compose.ai-ollama.yaml`), or bind Hermes to a specific LAN address and add it
to `AI_PRIVATE_HOSTS`.

**Rootful instead?** Not recommended. If you must, place the files in `/etc/containers/systemd/`
and drop `--user`; the app still runs as UID 10001, but an escape lands as a host UID that the
kernel does not separate from root's user namespace.

## Compose (podman-compose or docker compose)

[`deploy/compose.yaml`](../deploy/compose.yaml) carries the same hardening. With Podman it needs
**podman-compose 1.5.0 or later** (`podman-compose version`). Older versions, which Ubuntu 24.04
(1.0.6), Debian 12/13 and RHEL 8's EPEL package, run the exec-form health check through `/bin/sh`,
which the image does not have, so the container always reports `unhealthy`; and they ignore
`x-podman.relabel`, so on SELinux hosts the app cannot read its secrets (`SECRET_KEY_FILE: cannot
read ... permission denied`). Install a current one (`pipx install 'podman-compose>=1.5'`) or use
Quadlet (above). If you must stay on an older one: `chcon -t container_file_t deploy/secrets/*`
fixes the secrets, and the `unhealthy` status is then cosmetic (the app still serves). Secrets are
files in `deploy/secrets/` (git-ignored):

```bash
install -d -m 0700 deploy/secrets
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > deploy/secrets/secret_key
: > deploy/secrets/usda_api_key            # empty = USDA search off; or paste your key
chmod 0644 deploy/secrets/secret_key deploy/secrets/usda_api_key
cp deploy/.env.example deploy/.env && $EDITOR deploy/.env     # PUBLIC_URL, TRUSTED_PROXIES, ...
podman-compose -f deploy/compose.yaml up -d                   # or: docker compose -f deploy/compose.yaml up -d
```

Why `0644` inside a `0700` directory: compose mounts file secrets as bind mounts, and under a
rootless engine your UID is container root, so a `0600` file you own is unreadable for UID 10001.
The directory keeps other host users out. On Podman you can instead keep `0600` and run
`podman unshare chown 10001:10001 deploy/secrets/*`. On SELinux hosts podman-compose 1.5.0 or later
relabels the secrets (`x-podman.relabel: Z`).

With `restart: always`, enable `systemctl --user enable --now podman-restart.service` so Podman
starts the container after a reboot, or use Quadlet. Optional overlays:
`-f deploy/compose.caddy.yaml` (HTTPS with Caddy, [`https.md`](https.md) tier 1) and
`-f deploy/compose.ai-ollama.yaml` (a local Ollama on an internal network) and
`-f deploy/compose.stt-whisper.yaml` (a local speech-to-text server for the Ask microphone, also on an internal network with no
route out; its image is pinned by a digest you verify and its model is put in a volume once beforehand, see the file's header
and [ai.md](ai.md#voice-input-speech-to-text)).

## Rootless Docker

1. Install `uidmap` and `docker-ce-rootless-extras`, then as your user:
   `dockerd-rootless-setuptool.sh install`.
2. `systemctl --user enable --now docker` and `sudo loginctl enable-linger "$USER"`.
3. `docker context use rootless`; `docker info` must list `name=rootless` under Security Options.
4. Run it, either with compose as above, or with
   [`deploy/docker-rootless-run.sh`](../deploy/docker-rootless-run.sh), which spells out every flag
   (`--read-only`, `--tmpfs /tmp`, `--cap-drop ALL`, `--security-opt no-new-privileges:true`,
   `--pids-limit 128`, `--memory 512m`, `127.0.0.1` publishing, secrets as read-only bind mounts)
   and refuses a rootful daemon.

Limits that matter here:

* **Source addresses are not propagated by default**: every client, including an HTTPS proxy on
  the same host (Caddy or nginx on the host, `tailscale serve`), appears to come from the
  RootlessKit/bridge gateway, for example `172.17.0.1`. Keep publishing on `127.0.0.1`. Without a
  proxy, leave `TRUSTED_PROXIES` at the loopback default. **With a same-host HTTPS proxy, set
  `TRUSTED_PROXIES` to the gateway address the app logs** (`docker logs kidney-health`; with the run
  script: `TRUSTED_PROXIES=172.17.0.1 deploy/docker-rootless-run.sh`), otherwise the app does not
  believe the proxy's `X-Forwarded-Proto: https`, and a second account cannot register or sign in
  (`https_required`). Trusting the gateway is safe only because the port is published on
  `127.0.0.1`, so only local processes reach it; in proxy mode also set `TRUSTED_PROXY_SECRET_FILE`.
  The `compose.caddy.yaml` overlay avoids the question (container to container). Details in
  [`security.md` §4](security.md#4-proxy-trust-trusted_proxies-per-topology).
* **Re-running the script** (for example to pin a verified digest with `IMAGE=...@sha256:...`)
  replaces the running container: it stops and removes `kidney-health` first. The data stays on the
  `kidney-health-data` volume.
* `--memory` and `--pids-limit` need cgroup v2 with systemd; otherwise Docker ignores them silently.
* No AppArmor; ports below 1024 need `net.ipv4.ip_unprivileged_port_start`.
* Docker's `--health-cmd` always runs through `/bin/sh`, which the image does not have, so do not
  pass one: the image's own `HEALTHCHECK` (exec form) applies.

## Kubernetes (Talos)

The Kustomize base in [`deploy/k8s/`](../deploy/k8s/) satisfies Pod Security **restricted**, which
the namespace enforces, and is **cluster-neutral**: it renders unchanged on any cluster, with no pod
CIDR, Gateway, host name or storage class in it. Everything that depends on your cluster goes in an
overlay, starting from [`deploy/k8s-overlays/example/`](../deploy/k8s-overlays/example/):

```
deploy/k8s/                           the base: do not edit, so upgrades merge cleanly
  kustomization.yaml                  resources + the image (the minor-release tag)
  namespace.yaml                      PSA enforce/audit/warn: restricted
  pvc.yaml                            1 Gi ReadWriteOnce, the cluster's default storage class
  deployment.yaml                     UID 10001, read-only root, /tmp emptyDir, secret files, probes
  service.yaml                        ClusterIP :80 -> :8000
  networkpolicy.yaml                  default-deny + DNS + public 443; NO ingress until the overlay
  ingress.example.yaml                Ingress instead (not applied; ingress-nginx is retired)
  cilium-networkpolicy.example.yaml   FQDN egress allowlist for Cilium (not applied)
  secret.example.yaml                 the Secret's shape (not applied: never commit secrets)
deploy/k8s-overlays/example/          copy it, edit the lines marked "<--"
  kustomization.yaml                  base + route + patches; image pin (tag and digest); storage class
  httproute.yaml                      Gateway API route                      <- parentRefs, hostname
  deployment-env.yaml                 PUBLIC_URL, TRUSTED_PROXIES            <- your host, Gateway pods
  networkpolicy-ingress.yaml          ingress from the Gateway's namespace   <- its name
```

Your own overlays under `deploy/k8s-overlays/` are ignored by git, so host names and network ranges
stay out of a clone. **From a GitOps repository**, use the base remotely, pinned to a release, and keep
the overlay's patches in your repository:

```yaml
# kustomization.yaml in your GitOps repository
resources:
  - https://github.com/ksullivan86/kidney-health//deploy/k8s?ref=v0.73.0
  - httproute.yaml
patches:
  - path: deployment-env.yaml
  - path: networkpolicy-ingress.yaml
```

### 1. Pick storage

Leave it to the cluster's default storage class, or uncomment the storage-class patch in your
overlay's `kustomization.yaml`.

| StorageClass | Fits when | Notes |
|---|---|---|
| `local-path` | one node, or the pod may be tied to one node | hostPath; on Talos the provisioner's namespace needs the `privileged` PSA label and a kubelet extra mount. Pin the pod with the `nodeSelector` comment in `deployment.yaml`. |
| `longhorn` | 2+ nodes, replicas and snapshots | Talos needs the `iscsi-tools` and `util-linux-tools` extensions and a `/var/lib/longhorn` kubelet mount. |
| `rook-ceph-block` | you already run Ceph | Raw disks; the name is your CephBlockPool StorageClass. |
| `mayastor-*` (OpenEBS) | you already run Mayastor | Hugepages per node; create a StorageClass and use its name. |
| NFS | avoid | SQLite relies on file locking that NFS implements poorly; also not idmap-capable (no `hostUsers: false`). |

A replicated volume faithfully replicates a corrupted file: replication does not replace backups.

### 2. Secret, then apply

```bash
kubectl create namespace kidney-health --dry-run=client -o yaml | kubectl apply -f -
kubectl -n kidney-health create secret generic kidney-health \
  --from-literal=secret_key="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" \
  --from-literal=usda_api_key=''
cp -r deploy/k8s-overlays/example deploy/k8s-overlays/home
$EDITOR deploy/k8s-overlays/home/*.yaml                # the lines marked "<--" (step 3)
kubectl apply -k deploy/k8s-overlays/home
kubectl -n kidney-health rollout status deploy/kidney-health
kubectl -n kidney-health logs deploy/kidney-health | grep 'FIRST-RUN SETUP'
```

Both Secret keys must exist (the app reads both files; an empty `usda_api_key` means "off"). Keep a
copy of `secret_key` in your password manager. Talos encrypts Secrets in etcd (secretbox) by default.

### 3. Things to set in your overlay

* `httproute.yaml`: your Gateway's name, namespace and HTTPS listener (`parentRefs`), and the host name.
* `deployment-env.yaml`: `PUBLIC_URL` = the HTTPRoute host name with `https://`; `TRUSTED_PROXIES` =
  your Gateway's pods, as narrow as you can. The example's `10.244.0.0/16` is the Talos and Flannel
  default pod CIDR (yours may differ: `kubectl get nodes -o jsonpath='{.items[*].spec.podCIDR}'`) and
  trusts **every pod**; it is only safe while the NetworkPolicy below is enforced or
  `TRUSTED_PROXY_SECRET_FILE` is set. Without the overlay the app trusts only loopback: safe, but it
  then ignores the Gateway's `X-Forwarded-Proto: https` (no `Secure` cookies, and sign-in is refused as
  "plain HTTP" once two accounts exist).
* `networkpolicy-ingress.yaml`: the namespace your Gateway's pods run in.
* `supplementalGroupsPolicy: Strict` needs containerd ≥ 2.0 (Talos ships it); remove the line if the
  kubelet rejects the pod.

### 4. Make NetworkPolicy real on Talos

Talos' default CNI (Flannel) **silently ignores** NetworkPolicy unless `kubeNetworkPoliciesEnabled:
true` is set in its configuration (Talos ≥ 1.13; from 1.14 in the `KubeFlannelCNIConfig` document;
see the Talos Flannel guide). Test that the policy is enforced:

```bash
kubectl -n kidney-health run np-test --rm -it --restart=Never \
  --image=cgr.dev/chainguard/curl:latest --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"runAsUser":65532,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"np-test","image":"cgr.dev/chainguard/curl:latest","args":["-sS","-m","5","http://kidney-health/healthz"],"securityContext":{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]}}}]}}'
# must FAIL (DNS error or timeout): default-deny blocks this pod's egress and the app's ingress.
# If it prints {"status":"ok",...}, NetworkPolicy is not enforced on your cluster.
```

Your overlay's `networkpolicy-ingress.yaml` lets the Gateway's namespace in on port 8000 (the base lets
nothing in), and the base's `networkpolicy.yaml` lets
the pod out only to kube-dns and to **public** addresses on 443 (private, CGNAT, link-local and
loopback ranges are excluded, so cloud metadata and the API server are unreachable). Kubelet probes
come from the node and are not affected. With Cilium, replace the `0.0.0.0/0` rule with
`cilium-networkpolicy.example.yaml` (exact host names). **Cilium's own Gateway API or Ingress** is
not a pod in a namespace: its Envoy sends traffic with the reserved `ingress` identity, which the
`namespaceSelector` rule never matches, so default-deny drops it (the Gateway answers 403 or 503).
Apply the second policy in `cilium-networkpolicy.example.yaml` (`fromEntities: [ingress]` on port
8000) in that case. A LAN Ollama needs its own egress rule (a commented example is in the file) and
an `AI_PRIVATE_HOSTS` entry.

### 5. Check Pod Security, pin the digest

```bash
kubectl label --dry-run=server --overwrite ns kidney-health pod-security.kubernetes.io/enforce=restricted   # no warnings
scripts/verify-image.sh 0.73.0                 # prints the verified digest (also in the release notes)
cd deploy/k8s-overlays/home && kustomize edit set image ghcr.io/ksullivan86/kidney-health=ghcr.io/ksullivan86/kidney-health:0.73.0@sha256:<digest>
```

`imagePullPolicy: IfNotPresent` plus a digest means a node never pulls something you did not verify.
There is deliberately **no PodDisruptionBudget**: with one replica it would block every node drain
(`talosctl upgrade`); a short outage during a drain is fine for this app.

### 6. Optional: a user namespace for the pod

`hostUsers: false` (GA in Kubernetes 1.36) runs the pod in its own user namespace, so even root in
the container is unprivileged on the node. It needs Linux ≥ 6.3, containerd ≥ 2.0, idmap-capable
volumes (ext4, xfs, btrfs, tmpfs; not NFS) and, on Talos, user namespaces switched on:

```yaml
# Talos machine config patch
apiVersion: v1alpha1
kind: SysctlConfig
sysctls:
  user.max_user_namespaces: "11255"
```

Then uncomment `hostUsers: false` in `deployment.yaml`.

### Debugging without a shell

The image has no shell by design. Use `kubectl debug -it --profile=restricted --target=app POD
--image=cgr.dev/chainguard/python:latest-dev`, or on Podman `podman cp` and
`podman run --rm -it --entrypoint sh --user 10001:0 --volumes-from kidney-health cgr.dev/chainguard/python:latest-dev`
(the `-dev` image's entrypoint is `python` and its default user cannot enter `/data`, hence
`--entrypoint sh` and `--user 10001:0`). Most tasks have an `app.admin` command instead (below).

## Sign-in modes

* **`AUTH_MODE=local`** (default): accounts with passwords, an in-app sign-in page, sessions in an
  `HttpOnly` cookie. Works behind any reverse proxy. Use HTTPS once more than one person signs in
  (the app refuses plain-HTTP sign-in from other machines when there are two accounts).
* **`AUTH_MODE=proxy`**: your reverse proxy signs people in (Authelia, Authentik) and passes the
  user name in a header. Set `TRUSTED_PROXY_USER_HEADER=Remote-User` (optionally
  `TRUSTED_PROXY_GROUPS_HEADER`, `TRUSTED_PROXY_ADMIN_GROUP`, `PROXY_LOGOUT_URL`),
  `TRUSTED_PROXIES` = the proxy's address, and **`TRUSTED_PROXY_SECRET_FILE`**: a long random value
  the proxy also sends as `X-Proxy-Secret`. Without it the app refuses to start, because any process
  that can reach the app from the proxy's address could otherwise claim to be anyone. Caddy:
  `header_up X-Proxy-Secret {env.KH_PROXY_SECRET}` inside `reverse_proxy`; Traefik:
  `headers.customRequestHeaders`; nginx: `proxy_set_header X-Proxy-Secret ...`. `tailscale serve`
  cannot add headers, so it needs `TRUSTED_PROXY_SECRET_OPTIONAL=true` (logged as a warning).
  **Recommended whenever more than one person signs in**, until local accounts get a second factor:
  put an SSO provider with MFA in front (Authelia, Authentik, Keycloak, Kanidm, Pocket ID).
* **`AUTH_MODE=local` with a provider** (`OIDC_ENABLED=true`): a "Sign in with Authentik" or "Sign in with Google" button next
  to the password form. See [Sign in with a provider](#sign-in-with-a-provider-authentik-or-google) below.
* **`AUTH_MODE=none`**: no sign-in at all; everything belongs to one person and anyone who can open
  the page can read and change it. Only for one person on a trusted LAN, never exposed beyond it. Anyone who
  can reach it can also make assistant and phone shortcut tokens, so changing the mode later revokes every
  token (and signs everybody out) the next time the server starts.

### Sign in with a provider (Authentik or Google)

The return address to give the provider is always `<PUBLIC_URL>/api/auth/oidc/callback`, for example
`https://kidney.example.org/api/auth/oidc/callback`. Quadlet:

```ini
Environment=PUBLIC_URL=https://kidney.example.org
Environment=OIDC_ENABLED=true
Environment=OIDC_ISSUER=https://auth.example.org/application/o/kidney-health/
Environment=OIDC_CLIENT_ID=the-client-id
Secret=kidney-oidc-secret,type=mount,target=oidc_client_secret,uid=10001,gid=10001,mode=0400
Environment=OIDC_CLIENT_SECRET_FILE=/run/secrets/oidc_client_secret
Environment=OIDC_BUTTON_LABEL=Sign in with Authentik
# Only for a provider on a private address (a home Authentik on the LAN or a VPN):
Environment=OIDC_ALLOW_PRIVATE_ISSUER=true
```

```bash
printf '%s' "$CLIENT_SECRET" | podman secret create kidney-oidc-secret -
```

Compose: the same variables in `deploy/.env`, and uncomment `OIDC_CLIENT_SECRET_FILE` and the `oidc_client_secret` secret in
`deploy/compose.yaml` (the file is `deploy/secrets/oidc_client_secret`). Kubernetes: add `oidc_client_secret` to the Secret and
`OIDC_CLIENT_SECRET_FILE=/run/secrets/kidney-health/oidc_client_secret` to the Deployment. For Google use
`OIDC_ISSUER=https://accounts.google.com` and `OIDC_BUTTON_LABEL=Sign in with Google`. The server reaches the provider for its
configuration, its keys and the token (allow those hosts outbound, [network-allowlist.md](network-allowlist.md)); the browser only
follows redirects. What to click at Authentik and at Google, and who may get in: [accounts.md](accounts.md#sign-in-with-authentik-google-or-another-provider).

**Authentik and Google together.** Name both in `OIDC_PROVIDERS` and give each its own variables. Each has its own return
address, `<PUBLIC_URL>/api/auth/oidc/callback/<name>`, and its own secret file. Quadlet:

```ini
Environment=PUBLIC_URL=https://kidney.example.org
Environment=OIDC_ENABLED=true
Environment=OIDC_PROVIDERS=authentik,google
Environment=OIDC_AUTHENTIK_ISSUER=https://auth.example.org/application/o/kidney-health/
Environment=OIDC_AUTHENTIK_CLIENT_ID=the-authentik-client-id
Secret=kidney-oidc-authentik,type=mount,target=oidc_authentik_secret,uid=10001,gid=10001,mode=0400
Environment=OIDC_AUTHENTIK_CLIENT_SECRET_FILE=/run/secrets/oidc_authentik_secret
Environment=OIDC_AUTHENTIK_ALLOW_PRIVATE_ISSUER=true
Environment=OIDC_GOOGLE_ISSUER=https://accounts.google.com
Environment=OIDC_GOOGLE_CLIENT_ID=the-google-client-id.apps.googleusercontent.com
Secret=kidney-oidc-google,type=mount,target=oidc_google_secret,uid=10001,gid=10001,mode=0400
Environment=OIDC_GOOGLE_CLIENT_SECRET_FILE=/run/secrets/oidc_google_secret
Environment=OIDC_GOOGLE_ALLOWED_DOMAINS=example.org
```

Compose and Kubernetes have the same example, commented, in `deploy/compose.yaml` and `deploy/k8s/`.

## Backups and restore

`kidney.db` holds every person's health data, password hashes and the encrypted API keys. Back it
up with the built-in command: it uses SQLite's online backup API, so the copy is consistent while
the app keeps running, and it needs no shell in the container.

```bash
# Quadlet / compose / Docker (use docker instead of podman as needed)
podman exec kidney-health python -m app.admin backup - > "kidney-$(date +%F).db"
# Kubernetes
kubectl -n kidney-health exec deploy/kidney-health -- python -m app.admin backup - > "kidney-$(date +%F).db"
chmod 0600 kidney-*.db
```

For a host backup tool (restic, borg, Duplicati) that should copy finished files, never the live
database, write timestamped copies into a separate mounted directory and keep the newest N:

```bash
# e.g. a nightly systemd user timer or a Kubernetes CronJob that runs `kubectl exec`
podman exec kidney-health python -m app.admin backup --dir /backups --keep 14
```

Each run writes `/backups/kidney-YYYYMMDDTHHMMSSZ.db` (UTC, mode 0600) under a temporary name and
renames it when complete, then deletes all but the newest 14 files of that name pattern (nothing else
in the directory is touched). `/backups` is a second volume you mount into the container (writable by
UID 10001); point the backup tool at that directory.

If your backups are made outside the app (a snapshot of the volume, restic of the volume directory, a NAS job),
end the job with `record-backup`, so Server administration counts it and its reminder (`BACKUP_REMINDER_DAYS`,
default 7, `0` for none) waits. It copies nothing:

```bash
podman exec kidney-health python -m app.admin record-backup
# Kubernetes
kubectl -n kidney-health exec deploy/kidney-health -- python -m app.admin record-backup
```

Then:

* **Encrypt** the copies (restic, borg or age): they contain special-category health data.
* **Back up `SECRET_KEY` separately** (a password manager). The `app.admin backup` copy does not
  contain it; a volume-level backup does if the key was auto-generated as `/data/secret.key`, which
  is why every shipped profile mounts `SECRET_KEY_FILE` instead. Restoring without the key loses
  only the stored API keys.
* Check a backup now and then: `python -m app.admin restore-check FILE` reports integrity, the
  schema version, the number of users and, when it is given the app's `SECRET_KEY_FILE`, whether
  the stored keys decrypt with the current key (without it, it says the keys were not checked).

**Streaming replication (Litestream).** Litestream, or any tool that tails the WAL, works with this
app: it writes through ordinary SQLite transactions in WAL mode, and nothing rewrites `kidney.db`
behind SQLite's back. Run it as a sidecar with the same UID (10001) and the same volume, since it
needs the `-wal` and `-shm` files next to the database. Two commands force a **full WAL checkpoint**
(`PRAGMA wal_checkpoint(TRUNCATE)`), after which Litestream starts a new generation and uploads a
fresh snapshot: deleting an account (Settings → Account, or an admin; on purpose, so the deleted
person's rows do not linger in the WAL file, and it cannot be turned off) and `python -m app.admin
vacuum`, which also runs `VACUUM`, rewriting the whole file. Expect one full re-upload after each;
run `vacuum` rarely. Everything else is ordinary: schema upgrades are transactions (the copy they
make first, `kidney.db.pre-vN.bak`, is a separate file), `secure_delete = FAST` only zeroes freed
pages inside normal writes, `backup` writes separate files, and a restore replaces the file while the
app is stopped, after which Litestream must be restarted so it begins a new generation.

**Restore** (the app must be stopped, so nothing writes during the copy). The backup file must be
readable for UID 10001 inside the container: `podman unshare chown 10001:0 kidney-2026-10-01.db`
(rootless Podman), or `chmod 0644` it inside a `0700` directory (rootless Docker). `app.admin
backup` writes the copy in SQLite's rollback-journal mode, and `restore-check` opens a read-only
file as immutable, so the file can stay on a read-only (`:ro`) mount: SQLite needs no `-shm` file
next to it. (A copy made some other way, for example from a volume snapshot, is in WAL mode; the
one-liner in step 2 opens it with `immutable=1` for the same reason.)

```bash
# 1. Check the backup with the same image (no shell needed; works on Docker too). Pass the app's
#    secret so restore-check can also say whether the stored API keys decrypt with it.
podman run --rm --user 10001:10001 --entrypoint python \
  --secret kidney-secret-key,type=mount,target=secret_key,uid=10001,mode=0400 \
  -e SECRET_KEY_FILE=/run/secrets/secret_key \
  -v "$PWD/kidney-2026-10-01.db:/restore/kidney.db:ro,Z" \
  ghcr.io/ksullivan86/kidney-health:0.73 -m app.admin restore-check /restore/kidney.db

# 2. Stop the app, then copy the backup INTO the volume through SQLite (handles the WAL files).
systemctl --user stop kidney-health          # compose: podman-compose -f deploy/compose.yaml stop
podman run --rm --user 10001:10001 --entrypoint python \
  -v systemd-kidney-health:/data \
  -v "$PWD/kidney-2026-10-01.db:/restore/kidney.db:ro,Z" \
  ghcr.io/ksullivan86/kidney-health:0.73 -c "import sqlite3; s=sqlite3.connect('file:/restore/kidney.db?mode=ro&immutable=1', uri=True); d=sqlite3.connect('/data/kidney.db'); s.backup(d); d.close(); s.close()"

# 3. Optional: sign everybody out of the restored copy (sessions in the backup become valid again).
podman run --rm --user 10001:10001 --entrypoint python -v systemd-kidney-health:/data \
  ghcr.io/ksullivan86/kidney-health:0.73 -m app.admin revoke-sessions --all
systemctl --user start kidney-health
```

(The compose volume is `kidney-health_kidney-data`; Docker without compose: `kidney-health-data`.
Compose and Docker keep the secret as a file: replace the `--secret` line with
`-v "$PWD/deploy/secrets/secret_key:/run/secrets/secret_key:ro,Z"`, without `,Z` on Docker.)
Restoring a copy into a directory you can write instead (`restore-check --revoke-sessions FILE`)
also works; it cannot work on a `:ro` mount, which is why step 3 runs on the volume.

**Kubernetes.** The image has no `tar`, so `kubectl cp` cannot copy into it; stream the file
through Python instead. Scale the app down, start the restore pod from
[`deploy/k8s/restore-pod.example.yaml`](../deploy/k8s/restore-pod.example.yaml) (restricted security
context, UID 10001, the PVC at `/data`, an `emptyDir` at `/tmp`), then:

```bash
kubectl -n kidney-health scale deploy/kidney-health --replicas=0
kubectl -n kidney-health apply -f deploy/k8s/restore-pod.example.yaml
kubectl -n kidney-health wait --for=condition=Ready pod/kidney-health-restore
kubectl -n kidney-health exec -i kidney-health-restore -- python -c \
  "import shutil,sys; shutil.copyfileobj(sys.stdin.buffer, open('/tmp/restore.db','wb'))" < kidney-2026-10-01.db
kubectl -n kidney-health exec kidney-health-restore -- python -m app.admin restore-check /tmp/restore.db
kubectl -n kidney-health exec kidney-health-restore -- python -c \
  "import sqlite3; s=sqlite3.connect('file:/tmp/restore.db?mode=ro&immutable=1', uri=True); d=sqlite3.connect('/data/kidney.db'); s.backup(d); d.close(); s.close()"
kubectl -n kidney-health exec kidney-health-restore -- python -m app.admin revoke-sessions --all   # optional
kubectl -n kidney-health delete pod kidney-health-restore
kubectl -n kidney-health scale deploy/kidney-health --replicas=1
```

A backup restores into the same or a **newer** app version (migrations run on start); never into an
older one.

## Upgrades

* **Pin the release digest** (`Image=...:0.73.0@sha256:<index digest>` from the release notes,
  checked with `scripts/verify-image.sh`) and let Renovate or Dependabot propose the next one, or
  **track `:0.73`** (patch releases, no breaking changes) with Quadlet `AutoUpdate=registry` and
  `podman-auto-update.timer`. Do not track `:latest` or `:edge` on a machine you care about: `:edge`
  follows every merge to `main`.
* Before a minor upgrade (for example 0.72 → 0.73): take a backup, read the release notes, then change the tag. The minor
  tag does not move to the next minor on its own: a host that tracks `:0.72` stays on 0.72.x until you change it to `:0.73`.
  Each step has its own section below, newest first.
* Never mount the Podman or Docker socket into an "updater" container ([`security.md` §7](security.md#7-never-mount-the-container-engines-socket)).

### From v0.27, v0.28, v0.29, v0.30, v0.31, v0.32, v0.33, v0.34, v0.35, v0.36, v0.37, v0.38, v0.39, v0.40, v0.41, v0.42, v0.43, v0.44, v0.47, v0.48, v0.49, v0.50, v0.51, v0.52, v0.53, v0.54, v0.55, v0.56, v0.57, v0.58, v0.59, v0.62, v0.63, v0.64, v0.66, v0.68, v0.69, v0.70, v0.71 or v0.72 to v0.73

Read **Upgrading from 0.27**, **0.28**, **0.29**, **0.30**, **0.31**, **0.32**, **0.33**, **0.34**, **0.35**, **0.36** and **0.37** in
[CHANGELOG.md](../CHANGELOG.md) first, from the version you run.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.73.0.db`, or your backup tool).
   Schema steps 42 to 68 run at the first start. They add tables and columns. Step 58 also changes what happens to checked
   shopping items: clearing them keeps them, off the list, for **Buy again**.
2. **Change the tag** to `:0.73` (or a digest from the 0.73.0 release notes, checked with `scripts/verify-image.sh 0.73.0`).
   The shipped files already say `:0.73`.
3. **Nothing new is switched on.** Kitchen Wall stays off until `KITCHEN_ENABLED=true`, and `AI_ROUTE_ALLOW` is optional. If
   you have a cloud AI, `AI_CLOUD_VISION_MODEL=off` keeps meal photos away from it. If your reverse proxy lists the paths it
   passes on, add `/push/v1/kitchen/`.
4. **Coming from 0.26 or older**, also follow [From v0.26 to v0.27](#from-v026-to-v027) and the sections after it.

### From v0.26 to v0.27

Read **Upgrading from 0.26** in [CHANGELOG.md](../CHANGELOG.md#0270--2026-12-11) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.27.0.db`, or your backup tool).
   Schema steps 40 and 41 run at the first start. They only add tables.
2. **Change the tag** from `:0.26` to `:0.27` (or a digest from the 0.27.0 release notes, checked with
   `scripts/verify-image.sh 0.27.0`). The shipped files already say `:0.27`.
3. **Nothing new is switched on.** One new optional setting, `KITCHEN_SCALE_URL`, for a Wi-Fi kitchen scale.
4. **Coming from 0.25 or older**, also follow [From v0.25 to v0.26](#from-v025-to-v026) and the sections after it.

### From v0.25 to v0.26

Read **Upgrading from 0.25** in [CHANGELOG.md](../CHANGELOG.md#0260--2026-11-26) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.26.4.db`, or your backup tool).
   There is no schema step this time.
2. **Change the tag** from `:0.25` to `:0.26` (or a digest from the 0.26.4 release notes, checked with
   `scripts/verify-image.sh 0.26.4`). The shipped files already say `:0.26`.
3. **Nothing new is switched on.** There is no new server setting.
4. **Coming from 0.24 or older**, also follow [From v0.24 to v0.25](#from-v024-to-v025) and the sections after it.

### From v0.24 to v0.25

Read **Upgrading from 0.24** in [CHANGELOG.md](../CHANGELOG.md#0250--2026-11-24) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.25.0.db`, or your backup tool).
   Schema steps 37 and 38 run once at the first start. They add tables and an ID on every row, and change no value.
2. **Change the tag** from `:0.24` to `:0.25` (or a digest from the 0.25.0 release notes, checked with
   `scripts/verify-image.sh 0.25.0`). The shipped files already say `:0.25`.
3. **Nothing new is switched on.** Sending from the iPhone app needs `PUSH_ENABLED`. Sync both ways also needs the new
   `PUSH_APP_SYNC`, off by default ([push.md](push.md)).
4. **A reverse proxy that lists the paths it passes on** must also pass `/push/v1/sync`, `/push/v1/about`, `/push/v1/api/`,
   `/push/v1/changes` and `/push/v1/match` (see `deploy/caddy/Caddyfile.example`). A proxy that passes all of `/push/v1/` needs
   no change.
5. **Coming from 0.23 or older**, also follow [From v0.23 to v0.24](#from-v023-to-v024) and the sections after it.

### From v0.23 to v0.24

Read **Upgrading from 0.23** in [CHANGELOG.md](../CHANGELOG.md#0240--2026-11-12) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.24.0.db`, or your backup tool).
   Schema steps 35 and 36 run at the first start. They add empty tables for reminders and Care team notes, and a notes switch
   on each Care team share that starts off.
2. **Change the tag** from `:0.23` to `:0.24` (or a digest from the 0.24.0 release notes, checked with
   `scripts/verify-image.sh 0.24.0`). The shipped files already say `:0.24`.
3. **Nothing new is switched on.** Reminders start only after you set `REMINDERS_ENABLED`, `VAPID_SUBJECT` and an `https://`
   `PUBLIC_URL` ([reminders.md](reminders.md)); a strict firewall must then allow the push services listed there. Care team notes
   start only after you set `CARE_NOTES_ENABLED`. Reading the text of a lab PDF uses the existing lab switch and the local AI.
4. **Coming from 0.22 or older**, also follow [From v0.22 to v0.23](#from-v022-to-v023) and the sections after it.

### From v0.22 to v0.23

Read **Upgrading from 0.22** in [CHANGELOG.md](../CHANGELOG.md#0230--2026-11-07) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.23.0.db`, or your backup tool).
   Schema step 34 runs at the first start. It adds an optional email address to each account; every account starts without one.
2. **Change the tag** from `:0.22` to `:0.23` (or a digest from the 0.23.0 release notes, checked with
   `scripts/verify-image.sh 0.23.0`). The shipped files already say `:0.23`.
3. **Nothing new is switched on.** Password reset by email starts only after you set `EMAIL_ENABLED=true` and the `SMTP_*`
   settings ([accounts.md](accounts.md#password-reset-by-email)). A strict firewall must then allow your mail server.
4. **Coming from 0.21 or older**, also follow [From v0.21 to v0.22](#from-v021-to-v022) and the sections after it.

### From v0.21 to v0.22

Read **Upgrading from 0.21** in [CHANGELOG.md](../CHANGELOG.md#0220--2026-11-01) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.22.0.db`, or your backup tool).
   There is no schema step.
2. **Change the tag** from `:0.21` to `:0.22` (or a digest from the 0.22.0 release notes, checked with
   `scripts/verify-image.sh 0.22.0`). The shipped files already say `:0.22`.
3. **Nothing new is switched on.** The Instacart button appears only after you set `INSTACART_ENABLED=true` and
   `INSTACART_API_KEY_FILE` ([instacart.md](instacart.md)). A strict firewall must then allow `connect.instacart.com`.
4. **Coming from 0.20 or older**, also follow [From v0.20 to v0.21](#from-v020-to-v021) and the sections after it.

### From v0.20 to v0.21

Read **Upgrading from 0.20** in [CHANGELOG.md](../CHANGELOG.md#0210--2026-11-01) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.21.0.db`, or your backup tool).
   Schema step 33 runs at the first start. It adds one column, `users.can_choose_ai`, off for everyone.
2. **Change the tag** from `:0.20` to `:0.21` (or a digest from the 0.21.0 release notes, checked with
   `scripts/verify-image.sh 0.21.0`). The shipped files already say `:0.21`.
3. **Nothing new is switched on.** People choose the server's local or cloud AI only after you set
   `AI_PERSON_ROUTE_CHOICE_ENABLED` and check them in Server administration → People ([ai.md](ai.md)).
4. **Coming from 0.19 or older**, also follow [From v0.19 to v0.20](#from-v019-to-v020) and the sections after it.

### From v0.19 to v0.20

Read **Upgrading from 0.19** in [CHANGELOG.md](../CHANGELOG.md#0200--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.20.0.db`, or your backup tool).
   There is no schema step in this release.
2. **Change the tag** from `:0.19` to `:0.20` (or a digest from the 0.20.0 release notes, checked with
   `scripts/verify-image.sh 0.20.0`). The shipped files already say `:0.20`.
3. **The privacy filter is on by itself** for every request to a cloud AI; requests to a local AI are unchanged
   ([ai.md](ai.md)). There is nothing to set.
4. **Coming from 0.18 or older**, also follow [From v0.18 to v0.19](#from-v018-to-v019) and the sections after it.

### From v0.18 to v0.19

Read **Upgrading from 0.18** in [CHANGELOG.md](../CHANGELOG.md#0190--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.19.0.db`, or your backup tool).
   Schema step 32 runs at the first start. It adds one table, `list_sync`, and changes nothing that is there.
2. **Change the tag** from `:0.18` to `:0.19` (or a digest from the 0.19.0 release notes, checked with
   `scripts/verify-image.sh 0.19.0`). The shipped files already say `:0.19`.
3. **Nothing new is switched on.** Sending the list to a list app stays off until you set `LIST_SYNC_ENABLED`
   ([list-sync.md](list-sync.md)); reading recipe pages stays off until `RECIPE_IMPORT_ENABLED`
   ([recipe-import.md](recipe-import.md)). Pasting a recipe's ingredients works without either.
4. **Coming from 0.17 or older**, also follow [From v0.17 to v0.18](#from-v017-to-v018) and the sections after it.

### From v0.17 to v0.18

Read **Upgrading from 0.17** in [CHANGELOG.md](../CHANGELOG.md#0180--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.18.0.db`, or your backup tool).
   Schema step 31 runs at the first start. It adds four columns to the Care team tables `shares` and `care_invites` and a table
   for meal suggestions. Every row stays, and every Care helper and Viewer keeps exactly what they had.
2. **Change the tag** from `:0.17` to `:0.18` (or a digest from the 0.18.0 release notes, checked with
   `scripts/verify-image.sh 0.18.0`). The shipped files already say `:0.18`.
3. **Nothing new is switched on.** The new Care team switches start off for everyone, and the Care team itself stays off until
   you turn it on, as before.
4. **Coming from 0.16 or older**, also follow [From v0.16 to v0.17](#from-v016-to-v017) and the sections after it.

### From v0.16 to v0.17

Read **Upgrading from 0.16** in [CHANGELOG.md](../CHANGELOG.md#0170--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.17.0.db`, or your backup tool).
   Schema step 30 runs at the first start. It adds three tables for Whoop and activity, and rebuilds the Care team tables
   `shares` and `care_invites` so a fifth area fits; every row stays. The server also copies the database to
   `<db>.pre-v30.bak` before this step.
2. **Change the tag** from `:0.16` to `:0.17` (or a digest from the 0.17.0 release notes, checked with
   `scripts/verify-image.sh 0.17.0`). The shipped files already say `:0.17`.
3. **Nothing new is switched on.** Whoop stays off until you set `WHOOP_ENABLED`, `WHOOP_CLIENT_ID` and
   `WHOOP_CLIENT_SECRET_FILE` with `DEVICES_ENABLED` on ([devices.md](devices.md#whoop)).
4. **Coming from 0.15 or older**, also follow [From v0.15 to v0.16](#from-v015-to-v016) and the sections after it.

### From v0.15 to v0.16

Read **Upgrading from 0.15** in [CHANGELOG.md](../CHANGELOG.md#0160--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.16.0.db`, or your backup tool).
   Schema step 29 runs at the first start. It adds the tables for connected devices and changes nothing that is there.
2. **Change the tag** from `:0.15` to `:0.16` (or a digest from the 0.16.0 release notes, checked with
   `scripts/verify-image.sh 0.16.0`). The shipped files already say `:0.16`.
3. **Nothing new is switched on.** Withings and Whoop and Withings stay off until you set `DEVICES_ENABLED`, `WITHINGS_ENABLED`,
   `WITHINGS_CLIENT_ID` and `WITHINGS_CLIENT_SECRET_FILE` ([devices.md](devices.md)).
4. **Coming from 0.14 or older**, also follow [From v0.14 to v0.15](#from-v014-to-v015) and the sections after it.

### From v0.14 to v0.15

Read **Upgrading from 0.14** in [CHANGELOG.md](../CHANGELOG.md#0150--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.15.0.db`, or your backup tool).
   There is no schema step.
2. **Change the tag** from `:0.14` to `:0.15` (or a digest from the 0.15.0 release notes, checked with
   `scripts/verify-image.sh 0.15.0`). The shipped files already say `:0.15`.
3. **Nothing new is switched on.** Your sign-in provider keeps working. A second provider (`OIDC_PROVIDERS`), `OIDC_ONLY` and
   tokens that never expire are explained in [accounts.md](accounts.md#sign-in-with-authentik-google-or-another-provider).
4. **Coming from 0.13 or older**, also follow [From v0.13 to v0.14](#from-v013-to-v014) and the sections after it.

### From v0.13 to v0.14

Read **Upgrading from 0.13** in [CHANGELOG.md](../CHANGELOG.md#0140--2026-10-31) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.14.0.db`, or your backup tool).
   Schema steps 27 and 28 run at the first start. Step 27 gives every existing share the Viewer role and adds invites by user
   name and "added by" on log entries. Step 28 marks test accounts and adds the feedback table. Neither changes anything that
   is there.
2. **Change the tag** from `:0.13` to `:0.14` (or a digest from the 0.14.0 release notes, checked with
   `scripts/verify-image.sh 0.14.0`). The shipped files already say `:0.14`.
3. **Nothing new is switched on.** The Care team still needs `SHARING_ENABLED` ([accounts.md](accounts.md#care-team)), and the
   test accounts need `TEST_ACCOUNT_ENABLED` and `TEST_ACCOUNT_PASSWORD_FILE` ([accounts.md](accounts.md#test-accounts)).
4. **Coming from 0.12 or older**, also follow [From v0.12 to v0.13](#from-v012-to-v013) and the sections after it.

### From v0.12 to v0.13

Read **Upgrading from 0.12** in [CHANGELOG.md](../CHANGELOG.md#0130--2026-10-30) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.13.0.db`, or your backup tool).
   Schema step 26 runs at the first start. It adds a table for linked sign-ins and a column on sessions; it changes nothing
   that is there.
2. **Change the tag** from `:0.12` to `:0.13` (or a digest from the 0.13.0 release notes, checked with
   `scripts/verify-image.sh 0.13.0`). The shipped files already say `:0.13`.
3. **Nothing new is switched on.** Sign-in with Authentik, Google or another OpenID Connect provider stays off until you set
   `OIDC_ENABLED`, `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET_FILE` ([accounts.md](accounts.md#sign-in-with-authentik-google-or-another-provider)).
4. **Coming from 0.11 or 0.10**, also follow [From v0.11 to v0.12](#from-v011-to-v012) (and [From v0.10 to v0.11](#from-v010-to-v011)).

### From v0.11 to v0.12

Read **Upgrading from 0.11** in [CHANGELOG.md](../CHANGELOG.md#0120--2026-10-30) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.12.1.db`, or your backup tool).
   0.12 has no schema step. Coming from 0.10, step 25 from [From v0.10 to v0.11](#from-v010-to-v011) runs at the first start.
2. **Change the tag** from `:0.11` (or `:0.10`) to `:0.12` (or a digest from the 0.12.1 release notes, checked with
   `scripts/verify-image.sh 0.12.1`). The shipped files already say `:0.12`.
3. **Nothing new is switched on.** Planning several days uses the rules engine and the person's own foods; it needs no
   setting.
4. **If you use AI:** `PROMPT_VERSION` is `2026-10-29.1`. Each meal candidate now tells the AI the most of it the app
   accepts. Run `scripts/ai_eval.py` again for each model you use; its report now counts `ideas_lowered` and
   `recipes_lowered`.
5. **If you reach the server over a VPN**, read [Only the header shows over a VPN](#only-the-header-shows-over-a-vpn).

### From v0.10 to v0.11

Read **Upgrading from 0.10** in [CHANGELOG.md](../CHANGELOG.md#0110--2026-10-29) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.11.0.db`, or your backup tool).
   Schema step 25 runs at the first start. It adds two columns to `shares` (a share's end date); shares made before last
   until someone stops them, as before.
2. **Change the tag** from `:0.10` to `:0.11` (or a digest from the 0.11.0 release notes, checked with
   `scripts/verify-image.sh 0.11.0`). The shipped files already say `:0.11`.
3. **Nothing new is switched on.** New: `BACKUP_REMINDER_DAYS` (default 7, `0` for none), and
   `python -m app.admin record-backup` for a backup job that runs outside the app ([Backups and restore](#backups-and-restore)).
4. **If you use AI:** "describe a meal" no longer sends a question about a dose, a supplement amount, a lab result or a
   diagnosis to the AI; the person sees "Ask your care team" instead. `scripts/ai_eval.py` now reads the same output settings
   as the server (`AI_MAX_TOKENS`, `AI_STRUCTURED_OUTPUT` and their `AI_CLOUD_*` twins), so set them as your server has them.

### From v0.9 to v0.10

Read **Upgrading from 0.9** in [CHANGELOG.md](../CHANGELOG.md#0100--2026-10-29) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.10.0.db`, or your backup tool).
   Schema step 24 (sharing) runs at the first start. It adds a table and changes nothing that is there.
2. **Change the tag** from `:0.9` to `:0.10` (or a digest from the 0.10.0 release notes, checked with
   `scripts/verify-image.sh 0.10.0`). The shipped files already say `:0.10`.
3. **Nothing new is switched on.** Sharing is off until you turn it on (`SHARING_ENABLED=true`, or the switch in Server
   settings). A setting you set in the environment still locks it, as before; see [Set it up by code](#set-it-up-by-code) for
   first values.
4. **The iPhone QR code needs HTTPS.** It uses `PUBLIC_URL`, or else the address the page was opened at
   ([`push.md`](push.md#pairing-the-iphone-app-by-qr-code)).

### From v0.8 to v0.9

A host on 0.8 goes straight to the current release: back up, change the tag to `:0.73` and follow this section and
[From v0.9 to v0.10](#from-v09-to-v010), [From v0.10 to v0.11](#from-v010-to-v011), [From v0.11 to v0.12](#from-v011-to-v012) and [From v0.12 to v0.13](#from-v012-to-v013). Schema steps 22 to 26 run at the first start.

Read **Upgrading from 0.8** in [CHANGELOG.md](../CHANGELOG.md#090--2026-10-29) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.9.0.db`, or your backup tool).
   Schema steps 22 (two-step sign-in) and 23 (passkeys) run at the first start. They add tables and change nothing that is there.
2. **Change the tag** from `:0.8` to the current one (`:0.73`), as above.
3. **Nothing new is switched on.** Two-step sign-in and passkeys are each person's choice. "Admins must use two-step sign-in"
   is off until you turn it on (`AUTH_REQUIRE_TWO_STEP_ADMINS=true`, or the switch in Server settings).
4. **For passkeys, set `PUBLIC_URL`** to the address people open. Browsers make passkeys only for a name over HTTPS, never for an
   IP address ([`accounts.md`](accounts.md#passkeys)).
5. **`SECRET_KEY` now also protects the two-step secrets.** Keep backing it up apart from the database
   ([`security.md`](security.md)).

### From v0.7 to v0.8

A host on 0.7 goes straight to the current release: back up, change the tag to `:0.73` and follow this section,
[From v0.8 to v0.9](#from-v08-to-v09), [From v0.9 to v0.10](#from-v09-to-v010), [From v0.10 to v0.11](#from-v010-to-v011), [From v0.11 to v0.12](#from-v011-to-v012) and [From v0.12 to v0.13](#from-v012-to-v013). Schema steps 22 to 26 run at the first start.

Read **Upgrading from 0.7** in [CHANGELOG.md](../CHANGELOG.md#080--2026-10-28) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.8.0.db`, or your backup tool).
   There is no schema step in this release, but a backup before every upgrade is the habit to keep.
2. **Change the tag** from `:0.7` to the current one (`:0.73`), as above.
3. **Nothing new is switched on.** AI recipes are a new AI feature, `recipes`. It runs on the local AI by default
   (`AI_ROUTE_RECIPES=local`) and only for people who agree to Meal data. Cooking steps written by AI stay off until you set
   `AI_RECIPE_STEPS=true`, after a live run of `scripts/ai_eval.py`.
4. **Everyone who uses AI is asked to agree to Meal data again**, because it now covers a recipe's foods and amounts.
5. **New `PROMPT_VERSION` (`2026-10-27.2`).** Run `scripts/ai_eval.py` again for each model you use.

### From v0.6 to v0.7

A host on 0.6 goes straight to the current release: back up, change the tag to `:0.73` and follow this section and
[From v0.7 to v0.8](#from-v07-to-v08). Schema step 21 runs at the first start.

Read **Upgrading from 0.6** in [CHANGELOG.md](../CHANGELOG.md#070--2026-10-27) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.7.0.db`, or your backup tool).
   The first start runs schema step 21: three columns on saved meals for recipes. A recipe that Ask or an assistant saved
   gets its servings and link copied from its note; no note changes.
2. **Change the tag** from `:0.6` to the current one (`:0.73`), as above.
3. **Nothing new is switched on, and nothing needs a setting.** Recipes and "Fit to my targets" are part of meal guidance.
   Nothing is sent to an AI.

### From v0.5 to v0.6

A host on 0.5 goes straight to the current release: back up, change the tag to `:0.73` and follow this section and
the newer sections above. Schema steps 20 and 21 run in one start.

Read **Upgrading from 0.5** in [CHANGELOG.md](../CHANGELOG.md#060--2026-10-27) first.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.6.0.db`, or your backup tool).
   The first start runs schema step 20: two columns on the AI provider list. The provider you have now keeps every setting.
2. **Change the tag** from `:0.5` to the current one (`:0.73`), as above.
3. **Nothing new is switched on.** `AI_CLOUD_PROVIDER` and `AI_EVAL_REPORTS_DIR` do nothing until you set them.
4. **If you ever ran with `AUTH_MODE=none`:** a start with a different `AUTH_MODE` than the last one revokes every assistant and
   phone-shortcut token. People make new ones in Settings.
5. **Outside a container**, the app now makes `DATA_DIR` `0770` and the database files `0600`. If a backup tool reads
   `kidney.db` as another user, give it the app's user, or use `python -m app.admin backup`.

### From v0.4 to v0.5

A host on 0.4 goes straight to the current release: back up, change the tag to `:0.73` and follow this section and
the newer ones above. The schema steps of both upgrades run in one start.

Read **Upgrading from 0.4** in [CHANGELOG.md](../CHANGELOG.md#050--2026-10-22) first; it lists every new setting.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.5.0.db`, or your backup tool).
   The first start runs schema steps 18 and 19, each in its own transaction: two new tables for weights and blood pressure
   readings, then a column that says which phone-shortcut token sent a row. There is no automatic copy, and a backup restores
   into the same or a newer version, never an older one.
2. **Change the tag** from `:0.4` to `:0.5` (or a digest from the 0.5.0 release notes, checked with
   `scripts/verify-image.sh 0.5.0`) in your Quadlet unit, compose file or Kubernetes overlay. The shipped files already say `:0.5`.
3. **Nothing new is switched on.** Phone shortcuts (`PUSH_ENABLED`) are off until an admin turns them on, and a token that lets an
   assistant remember tastes exists only when a person checks the box for it. The weight and blood pressure card on Today has no
   switch: it shows for everyone, and nothing it holds leaves the server.
4. **Behind your own Content-Security-Policy?** If a reverse proxy sets the CSP instead of the app, add the Trusted Types policy
   name `kh-pdf` to the list (`trusted-types kh-sw kh-xml kh-pdf`), or choosing a PDF lab report says "This browser cannot read a PDF
   here". If your proxy lists the paths it passes on and you want phone shortcuts, add `/push/v1/` next to `/mcp`.

### From v0.3 to v0.4

A host on 0.3 goes straight to the current release: take the backup, change the tag to the current one (`:0.73`) and follow this
section and the newer ones above. The schema steps of both upgrades run in one start.

Read **Upgrading from 0.3** in [CHANGELOG.md](../CHANGELOG.md#040--2026-10-22) first; it lists every new setting.

1. **Back up first** (`podman exec kidney-health python -m app.admin backup /data/before-0.4.0.db`, or your backup tool).
   The first start runs schema steps 8 to 17 in one go, each in its own transaction; there is no automatic copy as there was for
   0.3, and a backup restores into the same or a newer version, never an older one.
2. **Change the tag** from `:0.3` to the current one (`:0.73`, or a digest from the latest release notes, checked with
   `scripts/verify-image.sh 0.73.0`) in your Quadlet unit, compose file or Kubernetes overlay. The shipped files say `:0.73`.
   The image now runs Python 3.15 on the same Chainguard base.
3. **Nothing new is switched on.** Assistant access, Ask, voice input, trusted saves and the cloud fallback are off until an admin
   turns them on; an upgraded server that already had a shared AI provider keeps every AI feature on the old rule (`any`) until an
   admin picks a route; lab report photos start on `local`, which is off while no local AI exists.
4. **Behind your own Content-Security-Policy?** If a reverse proxy sets the CSP instead of the app, add the Trusted Types policy
   name `kh-xml` (`trusted-types kh-sw kh-xml`), or the patient-portal lab import cannot read a file (0.5 adds `kh-pdf` for
   reading a PDF lab report, see [From v0.4 to v0.5](#from-v04-to-v05)); and allow
   `microphone=(self)` in `Permissions-Policy` if you use voice input ([security.md](security.md)).
5. **Kubernetes:** the base in `deploy/k8s` is cluster-neutral now. If you applied it directly after editing it, copy
   `deploy/k8s-overlays/example/`, move your values there and apply the overlay.

### From v0.2 to v0.3

Upgrading from v0.2 now goes straight to the current release: do the steps below with the current files, then read
[From v0.3 to v0.4](#from-v03-to-v04) and [From v0.4 to v0.5](#from-v04-to-v05).

0. **An auto-updating v0.2 host: act before v0.3.0 is released.** v0.2's Quadlet unit tracks
   `:latest` with `AutoUpdate=registry`, `HealthOnFailure=kill` and a plain-string `HealthCmd=`
   (run through `/bin/sh`). Once `:latest` points at v0.3, `podman-auto-update` pulls the shell-less
   image under that unit; the restart succeeds, so nothing rolls back, and then the health check
   fails, the container is killed and restarted, about every two minutes. Either do this upgrade
   first (the steps below, with the v0.3 unit), or pin the running v0.2 image by digest
   (`podman inspect kidney-health --format '{{.ImageDigest}}'` → `Image=...@sha256:...`) and
   `systemctl --user disable --now podman-auto-update.timer` until you do. If a host is already in
   the loop: `systemctl --user stop kidney-health`, install the v0.3 unit, `systemctl --user
   daemon-reload`, start it.
1. **Back up first** (`app.admin backup` does not exist in v0.2; with the old image, which still
   has a shell, copy the file: `podman exec kidney-health python -c "import sqlite3; s=sqlite3.connect('/data/kidney.db'); d=sqlite3.connect('/data/v02-backup.db'); s.backup(d)"` and
   `podman cp kidney-health:/data/v02-backup.db .`).
2. **The upgrade makes its own backup too**: before the accounts migration (schema v3) the app copies
   the database to `/data/kidney.db.pre-v3.bak` with the SQLite backup API. It is the rollback path
   and is deleted automatically 30 days after the upgrade (Admin → About shows it while it exists).
   To roll back, stop v0.3, restore that file as `kidney.db` (as in [Restore](#backups-and-restore)) and
   start the old image. **Do not roll back after a second person has signed up**: v0.2 has no
   accounts and would mix everyone's log; restore the pre-v3 backup instead.
3. **Replace your deployment files** with the v0.3 ones (Quadlet unit, `compose.yaml`, `deploy/k8s/`).
   What changed and why it matters:
   * The image has no shell any more: backups, restores and health checks use `python -m app...`.
   * Secrets are files: move `USDA_API_KEY` from the env file into a Podman secret,
     `deploy/secrets/usda_api_key` or the Kubernetes Secret, and add `SECRET_KEY_FILE`.
   * The port is published on `127.0.0.1`; reach the app through your HTTPS proxy.
   * Set **`PUBLIC_URL`** (or `ALLOWED_HOSTS`) if people use a host name: unknown host names now get
     `400 Unknown host`. IP addresses and `localhost` keep working.
   * `--forwarded-allow-ips=*` is gone: list your proxy in `TRUSTED_PROXIES` ([`security.md` §4](security.md#4-proxy-trust-trusted_proxies-per-topology)).
   * Tags: `:latest` now means "newest release", not "main"; `main` builds are `:edge`. Track the minor tag (`:0.73` now).
   * `--userns=keep-id` is no longer recommended (see [User namespaces](#user-namespaces-keep-the-default)).
4. **Accounts.** On first start the existing log becomes the admin's (user 1). If you used
   `APP_PASSWORD`, it becomes that admin's password (you are asked to change it if it is shorter
   than 15 characters); otherwise finish setup with the setup code from the log.
5. Volumes keep working: the owner UID is still 10001 (new volumes are `10001:0`, mode 0770). For a
   bind mount, `:U` or `podman unshare chown -R 10001:0 DIR` sets the new group.

## Building the image yourself

From the repository root (the `.dockerignore` lets only `app/`, `data/foods.json`, `LICENSE`,
`requirements.lock` and `handbook/` into the build):

```bash
podman build --format docker -f deploy/Containerfile -t kidney-health:local .          # Chainguard (published)
podman build --format docker -f deploy/Containerfile.debian -t kidney-health:debian .  # Debian fallback
```

`--format docker` keeps the image `HEALTHCHECK` (Podman's default OCI format drops it; the Quadlet
unit and compose file declare the probe anyway). Dependencies are installed from the hash-locked
`requirements.lock`, wheels only, so a build needs `pypi.org` and `files.pythonhosted.org` but never
compiles anything.

* **Which file?** `deploy/Containerfile` (Chainguard Python, 0 High/Critical findings when chosen)
  is what CI publishes. `deploy/Containerfile.debian` (`python:3.14-slim-trixie`) is the fallback
  if Chainguard's free tier changes or a wheel lags its Python; it keeps `/bin/sh` for debugging but
  has no pip and no setuid binaries. CI builds and smoke-tests both.
* **ARM**: the published image covers linux/arm64 (Raspberry Pi 4/5, Talos on arm64). To build on
  the device itself just run the command above; to cross-build use
  `podman build --platform linux/arm64 ...` with `qemu-user-static` installed. 32-bit ARM is not
  supported.
* **Base digests** are pinned in the `FROM` lines and bumped by Dependabot; to re-resolve them by
  hand: `crane digest cgr.dev/chainguard/python:latest-dev` and `crane digest cgr.dev/chainguard/python:latest`.
  The Chainguard image runs Python 3.15 (its free `latest` moved up from 3.14; the Debian fallback stays on
  3.14). One exception for now: the throw-away `handbook` stage keeps a Python 3.14 `latest-dev` digest,
  because PyYAML, which the handbook toolchain needs, has no 3.15 wheel yet and nothing is built from
  source. It outputs static HTML only, so the runtime image is unaffected; the comment above that `FROM`
  line says when to make it identical to the builder's again.
* The patient handbook is built by a separate, throw-away stage (`handbook`) from the hash-locked
  `handbook/requirements.lock` with `mkdocs build --strict`; only the built site reaches the runtime
  image, read-only at `/app/learn`, and the app serves it at `/learn/`. The build fails on any broken
  link or external asset. To build or preview it without the image, see
  [`handbook/README.md`](../handbook/README.md).

## Local development run

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes --no-deps -r requirements-dev.lock
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers   # DATA_DIR defaults to ./data-local
python -m pytest
```

The app makes `./data-local` readable only by you and your group (mode 0770), and the database files 0600,
whatever your umask is. Other users on the computer cannot open them. If the folder already existed and was open to
everyone, the app closes it, and logs a warning when it cannot.

## Troubleshooting

**`400 Unknown host`** – you opened the app by a host name the app does not know. Set `PUBLIC_URL`
(or `ALLOWED_HOSTS`); the log names the host it refused. IP addresses and `localhost` always work.

**`unable to open database file` / `attempt to write a readonly database`** – `/data` is not
writable by UID 10001. Named volumes need nothing. Bind mounts: `:U` (Podman) or
`podman unshare chown -R 10001:0 DIR`; on SELinux hosts add `:Z` (`ausearch -m avc -ts recent`
shows denials). Kubernetes: `fsGroup: 10001` handles CSI volumes; hostPath-style classes may need
the directory chowned on the node.

**`SECRET_KEY_FILE points to ..., which does not exist`** or `permission denied` – the secret is
missing or unreadable for UID 10001: create the Podman secret / Kubernetes Secret, or fix the file
mode (compose: `0644` in a `0700` directory). Setting both `X` and `X_FILE` is also refused.

**Health check failing** – the probe runs `python -m app.healthcheck` in exec form. A health command
given as a plain string (Docker `--health-cmd`, an old Quadlet `HealthCmd=` line) runs through
`/bin/sh`, which the image does not have: use the JSON form `["python", "-m", "app.healthcheck"]`.
`podman healthcheck run kidney-health` runs it by hand; `podman logs kidney-health` shows Python
errors. On slow storage raise the start period.

**Every request looks like it comes from one address / rate limits hit everyone** – your engine does
not pass client addresses through (rootless Docker, slirp4netns) or `TRUSTED_PROXIES` does not
match your proxy. See [`security.md` §4](security.md#4-proxy-trust-trusted_proxies-per-topology).

**`403` on every save** – the browser's `Origin` does not match: set `PUBLIC_URL` to exactly the
URL in the address bar (scheme, host and port), especially if your proxy rewrites `Host`.

**Sign-in refused over HTTP** – with two or more accounts the app refuses plain-HTTP sign-in from
other machines. Set up HTTPS ([`https.md`](https.md)).

**`https_required` although the browser shows HTTPS** – the app does not believe your proxy's
`X-Forwarded-Proto: https`, because the address it connects from is not in `TRUSTED_PROXIES`. Typical
with rootless Docker or rootless Podman and a proxy on the same host (Caddy, nginx, `tailscale
serve`): the app sees a gateway or its own container address, not `127.0.0.1`. Put the address from
the access log in `TRUSTED_PROXIES` ([`security.md` §4](security.md#4-proxy-trust-trusted_proxies-per-topology)).
Admin → About shows whether the proxy is trusted.

**Memory or pids limit ignored** – rootless engines need cgroup v2 with systemd (see
[Before you start](#before-you-start)); `docker info`/`podman info` show the cgroup version.

**Pod `Pending`** – `kubectl -n kidney-health describe pvc kidney-health-data`: a mistyped
`storageClassName`, no default class, or a `nodeSelector` that matches no node.

**Pod rejected by Pod Security** – any extra container you add (debug, init, restore) must run as
non-root with `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile:
RuntimeDefault`.

**`database is locked`** – two processes share one database. Run exactly one container per volume.

**`USDA request failed`** – the server cannot reach `api.nal.usda.gov:443` (egress rules,
[`network-allowlist.md`](network-allowlist.md)); `USDA API key was rejected` means a wrong key.

**Which version is running?** `podman inspect kidney-health --format '{{.ImageDigest}}'` or
`kubectl -n kidney-health get deploy kidney-health -o jsonpath='{.spec.template.spec.containers[0].image}'`.

### Only the header shows, and the log says "Exceeded concurrency limit"

The page opens but nothing below the header, on any network, and the server log has many `WARNING:  Exceeded concurrency
limit.` lines and `503 Service Unavailable` for `/js/…` files. The image before 0.12.1 allowed only 64 open connections, and
a reverse proxy that opens a new connection for each request goes over that on one page load. Upgrade to 0.12.1 or newer,
which allows 512 (`UVICORN_LIMIT_CONCURRENCY`). On an older image, set the container's command to the image's own
arguments with a higher limit, for example Quadlet
`Exec=--host 0.0.0.0 --port 8000 --no-proxy-headers --no-server-header --timeout-graceful-shutdown 10 --limit-concurrency 512`
or compose `command: [...]` with the same list. Letting the proxy reuse its connections to the app (keep-alive) helps too.

### Only the header shows over a VPN

The address opens, but only the header shows. After about 8 seconds the page says "The app did not start". On the
home Wi-Fi the same address works. The page arrived, but the app's script files did not.

**The likely cause: packets too big for the tunnel.** A VPN such as NetBird, Tailscale or WireGuard wraps each packet
in another one, so packets inside the tunnel must be smaller than on the network underneath. Small answers, such as the
page and the API, fit and get through. Large files need full-size packets. If those are dropped and the "too big"
messages (ICMP) never reach the sender, the download stalls. This is a path MTU black hole. It is likely when the
server sits behind a NetBird routing peer (a network route) rather than running NetBird itself.

**Check it.** Download the largest script, once over the VPN and once on the home Wi-Fi, and compare:

```bash
curl -so /dev/null --max-time 30 -w '%{size_download} %{time_total}\n' https://<address>/js/views/settings.js
curl -so /dev/null --max-time 30 -w '%{size_download} %{time_total}\n' https://<address>/healthz
```

On Wi-Fi the first line prints the whole file, about 150 KB, in well under a second. Over a black hole it stops at a few
kilobytes and waits until `--max-time` ends it, while `/healthz`, which is small, still answers at once.

**Fix it.** Any one of these, then check again:

* **Clamp the TCP segment size on the NetBird routing peer** (Linux), so connections routed through it use packets
  that fit the tunnel:

  ```bash
  # iptables
  sudo iptables -t mangle -A FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
  # or nftables
  sudo nft add table inet mssfix
  sudo nft add chain inet mssfix forward '{ type filter hook forward priority mangle; }'
  sudo nft add rule inet mssfix forward tcp flags syn tcp option maxseg size set rt mtu
  ```

  These rules end at the next reboot. Keep them with your system's firewall tool (for example `/etc/nftables.conf`, or
  `iptables-save` with `netfilter-persistent`).
* **Lower the NetBird interface MTU** on the phone or laptop and on the routing peer, for example
  `netbird up --mtu 1200`. NetBird's default is 1280. This helps when the network under the tunnel is itself smaller,
  such as some mobile or PPPoE links.
* **Run NetBird on the server itself**, so the server is a peer and no route is involved. Its own TCP then picks a
  packet size that fits the tunnel.

**Other things to rule out:**

* **`400 Unknown host`**, and a log line saying the app refused an unknown host: you opened the app by its NetBird name
  (for example `server.netbird.cloud`, or a name in your own NetBird domain). Add that name to `ALLOWED_HOSTS`, or set
  `PUBLIC_URL` to it ([Configuration](#configuration)).
* **An old copy of the app on the device.** The installed app keeps its files for offline use. To start fresh, open
  the app where it works and use **Settings → This device → Clear offline data on this device**. Let waiting entries
  sync first: clearing removes the ones not yet sent. Or clear this site's data in the browser's settings.
* **A blocked script.** A content blocker, or a filtering proxy or DNS on the VPN, can block `.js` files. The browser's
  developer tools (the Network tab) show which file failed.
