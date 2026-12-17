/* Kidney Diet Log — the kitchen scale without a server of the page's own: /api/scale in the demo and in the iPhone app.

   The server's routes are app/scale/api.py; every answer here has the same shape:
       { available, state, grams, recent: [[age_ms, grams], ...], holder, mine }
   * The demo has a pretend scale: an empty scale for 2 seconds, then a bowl of 152.4 g that settles, with a little noise. Zero
     takes away what is on it. Nobody else uses a pretend scale, so `holder` is null unless you hold it.
   * In the iPhone app (KH.flags.DEVICE) the scale is, in this order:
     1. the paired server's Wi-Fi scale, through the gateway (js/mock/server_api.js), when the server has one: the household's;
     2. else this iPhone's own Bluetooth (ios/KidneyHealth/Phone/KitchenScale.swift), through the bridge kinds scaleStatus,
        scaleRead, scaleTare and scaleStop: when there is no server, the server cannot be reached, or the server's scale says
        it cannot reach the scale (for example away from home, with the scale in the bag). It needs no switch; iOS asks for
        Bluetooth the first time the person taps Use the kitchen scale.
     Which one is chosen when the entry sheet asks GET /api/scale (without ?live), and kept while the panel is open. A choice of
     the server is kept for 5 minutes; a choice of the phone is asked again each time the panel opens. While the phone's own
     scale is still connecting after 8 seconds, the server is asked again, every 8 seconds: a scale the bridge already holds
     never answers the phone, and the server's scale may be back.
   * Several scales (?scale=<id>, as the server): the server's own ids pass through to it, and "phone" is this iPhone's own
     Bluetooth. Every answer lists them (`scales`) and names the one used (`scale`); the demo has one, "1".
   Nothing here is kept: js/mock/persist.js does not save after these routes, and the state is in this closure, not the account. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!M) return;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE);
  const SERVER_TTL_MS = 5 * 60 * 1000;
  const PHONE_STUCK_MS = 8000;

  // ---- the demo's pretend scale ----
  const pretend = { since: null, offset: 0, held: false };
  const BOWL_G = 152.4;
  function noise(i) { const x = Math.sin(i * 12.9898) * 43758.5453; return (x - Math.floor(x) - 0.5) * 0.08; }
  function raw(ms) {
    const i = Math.floor(ms / 100);
    if (ms < 2000) return noise(i);
    if (ms < 3200) return BOWL_G * ((ms - 2000) / 1200) + (i % 3) * 1.7;
    return BOWL_G + noise(i);
  }
  function pretendView() {
    const now = Date.now();
    if (pretend.since == null) pretend.since = now;
    const t = now - pretend.since;
    const recent = []; // a reading every 100 ms for the last 2 seconds, newest last, as the scale sends 10 a second
    for (let k = Math.max(0, Math.ceil((t - 1999) / 100)); k * 100 <= t; k++) {
      recent.push([t - k * 100, Math.round((raw(k * 100) - pretend.offset) * 10) / 10]);
    }
    return { available: true, state: 'ready', grams: recent.length ? recent[recent.length - 1][1] : null, recent,
      holder: pretend.held ? { name: 'You', since_s: 0 } : null, mine: pretend.held };
  }

  const PHONE = { id: 'phone', name: 'This iPhone (Bluetooth)' };
  const DEMO_SCALES = [{ id: '1', name: 'Kitchen scale' }];
  const demoView = (view) => ({ ...view, scale: '1', scales: DEMO_SCALES });

  // ---- the iPhone app ----
  let source = null; // { kind: 'server' | 'phone', at }
  let serverScales = []; // the server's [{id, name}] as it last said
  // A request names its scale (?scale=: a server id or 'phone') or none, and then the app picks: the server's first scale,
  // else this iPhone's own. A named scale is used as named, with no switching, so the panel can try several at once.
  const withScale = (path, id) => (id && id !== 'phone' ? `${path}${path.includes('?') ? '&' : '?'}scale=${encodeURIComponent(id)}` : path);
  const named_ = (qp) => { const v = qp('scale'); return v ? String(v).slice(0, 8) : null; };
  let phoneAsked = 0; // when a stuck phone scale last asked the server again
  async function bridge(kind) {
    let handler = null;
    try { handler = window.webkit.messageHandlers.bridge; } catch (e) { handler = null; }
    if (!handler) return { error: 'no_app' };
    try {
      const answer = await handler.postMessage({ kind });
      return answer && typeof answer === 'object' ? answer : { error: 'bad_answer' };
    } catch (e) {
      return { error: 'bridge' };
    }
  }
  async function serverHasScale() {
    if (!M.serverApi || !(await M.serverApi.offers('scale'))) return false;
    const res = await M.serverApi.call('GET', '/api/scale');
    const ok = !res.error && !res.offline && res.status === 200 && !!(res.json && res.json.available);
    if (ok) serverScales = Array.isArray(res.json.scales) ? res.json.scales.filter((s) => s && typeof s.id === 'string').slice(0, 9) : [];
    return ok;
  }
  // The server's live scale when it answers and can reach the scale; else null.
  async function serverScaleAnswers() {
    if (!(await serverHasScale())) return null;
    const res = await M.serverApi.call('GET', '/api/scale?live=true');
    if (res.error || res.offline || res.status !== 200 || !res.json || res.json.state === 'unreachable') return null;
    return res.json;
  }
  async function choose(force) {
    if (!force && source && source.kind === 'server' && Date.now() - source.at < SERVER_TTL_MS) return source.kind;
    let kind = null;
    if (await serverHasScale()) kind = 'server';
    else {
      // The phone's own scale, also when Bluetooth is not allowed, so the panel can say how to allow it. (An older app answers
      // reason 'off' until its switch is turned on.)
      const status = await bridge('scaleStatus');
      if (status.ok && (status.available !== false || status.reason === 'not_allowed')) kind = 'phone';
    }
    source = kind ? { kind, at: Date.now() } : null;
    return kind;
  }
  async function phoneOn() {
    const status = await bridge('scaleStatus');
    return !!(status.ok && status.available !== false);
  }
  async function viaServer(method, path, body, id = null) {
    const res = await M.serverApi.call(method, withScale(path, id), body === undefined ? {} : { body });
    if (res.offline || res.error) { source = null; M.fail(503, 'Your server could not be reached.'); }
    if (res.status !== 200) M.serverApi.failWith(res);
    return res.json;
  }
  // Names the scale used and lists them all: the server's, then this iPhone's own when its Bluetooth may be used.
  let phoneListed = { on: false, at: -Infinity }; // asked at most every 10 seconds while the panel polls
  async function named(view, kind) {
    if (!view || view.available === false) return view;
    if (Date.now() - phoneListed.at >= 10000) phoneListed = { on: await phoneOn(), at: Date.now() };
    const phone = phoneListed.on;
    const scales = [...serverScales, ...(phone ? [PHONE] : [])];
    return { ...view, scale: kind === 'phone' ? 'phone' : String(view.scale || (serverScales[0] && serverScales[0].id) || '1'), scales };
  }
  function phoneView(answer) {
    if (!answer || answer.error) return { available: true, state: 'unreachable', grams: null, recent: [], holder: null, mine: true };
    return { available: true, state: String(answer.state || 'connecting'), grams: Number.isFinite(answer.grams) ? answer.grams : null,
      recent: Array.isArray(answer.recent) ? answer.recent : [], holder: null, mine: true };
  }

  M.route('GET', '/api/scale', async function ({ qp }) {
    const live = /^(1|true|yes|on)$/i.test(String(qp('live') || ''));
    if (!DEVICE) {
      if (qp('scale') && qp('scale') !== '1') M.fail(404, 'That scale was not found.');
      if (!live) return demoView({ available: true, state: 'idle', grams: null, recent: [], holder: null, mine: pretend.held });
      return demoView(pretendView());
    }
    const asked = named_(qp);
    if (asked === 'phone') {
      if (!(await phoneOn())) M.fail(404, 'That scale was not found.');
      return named(live ? phoneView(await bridge('scaleRead')) : { available: true, state: 'idle', grams: null, recent: [], holder: null, mine: true }, 'phone');
    }
    if (asked) { // a server scale by its id: no switching to the phone
      if (!(await serverHasScale())) M.fail(404, 'That scale was not found.');
      return named(await viaServer('GET', live ? '/api/scale?live=true' : '/api/scale', undefined, asked), 'server');
    }
    const kind = live && source ? source.kind : await choose(false);
    if (!kind) return { available: false };
    return named(await readScale(kind, live), source ? source.kind : kind);
  });
  async function readScale(kind, live) {
    if (kind === 'server') {
      const view = await viaServer('GET', live ? '/api/scale?live=true' : '/api/scale');
      if (live && view && view.state === 'unreachable' && await phoneOn()) {
        // The server's scale is out of reach (away from home): let go of it there and use this phone's own Bluetooth.
        Promise.resolve(M.serverApi.call('POST', '/api/scale/release', { body: {} })).catch(() => {});
        source = { kind: 'phone', at: Date.now() };
        return phoneView(await bridge('scaleRead'));
      }
      return view;
    }
    if (!live) return { available: true, state: 'idle', grams: null, recent: [], holder: null, mine: true };
    const view = phoneView(await bridge('scaleRead'));
    const now = Date.now();
    if (view.state !== 'ready' && now - source.at >= PHONE_STUCK_MS && now - phoneAsked >= PHONE_STUCK_MS) {
      phoneAsked = now;
      const server = await serverScaleAnswers();
      if (server) {
        await bridge('scaleStop');
        source = { kind: 'server', at: Date.now() };
        return server;
      }
    }
    return view;
  }
  // Which scale a claim, release or Zero is for: the one named, else the one the app picked.
  const target = (qp) => { const id = named_(qp); return id === 'phone' ? { kind: 'phone' } : id ? { kind: 'server', id } : { kind: source ? source.kind : 'phone', id: null }; };
  M.route('POST', '/api/scale/claim', async function ({ body, qp }) {
    if (!DEVICE) { pretend.held = true; return demoView(pretendView()); }
    const t = target(qp);
    if (t.kind === 'server') return viaServer('POST', '/api/scale/claim', { take_over: !!(body && body.take_over) }, t.id);
    return phoneView(await bridge('scaleRead'));
  });
  M.route('POST', '/api/scale/release', async function ({ qp }) {
    if (!DEVICE) { pretend.held = false; pretend.since = null; pretend.offset = 0; return demoView({ ...pretendView(), mine: false, holder: null }); }
    const t = target(qp);
    if (t.kind === 'server') return viaServer('POST', '/api/scale/release', undefined, t.id);
    await bridge('scaleStop');
    return { available: true, state: 'idle', grams: null, recent: [], holder: null, mine: false };
  });
  M.route('POST', '/api/scale/tare', async function ({ qp }) {
    if (!DEVICE) {
      const view = pretendView();
      if (view.recent.length) pretend.offset += view.recent[view.recent.length - 1][1];
      return demoView(pretendView());
    }
    const t = target(qp);
    if (t.kind === 'server') return viaServer('POST', '/api/scale/tare', undefined, t.id);
    const answer = await bridge('scaleTare');
    if (answer.error) M.fail(503, answer.message || 'The scale is not connected yet.');
    return phoneView(await bridge('scaleRead'));
  });
})();
