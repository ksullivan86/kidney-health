# kitchen-scale: the grams from a kitchen scale, over Bluetooth and Wi-Fi

Status: complete (2026-12-09). Built and tested here; not yet tried on a real scale.

The owner asked for both Bluetooth and Wi-Fi now (2026-12-09), with the real-scale checks left for when their
Half Decent Scale (HDS) arrives. ROADMAP "A kitchen scale that fills in the grams" is the plan.

## Design

* **One reading shape for every source.** `{state, grams, recent: [[age_ms, grams], ...], holder, mine}`. `state` is
  `off` (no scale here), `idle` (nobody is weighing, nothing connected), `connecting`, `ready` or `unreachable`. `recent` is
  the last 2 s of readings, newest last, age in ms from now. Grams are to 0.1 g.
* **Steadiness is worked out on the page only** (`js/engine/scale.js`, `KH.scaleEngine.steady(recent)`), from `recent`. The
  HDS has no reliable "steady" flag. Neither the server nor Swift decides it, so there is no twin to keep in step.
* **Wi-Fi (server).** The operator sets `KITCHEN_SCALE_URL` (env only, like `SMTP_HOST`: never a host from a request). The
  address must be on the home network (private or loopback); public and denied addresses are refused at every connect.
  `app/egress.py connect_checked` resolves, checks and connects to the checked address (no raw socket elsewhere).
  `app/scale/ws.py` is a small WebSocket client (RFC 6455, client side only). `app/scale/hub.py` holds the connection only
  while someone has looked at the scale in the last 30 s, keeps the last 2 s of readings in memory (nothing on disk), and who
  is weighing. One process (uvicorn without `--workers`), so memory is enough.
* **Routes** (`app/scale/api.py`, every one `current_user`, CSRF on writes): `GET /api/scale`, `POST /api/scale/tare`,
  `POST /api/scale/claim` (`{"take_over": bool}`), `POST /api/scale/release`. The scale is the household's, so its reading is
  shared by every account on the server: a deliberate exception to "scoped by user.id", documented. It holds no personal data
  except the display name of the person weighing.
* **Taking turns.** Claim on first use; the claim lapses 20 s after the holder's page stops asking, or on release. Another
  person sees "Ana is weighing" and can take over. Tare only by the holder.
* **iPhone app, Bluetooth.** `KidneyHealthCore/KitchenScale.swift` decodes HDS packets and builds commands (Linux-tested
  with `tests/data/scale_vectors.json`); `Phone/KitchenScale.swift` is the CoreBluetooth side. Bridge kinds `scaleStatus`,
  `scaleRead`, `scaleTare`, `scaleStop`. The page asks `scaleRead` about 5 times a second while the panel is open; the app
  lets go of the scale 10 s after the page stops asking, so another phone can use it.
* **iPhone app paired with a server** can use the server's Wi-Fi scale through the gateway (`/api/scale*` on the allow-list).
* **Demo** has a pretend scale that plays back a recorded weighing, so the panel and tests run with no scale.

## Done
* Server Wi-Fi part: `app/egress.py connect_home`, `app/scale/{ws,hds,hub,api}.py`, `KITCHEN_SCALE_URL` in `app/config.py`,
  router in `app/main.py` (hub stopped at shutdown). `tests/test_scale.py` (52 pass) with a pretend scale on loopback.
  HDS Wi-Fi details from the maker's firmware (`include/websocket.h`): readings `{"grams": 25.66, "ms": 12345}`, a message
  with `type` is not a reading, `{"command":"rate","value":"10k"}`, `{"command":"tare"}`, at most 4 WebSocket clients.
  Path `/snapshot` is from the maker's `tools/ws_feature_test.py`; check on the real scale.
* HDS Bluetooth details from the firmware (`include/config.h`, `include/decent_protocol.h`): service `fff0`, notify `fff4`,
  write `36f5`. Weight packet 7 bytes `[model, 0xCE, hi, lo, 0, 0, xor]`, signed int16 big-endian tenths of a gram,
  xor = 0x03 ^ bytes 1..5. Always 0xCE (no steady flag). Tare `03 0F 00 00 00 01 0D` (byte 5 = 1 keeps the heartbeat rule);
  heartbeat `03 0A 03 FF FF 00 0A` at least every 5 s or the scale drops the connection.

* Page: `js/engine/scale.js` (steadiness), `js/views/scale.js` (panel in the entry sheet), `js/mock/scale.js` (demo scale;
  device mode picks the paired server's scale, else the phone's Bluetooth). Grams take 0.1 g.
* iPhone: `KidneyHealthCore/KitchenScale.swift` (packets, tested with swift test), `Phone/KitchenScale.swift` (CoreBluetooth),
  bridge kinds in `FoodServices.swift`. Bluetooth is off until **Use a Bluetooth kitchen scale** is turned on in Keys and
  services (`service.kitchenScale`); until then the kinds answer `available: false, reason: "off"`.
* Docs: `docs/kitchen-scale.md`, ARCHITECTURE "The kitchen scale", handbook logging and configuration, CHANGELOG, OpenAPI.

## Home-made ESPHome scale (2026-12-10)
* The owner wanted more than 2 kg, so: a cheap kitchen scale rebuilt with an ESP32-C3, an HX711 and an SSD1306 OLED, running
  `deploy/esphome/kitchen-scale.yaml` (sensor `Weight`, button `Tare`, calibration on the right button). `esphome config` and
  `esphome compile` pass on ESPHome 2026.11.2.
* Server: `app/scale/esphome.py`. `KITCHEN_SCALE_URL=http://<address>` picks it. `EventStream` reads `GET /events` (SSE) and
  has the WebSocket's shape, so the hub is unchanged; tare is `POST /button/Tare/press`, then `/button/tare/press` on 404.
  Event ids and the URL match were read from ESPHome 2026.11's `web_server.cpp` (`sensor/Weight`, matched by name).
* Tests: `tests/test_scale_esphome.py` (pretend ESPHome on loopback). Docs: `docs/kitchen-scale.md` "Build your own scale".
* Not done: the iPhone app's Bluetooth reads only the Half Decent Scale. Not tried on a real build.

## Next (needs the real scale)
* Check the WebSocket path `/snapshot`, the Bluetooth packets, the heartbeat timing and the steadiness band.
* Build the iPhone app in Xcode (CoreBluetooth can't be built here).

## Decisions
* Steadiness is decided only on the page, so Wi-Fi, Bluetooth and the demo behave the same.
* The server connects only while someone has the panel open, and keeps nothing on disk.
* The Wi-Fi scale is the household's: everyone sees the reading and who holds it (a documented exception to user scoping).

## Checks
`python -m pytest`, `node tests/js/run_vectors.mjs`, `node --test tests/js/kitchen_scale*.test.mjs`,
`swift test --package-path ios/KidneyHealthCore`.

## Bridge for a shop-bought Bluetooth scale (2026-12-13)
* The owner asked for a ready-made scale instead of a rebuild, has spare ESP32-C3 boards, and chose the Arboleaf CK10A.
  It shows up over Bluetooth as "QN-KS". Its messages are written up in jaxer/ha-qn-kitchen-scale `docs/protocol.md` (MIT,
  from a Yolanda CK10A): service FFF0, notify FFF1, 18-byte frames, no command needed, no known remote tare.
* `deploy/esphome/arboleaf-scale-bridge.yaml`: the board finds the first QN-KS scale (or `scale_mac`), connects with
  `ble_client`, and offers `Weight` and `Tare` on its web server, so `app/scale/esphome.py` reads it unchanged. Tare is
  taken off on the board. A still weight is sent again each second, because the hub drops a scale silent for 5 s.
* `deploy/esphome/qn_ks.h` reads the frames. `tests/test_scale_bridge.py` builds it with g++ and checks the one real frame
  from the write-up and made-up ones (15 pass; `python -m pytest tests/test_scale_bridge.py`).
* `esphome config arboleaf-scale-bridge.yaml` passes on ESPHome 2026.11.3 (needs a `secrets.yaml`).
* `esphome compile arboleaf-scale-bridge.yaml` passes (ESPHome 2026.11.3, ESP-IDF 5.5.6, esp32c3): RAM 42.5 %, flash
  70.8 %. In a cloud session it needs the hosts `dl.espressif.com` and `components-file.espressif.com` allowed.
* **Not done:** not tried on a real scale or board. The board sets the client's address at run time with `set_address`
  (ESPHome `esp32_ble_client`); it builds, but only a real scale shows that it connects. The iPhone app's own Bluetooth still reads only the Half Decent Scale.
* Other scales looked at: Renpho ES-SNG01 (5 kg, 1 g, full write-up with remote tare in
  lapelotanodobla/ha-renpho-food-scale), Etekcity ESN00 (partly decoded). Coffee scales stop near 2 kg.

## Bridge for a lab scale's RS-232 port (2026-12-13)
* The owner then asked for production-scale accuracy at about $100 or less, with the board fitted inside the scale's
  case. Candidates, all 5 kg x 0.01 g strain-gauge lab scales that send text from an RS-232 port: RUISHAN (Amazon
  B08XN8HM8C, $98.99, 500 g calibration weight included, settles in up to 5 s), U.S. Solid USS-DBS28-50 ($100, RS-232 and
  USB, settles in up to 1.5 s, mains only), Bonvoisin (rechargeable, price not confirmed). RUISHAN recommended; the owner
  has not chosen yet. No maker publishes the exact line layout or a tare command; sister-model manuals say 9600 8N1,
  continuous or on-key output.
* `deploy/esphome/serial-scale-bridge.yaml`: UART RX on GPIO4 (through a MAX3232), reads lines, offers `Weight` (2
  decimals) and `Tare` (worked out on the board), at most 10 readings a second, no reading after 3 s of silence, and a
  "Last line from the scale" text sensor for working out an unknown layout.
* `deploy/esphome/scale_line.h` reads one line: one number, sign before it, unit g/none/kg; lb, oz, pcs, % and two
  numbers are refused. `tests/test_scale_serial.py` builds it with g++ (27 pass).
* `esphome compile serial-scale-bridge.yaml` passes (RAM 31.8 %, flash 47.3 %).
* **Not done:** not tried on a real scale. When one arrives: read "Last line from the scale", fix `scale_line.h` if the
  layout differs, confirm baud rate and the sending pin. Note `app/scale/esphome.py` rounds to 0.1 g, so the app shows
  tenths even though the board sends hundredths.
* Dearer scales with published commands, if the owner wants more later: Adam Highland HCB 6001 ($641, T and Z commands),
  A&D EK-6100i ($866, `ST,+001234.5  g` lines, Z command).
