#!/usr/bin/env node
// Runs app/static/js/views/ai_routing.js against a tiny fake page and fake server answers, and prints what happened as
// JSON, so pytest (tests/test_ai_routing_ui.py) can check the behaviour without a browser: the table of features, which
// choices are offered, the warning for every feature that sends something to the cloud, what is sent on Save, and the
// lines a person reads. The helpers the file takes from KH (h, clear, toast) are stand-ins with the contract of js/core.js.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const source = readFileSync(join(ROOT, 'app', 'static', 'js', 'views', 'ai_routing.js'), 'utf8');

class Text { constructor(t) { this.nodeType = 3; this.t = t; } }
class El {
  constructor(tag) { this.nodeType = 1; this.tag = tag; this.attrs = {}; this.children = []; this.handlers = {}; this.textContent = ''; this.disabled = false; this._value = null; }
  setAttribute(k, v) { this.attrs[k] = v; }
  append(...kids) { for (const k of kids) this.children.push(typeof k === 'object' && k && k.nodeType ? k : new Text(String(k))); }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  get value() {
    if (this._value !== null) return this._value;
    if (this.tag === 'select') {
      const opts = this.children.filter((c) => c.tag === 'option');
      const picked = opts.find((o) => o.attrs.selected !== undefined) || opts[0];
      return picked ? picked.attrs.value : '';
    }
    return this.attrs.value ?? '';
  }
  set value(v) { this._value = String(v); }
  get checked() { return this.attrs.checked !== undefined; }
  set checked(v) { if (v) this.attrs.checked = ''; else delete this.attrs.checked; }
  async fire(type) { for (const fn of this.handlers[type] || []) await fn({}); await new Promise((r) => setTimeout(r, 0)); }
}
const h = (tag, attrs, ...kids) => {
  const el = new El(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    el.setAttribute(k, v === true ? '' : String(v));
  }
  const add = (k) => { if (k == null || k === false) return; if (Array.isArray(k)) { k.forEach(add); return; } el.append(k.nodeType ? k : new Text(String(k))); };
  kids.forEach(add);
  return el;
};
const clear = (el) => { el.children = []; return el; };
const text = (el) => (el.nodeType === 3 ? el.t : [el.textContent, ...el.children.map(text)].filter(Boolean).join(' ')).replace(/\s+/g, ' ').trim();
const find = (el, pred, out = []) => { if (el.nodeType === 1) { if (pred(el)) out.push(el); el.children.forEach((c) => find(c, pred, out)); } return out; };

const log = { saved: [], toasts: [], forgot: 0, after: 0, consents: [] };
let consentAnswer = true;
let failSave = null;
const KH = {
  h, clear, toast: (m, k) => log.toasts.push([k, m]),
  ai: {
    forget: () => { log.forgot += 1; }, api: { setRouting: async (b) => { if (failSave) throw failSave; log.saved.push(b); return {}; } },
    askConsent: async (request) => { log.consents.push(request); return consentAnswer; }, // the consent sheet (js/views/ai.js)
  },
};
const context = vm.createContext({ window: { KH }, document: { contains: () => true }, console });
vm.runInContext(source, context, { filename: 'ai_routing.js' });
const R = context.window.KH.aiRouting;

const FEATURES = [
  ['photos', 'Photos (labels and plates)', 'your photos of labels and plates'],
  ['meal_ideas', 'Meal ideas', 'your meal data (stage, targets, today\'s totals and the foods the rules offered)'],
  ['describe', 'Describe a meal', 'the meals you describe in words'],
  ['chat', 'Ask', 'your messages in Ask and the app\'s own numbers the AI looks up'],
];
const PROVIDERS = [
  { id: 1, label: 'OpenAI', host: 'api.openai.com', private: false, role: 'cloud', photos: true, usable: true, locked: true },
  { id: 2, label: 'Ollama', host: 'ollama.lan:11434', private: true, role: 'local', photos: true, usable: true, locked: false },
  { id: 3, label: 'Spare cloud', host: 'api.example.com', private: false, role: null, photos: false, usable: true, locked: false },
];
function data({ routes = {}, locked = {}, roles = { local: 2, cloud: 1 }, providers = PROVIDERS, writable = true, envRole = null, envCloud = false } = {}) {
  const features = FEATURES.map(([feature, label, sends]) => ({ feature, label, sends, route: routes[feature] || 'local', source: 'default', locked_by_env: locked[feature] || null }));
  const role = (r) => (roles[r] ? { id: roles[r], label: 'x', host: 'x', private: r === 'local' } : null);
  return { features, roles: { local: role('local'), cloud: role('cloud') }, providers, env_role: envRole, env_cloud: envCloud, as_before: features.some((f) => f.route === 'any'), writable };
}
const warningsOf = (root) => find(root, (e) => e.attrs.class === 'ai-routing-warnings').map(text).join(' | ');
const label = (feature) => FEATURES.find((f) => f[0] === feature)[1];
const box = (root, feature, role) => find(root, (e) => e.tag === 'input' && e.attrs['aria-label'] === `${label(feature)}: ${role === 'local' ? 'Local AI' : 'Cloud AI'}`)[0];
const tick = async (root, feature, role, on) => { const b = box(root, feature, role); b.checked = on; await b.fire('change'); };
const autoSel = (root, feature) => find(root, (e) => e.tag === 'select' && e.attrs['aria-label'] === `${label(feature)}: Auto uses`)[0];
const setAuto = async (root, feature, route) => { const s = autoSel(root, feature); s.value = route; await s.fire('change'); };
const roleSels = (root) => find(root, (e) => e.tag === 'select' && !e.attrs['aria-label']);
const saveIn = (root) => find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0];
const selects = roleSels;
const options = (sel) => sel.children.filter((c) => c.tag === 'option').map((o) => o.attrs.value + ':' + text(o));
const out = {};

// 1. A routed server: every feature local. Picking cloud for meal ideas shows the warning and sends one change on Save.
{
  const root = R.adminPart(data(), () => { log.after += 1; });
  const [localSel, cloudSel] = selects(root);
  out.routed = {
    header: find(root, (e) => e.tag === 'th' && e.attrs.scope === 'col').map(text),
    rows: find(root, (e) => e.tag === 'th' && e.attrs.scope === 'row').map(text),
    localOptions: options(localSel), cloudOptions: options(cloudSel),
    autoOptions: options(autoSel(root, 'photos')),
    ticks: [box(root, 'photos', 'local').checked, box(root, 'photos', 'cloud').checked],
    asBeforeBanner: text(root).includes('Routing is not set up yet'),
    warningsAtStart: warningsOf(root),
  };
  await setAuto(root, 'meal_ideas', 'cloud');
  out.afterCloud = warningsOf(root);
  const save = find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0];
  await save.fire('click');
  out.saved = log.saved.slice();
  out.afterSave = { forgot: log.forgot, after: log.after, toasts: log.toasts.slice() };
  const fresh = R.adminPart(data(), null);
  await find(fresh, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.nothingChanged = { saved: log.saved.length, message: text(find(fresh, (e) => e.tag === 'p' && e.attrs.role === 'status')[0]) };
}

// 2. A feature pinned to cloud with no cloud AI chosen: the one left-over provider is offered, visibly.
{
  const root = R.adminPart(data({ roles: { local: 2 }, providers: [{ ...PROVIDERS[0], role: null }, PROVIDERS[1]] }), null);
  const cloudSel = selects(root)[1];
  out.noCloudYet = { before: cloudSel.value, warnings: warningsOf(root) };
  await setAuto(root, 'chat', 'cloud');
  out.offered = { cloudValue: cloudSel.value, warnings: warningsOf(root) };
  await find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.offeredSaved = log.saved[log.saved.length - 1];
}

// 3. Local with no local AI, an upgraded server (As before), a locked row, no sign-in.
{
  const noLocal = R.adminPart(data({ roles: {}, providers: [PROVIDERS[0], PROVIDERS[2]] }), null);
  out.noLocal = { warnings: warningsOf(noLocal), localOptions: options(selects(noLocal)[0]), hint: text(noLocal).includes('No shared provider is on a private address yet') };
  const asBefore = R.adminPart(data({ routes: { photos: 'any', meal_ideas: 'any', describe: 'any', chat: 'any' } }), null);
  out.asBefore = {
    banner: text(asBefore).includes('Routing is not set up yet'),
    autoOptions: options(autoSel(asBefore, 'photos')),
    anyEnabled: autoSel(asBefore, 'photos').disabled === false && autoSel(asBefore, 'photos').value === 'any',
    warnings: warningsOf(asBefore),
  };
  const lockedRoot = R.adminPart(data({ locked: { photos: 'AI_ROUTE_PHOTOS' } }), null);
  out.locked = { disabled: box(lockedRoot, 'photos', 'local').disabled && autoSel(lockedRoot, 'photos').disabled, other: box(lockedRoot, 'chat', 'local').disabled, note: text(lockedRoot).includes('take these lines out of that file and restart the server: AI_ROUTE_PHOTOS.') };
  const readonly = R.adminPart(data({ writable: false }), null);
  out.readonly = {
    radio: box(readonly, 'photos', 'local').disabled, select: selects(readonly)[0].disabled,
    save: find(readonly, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].disabled,
    note: text(readonly).includes('AI_ROUTE_PHOTOS'),
  };
  const envRole = R.adminPart(data({ envRole: 'local' }), null);
  out.envRole = { localDisabled: selects(envRole)[0].disabled, cloudDisabled: selects(envRole)[1].disabled, text: text(envRole).includes('AI_PROVIDER_ROLE=local') };
  // Both roles from the environment (AI_PROVIDER_ROLE=local and AI_CLOUD_PROVIDER): neither can be changed, and the cloud one names its variable.
  const bothEnv = R.adminPart(data({ envRole: 'local', envCloud: true }), null);
  out.envBoth = {
    localDisabled: selects(bothEnv)[0].disabled, cloudDisabled: selects(bothEnv)[1].disabled,
    cloudSelected: selects(bothEnv)[1].value, cloudText: text(bothEnv).includes('The server\'s own cloud provider (AI_CLOUD_PROVIDER)'),
  };
  // A cloud-only server (AI_CLOUD_PROVIDER without a local AI): the local choice is still free, the cloud one is fixed.
  const cloudOnly = R.adminPart(data({ envCloud: true, roles: { cloud: 1 }, providers: [PROVIDERS[0], PROVIDERS[1]] }), null);
  out.envCloudOnly = { localDisabled: selects(cloudOnly)[0].disabled, cloudDisabled: selects(cloudOnly)[1].disabled };
  // Save never sends a role the environment fixes, even if the select could have been changed.
  await setAuto(bothEnv, 'chat', 'cloud');
  await find(bothEnv, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.envBothSaved = log.saved[log.saved.length - 1];
}

// 4. A refused save shows the server's words and keeps the form.
{
  const root = R.adminPart(data(), null);
  await tick(root, 'photos', 'local', false);
  await tick(root, 'photos', 'cloud', false);
  failSave = Object.assign(new Error('x'), { detail: 'not a private host' });
  await find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  failSave = null;
  out.refused = text(find(root, (e) => e.attrs.role === 'alert')[0]);
}

// 5. What a person reads.
{
  const routing = { mode: 'routed', features: [
    { feature: 'photos', label: 'Photos (labels and plates)', text: 'Runs on your local AI (ollama.lan:11434).' },
    { feature: 'chat', label: 'Ask', text: 'Runs on OpenAI (api.openai.com), a cloud AI outside your network.' },
    { feature: 'describe', label: 'Describe a meal', text: 'Switched off by your admin.' },
  ] };
  out.person = { lines: text(R.personLines(routing)), none: R.personLines(null), before: text(R.personLines({ ...routing, mode: 'as_before' })) };
}

// 6. Lab report photos are local or off only: the row offers those two choices and nothing else, and says so.
{
  const withLabs = data();
  withLabs.features.push({ feature: 'labs', label: 'Lab report photos', sends: 'your photos of lab reports', route: 'local', source: 'default', locked_by_env: null, allowed: ['local', 'off'] });
  FEATURES.push(['labs', 'Lab report photos', 'your photos of lab reports']);
  const root = R.adminPart(withLabs, null);
  const row = find(root, (e) => e.tag === 'tr' && find(e, (x) => x.tag === 'th' && x.attrs.scope === 'row' && text(x).startsWith('Lab report photos')).length)[0];
  out.labs = {
    radios: find(row, (e) => e.tag === 'input').map((e) => e.attrs['aria-label']),
    auto: text(find(row, (e) => e.attrs.class === 'ai-route-auto')[0]),
    cells: find(row, (e) => e.tag === 'td').length,
    notOffered: find(row, (e) => e.attrs.class === 'ai-route-na').map(text),
    hint: text(find(row, (e) => e.tag === 'th')[0]),
    intro: text(root).includes('Lab report photos can only be local or off'),
    cloudWarning: warningsOf(root),
  };
  await tick(root, 'labs', 'local', false);
  await find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.labsSaved = log.saved[log.saved.length - 1];
}

// 7. Local, then cloud (privacy tier 3): offered only where the server allows it, with the one-line rule; a warning says what goes to the cloud and when.
{
  const ROUTES4 = ['local', 'cloud', 'off', 'any'];
  const withAllowed = (d) => {
    d.features = d.features.map((f) => ({ ...f, allowed: f.feature === 'labs' ? ['local', 'off'] : f.feature === 'chat' ? ROUTES4 : [...ROUTES4, 'local_then_cloud'] }));
    return d;
  };
  const root = R.adminPart(withAllowed(data()), null);
  const rowOf = (name) => find(root, (e) => e.tag === 'tr' && find(e, (x) => x.tag === 'th' && x.attrs.scope === 'row' && text(x).startsWith(name)).length)[0];
  out.fallback = {
    meal: options(autoSel(root, 'meal_ideas')),
    ask: options(autoSel(root, 'chat')),
    labsNotOffered: find(rowOf('Lab report photos'), (e) => e.attrs.class === 'ai-route-na').map(text),
    rule: text(find(root, (e) => e.attrs.class === 'hint ai-route-rule')[1]),
    atStart: warningsOf(root),
  };
  await setAuto(root, 'meal_ideas', 'local_then_cloud');
  out.fallbackChosen = warningsOf(root);
  await find(root, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.fallbackSaved = log.saved[log.saved.length - 1];

  // Both roles must be held: with no cloud AI chosen it works as local (nothing leaves), with no local AI it is off.
  const noCloud = R.adminPart(withAllowed(data({ roles: { local: 2 }, providers: [PROVIDERS[1]], routes: { photos: 'local_then_cloud' } })), null);
  const noLocal = R.adminPart(withAllowed(data({ roles: { cloud: 1 }, providers: [PROVIDERS[0]], routes: { describe: 'local_then_cloud' } })), null);
  out.fallbackRoles = { noCloud: warningsOf(noCloud), noLocal: warningsOf(noLocal) };

  // The only spare provider is offered as the cloud AI when a feature is set to local, then cloud.
  const spare = R.adminPart(withAllowed(data({ roles: { local: 2 }, providers: [{ ...PROVIDERS[0], role: null }, PROVIDERS[1]] })), null);
  await setAuto(spare, 'photos', 'local_then_cloud');
  await find(spare, (e) => e.tag === 'button' && text(e) === 'Save routing')[0].fire('click');
  out.fallbackOffered = log.saved[log.saved.length - 1];

  // A server that does not send "allowed" (or allows nothing more) offers no "Local, then cloud".
  out.noFallbackColumn = options(autoSel(R.adminPart(data(), null), 'meal_ideas'));
}

// 8. Settings → AI features: a person who has not agreed to the cloud AI of a "local, then cloud" feature can agree later.
{
  const request = { provider_id: 1, provider_label: 'OpenAI', host: 'api.openai.com', purpose: 'text', as_fallback: true, rule: 'The cloud AI is asked only if ...' };
  const fallback = (given) => ({ runs_on: { host: 'api.openai.com' }, rule: 'x', given, request });
  const routing = { mode: 'routed', features: [
    { feature: 'meal_ideas', label: 'Meal ideas', text: 'Runs on your local AI (ollama.lan:11434); if its answer fails the app\'s checks, on the cloud AI (api.openai.com).', fallback: fallback(false) },
    { feature: 'photos', label: 'Photos (labels and plates)', text: 'Runs on your local AI (ollama.lan:11434); if its answer fails the app\'s checks, on the cloud AI (api.openai.com).', fallback: fallback(true) },
    { feature: 'chat', label: 'Ask', text: 'Runs on your local AI (ollama.lan:11434).', fallback: null },
  ] };
  const root = R.personLines(routing);
  const items = find(root, (e) => e.tag === 'li');
  const buttons = find(root, (e) => e.tag === 'button');
  const before = items.map(text);
  consentAnswer = false; // the sheet is closed without agreeing: nothing changes
  await buttons[0].fire('click');
  const declined = { hidden: buttons[0].attrs.hidden, line: text(items[0]) };
  consentAnswer = true;
  await buttons[0].fire('click');
  out.agreeLater = {
    buttonCount: buttons.length, button: text(buttons[0]), before, declined,
    asked: log.consents.map((r) => [r.provider_id, r.host, r.purpose, r.as_fallback]),
    after: { hidden: buttons[0].hidden, line: text(items[0]) },
  };
}

// 9. The ticks (owner, 2026-12-20): which AIs each feature may use. Unticking Cloud keeps a feature off the cloud for everyone.
{
  let root = R.adminPart(data(), null);
  await tick(root, 'describe', 'cloud', false);
  out.allowOneAuto = text(find(root, (e) => e.tag === 'tr' && find(e, (x) => x.attrs.scope === 'row' && text(x).startsWith('Describe a meal')).length)[0]);
  await tick(root, 'chat', 'local', false); // Ask was local: with only Cloud ticked it uses the cloud
  out.allowWarn = warningsOf(root);
  await saveIn(root).fire('click');
  out.allowSaved = log.saved[log.saved.length - 1];
  root = R.adminPart(data(), null);
  await find(root, (e) => e.tag === 'button' && e.attrs['data-route-all'] === 'Local only')[0].fire('click');
  out.allLocal = { said: text(find(root, (e) => e.attrs.class === 'hint ai-route-all-said')[0]) };
  await saveIn(root).fire('click');
  out.allLocal.saved = log.saved[log.saved.length - 1];
  // A feature that already may use only the local AI starts with Cloud unticked and Auto as Local, and sends nothing until changed.
  const d = data();
  d.features[0].may_use = ['local'];
  root = R.adminPart(d, null);
  out.startLocal = { ticks: [box(root, 'photos', 'local').checked, box(root, 'photos', 'cloud').checked], auto: !!autoSel(root, 'photos') };
  await tick(root, 'photos', 'cloud', true);
  await saveIn(root).fire('click');
  out.startLocal.saved = log.saved[log.saved.length - 1];
}

console.log(JSON.stringify(out));
