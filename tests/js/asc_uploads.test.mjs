/* The TestFlight workflow's wait for Apple's answer (scripts/asc_uploads.mjs). No network. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { uploads, wait } from '../../scripts/asc_uploads.mjs';

const quiet = () => { const said = []; return { said, opts: { log: (t) => said.push(t), sleep: async () => {}, tries: 3 } }; };
const up = (build, platform, state, errors = []) => ({ build, platform, state, errors });

test('an accepted build ends well, after Apple took its time', async () => {
  const answers = [[], [up('57', 'IOS', 'PROCESSING')], [up('57', 'IOS', 'COMPLETE')]];
  const { opts } = quiet();
  assert.equal(await wait(async () => answers.shift(), 57, ['IOS'], opts), 0);
});

test('a refused build fails and shows the reason', async () => {
  const { said, opts } = quiet();
  assert.equal(await wait(async () => [up('57', 'TV_OS', 'COMPLETE'), up('57', 'IOS', 'FAILED', ['90626 Invalid Siri Support'])], 57, ['IOS', 'TV_OS'], opts), 1);
  assert.ok(said.some((t) => t.startsWith('::error::') && t.includes('90626 Invalid Siri Support')));
});

test('no answer is not a pass, and another build is not this one', async () => {
  const { said, opts } = quiet();
  assert.equal(await wait(async () => [up('56', 'IOS', 'COMPLETE')], 57, ['IOS'], opts), 1);
  assert.match(said[0], /No answer/);
  assert.equal(await wait(async () => { throw new Error('App Store Connect answered 500'); }, 57, ['IOS'], opts), 1);
});

test("Apple's answer is read as it sends it", async () => {
  const get = async (path) => (path.startsWith('/v1/apps?')
    ? { data: [{ id: '1', attributes: { bundleId: 'app.x' } }] }
    : { data: [{ attributes: { cfBundleVersion: '56', platform: 'IOS', state: { state: 'FAILED', errors: [{ code: '90626', description: 'no' }] } } }] });
  assert.deepEqual(await uploads(get, 'app.x'), [up('56', 'IOS', 'FAILED', ['90626 no'])]);
  await assert.rejects(uploads(async () => ({ data: [] }), 'app.x'), /no app/);
});
