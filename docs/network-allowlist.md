# Network allowlist

Four different places need outbound network rules. Keep them separate:

1. [The running app](#1-the-running-app-runtime-egress) (what a firewall or NetworkPolicy around the
   container must allow),
2. [The host that pulls or builds the image](#2-the-host-that-pulls-or-builds-the-image),
3. [CI](#3-ci-github-actions) (GitHub Actions),
4. [The development environment](#4-development-environment-claude-code-cloud) (Claude Code cloud).

The patient's phone or browser talks **only to the app itself**: the UI loads nothing from a CDN,
fonts and scripts are served by the app, and offline mode works with no internet at all.

## 1. The running app (runtime egress)

The app makes **no outbound request until you turn a feature on**. Every outbound HTTP call is HTTPS on
port 443 (a person's own list app on a listed home address may use another port or plain http), made by the server (never the browser) through the app's SSRF-checked transport
(`app/egress.py` for USDA, Open Food Facts, sign-in providers, connected devices, list apps, recipe pages, Instacart and push services,
`app/ai/transport.py` for AI providers: the address is
resolved and checked on every request, private and metadata addresses are refused unless an operator
listed them, redirects are not followed); API keys travel in headers, never in URLs. AI providers are
listed below; what they receive and the AI address rules (`AI_PRIVATE_HOSTS`, `AI_DENY_CIDRS`,
`AI_HTTP_PROXY`) are in [`ai.md`](ai.md).

| Host | Port | Needed when | Default |
|---|---|---|---|
| `api.nal.usda.gov` | 443 | A USDA FoodData Central key is set (`USDA_API_KEY_FILE`, or a key in Settings → Food data): food search, import, and branded-food barcode lookups (`food.usda_branded_barcode`) | off |
| `world.openfoodfacts.org` | 443 | Barcode lookups are on (`food.off_enabled`, Settings → Food data, or the first-run checkbox) **and** the person scanning agreed (`food.off_consent`); only the barcode digits are sent ([`barcode-and-photos.md`](barcode-and-photos.md)). The env-only `OFF_BASE_URL` can point at staging (`world.openfoodfacts.net`) or your own Product Opener instead. With `OFF_ACCOUNT_USER` and its password set, a person can also send one food's label facts there by hand ([how](barcode-and-photos.md#send-a-label-to-open-food-facts)). | off |
| `images.openfoodfacts.org` | 443 | The same two switches, for the photos of products in a person's pantry. The server fetches each photo once and keeps it. With this host blocked, everything else works and people can take their own photos | off |
| `api.openai.com` | 443 | AI with the `openai` preset | off (`AI_ENABLED=false`) |
| `openrouter.ai` | 443 | AI with the `openrouter` preset | off |
| `inference-api.nousresearch.com` | 443 | AI with the `nous_portal` preset | off |
| your AI host (e.g. `ollama:11434`, `host.containers.internal:8643`, `litellm.lan:4000`) | its port | A local Ollama, Hermes, a LiteLLM proxy or other OpenAI-compatible server, for `AI_PROVIDER` and for `AI_CLOUD_PROVIDER`. Private addresses are reachable only when listed in the env-only `AI_PRIVATE_HOSTS`. | off |
| your speech-to-text host (`STT_BASE_URL`, e.g. `stt:8000` from `deploy/compose.stt-whisper.yaml`, or a cloud service such as `api.openai.com`) | its port | The Ask microphone is on (`ai.voice_enabled`, needs Ask) **and** a person agreed: the app sends one recording (a minute at most) to `{STT_BASE_URL}/audio/transcriptions`. The same SSRF-checked transport and the same address rules as an AI provider: a private address only when listed in `AI_PRIVATE_HOSTS`, no redirects. A local container needs **no** internet at all: put it on an `internal` network. See [`ai.md`](ai.md#voice-input-speech-to-text). | off |
| `api.pwnedpasswords.com` | 443 | `PASSWORD_BREACH_CHECK=true` (k-anonymity: only 5 hex characters of a hash leave the server) | off |
| `wbsapi.withings.net` | 443 | Withings and Whoop are on (`DEVICES_ENABLED`) **and** Withings is set up (`WITHINGS_ENABLED`) **and** a person connected their Withings account: the server exchanges the one-time code for tokens, refreshes them, fetches that person's weight, blood pressure and pulse every few hours, and on Disconnect asks Withings to end the access. Nothing about the person is sent. Through `app/egress.py`; private addresses are always refused. The person's browser alone visits `account.withings.com` to say yes ([`devices.md`](devices.md)). | off |
| `api.prod.whoop.com` | 443 | Withings and Whoop are on (`DEVICES_ENABLED`) **and** Whoop is set up (`WHOOP_ENABLED`) **and** a person connected their Whoop account: the server exchanges the one-time code for tokens, refreshes them, fetches that person's cycles, recoveries, sleeps and workouts every few hours, and on Disconnect asks Whoop to end the access. Nothing about the person is sent. Through `app/egress.py`; private addresses are always refused. The person's browser visits the same host to say yes ([`devices.md`](devices.md)). | off |
| each person's own Grocy, KitchenOwl or Mealie (the address they enter) | its port | The shopping list app is on (`LIST_SYNC_ENABLED`) **and** a person set one up in Settings → Shopping list app: **Test** and **Send** reach it with the person's key. Only the foods' names and amounts are sent. Through `app/egress.py`; a private address only when listed in the env-only `LIST_SYNC_ALLOWED_HOSTS` (host names, addresses, networks); plain `http` only to such a listed address; redirects never followed ([`list-sync.md`](list-sync.md)). | off |
| the kitchen scale (`KITCHEN_SCALE_URL`, e.g. `192.168.1.40`) | its port (80) | Someone has the scale panel open in the food entry sheet: a WebSocket to the scale on your home network, which sends weights; the server sends only "zero" and how often to send. Home-network addresses only, checked at every connection; no proxy. Nothing about a person is sent ([`kitchen-scale.md`](kitchen-scale.md)). | off |
| `connect.instacart.com` (or `connect.dev.instacart.tools` with `INSTACART_BASE_URL`) | 443 | Instacart is on (`INSTACART_ENABLED` and the server's own key in `INSTACART_API_KEY_FILE`) **and** a person presses **Send to Instacart** in Plan → Shopping list → Open in Instacart: the server sends the title "Shopping list" and each chosen food's name and amount, and gets back a link. Nothing about the person. Through `app/egress.py`; private addresses are always refused, redirects never followed. The person's browser then opens the link on Instacart's own site ([`instacart.md`](instacart.md)). | off |
| `api.github.com` | 443 | GitHub issues are set up (`GITHUB_ISSUES_TOKEN_FILE` and `GITHUB_ISSUES_REPO`) **and** an admin presses **Open a GitHub issue** in Server administration → Feedback: the server sends the title and text the admin saw, and the app version. Nothing about the person. Through `app/egress.py`; private addresses are always refused, redirects never followed. | off |
| any public web site a person pastes a recipe link for | 80, 443 | Recipe pages are on (`RECIPE_IMPORT_ENABLED`) **and** a person pastes a recipe page's link in Plan → Import a recipe: the server opens that one page (at most 2 MiB, 15 s, 3 redirects, each checked again) and keeps only its link. Private and metadata addresses are always refused. Nothing about the person is sent. A firewall that allows only the hosts above blocks this: leave it off, and pasting the ingredients still works ([`recipe-import.md`](recipe-import.md)). | off |
| your own search server and page reader | the port in the address | `RECIPE_SEARCH_URL` and `RECIPE_READER_URL` are set. A person or Ask searches for a recipe: only the words are sent. The reader gets only a page's link | off |
| each sign-in provider (`OIDC_ISSUER`, and `OIDC_<NAME>_ISSUER` for each name in `OIDC_PROVIDERS`: for Google `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com`; for Authentik its own host) | 443 | Sign-in with a provider is on (`OIDC_ENABLED=true`): the server reads the provider's configuration and keys and exchanges the one-time code for the ID token, through `app/egress.py`. A private address (a home Authentik) only with `OIDC_ALLOW_PRIVATE_ISSUER=true`. The browser only follows redirects to the provider's sign-in page. | off |
| the push services: `web.push.apple.com` (and other `*.push.apple.com`), `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `*.notify.windows.com` (for example `wns2-par02p.notify.windows.com`) | 443 | Reminders are on (`REMINDERS_ENABLED`) **and** a person turned on notifications on a device in Settings → Reminders: at a reminder's time, or on **Send a test**, the server sends one encrypted message to that device's push service (Apple for iPhone, iPad and Safari on a Mac, Google for Chrome and Edge on Android and most computers, Mozilla for Firefox, Microsoft for some Edge on Windows). The message says only "Time to log lunch." or similar, the server's name and a link to it: no health data. Only these hosts are accepted, `https` on port 443; a device on any other push service is refused when it is added. Through `app/egress.py`; private addresses are always refused, redirects never followed ([`reminders.md`](reminders.md)). | off |
| your mail server (`SMTP_HOST`) | `SMTP_PORT` (587 by default; 465 with `tls`) | Email for password resets is on (`EMAIL_ENABLED`): the server sends a confirmation email when a person adds an address, a reset email when they use "Forgot your password?", and an admin's test email. This is SMTP, not HTTP, so it does not go through `app/egress.py`: the server connects only to the host you set, never to one taken from a request, and checks its certificate (`starttls` or `tls`). `SMTP_SECURITY=none` is allowed only to `localhost`, `127.0.0.1` or `::1`. The emails hold a user name and a link, no health data ([`accounts.md`](accounts.md#password-reset-by-email)). | off |

Not used: telemetry, update checks, analytics. The patient handbook at `/learn` makes no request outside the server either:
its fonts, scripts and search run from the image (a CI build fails on any external asset). DNS
resolution is needed for any of the hosts above.

**How to enforce it.**

* **Kubernetes:** `deploy/k8s/networkpolicy.yaml` allows DNS plus HTTPS to public addresses only
  (private, CGNAT, link-local and loopback ranges are excluded, which blocks cloud metadata and the
  API server). With Cilium, `deploy/k8s/cilium-networkpolicy.example.yaml` narrows that to the exact
  host names above (uncomment the AI hosts you use). A LAN AI host needs its own `ipBlock` rule
  (commented example in `networkpolicy.yaml`). On Talos, enable NetworkPolicy in Flannel first
  ([`deployment.md`](deployment.md#4-make-networkpolicy-real-on-talos)).
* **Rootless Podman / Docker:** there is no simple per-container egress allowlist (an accepted
  residual risk, [`security.md`](security.md#10-accepted-residual-risks)). Use a host firewall or your
  router if you need one. The optional Ollama overlay puts Ollama on an `internal` network with no
  route out at all, and so does the speech-to-text overlay (`deploy/compose.stt-whisper.yaml`): its model is put in a
  volume beforehand and the running container must never reach the internet.
* **Egress proxy:** the AI client ignores `HTTP(S)_PROXY` on purpose; set `AI_HTTP_PROXY` explicitly
  if AI calls must go through a proxy (address pinning is then the proxy's job, and per-user base
  URLs are disabled). The health check never uses a proxy.

## 2. The host that pulls or builds the image

**Pulling the published image** (Quadlet, compose, Kubernetes nodes):

```
ghcr.io
pkg-containers.githubusercontent.com
```

**Verifying it** with `scripts/verify-image.sh`: `ghcr.io`, `api.github.com` (`gh attestation`),
and Sigstore's public services (`tuf-repo-cdn.sigstore.dev`, `rekor.sigstore.dev`,
`fulcio.sigstore.dev`).

**Building it yourself** additionally needs:

| Host | For |
|---|---|
| `cgr.dev` and its blob storage (a `*.r2.cloudflarestorage.com` host, redirected to by cgr.dev) | Chainguard `python:latest-dev` / `:latest` base images (`deploy/Containerfile`) |
| `pypi.org`, `files.pythonhosted.org` | The hash-locked wheels from `requirements.lock`, and the handbook toolchain from `handbook/requirements.lock` (the image's `handbook` stage) |
| `registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com` | Only for `deploy/Containerfile.debian` (python:3.14-slim-trixie) or the Caddy example. Anonymous Docker Hub pulls are rate-limited. |
| `proxy.golang.org`, `sum.golang.org` | Only for the Caddy image with a DNS module (`xcaddy` downloads Go modules and checks them against the checksum database) |
| `docker.io/ollama/ollama` (Docker Hub hosts above) | Only for the Ollama overlay; then the model pull reaches `registry.ollama.ai` and its download CDN once |

The Caddy container itself needs the ACME endpoints (`acme-v02.api.letsencrypt.org`) and your DNS
provider's API (for Cloudflare `api.cloudflare.com`) to obtain and renew certificates.

## 3. CI (GitHub Actions)

GitHub-hosted runners have open egress, so this list matters only for self-hosted runners or
egress auditing. The workflows reach:

| Host | For |
|---|---|
| `github.com`, `api.github.com`, `codeload.github.com` | Checkout, action downloads, `gh`, attestations |
| `objects.githubusercontent.com`, `release-assets.githubusercontent.com` | Release downloads, each SHA-256 checked: actionlint 1.7.12, hadolint 2.14.0, kubeconform v0.8.0, kustomize v5.8.2, ruff 0.17.0; setup-python and setup-node toolchains |
| `raw.githubusercontent.com` | kubeconform schemas (`yannh/kubernetes-json-schema`, `datreeio/CRDs-catalog`) |
| `pypi.org`, `files.pythonhosted.org` | Hash-locked test and lint dependencies |
| `cgr.dev` (+ blob storage), `registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com` | Base images; `moby/buildkit` and `tonistiigi/binfmt` (pinned by digest) |
| `ghcr.io`, `pkg-containers.githubusercontent.com` | Pushing the image by digest, scanning it, moving tags; the zizmor container |
| `grype.anchore.io` | The Grype vulnerability database (fresh on every scan) |
| `fulcio.sigstore.dev`, `rekor.sigstore.dev`, `tuf-repo-cdn.sigstore.dev` | Keyless cosign signing and GitHub attestations (public repository only) |
| `nodejs.org` (if the toolchain cache misses) | `actions/setup-node` |
| none extra | The `handbook` job's browser check uses the runner's preinstalled Google Chrome (no browser download) and talks only to the app on `127.0.0.1` |
| `*.github.io` (Pages) | `handbook-pages.yml` deploys the public copy of the handbook through the Pages API, only when the repository variable `HANDBOOK_PAGES` is `true` |
| Every external link in the handbook | `handbook-links.yml` (weekly) checks the sources and links of the handbook with lychee |

## 4. Development environment (Claude Code cloud)

In the Claude Code environment settings choose **Custom**, keep the default package-manager list
enabled, and add the domains below under *Allowed domains*
(<https://code.claude.com/docs/en/cloud-environments#network-access>). Nothing in this section is
needed by the running app.

### Core (paste-ready, one per line)

```
github.com
api.github.com
raw.githubusercontent.com
objects.githubusercontent.com
release-assets.githubusercontent.com
codeload.github.com
uploads.github.com
ghcr.io
pkg-containers.githubusercontent.com
cgr.dev
hub.docker.com
registry-1.docker.io
auth.docker.io
fdc.nal.usda.gov
api.nal.usda.gov
world.openfoodfacts.org
images.openfoodfacts.org
www.kidney.org
kidney.org
www.kidneykitchen.org
www.kidneyfund.org
www.niddk.nih.gov
kdigo.org
www.ajkd.org
www.kidney-international.org
diabetes.org
diabetesjournals.org
professional.diabetes.org
pubmed.ncbi.nlm.nih.gov
www.ncbi.nlm.nih.gov
pmc.ncbi.nlm.nih.gov
ods.od.nih.gov
www.fda.gov
www.dietaryguidelines.gov
www.davita.com
www.freseniuskidneycare.com
www.eatright.org
polyformproject.org
spdx.org
```

### Recommended additions

```
static.openfoodfacts.org
medlineplus.gov
www.mayoclinic.org
www.cdc.gov
www.who.int
www.heart.org
www.nhs.uk
kidneycareuk.org
www.kidneyresearchuk.org
www.bda.uk.com
breakthrought1d.org
doi.org
academic.oup.com
link.springer.com
www.sciencedirect.com
onlinelibrary.wiley.com
jamanetwork.com
www.nejm.org
www.thelancet.com
dl.k8s.io
docs.siderolabs.com
kubernetes.io
docs.podman.io
podman.io
docs.docker.com
docs.sigstore.dev
docs.zizmor.sh
grype.anchore.io
fastapi.tiangolo.com
docs.pydantic.dev
docs.python.org
docs.pytest.org
developer.mozilla.org
playwright.dev
code.claude.com
docs.claude.com
```

What each group is for:

| Domains | Purpose |
|---|---|
| GitHub hosts | git, pull requests, action and tool release downloads (and their SHA-256 files), resolving action SHAs |
| `ghcr.io`, `cgr.dev`, Docker Hub hosts | Inspecting image digests and configs (`crane digest`, registry API) for the pinned `FROM` lines; there is no container daemon in this environment |
| `fdc.nal.usda.gov`, `api.nal.usda.gov`, `world.openfoodfacts.org` | Food data: the SR Legacy download used by `scripts/build_food_db.py`, and API checks |
| Kidney, diabetes and literature sites | Checking every clinical number against its source (`docs/research/`, the handbook bibliography) |
| Kubernetes, Talos, Podman, Docker, Sigstore, zizmor, Grype docs | Re-verifying the deployment guidance (`docs/dev/research/01-rootless-and-security.md` §8) |
| Stack documentation | FastAPI, Pydantic, Python, pytest, MDN, Playwright |

Already covered by the default package-manager list (keep it enabled): `pypi.org`,
`files.pythonhosted.org`, `registry.npmjs.org`, `proxy.golang.org`, `index.crates.io`. Playwright's
Chromium is preinstalled, so no browser downloads are needed. If a fetch to a new reference site is
denied, add just that host.
