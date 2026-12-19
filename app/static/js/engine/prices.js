/* Kidney Diet Log — price rules (twin of app/prices.py, design note 53 step 3).

   Cleaning a name or a store, a printed price in cents, an amount in g, ml or pieces (pounds, ounces, kilograms and litres are
   turned into grams or millilitres), a day, the price of 100 g or one piece, and the last price of each food.
   Parity: tests/data/prices_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const LIMITS = { name: 120, store: 60, items: 100, price: 100000, amount: 100000, keep: 5000 };
  const OLDEST = '2000-01-01';
  const FACTOR = { g: 1, kg: 1000, lb: 453.59237, oz: 28.349523125, ml: 1, l: 1000, pcs: 1 };
  const BASE = { kg: 'g', lb: 'g', oz: 'g', l: 'ml' };

  const round2 = (x) => Math.round(x * 100) / 100;
  const isControl = (ch) => { const c = ch.codePointAt(0); return c < 32 || (c >= 127 && c <= 159); };

  // Python's str.split() with no argument: runs of whitespace, as Python counts it.
  const PY_SPACE = /[\s\u001c-\u001f\u0085]+/;

  function cleanText(value, limit) {
    if (typeof value !== 'string') return null;
    const text = Array.from(value).filter((ch) => !isControl(ch)).join('').split(PY_SPACE).filter(Boolean).join(' ');
    const cut = Array.from(text).slice(0, limit).join('').trim();
    return cut || null;
  }

  function toCents(price) {
    if (typeof price !== 'number' || !Number.isFinite(price) || price < 0 || price > LIMITS.price) return null;
    return Math.floor(price * 100 + 0.5);
  }

  function toAmount(amount, unit) {
    if (amount == null || unit == null || typeof amount !== 'number') return [null, null];
    const u = String(unit).toLowerCase();
    const f = Object.prototype.hasOwnProperty.call(FACTOR, u) ? FACTOR[u] : undefined;
    if (f === undefined || !Number.isFinite(amount) || amount <= 0) return [null, null];
    const value = round2(amount * f);
    if (value <= 0 || value > LIMITS.amount) return [null, null];
    return [value, BASE[u] || u];
  }

  function cleanDay(value, today) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
    const [y, m, d] = value.split('-').map(Number);
    const t = new Date(Date.UTC(y, m - 1, d));
    if (y < 1 || t.getUTCFullYear() !== y || t.getUTCMonth() !== m - 1 || t.getUTCDate() !== d) return null;
    const [ty, tm, td] = today.split('-').map(Number);
    const tomorrow = new Date(Date.UTC(ty, tm - 1, td + 1));
    if (value < OLDEST || t > tomorrow) return null;
    return value;
  }

  function perUnit(cents, amount, unit) {
    if (amount == null || unit == null || !(amount > 0)) return null;
    const per = unit === 'pcs' ? 1 : 100;
    return { cents: Math.floor((cents * per) / amount + 0.5), per: unit === 'pcs' ? '1' : '100', unit };
  }

  function latest(rows) {
    const out = {};
    for (const row of rows) {
      if (row.food_id == null) continue;
      const have = out[row.food_id];
      if (!have || row.bought_on > have.bought_on || (row.bought_on === have.bought_on && row.id > have.id)) out[row.food_id] = row;
    }
    return out;
  }

  // "$3.49" for the screens; cents are whole numbers, so this never rounds.
  const money = (cents) => (cents == null ? '' : `$${(cents / 100).toFixed(2)}`);

  KH.priceRules = { LIMITS, OLDEST, cleanText, toCents, toAmount, cleanDay, perUnit, latest, money };
})();
