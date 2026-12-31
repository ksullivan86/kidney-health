# Accounts, sign-in and keys (operator guide)

Version 0.3 turns Kidney Health into a small multi-user app: each person signs in and sees only
their own log, foods, saved meals, profile, settings and keys. This page is for whoever runs the
server. The design and its reasoning are in
[`dev/research/07-accounts-settings-secrets.md`](dev/research/07-accounts-settings-secrets.md); the
API is in `ARCHITECTURE.md` ("M1 API").

## Choose how people sign in (`AUTH_MODE`)

| Mode | Use it when | What happens |
|---|---|---|
| `local` (default) | Most homes and small groups | Username and password, a session cookie, invites from the admin |
| `proxy` | You already run Authelia, authentik or `tailscale serve` and want its sign-in (and MFA) | The proxy tells the app who is signed in through a header; the app has no passwords |
| `local` with `OIDC_ENABLED=true` | You want "Sign in with Authentik" or "Sign in with Google" next to passwords | A button on the sign-in page; see [Sign in with Authentik, Google or another provider](#sign-in-with-authentik-google-or-another-provider) |
| `none` | One person on a trusted network who wants the v0.2 behavior | No sign-in at all; everything belongs to user 1; the app shows a red banner |

`none` means anyone who can open the page can read and change all data. Do not expose it beyond
your own network. In `none` mode there is no personal account to delete (Settings hides it and the
API answers `409`): every request is user 1, and the server would be unusable without it. If user 1
is missing anyway (deleted in `local` mode before switching), the next start creates it again,
empty, and `python -m app.admin check` warns about it.

## First start

On the first start of v0.3 the server upgrades the database (existing data stays, owned by the
first account) and needs a first admin. Pick one way:

1. **The setup code (default).** The server prints one line at WARNING level:

   ```
   FIRST-RUN SETUP: open https://food.home.example.net/#/setup and enter the code 7KQ2-M9XD-PL4R-T6WN (valid 60 min; ...)
   ```

   The address comes from `PUBLIC_URL`. Without it the line says "open this server's address followed
   by /#/setup (for example http://localhost:8000/#/setup)", since the server cannot know its own
   address or scheme. Find it with `podman logs kidney-health 2>&1 | grep FIRST-RUN` (or `docker logs`, `kubectl logs`).
   Open the page, enter the code, choose a username and a password. A new code is printed at every
   start while setup is pending, or run `python -m app.admin setup-code`.
2. **From a secret file (GitOps, Kubernetes).** Set `ADMIN_USERNAME` and `ADMIN_PASSWORD_FILE`
   (pointing at a mounted secret). The password must meet the policy below or the server will not
   start. Once an admin exists the variables are ignored (a warning says so); remove them.
3. **From the command line.** `printf '%s\n' "$PASSWORD" | python -m app.admin create-admin mum`
   inside the container.

Upgrading from v0.2 with `APP_PASSWORD` set: the old password becomes the password of the admin
`ADMIN_USERNAME` (or `admin` if you did not set one), once. HTTP Basic sign-in is gone. If the old
password is shorter than 15 characters, the app asks for a new one at the first sign-in. Remove
`APP_PASSWORD` afterward.

The first start on an existing database also writes `kidney.db.pre-v3.bak` next to it (mode 0600).
That is your way back to v0.2: **restore it rather than running v0.2 against the upgraded file**,
which would mix everybody's entries together once a second person has joined. The copy is deleted
automatically 30 days after the upgrade, because it holds every meal logged before; delete it
earlier with `python -m app.admin purge-pre-v3-backup`.

## Passwords

At least 15 characters (`PASSWORD_MIN_LENGTH`, 8–64; NIST SP 800-63B-4 asks for 15 when a password
is the only factor), at most 128. No rules about digits or symbols and no expiry: a short sentence
or three or four unrelated words works well. The server refuses the 10,000 most common passwords,
the person's own name or username, the app's name, one repeated character and straight runs of keys
(`123456789012345`, `qwertyuiopasdfg`). Password managers and paste work. With
`PASSWORD_BREACH_CHECK=true` the server also asks Have I Been Pwned (only the first five characters
of a SHA-1 hash leave the server; add `api.pwnedpasswords.com` to your egress allowlist).

Passwords are stored as Argon2id hashes. Sign-in delays grow after five wrong passwords for one name
(30 s, doubling to 15 minutes); the device someone signed in from before is exempt. After 100 wrong
passwords in a row the account is locked; an admin unlocks it with a reset link.

One address (an IPv6 client counts per /64) is blocked for 10 minutes after
`LOGIN_IP_MAX_FAILURES` refused sign-ins (20 by default; a wrong password, a "wait" answer for a
name in its delay and "HTTPS required" all count) and may try at most 30 sign-ins a minute, so one
client cannot use up the server-wide budget of 60 sign-ins a minute and lock everyone else out. The
per-address limits do not apply to your proxy's own address (`TRUSTED_PROXIES`). Sign-ins that wait
for that budget or for a hashing slot wait without holding a server thread, so the rest of the app
stays responsive during a flood.

## Two-step sign-in

Anyone with a password can add a second step: a 6-digit code from an authenticator app on their phone (Aegis, 2FAS, Google
Authenticator, Microsoft Authenticator, 1Password, Bitwarden and others). It is off until a person turns it on, and nobody is made
to use it. The codes come from the phone's clock, so they need no network, no texts and no other company.

* Sign-in asks for the code after the right password. A wrong code counts like a wrong password, with the same delays and the same
  lock after 100.
* Turning it on gives the person **ten recovery codes**. Each one works once instead of a code, for a lost or broken phone.
* A reset link sets a new password but does not sign the person in. They sign in with the new password and a code.
* Phone shortcut and assistant tokens keep working. Each is its own credential and can only do one thing.
* No phone and no recovery codes: **Server administration → People → Remove two-step sign-in**, or
  `python -m app.admin remove-two-step USERNAME` (this works for the only admin too). The person then signs in with the password
  alone and can turn it on again.
* **Admins must use it** is a switch in **Server administration → Server settings → Sign-in and registration**, or
  `AUTH_REQUIRE_TWO_STEP_ADMINS=true`. While it is on, an admin without two-step sign-in can still use the app, but Server
  administration shows only a note that sends them to turn it on. You can switch it on there only after turning on your own.
  The command line is not affected.
* The secret each phone holds is stored encrypted with `SECRET_KEY`. If you lose that key, the codes stop working, but recovery
  codes still do, and you can remove two-step sign-in as above.

How it works, and why: [design note 17](dev/research/17-two-step-sign-in.md).

## Passkeys

Anyone with a password can also add **passkeys** in **Settings → Account → Passkeys**, up to 10. A passkey lets a person sign in with
the fingerprint, face or PIN of their phone or computer, with no password and no code: the sign-in page shows **Sign in with a
passkey**. The private key stays on the device, and the browser offers it only to this server's address, so it cannot be guessed,
phished or reused from a leak.

* Passkeys are an extra way in. The password keeps working, with the two-step code if that is on.
* Browsers that support it also list the person's passkeys when they tap the username field, so picking one there signs in too.
* A passkey sign-in is not asked for the two-step code: the device has already checked a fingerprint, face or PIN.
* Passkeys need the server's name, not an IP address, and HTTPS (or `localhost`). Set `PUBLIC_URL` to the address people open; a
  passkey works only there. Opened by an IP address, Settings says why it cannot add one.
* A failed passkey sign-in counts against the address like a wrong password. A passkey whose counter goes backwards, a sign of a
  copied key, is refused and shown in the person's activity.
* **A reset link removes every passkey on the account** (since 0.22.2) **and every link to a sign-in provider** (since 0.26.2).
  If someone else got in and added a passkey or linked their own provider account, the reset ends it. The person adds their own
  again after signing in. With `OIDC_ONLY` the provider links stay: the new password cannot sign in there.
* Lost or stolen device: the person removes that passkey in Settings, or you remove all of theirs in **Server administration →
  People → Remove passkeys**, or with `python -m app.admin remove-passkeys USERNAME`.
* When an action asks for the password again (adding a passkey, changing a key, exporting), **Use a passkey instead** answers
  it with the fingerprint, face or PIN. Only the person's own passkey counts, and failures count like wrong passwords.
* The server stores public keys only. Nothing about them is secret, and they are not in the data export.

How it works, and why: [design note 18](dev/research/18-passkeys.md).

## Sign in with Authentik, Google or another provider

With `AUTH_MODE=local` you can add a button to the sign-in page that signs people in with an account they already have: your own
Authentik (or Authelia, Keycloak, Kanidm, Pocket ID), or Google. The standard is OpenID Connect. It is **off** until you set it up,
and no company is involved unless you choose one: a home Authentik involves nobody else.

How it works for people:

* **Sign in with Authentik** (your words) on the sign-in page. They sign in there, and the browser comes back signed in here. The
  app's own two-step code is not asked: the provider did its own checks.
* Someone with a password links their provider account in **Settings → Account → Linked sign-in → Link**. After that either way
  works. The password and passkeys keep working.
* An invite link offers **Create the account with Authentik**, with no username or password to choose.
* With **Make an account for someone new** on, the first sign-in of someone the server does not know makes an account. Off by
  default: then only linked accounts and invite links get in, and anyone else is told "There is no account here for that sign-in".

Set it up:

1. At the provider, make a client (below). Give it this exact return address, with your `PUBLIC_URL`:
   `https://kidney.example.org/api/auth/oidc/callback`.
2. Put the client secret in a file (`deploy/secrets/oidc_client_secret`, a Podman secret or a Kubernetes Secret) and set
   `OIDC_CLIENT_SECRET_FILE` to it. The secret is never an environment variable: `OIDC_CLIENT_SECRET` stops the start.
3. Set `OIDC_ENABLED=true`, `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `PUBLIC_URL`, and restart. **Server administration → About this
   server** shows "Single sign-on: On", the return address, and whether the server reached the provider. The secret is never
   shown.
4. Choose who may get in under **Server administration → Server settings → Single sign-on**: the button's words, new accounts,
   linking by email, allowed email domains, and admin groups. Each has a variable too (`deployment.md`).
5. Sign in with your password, link your own provider account in Settings, sign out, and try the button.

**Authentik.** Applications → Create with provider → OAuth2/OpenID Provider. Client type: Confidential. Redirect URI (strict):
`https://kidney.example.org/api/auth/oidc/callback`. Signing key: any certificate (RS256) or an EC key (ES256); not "no key"
(that would be HS256, which this app refuses). Scopes: `openid`, `email`, `profile`. Copy the client ID, the client secret and the
**OpenID Configuration Issuer** from the provider's page, for example `https://auth.example.org/application/o/kidney-health/`
with the slash at the end. A home Authentik on a LAN or VPN address also needs `OIDC_ALLOW_PRIVATE_ISSUER=true`. To make members of
a group admins here, set **Provider groups that make someone an admin** to the group's name (Authentik's own is `authentik Admins`).

**Google.** In the Google Cloud console: APIs & Services → OAuth consent screen (External for personal Google accounts, Internal for
a Workspace domain), with only the `openid`, email and profile scopes, so no review by Google is needed. Then Credentials → Create
credentials → OAuth client ID → Web application, with the authorized redirect URI
`https://kidney.example.org/api/auth/oidc/callback`. Set `OIDC_ISSUER=https://accounts.google.com`. While the consent screen is in
Testing, only the test users you list there can sign in. **Anyone in the world has a Google account**, so keep **Make an account for
someone new** off, or set **Only let in email addresses from these domains** (Google's `hd` claim must
match as well, so only Workspace accounts of a listed domain get in, not a personal Google account that uses a work address). Google needs a host name in the redirect URI, not an IP address.

Good to know:

* **Two-step for admins.** "Admins must use two-step sign-in" applies to password sign-ins. An admin who signs in through the
  provider is not asked for the app's code, so make the provider ask for a second factor: an MFA stage in the Authentik flow, or
  2-Step Verification on the Google account.
* **Linking by email** gives someone the account you made for them. It is off by default. To turn it on, check **Give someone the
  account you made for their email address** in **Server administration → Server settings → Single sign-on**, or set
  `OIDC_LINK_BY_EMAIL=true` and restart. Then make the account in **Server administration → People** with their email address as
  the username, and do not send the setup link. At their first sign-in through the provider, if the provider says the email is
  verified and it matches exactly, in plain letters, they get that account. It never links an account someone registered
  themselves, one with a password, passkey or link, an admin account, or an unverified email. Their provider groups count from
  their next sign-in. With several providers, it works through any of them.
* **Too many sign-ins started.** At most 10 sign-ins can wait at the provider for one address, and 10,000 in all, shared out
  evenly between the providers; beyond that the page says "Too many sign-ins started. Try again soon."
* **Admin groups.** When set, the role follows the provider's `groups` claim at each sign-in. The last admin is never demoted.
* **Lost provider account.** The person removes the link in Settings (not their last way in), or you remove it in **Server
  administration → People → Remove linked sign-in** and send a reset link if they have no password.
* **No password.** Someone who signed up through the provider has no password here. When an action asks for the password again,
  **Confirm with Authentik** answers it. They can add a passkey, or you can send a reset link to set a password.
* Signing out of the app does not sign out at the provider.
* Requiring a password change also cancels a pending **Link** or **Confirm with** return. Change the password first, then
  start the action again.
* The activity log records sign-ins through the provider and every link and unlink. Tokens are never stored or logged, and the
  server's access log shows the one-time code and state as `[redacted]`.

### Authentik and Google together

You can offer up to four providers at once, each with its own button. Name them in `OIDC_PROVIDERS` and give each its own
variables, with the name in capitals after `OIDC_`:

```
OIDC_ENABLED=true
PUBLIC_URL=https://kidney.example.org
OIDC_PROVIDERS=authentik,google
OIDC_AUTHENTIK_ISSUER=https://auth.example.org/application/o/kidney-health/
OIDC_AUTHENTIK_CLIENT_ID=...
OIDC_AUTHENTIK_CLIENT_SECRET_FILE=/run/secrets/oidc_authentik_secret
OIDC_AUTHENTIK_ALLOW_PRIVATE_ISSUER=true
OIDC_AUTHENTIK_ADMIN_GROUPS=authentik Admins
OIDC_GOOGLE_ISSUER=https://accounts.google.com
OIDC_GOOGLE_CLIENT_ID=....apps.googleusercontent.com
OIDC_GOOGLE_CLIENT_SECRET_FILE=/run/secrets/oidc_google_secret
OIDC_GOOGLE_ALLOWED_DOMAINS=example.org
```

* **Each provider has its own return address**: `https://kidney.example.org/api/auth/oidc/callback/authentik` and
  `…/callback/google`. Give each provider its own. The address without a name, `…/api/auth/oidc/callback`, belongs to the
  provider set with the plain `OIDC_ISSUER` variables.
* **What each provider can have**: `_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET_FILE`, `_SCOPES` and `_ALLOW_PRIVATE_ISSUER` (the
  connection), and `_BUTTON_LABEL`, `_ALLOWED_DOMAINS`, `_ADMIN_GROUPS` and `_ALLOW_SIGNUP` (who gets in). A provider without
  one of the last four uses the server-wide setting from **Server settings → Single sign-on**. The button reads "Sign in with"
  and the name, for example "Sign in with Google", unless you set `_BUTTON_LABEL`.
* **Linking by email** is one switch for all providers.
* **A provider set up before** with `OIDC_ISSUER` keeps working unchanged: it is the first button, and the names in
  `OIDC_PROVIDERS` come after it. Links people already made stay.
* People link each provider separately in **Settings → Account → Linked sign-in**, and can remove one as long as another way in
  is left (a password, a passkey or another link).
* **About this server** lists each provider with its return address and whether the server reached it.
* Two providers cannot share an issuer. A sign-in started with one provider can only finish at that provider's return address.

### Only sign in with the provider (`OIDC_ONLY`)

Set `OIDC_ONLY=true` to turn passwords off. The sign-in page then shows only the provider buttons, invite links only offer
**Create the account with …**, and the server refuses a typed password. It is off by default.

* **Passkeys keep working.** They cannot be phished, and people add them in Settings after signing in.
* **Test accounts keep their password.** `tester` and `tester-helper` have no provider and are never admins, so the sign-in page
  shows **Sign in to a test account with its password** while they are turned on. Nobody else can use that form.
* **A setup or reset link still works once.** It sets a password and signs the person in, but that password cannot be used to
  sign in again while `OIDC_ONLY` is on.
* **First link your own admin account** in Settings, then turn it on. **About this server** warns you while no admin has a link.
* The server will not start with `OIDC_ONLY=true` and no provider set up. The log says why.

**If the provider is down, nobody can sign in with a password.** To get back in:

1. Set `OIDC_ONLY=false` (or remove it) and restart the server.
2. Sign in with your password. If your account has none, make a link from the command line first, open it and choose one:
   `podman exec -it kidney-health python -m app.admin reset-password YOUR_USERNAME` (with Docker: `docker compose exec app python -m
   app.admin reset-password YOUR_USERNAME`).
3. Turn `OIDC_ONLY` back on when the provider works again.

### If it doesn't work

* **"The server could not reach …"** Check **Server administration → About this server**: each provider's line says whether the
  server reached it. "Not asked yet" means nobody has pressed that button since the server started.
* **"It names another issuer".** The issuer must match exactly what the provider says, letter for letter. Authentik's ends with a
  slash: `https://auth.example.org/application/o/kidney-health/`. Google's is `https://accounts.google.com`, with no slash.
* **The provider says the redirect URI is wrong.** It must match exactly: `https`, your `PUBLIC_URL` host, no slash at the end,
  and the provider's name at the end for a provider in `OIDC_PROVIDERS` (`…/api/auth/oidc/callback/google`).
* **"Refused: a private address".** Authentik on your LAN or VPN needs `OIDC_ALLOW_PRIVATE_ISSUER=true` (or
  `OIDC_<NAME>_ALLOW_PRIVATE_ISSUER=true`).
* **Signing in "did not work" every time.** The provider may sign with HS256 or no key, which this app refuses: in Authentik, pick a
  signing key (a certificate or an EC key). Or the server's clock is off by more than 60 seconds: check that it keeps time (NTP).
* **Google refuses the redirect URI.** Google needs a host name, not an IP address (`localhost` is allowed for testing).
* **"There is no account here".** The provider account is not linked yet. Link it in Settings, send an invite link, or turn on
  linking by email or new accounts.

**Provider or sign-in proxy?** `AUTH_MODE=proxy` (an Authentik proxy outpost or Authelia in front of the app, see
[Proxy mode](#proxy-mode)) already works and keeps the app's page hidden until the proxy has signed someone in. Pick the proxy when
everything already sits behind forward auth. Pick the provider for Google, when the app is reached directly (a VPN such as NetBird,
a LAN name), or when some people should keep a password.

The design and its reasoning: [design note 24](dev/research/24-oidc-sign-in.md).

## Care team

<a id="sharing-with-a-caregiver"></a>

A person can add family, a caregiver or a dietitian who has an account on the same server to their **Care team**. It is off
until you turn it on: `SHARING_ENABLED=true`, or **Server administration → Server settings → Care team**. While it is off, a
person sees one line saying the admin can turn it on, and an admin sees where.

Everything is in **Settings → Care team**, its own section near the top of Settings. **Profile → Open Care team** goes there too.

**Roles and switches.** Each person on a Care team has switches for what they may see and what they may do. A role is a quick
way to set the "do" switches. The person picks a role when they invite someone, and can change the role or any switch at any
time under **What they may see and do** in their Care team list. Each change is saved at once.

* A **Viewer** can look at the parts the person ticked: food log, lab results, weight and blood pressure, symptoms, activity and
  recovery (from Whoop). They never change anything.
* A **Care helper** can also plan meals for the person and use their shopping list.
* A **Caregiver** can also log food the person ate, mark planned food as eaten, and fix or remove eaten food they added
  themselves.
* Two more switches are off unless the person turns them on: **Use my saved meals** and **Suggest meals and swaps for me**. A
  Viewer may have the suggestions switch too, for a coach or dietitian.
* A **Clinician** can look, like a Viewer, and write notes for the person. This needs notes turned on (below). "Clinician" is
  the name the person chose for someone: the app does not check who someone is.
* When the switches match no role, the role shows as **Custom**.
* Planning, logging, saved meals and suggestions all need the food log. Turning one on asks first, then shares the food log.
  Notes do not: a Clinician may see lab results only.
* A shared food log includes the note on each entry. The form says so.
* The person's activity lists when a Care team member accepted, looked or stopped, without that member's network address (since
  0.22.2). When an admin ends someone's sharing, each person on the other side of those shares sees it in their own activity too.

Nobody on a Care team ever changes the person's targets, labs, profile, medicines, preferences, AI settings or keys, and nobody
changes, removes or moves a low treatment, whoever logged it. A Caregiver may log a low treatment as eaten: recording what
happened is never blocked. Nothing in the app warns against treating a low.

Shares made before 0.14 are Viewers. Care helpers from 0.14 to 0.17 stay Care helpers.

**Adding someone.**

1. **By user name**, for someone who already has an account here. Type their user name, pick the role, what they see and for how
   long (until you stop it, a week, 30 days, 90 days or a year), and press **Send invite**. It asks for your password again.
   The screen says the same thing whether or not that name is an account, so nobody can use it to find out who has one.
   The invite waits 7 days under **Waiting for an answer**, where you can cancel it.
2. The other person sees it in their own **Settings → Care team → Invites for you** and presses **Accept** or **Decline**.
   Nothing changes until they press one.
3. **With a link**, for anyone else: open **Make a link instead**, choose the same things and press **Make a link**. It works once
   and for 7 days. Whoever opens it first while signed in can accept it, so send it only to the right person. The **Accept**
   button appears only after the app has checked the link.

**What the other person sees.** Under **Care teams you are on**, **Open** shows the person's summary (the Visit prep page) and
one day of food at a time, and **Trends** shows their Trends charts, with a banner that says whose data it is. A shared weight
chart uses that person's dry weight; your own is never used on their chart. If a part cannot load, press **Retry**.

**Helping someone.** **Plan meals** (or **Log food**, or **Suggest a meal**), or **Planning for** at the top of the Plan tab, shows
the person's week with a banner such as "You are helping Ana. What you add goes into Ana's food log, not yours." **Back to my own
plan** returns to yours. What shows follows the switches:

* A day shows eaten and planned food, with **Added by <name>** on what a helper added. **Add food** adds food the person can use,
  as planned (planning on) or eaten (logging on).
* With planning on: change the amount of planned food, remove it, **Plan several days**, **Clear planned days** and the person's
  shopping list (check, **Copy list** and **Share list**; checks stay on the helper's device, apart from their own list).
* With logging on: **Mark eaten** on planned food, and change or remove eaten food you added. The person's own eaten food stays theirs.
* With saved meals on: the person's saved meals, each with **Add to plan** and **Add as eaten**. **Plan several days** can use
  them. A helper never changes or deletes a saved meal.
* With suggestions on: **Suggest a meal** (a day, a meal, foods and a note of up to 280 characters). The answer shows how it fits
  the person's day. **Suggest a swap**, next to a food they planned, suggests another food in its place. **Suggestions you sent**
  shows what the person chose, never why.
* A low treatment says only the person changes it. **Clear planned days** leaves planned low treatments and eaten food.

Clear planned days uses the dates shown in its confirmation, even if the date fields change before the helper confirms.
A generated plan preview is sent only once. If a batch fails, **Review the plan** shows what reached the server before the
helper makes another preview. An unanswered request may already have saved food, so that preview is never sent again.
* Changes for someone else need a connection: they never wait on the device, and they never go to the helper's own log.

**Suggestions, for the person.** Suggestions wait at the top of the Plan tab. Each card shows who sent it, the foods, what it
adds to that day against the person's targets, and the note. **Add to my plan** adds planned food of their own; A swap says which planned food it would replace, and its button is **Swap it**. **No thanks**
says no. A suggestion goes away by itself after 14 days. A suggestion never holds a food for treating a low, and a note about
lows, insulin, doses, medicines or lab results is refused. Turning suggestions off keeps the ones already sent; removing the
person closes them. At most 10 wait from one person, and one person sends at most 20 a day. Suggestions are in the person's
export; the import leaves them out.

**Notes from the Care team.** Notes are off until you turn them on as well: `CARE_NOTES_ENABLED=true`, or **Server
administration → Server settings → Care team**. They also need the Care team on. Then a person can pick **Clinician** when they
invite someone, or turn on **Write notes for me** for anyone on their Care team.

* The writer finds **Write a note** on the person's summary (**Open**) and in their **Trends**. The day and the part they are
  looking at are filled in; they can change or clear them. A note is plain text, up to 1,000 characters.
* A note about lows, insulin or doses is refused. Nothing else is: a dietitian can write about food and lab results.
* The person sees "1 new note from Dee" on Today, and all notes under **Notes from your Care team** (also in Settings → Care team
  and on Visit prep). Opening a note marks it read. The person can delete any note; it is gone for both.
* The person can **Reply** to a note while the writer may still write to them. Only the writer sees the reply, on their own Today and
  under the note. The person can change it until it is read, and delete it any time. The limits are the same as for notes.
* The writer sees their notes under **Notes** in **Care teams you are on**, each "Read on …" or "Not read yet". They can change or
  withdraw a note only before it is read. After that, a correction is a new note.
* Only the person and the writer see a note. Other Care team members, admins and the AI never do. Visit prep does not print notes.
* A note gives no orders and changes nothing: no targets, labs, medicines or log. It is not a medical record. A clinic keeps its own.
* **Tell me about new notes** (Settings → Care team) sends an email or a notification when there is a new note or reply. Both start
  off. Each says only "You have a new note" with a link, at most once a day. Email needs `EMAIL_ENABLED` and an address the person
  confirmed under **Email for password resets**, so people who only sign in through a provider use notifications. Notifications
  need `REMINDERS_ENABLED`.
* At most 10 notes a day from one writer to one person, and 500 kept for one person.
* For a share with notes on, the person's activity shows each part looked at, once an hour, and the Care team list says what was
  looked at last. Notes written, changed, withdrawn or deleted show in the activity too, never their text.
* When the share ends, the writer can no longer see or change their notes; the person keeps them. If the writer's account is
  deleted, the person keeps the notes with "account removed". Notes are in the person's export; the import leaves them out.

**Control and records.**

* Either side can stop at once: **Remove** or **Leave**. The person's list shows each role and what they may do, when they last
  looked, and the helper's changes that day.
* The person's activity shows invites, answers, role and switch changes, people leaving, the first look each day, once a day that
  a helper changed the plan or logged food, and each suggestion sent, added, declined or expired.
  Changes sent at the same time are all counted; they keep one daily activity entry per helper for planning and one for logging food.
* A share with an end date stops by itself on that day.
* At most 10 people on one Care team, 5 unused links and 5 waiting invites. Invites are limited to 20 tries an hour.
* An admin can end everything for a person in **Server administration → People → End Care team**. Deleting either account
  deletes its shares and invites. While an account is turned off, nothing it shares can be seen or changed.
* Not with `AUTH_MODE=none`, where there is only one person.

How it works, and why: [design note 19](dev/research/19-sharing.md), [design note 25](dev/research/25-care-team.md),
[design note 29](dev/research/29-full-care-team.md) and [design note 37](dev/research/37-clinician-accounts.md).

## Test accounts

Test accounts let someone try the whole app on your server without an account of their own, and send you feedback as they go.
They are off until you turn them on.

**Turn them on.**

1. Put a long password in a file, as a secret (Podman `podman secret create`, or `deploy/secrets/test_account_password` with
   compose). Set `TEST_ACCOUNT_PASSWORD_FILE` to where the container sees it. The password itself is never an environment
   variable: `TEST_ACCOUNT_PASSWORD` stops the start.
2. Set `TEST_ACCOUNT_ENABLED=true`, or turn on **Server administration → Server settings → Test accounts**. To test the Care team,
   turn on `SHARING_ENABLED` too.
3. Restart. The server makes two accounts, both with that password:
   * `tester`, the patient. It starts with the sample person Sam: CKD stage 4, type 1 diabetes, a month of meals, two treated
     lows, lab results, two weeks of weights and blood pressure, and a few days planned.
   * `tester-helper`, a family member, already a **Care helper** on Sam's Care team.

If the password file is missing, cannot be read or is too weak for the password policy, nothing is made. The log and
**Server administration → Test accounts** say why. The same happens if a real account already uses one of the two names.
Test accounts need `AUTH_MODE=local`, and HTTPS like any server with more than one account.

**What is different about them.**

* They are never admins. **Make admin** is refused, and groups from single sign-on are ignored for them.
* They can be on a Care team only with each other. An invite by user name between a test account and a real account answers
  as if the name did not exist, and a link between them does not work. They never show in a real person's lists.
* The server's AI is off for them, unless you also set `TEST_ACCOUNT_AI=true` (or the switch next to it).
* Their password stays the one in the file: testers cannot change it, turn on two-step sign-in or delete the account.
* Their **Report a problem or suggest something** sheet also asks whether the screen was useful.
* With `OIDC_ONLY` on, they still sign in with their password: the sign-in page shows **Sign in to a test account with its
  password** for them. Nobody else can use a password then.

**Feedback.** Testers use the same sheet as everyone else (below). Read what they sent in **Server administration → Feedback**.

## Report a problem or suggest something

Everyone who is signed in has a speech-bubble button at the top of every screen, and **Report a problem or suggest something**
at the top of Settings. The sheet asks first: **Something is wrong** (what you were trying to do, what happened, and whether
something looked wrong or unsafe) or **I have an idea** (a short title and more about it). Only what the person types is kept,
with the screen's name, the app version and the time. Nothing from the log is added.

**Add screenshots** takes up to 10 saved pictures. The text goes first, then one picture at a time, and **Send the rest** tries again
what did not arrive. The device redraws each one first, so its place and other hidden data
are gone. Only the person who sent it and the admins can open it. It is never on the list everyone sees, and never sent to GitHub. It is
deleted when the item is done or not planned, when the person deletes it, or with their account. Backups made before then still hold it.

Below the form, people see what they sent, its status (new, accepted, not planned, done) and the admin's reply. **Coming up**
lists what the admin accepted and what is done, by title only, with no names. People can **+1** an accepted item that is not
their own.

**For the admin.** **Server administration → Feedback** shows open items (new and accepted), one status, or all, problems or
ideas, or only "wrong or unsafe". **Answer or change** sets the status, writes a reply the person sees, and edits the title and
text. An item needs a title before you accept it, because everyone sees the title. **Mark done**, **Export CSV** and **Delete
done** (done and not planned) are there too. Changes are in the activity log, without the text.

**GitHub issues.** Set `GITHUB_ISSUES_TOKEN_FILE` (a fine-grained token with Issues read and write on one repository) and
`GITHUB_ISSUES_REPO` (`owner/name`). Each item without an issue then has a **Send to GitHub** button. It shows the exact title and
text first, and **Send it** sends them with the label `from-app` and the app version. The person's name is never added, links lose
what follows `?` or `#`, because a newsletter link says who it was sent to, and no screenshot goes: the text only says how many are
kept in the app. A public repository means anyone can read it, so edit the text first if it says something personal.

Until GitHub is set up, **Copy the report** copies the same text, to paste where you ask for help. **Save the screenshots** downloads
an item's pictures, or opens the share sheet on a phone, so you can hand them to whoever fixes it.

**When an account is deleted**, its new and not-planned items go with it. Accepted and done items stay on the list as "deleted
account". Limits: 2,000 characters a box, 20 an hour and 50 a day for each account, 5,000 kept on the server. Screenshots: 10 an item, 200 MB on the
server. When that is full, a report can still be sent without one.

**Between testers.** **Server administration → Test accounts → Reset test accounts** deletes everything both accounts did and
starts them again from Sam's sample data, with the Care team link. Both are signed out. The feedback stays. From the command
line: `python -m app.admin reset-test-accounts`.

**Turning them off** disables both accounts and signs them out. Nothing is deleted. Turned on again, they work again.

The walk-through to give testers is [test-the-full-app.md](test-the-full-app.md). Why it works this way:
[design note 26](dev/research/26-test-accounts.md).

## Adding people

* **Invite (default, `registration.mode = invite`).** Server administration → People → Invite.
  Copy the link and send it however you like; it works once and expires after 7 days
  (`registration.invite_ttl_days`). The secret part sits after `#`, so it never reaches the
  server's or a proxy's logs.
* **Closed.** The admin creates the account (username, role) and gets a one-time link where the
  person sets their password.
* **Open.** Anyone who reaches the page can register (HTTPS only, 3 accounts per address per hour).
  Only for servers meant to be public.

**Use HTTPS before adding a second person.** While only one account exists the app also works over
plain `http://` on your network; as soon as there are two, signing in over plain HTTP from another
device is refused (`ALLOW_INSECURE_HTTP=true` overrides this; do not). See [https.md](https.md).
Give the app its own host name and do not serve other plain-HTTP apps on that same name or address:
cookies are not separated by port.

## Lost passwords and locked accounts

An admin opens Users, picks the person and chooses **Reset link** (valid 24
hours, single use); completing it signs the person out everywhere and unlocks the account. The
person sees "Your password was reset with a link from an admin" at their next password sign-in, so a
reset cannot happen silently. The page the link opens shows the account's username (an account an
admin created was never seen by its owner), so password managers save both.

Open reset and setup links are listed with the account (Admin → People: "Password reset link open
until …, created by …") and can be revoked there; a link someone created for **your** account is
flagged in your own row. A link stops working when the account's password changes any other way,
when the account is disabled, and when its creator stops being an admin: demoting, disabling or
deleting an admin deletes every unused invite and reset or setup link they created.

With [password reset by email](#password-reset-by-email) on, a person with a confirmed email can also get a link
themselves.

The only admin locked out: `python -m app.admin reset-password mum` prints a link (set `PUBLIC_URL`
for a full address), or `printf '%s\n' "$NEW" | python -m app.admin reset-password mum --stdin` sets
it directly. `python -m app.admin list-users` shows every account.

## Password reset by email

Off by default. When you set up a mail server, people can add an email in **Settings → Account → Email for password resets**,
confirm it with the link it gets (24 hours), and then use **Forgot your password?** on the sign-in page. The link they get works
once, for 1 hour, and works like an admin's reset link: it signs them out everywhere, removes their passkeys and provider links and keeps two-step
sign-in. The same address gets "you have a new note" emails if the person asks for them ([Care team](#care-team)). Design note: [`dev/research/34-password-reset-by-email.md`](dev/research/34-password-reset-by-email.md).

```sh
EMAIL_ENABLED=true
PUBLIC_URL=https://kidney.example.org          # required: the links use it
SMTP_HOST=smtp.example.org
SMTP_PORT=587                                  # 465 with SMTP_SECURITY=tls
SMTP_SECURITY=starttls                         # starttls | tls | none (none: only a mail server on this machine)
SMTP_USERNAME=kidney@example.org
SMTP_PASSWORD_FILE=/run/secrets/smtp_password  # SMTP_PASSWORD is refused
SMTP_FROM="Kidney Health <kidney@example.org>"
```

It needs `AUTH_MODE=local`. With `OIDC_ONLY` nobody signs in with a password, so the sign-in page does not offer it. Test
accounts cannot have an email. Then check it: add and confirm your own email in Settings, and use **Server administration →
About this server → Send a test email**.

What people and admins see:

* "Forgot your password?" always answers "If that account has a confirmed email, a link is on its way. It works for 1 hour.",
  for any user name, so it does not reveal who has an account. At most 3 emails an hour go to one account, and one address may
  ask 10 times an hour.
* An address that is not confirmed gets no reset email. Removing an address needs no email. Changing or removing it
  invalidates reset links already requested for it, including a request still being processed. An email already on its way
  may arrive, but its link no longer works.
* Admins never see the address: **People** shows only **Email confirmed**, and a link the person asked for shows as "asked for
  by email". The person's own export holds it.
* The log says only "email sent" or "email failed: <reason>": never an address, a link or the password.
* The server sends mail only to `SMTP_HOST`, with a checked certificate. See [`network-allowlist.md`](network-allowlist.md).

## Proxy mode

Requirements (the server refuses to start otherwise):

* `AUTH_MODE=proxy`, `TRUSTED_PROXY_USER_HEADER` (`Remote-User`, `X-authentik-username`,
  `Tailscale-User-Login`), `TRUSTED_PROXIES` listing only your proxy (never `0.0.0.0/0`), and
  `TRUSTED_PROXY_SECRET_FILE`: a shared secret your proxy sends as `X-Proxy-Secret`. Headers from
  anything else are dropped and counted on Admin → About. `tailscale serve` cannot add headers; there
  set `TRUSTED_PROXY_SECRET_OPTIONAL=true` and make sure nothing else can reach the app's port.
* Optional: `TRUSTED_PROXY_GROUPS_HEADER` and `TRUSTED_PROXY_ADMIN_GROUP` (members are admins; the
  role follows the groups on every request), `TRUSTED_PROXY_NAME_HEADER`, `PROXY_AUTO_CREATE_USERS`
  (otherwise the admin adds each proxy name first), `PROXY_LOGOUT_URL`.

First setup in proxy mode still uses the setup code, opened through the proxy: the person who enters
it becomes the admin. A proxy name never takes over a local account with the same name. Changing
`AUTH_MODE` signs everybody out and revokes every assistant and phone shortcut token ([what ends a token](assistant.md#what-ends-a-token)).

Caddy with Authelia, for example:

```
kidney.example.org {
  forward_auth authelia:9091 {
    uri /api/authz/forward-auth
    copy_headers Remote-User Remote-Groups Remote-Name
  }
  reverse_proxy kidney-health:8000 {
    header_up X-Proxy-Secret {$KH_PROXY_SECRET}
  }
}
```

## Keys (USDA now, AI later)

People can store their own USDA FoodData Central key (Settings → Food data) and the admin can share
one (Admin → Shared keys, or `USDA_API_KEY_FILE`, which locks it). A person's own key always wins;
the shared one is used when the admin allows it (`providers.usda.shared_enabled`, per-person "may
use shared keys") and within `providers.usda.daily_limit_per_user` lookups per day (200 by default;
api.data.gov allows 1,000 per hour per key). A rejected own key is never silently replaced by the
shared one.

Keys are write-only: the app shows "set, ends in 9xQz" and nothing more, never logs them, and stores
them encrypted with a key derived from `SECRET_KEY`. **Mount `SECRET_KEY_FILE` from your engine's
secret store**; the auto-generated `/data/secret.key` sits in every volume backup. Losing the key
loses only the stored API keys (people enter them again); passwords and health data are not
affected. Rotation: `python -m app.admin rotate-secret-key` (auto-generated key) or add a new first
line to `SECRET_KEY_FILE`, restart, `python -m app.admin reencrypt`, remove the old line, restart.

## Admins and privacy

Admins manage accounts, settings and shared keys. There is no screen or API to read another
person's log, foods or profile, and no "sign in as". But whoever runs the server can technically
read the database, and an admin can issue a reset link for any account (the person is told at
their next sign-in). Say so to the people you invite; [privacy.md](privacy.md) has the wording.

The audit log (Admin → Activity) records sign-ins, failed sign-ins on existing accounts, invites,
role and status changes, password resets, setting changes (old and new values), key changes
(provider only, never the key), exports, imports (counts only) and deletions, each with who did it and which account it
concerned. It never holds health data or typed usernames of unknown accounts, and keeps entries for
365 days (`AUDIT_RETENTION_DAYS`). A person's own "Recent sign-in activity" lists only events about
their account (including what an admin did to it), never an admin's actions on other accounts.

## Command reference

`python -m app.admin` `create-admin USER` · `reset-password USER [--stdin]` · `list-users [--json]` ·
`setup-code` · `revoke-sessions USER|--all` · `remove-two-step USER` (lost phone and recovery codes) · `remove-passkeys USER` (lost or stolen device) · `export-user USER FILE|-` (that person's data export, for
someone who cannot sign in) · `disable-user USER` (never the only admin; signs out their devices; enable
it again in Settings → People) · `reset-test-accounts` (start tester and tester-helper again) · `purge-pre-v3-backup` · `vacuum` · `backup FILE|-` ·
`check` · `restore-check FILE [--revoke-sessions]` · `rotate-secret-key` · `reencrypt` · `settings
list|get|set|unset`. `backup` writes its copy in SQLite's rollback-journal mode, and `restore-check`
opens a read-only file as immutable, so a backup can be checked on a read-only mount
([deployment.md](deployment.md#backups-and-restore)).
