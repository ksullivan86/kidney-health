# Withings and Whoop: Withings and Whoop

Each person can connect their own **Withings** account, their own **Whoop** account, or both. The server then fetches that
person's data every few hours:

* from Withings, **weight, blood pressure and pulse**, added to the Weight and blood pressure screens, marked "from Withings";
* from Whoop, **calories burned, strain, recovery, resting heart rate, heart rate variability (HRV), sleep and workouts**, shown
  on Trends in the **Activity and recovery** card. A person can also choose to add Whoop's calories on active days to their
  calorie target ([below](#the-active-day-calorie-extra)).

Nothing about the person is sent to either company: the server only signs in and reads.

This page is for the person who runs the server and for people who change the code. The contract is in
[`ARCHITECTURE.md`](../ARCHITECTURE.md) ("Withings and Whoop") and the design note, with what we checked in Withings' own
documents, is [`dev/research/27-connected-devices.md`](dev/research/27-connected-devices.md). Whoop and the active-day extra
are in [`dev/research/28-whoop-activity.md`](dev/research/28-whoop-activity.md). The person's side is **Settings → Withings and
Whoop**; the handbook's Weight and blood pressure page and its Targets page explain it in plain words.

## What a person sees

* **Settings → Withings and Whoop → Connect Withings.** A short box says what is fetched and that nothing is sent. **Continue to
  Withings** opens Withings' own sign-in page; the person signs in there and says yes. Withings sends them back to the app,
  which says "Withings is connected" and fetches the last year of readings at once.
* After that the server fetches new readings every 4 hours (`DEVICES_SYNC_HOURS`). **Sync now** fetches at once, at most once
  every 10 minutes (Withings asks apps not to ask more often).
* Readings show "from Withings" in the tables. They count like any other reading: the 7-day blood pressure average, the
  weight-gain alarm, Trends, the visit summary, the export and the Care team's "weight and blood pressure" area.
* **The server never changes a reading the person typed.** A Withings reading at the same minute with the same numbers as one
  already in the log is not added twice. A reading the person deletes does not come back at the next sync. A reading the
  person edits becomes theirs.
* Only readings Withings knows are this person's are fetched. Withings marks a weighing it is not sure about (a guest on the
  scale) as "ambiguous"; those are left out until the person assigns them in the Withings app.
* **Disconnect** stops the fetching and deletes the server's sign-in. Readings already fetched stay, unless the person checks
  "Also delete the readings that came from Withings" (edited readings stay either way). The server also asks Withings to end
  its access; the person can check it in the Withings app under their account's connected apps.
* If Withings stops accepting the sign-in (the person removed the app at Withings, or a year passed without a sync), the section
  says "Withings needs you to connect again" and shows **Connect again**.
* Deleting the account deletes the connection here at once. Withings may still list the app until the person removes it in their
  Withings account (the server does not ask Withings for that, only Disconnect does).
* Settings → Account → Activity lists connect, disconnect, and a sync that stopped working.
* **Test accounts cannot connect a device**: they are shared by testers. The demo shows a sample Withings connection with
  sample readings, and never contacts Withings.

Disconnect also cancels a pending sign-in or reconnect: its late reply cannot restore the connection. A newer completed
sign-in keeps its connection when an older reply arrives. If the server switch or your sign-in ends while the company is
answering, that pending connection is canceled too.

Disconnect also stops a sync that is still waiting for the company: its late reply cannot add readings back. Connecting
again cancels the previous connection's sync, so its readings and errors cannot change the new connection. Turning devices
off or disabling an account has the same effect. Each fetched batch is saved together, including its activity and import
record; a failed save leaves the whole batch unsaved.

## What a person sees with Whoop

* **Settings → Withings and Whoop → Connect Whoop**: the same "before you connect" box, then Whoop's own sign-in page. Back in
  the app, the server fetches the last 90 days at once. **Older data follows in the background**, back to the first day Whoop has.
  Settings shows how far back it is. The same happens for people who were already connected.
* Trends shows an **Activity and recovery** card once there is data: the average calories burned, strain, recovery, resting
  heart rate, HRV and sleep for the period, a chart of calories burned with a table of every day under it, and the workouts.
  Today's figure grows during the day: the server fetches it again at each round.
* A Whoop day runs from falling asleep to the next sleep. The app gives it to the date 12 hours after it starts, so a night that
  starts on Monday evening is Tuesday's day.
* HRV, recovery, sleep and strain are **shown, never acted on**: no warning, suggestion or target comes from them.
* The Care team area **"activity and recovery"** lets a Viewer or Care helper see the card.
* **Disconnect** works as for Withings; "Also delete the days and workouts that came from Whoop" removes them.

## The active-day calorie extra

Off unless the person turns it on: Profile → Daily targets → **Raise my targets on active days**. It works with or without Whoop.

* **With Whoop** it happens by itself. On a day Whoop counts more calories burned than the person's **usual quiet day**, the difference
  is added to that day's calorie target. All of it counts unless the person picks a smaller share (for example 50 %) or a daily
  ceiling.
* **Without Whoop**, or when Whoop missed something, tap **I was more active today** on Today. That adds about 10 %. **A lot more**
  adds about 20 %. **Take it back** undoes it. The steps come from the NASEM 2023 activity levels: one level up is about 10 % more
  energy, two levels about 20 %.
* The two are never added together: the larger one counts.
* **Carbohydrate, protein, fat, saturated fat, sugars and fiber rise in the same proportion as calories.** Protein rises by half at
  most, however long the day was.
* **Sodium, potassium, phosphorus, calcium, fluid and carbohydrate per meal stay the same.** Those targets are not a share of energy.
  With kidney disease protein stays the same too: that limit protects the kidneys whatever the day was like.
* The **usual quiet day** is the lower quarter of the person's own finished Whoop days in the 28 days before (Whoop compared
  with Whoop, so a strap that always reads high or low does not add calories every day). It needs 14 such days; until then
  Whoop raises nothing.
* Today lists what rose, from which number to which, and "Why these numbers" explains it. For people with diabetes one line says:
  "Higher targets on active days change your carbs; your care team can help you plan insulin for exercise." The app gives no insulin
  advice and never warns against treating a low.
* "What fits now" and the other meal ideas for that day use the raised targets. So does that day on Plan. Trends' averages compare with the usual ones; a day counts as over against its own.
* **Tracker calories can be off by a lot, in either direction.** Two reviews of many studies found wrist trackers' energy
  figures often wrong by more than a third (O'Driscoll 2020, Germini 2022). We found no published check of Whoop's calories.
  The share and the ceiling are there for that.

## Set it up (server owner)

### Withings

You need a **free Withings developer app**, an `https` address for the server (`PUBLIC_URL`) and about ten minutes.

#### 1. Register the Withings app

1. Go to the Withings developer dashboard, <https://developer.withings.com/dashboard/>, and make a free Withings account or
   sign in with yours.
2. **Create an application**. Choose **Public API integration** (no contract is needed). Accept the terms.
3. Fill in the form:
   * **Application name**: your server's name, for example "Our family food log". People see it when they say yes.
   * **Description**: for example "Adds my weight and blood pressure to my own food log on our home server".
   * **Callback URL** (also called redirect URI): exactly
     `<PUBLIC_URL>/api/devices/withings/callback`, for example `https://food.example.org/api/devices/withings/callback`.
     Copy it from Server administration → About this server once Withings is on (it is shown there).
     * It must be `https` and a real name: Withings refuses `localhost` and bare IP addresses.
     * Withings never visits this address itself; only the person's browser is sent there. So a server that is only reachable
       at home (a name your home network resolves) works, as long as the phone or computer that connects is at home too.
4. Save. The dashboard shows a **Client ID** and a **Client Secret**.

#### 2. Give the server the app

The client ID is a plain setting. The client secret is **only a file**: `WITHINGS_CLIENT_SECRET` stops the server at start-up.

| Variable | What |
|---|---|
| `DEVICES_ENABLED` | `true` turns Withings and Whoop on. Also in Server administration → Server settings → Withings and Whoop. Off by default. |
| `DEVICES_SYNC_HOURS` | How often the server fetches, 1 to 24 hours. Default 4. Also in Server settings. |
| `WITHINGS_ENABLED` | `true` turns Withings on. Needs the two below and `PUBLIC_URL`. |
| `WITHINGS_CLIENT_ID` | The Client ID from the dashboard. |
| `WITHINGS_CLIENT_SECRET_FILE` | A file holding the Client Secret. |

**Compose** (`deploy/compose.yaml`): put the secret in `deploy/secrets/withings_client_secret`, then in `deploy/.env`:

```
DEVICES_ENABLED=true
WITHINGS_ENABLED=true
WITHINGS_CLIENT_ID=your-client-id
```

and uncomment `WITHINGS_CLIENT_SECRET_FILE`, `- withings_client_secret` and the `withings_client_secret:` secret in
`compose.yaml`.

**Podman Quadlet** (`deploy/quadlet/kidney-health.container`):

```
printf '%s' 'the-client-secret' | podman secret create kidney-withings-secret -
```

then uncomment the Withings and Whoop lines:

```
Environment=DEVICES_ENABLED=true
Environment=WITHINGS_ENABLED=true
Environment=WITHINGS_CLIENT_ID=your-client-id
Secret=kidney-withings-secret,type=mount,target=withings_client_secret,uid=10001,gid=10001,mode=0400
Environment=WITHINGS_CLIENT_SECRET_FILE=/run/secrets/withings_client_secret
```

**Kubernetes**: add `withings_client_secret` to the Secret and uncomment the four variables in `deploy/k8s/deployment.yaml`.

Restart. Server administration → About this server shows "Withings: client …, secret set, return address …" and how many people
are connected. The secret itself is never shown anywhere.

#### 3. Let it out

The server needs HTTPS to **`wbsapi.withings.net`** ([network-allowlist.md](network-allowlist.md)). The person's browser visits
`account.withings.com` to say yes. Nothing else.

### Whoop

You need a **Whoop developer app**, a Whoop membership to sign in to the dashboard, an `https` address for the server
(`PUBLIC_URL`) and about ten minutes.

#### 1. Register the Whoop app

1. Go to the Whoop developer dashboard, <https://developer-dashboard.whoop.com>, and sign in with your Whoop account.
2. **Create a new app.** Fill in:
   * **Name**: your server's name, for example "Our family food log". People see it when they say yes.
   * **Contact email** and **Privacy policy URL**: yours. A link to your copy of [privacy.md](privacy.md) is fine.
   * **Scopes**: check `read:cycles`, `read:recovery`, `read:sleep`, `read:workout` and `offline`. The app does not use
     `read:profile` or `read:body_measurement`.
   * **Redirect URL**: exactly `<PUBLIC_URL>/api/devices/whoop/callback`, for example
     `https://food.example.org/api/devices/whoop/callback`. Server administration → About this server shows it once Whoop is on.
     Whoop never visits it itself; only the person's browser is sent there.
3. Save. The dashboard shows a **Client ID** and a **Client Secret**.
4. A new app is on Whoop's **Sandbox tier: up to 10 Whoop members** can connect, with no approval and no fee mentioned. That is
   enough for a family. For more, Whoop must approve the app (a privacy policy, a test with one member, its brand rules), and
   people report waiting weeks for an answer.

Whoop allows 100 requests a minute and 10,000 a day per app. One sync is 4 to 8 requests, so a home server is far below that.

#### 2. Give the server the app

| Variable | What |
|---|---|
| `WHOOP_ENABLED` | `true` turns Whoop on. Needs the two below, `PUBLIC_URL` and `DEVICES_ENABLED`. |
| `WHOOP_CLIENT_ID` | The Client ID from the dashboard. |
| `WHOOP_CLIENT_SECRET_FILE` | A file holding the Client Secret. `WHOOP_CLIENT_SECRET` stops the server at start-up. |

**Compose**: put the secret in `deploy/secrets/whoop_client_secret`, set `WHOOP_ENABLED=true` and `WHOOP_CLIENT_ID` in
`deploy/.env`, and uncomment `WHOOP_CLIENT_SECRET_FILE`, `- whoop_client_secret` and the `whoop_client_secret:` secret in
`compose.yaml`.

**Podman Quadlet**:

```
printf '%s' 'the-client-secret' | podman secret create kidney-whoop-secret -
```

then uncomment:

```
Environment=WHOOP_ENABLED=true
Environment=WHOOP_CLIENT_ID=your-client-id
Secret=kidney-whoop-secret,type=mount,target=whoop_client_secret,uid=10001,gid=10001,mode=0400
Environment=WHOOP_CLIENT_SECRET_FILE=/run/secrets/whoop_client_secret
```

**Kubernetes**: add `whoop_client_secret` to the Secret and uncomment the three `WHOOP_` variables in
`deploy/k8s/deployment.yaml`.

Restart. Server administration → About this server shows "Whoop: client …, secret set, return address …".

#### 3. Let it out

The server needs HTTPS to **`api.prod.whoop.com`** ([network-allowlist.md](network-allowlist.md)); the person's browser visits
the same host to say yes.

## How it works (Withings)

* **Sign-in.** OAuth 2 with Withings' authorization code. The server asks only for `user.metrics` (measurements). The state in
  the address is 32 random bytes, kept in the server's memory for 10 minutes, used once, and tied to the person and to the
  browser session that started it: a way back from another person or another device is refused before the code is used.
  Withings does not document PKCE, so it is not used; the client secret protects the code exchange.
* **Tokens** are encrypted with the server's secret key (the same way as stored API keys) and bound to the person, so a copied
  row does not open for someone else. `python -m app.admin rotate-secret-key` re-encrypts them. They are never logged and
  never returned by any API. Withings' access token lasts 3 hours and its refresh token a year; each refresh gives a new pair,
  which the server keeps at once.
* **Fetching** asks Withings for weight (type 1), blood pressure (9 and 10), pulse (11), body fat (6), muscle (76), water (77) and
  bone (88), real measures only, changed since
  the last fetch. Values are decoded exactly (`value × 10^unit`), times are put on the person's clock in the time zone Withings
  gives, and the morning and evening labels follow the same rule as a phone shortcut. Values outside the app's plausibility
  ranges are skipped.
* **The import ledger** remembers every Withings measure the server has looked at, so nothing is fetched into the log twice.
* **Errors.** "Too many requests" pauses that person's fetching for an hour. A refused sign-in, even after a refresh, deletes
  the tokens and asks the person to connect again. Other errors are kept and tried again at the next round.
* **Polling, no webhooks.** Withings can call a server back when there is new data, but only at a public address it can reach.
  Most home servers have none, so the server asks instead.
* **One process.** The background fetch runs inside the app every 10 minutes and syncs whoever is due, one after another. It
  never syncs a disabled account or a test account.

## Everything the company kept

The first fetch brings recent data. After that, each round of the background fetch also asks for one more stretch of older data, until
there is nothing older (design note 66).

* **Whoop**: 100 days at a time, newest first. **Withings**: a year at a time.
* At most three such steps per company every 10 minutes. That is at most about 60 requests, under Whoop's limit of 100 a minute and
  10,000 a day. Several years of Whoop take about an hour.
* The place is kept in `device_connections.history_before`, so a restart carries on where it was. `history_done` ends it.
* A failed step is tried again after 6 hours. It never marks the connection as broken: only the normal sync does that.
* A reading the person deleted stays deleted, because older data passes through the same ledger.

**What else is fetched since then.** No one has to connect again.

* Whoop: sleep stages, sleep needed, efficiency and consistency, breathing rate, blood oxygen, skin temperature, average heart rate,
  and each workout's heart rate, distance and minutes in each zone.
* Withings: body fat, muscle, water and bone, from scales that measure them.

**Not fetched:** steps and sleep from Withings. They need another permission (`user.activity`), so everyone connected would have to
connect again.

A phone that connects with its own developer app, without a server, still fetches 90 days of Whoop and a year of Withings.

## How it works (Whoop)

* **Sign-in.** OAuth 2 with Whoop's authorization code, the same state rules as Withings. Scopes: `offline read:cycles
  read:recovery read:sleep read:workout`. The token answer has no id for the person, so the server takes Whoop's member number
  from the first cycle it reads; one Whoop account can be connected to one person here.
* **Tokens.** Whoop's access token lasts about an hour. **Each refresh ends the old refresh token at once**, so the server keeps
  the new pair before anything else. A refused refresh asks the person to connect again.
* **Fetching** reads the four v2 lists (cycles, recoveries, sleeps, workouts), 25 records a page, from 3 days before the last
  fetch (the first time, 90 days). Only scored records count; naps are left out of sleep. Energy is in kilojoules: kcal = kJ ÷
  4.184. Values outside plausible ranges are left empty.
* **The day the person is in** has no end yet; each fetch **replaces** that day's numbers. Whoop's days and workouts are Whoop's
  own rows: a person cannot type or edit them.
* **Polling, no webhooks.** Whoop has none for cycles, and a home server may not be reachable.
* **Disconnect** deletes the tokens here and asks Whoop to end the access (`DELETE /v2/user/access`).

## The iPhone app

The owner asked on 2026-11-26 for Withings and Whoop to be set up from the phone. The iPhone app shows **Settings → Withings and
Whoop** too, and uses each company one of two ways. The server's way comes first.

**Through your server.** When the phone is paired with a token "For the iPhone app, both ways" and this server has the company set
up, the phone reads `GET /api/devices` and runs Sync now and Disconnect through the token gateway
([`push.md`](push.md#the-iphone-app-both-ways)). Connect opens this server's own page at `/#/devices/open/<provider>` in Safari's
sheet inside the app. The person signs in to the server there and connects as in the web app, so the sign-in still finishes in the
browser session that started it. Readings then reach the phone through the change feed. Whoop days reach it through
`GET /api/activity`, kept on the phone for when the server cannot be reached.

**On the phone, with no server.** The person registers their own free developer app and types its client ID and secret into the
app's Keys and services screen. They stay in the iPhone's Keychain, on that phone only, and never reach the page. The app signs in
with Apple's sign-in sheet, fetches the company's raw answers, and the page reads them with this server's rules
(`js/engine/device_map.js`, the twin of `withings.py` and `whoop.py`, pinned by `tests/data/device_map_vectors.json`). It adds rows
with the same rules as `store.py`: a ledger so a deleted reading never comes back, the same reading at the same minute from any
source (Apple Health too) is already there, and a full day is skipped. While this server has the company connected, the phone's
own connection waits.

Disconnect also stops a phone fetch that is still waiting for the company. Its late reply cannot add readings, days or
workouts back, including after **Also delete**. A reply for an older connection is ignored after connecting again.

Callback address. Withings accepts only an https address it can match, and says no to localhost and IP addresses. Its documents say
nothing about custom app schemes, so the app does not rely on one. Both companies send the person back to a small static page on
the handbook's GitHub Pages site, `https://ksullivan86.github.io/kidney-health/oauth/` (`handbook/oauth/`). Its script, a separate
file, hands `code`, `state` and `error` to the app's own scheme and keeps nothing. The app checks `state` before it uses a code, and
a code is useless without the secret, which stays on the phone.

What the person registers in each developer portal:

* **Withings** (developer.withings.com): a public API integration with the callback URL
  `https://ksullivan86.github.io/kidney-health/oauth/`. The app asks for `user.metrics` only.
* **Whoop** (developer.whoop.com): an app with the redirect URL `https://ksullivan86.github.io/kidney-health/oauth/` and the scopes
  `offline`, `read:cycles`, `read:recovery`, `read:sleep` and `read:workout`.

For this to work, the handbook's Pages site must be published (`HANDBOOK_PAGES`, see `.github/workflows/handbook-pages.yml`). A
fork that publishes elsewhere changes `DeviceLinks.relayURL` in `ios/KidneyHealthCore`.

Whoop's guide says a client secret belongs on a server, never in a mobile app. That is about an app handed out to many people.
Here each person uses their own developer app and secret on their own phone, so the secret only reaches the account it can
already read.

## Privacy

Withings learns that this app (by the name you gave it) reads the person's measurements, and sees the server's address. The
server sends Withings nothing but the sign-in and the request for measurements. Whoop learns the same about the person's Whoop
data. The readings, days and workouts are health data like any other in the log: they stay on the server, go out only in the
person's own export (Whoop's days and workouts are not imported back from a file: connecting Whoop again fetches them), and are
never sent to an AI provider.

## Removing it

Set `WITHINGS_ENABLED=false` or `WHOOP_ENABLED=false` (or `DEVICES_ENABLED=false`) and restart. Fetching stops; connections and readings stay, and work
again when you turn it back on. To end everyone's connections, ask each person to press Disconnect, or delete the app in the
company's developer dashboard (every token stops working).
