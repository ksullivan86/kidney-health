/* Kidney Diet Log — Settings → Siri, in the iPhone app only (owner, 2026-12-26: "yes i want hands free shortcuts"; design note 67).

   What to say, because nobody finds it otherwise. The phrases are the ones in ios/KidneyHealth/Phone/AppShortcuts.swift
   (tests/test_voice.py checks each). {app} is the app's name, which Apple asks for in every phrase. Text only. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h } = KH;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE);

  const HANDS_FREE = [
    { say: "Log food in {app}", then: 'Siri asks what you had. Answer in one go, such as "two eggs and a cup of coffee for breakfast".' },
    { say: "Log coffee in {app}", then: 'Works in one sentence for foods you log often and for your saved meals.' },
    { say: "Log my usual breakfast in {app}", then: 'Logs the breakfast you have most often. Siri reads it out and asks first.' },
    { say: "Log my planned lunch in {app}", then: 'Marks what you planned as eaten.' },
    { say: "What's left today in {app}", then: 'Says what is left of your targets, and what is next on your plan.' },
    { say: "How much protein do I have left in {app}", then: 'Works for each nutrient the app tracks, such as sodium or carbs.' },
    { say: "Log a glass of water in {app}", then: 'Or half a glass, a large glass or a bottle.' },
    { say: "Log my weight in {app}", then: 'Siri asks for the number.' },
    { say: "Log my blood pressure in {app}", then: 'Answer like "120 over 80".' },
    { say: "Add to my shopping list in {app}", then: 'Then say one thing or several.' },
    { say: "Undo that in {app}", then: 'Takes back the last thing Siri saved. It asks first.' },
  ];
  const CAMERA = [
    { say: "Scan my food in {app}" }, { say: "Photo of my meal in {app}" }, { say: "Add this receipt to {app}" }, { say: "Add this recipe to {app}" },
    { say: "Add this to my pantry in {app}" },
  ];
  const words = (p) => `“${p.say.replace('{app}', KH.brand.name)}”`;
  const list = (rows, id) => h('ul', { class: 'list', id }, rows.map((p) => h('li', {}, h('span', { class: 'row-title' }, words(p)), p.then ? h('p', { class: 'hint' }, p.then) : null)));

  function render() {
    const sec = $('#set-siri');
    if (!sec) return;
    sec.hidden = !DEVICE;
    if (!DEVICE) return;
    $('#set-siri-body').replaceChildren(
      h('p', {}, 'Log food and ask about your day without touching the phone. There is nothing to set up. Always say the app\'s name.'),
      list(HANDS_FREE, 'set-siri-free'),
      h('p', { class: 'hint' }, 'Siri says back what it saved. When it is not sure which food or how much, it asks. It uses your own foods first, then USDA when that is on. No AI is used.'),
      h('p', { class: 'hint' }, 'Logging works while the phone is locked. To hear what is in your log, unlock the phone first. With the Face ID lock on in this app, Siri logs but never reads your log out.'),
      h('h3', { class: 'settings-subtitle' }, 'These open the camera'),
      list(CAMERA, 'set-siri-camera'));
  }
  KH.siri = { render, HANDS_FREE, CAMERA };
})();
