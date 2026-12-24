---
title: Network allowlist
description: "The outbound hosts kidney-health needs for each feature, how to enforce them, and why the handbook and the phone need none."
slug: network-allowlist
audience: [self-hoster]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-07
fact_checked: 2026-10-05
sources: [ALLOWLIST, NOTE01, NOTE03, NOTE04, NOTE08, NOTE30, NOTE33, NOTE35, SECDOC, K8S-NETPOL, OFF-API, FDC-API]
---

# Network allowlist

The running app makes **no outbound request until you switch a feature on**. Every outbound web call is
HTTPS, made by the server (never by the phone), through a transport that checks addresses before
connecting; API keys travel in headers, never in URLs ([network allowlist][ALLOWLIST];
[design note 01][NOTE01]).

The web app on a phone talks only to your server: it loads nothing from a CDN, and the handbook at `/learn` is
built offline and loads nothing from the internet either, no fonts, no scripts, no images
([design note 08][NOTE08]). The iPhone app is different: with its own keys and switches it can reach USDA, Open Food Facts, a recipe page or an
AI directly ([Install the app](../app/install.md#the-iphone-app)).

## What the running app may reach

| Host | Port | Needed when | Default |
|---|---|---|---|
| `api.nal.usda.gov` | 443 | a USDA key is set (shared or a person's own) ([USDA][FDC-API]) | off |
| `world.openfoodfacts.org` | 443 | barcode lookups are on ([Open Food Facts][OFF-API]) | off |
| `api.openai.com` | 443 | AI with the `openai` preset | off |
| `openrouter.ai` | 443 | AI with the `openrouter` preset | off |
| `inference-api.nousresearch.com` | 443 | AI with the `nous_portal` preset | off |
| your AI host, e.g. `ollama:11434` or `litellm.lan:4000` | its port | a local Ollama, Hermes, a LiteLLM proxy or other compatible server (`AI_PROVIDER` or `AI_CLOUD_PROVIDER`), listed in `AI_PRIVATE_HOSTS` | off |
| your speech-to-text host (`STT_BASE_URL`), e.g. `stt:8000` | its port | the Ask microphone is on and a person agreed; one recording goes there to become text. Same address rules as an AI host; a local container needs no internet at all | off |
| `api.pwnedpasswords.com` | 443 | `PASSWORD_BREACH_CHECK=true` | off |
| `wbsapi.withings.net` | 443 | `DEVICES_ENABLED`, `WITHINGS_ENABLED` and a person connected Withings; the server fetches their weight, blood pressure and pulse every few hours. Nothing about the person is sent | off |
| `api.prod.whoop.com` | 443 | `DEVICES_ENABLED`, `WHOOP_ENABLED` and a person connected Whoop; the server fetches their cycles, recovery, sleep and workouts every few hours. Nothing about the person is sent | off |
| each sign-in provider (`OIDC_ISSUER`, `OIDC_<NAME>_ISSUER`); for Google `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com` | 443 | `OIDC_ENABLED=true`; the server reads the provider's keys and swaps the one-time code for a sign-in token. A home Authentik needs `OIDC_ALLOW_PRIVATE_ISSUER=true` | off |
| each person's own Grocy, KitchenOwl or Mealie | its port | `LIST_SYNC_ENABLED` and a person set one up; only food names and amounts are sent. A home address only when listed in `LIST_SYNC_ALLOWED_HOSTS` ([design note 30][NOTE30]) | off |
| the kitchen scale (`KITCHEN_SCALE_URL`) | its port (80) | `KITCHEN_SCALE_URL` is set and someone is weighing; the scale sends weights and the server sends only "zero". Home-network addresses only | off |
| `connect.instacart.com` (`connect.dev.instacart.tools` for a development key) | 443 | `INSTACART_ENABLED`, the server's own key, and a person sends the shopping list; only each food's name and amount are sent ([design note 33][NOTE33]) | off |
| `*.push.apple.com`, `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `*.notify.windows.com` | 443 | `REMINDERS_ENABLED` and a person turned on notifications on a device; at each reminder the server sends that device's push service one encrypted message with plain words such as "Time to log lunch." or "You have a new note." ([design note 35][NOTE35]) | off |
| any public recipe site a person pastes a link for | 80, 443 | `RECIPE_IMPORT_ENABLED` and a person imports a recipe page; private addresses are always refused. A strict firewall blocks this: leave it off, and pasting ingredients still works | off |
| your own search server and page reader | the port in the address | `RECIPE_SEARCH_URL` and `RECIPE_READER_URL` are set. A person or Ask searches for a recipe: only the words are sent. The reader gets only a page's link | off |
| your mail server (`SMTP_HOST`) | `SMTP_PORT` (587; 465 with `tls`) | `EMAIL_ENABLED`; the server sends confirmation, password reset, "you have a new note" and test emails. This is SMTP, not HTTP. The emails hold a user name and a link, no health data | off |

Not needed: `images.openfoodfacts.org` (the app shows no product images), telemetry, update checks or
analytics (there are none). DNS is needed for any host above ([design note 03][NOTE03];
[design note 04][NOTE04]).

## Private addresses and AI

Shared AI providers may reach private, loopback or link-local addresses **only** when listed in the
env-only `AI_PRIVATE_HOSTS` (for example `ollama:11434,192.168.1.10:8643`). Each resolved address is
checked and pinned, and redirects are not followed. People's own AI addresses (if you allow them) must be
public HTTPS on port 443. The AI client ignores `HTTP(S)_PROXY`; set `AI_HTTP_PROXY` if AI must go through
a proxy ([design note 04][NOTE04]).

## How to enforce it

- **Kubernetes:** `deploy/k8s/networkpolicy.yaml` allows DNS and HTTPS to **public** addresses only
  (private, CGNAT, link-local and loopback excluded, so cloud metadata and the API server are blocked).
  With Cilium, `cilium-networkpolicy.example.yaml` narrows it to the exact host names above. A NetworkPolicy
  only works if your network plugin enforces it; on Talos, switch it on in Flannel first
  ([Kubernetes: Network Policies][K8S-NETPOL]; [Kubernetes](kubernetes.md)).
- **Rootless Podman or Docker:** there is no simple per-container egress allowlist. Use a host firewall or
  your router if you need one. The optional Ollama overlay puts Ollama on an `internal` network with no
  route out at all ([operator security guide][SECDOC]).

## The host that pulls or builds the image

| For | Hosts |
|---|---|
| Pulling the image | `ghcr.io`, `pkg-containers.githubusercontent.com` |
| Verifying it | `ghcr.io`, `api.github.com`, and Sigstore's `tuf-repo-cdn.sigstore.dev`, `rekor.sigstore.dev`, `fulcio.sigstore.dev` |
| Building it yourself | `cgr.dev` (and its blob storage), `pypi.org`, `files.pythonhosted.org`; Docker Hub hosts only for the Debian fallback or the Caddy image |
| Caddy certificates | `acme-v02.api.letsencrypt.org` and your DNS provider's API (for Cloudflare `api.cloudflare.com`) |

The handbook is built inside the image build from hash-locked packages on `pypi.org`; serving it needs
nothing ([Building the handbook](building-the-handbook.md)). The repository's
[network allowlist][ALLOWLIST] also lists CI and development hosts.

## If something goes wrong

- **`USDA request failed`**: the server cannot reach `api.nal.usda.gov:443`. Check egress rules.
  `USDA API key was rejected` means a wrong key.
- **Barcode lookups time out**: allow `world.openfoodfacts.org:443`.
- **A local AI server is refused**: add its `host:port` to `AI_PRIVATE_HOSTS`, and on Kubernetes add an
  egress rule for its address.
- More: [Troubleshooting](troubleshooting.md).

## Related pages

- [Configuration](configuration.md) · [Security](security.md) · [Kubernetes](kubernetes.md)
- For your users: [Privacy and your data](../app/privacy.md)

## Sources

- [Network allowlist][ALLOWLIST] (repository); [operator security guide][SECDOC].
- [Design note 01][NOTE01]; [design note 03][NOTE03] R10; [design note 04][NOTE04] R4–R5 and security review; [design note 08][NOTE08].
- [Kubernetes: Network Policies][K8S-NETPOL]; [Open Food Facts API][OFF-API]; [USDA FoodData Central API guide][FDC-API].
