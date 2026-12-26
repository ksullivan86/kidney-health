// js/views/pics.js: a photo is kept at once in the photo's own panel, and only with Save in the item's form.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { makePage, settle } from './fake_page.mjs';

const source = fs.readFileSync(new URL('../../app/static/js/views/pics.js', import.meta.url), 'utf8');

function setup(answer) {
  const page = makePage();
  const asked = [];
  const KH = { h: page.h, s: page.h, clear: page.clear, state: { user: { id: 1 } }, off: { safeHttpsUrl: () => null },
    mealPhoto: { url: (jpeg) => `blob:${jpeg}`, prepare: async (file) => file.jpeg },
    confirm: { inline: (host, trigger, opts) => opts.onConfirm() },
    request: async (method, path, body) => { asked.push([method, path, body]); return answer(method, path, body); } };
  new Function('window', 'document', 'URL', source)({ KH }, { hidden: false }, { revokeObjectURL() {} });
  const inputs = (el) => page.find(el, (x) => x.tag === 'input');
  const pick = async (el, jpeg) => { const [camera] = inputs(el); camera.files = [{ jpeg }]; camera.fire('change'); await settle(); };
  const tap = async (el, text) => { page.button(el, text).click(); await settle(); };
  return { page, KH, asked, pick, tap };
}

test('pictures drawn together are one request, and one is asked for once', async () => {
  const { KH, asked } = setup(() => ({ photos: { aa: 'A', bb: 'B' } }));
  const pics = [KH.pics.img('aa'), KH.pics.img('bb'), KH.pics.img('aa')];
  await settle(); await settle();
  assert.deepEqual(asked.map((a) => a[1]), ['/api/pantry/photos?ids=aa,bb']);
  assert.deepEqual(pics.map((p) => p.hidden), [false, false, false]);
});

test('in its own panel a photo is saved at once, and can be removed', async () => {
  const { KH, pick, tap } = setup(() => ({ photos: {} }));
  const sent = [];
  const photo = KH.pics.editor({ name: () => 'Oats', photo: null, save: async (jpeg) => { sent.push(jpeg); return jpeg && { id: 'aa', source: 'own', url: null }; } });
  await pick(photo.el, 'one');
  await tap(photo.el, 'Remove photo');
  assert.deepEqual(sent, ['one', null]);
  assert.match(photo.el.textContent, /No photo/);
});

test('a photo that could not be saved says so and the old one stays', async () => {
  const { KH, pick } = setup(() => ({ photos: {} }));
  const photo = KH.pics.editor({ name: () => 'Oats', photo: { id: 'aa', source: 'own', url: null }, save: async () => { throw new Error('No room.'); } });
  await pick(photo.el, 'one');
  assert.match(photo.el.textContent, /No room\./);
  assert.match(photo.el.textContent, /Retake/);
});

test('in a form nothing is sent before Save', async () => {
  const { KH, pick, tap } = setup(() => ({ photos: {} }));
  const sent = [];
  const send = async (jpeg) => { sent.push(jpeg); };
  const own = { id: 'aa', source: 'own', url: null };
  const untouched = KH.pics.editor({ name: () => 'Oats', photo: own });
  await untouched.keep(send);
  const retaken = KH.pics.editor({ name: () => 'Oats', photo: own });
  await pick(retaken.el, 'one'); await pick(retaken.el, 'two');
  assert.deepEqual(sent, []);
  await retaken.keep(send);
  const undone = KH.pics.editor({ name: () => 'Oats', photo: own });
  await pick(undone.el, 'three'); await tap(undone.el, 'Remove photo'); // the new one goes; the item's own is still there
  await undone.keep(send);
  const removed = KH.pics.editor({ name: () => 'Oats', photo: own });
  await tap(removed.el, 'Remove photo');
  await removed.keep(send);
  assert.deepEqual(sent, ['two', null]);
});

test('a scanned food is asked about once, and only when it has a barcode and no photo', async () => {
  const { KH, asked } = setup((method, path) => (path.endsWith('/foods') ? { foods: [{ food_id: 3, photo: 'aa' }] } : { found: 0 }));
  for (const food of [null, { id: 1 }, { id: 2, gtin: '1' }, { id: 2, gtin: '1' }, { id: 3, gtin: '2' }]) await KH.pics.findFood(food);
  assert.deepEqual(asked.filter((a) => a[0] === 'POST').map((a) => a[2]), [{ food_id: 2 }]);
});
