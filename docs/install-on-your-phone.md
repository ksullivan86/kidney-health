# Install Kidney Diet Log on your phone

Kidney Diet Log is a web app that you can add to the home screen of an iPhone, iPad or Android
phone, or install on a computer. Once installed it opens in its own window with its own icon,
like an app from an app store, but nothing comes from an app store: it is your own server's web
page, kept on the device.

Before you start, ask whoever runs the server for **the address you will keep using**, for
example `https://food.home.example.net`. The installed app belongs to that exact address. If
the address changes later (another name, another port, `http` instead of `https`), the device
treats it as a different app with its own, empty storage, and you install it again.

## HTTPS or plain HTTP?

The app can be installed from a plain `http://192.168.x.y:8000` address, but only as a
shortcut. Most of what makes it feel like an app needs a secure (HTTPS) address that the phone
trusts:

| Feature | `https://` address the phone trusts | plain `http://` on your network |
|---|---|---|
| Icon on the home screen, opens full screen | Yes | Yes (iOS 26 and later; elsewhere a shortcut) |
| Opens without a connection to the server (offline) | Yes | No |
| Food you log without a connection waits on the device and syncs later ([below](#offline)) | Yes | Yes, but the app cannot be reopened until the server is back |
| "Update ready" message after the server is upgraded | Yes | No |
| Live barcode scanning with the camera (when available) | Yes | No (taking a photo still works) |
| "Install app" button on Android and desktop Chrome | Yes | No |
| Your password travels encrypted | Yes | **No**: anyone on the Wi-Fi can read it |

Plain HTTP is fine for a first look on a network you trust. For everyday use, the person who
runs the server sets up HTTPS by following [docs/https.md](https.md), which lists four ways
(your own domain, Tailscale, a private certificate authority, or Kubernetes), each ending with
the same check on the phone.

## iPhone and iPad

1. Open the app's address in **Safari** (Chrome, Edge and Firefox on iOS 16.4 and later can do
   this too).
2. Sign in if the app asks you to.
3. Tap **Share** (the square with an arrow), then **Add to Home Screen**.
4. Keep **Open as Web App** switched on, check the name ("Kidney Log"), then tap **Add**.
5. Open the app from its new icon. The first time, it may ask you to sign in again: an app on
   the home screen keeps its own sign-in, separate from Safari's.

On the third visit in the browser, an iPhone or iPad shows these steps once as a tip at the top of
the page; dismiss it with ×. It is not shown again (the browser remembers it in its own storage), and
the steps stay in **Settings → This device**.

Supported: installable on iOS and iPadOS 17 and later; these steps are written for 26 and 27. The
v0.5.0 release was checked in browser emulation, not yet on a real iPhone (CHANGELOG.md, "Known
limitations"); if a step looks different on yours, please open an issue.

## The iPhone app

There is also a Kidney Health app for iPhone, for now only for testers through TestFlight. It runs the whole app on the phone
and needs no server. You can connect it to your server with a token made for the iPhone app ([push.md](push.md)). The handbook
page [Install the app](../handbook/docs/app/install.md) says what it does; [ios/README.md](../ios/README.md) says how it is built.

## Android

1. Open the app's address in **Chrome**.
2. Sign in if the app asks you to.
3. Tap **Install app** on the banner, or open the **⋮** menu and choose **Install app** (on some
   phones: **Add to Home screen**). In the app, **Settings → This device** (the gear at the top)
   also offers an **Install app** button when Chrome allows it.
4. Open the app from its new icon.

Firefox for Android can also add the app to the home screen from its menu.

Installed from Chrome, the app also:

* takes a recipe page you **Share** from Chrome or another app. It opens **Kitchen** with the link filled in. Tap **Read the page**.
* weighs with a Bluetooth scale: a Half Decent Scale or an Arboleaf CK10A. Connect it in **Settings → Kitchen scales**. Chrome asks
  which scale to use once each visit.
* scans barcodes with the camera, and shows reminders if the server has them on.

The app on Android needs your server for everything it saves. It keeps food you log without a connection and sends it later. It does
not read Health Connect. Nobody has tried these steps on a real Android phone yet, so tell us if something looks different.

## Computer (Windows, macOS, Linux, ChromeOS)

* **Chrome or Edge:** click the install icon at the right end of the address bar. If there is none, open the browser's menu
  and choose the item that starts with **Install**.
* **Safari on a Mac (macOS 14 or later):** **File → Add to Dock**.
* **Firefox:** use it in a normal tab; Firefox on Windows can pin it as a web app.

## Offline

When the phone cannot reach the server (no signal, the server is down, a flight), the app keeps
working with what this device saved:

* **Logging still works.** Food you add or quick-add, and "mark all eaten", is kept on the device
  and shown on Today as **waiting to sync**. The header shows a badge such as **Offline · 2 to
  sync** (on a phone just the number). When the server can be reached again the entries are sent,
  in order, without you doing anything; each is saved **exactly once**, even if a connection
  drops halfway through. Tap the badge to see them in **Settings → This device**.
* **Editing and deleting still work.** Change an entry's amount, meal, day, **eaten** or **planned**,
  or note, tap **Eaten** on a planned one, or delete an entry that is already on your server: the
  change waits on the device too (**waiting to sync**, shown on Today at once, counted in the badge)
  and is sent in order when the server can be reached. An entry you added offline and that has
  not been sent yet is simply changed, or removed, on the phone. If you change or delete it while
  it is being sent, the app waits for the server's answer and then sends your change too, so your
  last change is the one your server keeps. This also works if you opened the entry before it reached
  your server and save it after.
* **Nothing is overwritten silently.** Each change is sent together with the version of the entry
  you saw. If that entry was changed on another device while yours was offline, your change is **not**
  sent. **Settings → This device** shows a card, "This entry was changed on another device while
  you were offline", with what your server has and your change side by side, and two buttons:
  **Keep the saved one** (your change is dropped) or **Use mine** (it is sent on top of what is there
  now). If the entry was deleted elsewhere, the app says "This entry no longer exists" and drops
  your change. The header badge counts such a card as **to review**.
* **Your profile and targets need the server.** A change to them is not kept for later (a care
  team's targets must never be overwritten by a copy that waited on a phone); the app says it needs a
  connection. So do settings, barcode lookups and AI.
* **Today, the last two weeks and the next week** open from the copy saved the last time you
  looked (Today says so and when). Totals include the entries and changes that are waiting.
* **Food search** finds the foods this device has seen (the built-in list is downloaded once a
  day while connected). Barcode lookups, AI ideas and anything else that needs the server wait
  until you are back online.
* **Handbook pages you have opened** (**Learn**) can be read again offline: the app keeps a copy
  of each page and what it needs. A page you have not opened on this device says so. The pages are
  the same for everyone, so signing out keeps them; **Clear offline data on this device** removes
  them, and a new version of the app starts the copy afresh.
* **If the server refuses an entry** when it syncs (for example the food was deleted meanwhile),
  it is kept as **not saved** with the reason, under **Settings → This device**, where you can
  **Retry** or **Discard** it.
* **Discarding an entry that is being sent** deletes it on your server too, since it may have got
  there already. It shows as **Delete: …** until that is done.
* **Signing out** while entries or changes are still waiting asks first: **Try to sync now**, **Stay signed
  in**, or **Sign out and lose them**. Signing out removes everything this device saved. An entry
  that may have reached your server already is deleted there first. If that cannot be done, the app
  names the entry and asks again: stay signed in and try later, or **Sign out anyway** and delete it
  on Today when you sign in again. Signing out needs a connection to your server; without one the app
  says so and you stay signed in.

Waiting entries are kept in the browser's storage for this app and address, for the person signed
in; another person signing in on the same phone does not see or send them. If someone else signs in
on the same browser, every other tab of the app starts again for them, and a tab that was still open for
you never sends your waiting entries into their log. Your entries wait until you sign in again. Signing
out, or **Clear offline data on this device**, removes everything on this device, also another person's
waiting entries, so the app first says how many there are (without showing them). Clearing the
browser's site data removes them too.

## Keeping the app up to date

When the server is upgraded, the app notices the new version the next time you open it and
shows **Update ready** with a **Reload** button. Tap it to switch to the new version. A page
where you have not typed anything reloads by itself. Nothing you logged is lost: your log lives on the server, not in the app on the device.

## Troubleshooting

* **The home-screen icon is blank or shows a letter.** The phone could not fetch the icon when
  you installed. Make sure you can open the app's address, then remove the icon and add it
  again. (The icons are deliberately reachable without signing in.)
* **The app shows an old version.** Close it completely and open it again, then tap **Reload**
  when "Update ready" appears. If the server's administrator has switched the installable app
  off (`PWA_ENABLED=false`), opening the app once removes the old version.
* **The app does not open without a connection.** Offline use needs HTTPS (see the table above).
  Open the app once while connected, then check **Settings → This device**: "Works offline" says
  "Yes" when the app can open without a connection.
* **The camera shows a black picture.** Use the photo button instead and take a picture of the
  barcode or label.
* **"My data is gone."** Check the address: the same app at a different address starts empty.
  Your log is on the server, so opening the original address shows it again.
* **The app keeps asking me to sign in.** An installed app has its own sign-in, separate from the
  browser's; sign in once inside the app.

The app shows what it can do on this device under **Settings → This device** (the gear at the
top, or **Profile → Open Settings**): installed or in the browser, offline ready, storage used, the
connection (HTTPS or not) and the app version, with **Clear offline data on this device**, which
removes the app's offline copy (your log stays on the server).
