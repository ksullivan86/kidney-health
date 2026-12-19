/* Kidney Diet Log — "On this page": a row of chips under the header that jumps to each part of a long screen (owner, 2026-12-14:
   "examine the navigation and UI and make any changes that would improve the user experience"). Today, Plan, Kitchen, Trends and Profile are
   several screens long on a phone; the row stays in reach while the page scrolls.

   * One <nav class="jumpbar"> per view, built here as the view's first child after its <h1>. PARTS lists each view's chips: a
     short label and the element it jumps to. A part that is not there, or is hidden, has no chip; the row is hidden with fewer
     than three chips.
   * A tap scrolls the part to just under the header and the row, and moves focus to it, so a screen reader starts there. With
     "reduce motion" the page jumps without a glide.
   * The chips follow the page: a debounced MutationObserver redraws them when a part appears or goes.

   Text only, built with h(). No data is read or stored. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear } = KH;

  const PARTS = {
    today: [['Status', '#status-heading'], ['Meal ideas', '#guidance-today'], ['Meals', '#meals'], ['Symptoms', '#symptoms-today'],
      ['Weight & BP', '#body-today'], ['Last 7 days', '#week-strip']],
    plan: [['Suggestions', '#plan-suggestions'], ['This week', '#week-label'], ['Meals & combos', '#saved-meals-heading']],
    kitchen: [['Pantry', '#kitchen-pantry-h'], ['Recipes', '#kitchen-recipes-h'], ['Shopping', '#lists-h'], ['From the plan', '#shopping-heading']],
    trends: [['Insights', '#guidance-period'], ['Summary', '#period-summary'], ['Symptoms', '#symptoms-trends'], ['Weight & BP', '#body-trends'],
      ['Activity', '#activity-trends'], ['Charts', '#view-trends [id^="chart-h-"]']],
    profile: [['About you', '#pf-about-h'], [KH.brand && KH.brand.edition === 'general' ? 'Diabetes' : 'Kidneys', '#pf-kidney-h'], ['Tests', '#pf-labs-h'], ['Targets', '#pf-targets-h'],
      ['Care team', '#profile-care'], ['Settings', '#profile-settings-heading']],
  };
  const MIN_CHIPS = 3;
  const GAP = 8;

  const shown = (el) => !!el && !el.hidden && el.getClientRects().length > 0;
  const calm = () => { try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; } };

  function jump(bar, target) {
    const top = $('.topbar');
    const under = (top ? top.getBoundingClientRect().bottom : 0) + bar.getBoundingClientRect().height + GAP;
    const y = target.getBoundingClientRect().top + window.scrollY - under;
    window.scrollTo({ top: Math.max(0, y), behavior: calm() ? 'auto' : 'smooth' });
    if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
    target.focus({ preventScroll: true });
  }

  function draw(view, bar, parts) {
    const found = parts.map(([label, sel]) => [label, $(sel)]).filter(([, el]) => shown(el));
    const key = found.map(([label]) => label).join('|');
    if (bar.dataset.parts === key) return;
    bar.dataset.parts = key;
    const list = clear($('ul', bar));
    for (const [label, sel] of parts) {
      if (!found.some(([l]) => l === label)) continue;
      const chip = h('button', { class: 'chip nav-chip', type: 'button' }, label);
      chip.addEventListener('click', () => { const el = $(sel); if (shown(el)) jump(bar, el); });
      list.append(h('li', {}, chip));
    }
    bar.hidden = found.length < MIN_CHIPS;
  }

  function setup(name, parts) {
    const view = $(`#view-${name}`);
    if (!view) return;
    const bar = h('nav', { class: 'jumpbar', id: `jumpbar-${name}`, 'aria-label': 'On this page', hidden: true }, h('ul', { class: 'jumpbar-list', role: 'list' }));
    const first = $('h1', view);
    if (first) first.after(bar); else view.prepend(bar);
    let timer = null;
    const later = () => {
      if (timer) return;
      timer = setTimeout(() => { timer = null; if (!view.hidden) draw(view, bar, parts); }, 200);
    };
    new MutationObserver(later).observe(view, { attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true });
    later();
  }

  // The row sticks just under the header, whose height changes with the screen's width (the tabs join it on a wide screen).
  function measure() {
    const top = $('.topbar');
    if (top) document.documentElement.style.setProperty('--topbar-h', `${Math.round(top.getBoundingClientRect().height)}px`);
  }
  measure();
  window.addEventListener('resize', measure);

  for (const [name, parts] of Object.entries(PARTS)) setup(name, parts);
  KH.jumpbar = { PARTS };
})();
