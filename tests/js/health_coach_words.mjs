// Feed Me says "Health coach" where Kidney Health says "Care team" (owner, 2026-12-20). js/core.js keeps the rules (KH.ui.TEAM_WORDS)
// and main.js rewords the page with them. This loads the scripts twice, once per edition, and checks the sentences the screens use.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const STATIC = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'app', 'static');

function load(edition) {
  const noop = new Proxy(function () {}, {
    get: (t, k) => (k === Symbol.toPrimitive ? () => '' : k === Symbol.iterator ? function* () {} : k === 'length' ? 0 : noop),
    apply: () => noop, construct: () => noop,
  });
  const context = vm.createContext({ console, URL, URLSearchParams, setTimeout, clearTimeout, setInterval, clearInterval, TextEncoder, TextDecoder, crypto });
  Object.assign(context, { document: noop, navigator: { userAgent: 'node', onLine: true }, location: new URL('http://localhost/?mock=1'),
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} } });
  vm.runInContext('globalThis.window = globalThis; window.matchMedia = () => ({ matches: false, addEventListener() {} }); window.addEventListener = () => {};', context);
  const html = readFileSync(join(STATIC, 'index.html'), 'utf8');
  const scripts = [...html.matchAll(/<script[^>]*\ssrc="([^"]+)"/g)].map((m) => m[1]).filter((src) => /^js\/(engine\/|core\.js$)/.test(src));
  for (const rel of scripts) {
    let code = readFileSync(join(STATIC, rel), 'utf8');
    if (rel === 'js/engine/brand.js') code = code.replace(/edition: '\w+'/, `edition: '${edition}'`);
    vm.runInContext(code, context, { filename: rel });
  }
  return vm.runInContext('globalThis.KH', context);
}

let checks = 0;
const ok = (fn) => { fn(); checks += 1; };

const kidney = load('kidney');
ok(() => assert.equal(kidney.ui.TEAM_WORDS.length, 0, 'Kidney Health keeps "Care team"'));

const general = load('general');
const say = (text) => general.ui.reword(text, general.ui.TEAM_WORDS);
for (const [before, after] of [
  ['Care team', 'Health coach'],
  ['Open Care team', 'Open Health coach'],
  ['Care teams you are on', 'People you coach'],
  ['Notes are messages from people on your Care team.', 'Notes are messages from your health coaches.'],
  ['Write or change a note for someone whose Care team you are on', 'Write or change a note for someone you coach'],
  ['Your Care team is family, a caregiver or a dietitian', 'Your health coaches are family, a caregiver or a dietitian'],
  ['The Care team is off on this server.', 'Health coaches are off on this server.'],
  ["Change who is on your Care team, and what they may see", "Change who is among your health coaches, and what they may see"],
  ['Notes from the Care team are turned off on this server', 'Notes from your health coaches are turned off on this server'],
  ['3 new notes from your Care team', '3 new notes from your health coach'],
  ['1 suggestion from your Care team', '1 suggestion from your health coach'],
  ['Settings → Care team', 'Settings → Health coach'],
  ['contact your care team or get urgent help.', 'contact your doctor or get urgent help.'],
  ['A record for you and your care team.', 'A record for you and your doctor.'],
  ['Nothing about a team here.', 'Nothing about a team here.'],
  ['Lee wants to add you to their Care team and share their food log', 'Lee wants to add you as their health coach and share their food log'],
  ['Add someone who already has an account here to your Care team', 'Add someone who already has an account here as your health coach'],
  ['Remove Lee from your Care team? They can no longer see any of your data.', 'Remove Lee as your health coach? They can no longer see any of your data.'],
  ["You are not on anyone's Care team yet.", "You are not anyone's health coach yet."],
  ["Leave Lee Ray's Care team?", "Stop being Lee Ray's health coach?"],
  ["You left Lee's Care team", "You are no longer Lee's health coach"],
  ["You joined Lee's Care team as a Viewer", "You are now Lee's health coach as a Viewer"],
  ['Your Care team has 5 people, the most allowed.', 'You have 5 health coaches, the most allowed.'],
  ['End your whole Care team, its links and invites, and every Care team you are on?', 'Remove all your health coaches, their links and invites, and stop coaching others?'],
  ["End Lee's whole Care team, its links and invites, and every Care team they are on?", "Remove all of Lee's health coaches, their links and invites, and stop them coaching others?"],
  ['End Care team', 'End health coaching'],
  ['Care team ended for Lee', 'Health coaching ended for Lee'],
  ['Change what they see or remove them from your Care team', 'Change what they see or remove them as your health coach'],
  ['A person can make someone on their Care team a helper', 'A person can make someone among their health coaches a helper'],
]) ok(() => assert.equal(say(before), after));
ok(() => assert.equal(say(say('your Care team')), 'your health coach', 'rewording twice changes nothing more'));

console.log(`health coach words: ${checks} checks passed`);
