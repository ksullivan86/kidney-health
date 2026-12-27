#!/usr/bin/env node
// What Apple made of the TestFlight uploads.
//
// Why: "upload succeeded" only means the file arrived. Apple then checks it, and a build that fails that check never shows in
// TestFlight. Only an email to the account holder says so. Every iPhone build from 0.52.0 to 0.61.0 was lost that way: an App
// Intent description had the word "Siri" in it (error 90626).
//
//   node scripts/asc_uploads.mjs wait BUILD [PLATFORM ...]   waits until Apple has finished with that build. PLATFORM: IOS, TV_OS
//                                                            (IOS when none is given). Exit 1 when one was refused, with Apple's reason
//   node scripts/asc_uploads.mjs list                        the newest uploads and their state
//
// Reads BUNDLE_ID, ASC_KEY_ID, ASC_ISSUER_ID and ASC_KEY_P8 from the environment. It only reads from Apple. It prints build numbers,
// states and Apple's reasons: no name, no address, never the key.
import { createPrivateKey, sign } from 'node:crypto';

const API = 'https://api.appstoreconnect.apple.com';
const b64url = (v) => Buffer.from(v).toString('base64url');

export function token({ keyId, issuerId, privateKey, now = Math.floor(Date.now() / 1000) }) {
  const input = `${b64url(JSON.stringify({ alg: 'ES256', kid: keyId, typ: 'JWT' }))}.${
    b64url(JSON.stringify({ iss: issuerId, iat: now, exp: now + 600, aud: 'appstoreconnect-v1' }))}`;
  const key = createPrivateKey(privateKey.replace(/\\n/g, '\n'));
  return `${input}.${b64url(sign('sha256', Buffer.from(input), { key, dsaEncoding: 'ieee-p1363' }))}`;
}

/** The newest uploads, newest first: [{ build, platform, state, errors }]. */
export async function uploads(get, bundleId) {
  const apps = await get(`/v1/apps?filter[bundleId]=${encodeURIComponent(bundleId)}&limit=5`);
  const app = (apps.data || []).find((d) => d.attributes?.bundleId === bundleId);
  if (!app) throw new Error(`App Store Connect has no app ${bundleId}`);
  const found = await get(`/v1/apps/${app.id}/buildUploads?limit=30&sort=-uploadedDate`);
  return (found.data || []).map(({ attributes: a }) => ({
    build: String(a.cfBundleVersion), platform: a.platform, state: a.state?.state || 'UNKNOWN',
    errors: (a.state?.errors || []).map((e) => `${e.code || ''} ${e.description || ''}`.trim()),
  }));
}

/** Waits for every platform's upload of `build`. 0: Apple took them all. 1: one was refused, or no answer within the time. */
export async function wait(read, build, platforms, { log = console.log, sleep = (ms) => new Promise((r) => { setTimeout(r, ms); }), tries = 50, every = 30000 } = {}) {
  const open = new Set(platforms);
  let refused = 0; let trouble = '';
  for (let i = 0; i < tries && open.size; i += 1) {
    if (i) await sleep(every);
    let all;
    try { all = await read(); trouble = ''; } catch (e) { trouble = e.message; continue; } // a slow moment at Apple is not a refusal
    for (const platform of [...open]) {
      const mine = all.find((u) => u.build === String(build) && u.platform === platform);
      if (mine?.state === 'COMPLETE') { log(`Apple accepted build ${build} (${platform}). It is in TestFlight.`); open.delete(platform); }
      if (mine?.state === 'FAILED') {
        log(`::error::Apple refused build ${build} (${platform}), so nobody gets it: ${mine.errors.join(' / ') || 'no reason given'}`);
        open.delete(platform); refused += 1;
      }
    }
  }
  for (const platform of open) log(`::error::No answer from Apple about build ${build} (${platform}) yet${trouble ? `: ${trouble}` : ''}. Look in App Store Connect.`);
  return refused || open.size ? 1 : 0;
}

async function main([cmd, build, ...platforms]) {
  const env = process.env;
  const get = async (path) => {
    const jwt = token({ keyId: env.ASC_KEY_ID.trim(), issuerId: env.ASC_ISSUER_ID.trim(), privateKey: env.ASC_KEY_P8 }); // short-lived: a new one for each request
    const res = await fetch(API + path, { headers: { Authorization: `Bearer ${jwt}` }, signal: AbortSignal.timeout(30000) });
    if (!res.ok) throw new Error(`App Store Connect answered ${res.status}`);
    return res.json();
  };
  const read = () => uploads(get, env.BUNDLE_ID);
  if (cmd === 'list') {
    for (const u of await read()) console.log(`build ${u.build} (${u.platform}): ${u.state}${u.errors.length ? `: ${u.errors.join(' / ')}` : ''}`);
    return 0;
  }
  if (cmd === 'wait' && /^\d+$/.test(build || '')) return wait(read, build, platforms.length ? platforms : ['IOS']);
  console.error('usage: asc_uploads.mjs list | wait BUILD [PLATFORM ...]');
  return 1;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main(process.argv.slice(2)).then((code) => process.exit(code), (e) => { console.error(`asc_uploads: ${e.message}`); process.exit(1); });
}
