/* Kidney Diet Log — which home's pantry to open (design note 68).

   A household with several homes sees one home's pantry at a time. KH.homePlace.pick answers which one:
   * the home the phone is at, when the person turned that on in the iPhone app and someone has saved where the home is;
   * else the home the household is at today (Settings → Household → Where you are).
   A home picked by hand stays until that answer changes, such as after driving to the lake.

   Where the phone is comes from the app (ios/KidneyHealth/Phone/HomePlace.swift) and is compared here, on the phone. It is never sent,
   kept or logged. The server only has the place of a home, to about 100 m, once someone in the household saved it. No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const NEAR_M = 1000;        // this close to a home is at that home
  const ROUGH_M = 1000;       // a position less exact than this counts only when one home is possible
  const MAX_ROUGH_M = 20000;
  const WAIT_MS = 2500;       // the list does not wait longer for the phone's position
  const FRESH_MS = 120000;
  const KEY = 'kh.homeByPlace';
  const my = { base: null, home: null, here: null, at: 0, asking: null };

  function metres(a, b) {
    const rad = (d) => (d * Math.PI) / 180;
    const s = Math.sin(rad(b.lat - a.lat) / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2;
    return 2 * 6371000 * Math.asin(Math.min(1, Math.sqrt(s)));
  }

  /** The id of the home at `here` ({lat, lon, accuracy}), or null. */
  function match(homes, here) {
    if (!here) return null;
    const rough = Math.max(0, Number(here.accuracy) || 0);
    const near = homes.filter((x) => x.lat != null && x.lon != null).map((x) => ({ id: x.id, m: metres(here, x) }))
      .filter((x) => x.m <= NEAR_M + Math.min(rough, MAX_ROUGH_M)).sort((a, b) => a.m - b.m);
    if (!near.length || (rough > ROUGH_M && near.length > 1)) return null;
    return near[0].id;
  }

  const handler = () => {
    if (!KH.flags || KH.flags.DEVICE !== true) return null;
    try { return window.webkit.messageHandlers.bridge || null; } catch (e) { return null; }
  };
  /** action: "status" | "allow" | "here" | "openSettings". An app from before this answers { error }. */
  async function phone(action) {
    const to = handler();
    if (!to) return { error: 'no_app' };
    try { return (await to.postMessage({ kind: 'homePlace', action })) || { error: 'bad_answer' }; } catch (e) { return { error: 'bridge' }; }
  }
  const on = () => { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } };
  function setOn(yes) {
    try { if (yes) localStorage.setItem(KEY, '1'); else localStorage.removeItem(KEY); } catch (e) { /* stays as it was */ }
    my.at = 0; my.here = null;
  }

  // The home the phone is at now, asked at most every two minutes.
  function find(homes) {
    if (!on() || !handler() || !homes.some((x) => x.lat != null)) return Promise.resolve(null);
    if (Date.now() - my.at < FRESH_MS) return Promise.resolve(match(homes, my.here));
    if (!my.asking) {
      my.asking = phone('here').then((got) => {
        my.here = got && got.ok === true && Number.isFinite(got.lat) && Number.isFinite(got.lon) ? got : null;
        my.at = Date.now();
      }).finally(() => { my.asking = null; });
    }
    return my.asking.then(() => match(homes, my.here));
  }

  /** { home, here }: the home to show, and the one the phone is at (null when not known). `late` is called when the phone answers
      after the list was drawn and another home should show. */
  async function pick(homes, today, late) {
    const settle = (here) => {
      const base = here != null ? here : today;
      const changed = base !== my.base;
      if (changed || !homes.some((x) => x.id === my.home)) { my.base = base; my.home = base; }
      return changed;
    };
    const asked = find(homes);
    let done = false;
    const here = await Promise.race([asked.then((id) => { done = true; return id; }), new Promise((ok) => { setTimeout(ok, WAIT_MS, null); })]);
    settle(here);
    if (!done && late) asked.then((id) => { if (id != null && settle(id)) late(); });
    return { home: my.home, here };
  }
  /** The person tapped a home's button. */
  const choose = (id) => { my.home = id; };

  KH.homePlace = { match, metres, phone, on, setOn, pick, choose, offered: () => handler() != null, NEAR_M };
})();
