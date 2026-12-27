/* Kidney Diet Log — which location's pantry to open (design note 68).

   A household is the people. A location is a place with its own pantry, such as Home, Lake or an address ("home" in the code). A
   household with several sees one location's pantry at a time. KH.homePlace.pick answers which one:
   * the location the phone is at, when the person turned that on in the iPhone app and someone has saved where the location is;
   * else the main location. A web browser always gets this one: only the iPhone app knows where you are.
   Someone may look into another location's pantry. That changes only what is shown, never where they are: food they log or cook
   comes out of KH.homePlace.mine. What they look at stays until the phone is at another location.

   Where the phone is comes from the app (ios/KidneyHealth/Phone/HomePlace.swift) and is compared here, on the phone. It is never sent,
   kept or logged. The server only has the place of a home, to about 100 m, once someone in the household saved it. No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const NEAR_M = 1000;        // this close to a home is at that home
  const ROUGH_M = 1000;       // a position less exact than this counts only when one home is possible
  const SAVE_M = 500;         // and less exact than this cannot say where a home is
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
    if (!on() || !handler() || homes.length < 2) return Promise.resolve(null);
    if (Date.now() - my.at < FRESH_MS) return Promise.resolve(match(homes, my.here));
    if (!my.asking) {
      my.asking = phone('here').then((got) => {
        my.here = got && got.ok === true && Number.isFinite(got.lat) && Number.isFinite(got.lon) ? got : null;
        my.at = Date.now();
      }).finally(() => { my.asking = null; });
    }
    return my.asking.then(() => match(homes, my.here));
  }

  const mainOf = (homes) => (homes.find((x) => x.main) || homes[0] || { id: null }).id;
  const inTime = (asked) => Promise.race([asked, new Promise((ok) => { setTimeout(ok, WAIT_MS, null); })]);
  /** The homes nobody has saved a place for, when the phone knows where it is and that is none of the others. */
  function unknown(homes) {
    if (!on() || !my.here || my.here.accuracy > SAVE_M || match(homes, my.here) != null) return [];
    return homes.filter((x) => x.lat == null);
  }

  /** { home, base, here }: the home to show, the one to go back to after looking elsewhere, and the one the phone is at (null when
      not known). `late` is called when the phone answers after the list was drawn and another home should show. */
  async function pick(homes, late) {
    const settle = (here) => {
      const base = here != null ? here : mainOf(homes);
      const changed = base !== my.base;
      if (changed || !homes.some((x) => x.id === my.home)) { my.base = base; my.home = base; }
      return changed;
    };
    const asked = find(homes);
    let done = false;
    const here = await inTime(asked.then((id) => { done = true; return id; }));
    settle(here);
    if (!done && late) asked.then((id) => { if (id != null && settle(id)) late(); });
    return { home: my.home, base: my.base, here };
  }
  /** The person tapped a home's button, to look into its pantry. */
  const choose = (id) => { my.home = id; };

  /** Where food comes out of: { homes, home, here }, `home` being where the phone is, else the main one. Null in no household or with one
      home, where there is nothing to say. */
  async function mine() {
    let homes;
    try { homes = (await KH.request('GET', '/api/household/homes', undefined, { noQueue: true })).homes || []; } catch (e) { return null; }
    if (homes.length < 2) return null;
    const here = await inTime(find(homes));
    return { homes, home: here != null ? here : mainOf(homes), here };
  }

  KH.homePlace = { match, metres, phone, on, setOn, pick, choose, mine, unknown, offered: () => handler() != null, NEAR_M, SAVE_M };
})();
