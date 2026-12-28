/* Kidney Diet Log — the peptide log's fixed lists and small sums (design note 65; twin of app/peptides.py and app/models.py).

   It records; it does not advise: no calculator, no mixing, no suggested amount or schedule, no estimated level.
   Parity: tests/data/peptide_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const LIMITS = { max_name: 80, max_amount: 100000, max_per_day: 30, max_names: 100, max_every_days: 365, max_note: 200 };
  const UNITS = ['mcg', 'mg', 'mL', 'IU', 'units', 'sprays', 'tablets'];
  const SITES = [['', ''], ['abdomen_left', 'Left belly'], ['abdomen_right', 'Right belly'], ['thigh_left', 'Left thigh'], ['thigh_right', 'Right thigh'],
    ['arm_left', 'Left upper arm'], ['arm_right', 'Right upper arm'], ['hip_left', 'Left hip or buttock'], ['hip_right', 'Right hip or buttock'],
    ['nose', 'Nose'], ['mouth', 'By mouth'], ['skin', 'On the skin'], ['other', 'Somewhere else']];
  const SITE_NAMES = Object.fromEntries(SITES);
  const NOT_FOR_INSULIN = 'this log is not for insulin';
  // Insulins by name and by brand (app/models.py INSULIN_NAME), so that no insulin amount gets in through this log.
  const INSULIN_NAME = new RegExp('insulin|humalog|novolog|novorapid|lantus|tresiba|levemir|toujeo|basaglar|semglee|rezvoglar|apidra|fiasp|lyumjev|admelog|humulin|'
    + 'novolin|afrezza|soliqua|suliqua|xultophy|lispro|aspart|glargine|glulisine|degludec|detemir|icodec', 'i');

  const round4 = (x) => Math.max(0.0001, Math.floor(Number(x) * 10000 + 0.5) / 10000); // app/peptides.py round4
  const keyOf = (name) => name.toLowerCase();
  /** Oldest first: by date, then time (no time last), then entry order. */
  const compareRows = (a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0) || Number(a.time == null) - Number(b.time == null)
    || (a.time < b.time ? -1 : a.time > b.time ? 1 : 0) || a.id - b.id;
  const rowToLog = (r) => ({ id: r.id, date: r.date, time: r.time, name: r.name, amount: r.amount, unit: r.unit, site: r.site, site_label: SITE_NAMES[r.site] || '',
    note: r.note, created_at: r.created_at });
  /** Every peptide in `rows` (sorted), the last logged first. `every`: { name in lower case: days }, `remind`: { name in lower case: HH:MM }. */
  function summaries(rows, every, addDays, remind = {}) {
    const out = new Map();
    for (const r of rows) {
      const k = keyOf(r.name);
      const p = out.get(k) || { name: '', count: 0, first: r.date };
      out.set(k, Object.assign(p, { name: r.name, count: p.count + 1, last: r.date, last_amount: r.amount, last_unit: r.unit, last_site: r.site }));
    }
    for (const [k, p] of out) {
      p.every_days = every[k] || null;
      p.remind_at = (p.every_days && remind[k]) || null;
      p.next = p.every_days ? addDays(p.last, p.every_days) : null;
    }
    return [...out.values()].sort((a, b) => (a.last < b.last ? 1 : a.last > b.last ? -1 : keyOf(a.name) < keyOf(b.name) ? -1 : 1));
  }
  /** What the person logged before, newest first: each name, amount and unit once, exactly as they typed it. A place is not part of it. */
  function earlier(logs, max) {
    const out = new Map();
    for (const r of [...logs].sort(compareRows).reverse()) {
      const k = JSON.stringify([keyOf(r.name), r.amount, r.unit]);
      if (!out.has(k)) out.set(k, { name: r.name, amount: r.amount, unit: r.unit, date: r.date });
    }
    return [...out.values()].slice(0, max);
  }
  /** "2.5 mg", as typed. */
  const amountText = (amount, unit) => `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 4 }).format(amount)} ${unit}`;

  KH.peptideRules = { LIMITS, UNITS, SITES, SITE_NAMES, NOT_FOR_INSULIN, INSULIN_NAME, round4, keyOf, compareRows, rowToLog, summaries, earlier, amountText };
})();
