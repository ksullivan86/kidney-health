/* Kidney Diet Log — a Bluetooth kitchen scale on the web page itself (Web Bluetooth: Chrome and Edge on Android and computers).

   The iPhone app has its own Bluetooth (ios/KidneyHealth/Phone/KitchenScale.swift); this is the same for a browser. It answers the
   page's own /api/scale requests, in the shape of app/scale/api.py, so every screen that weighs works without knowing:
   * KH.request asks handle() first. A request that names this scale (?scale=ble) is answered here and never leaves the device.
     Anything else goes to the server, as before.
   * With no scale on the server, this one is used once the person has connected it in Settings → Kitchen scales. Until then no
     screen shows a scale button. With scales on the server, this one joins their list while it is known to this page.
   * A browser shows its own list of devices the first time in each visit, and only after a tap. The page then keeps the device in
     memory, so it can let go of the scale when a panel closes and connect again without asking.
   Weights are read by KH.scaleEngine.halfDecentGrams and qnGrams. Kept on this device: only that a scale was connected here. */
(() => {
  'use strict';
  const KH = window.KH;
  const E = KH.scaleEngine;
  const ID = 'ble';
  const NAME = 'Bluetooth scale';
  const KEY = 'kdl-ble-scale';
  const SERVICE = 0xfff0;
  const HDS_NOTIFY = 0xfff4;
  const HDS_WRITE = 0x36f5;
  const QN_NOTIFY = 0xfff1;
  const HEARTBEAT = [0x03, 0x0a, 0x03, 0xff, 0xff, 0x00, 0x0a];
  const TARE = [0x03, 0x0f, 0x00, 0x00, 0x00, 0x01, 0x0d];
  const HEARTBEAT_MS = 2000; // the Half Decent Scale drops a connection that is quiet for 5 seconds
  const LET_GO_MS = 10000; // nobody asked for a weight: free the scale for others
  const KEEP_MS = 2000;

  const s = { device: null, writer: null, kind: null, state: 'idle', readings: [], raw: null, tare: 0, beat: null, watch: null, asked: 0, joining: null, turn: 0 };
  let serverHas = false; // what the server last said about its own scales

  const supported = () => !(KH.flags && (KH.flags.MOCK || KH.flags.DEVICE)) && !!(navigator.bluetooth && navigator.bluetooth.requestDevice);
  function remembered() { try { return window.localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
  function remember(on) { try { if (on) window.localStorage.setItem(KEY, '1'); else window.localStorage.removeItem(KEY); } catch (e) { /* storage blocked: ask again next visit */ } }
  const usable = () => supported() && (remembered() || !!s.device);

  function forget() {
    if (s.beat) clearInterval(s.beat);
    if (s.watch) clearInterval(s.watch);
    Object.assign(s, { beat: null, watch: null, writer: null, kind: null, readings: [], raw: null, tare: 0 });
  }
  function letGo(state = 'idle') {
    s.turn += 1;
    forget();
    s.state = state;
    try { if (s.device && s.device.gatt.connected) s.device.gatt.disconnect(); } catch (e) { /* already gone */ }
  }
  function onWeight(event) {
    const v = event.target.value;
    const bytes = [...new Uint8Array(v.buffer, v.byteOffset, v.byteLength)];
    if (s.kind === 'qn') {
      if (E.qnTareKey(bytes)) { s.tare = 0; s.readings = []; return; }
      const raw = E.qnGrams(bytes);
      if (raw == null) return;
      s.raw = raw;
      s.readings.push([Date.now(), Math.round((raw - s.tare) * 10) / 10]);
    } else {
      const grams = E.halfDecentGrams(bytes);
      if (grams == null) return;
      s.readings.push([Date.now(), grams]);
    }
    trim();
  }
  function trim() { const now = Date.now(); s.readings = s.readings.filter(([at]) => now - at <= KEEP_MS); }

  // Connects to the scale. The browser's own list needs a tap just before it; without one it refuses, and the panel says the
  // scale is not answering. `pick`: show the list even when this page knows a scale (Settings).
  function join({ pick = false } = {}) {
    if (!s.joining) s.joining = connect(pick).finally(() => { s.joining = null; });
    return s.joining;
  }
  async function connect(pick) {
    s.state = 'connecting';
    let turn = s.turn;
    const live = () => turn === s.turn;
    try {
      if (pick || !s.device) {
        const device = await navigator.bluetooth.requestDevice({ filters: [{ services: [SERVICE] }, { namePrefix: 'QN-KS' }], optionalServices: [SERVICE] });
        if (!live()) return false;
        if (s.device && s.device !== device) { letGo('connecting'); turn = s.turn; }
        if (s.device !== device) device.addEventListener('gattserverdisconnected', () => { if (s.device === device && s.state === 'ready') { forget(); s.state = 'unreachable'; } });
        s.device = device;
      }
      const gatt = await s.device.gatt.connect();
      if (!live()) { gatt.disconnect(); return false; }
      const service = await gatt.getPrimaryService(SERVICE);
      const parts = await service.getCharacteristics();
      const find = (short) => parts.find((c) => c.uuid === `0000${short.toString(16).padStart(4, '0')}-0000-1000-8000-00805f9b34fb`);
      const hds = find(HDS_NOTIFY), write = find(HDS_WRITE), qn = find(QN_NOTIFY);
      const source = hds && write ? hds : qn;
      if (!source) throw new Error('not a scale this app can read');
      forget();
      s.kind = source === hds ? 'hds' : 'qn';
      source.addEventListener('characteristicvaluechanged', onWeight);
      await source.startNotifications();
      if (!live()) { gatt.disconnect(); return false; }
      if (s.kind === 'hds') {
        s.writer = write;
        const beat = () => { if (s.writer) s.writer.writeValue(Uint8Array.from(HEARTBEAT)).catch(() => {}); };
        beat();
        s.beat = setInterval(beat, HEARTBEAT_MS);
      }
      s.watch = setInterval(() => { if (Date.now() - s.asked > LET_GO_MS) letGo(); }, 1000);
      s.asked = Date.now();
      s.state = 'ready';
      remember(true);
      return true;
    } catch (e) {
      if (!live()) return false;
      letGo('unreachable');
      throw e;
    }
  }

  function view(more = {}) {
    trim();
    const now = Date.now();
    const recent = s.state === 'ready' ? s.readings.map(([at, g]) => [Math.max(0, now - at), g]) : [];
    return { available: true, state: s.state, grams: recent.length ? recent[recent.length - 1][1] : null, recent, holder: null, mine: true,
      scale: ID, scales: [{ id: ID, name: NAME }], ...more };
  }
  const problem = (status, detail) => Object.assign(new Error(detail), { status, detail });

  // The answer for one /api/scale request, or undefined to let it go to the server. `ask()` sends it to the server.
  async function handle(method, path, ask) {
    if (!supported()) return undefined;
    const url = new URL(path, 'https://page.invalid');
    if (url.pathname !== '/api/scale' && !url.pathname.startsWith('/api/scale/')) return undefined;
    const named = url.searchParams.get('scale');
    if (named !== ID && (named || !usable())) return undefined;
    if (named !== ID && method === 'GET' && !url.searchParams.has('live')) {
      let server = null;
      try { server = await ask(); } catch (e) { if (e && e.status === 401) throw e; }
      serverHas = !!(server && server.available);
      if (!serverHas) return view({ mine: false });
      return s.device && Array.isArray(server.scales) ? { ...server, scales: [...server.scales, { id: ID, name: NAME }] } : server;
    }
    if (named !== ID && serverHas) return undefined;
    if (named === ID && !usable()) throw problem(404, 'That scale was not found.');
    s.asked = Date.now();
    if (url.pathname === '/api/scale/release') { letGo(); return view({ mine: false }); }
    if (url.pathname === '/api/scale/tare') {
      if (s.state !== 'ready') throw problem(503, 'The scale is not connected yet.');
      if (s.kind === 'qn') { if (s.raw != null) s.tare = s.raw; } else await s.writer.writeValue(Uint8Array.from(TARE));
      s.readings = [];
      return view();
    }
    // Opening the panel starts the connection, and so does asking again after it dropped while this page knows the scale.
    const claim = url.pathname === '/api/scale/claim';
    const again = url.searchParams.has('live') && s.device && s.state !== 'ready';
    if ((claim && s.state !== 'ready') || again) join().catch(() => {});
    return view();
  }

  KH.webScale = { ID, supported, usable, handle, connect: () => join({ pick: true }), known: () => remembered(),
    forget: () => { letGo(); s.device = null; remember(false); if (E.chosen() === ID) E.choose(null); } };
})();
