# kitchen-scale: the grams from a kitchen scale, over Bluetooth and Wi-Fi

Status: in progress (started 2026-12-09)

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

## In progress

## Next

## Decisions

## Checks
