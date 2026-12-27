# A kitchen scale

The food entry sheet can read the grams from a kitchen scale. You weigh the food, the live weight shows, and when it holds still
the grams fill in by themselves. Nothing is saved until the person presses the sheet's own button.

There are three ways in:

* **Wi-Fi, through your server.** The server connects to a scale on your home network. Everyone signed in to the server can use
  it, from a browser or from the iPhone app paired with the server. This is the way for a family.
* **Bluetooth, from Chrome or Edge** on Android or a computer. Connect the scale in **Settings → Kitchen scales**. The browser asks which
  scale to use once each visit. It needs an `https://` address. Safari and Firefox cannot do this.
* **Bluetooth, from the iPhone app.** The iPhone connects to the scale while the panel is open, and lets go 10 seconds after it
  closes, so another phone can connect. This needs no server.

The app supports the [Half Decent Scale](https://decentespresso.com/scale). It reads to 0.1 g and weighs up to about 2 kg. Its
maker publishes how it talks over Bluetooth and Wi-Fi, and the code here follows the maker's firmware. Through the server
it also works with a [home-made scale](#build-your-own-scale-esphome) and with an
[Arboleaf CK10A Bluetooth scale](#use-a-bluetooth-kitchen-scale-you-bought-arboleaf-ck10a) and a small board, and with
a [lab scale that has a data port](#use-a-lab-scale-with-a-data-port).

## For people using the app

See the handbook: [Servings or grams → With a kitchen scale](../handbook/docs/app/logging.md#with-a-kitchen-scale).

* Tap **Use the kitchen scale** under **Grams**. Put the empty plate on, tap **Zero**, add the food.
* The grams fill in once the weight has held still for about a second. Check them before you add the food.
* While you weigh, others see your name and can tap **Take over**. Tap **Done** when you finish.

* The pantry's **Weigh**, cooking and meal prep use the scale the same way. If the scale cannot be found, the screen says why. Tap
  **Try the scale** to look again.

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

### More than one scale

A plate scale, a finer scale and one big enough for a pot of soup can all be used. Name the first with `KITCHEN_SCALE_NAME`
and add up to 4 more with `KITCHEN_SCALES`, each as `Name=address`, separated by `;`:

```
KITCHEN_SCALE_URL=http://kitchen-scale-bridge.home.arpa
KITCHEN_SCALE_NAME=Plate scale
KITCHEN_SCALES=Soup scale=http://soup-scale.home.arpa; Fine scale=http://fine-scale.home.arpa
```

When you open the scale, the app tries each one and lists only the ones that answer. The iPhone app tries the server's
scales first, and its own Bluetooth only when none of them gives a weight. If only one answers, it is used with no
question. Each scale is held on its own, so two people can weigh on two scales at once. **Settings → Kitchen scales** lists
them.

### Build your own scale (ESPHome)

A cheap kitchen scale can be rebuilt as a Wi-Fi scale. You keep its case, platform, load cell and two buttons, and swap its
board for an ESP32 running [ESPHome](https://esphome.io). It weighs up to what the scale did (often 5 kg), to about 1 g.
Liore Shai's [write-up](https://liore.com/arduino-esp32-load-cell-kitchen-scale-home-assistant/) shows the same rebuild of an
Amazon Basics kitchen scale.

**You need** (about $10 on top of the scale):

* a kitchen scale with a single load cell under the middle of the platform (most cheap ones);
* an ESP32-C3 Super Mini board;
* an HX711 load cell amplifier board;
* a 0.91 inch SSD1306 OLED screen (128 × 32, I2C);
* thin wire and a soldering iron.

**Steps:**

1. Open the scale. Take out its board, screen and battery holder. Keep the load cell (four wires) and the two buttons.
2. Wire it as the top of [`deploy/esphome/kitchen-scale.yaml`](../deploy/esphome/kitchen-scale.yaml) says. Keep the load
   cell's wires short and away from the ESP32's aerial.
3. Copy `deploy/esphome/secrets.example.yaml` to `secrets.yaml` next to it and put your Wi-Fi name and password in it.
4. Flash it over USB: `esphome run kitchen-scale.yaml`. Later updates go over Wi-Fi.
5. **Calibrate once.** With the scale empty, hold the right button for 3 seconds. Put a known weight on (500 g unless you
   change `calibration_grams`; a kitchen weight is best), then press the right button once. The scale remembers it. Check it
   with something else you know the weight of.
6. Reserve an address for it in your router, then set the server's address to it, with `http://` and nothing after:

   ```bash
   KITCHEN_SCALE_URL=http://192.168.1.41
   ```

The left button sets the scale to zero, the same as **Zero** in the app. The scale shows whole grams on its screen and sends
tenths of a gram to the app. The server reads the scale's `Weight` sensor from ESPHome's web server (`/events`) and presses
its `Tare` button. It reads them by name, so keep those two names if you change the file.

A home-made scale works only through the server. The iPhone app's own Bluetooth works with the Half Decent Scale and the
Arboleaf CK10A.

### Use a Bluetooth kitchen scale you bought (Arboleaf CK10A)

Some shop-bought kitchen scales send their weight over Bluetooth. A small ESP32 board near the scale can listen to it and
pass the weight to the server over your Wi-Fi. The scale is not opened or changed, and there is no soldering.

This works for scales that show up over Bluetooth as **QN-KS**: the Arboleaf CK10A, the Yolanda CK10A, and the same scale
sold under other names. They read to 0.1 g below 1 kg and to 1 g above. Other Bluetooth scales are not supported yet.

**You need** an ESP32-C3 board (a Super Mini is fine) and a USB charger for it. Put it within a few metres of the scale.

**Steps:**

1. Copy `deploy/esphome/secrets.example.yaml` to `secrets.yaml` next to it and fill in the three `kitchen_scale_` lines:
   your Wi-Fi name and password, and a password for updates. They have their own names so they don't clash with other
   ESPHome devices you may have.
2. Flash the board over USB: `esphome run arboleaf-scale-bridge.yaml`. Later updates go over Wi-Fi.
3. Close the scale maker's phone app, then turn the scale on. The board picks the first QN-KS scale it hears and remembers
   it. The scale talks to one thing at a time, so the maker's app cannot use it while the board does.
4. Reserve an address for the board in your router, then set the server's address to it, with `http://` and nothing after:

   ```bash
   KITCHEN_SCALE_URL=http://192.168.1.42
   ```

5. **Check it.** Open a food in the app and tap **Use the kitchen scale**. Put something on the scale. The weight should show
   within a few seconds.

Things to know:

* **The scale sleeps.** It turns itself off after a few minutes. Press its button to wake it, and the board connects again
  in a few seconds. Until then the app shows that it cannot reach the scale.
* **Zero.** **Zero** in the app is worked out on the board, so the app shows zero but the scale's own screen does not
  change. The scale's own tare key works too, and then both agree.
* **The board's own page.** Open `http://<the board's address>` to see the weight, whether the scale is connected and the
  scale's Bluetooth address. Press **Forget the scale** there to pair the board with a different scale.
* **Home Assistant is not needed.** The server reads the board directly.

A scale used this way works only through the server, like a home-made one.

### Use a lab scale with a data port

A low-cost lab scale weighs more exactly than a kitchen scale: the 5 kg models read to 0.01 g. Many have a 9-pin RS-232
port that sends the weight as text. A small ESP32 board reads that port and passes the weight to the server over your Wi-Fi.

This is written for the RUISHAN, U.S. Solid and Bonvoisin 5 kg × 0.01 g scales and others like them.

**You need** an ESP32-C3 board, a MAX3232 adapter board (it makes the port's signal safe for the ESP32), and a few wires
or a 9-pin plug.

**Steps:**

1. On the scale, set the port to send all the time ("continuous") at 9600 baud, and set the unit to grams. The scale's
   manual says how.
2. Wire it as the top of [`deploy/esphome/serial-scale-bridge.yaml`](../deploy/esphome/serial-scale-bridge.yaml) says: the
   port's sending pin and ground to the adapter, the adapter to the board.
3. Copy `deploy/esphome/secrets.example.yaml` to `secrets.yaml` next to it and put your Wi-Fi name and password in it.
4. Flash the board over USB: `esphome run serial-scale-bridge.yaml`. Later updates go over Wi-Fi.
5. Reserve an address for the board in your router, then set the server's address to it, with `http://` and nothing after:

   ```bash
   KITCHEN_SCALE_URL=http://192.168.1.43
   ```

6. **Check it.** Open `http://<the board's address>`. **Last line from the scale** shows what the scale sends, and
   **Weight** shows the grams read from it. Then tap **Use the kitchen scale** in the app.

Things to know:

* **Let it warm up.** These scales ask for 5 to 30 minutes after you switch them on before the weight is right.
* **Zero.** **Zero** in the app is worked out on the board, so the app shows zero but the scale's own screen does not
  change. The scale's own tare key works as usual.
* **If the weight does not show** but **Last line from the scale** does, the scale writes its lines in a way the board
  does not read yet. Note the line down: `deploy/esphome/scale_line.h` is where it is read.
* **Putting the board inside the scale.** There is room in most of these cases. Take the board's power from the scale's
  low-voltage input through a small step-down converter, and keep the board away from the load cell and its thin wires.
  Opening the scale may end its warranty.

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
how the maker built it, and the same is true of its Bluetooth. A home-made ESPHome scale is the same: its web page is open to
your network. If you can, put the scale on a separate network for smart
devices, and allow the server to reach only the scale's address there. The server only reads weights and sends "zero". It
never changes the scale's settings or firmware.

## The iPhone app

* With no server, or a server with no scale, the iPhone app can use its own Bluetooth: a Half Decent Scale or an Arboleaf CK10A
  (any QN-KS scale). It is on until you turn off **Use a Bluetooth scale with this iPhone** in **Settings → Kitchen scales**.
  It then shows in the list of scales as **This iPhone (Bluetooth)**.
* Paired with a server that has a scale, it uses the server's scale, so the family shares one. When the server can't be
  reached, or its scale can't (say you took the scale on a trip), the app uses its own Bluetooth instead.
  At home the Wi-Fi bridge holds an Arboleaf scale while it is on, so the phone connects directly only when the bridge is
  off or out of range. If the phone has picked its own Bluetooth and still can't connect after 8 seconds, it checks the
  server again and moves to the server's scale when that works.
* The server's scale needs the iPhone paired both ways. **Settings → This device** says how it is paired; a phone paired to
  add only can't use the server's scale, AI or food services.
* An Arboleaf scale takes no commands, so with the phone's own Bluetooth **Zero** is worked out in the app, as the bridge
  does. The scale's own tare key works too.
* The first time someone taps **Use the kitchen scale**, iOS asks to use Bluetooth. Nothing asks before that.
* Bluetooth readings stay in the app's memory for 2 seconds. Nothing is written or sent.
* Whether the weight is steady is worked out on the page, the same way for every kind of scale.

## What is not checked yet

The details come from the maker's documentation and firmware source (read 2026-12-09), not from a real scale. When the first
scale arrives we will check: the WebSocket address (`/snapshot`), the Bluetooth service and the weight packets, how long the
weight must hold still before it counts as steady, and reconnecting after the scale sleeps.

The Arboleaf bridge is not checked on a real scale or board either. Its message layout comes from
[jaxer/ha-qn-kitchen-scale](https://github.com/jaxer/ha-qn-kitchen-scale) (read 2026-12-13), which was captured from a
Yolanda CK10A. `esphome compile` passes on ESPHome 2026.11.3 for an ESP32-C3. To check with a real
scale: that the board finds and connects to it, that an ESP32-C3 has enough memory for Bluetooth and the web page
together, how long the scale stays awake, and its largest weight.

The lab scale bridge is not checked on a real scale either. These makers do not publish the exact text their scales
send, so the board reads any line that holds one number in grams. `esphome compile` passes on ESPHome 2026.11.3. To check
with a real scale: the lines it sends, its baud rate, and which pin of its port sends them.

## For developers

* Server: `app/scale/` (`ws.py` a small WebSocket client, `hds.py` the scale's Wi-Fi messages, `esphome.py` a home-made
  ESPHome scale's event stream and its Tare button, `hub.py` the shared connection
  and taking turns, `api.py` the routes), `app/egress.py` `connect_home`. Tests: `tests/test_scale.py` and
  `tests/test_scale_esphome.py`, with pretend scales on loopback. The ESPHome file is `deploy/esphome/kitchen-scale.yaml`;
  `esphome config` passes on ESPHome 2026.11.
* The Bluetooth bridge: `deploy/esphome/arboleaf-scale-bridge.yaml` and `deploy/esphome/qn_ks.h` (reads the scale's
  messages; plain C++, built and checked by `tests/test_scale_bridge.py`). The server side is the same `esphome.py`.
* The lab scale bridge: `deploy/esphome/serial-scale-bridge.yaml` and `deploy/esphome/scale_line.h` (reads one line of
  text; plain C++, built and checked by `tests/test_scale_serial.py`).
* Page: `js/engine/scale.js` (when the weight is steady), `js/views/scale.js` (the panel), `js/mock/scale.js` (the demo's
  pretend scale, and the iPhone app's choice of scale). Tests: `tests/test_kitchen_scale_ui.py` and `tests/js/kitchen_scale*.mjs`.
* iPhone: `ios/KidneyHealthCore/Sources/KidneyHealthCore/KitchenScale.swift` (packets, Linux-tested) and
  `ios/KidneyHealth/Phone/KitchenScale.swift` (CoreBluetooth).
* ARCHITECTURE.md, "The kitchen scale".
