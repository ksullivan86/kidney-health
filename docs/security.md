# Security guide for operators

This guide is for the person who runs kidney-health for themselves or their household. It explains
what the app protects, which defaults do the protecting, what you must still do yourself, and how
to check each runtime. The design behind it is in
[`docs/dev/research/01-rootless-and-security.md`](dev/research/01-rootless-and-security.md)
(sections 2, 5 and 10) and [`07-accounts-settings-secrets.md`](dev/research/07-accounts-settings-secrets.md).
How to report a vulnerability, and how to verify an image before you run it, is in
[`SECURITY.md`](../SECURITY.md).

Contents:

1. [What is at stake](#1-what-is-at-stake)
2. [Threat model in one table](#2-threat-model-in-one-table)
3. [The defaults and why](#3-the-defaults-and-why)
4. [Proxy trust: `TRUSTED_PROXIES` per topology](#4-proxy-trust-trusted_proxies-per-topology)
5. [Checklists: rootless Podman, rootless Docker, Kubernetes](#5-checklists)
6. [Secrets, the `SECRET_KEY` and backups](#6-secrets-the-secret_key-and-backups)
7. [Never mount the container engine's socket](#7-never-mount-the-container-engines-socket)
8. [Optional features that send data out](#8-optional-features-that-send-data-out)
9. [Supply chain: what CI guarantees](#9-supply-chain-what-ci-guarantees)
10. [Accepted residual risks](#10-accepted-residual-risks)

## 1. What is at stake

| Asset | Why it matters |
|---|---|
| **Health data**: kidney disease stage, dialysis schedule, diabetes type, weight, every meal | Special-category personal data about patients. |
| **Integrity of targets and food values** | A tampered potassium target or food value can lead to an unsafe meal (for example high potassium on dialysis). This is a **safety** asset, not only a privacy one. |
| **API keys** (USDA, an AI provider) | Theft costs money or misuses your AI agent. |
| **Passwords and sessions** | Account takeover leads to everything above. |
| **Your host** | A container escape must never land as root, or as your own user. |
| **Backups** | They contain all of the above. |

## 2. Threat model in one table

| Who | Can do | Main defences |
|---|---|---|
| Internet attacker | Reaches the app only if you expose it | Publish on `127.0.0.1` only; HTTPS proxy in front; local accounts with NIST password rules and throttling; Host allowlist |
| A device on your LAN | Hits published ports, sniffs plain HTTP, tries CSRF or DNS rebinding through your browser | Loopback publishing, HTTPS, `Sec-Fetch-Site`/`Origin` checks plus a required `X-Requested-With` header, the Host allowlist (`ALLOWED_HOSTS`, `PUBLIC_URL`) |
| Another household user | Has a valid account; tries to read your log or your keys | Every query is scoped to the signed-in user; "not yours" answers 404; keys are write-only (the API shows only `•••• last4`) |
| Hostile upstream data (Open Food Facts, AI output) | Injects script or prompt text | Strict CSP with no inline script, Trusted Types, text-only rendering; AI gets no tools and its output never triggers writes |
| Supply-chain attacker | Compromises a package, an action or a base image | Hash-locked wheels, digest-pinned bases, SHA-pinned actions, Grype gate, signed images (section 9) |
| Code running inside the container | Tries to escape or move sideways | Rootless engine, non-root UID 10001, no capabilities, no-new-privileges, seccomp, read-only root, no shell, NetworkPolicy |
| A lost phone | Holds a session and cached pages | Session idle timeout, sign-out clears site data, the service worker never caches `/api/*`, `Cache-Control: no-store` |
| A phone-shortcut token that leaks (phone switched on **Phone shortcuts**, off by default; [`push.md`](push.md)) | Adds plausible weights and blood pressure readings to one person's log, at most 60 requests of 50 rows an hour and 20 weights and 30 readings a day; reads, changes and deletes nothing, reaches no other route | A separate token family (`khd_`, the one scope `body:write`) that `/mcp` and every `/api` route refuse; answers are counts only; ranges and day limits as for typed rows; expiry at most 365 days, or never when the person chooses it and the admin allows it (`TOKENS_ALLOW_NEVER_EXPIRING`); Revoke and "Delete what it sent"; every token ends on a password change; a wrong token counts toward the address's sign-in limit |

## 3. The defaults and why

Every shipped profile (Quadlet, compose, the Docker example, Kubernetes) applies the same baseline.
Do not remove a line unless you understand what it stops.

| Default | What it stops |
|---|---|
| **Rootless engine, default user namespace** (never `keep-id`) | Container UID 10001 is an unused subordinate UID on the host. An escape lands as a user that owns nothing, not as root and not as you. `keep-id` would make the app *you* on the host (your `~/.ssh`, your other containers). |
| **UID 10001, no shell, no pip, no package manager** in the image (Chainguard Python) | An attacker with code execution has no tools to work with and nothing to escalate with. The Debian fallback image keeps a shell but has no pip and no setuid binaries. |
| **Code owned by root, read-only root filesystem**, tmpfs `/tmp` | A compromised process cannot rewrite the app to persist. Only `/data` is writable. |
| **`cap_drop: ALL`, `no-new-privileges`, default seccomp**, SELinux `container_t` | The process has no kernel privileges and cannot gain any. |
| **Memory 512 MiB, PIDs 128** | A request flood or a bug cannot take the host down with it. |
| **Publish on `127.0.0.1` only** | LAN devices cannot bypass your HTTPS proxy and its login by talking to port 8000 directly. |
| **Secrets as files** (`*_FILE`), never env vars | Env vars leak through `inspect`, `/proc/<pid>/environ`, child processes and crash dumps. |
| **uvicorn `--no-proxy-headers`**; the app trusts `X-Forwarded-*` only from `TRUSTED_PROXIES` | Clients cannot fake their address (to dodge rate limits) or fake HTTPS. |
| **Host allowlist**: localhost, IP literals, the `PUBLIC_URL` host and `ALLOWED_HOSTS` | DNS rebinding: a web page whose name re-resolves to your server would otherwise be "same-origin" with the app. Unknown names get `400 Unknown host` and one log line naming the host to add. |
| **Security headers** on every response: strict CSP, `frame-ancestors 'none'`, Trusted Types (three named policies, each created in one file: `kh-sw` for the service worker, `kh-xml` for reading a patient-portal C-CDA file in the browser and `kh-pdf` for the PDF reader, which makes its worker from one vendored URL; no default policy), `nosniff`, `no-referrer`, COOP/CORP; HSTS over HTTPS | Script injection, clickjacking, referrer leaks. The patient handbook at `/learn` gets its own, slightly looser policy ([below](#the-handbook-at-learn-its-own-policy-and-its-own-origin)). |
| **At most 512 open connections** (`UVICORN_LIMIT_CONCURRENCY`, 503 beyond), `MAX_BODY_BYTES` 1 MiB, photos `MAX_IMAGE_BYTES` 4 MiB with a header check, an import of a person's own export `MAX_IMPORT_BYTES` 16 MiB (that one path only; the file is strictly validated and written in one transaction, `app/data_import.py`) | Connection floods and oversized bodies. |
| **Local accounts by default** (`AUTH_MODE=local`) with a one-time setup code | No "first visitor becomes admin" race. Passwords of at least 15 characters (NIST SP 800-63B-4), Argon2id, throttling. |
| **Sign-in with a provider off by default** (`OIDC_ENABLED`; [accounts.md](accounts.md#sign-in-with-authentik-google-or-another-provider)) | No company is involved unless you choose one. When on: the authorization code flow with PKCE (S256), `state` and `nonce`; the flow is tied to the browser that started it by a 10-minute `HttpOnly` cookie; the ID token's signature is checked with the provider's keys (RS, PS, ES and EdDSA; never `none` or HS256), and its issuer, audience, times and nonce too; the client secret only as a file and never shown. Unknown people get no account unless you allow it. |

### The handbook at `/learn`: its own policy, and its own origin

The image serves the patient handbook (a static MkDocs site, built in the image's `handbook` stage) at
`/learn/`, public like the app's own pages because it holds no personal data. Its theme needs a few
small inline scripts per page, which the app's policy forbids, so `/learn` gets its own
Content-Security-Policy (`app/handbook.py`; `docs/dev/research/08-handbook-site.md` §4.6):

* inline scripts are allowed **by exact SHA-256 hash only**, computed at start-up from the files the
  app serves (about 8 for the whole site), never with `'unsafe-inline'`; any other inline or external
  script is blocked. More than 64 distinct inline scripts, or a page that is not UTF-8, and the app
  refuses to serve the handbook (logged as an error; `/learn` answers 404, the food log runs on);
* `img-src 'self' data:` for the theme's icons, and **no Trusted Types** (the theme's search worker and
  page loading are not Trusted-Types clean);
* everything else is the app's baseline: `default-src`, `connect-src`, `worker-src` and the rest
  `'self'`, `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`, and the same `nosniff`,
  `no-referrer`, COOP, CORP and HSTS headers.

`/learn` never reads or sends data, and `/learn/` responses carry no cookies of their own, but the two
policies do share an origin with the API. Operators who want strict isolation serve the handbook from
**its own host name** instead, so the looser policy never shares an origin (cookies, storage, API) with
the app:

```bash
# 1. Copy the built handbook out of the image you run (no shell needed in the image).
mkdir -p learn-site
podman create --name kh-learn ghcr.io/ksullivan86/kidney-health:0.30
podman cp kh-learn:/app/learn ./learn-site/learn && podman rm kh-learn     # docker: same commands
# 2. The header your proxy must send there (the same policy the app sends at /learn):
podman run --rm --entrypoint python -v "$PWD/learn-site/learn:/site:ro,Z" \
  ghcr.io/ksullivan86/kidney-health:0.30 -m app.handbook csp /site
```

3. Serve `./learn-site` as static files on its own name, for example
   `https://learn.home.example.net/learn/`, keeping the `/learn/` path (the build expects it), with that
   `Content-Security-Policy` header plus `X-Content-Type-Options: nosniff` and `Referrer-Policy:
   no-referrer`. Recompute the header after every upgrade: the hashes change with the theme.
4. On the app, set `HANDBOOK_DIR` to a path that does not exist (so `/learn` answers 404 there) and
   `HANDBOOK_PUBLIC_URL=https://learn.home.example.net/learn/`, so the app's **Learn** links go to the
   new address.

A public copy on GitHub Pages (`.github/workflows/handbook-pages.yml`, opt-in) works the same way
through `HANDBOOK_PUBLIC_URL`, but then readers load it from the internet, and Pages cannot send a CSP
header.

## 4. Proxy trust: `TRUSTED_PROXIES` per topology

`TRUSTED_PROXIES` lists the addresses whose `X-Forwarded-For`/`-Proto` (and, in `AUTH_MODE=proxy`,
the identity header) the app believes. The right value depends on **what source address the
container engine shows the app**, and rootless engines do surprising things. Getting it wrong in the
"too wide" direction lets anyone forge their address or, in proxy mode, their identity. Getting it
wrong in the "too narrow" direction is safe: proxy headers are ignored and everyone appears to come
from the proxy (rate limits then key on the proxy, which the app detects and skips).

**Find the address the app sees, do not guess it.** Open the app once through your proxy, then read
the access log (`journalctl --user -u kidney-health`, `podman logs kidney-health`, `docker logs
kidney-health` or `kubectl logs deploy/kidney-health`). Each line starts with the TCP peer, for
example `INFO:     10.88.0.5:51234 - "GET / HTTP/1.1" 200`. Put that address in `TRUSTED_PROXIES`
and restart. The app then logs `first request with X-Forwarded-For came from trusted proxy …`, and
Admin → About shows it, together with a counter of identity headers ignored from untrusted peers
(a non-zero counter in proxy mode means `TRUSTED_PROXIES` or the proxy secret is wrong).

| Topology | What the app sees as the peer | `TRUSTED_PROXIES` |
|---|---|---|
| Rootless **Podman with pasta** (default since Podman 5), proxy on the **same host** connecting to `127.0.0.1:8000` | The container's **own** IPv4/IPv6 address, not `127.0.0.1` (pasta maps host loopback that way on purpose; CVE-2021-20199). Every other process on the host looks the same. | That address, from the log. Because any local process shares it, use `AUTH_MODE=local`, or in proxy mode **require** `TRUSTED_PROXY_SECRET_FILE`. |
| Rootless Podman with **slirp4netns** (Podman 4.x default) | `10.0.2.100` for **every** client, LAN included | Do not trust anything: use `Network=pasta` (Ubuntu 24.04: install `passt`) or leave the default and do not use proxy mode. |
| Rootless **Docker** without source-IP propagation (the default) | The RootlessKit/bridge gateway (for example `172.17.0.1`) for **every** client, including a proxy on the same host | **No proxy:** leave the loopback default. **An HTTPS proxy on the same host** (Caddy or nginx on the host, `tailscale serve`): that gateway address, from the log. Otherwise the app ignores the proxy's `X-Forwarded-Proto: https`: cookies lose `Secure`, no HSTS, and once a second account exists every sign-in fails with `https_required`. It is safe only while the port is published on `127.0.0.1` (only local processes reach it); in proxy mode also require `TRUSTED_PROXY_SECRET_FILE`. Or use the `compose.caddy.yaml` overlay (container to container). Propagation needs RootlessKit ≥ 3.0 with `"userland-proxy": false`, or `DOCKERD_ROOTLESS_ROOTLESSKIT_NET=pasta` + `..._PORT_DRIVER=implicit`. |
| Proxy in the **same compose network** (`deploy/compose.caddy.yaml`) | The proxy container's address on that network | That one address (the overlay pins Caddy to `172.31.86.10`). |
| **Traefik (or Caddy) as a container** on a shared rootless Podman network, the app joined with `Network=proxy.network` and discovered by container labels, **no `PublishPort`** | The proxy container's address on that network (for example `10.89.0.3`) | Pin the proxy's address in its own Quadlet (`IP=`) and trust that one address. Trusting the network's whole subnet (`10.89.0.0/24`) trusts **every container on that network**: in `AUTH_MODE=local` any of them could forge `X-Forwarded-For` to dodge the sign-in throttle, and `X-Forwarded-Proto` to claim HTTPS; in proxy mode it could claim any identity, so there also **require** `TRUSTED_PROXY_SECRET_FILE`. Label discovery needs the Podman socket mounted into the proxy container, which makes that container root-equivalent for your user's containers (section 7): prefer the proxy's file provider, or a socket proxy that allows only read-only container listing. |
| **Kubernetes** Gateway / ingress controller | The controller pod's IP | The controller's pod range, as narrow as you can. A whole pod CIDR trusts **every pod** in the cluster: only acceptable while `networkpolicy.yaml` is enforced, or with `TRUSTED_PROXY_SECRET_FILE`. |
| **`tailscale serve`** on the same host | As for pasta (same host) | As for pasta. `tailscale serve` cannot add a secret header, so proxy mode needs `TRUSTED_PROXY_SECRET_OPTIONAL=true` and the app logs a warning. |
| No proxy (a trial on a trusted LAN) | The real client | Leave the default. Phones need HTTPS for the camera and offline mode anyway ([`https.md`](https.md)). |

**`AUTH_MODE=proxy`** (Authelia, Authentik, `tailscale serve`) trusts an identity header such as
`Remote-User`. It refuses to start unless `TRUSTED_PROXY_SECRET_FILE` is set: a long random value
that your proxy sends as `X-Proxy-Secret` (Caddy `header_up X-Proxy-Secret {env.KH_PROXY_SECRET}`,
Traefik `headers.customRequestHeaders`, nginx `proxy_set_header`). The app compares it in constant
time and strips it before anything else sees the request. `TRUSTED_PROXIES` containing `0.0.0.0/0`
or `::/0` is refused outright in proxy mode.

**More than one person signs in?** Local accounts are password-only today (a second factor is on
the roadmap). For a household or a server reachable beyond one LAN, prefer `AUTH_MODE=proxy` behind
an SSO provider that enforces a second factor (Authelia, Authentik, Keycloak, Kanidm, Pocket ID): the
app then never sees a password, and MFA, lockout and session policy live in one place.

## 5. Checklists

Check every line before you put real health data in the app.

### Rootless Podman (Quadlet, recommended for one host)

- [ ] `podman info --format '{{.Host.Security.Rootless}}'` prints `true`.
- [ ] `/etc/subuid` and `/etc/subgid` have at least 65 536 IDs for your user.
- [ ] `podman top kidney-health user huser` shows `10001` and a **subordinate** UID, never your own UID.
- [ ] No `UserNS=keep-id` (development only). `UserNS=auto` is fine as an advanced option.
- [ ] `podman inspect kidney-health --format '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}}'` shows `true` and every capability.
- [ ] `PublishPort=127.0.0.1:...`, never `0.0.0.0`.
- [ ] `SECRET_KEY_FILE` comes from `podman secret` (`Secret=` line), not from `/data/secret.key`.
- [ ] `Network=pasta`; `TRUSTED_PROXIES` set from the logged peer address (section 4). With a proxy container on a shared network instead: no `PublishPort` at all, the proxy's address pinned (`IP=`) and trusted alone, never the subnet.
- [ ] `PUBLIC_URL` set to the URL people type; HTTPS in front ([`https.md`](https.md)).
- [ ] SELinux hosts: enforcing, no `SecurityLabelDisable`; bind mounts use `:Z`.
- [ ] `loginctl enable-linger` for the user; `podman-auto-update.timer` enabled if you track `:0.30`.
- [ ] No Podman socket mounted into any container (section 7).

### Rootless Docker

- [ ] `docker info` lists `name=rootless` under Security Options.
- [ ] `docker info` shows cgroup v2 with systemd; otherwise `--memory` and `--pids-limit` are ignored silently.
- [ ] Published on `127.0.0.1` only; `TRUSTED_PROXIES` at the loopback default without a proxy, or the logged gateway address when an HTTPS proxy on the same host connects to it (section 4).
- [ ] Secret files: `0644` inside a `0700` directory (your UID is container root, so `0600` would be unreadable for UID 10001).
- [ ] `--read-only` together with `--tmpfs /tmp` (Docker does not add `/tmp` itself).
- [ ] No AppArmor under rootless Docker: the remaining layers (user namespace, seccomp, no capabilities) carry the load.
- [ ] No Docker socket mounted into any container.

### Kubernetes (Talos)

- [ ] Namespace labels `pod-security.kubernetes.io/enforce: restricted` (and `audit`, `warn`); `kubectl label --dry-run=server --overwrite ns kidney-health pod-security.kubernetes.io/enforce=restricted` prints no warnings.
- [ ] Pod: `automountServiceAccountToken: false`, `enableServiceLinks: false`, `runAsNonRoot`, UID/GID 10001, seccomp `RuntimeDefault`.
- [ ] Container: `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: [ALL]`, `/tmp` as an `emptyDir`.
- [ ] Secret mounted as files (`defaultMode: 0440`), never `envFrom`.
- [ ] `networkpolicy.yaml` applied **and enforced**: Talos' default Flannel ignores NetworkPolicy unless `kubeNetworkPoliciesEnabled: true`. Test it (`docs/deployment.md`).
- [ ] Ingress only from your Gateway namespace; egress only DNS and public 443 (or the Cilium FQDN example).
- [ ] Image pinned by digest in `kustomization.yaml` after `scripts/verify-image.sh`; `imagePullPolicy: IfNotPresent`.
- [ ] `TRUSTED_PROXIES` set in your overlay (the base trusts only loopback) and narrowed to the Gateway's pods where possible (section 4).
- [ ] Optional: `hostUsers: false` (Kubernetes ≥ 1.36, idmap-capable storage, Talos `SysctlConfig`).

## 6. Secrets, the `SECRET_KEY` and backups

* **Every secret is a file.** The app reads `SECRET_KEY_FILE`, `USDA_API_KEY_FILE`,
  `ADMIN_PASSWORD_FILE`, `TRUSTED_PROXY_SECRET_FILE`, `SMTP_PASSWORD_FILE` and the AI keys' `*_FILE` variants. Setting both
  `NAME` and `NAME_FILE` is a start-up error; an empty file means "unset"; trailing newlines are
  stripped.
* **Keys you set on the server are locked.** The UI shows them as "set by server"; nobody can read or
  change them through the API.
* **`SECRET_KEY` encrypts the API keys and the two-step sign-in secrets stored in the database** (Fernet under HKDF-derived
  keys). It does not sign sessions; those are opaque server-side tokens. One key per line, at least 32
  characters; the first line is current.
* **Mount `SECRET_KEY_FILE` from your engine's secret store.** Without it the app generates
  `/data/secret.key` and warns at every start and on Admin → About, because that file sits **on the
  data volume**: every volume-level backup (restic or borg of the volume, a PVC snapshot, `podman
  volume export`) would then contain the database *and* its key.
* **Back up with `python -m app.admin backup`**, which writes a consistent SQLite copy without the
  key (commands per runtime in [`deployment.md`](deployment.md#backups-and-restore)). Then:
  * encrypt the backup (restic, borg or age) and keep it `0600`; it holds everyone's health data,
    password hashes and the audit log;
  * back the `SECRET_KEY` up **separately** (a password manager). Restoring without it loses only
    the stored API keys and the two-step sign-in secrets, never health data or passwords. People with two-step sign-in then use
    a recovery code, or you remove it with `python -m app.admin remove-two-step USERNAME`.
* **Rotate** with `python -m app.admin rotate-secret-key` (auto-generated key) or, with a mounted
  key: add a new first line, restart, `python -m app.admin reencrypt`, remove the old line, restart.
* **File modes on the data folder.** The app creates `DATA_DIR` as `0770` and sets `kidney.db` and its `-wal` and `-shm`
  files to `0600`, whatever the umask, so other users on the same computer cannot read them. `secret.key`,
  backups and exports are `0600`. A folder that already exists and is open to other users loses that access, if
  the app owns it. When the app cannot fix a mode, it logs a warning with the command to run. The images are
  unchanged: `/data` is `10001:0`, mode `0770`.
* The automatic `kidney.db.pre-v3.bak` (taken before the v0.3 accounts migration) holds every v0.2
  meal. It is deleted 30 days after a successful migration; Admin → About shows while it exists.

## 7. Never mount the container engine's socket

Mounting `podman.sock` or `docker.sock` into **any** container (Watchtower-style auto-updaters,
dashboards, "management" tools) hands that container your whole account on the host, and a rootful
socket hands it root. Update kidney-health with Quadlet's `AutoUpdate=registry` plus
`podman-auto-update.timer`, or with pinned digests on Kubernetes.

The optional Ollama overlay (`deploy/compose.ai-ollama.yaml`) follows the same rule: all
capabilities dropped, `no-new-privileges`, pids and memory limits, a digest-pinned image, no
published port, and an `internal` network shared only with kidney-health.

## 8. Optional features that send data out

The app makes **no** outbound request until you turn a feature on. The full list of hosts is in
[`network-allowlist.md`](network-allowlist.md).

| Feature | Off by default? | What leaves the server |
|---|---|---|
| USDA FoodData Central search | Yes (needs a key) | Your search words, with the key in a header (never in a URL or a log). |
| Open Food Facts barcode lookup | Yes (`food.off_enabled=false`; Settings or the setup screen) | The barcode number only. |
| Optional AI (OpenAI, OpenRouter, Nous Portal, a local Ollama or Hermes) | Yes (`AI_ENABLED=false`, then per-person opt-in with a consent text naming the provider) | Only the fields the feature needs, shown to the person before sending. Prefer a local model. AI calls never use tools, and the rules engine checks every suggestion. Each feature is pinned to a local or a cloud provider (default local, so off until a local AI exists); the local provider can only be reached on private addresses ([ai.md](ai.md#which-ai-does-each-feature-use)). |
| Breached-password check | Yes (`PASSWORD_BREACH_CHECK=false`) | The first 5 hex characters of the password's SHA-1 (k-anonymity). |
| Sign-in with a provider (Authentik, Google) | Yes (`OIDC_ENABLED=false`) | The server asks the provider for its configuration and keys, and sends it the one-time code with the client ID and secret. The browser goes to the provider to sign in. Nothing about a person's health data. |
| A person's own list app (Grocy, KitchenOwl, Mealie), and the pantry's Grocy and Tandoor | Yes (`LIST_SYNC_ENABLED=false`) | The person's key in a header, and the names and amounts of the foods they check or the pantry items. Home addresses only through the env-only `LIST_SYNC_ALLOWED_HOSTS`; plain http only to those; no redirects ([list-sync.md](list-sync.md)). |
| The kitchen scale | Yes (`KITCHEN_SCALE_URL` empty) | Nothing about a person: the server reads weights and sends "zero". Home-network addresses only, checked at every connection. The scale itself has no password, so anyone on that network can read it; a separate network for smart devices is best ([kitchen-scale.md](kitchen-scale.md)). |
| Instacart | Yes (`INSTACART_ENABLED=false`, and it needs the server's own key in `INSTACART_API_KEY_FILE`) | The server's key in a header, the title "Shopping list", and the name, amount and grams of each food the person checks, each time they confirm. Private and metadata addresses are always refused; no redirects; the link that comes back must be on Instacart's own domains ([instacart.md](instacart.md)). |
| GitHub issues for feedback | Yes (no `GITHUB_ISSUES_TOKEN` or `GITHUB_ISSUES_REPO`) | The token in a header, and the title and text of one item, which the admin reads first, with the app version. Never the person's name or anything from the log. `api.github.com` only; private addresses refused; no redirects; the link that comes back must be a github.com issue. |
| Password reset by email | Yes (`EMAIL_ENABLED=false`) | To your own mail server (`SMTP_HOST`) only: a confirmation email when a person adds an address, a reset link when they use "Forgot your password?", and an admin's test email. Each holds a user name and a link, no health data. The certificate is checked; plain SMTP only to this machine. The password only as a file (`SMTP_PASSWORD_FILE`). "Forgot your password?" answers the same for every user name ([accounts.md](accounts.md#password-reset-by-email)). |
| Reminders by phone notification | Yes (`REMINDERS_ENABLED=false`, then each person turns on each device) | To the push service of a device a person turned on, at their reminder's time or on Send a test: one message encrypted for that browser (RFC 8291) with generic words ("Time to log lunch."), the server's name and its address, and a VAPID signature. Only `*.push.apple.com`, `fcm.googleapis.com`, `updates.push.services.mozilla.com` and `*.notify.windows.com`, https on 443; private and metadata addresses refused; no redirects. The push key is a file, never logged or returned ([reminders.md](reminders.md)). |
| Recipe pages | Yes (`RECIPE_IMPORT_ENABLED=false`) | A plain request for the one page a person pastes, from the server, with no cookie and nothing about the person. Private and metadata addresses are always refused; up to 3 redirects, each checked again ([recipe-import.md](recipe-import.md)). |

AI base URLs pass an SSRF filter: private, loopback and link-local addresses are reachable only
through the env-only `AI_PRIVATE_HOSTS` allowlist (for example `ollama:11434`), every resolved address
is validated and pinned, and redirects are not followed. The provider an admin marks as the local AI is held to a
stricter scope: its host must be private and every resolved address must be private, so a name that later resolves
publicly is refused. On Kubernetes the egress NetworkPolicy is a second layer.

## 9. Supply chain: what CI guarantees

* **Dependencies**: `requirements.lock` pins every package with SHA-256 hashes; the image installs
  with `--require-hashes --only-binary=:all:`, so no build script from a source package ever runs.
  The handbook is built the same way from `handbook/requirements.lock` in a throw-away stage; only
  the built HTML, CSS and JavaScript reach the image, never the toolchain.
* **Base images**: pinned by digest (`FROM …@sha256:`); Dependabot bumps builder and runtime
  together; a daily check because digests carry security fixes.
* **Actions**: every `uses:` is pinned to a full commit SHA (a test fails otherwise), every workflow
  starts with `permissions: {}`, checkouts do not keep credentials, and there is no
  `pull_request_target`. zizmor audits the workflows on every push, including impostor commits.
  Downloaded tools (actionlint, hadolint, kubeconform, kustomize, ruff) are checked against a pinned SHA-256.
* **Scanning**: Grype fails the build on High or Critical vulnerabilities **with a fix available**,
  on pull requests (amd64) and before any tag moves (amd64 and arm64). A weekly scan of the
  published `:latest` and `:edge` prints the full report and opens an issue on a new fixable High.
* **Tags**: pushes to `main` publish `:edge` and `:sha-<short>` only. `:latest`, `:0.30` and `:0.30.x`
  move only on a `v*` tag, after the scan passed. **Track `:0.30` (or a verified digest), never
  `:latest` or `:edge` on a machine you care about.**
* **Signing and provenance**: buildx records SLSA provenance (`mode=max`) and an SBOM in the image
  index. Once the repository is public, release.yml also signs the index keylessly with cosign and
  adds GitHub-signed provenance and SBOM attestations; `scripts/verify-image.sh` checks all of them.
  While the repository is private these steps are skipped (GitHub does not offer attestations or
  CodeQL to private repositories on Free/Pro plans). Podman cannot enforce GitHub keyless signatures
  at pull time (`policy.json` needs a `subjectEmail`), so verify before you pin.
* **CodeQL** (Python, JavaScript, workflows) runs on pull requests and weekly once the repository is
  public; until then zizmor and actionlint cover the workflows and Grype covers the image.

## 10. Accepted residual risks

* The database encryption key lives next to the data in a single-container design, so encryption
  at rest protects against a leaked database file or `app.admin` backup, not against someone who
  holds both the volume and the key.
* An egress rule of "any public address on port 443" still allows exfiltration to any HTTPS host;
  the Cilium FQDN example closes that on Kubernetes. Rootless Podman has no simple per-container
  egress allowlist.
* NetworkPolicy is a no-op on Talos' default Flannel until you enable it.
* The handbook at `/learn` runs its theme's inline scripts (allowed by hash) without Trusted Types on
  the app's origin. The files are static, read-only and take no input; serve the handbook from its
  own host name if that is still too much ([above](#the-handbook-at-learn-its-own-policy-and-its-own-origin)).
* With sign-in through a provider on, whoever controls a linked provider account (or the provider) can sign in to the linked
  account here, and an admin signed in that way is not asked for the app's two-step code. Make the provider ask for a second
  factor. The way back from the provider (`GET /api/auth/oidc/callback`) is the one `/api` path a cross-site top-level navigation
  may reach; its single-use state and the browser's own cookie refuse a forged one.
* A kernel zero-day that escapes a user namespace is out of scope; the subordinate-UID mapping limits
  what it can reach.
* Auto-update trusts whoever controls the tag you track; signing, tag rulesets and the `:0.30`
  advice reduce, but do not remove, that risk.
