// Saving Profile sends only what the person changed, so targets nobody touched are never cleared.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const source = readFileSync(new URL('../../app/static/js/views/profile.js', import.meta.url), 'utf8');
const start = source.indexOf('  const sameValue =');
const end = source.indexOf('  function setUnsaved', start);
assert.ok(start >= 0 && end > start);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);
const changed = (body, from) => JSON.parse(JSON.stringify(context.changedOnly(body, from)));

const saved = { name: 'Sam', weight_kg: 70, targets: { calories_kcal: 2000, protein_g: { min: 60, max: 90 }, fat_g: null } };

test('nothing changed: nothing is sent, targets included', () => {
  assert.deepEqual(changed(structuredClone(saved), saved), {});
});
test('a new weight leaves every target out', () => {
  assert.deepEqual(changed({ ...saved, weight_kg: 71 }, saved), { weight_kg: 71 });
});
test('a form filled from an empty copy does not clear the targets the server has', () => {
  const empty = { name: '', weight_kg: null, targets: { calories_kcal: null, protein_g: null, fat_g: null } };
  assert.deepEqual(changed({ ...empty, weight_kg: 71 }, empty), { weight_kg: 71 });
});
test('one target set and one cleared are both sent', () => {
  const body = { ...saved, targets: { ...saved.targets, calories_kcal: null, fat_g: { min: 40, max: 70 } } };
  assert.deepEqual(changed(body, saved), { targets: { calories_kcal: null, fat_g: { min: 40, max: 70 } } });
});
test('a form that never loaded is not saved', () => {
  const submit = source.slice(source.indexOf('sheets.onSubmit(profileForm'));
  assert.ok(submit.indexOf('if (!filled)') > 0 && submit.indexOf('if (!filled)') < submit.indexOf('api.saveProfile'));
  assert.ok(submit.includes('changedOnly(formBody(targets), filled)'));
});
