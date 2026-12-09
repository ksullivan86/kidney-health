# A kitchen scale

The food entry sheet can read the grams from a kitchen scale. You weigh the food, the live weight shows, and when it holds still
the grams fill in by themselves. Nothing is saved until the person presses the sheet's own button.

There are two ways in:

* **Wi-Fi, through your server.** The server connects to a scale on your home network. Everyone signed in to the server can use
  it, from a browser or from the iPhone app paired with the server. This is the way for a family.
* **Bluetooth, from the iPhone app.** The iPhone connects to the scale while the panel is open, and lets go 10 seconds after it
  closes, so another phone can connect. This needs no server.

The app supports the [Half Decent Scale](https://decentespresso.com/scale). It reads to 0.1 g and weighs up to about 2 kg. Its
maker publishes how it talks over Bluetooth and Wi-Fi, and the code here follows the maker's firmware. Other scales are not
supported yet.

## For people using the app

See the handbook: [Servings or grams → With a kitchen scale](../handbook/docs/app/logging.md#with-a-kitchen-scale).

* Tap **Use the kitchen scale** under **Grams**. Put the empty plate on, tap **Zero**, add the food.
* The grams fill in once the weight has held still for about a second. Check them before you add the food.
* While you weigh, others see your name and can tap **Take over**. Tap **Done** when you finish.

## Set it up (server owner)

1. **Turn on the scale's Wi-Fi.** It needs firmware 3.0 or later. On the scale, open the setup menu (hold the O and square
   buttons), turn Wi-Fi on and restart the scale. Join it to your home network with the scale's own setup page (the maker's
   [Half Decent Scale documentation](https://decentespresso.com/docs/half_decent_scale_documentation) has the steps).
2. **Give it a fixed address.** In your router, reserve an address for the scale, such as `192.168.1.40`. The name `hds.local`
   often does not work from inside a container, so use the address.
3. **Tell the server.** Set the address in the server's environment and restart it:

   ```bash
   KITCHEN_SCALE_URL=ws://192.168.1.40/snapshot
   ```

4. **Check it.** Open a food in the app and tap **Use the kitchen scale**. The weight should show within a few seconds.

`KITCHEN_SCALE_URL` is read only from the environment, never from the app. A typo stops the server at start with a plain
sentence.

### The rules the server follows

* **Home network only.** The address must be on your home network: a private address such as `192.168.x.x`, `10.x.x.x` or a
  unique-local IPv6 address. A public address is refused, and so are cloud metadata and link-local addresses. The address is
  checked each time the server connects, and the server connects to the address it checked.
* **Only while someone is weighing.** The server connects when a person opens the scale panel, and closes the connection
  30 seconds after the last panel closes. The scale allows only a few connections at once, and this leaves it free.
* **Nothing is kept.** The server holds the last 2 seconds of readings in memory. Nothing about the scale is written to the
  database or to disk.
* **Taking turns.** The first person to weigh holds the scale. Others see their name. The hold ends 20 seconds after that
  person's panel stops asking, or when they tap **Done**. Anyone can take over. Only the person holding the scale can set it
  to zero.
* **Shared by the household.** Everyone with an account on the server sees the same live weight, and the name of whoever is
  weighing. If your server has accounts for people outside your household, think about whether you want that.

### Security

The scale's Wi-Fi connection has **no password**: anyone on your network can read it, set it to zero or turn it off. That is
how the maker built it, and the same is true of its Bluetooth. If you can, put the scale on a separate network for smart
devices, and allow the server to reach only the scale's address there. The server only reads weights and sends "zero". It
never changes the scale's settings or firmware.

## The iPhone app

* With no server, or a server with no scale, the iPhone app can use its own Bluetooth. It is off until you turn on **Use a
  Bluetooth kitchen scale** in **Keys and services**, so people without a scale never see the button.
* Paired with a server that has a scale, it uses the server's scale, so the family shares one.
* The first time someone taps **Use the kitchen scale**, iOS asks to use Bluetooth. Nothing asks before that.
* Bluetooth readings stay in the app's memory for 2 seconds. Nothing is written or sent.
* Whether the weight is steady is worked out on the page, the same way for every kind of scale.

## What is not checked yet

The details come from the maker's documentation and firmware source (read 2026-12-09), not from a real scale. When the first
scale arrives we will check: the WebSocket address (`/snapshot`), the Bluetooth service and the weight packets, how long the
weight must hold still before it counts as steady, and reconnecting after the scale sleeps.

## For developers

* Server: `app/scale/` (`ws.py` a small WebSocket client, `hds.py` the scale's Wi-Fi messages, `hub.py` the shared connection
  and taking turns, `api.py` the routes), `app/egress.py` `connect_home`. Tests: `tests/test_scale.py`, with a pretend scale on
  loopback.
* Page: `js/engine/scale.js` (when the weight is steady), `js/views/scale.js` (the panel), `js/mock/scale.js` (the demo's
  pretend scale, and the iPhone app's choice of scale). Tests: `tests/test_kitchen_scale_ui.py` and `tests/js/kitchen_scale*.mjs`.
* iPhone: `ios/KidneyHealthCore/Sources/KidneyHealthCore/KitchenScale.swift` (packets, Linux-tested) and
  `ios/KidneyHealth/Phone/KitchenScale.swift` (CoreBluetooth).
* ARCHITECTURE.md, "The kitchen scale".
