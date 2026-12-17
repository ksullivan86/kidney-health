// The kitchen scale on the page: when the weight is steady (js/engine/scale.js), the demo's pretend scale and the iPhone app's
// choice between the server's scale and its own Bluetooth (js/mock/scale.js). Run by tests/test_kitchen_scale_ui.py. No network.
import assert from 'node:assert/strict';
import test from 'node:test';
import { loadDemo, newDemo } from './demo_loader.mjs';

const plain = (x) => JSON.parse(JSON.stringify(x)); // the demo runs in its own context: compare plain copies
const steadyOf = (KH, recent) => plain(KH.scaleEngine.steady(recent));
const series = (values, every = 100) => values.map((g, i) => [(values.length - 1 - i) * every, g]); // newest last

test('steady: a bowl that holds still within the band', () => {
  const KH = loadDemo();
  const r = steadyOf(KH, series([152.38, 152.41, 152.4, 152.43, 152.39, 152.4, 152.42, 152.4, 152.41, 152.4, 152.39, 152.4, 152.41]));
  assert.deepEqual(r, { steady: true, grams: 152.4 });
});

test('steady: not while the weight is still moving, but the live number shows', () => {
  const KH = loadDemo();
  const r = steadyOf(KH, series([20, 45, 80, 110, 140, 150, 151.5, 152, 152.2, 152.3]));
  assert.equal(r.steady, false);
  assert.equal(r.grams, 152.3);
});

test('steady: a heavy bowl gets a band of 0.2 per cent', () => {
  const KH = loadDemo();
  const heavy = series([1500, 1501.5, 1499.4, 1500.8, 1500.2, 1499.9, 1501, 1500.1, 1500.5, 1499.8]); // within 3 g
  assert.equal(steadyOf(KH, heavy).steady, true);
  const light = series([50, 50.5, 49.6, 50.2, 50, 50.4, 49.7, 50.1, 50, 50.3]); // 0.9 g apart: more than 0.3 g
  assert.equal(steadyOf(KH, light).steady, false);
});

test('steady: too few readings, too short a span, or a stale newest reading is not steady', () => {
  const KH = loadDemo();
  assert.equal(steadyOf(KH, [[100, 10], [0, 10]]).steady, false);
  assert.equal(steadyOf(KH, [[300, 10], [200, 10], [100, 10], [0, 10]]).steady, false); // spans only 300 ms
  assert.equal(steadyOf(KH, series([10, 10, 10, 10, 10, 10, 10, 10, 10, 10]).map(([a, g]) => [a + 900, g])).steady, false);
  assert.equal(steadyOf(KH, [[1000, 10], [500, 10], [0, 10]]).steady, true); // 2 readings a second is enough
  assert.deepEqual(steadyOf(KH, []), { steady: false, grams: null });
  assert.deepEqual(steadyOf(KH, null), { steady: false, grams: null });
  assert.deepEqual(steadyOf(KH, [['x', 1], [0, NaN], [0]]), { steady: false, grams: null });
});

test('fillable: an empty scale is not a weight', () => {
  const KH = loadDemo();
  assert.equal(KH.scaleEngine.fillable(0.2), false);
  assert.equal(KH.scaleEngine.fillable(-3), false);
  assert.equal(KH.scaleEngine.fillable(0.5), true);
  assert.equal(KH.scaleEngine.fillable(NaN), false);
});

test('the demo has a pretend scale: empty, then a bowl that settles, and Zero', async () => {
  let now = 1_000_000;
  class FakeDate extends Date { static now() { return now; } }
  const KH = loadDemo({ globals: { KDL_PREVIEW: true, Date: FakeDate } });
  const api = newDemo(KH);
  const idle = await api.request('GET', '/api/scale');
  assert.equal(idle.available, true);
  assert.equal(idle.state, 'idle');
  const held = await api.request('POST', '/api/scale/claim', { take_over: false });
  assert.equal(held.mine, true);
  now += 1500;
  let view = await api.request('GET', '/api/scale?live=true');
  assert.equal(view.state, 'ready');
  let r = KH.scaleEngine.steady(view.recent);
  assert.equal(r.steady, true);
  assert.equal(KH.scaleEngine.fillable(r.grams), false, 'an empty scale');
  now += 1000;
  r = KH.scaleEngine.steady((await api.request('GET', '/api/scale?live=true')).recent);
  assert.equal(r.steady, false, 'the bowl is going on');
  now += 3000;
  view = await api.request('GET', '/api/scale?live=true');
  r = KH.scaleEngine.steady(view.recent);
  assert.deepEqual(plain(r), { steady: true, grams: 152.4 });
  assert.ok(view.recent.every(([age]) => age >= 0 && age < 2000));
  await api.request('POST', '/api/scale/tare');
  now += 1500;
  r = KH.scaleEngine.steady((await api.request('GET', '/api/scale?live=true')).recent);
  assert.equal(r.steady, true);
  assert.ok(Math.abs(r.grams) <= 0.1, `zero after Zero, not ${r.grams}`);
  const released = await api.request('POST', '/api/scale/release');
  assert.equal(released.mine, false);
});

function deviceDemo(answer, globals = {}) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true, ...globals } });
  const api = KH.mock.start({ seed: false });
  const asked = [];
  const global = new KH.constructor.constructor('return globalThis')();
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => { asked.push(req); return answer(req); } } } };
  return { KH, api, asked };
}

test('the iPhone app with no server uses its own Bluetooth, and asks for nothing until the panel opens', async () => {
  const { api, asked } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: false };
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') return { ok: true, available: true, state: 'ready', grams: 12.3, recent: [[200, 12.3], [100, 12.3], [0, 12.3]], holder: null, mine: true };
    if (req.kind === 'scaleTare' || req.kind === 'scaleStop') return { ok: true };
    return { error: 'bad_request' };
  });
  const view = await api.request('GET', '/api/scale');
  assert.equal(view.available, true);
  assert.equal(view.state, 'idle');
  assert.ok(!asked.some((r) => r.kind === 'scaleRead'), 'only asking whether there is a scale does not start Bluetooth');
  const live = await api.request('GET', '/api/scale?live=true');
  assert.equal(live.grams, 12.3);
  assert.deepEqual(plain(live.recent), [[200, 12.3], [100, 12.3], [0, 12.3]]);
  await api.request('POST', '/api/scale/tare');
  assert.ok(asked.some((r) => r.kind === 'scaleTare'));
  await api.request('POST', '/api/scale/release');
  assert.equal(asked[asked.length - 1].kind, 'scaleStop', 'Done lets go of the scale for the next phone');
  assert.ok(asked.every((r) => r.kind !== 'serverApi' || r.path === '/push/v1/about'), 'no server was asked for a scale');
});

test('the iPhone app paired with a server that has a scale uses the household\'s scale', async () => {
  const sent = [];
  const { api, asked } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      sent.push(`${req.method} ${req.path}`);
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale/claim') && JSON.parse(req.body).take_over === false) {
        return { ok: true, status: 409, json: JSON.stringify({ detail: 'Ana is using the scale.', error: 'held', holder: { name: 'Ana', since_s: 4 } }) };
      }
      if (req.path.startsWith('/push/v1/api/scale')) {
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'ready', grams: 80, recent: [[0, 80]], holder: { name: 'Ana', since_s: 4 }, mine: false }) };
      }
    }
    return { error: 'bad_request' };
  });
  assert.equal((await api.request('GET', '/api/scale')).available, true);
  const live = await api.request('GET', '/api/scale?live=true');
  assert.equal(live.holder.name, 'Ana');
  await assert.rejects(api.request('POST', '/api/scale/claim', { take_over: false }),
    (e) => e.status === 409 && e.detail === 'Ana is using the scale.' && e.extra.holder.name === 'Ana');
  await api.request('POST', '/api/scale/claim', { take_over: true });
  assert.ok(sent.includes('GET /push/v1/api/scale?live=true'));
  assert.ok(!asked.some((r) => /^scale(Read|Tare)$/.test(r.kind)), 'the phone\'s own Bluetooth is not used');
});

test('the iPhone app uses its own Bluetooth when the server\'s scale is out of reach, as when travelling', async () => {
  const sent = [];
  const { api, asked } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      sent.push(`${req.method} ${req.path}`);
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'unreachable', grams: null, recent: [], holder: null, mine: true }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') return { ok: true, available: true, state: 'ready', grams: 40, recent: [[0, 40]], holder: null, mine: true };
    if (req.kind === 'scaleTare' || req.kind === 'scaleStop') return { ok: true };
    return { error: 'bad_request' };
  });
  assert.equal((await api.request('GET', '/api/scale')).available, true);
  const live = await api.request('GET', '/api/scale?live=true');
  assert.equal(live.state, 'ready');
  assert.equal(live.grams, 40);
  await new Promise((done) => setTimeout(done, 0));
  assert.ok(sent.includes('POST /push/v1/api/scale/release'), 'the server\'s scale is let go');
  await api.request('POST', '/api/scale/tare');
  assert.ok(asked.some((r) => r.kind === 'scaleTare'), 'Zero goes to the phone\'s scale now');
});

test('the iPhone app stays on the server\'s scale when it is out of reach and the phone\'s own scale is off', async () => {
  const { api, asked } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'unreachable', grams: null, recent: [], holder: null, mine: true }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: false, reason: 'off' };
    return { error: 'bad_request' };
  });
  await api.request('GET', '/api/scale');
  assert.equal((await api.request('GET', '/api/scale?live=true')).state, 'unreachable');
  assert.ok(!asked.some((r) => r.kind === 'scaleRead'));
});

test('the iPhone app moves to the server\'s scale when its own Bluetooth stays stuck connecting', async () => {
  // The bridge holds the scale's one Bluetooth link, so the phone never gets it. The server's scale came back after the phone
  // chose its own Bluetooth.
  let now = 1_000_000;
  class FakeDate extends Date { static now() { return now; } }
  let serverScale = false;
  const sent = [];
  const { api, asked } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      sent.push(`${req.method} ${req.path}`);
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        if (!serverScale) return { ok: true, status: 200, json: JSON.stringify({ available: false }) };
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'ready', grams: 75, recent: [[0, 75]], holder: null, mine: true }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') return { ok: true, available: true, state: 'connecting', grams: null, recent: [], holder: null, mine: true };
    if (req.kind === 'scaleStop') return { ok: true };
    return { error: 'bad_request' };
  }, { Date: FakeDate });
  assert.equal((await api.request('GET', '/api/scale')).available, true);
  assert.equal((await api.request('GET', '/api/scale?live=true')).state, 'connecting');
  serverScale = true;
  now += 3000;
  assert.equal((await api.request('GET', '/api/scale?live=true')).state, 'connecting', 'not before 8 seconds');
  assert.ok(!sent.includes('GET /push/v1/api/scale?live=true'));
  now += 6000;
  const view = await api.request('GET', '/api/scale?live=true');
  assert.equal(view.state, 'ready');
  assert.equal(view.grams, 75);
  assert.ok(asked.some((r) => r.kind === 'scaleStop'), 'the phone lets go of its own Bluetooth');
  await api.request('GET', '/api/scale?live=true');
  assert.equal(sent[sent.length - 1], 'GET /push/v1/api/scale?live=true', 'the server\'s scale is used from now on');
});

test('the iPhone app asks the server again each time the panel opens after it chose its own Bluetooth', async () => {
  let serverScale = false;
  const { api } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        if (!serverScale) return { ok: true, status: 200, json: JSON.stringify({ available: false }) };
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'idle', grams: null, recent: [], holder: null, mine: false }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    return { error: 'bad_request' };
  });
  assert.equal((await api.request('GET', '/api/scale')).mine, true, 'the phone\'s own scale');
  serverScale = true;
  assert.equal((await api.request('GET', '/api/scale')).mine, false, 'the server\'s scale, right away');
});

test('the iPhone app\'s own scale stays hidden when an older app says it is off', async () => {
  const { api } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: false };
    if (req.kind === 'scaleStatus') return { ok: true, available: false, reason: 'off' };
    return { error: 'bad_request' };
  });
  assert.equal((await api.request('GET', '/api/scale')).available, false);
});

test('the iPhone app lists the server\'s scales and its own, and passes the choice to the server', async () => {
  const sent = [];
  const { api } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      sent.push(`${req.method} ${req.path}`);
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        const id = /scale=(\d)/.exec(req.path);
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'ready', grams: 10, recent: [[0, 10]], holder: null,
          mine: true, scale: id ? id[1] : '1', scales: [{ id: '1', name: 'Plate scale' }, { id: '2', name: 'Soup scale' }] }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') return { ok: true, available: true, state: 'ready', grams: 3, recent: [[0, 3]], holder: null, mine: true };
    if (req.kind === 'scaleStop') return { ok: true };
    return { error: 'bad_request' };
  });
  const first = await api.request('GET', '/api/scale');
  assert.deepEqual(plain(first.scales.map((s) => s.id)), ['1', '2', 'phone']);
  assert.equal(first.scale, '1');
  const soup = await api.request('GET', '/api/scale?scale=2&live=true');
  assert.equal(soup.scale, '2');
  assert.ok(sent.includes('GET /push/v1/api/scale?live=true&scale=2') || sent.some((p) => /api\/scale\?.*scale=2/.test(p)));
  await api.request('GET', '/api/scale?scale=phone');
  const phone = await api.request('GET', '/api/scale?scale=phone&live=true');
  assert.equal(phone.scale, 'phone');
  assert.equal(phone.grams, 3);
});

test('the iPhone app answers named scales asked at the same time each from its own scale', async () => {
  const { api } = deviceDemo((req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      if (req.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: { id: 1 }, api_version: 1 }) };
      if (req.path.startsWith('/push/v1/api/scale')) {
        const id = (/scale=(\d)/.exec(req.path) || [])[1] || '1';
        return { ok: true, status: 200, json: JSON.stringify({ available: true, state: 'ready', grams: Number(id) * 100, recent: [[0, Number(id) * 100]],
          holder: null, mine: true, scale: id, scales: [{ id: '1', name: 'Plate scale' }, { id: '2', name: 'Soup scale' }] }) };
      }
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') return { ok: true, available: true, state: 'connecting', grams: null, recent: [], holder: null, mine: true };
    return { ok: true };
  });
  const [one, two, phone] = await Promise.all(['1', '2', 'phone'].map((id) => api.request('GET', `/api/scale?live=true&scale=${id}`)));
  assert.deepEqual([one.scale, one.grams, two.scale, two.grams, phone.scale, phone.state], ['1', 100, '2', 200, 'phone', 'connecting']);
});

test('the demo has one scale and refuses another id', async () => {
  const KH = loadDemo({ globals: { KDL_PREVIEW: true } });
  const api = newDemo(KH);
  assert.deepEqual(plain((await api.request('GET', '/api/scale')).scales), [{ id: '1', name: 'Kitchen scale' }]);
  await assert.rejects(api.request('GET', '/api/scale?scale=2'), (e) => e.status === 404);
});

test('the iPhone app with no app bridge has no scale', async () => {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  const api = KH.mock.start({ seed: false });
  assert.deepEqual(plain(await api.request('GET', '/api/scale')), { available: false });
});
