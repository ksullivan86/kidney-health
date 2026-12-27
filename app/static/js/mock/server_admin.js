/* Kidney Diet Log — device mode only: is this person an admin of the paired server (owner, 2026-12-26: "i also dont see the admin
   settings in my app")? Then the app shows the Server administration button (js/views/settings.js), which opens the server's own page.
   Only `about`'s `person.admin` says so (js/mock/server_api.js). The address of the server that said it is kept on this device, so the
   button stays while the server can't be reached. It is a hint for the screen and nothing more: the server checks the role itself. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.serverApi) return;
  const S = M.serverApi;
  const KEY = 'kh-server-admin';
  let admin = false;
  const listeners = new Set();

  function read() {
    const k = S.status();
    if (!k) return admin; // being asked again: as before
    try {
      if (!k.about && ['offline', 'error'].includes(k.state)) return !!k.server && localStorage.getItem(KEY) === k.server;
      if (k.about && k.about.admin && k.server) localStorage.setItem(KEY, k.server); else localStorage.removeItem(KEY);
    } catch (e) { /* storage unavailable: only while the server answers */ }
    return !!(k.about && k.about.admin);
  }
  S.subscribe(() => {
    const now = read();
    if (now === admin) return;
    admin = now;
    for (const fn of [...listeners]) { try { fn(); } catch (e) { /* a view that threw must not stop the rest */ } }
  });

  M.serverAdmin = { is: () => admin, check: () => S.check(), open: S.openAdmin, subscribe(fn) { listeners.add(fn); } };
})();
