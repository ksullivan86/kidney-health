/* Kidney Diet Log — barcodes and label photos (KH.scan; note 03 R7, R8, R11, §9 B4; note 02 R7).

   * The Scan sheet (#sheet-scan, from Add → "Scan a barcode"): three ways to the same POST /api/foods/barcode.
     1. Camera: live, only in a secure context (HTTPS, or http://localhost) with getUserMedia; plain HTTP says why.
        With the person's "Start the camera when I open Scan" (food.scan_prefer_camera, on by default; note 03 R10)
        it starts as the sheet opens, unless they already chose a photo or typed digits.
        Two identical reads are needed, about 8 detections a second, every track stops when the sheet closes, the
        page is hidden or the view changes, and a camera that shows no frame within 4 s (WebKit bug 282327 in iOS
        home-screen apps) is closed with a pointer to the photo button.
     2. Photo of a barcode: decoded on this device (createImageBitmap, or <img> + canvas); never uploaded, so it
        works over plain HTTP too.
     3. Typed digits (USB and Bluetooth scanners type here too): the check digit and the GS1 ranges that are never
        looked up are checked on the device first (js/engine/gtin.js), with the server's own words.
   * Decoder: the browser's BarcodeDetector when it reads EAN-13 (Chrome on Android, macOS, ChromeOS); otherwise the
     vendored ponyfill (window.BarcodeDetectionAPI, a static deferred script in index.html) pointed at
     /vendor/zxing-wasm-3.1.3/, whose 1 MB WebAssembly reader is fetched on first use only (never from a CDN).
   * Result → review → log: a found product opens the existing entry sheet (warnings, amount, eaten/planned); the
     entry sheet shows where the data came from (renderProvenance: attribution with a link only to an https URL,
     quality notes, the additives behind a flag, the ingredient list). Not found → "Enter from the label" (Quick add
     with the barcode and the product name). Open Food Facts is used only when the person picked it (food.off_consent):
     one switch, at the top of this sheet and of Settings (offSwitch).
   * Quick add's label photo (R8): "Use a photo of the label" shows the photo beside the form (zoom 1×/2×/3×; the
     object URL is revoked when the photo is removed or the sheet closes; nothing is uploaded). When the server
     offers AI to this person, "Read the label for me" redraws the photo on the device (KH.ai.prepareJpeg: JPEG,
     long edge ≤ 1600 px, no EXIF), asks consent through KH.ai.withConsent, and fills the fields, each marked
     "from photo" or "estimated" until the person edits it. Nothing is saved without "Log it".

   Text from products (names, ingredient lists, quality notes) is set with textContent only. Exposes KH.scan. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, $$, clear, request, state, toast, toastError, sheets, ui, rules } = KH;
  const { MOCK, PREVIEW } = KH.flags;
  const { NUT } = rules;

  const FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];
  // Codes that carry the product number inside a link or a GS1 string (KH.gtin.fromScan); looked up as "unknown".
  const CARRIER_FORMATS = ['qr_code', 'data_matrix'];
  const WASM_DIR = '/vendor/zxing-wasm-3.1.3/';
  const DETECT_EVERY_MS = 125; // about 8 detections a second
  const NO_FRAME_MS = 4000; // WebKit 282327: the camera starts and shows nothing
  const READS_NEEDED = 2;
  const PONYFILL_WAIT_MS = 5000;
  const PHOTO_EDGE = 1600;

  const dlg = $('#sheet-scan');
  const statusEl = $('#scan-status');
  const resultEl = $('#scan-result');
  const codeInput = $('#scan-code');
  const codeRow = codeInput.closest('.scan-type-row'); // field errors go under the row, not between the input and its button
  const video = $('#scan-video');
  const scanBtn = $('#btn-scan');
  sheets.setup(dlg);
  let trigger = null;
  // Pick mode (KH.scan.open({ onPick })): the Pantry asks for a product. A found food, or the digits alone when it is not found, go
  // back to the caller instead of the entry sheet. null when the sheet was opened from Add.
  let pick = null;
  let pickUse = null; // { title, save }: the words when a food is picked for something else than the pantry (js/views/foodpick.js)
  let seq = 0;
  const uid = (p) => `${p}-${++seq}`;

  // The sheet's status line (role="status"): shown for progress, read out but not shown again when a panel
  // below says the same in full.
  function say(text, { visible = true } = {}) {
    statusEl.textContent = text || '';
    statusEl.classList.toggle('sr-only', !visible);
  }
  // A link to another site, in a new tab. The preview runs inside a sandboxed frame that may not open
  // windows, so there the address is shown as text instead of a link that would do nothing.
  function newTab(href, text) {
    if (PREVIEW) return h('span', { class: 'ext-text' }, text, ` (${String(href).replace(/^https:\/\//, '').replace(/\/$/, '')})`);
    return h('a', { href, target: '_blank', rel: 'noopener noreferrer' }, text, h('span', { class: 'sr-only' }, ' (opens in a new tab)'));
  }
  function note(kind, ...children) { return h('div', { class: `settings-note ${kind}`, role: 'note' }, ...children); }
  function actionButton(label, cls, fn, attrs = {}) {
    const btn = h('button', { class: `btn ${cls}`, type: 'button', ...attrs }, label);
    btn.addEventListener('click', async () => {
      if (btn.disabled) return;
      btn.disabled = true;
      try { await fn(btn); } catch (err) { if (!err.handled && !err.cancelled) toastError(err); } finally { if (document.contains(btn)) btn.disabled = false; }
    });
    return btn;
  }

  // ---------------------------------------------------------------------------
  // Decoder selection
  // ---------------------------------------------------------------------------
  let detectorPromise = null;
  let decoderKind = null; // 'native' | 'wasm' | 'none'

  async function nativeDetector() {
    const BD = window.BarcodeDetector;
    if (typeof BD !== 'function' || typeof BD.getSupportedFormats !== 'function') return null;
    let supported = [];
    try { supported = await BD.getSupportedFormats(); } catch (e) { return null; }
    if (!Array.isArray(supported) || !supported.includes('ean_13')) return null;
    return new BD({ formats: [...FORMATS, ...CARRIER_FORMATS].filter((f) => supported.includes(f)) });
  }
  // The deferred ponyfill script runs after the page is parsed: wait for it briefly when asked very early.
  function ponyfill() {
    if (window.BarcodeDetectionAPI) return Promise.resolve(window.BarcodeDetectionAPI);
    if (PREVIEW || document.readyState === 'complete') return Promise.resolve(null); // the preview leaves it out
    return new Promise((resolve) => {
      const done = () => resolve(window.BarcodeDetectionAPI || null);
      window.addEventListener('load', done, { once: true });
      setTimeout(done, PONYFILL_WAIT_MS);
    });
  }
  async function wasmDetector() {
    const API = await ponyfill();
    if (!API || typeof API.prepareZXingModule !== 'function') return null;
    // Point the reader at the vendored file before anything is constructed (its default is a CDN).
    const locateFile = (path, prefix) => (path.endsWith('.wasm') ? WASM_DIR + path : prefix + path);
    try {
      await API.prepareZXingModule({ overrides: { locateFile }, fireImmediately: true });
    } catch (e) {
      const err = new Error('The barcode reader could not be loaded. Connect to your server once (after that it works offline), or type the digits.');
      err.cause = e;
      throw err;
    }
    return new API.BarcodeDetector({ formats: [...FORMATS, ...CARRIER_FORMATS] });
  }
  function getDetector() {
    if (!detectorPromise) {
      detectorPromise = (async () => {
        const native = await nativeDetector();
        if (native) { decoderKind = 'native'; return native; }
        const wasm = await wasmDetector();
        decoderKind = wasm ? 'wasm' : 'none';
        return wasm;
      })();
      detectorPromise.catch(() => { detectorPromise = null; }); // a failed load can be tried again later
    }
    return detectorPromise;
  }
  // The first usable code of a detect() answer: {code, format}.
  function pickCode(found) {
    for (const b of found || []) {
      const raw = KH.gtin.fromScan(b && b.rawValue);
      if (!raw) continue;
      return { code: raw, format: FORMATS.includes(b.format) ? b.format : 'unknown' };
    }
    return null;
  }

  // ---------------------------------------------------------------------------
  // Photo of a barcode (decoded here, never uploaded)
  // ---------------------------------------------------------------------------
  async function bitmapOf(file) {
    try {
      return await createImageBitmap(file, { imageOrientation: 'from-image' });
    } catch (e) {
      return new Promise((resolve, reject) => {
        const img = new Image();
        const url = URL.createObjectURL(file);
        img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('This photo could not be opened. Try a JPEG or PNG.')); };
        img.src = url;
      });
    }
  }
  function scaledCanvas(source, edge) {
    const w0 = source.width || source.naturalWidth;
    const h0 = source.height || source.naturalHeight;
    const scale = Math.min(1, edge / Math.max(w0, h0));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(w0 * scale));
    canvas.height = Math.max(1, Math.round(h0 * scale));
    canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
    return canvas;
  }
  // {code, format} from a photo, or null when no barcode was found. Throws when no decoder is available.
  async function decodeFile(file) {
    const detector = await getDetector();
    if (!detector) throw new Error(noDecoderText());
    const source = await bitmapOf(file);
    try {
      let hit = pickCode(await detector.detect(source));
      // A large, noisy phone photo can read better a little smaller.
      if (!hit && Math.max(source.width || source.naturalWidth, source.height || source.naturalHeight) > PHOTO_EDGE) {
        hit = pickCode(await detector.detect(scaledCanvas(source, PHOTO_EDGE)));
      }
      return hit;
    } finally {
      if (source.close) source.close();
    }
  }
  function noDecoderText() {
    return PREVIEW ? 'Reading barcodes from a photo needs the installed app (this preview has no barcode reader). Type the digits instead.'
      : 'This browser cannot read barcodes from photos. Type the digits instead.';
  }

  // ---------------------------------------------------------------------------
  // Live camera
  // ---------------------------------------------------------------------------
  let live = null; // { stream, timer, watchdog, last, count, busy }
  let opening = 0; // the sheet's current opening; an automatic start belongs to one
  let chose = false; // the person picked a way themselves (camera, photo or typed digits) since the sheet opened
  function liveSupported() {
    return !PREVIEW && window.isSecureContext === true && !!(navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function');
  }
  function liveNoteText() {
    if (PREVIEW) return 'The camera works in the installed app (this preview runs inside another page). Type the digits instead.';
    if (window.isSecureContext !== true) {
      return 'Live scanning needs HTTPS (or this app opened on the same computer at http://localhost), because browsers only allow the '
        + 'camera on secure pages. Your admin can set HTTPS up with docs/https.md. A photo of the barcode works now.';
    }
    return 'This browser does not offer the camera to web pages. Take a photo of the barcode instead.';
  }
  function cameraError(e) {
    const name = e && e.name;
    if (name === 'NotAllowedError' || name === 'SecurityError') return 'The camera was not allowed. Allow it for this site in the browser settings, or take a photo of the barcode instead.';
    if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'No camera was found. Take a photo of the barcode, or type the digits.';
    if (name === 'NotReadableError' || name === 'AbortError') return 'The camera is busy (another app may be using it). Close that app, or take a photo of the barcode instead.';
    return 'The camera could not start. Take a photo of the barcode, or type the digits.';
  }
  // The saved-photo buttons (a meal, a label, a barcode): the first one on offer takes the focus when the camera closes.
  function focusSaved() {
    const b = ['meal', 'label', 'barcode'].map((k) => $(`#scan-saved-${k}`)).find((x) => x && !x.hidden);
    if (b) b.focus();
  }
  // What the camera can take besides a barcode (owner, 2026-12-20: camera first): a meal or a label photo, each only while its AI
  // is on for this person (KH.ai.photoOptions). Never in pick mode: the Pantry asks for a product only.
  let offer = { meal: false, label: false };
  async function photoOffer() {
    const ai = KH.ai && typeof KH.ai.photoOptions === 'function' ? await KH.ai.photoOptions() : {};
    return { meal: !!ai.plate, label: !!ai.label };
  }
  function applyOffer() {
    const any = offer.meal || offer.label;
    $('#scan-shoot-meal').hidden = !offer.meal;
    $('#scan-shoot-label').hidden = !offer.label;
    $('#scan-shoot').hidden = !any;
    $('#scan-viewfinder').classList.toggle('has-shoot', any);
    $('#scan-saved-meal').hidden = !offer.meal;
    $('#scan-saved-label').hidden = !offer.label;
    $('#scan-aim-text').textContent = any ? 'Barcodes read by themselves. Or take a photo:' : 'Hold the barcode or QR code inside the frame';
    if (!pick) $('#sheet-scan-title').textContent = any ? 'Scan or take a photo' : 'Scan a barcode or QR code';
  }
  // A meal or label photo goes straight to its AI reading, already loaded and read at once: no second tap (owner, 2026-12-20).
  function readPhoto(kind, blob) {
    stopCamera();
    const back = trigger && document.contains(trigger) ? trigger : scanBtn;
    dlg.close();
    const opener = kind === 'label' ? KH.ai.openLabel : KH.ai.openPlate;
    opener({ trigger: back, photo: blob });
  }
  // The live picture as a JPEG (long edge at most PHOTO_EDGE). The AI sheet redraws it again before it is sent.
  function frameBlob() {
    const w0 = video.videoWidth;
    const h0 = video.videoHeight;
    if (!(w0 > 0 && h0 > 0)) return Promise.resolve(null);
    const scale = Math.min(1, PHOTO_EDGE / Math.max(w0, h0));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(w0 * scale));
    canvas.height = Math.max(1, Math.round(h0 * scale));
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve) => canvas.toBlob((b) => resolve(b || null), 'image/jpeg', 0.9));
  }
  async function shoot(kind) {
    chose = true;
    if (!live) return;
    const blob = await frameBlob();
    if (!blob) { say('The camera has no picture yet. Try again in a moment.'); return; }
    readPhoto(kind, blob);
  }
  $('#scan-shoot-meal').addEventListener('click', () => { shoot('meal').catch(toastError); });
  $('#scan-shoot-label').addEventListener('click', () => { shoot('label').catch(toastError); });
  function showCameraControls(running) {
    $('#scan-viewfinder').hidden = !running;
    $('#scan-camera').hidden = running;
    $('#scan-camera-stop').hidden = !running;
  }
  function stopCamera(message = null) {
    if (live) {
      clearTimeout(live.timer);
      clearTimeout(live.watchdog);
      for (const track of live.stream ? live.stream.getTracks() : []) { try { track.stop(); } catch (e) { /* already stopped */ } }
      live = null;
    }
    try { video.pause(); } catch (e) { /* not playing */ }
    video.srcObject = null;
    showCameraControls(false);
    if (message) say(message);
  }
  // `auto`: started because the sheet opened (food.scan_prefer_camera); it gives way to anything the person does.
  async function startCamera({ auto = null } = {}) {
    if (live) return;
    const gaveWay = () => auto !== null && (auto !== opening || chose || !dlg.open);
    if (gaveWay()) return;
    clear(resultEl);
    let detector;
    try { detector = await getDetector(); } catch (e) { if (!gaveWay()) say(e.message); return; }
    if (!detector) { if (!gaveWay()) say(noDecoderText()); return; }
    if (gaveWay()) return;
    say('Starting the camera…');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false,
      });
    } catch (e) {
      if (gaveWay()) return;
      say(cameraError(e) + (auto !== null ? ' To stop the camera starting by itself, switch off "Start the camera when I open Scan" in Settings → Food data.' : ''));
      focusSaved();
      return;
    }
    if (!dlg.open || gaveWay() || live) { for (const t of stream.getTracks()) t.stop(); return; } // closed or overtaken meanwhile
    live = { stream, timer: null, watchdog: null, last: null, count: 0, frames: 0 };
    const session = live;
    video.srcObject = stream;
    const hadFocus = document.activeElement === $('#scan-camera');
    showCameraControls(true);
    if (hadFocus) $('#scan-camera-stop').focus(); // the button that had focus is hidden now
    if (typeof video.requestVideoFrameCallback === 'function') {
      const onFrame = () => { if (live === session) { session.frames += 1; if (session.frames < 3) video.requestVideoFrameCallback(onFrame); } };
      video.requestVideoFrameCallback(onFrame);
    }
    // Not awaited: a camera that never delivers a frame (WebKit 282327) leaves play() pending forever.
    const playing = video.play();
    if (playing && typeof playing.catch === 'function') playing.catch(() => { /* autoplay rules: muted + playsinline normally allow it */ });
    say('Hold the barcode inside the frame, about a hand’s width from the camera.');
    // No frame within 4 s: close the camera and offer the photo button instead.
    session.watchdog = setTimeout(() => {
      if (live !== session) return;
      const noFrame = typeof video.requestVideoFrameCallback === 'function' ? session.frames === 0 : !(video.videoWidth > 0 && video.currentTime > 0);
      if (noFrame) {
        stopCamera('The camera did not show a picture (this happens in some iPhone home-screen apps). Take a photo of the barcode instead.');
        focusSaved();
      }
    }, NO_FRAME_MS);
    const tick = async () => {
      if (live !== session) return;
      let hit = null;
      if (video.readyState >= 2 && video.videoWidth > 0) {
        try { hit = pickCode(await detector.detect(video)); } catch (e) { hit = null; }
      }
      if (live !== session) return;
      if (hit) {
        if (session.last && session.last.code === hit.code) session.count += 1; else { session.last = hit; session.count = 1; }
        if (session.count >= READS_NEEDED) {
          stopCamera();
          say(`Read ${hit.code}. Looking it up…`);
          await lookup(hit.code, hit.format);
          return;
        }
      }
      session.timer = setTimeout(tick, DETECT_EVERY_MS);
    };
    session.timer = setTimeout(tick, DETECT_EVERY_MS);
  }
  // The iPhone app (device mode, design note 38): Apple's own scanner reads the code (the app's "scanBarcode"); the look-up and
  // everything after it stays here, with the server's rules (owner, 2026-11-21: the barcode scanner first to go native).
  let nativeScan = false;
  async function nativeScanAvailable() {
    if (!(KH.flags.DEVICE && KH.mock && KH.mock.device)) return false;
    try { const s = await KH.mock.device.lookup({ kind: 'services' }); return !!(s && s.scan); } catch (e) { return false; }
  }
  // The iPhone's photo (base64 JPEG, at most about 8 MB) as a Blob, or null.
  function jpegBlob(b64) {
    if (typeof b64 !== 'string' || !b64 || b64.length > 11_000_000) return null;
    let bin;
    try { bin = atob(b64); } catch (e) { return null; }
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: 'image/jpeg' });
  }
  async function scanNatively() {
    const mine = lookupTurn;
    const photos = pick ? [] : Object.keys(offer).filter((k) => offer[k]);
    const answer = await KH.mock.device.lookup({ kind: 'scanBarcode', photos });
    if (mine !== lookupTurn || !dlg.open) return; // the sheet was closed or reopened meanwhile
    // A photo from the same camera, or a saved one (Phone/BarcodeScanner.swift): a meal or a label goes to its AI reading; a saved
    // barcode photo is read here like one chosen below.
    if (answer && answer.ok === true && typeof answer.photo === 'string') {
      const blob = jpegBlob(answer.jpeg);
      if (!blob) { say('That photo could not be opened. Try another one.'); return; }
      if (answer.photo === 'barcode') { await readBarcodePhoto(blob); return; }
      if (offer[answer.photo]) { readPhoto(answer.photo, blob); return; }
      return;
    }
    if (answer && answer.error === 'cancelled') { say('Camera closed. Use a saved photo below, or type the digits.'); focusSaved(); return; }
    const code = answer && answer.ok ? KH.gtin.fromScan(answer.code) : null;
    if (code) { // looked up at once: no second tap (owner, 2026-12-19)
      codeInput.value = code;
      say(`Read ${code}. Looking it up…`);
      await lookup(code, FORMATS.includes(answer.format) ? answer.format : 'unknown');
      return;
    }
    if (answer && answer.ok) { say('That code has no product number in it. Scan the barcode, or type its digits.'); return; }
    if (answer && answer.error && answer.error !== 'cancelled') say(answer.message || 'The scanner could not read a barcode. Type the digits instead.');
  }
  $('#scan-camera').addEventListener('click', () => {
    if (nativeScan) { chose = true; scanNatively().catch(toastError); return; }
    chose = true; startCamera().catch((e) => { stopCamera(); toastError(e); });
  });
  $('#scan-camera-stop').addEventListener('click', () => { stopCamera('Camera stopped.'); $('#scan-camera').focus(); });
  $('#scan-camera-x').addEventListener('click', () => { chose = true; stopCamera('Camera closed. Use a saved photo below, or type the digits.'); focusSaved(); });
  dlg.addEventListener('close', () => {
    lookupTurn += 1; // a lookup still on its way answers nothing now
    stopCamera();
    // Pick mode closed with nothing picked (✕, Close): the Pantry's "scan many" ends there (owner, 2026-12-21).
    if (dlg.open) return; // opened again already: this close was the one before
    const after = closed;
    closed = null;
    if (pick && after) { pick = null; after(); }
  });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && live) stopCamera('The camera stopped while the app was in the background. Tap “Use the camera” to start it again.'); });
  window.addEventListener('pagehide', () => stopCamera());
  window.addEventListener('hashchange', () => { if (live) stopCamera(); });

  // ---------------------------------------------------------------------------
  // Photo input and typed digits
  // ---------------------------------------------------------------------------
  // Use a saved photo: the person says of what (a meal, a label or a barcode), so a label is never read as a meal.
  let savedKind = 'barcode';
  for (const kind of ['meal', 'label', 'barcode']) {
    $(`#scan-saved-${kind}`).addEventListener('click', () => { chose = true; savedKind = kind; stopCamera(); $('#scan-file').click(); });
  }
  $('#scan-file').addEventListener('change', async (e) => {
    chose = true;
    const input = e.currentTarget;
    const file = input.files && input.files[0];
    input.value = '';
    if (!file) return;
    if (savedKind !== 'barcode' && offer[savedKind]) { readPhoto(savedKind, file); return; }
    await readBarcodePhoto(file);
  });
  async function readBarcodePhoto(file) {
    stopCamera();
    clear(resultEl);
    say('Reading the barcode in your photo…');
    let hit;
    try { hit = await decodeFile(file); } catch (err) { say(err.message); return; }
    if (!hit) {
      say('No barcode was found in this photo. Try again closer, in focus and with the whole barcode in the picture, or type the digits.');
      return;
    }
    say(`Read ${hit.code}. Looking it up…`);
    await lookup(hit.code, hit.format);
  }

  function typedSubmit(e) {
    e.preventDefault();
    chose = true;
    KH.forms.clearFieldErrors($('#scan-form'));
    const raw = codeInput.value.trim();
    if (!raw) { KH.forms.fieldError(codeInput, 'Enter the barcode number.', codeRow); codeInput.focus(); return; }
    let gtin14;
    try { gtin14 = KH.gtin.normalize(raw, 'unknown'); } catch (err) {
      if (!(err instanceof KH.gtin.GtinError)) throw err;
      KH.forms.fieldError(codeInput, err.message, codeRow);
      codeInput.focus();
      return;
    }
    const kind = KH.gtin.classify(gtin14);
    if (kind !== 'retail') { KH.forms.fieldError(codeInput, KH.gtin.CLASS_MESSAGES[kind], codeRow); codeInput.focus(); return; }
    stopCamera();
    say(`Looking up ${raw}…`);
    lookup(raw, 'unknown', { typed: true }).catch(toastError);
  }
  sheets.onSubmit($('#scan-form'), typedSubmit);
  codeInput.addEventListener('input', () => { chose = true; KH.forms.clearFieldErrors($('#scan-form')); });

  // ---------------------------------------------------------------------------
  // Lookup and its answers
  // ---------------------------------------------------------------------------
  let lastCode = null;
  // Each lookup, and each opening or closing of the sheet, takes a new turn: an answer for an older turn (the person closed the
  // sheet, or scanned or typed another code meanwhile) is dropped, so it can neither open the entry sheet nor replace a newer answer.
  let lookupTurn = 0;
  // A UPC-E code's 8 digits mean another product without their format (they read as an EAN-8), so the 12 digits they stand for
  // are used from here on: in the lookup, in "Add this food" and in the pantry.
  function plainCode(code, format) {
    if (format !== 'upc_e') return { code, format };
    try { return { code: KH.gtin.normalize(code, 'upc_e').slice(2), format: 'upc_a' }; } catch (e) { return { code, format }; }
  }
  async function lookup(rawCode, rawFormat, { typed = false, refresh = false, backup = false } = {}) {
    const { code, format } = plainCode(rawCode, rawFormat);
    const turn = ++lookupTurn;
    lastCode = { code, format, typed };
    clear(resultEl);
    resultEl.setAttribute('aria-busy', 'true');
    let res;
    try {
      res = await request('POST', '/api/foods/barcode', { code, format, refresh, ...(backup ? { backup } : {}) });
    } catch (err) {
      if (turn !== lookupTurn) return null;
      resultEl.removeAttribute('aria-busy');
      if (err.handled || err.cancelled) { say(''); return null; }
      showProblem(err, code);
      return null;
    }
    if (turn !== lookupTurn) return null;
    resultEl.removeAttribute('aria-busy');
    found(res);
    return res;
  }

  function found(res) {
    const food = res.food;
    say(`Found ${food.name}.`);
    state.dayLoadedFor = null; // a new linked food may now show in search
    if (pick) { const done = pick; pick = null; dlg.close();
      done({ food, code: lastCode ? lastCode.code : null, name: food.name, warning: res.warning || null, pack: res.pack ? { pack_g: res.pack.amount, unit: res.pack.unit } : null }); return; }
    const back = trigger && document.contains(trigger) ? trigger : $('#btn-scan');
    dlg.close();
    lastWarning = res.warning ? { id: food.id, text: res.warning, connect: res.connect === true } : null;
    KH.views.add.openEntrySheet('add', { food, trigger: back });
  }

  // The scanned or typed digits, for "Enter from the label" (the server stores them as a GTIN-14).
  function enterFromLabel(gtin, name, cls = 'primary') {
    const digits = lastCode ? lastCode.code : gtin || '';
    if (pick) { // the Pantry: add the food from its pack and come back with it, or keep only the barcode and the name
      const addIt = h('button', { class: `btn ${cls}`, type: 'button', onclick: () => {
        const done = pick; pick = null; dlg.close();
        KH.views.add.openQuick({ name: name || '', gtin: digits, guide: true, saveText: pickUse ? pickUse.save : null,
          onSaved: ({ food, pack }) => done({ food, code: digits || null, name: food.name, pack, added: true }) });
      } }, 'Add this food');
      if (pickUse) return [addIt]; // a barcode alone is no use there
      const keep = h('button', { class: 'btn secondary', type: 'button', onclick: () => {
        const done = pick; pick = null; dlg.close(); done({ food: null, code: digits || null, name: name || '' });
      } }, 'Use this barcode');
      return [addIt, keep];
    }
    return h('button', { class: `btn ${cls}`, type: 'button', onclick: () => {
      dlg.close();
      KH.views.add.openQuick({ name: name || '', gtin: digits, trigger: $('#btn-scan'), guide: true });
    } }, 'Add this food');
  }
  // USDA may list the product under another package's barcode: the person looks for it by name (js/views/add.js findInUsda).
  function byName(data) {
    if ((data.checked || {}).usda !== 'not_found' || (KH.flags.MOCK && !KH.flags.DEVICE)) return null;
    const code = lastCode ? lastCode.code : data.gtin;
    return h('button', { class: 'btn secondary', type: 'button', id: 'scan-usda-name', onclick: () => {
      const done = pick; const use = pickUse; pick = null; dlg.close();
      KH.views.add.findInUsda({ code, q: data.name || '', trigger: $('#btn-scan'), saveText: use ? use.save : null,
        onFood: done ? (food) => done({ food, code, name: food.name, added: true }) : null });
    } }, 'Find it in USDA by name');
  }
  function tryAgain(label = 'Try again') {
    return actionButton(label, 'secondary', async () => {
      if (KH.mock && KH.mock.serverApi) KH.mock.serverApi.forget(); // the iPhone app: ask the server again now, not in a minute
      if (lastCode) await lookup(lastCode.code, lastCode.format, { typed: lastCode.typed });
    });
  }
  function panel(title, ...children) {
    statusEl.classList.add('sr-only');
    const id = uid('scan-panel');
    const box = h('section', { class: 'scan-panel', 'aria-labelledby': id }, h('h3', { class: 'scan-h', id }, title), ...children);
    clear(resultEl).append(box);
    const first = $('button, a', box);
    if (first) setTimeout(() => { if (document.contains(first)) first.focus(); }, 0);
    return box;
  }

  function showProblem(err, code) {
    const data = err.data || {};
    const detail = err.detail || err.message || 'The lookup failed.';
    // The status line (read out, hidden while a panel shows) says the panel's title, so the panel's sentence is said once.
    if (err.status === 0) {
      say('No connection.');
      panel('No connection', h('p', {}, `Barcode lookups need a connection to ${KH.flags.DEVICE ? 'the internet' : 'your server'}. Enter the food from its label now, or try again when you are connected.`),
        h('div', { class: 'settings-actions' }, enterFromLabel(code), tryAgain()));
      return;
    }
    if (err.status === 404) {
      say(data.name ? `${data.name}: no nutrition facts.` : 'Not found.');
      const usesOff = !['consent_required', 'disabled'].includes((data.checked || {}).off);
      const contribute = usesOff ? KH.off.safeHttpsUrl(data.contribute_url) : null;
      panel(data.name ? 'No nutrition facts for this product' : 'Product not found',
        data.name ? h('p', { class: 'scan-product' }, data.name) : null,
        h('p', {}, detail),
        h('div', { class: 'settings-actions' }, enterFromLabel(data.gtin, data.name), byName(data)),
        contribute ? h('p', { class: 'hint' }, 'Want to help others? ', newTab(contribute, 'Add it to Open Food Facts'),
          ' (their free, open database; you can add the label photo and numbers there).') : null);
      return;
    }
    if (err.status === 429) {
      const wait = Number(data.retry_after) || null;
      say(detail);
      panel('Too many lookups just now', h('p', {}, detail), wait ? h('p', { class: 'hint' }, `Try again in ${wait < 120 ? `${wait} seconds` : `${Math.round(wait / 60)} minutes`}.`) : null,
        h('div', { class: 'settings-actions' }, tryAgain(), enterFromLabel(data.gtin, '', 'secondary')));
      return;
    }
    if (err.status === 502 && data.reason === 'server_unreachable') { // the iPhone app, paired (js/mock/barcode.js)
      say('Your server could not be asked.');
      const instead = offOn ? actionButton('Use Open Food Facts', 'secondary', async () => {
        if (lastCode) await lookup(lastCode.code, lastCode.format, { typed: lastCode.typed, backup: true });
      }) : null;
      panel('Your server could not be asked', h('p', {}, detail),
        instead ? h('p', { class: 'hint' }, 'Open Food Facts is a public database anyone can edit. It is less accurate than USDA.') : null,
        h('div', { class: 'settings-actions' }, tryAgain(), instead, enterFromLabel(data.gtin, '', 'secondary')));
      return;
    }
    if (err.status === 502) {
      const who = (data.checked || {}).off === 'error' ? 'The food databases' : 'USDA';
      say(`${who} did not answer.`);
      panel(`${who} did not answer`, h('p', {}, detail), h('div', { class: 'settings-actions' }, tryAgain(), enterFromLabel(data.gtin)));
      return;
    }
    if (err.status === 400 && data.reason) {
      if (lastCode && lastCode.typed) { say(detail); KH.forms.fieldError(codeInput, detail, codeRow); codeInput.focus(); clear(resultEl); return; }
      const title = data.reason === 'check_digit' || data.reason === 'format' ? 'That did not read correctly' : 'This barcode is not looked up';
      say(`${title}.`);
      panel(title, h('p', {}, detail), h('div', { class: 'settings-actions' }, enterFromLabel(null)));
      return;
    }
    // 503 lookups off / USDA reasons, and anything else: the server's sentence and the way forward.
    const title = err.status === 503 ? 'Barcode lookups are not available' : 'The lookup failed';
    say(`${title}.`);
    panel(title, h('p', {}, detail),
      h('div', { class: 'settings-actions' }, enterFromLabel(data.gtin)));
  }

  // ---------------------------------------------------------------------------
  // Where scanned food comes from: USDA, and Open Food Facts only when the person picks it (food.off_consent). One switch, drawn
  // here and at the top of Settings (js/views/settings.js renderFood); a change in one shows in the other.
  // ---------------------------------------------------------------------------
  let offOn = false;
  function offSwitch(host, { id, item, onSaved = null }) {
    const def = KH.settings.BY_KEY['food.off_consent'];
    const box = h('input', { type: 'checkbox', id, 'aria-describedby': `${id}-help` });
    const msg = h('p', { class: 'status-msg', id: `${id}-msg`, role: 'status', 'aria-live': 'polite' });
    box.checked = offOn = item.value === true;
    box.disabled = item.editable === false;
    box.addEventListener('change', async () => {
      box.disabled = true;
      try {
        const res = await KH.api.updateMySettings({ 'food.off_consent': box.checked });
        offOn = box.checked;
        msg.textContent = offOn ? 'Saved. Open Food Facts is asked when USDA does not have a barcode, and for product photos.' : 'Saved. Only USDA is used.';
        if (offOn && !KH.flags.DEVICE) {
          const meta = await request('GET', '/api/meta').catch(() => null);
          if (meta && meta.capabilities && meta.capabilities.barcode_off === false) msg.textContent = 'Saved, but your server has Open Food Facts turned off for everyone. An admin can allow it in Settings → Food data.';
        }
        if (onSaved) onSaved(res.settings);
      } catch (err) { box.checked = !box.checked; if (!err.handled) toastError(err); } finally { box.disabled = item.editable === false; }
    });
    clear(host).append(h('div', { class: 'setting-row' },
      h('label', { class: 'check', for: id }, box, h('span', { class: 'check-text' }, def.label, h('span', { class: 'hint', id: `${id}-help` }, def.help))), msg));
    return box;
  }
  async function drawSources() {
    const host = $('#scan-sources');
    try {
      const res = await KH.api.mySettings();
      const item = res && res.settings ? res.settings['food.off_consent'] : null;
      if (!item) { clear(host); return; }
      offSwitch(host, { id: 'scan-off', item, onSaved: () => { // a barcode that was not found: look again with the new choice
        if (lastCode && $('.scan-panel', resultEl)) lookup(lastCode.code, lastCode.format, { typed: lastCode.typed }).catch(toastError);
      } });
    } catch (e) { clear(host); } // offline: the switch is in Settings
  }

  // ---------------------------------------------------------------------------
  // Opening the sheet
  // ---------------------------------------------------------------------------
  let closed = null;
  function open({ trigger: from = null, onPick = null, onClose = null, use = null } = {}) {
    trigger = from;
    pick = typeof onPick === 'function' ? onPick : null;
    pickUse = pick ? use : null;
    closed = pick && typeof onClose === 'function' ? onClose : null;
    $('#sheet-scan-title').textContent = pickUse ? pickUse.title : pick ? 'Scan to add to the pantry' : 'Scan a barcode or QR code';
    lookupTurn += 1;
    stopCamera();
    clear(resultEl);
    say('');
    codeInput.value = '';
    lastCode = null;
    drawSources();
    KH.forms.clearFieldErrors($('#scan-form'));
    const canLive = liveSupported();
    $('#scan-camera-row').hidden = !canLive;
    $('#scan-camera').hidden = !canLive;
    $('#scan-camera-stop').hidden = true;
    $('#scan-viewfinder').hidden = true;
    const liveNote = $('#scan-live-note');
    liveNote.hidden = canLive;
    liveNote.textContent = canLive ? '' : liveNoteText();
    opening += 1;
    chose = false;
    offer = { meal: false, label: false };
    applyOffer();
    const offered = pick ? Promise.resolve(offer) : photoOffer().catch(() => offer);
    const asked = opening;
    offered.then((o) => { if (asked === opening && dlg.open) { offer = o; applyOffer(); } });
    sheets.open(dlg, from, canLive ? $('#scan-camera') : $('#scan-saved-barcode'));
    nativeScan = false;
    if (!canLive && KH.flags.DEVICE) { // the iPhone app: Apple's scanner instead of the page's camera
      const mine = opening;
      nativeScanAvailable().then(async (yes) => {
        if (!yes || mine !== opening || !dlg.open) return;
        nativeScan = true;
        $('#scan-camera-row').hidden = false;
        $('#scan-camera').hidden = false;
        $('#scan-camera').textContent = 'Scan with the camera';
        liveNote.hidden = true;
        await offered; // the camera's Meal and Label buttons need to know what is on
        if (await cameraPreferred() && mine === opening && !chose && dlg.open) scanNatively().catch(toastError);
      }).catch(() => {});
    }
    if (canLive) {
      const mine = opening;
      cameraPreferred().then((on) => { if (on) return startCamera({ auto: mine }); return null; })
        .catch((e) => { stopCamera(); toastError(e); });
    }
  }
  // The person's food.scan_prefer_camera (GET /api/me/settings; default on). Unreadable (offline): no automatic start.
  async function cameraPreferred() {
    try {
      const res = await KH.api.mySettings();
      const item = res && res.settings ? res.settings['food.scan_prefer_camera'] : null;
      return !item || item.value !== false;
    } catch (e) { return false; }
  }
  // Scan opens the camera at once (owner, 2026-12-20: "if i click a scanner/photo button it needs to open to the cam first"). A
  // barcode is read by itself; with AI on, the same camera takes a meal or a label photo, and saved photos sit just below it. The
  // pantry, receipts and recipes have their own photo buttons in Kitchen, so adding a meal is never mixed up with the pantry.
  scanBtn.addEventListener('click', (e) => open({ trigger: e.currentTarget }));

  // ---------------------------------------------------------------------------
  // Where a food's data came from (the entry sheet; note 03 R11, §9 B4)
  // ---------------------------------------------------------------------------
  // barcode._attributions_of_row: USDA first for a USDA row, the Open Food Facts product page when ODbL data is in it.
  function attributionsOf(food) {
    const license = (food && food.source_license) || '';
    const out = [];
    if (license.includes('CC0-1.0') && food.source === 'usda') out.push(KH.off.usdaAttribution());
    if (license.includes('ODbL-1.0') && food.gtin) out.push(KH.off.attribution(food.gtin));
    if (license.includes('CC0-1.0') && food.source !== 'usda') out.push(KH.off.usdaAttribution());
    return out;
  }
  function additiveLabel(code) {
    const E = KH.additives ? KH.additives.E_NAMES : {};
    return /^e\d/.test(code) ? `${E[code] || KH.additives.displayCode(code)} (${KH.additives.displayCode(code)})` : code;
  }
  // The warning at the top of the entry sheet for an Open Food Facts food (owner, 2026-12-25). It never stops the food from being
  // logged. Right after a lookup it also says why USDA did not answer.
  let lastWarning = null; // { id, text, connect } of the last food looked up
  function renderWarning(container, food) {
    if (!container) return;
    const last = food && lastWarning && lastWarning.id === food.id ? lastWarning : null;
    const text = last ? last.text : food && food.source === 'off' ? KH.off.warning() : '';
    container.hidden = !text;
    clear(container);
    if (!text) return;
    const checked = h('div', {}); // the person's own check against the label (js/views/food_sources.js)
    const say = () => { const done = !KH.foodSource.needsCheck(food); clear(checked).append(done ? '' : text); container.classList.toggle('checked', done); };
    say();
    container.append(KH.foodSource.tag(food), checked);
    if (food.gtin) container.append(KH.foodSource.checkRow(food, { onChange: say }));
    const phone = (() => { try { return KH.flags.DEVICE ? window.webkit.messageHandlers.phone : null; } catch (e) { return null; } })();
    if (last && last.connect && phone) { // the iPhone app with no server: its own screen connects one
      container.append(' ', h('button', { class: 'link-btn', type: 'button', id: 'entry-connect-server', onclick: () => phone.postMessage('settings') }, 'Connect to your server'));
    }
  }
  // The food's own page at each database, for a person who wants to compare (owner, 2026-12-26). Nothing is asked until they tap, and
  // only the barcode or the record's number is in the link.
  function checkLinks(food) {
    const code = KH.gtin.offCode(food.gtin);
    const usda = food.source === 'usda' && food.fdc_id > 0 ? `https://fdc.nal.usda.gov/food-details/${Number(food.fdc_id)}/nutrients`
      : `https://fdc.nal.usda.gov/food-search?type=Branded&query=${encodeURIComponent(code)}`;
    return [newTab(usda, 'USDA'), newTab(KH.off.productPage(food.gtin), 'Open Food Facts')];
  }
  function renderProvenance(container, food) {
    if (!container) return;
    clear(container);
    const atts = food ? attributionsOf(food) : [];
    const quality = (food && food.quality) || [];
    // Phosphate and potassium additives matter with kidney disease; the general edition leaves them out (owner, 2026-12-26).
    const additives = KH.rules.EDITION === 'general' ? [] : (food && food.additives) || [];
    if (!atts.length && !quality.length && !additives.length && !(food && (food.gtin || food.ingredients_text))) { container.hidden = true; return; }
    container.hidden = false;
    for (const a of atts) {
      const href = KH.off.safeHttpsUrl(a.url);
      container.append(h('p', { class: 'attribution' }, href ? newTab(href, a.text) : a.text));
    }
    if (food.gtin) {
      container.append(h('p', { class: 'hint' }, `Barcode ${KH.gtin.offCode(food.gtin)}`));
      container.append(h('p', { class: 'hint food-check-links' }, 'Check the numbers yourself: ', ...checkLinks(food).flatMap((a, i) => (i ? [' · ', a] : [a]))));
    }
    if (quality.length) {
      container.append(h('ul', { class: 'quality-notes', 'aria-label': 'About this data' }, quality.map((q) => h('li', {}, q.message))));
    }
    if (additives.length) {
      container.append(h('p', { class: 'hint' }, 'Additives found: ', additives.map(additiveLabel).join(', '), '.'));
    }
    if (food.ingredients_text) {
      container.append(h('details', { class: 'inline-details' }, h('summary', {}, 'Ingredients'), h('p', { class: 'ingredients-text' }, food.ingredients_text)));
    }
  }

  // ---------------------------------------------------------------------------
  // Quick add: the photo of the label beside the form, and "Read the label for me" (AI)
  // ---------------------------------------------------------------------------
  const quickDlg = $('#sheet-quick');
  const photoInput = $('#q-photo');
  const photoView = $('#q-photo-view');
  const photoImg = $('#q-photo-img');
  const photoFrame = $('#q-photo-frame');
  const aiBox = $('#q-photo-ai');
  const photo = { file: null, url: null, jpeg: null, turn: 0 }; // turn: a new number for each photo chosen or removed

  function setZoom(n) {
    for (const b of $$('[data-zoom]', photoView)) b.setAttribute('aria-pressed', String(Number(b.dataset.zoom) === n));
    photoFrame.classList.remove('zoom-1', 'zoom-2', 'zoom-3');
    photoFrame.classList.add(`zoom-${n}`);
  }
  for (const b of $$('[data-zoom]', photoView)) b.addEventListener('click', () => setZoom(Number(b.dataset.zoom)));

  function dropPhoto() {
    if (photo.url) URL.revokeObjectURL(photo.url);
    photo.file = null; photo.url = null; photo.jpeg = null; photo.turn += 1;
    photoImg.removeAttribute('src');
    photoView.hidden = true;
    quickDlg.classList.remove('with-photo');
    clear(aiBox);
    aiBox.hidden = true;
  }
  // The camera opens straight away on a phone (capture); "Or choose a saved photo" is the same, from the photo library.
  const photoPick = $('#q-photo-pick');
  photoInput.addEventListener('change', () => usePhoto(photoInput.files && photoInput.files[0]));
  if (photoPick) photoPick.addEventListener('change', () => { usePhoto(photoPick.files && photoPick.files[0]); photoPick.value = ''; });
  function usePhoto(file) {
    if (photo.url) URL.revokeObjectURL(photo.url);
    photo.jpeg = null; photo.turn += 1;
    if (!file) { dropPhoto(); return; }
    photo.file = file;
    photo.url = URL.createObjectURL(file);
    photoImg.src = photo.url;
    photoView.hidden = false;
    quickDlg.classList.add('with-photo');
    setZoom(1);
    renderAi().catch((e) => console.warn('AI label reading unavailable:', e));
  }
  $('#q-photo-remove').addEventListener('click', () => { dropPhoto(); photoInput.value = ''; photoInput.focus(); });
  quickDlg.addEventListener('close', () => { dropPhoto(); photoInput.value = ''; });

  async function renderAi() {
    clear(aiBox);
    aiBox.hidden = true;
    if (!photo.file) return;
    if (MOCK) {
      aiBox.append(h('p', { class: 'hint' }, 'In the installed app, AI can read the label for you when your admin has switched it on. This demo never sends photos anywhere.'));
      aiBox.hidden = false;
      return;
    }
    if (!KH.ai || typeof KH.ai.status !== 'function') return;
    const st = await KH.ai.status();
    if (!st || !st.enabled) return;
    if (!st.available || !(st.features && st.features.label)) {
      if (st.reason === 'not_opted_in') {
        aiBox.append(h('p', { class: 'hint' }, 'AI can read the label for you. ',
          h('button', { class: 'link-btn', type: 'button', onclick: () => { quickDlg.close(); KH.router.show('settings'); } }, 'Turn on AI features in Settings')));
        aiBox.hidden = false;
      }
      return;
    }
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const err = h('div', { class: 'form-error', role: 'alert' });
    // The JPEG of the photo shown now; null when another photo was chosen (or this one removed) while it was being made.
    const jpeg = async () => {
      if (photo.jpeg) return photo.jpeg;
      const turn = photo.turn;
      const blob = await KH.ai.prepareJpeg(photo.file);
      if (turn !== photo.turn) return null;
      photo.jpeg = blob;
      return blob;
    };
    const read = actionButton('Read the label for me (AI)', 'secondary', async (btn) => {
      clear(err); clear(out);
      btn.textContent = 'Reading…';
      out.setAttribute('aria-busy', 'true');
      const turn = photo.turn;
      try {
        const blob = await jpeg();
        if (!blob) return;
        const answer = await readWithPick('label', blob, btn);
        // The photo was removed, replaced, or Quick add closed meanwhile: this answer is for a photo that is gone, and the
        // person may have typed the numbers since. It fills nothing.
        if (answer && turn === photo.turn) fillFromLabel(answer, out);
      } catch (e) {
        if (turn !== photo.turn) return;
        if (!e.handled && !e.cancelled) err.append(h('p', {}, e.detail || e.message || 'The label could not be read.'));
      } finally { btn.textContent = 'Read the label for me (AI)'; out.removeAttribute('aria-busy'); }
    });
    const what = actionButton('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      const turn = photo.turn;
      try {
        const blob = await jpeg();
        const sent = blob ? await KH.ai.uploadPhoto('label', blob, true) : null;
        if (sent && turn === photo.turn) await KH.ai.showSent(sent, { trigger: btn });
      } catch (e) { if (!e.handled && turn === photo.turn) err.append(h('p', {}, e.detail || e.message)); }
    });
    aiBox.append(h('p', { class: 'hint' }, 'AI can copy the numbers from this photo into the form. Check each one before saving.'), KH.ai.aiSwitch('photos'),
      h('div', { class: 'settings-actions' }, read, what), err, out);
    aiBox.hidden = false;
  }

  // One reading of a photo by the AI ticked above the button (KH.ai.photoAi: none picked means the order in Settings).
  function readWithPick(kind, blob, btn) {
    const ai = KH.ai.photoAi();
    return KH.ai.withConsent('photos', () => KH.ai.uploadPhoto(kind, blob, false, null, ai), () => KH.ai.uploadPhoto(kind, blob, true, null, ai), btn);
  }

  // Local first, cloud only when the local answer fails (privacy tier 3): the plain line saying which AI answered after a fallback.
  const fallbackLines = (answer) => (KH.ai && typeof KH.ai.fallbackNotes === 'function' ? KH.ai.fallbackNotes(answer) : []);

  // The label draft into the Quick add fields, each marked until the person changes it.
  function fillFromLabel(answer, out) {
    clear(out);
    if (answer.status !== 'ok' || !answer.draft) {
      const text = answer.status === 'not_a_label' ? 'This does not look like a nutrition label. Try a photo of the Nutrition Facts panel.'
        : answer.status === 'unreadable' ? 'The label could not be read. Try a sharper photo in good light, or type the numbers.'
          : answer.message || 'The AI answer could not be used. Type the numbers from the photo.';
      out.append(note('caution', h('p', {}, text)), ...fallbackLines(answer));
      return;
    }
    const d = answer.draft;
    const fromPhoto = new Set(answer.from_photo || []);
    const estimated = new Set(answer.estimated || []);
    const fill = (input, value, key) => {
      if (!input) return;
      input.value = value == null ? '' : String(value);
      const label = document.querySelector(`label[for="${input.id}"]`);
      if (label) $$('.ai-tag', label).forEach((t) => t.remove());
      input.classList.remove('from-photo');
      if (!(fromPhoto.has(key) || estimated.has(key))) return;
      input.classList.add('from-photo');
      const tag = h('span', { class: `ai-tag${estimated.has(key) ? ' est' : ''}` }, estimated.has(key) ? 'estimated' : 'from photo');
      if (label) label.append(' ', tag);
      input.addEventListener('input', () => { input.classList.remove('from-photo'); tag.remove(); }, { once: true });
    };
    // A name typed, or read from the front of the pack, stays: the label seldom has the brand.
    if (!$('#q-name').value.trim() || (d.name && $('#q-name').classList.contains('from-photo') && !frontName.value.trim())) fill($('#q-name'), d.name, 'name');
    fill($('#q-serving-desc'), d.serving_desc, 'serving_desc');
    fill($('#q-serving-g'), d.serving_g, 'serving_g');
    for (const key of Object.keys(NUT)) {
      if (key === 'fluid_ml') continue;
      fill($(`#qn-${key}`), d.nutrients ? d.nutrients[key] : null, key);
    }
    fill($('#q-ingredients'), d.ingredients_text, 'ingredients_text');
    $('#quick-form').dispatchEvent(new Event('input', { bubbles: true }));
    const checks = (answer.checks || []).map((c) => h('li', {}, c.message));
    out.append(note('caution', h('p', {}, h('strong', {}, answer.notice || 'Read by AI from your photo. Check every number against the label before saving.'))),
      checks.length ? h('ul', { class: 'ai-checks' }, checks) : '', ...fallbackLines(answer));
    toast('The form is filled from your photo. Check every number.');
    const needs = (answer.needs || [])[0];
    const focus = needs === 'name' && !$('#q-name').value.trim() ? $('#q-name') : needs === 'serving_g' ? $('#q-serving-g') : $('#q-name');
    // In the three steps the form is not shown yet: the next step's button takes the focus.
    setTimeout(() => (guide.on && guide.step === 2 ? $('#q-guide-next') : focus).focus(), 0);
  }

  // ---------------------------------------------------------------------------
  // A food that is in no database (design note 45): Quick add as three steps. 1. A photo of the front of the pack gives the name
  // and the pack size. 2. A photo of the nutrition label gives the numbers. 3. The person checks and saves. Each photo is only
  // shown, unless the person asks AI to read it. Every step can be done by typing, and none can save anything.
  // ---------------------------------------------------------------------------
  const guideBox = $('#q-guide');
  const guideNav = $('#q-guide-nav');
  const guideHead = $('#q-guide-h');
  const frontPart = $('#q-front-part');
  const labelPart = $('#q-label-part');
  const frontInput = $('#q-front');
  const frontView = $('#q-front-view');
  const frontImg = $('#q-front-img');
  const frontAi = $('#q-front-ai');
  const frontName = $('#q-front-name');
  const packAmount = $('#q-pack-amount');
  const packUnit = $('#q-pack-unit');
  const front = { file: null, url: null, jpeg: null, turn: 0 };
  const guide = { on: false, step: 0, first: 1 };
  const barcodePart = $('#q-barcode-part');
  // Step 0, the barcode, comes first only when New food opens without one (owner, 2026-12-20: "scan barcode, photos of label,
  // ingredients, nutrition facts, one step at a time, review at end").
  const STEPS = [
    { head: 'The barcode', hint: 'Scan it first. If the food is already known, you can log it at once. No barcode? Go to the next step.', next: 'No barcode: next step' },
    { head: 'The front of the pack', hint: 'Take a photo that shows the name and the size of the pack. You can also type them.', next: 'Next: the nutrition label' },
    { head: 'The nutrition label', hint: 'Take a photo of the Nutrition Facts panel, with the ingredient list if it fits. You can also type the numbers in the next step.', next: 'Next: check and save' },
    { head: 'Check and save', hint: 'Check each number and the ingredients against the pack. Nothing is saved until you press a button at the bottom.', next: '' }];

  function showStep(n, { focus = true } = {}) {
    guide.step = n;
    quickDlg.classList.remove('guide-0', 'guide-1', 'guide-2', 'guide-3');
    quickDlg.classList.add(`guide-${n}`);
    guideHead.textContent = `Step ${n - guide.first + 1} of ${4 - guide.first}. ${STEPS[n].head}`;
    $('#q-guide-hint').textContent = STEPS[n].hint;
    for (const li of $$('#q-guide-steps li')) {
      if (Number(li.dataset.step) === n) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
    }
    barcodePart.hidden = n !== 0;
    frontPart.hidden = n !== 1;
    labelPart.hidden = n < 2;
    $('#q-guide-back').hidden = n === guide.first;
    $('#q-guide-next').hidden = n === 3;
    $('#q-guide-next').textContent = STEPS[n].next;
    const body = $('.sheet-body', quickDlg);
    if (body) body.scrollTop = 0;
    if (focus) guideHead.focus();
  }
  // The scanner takes over: a known food opens to log, an unknown one comes back to New food at the front of the pack.
  $('#q-guide-scan').addEventListener('click', () => { quickDlg.close(); open({ trigger: $('#btn-quick') }); });
  // Someone with the pack in hand who would rather type goes straight to the form.
  $('#q-guide-type').addEventListener('click', () => { if (guide.on) showStep(3); });
  $('#q-guide-next').addEventListener('click', () => { if (guide.on && guide.step < 3) showStep(guide.step + 1); });
  $('#q-guide-back').addEventListener('click', () => { if (guide.on && guide.step > guide.first) showStep(guide.step - 1); });
  // The name typed or read in step 1 is the food's name; step 3 shows it again in the form, where it can still be changed.
  frontName.addEventListener('input', () => {
    $('#q-name').value = frontName.value;
    $('#quick-form').dispatchEvent(new Event('input', { bubbles: true }));
  });

  function dropFront() {
    if (front.url) URL.revokeObjectURL(front.url);
    front.file = null; front.url = null; front.jpeg = null; front.turn += 1;
    frontImg.removeAttribute('src');
    frontView.hidden = true;
    clear(frontAi);
    frontAi.hidden = true;
  }
  const frontPick = $('#q-front-pick');
  frontInput.addEventListener('change', () => useFront(frontInput.files && frontInput.files[0]));
  if (frontPick) frontPick.addEventListener('change', () => { useFront(frontPick.files && frontPick.files[0]); frontPick.value = ''; });
  function useFront(file) {
    dropFront();
    if (!file) return;
    front.file = file;
    front.url = URL.createObjectURL(file);
    frontImg.src = front.url;
    frontView.hidden = false;
    renderFrontAi().catch((e) => console.warn('AI pack reading unavailable:', e));
  }
  $('#q-front-remove').addEventListener('click', () => { dropFront(); frontInput.value = ''; frontInput.focus(); });
  quickDlg.addEventListener('close', () => { dropFront(); frontInput.value = ''; });

  // "Organic quinoa (Kirkland Signature)": the brand goes with the name unless the name already says it.
  function nameWithBrand(name, brand) {
    const n = String(name || '').trim();
    const b = String(brand || '').trim();
    if (!b || n.toLowerCase().includes(b.toLowerCase())) return n.slice(0, 120);
    return (n ? `${n} (${b})` : b).slice(0, 120);
  }
  // The front of the pack into the step's fields, each marked until the person changes it.
  function fillFromFront(answer, out) {
    clear(out);
    if (answer.status !== 'ok' || !answer.front) {
      const text = answer.status === 'not_a_pack' ? 'This does not look like the front of a food pack. Try again, or type the name.'
        : answer.status === 'unreadable' ? 'The pack could not be read. Try a sharper photo in good light, or type the name.'
          : answer.message || 'The AI answer could not be used. Type the name from the pack.';
      out.append(note('caution', h('p', {}, text)), ...fallbackLines(answer));
      return;
    }
    const f = answer.front;
    const mark = (input, value) => {
      if (value == null || value === '') return;
      input.value = String(value);
      const label = document.querySelector(`label[for="${input.id}"]`);
      if (label) $$('.ai-tag', label).forEach((t) => t.remove());
      input.classList.add('from-photo');
      const tag = h('span', { class: 'ai-tag' }, 'from photo');
      if (label) label.append(' ', tag);
      input.addEventListener('input', () => { input.classList.remove('from-photo'); tag.remove(); }, { once: true });
    };
    mark(frontName, nameWithBrand(f.name, f.brand));
    if (frontName.value) $('#q-name').value = frontName.value;
    if (f.pack_amount != null && (f.pack_unit === 'g' || f.pack_unit === 'ml')) {
      packUnit.value = f.pack_unit;
      mark(packAmount, f.pack_amount);
    }
    $('#quick-form').dispatchEvent(new Event('input', { bubbles: true }));
    const printed = f.pack_text ? h('p', { class: 'hint' }, `Printed on the pack: ${f.pack_text}`) : '';
    out.append(note('caution', h('p', {}, h('strong', {}, answer.notice || 'Read by AI from your photo. Check the name and the pack size against the pack before saving.'))),
      printed, ...fallbackLines(answer));
    toast(frontName.value ? 'The name is filled from your photo. Check it.' : 'No name was found. Type it from the pack.');
    setTimeout(() => (frontName.value ? $('#q-guide-next') : frontName).focus(), 0);
  }

  async function renderFrontAi() {
    clear(frontAi);
    frontAi.hidden = true;
    if (!front.file) return;
    if (MOCK && !KH.flags.DEVICE) {
      frontAi.append(h('p', { class: 'hint' }, 'In the installed app, AI can read the name and the size for you when your admin has switched it on. This demo never sends photos anywhere.'));
      frontAi.hidden = false;
      return;
    }
    if (!KH.ai || typeof KH.ai.status !== 'function') return;
    const st = await KH.ai.status();
    if (!st || !st.enabled || !st.available || !(st.features && st.features.label)) return;
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const err = h('div', { class: 'form-error', role: 'alert' });
    const jpeg = async () => {
      if (front.jpeg) return front.jpeg;
      const turn = front.turn;
      const blob = await KH.ai.prepareJpeg(front.file);
      if (turn !== front.turn) return null;
      front.jpeg = blob;
      return blob;
    };
    const label = 'Read the pack for me (AI)';
    const read = actionButton(label, 'secondary', async (btn) => {
      clear(err); clear(out);
      btn.textContent = 'Reading…';
      out.setAttribute('aria-busy', 'true');
      const turn = front.turn;
      try {
        const blob = await jpeg();
        if (!blob) return;
        const answer = await readWithPick('front', blob, btn);
        if (answer && turn === front.turn) fillFromFront(answer, out); // an answer for a photo that is gone fills nothing
      } catch (e) {
        if (turn !== front.turn) return;
        if (!e.handled && !e.cancelled) err.append(h('p', {}, e.detail || e.message || 'The pack could not be read. Type the name instead.'));
      } finally { btn.textContent = label; out.removeAttribute('aria-busy'); }
    });
    const what = actionButton('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      const turn = front.turn;
      try {
        const blob = await jpeg();
        const sent = blob ? await KH.ai.uploadPhoto('front', blob, true) : null;
        if (sent && turn === front.turn) await KH.ai.showSent(sent, { trigger: btn });
      } catch (e) { if (!e.handled && turn === front.turn) err.append(h('p', {}, e.detail || e.message)); }
    });
    frontAi.append(h('p', { class: 'hint' }, 'AI can copy the name and the pack size from this photo. Check them before you go on.'), KH.ai.aiSwitch('photos'),
      h('div', { class: 'settings-actions' }, read, what), err, out);
    frontAi.hidden = false;
  }

  // What the pack holds, as the Pantry counts it, or null when the person left it empty.
  function guidePack() {
    const amount = Number(packAmount.value);
    if (!guide.on || !packAmount.value.trim() || !(amount > 0) || amount > 100000) return null;
    return { pack_g: Math.round(amount * 10) / 10, unit: packUnit.value === 'ml' ? 'ml' : 'g' };
  }

  // Called by Quick add when it opens (js/views/add.js): a fresh panel, the photo first when asked, the three steps when guided.
  function quickOpened({ photoFirst = false, guide: guided = false, name = '', barcode = false } = {}) {
    dropPhoto();
    dropFront();
    photoInput.value = '';
    frontInput.value = '';
    for (const input of [frontName, packAmount]) {
      input.classList.remove('from-photo');
      const label = document.querySelector(`label[for="${input.id}"]`);
      if (label) $$('.ai-tag', label).forEach((t) => t.remove());
    }
    frontName.value = name;
    packAmount.value = '';
    packUnit.value = 'g';
    guide.on = !!guided;
    guideBox.hidden = !guided;
    guideNav.hidden = !guided;
    quickDlg.classList.toggle('guided', !!guided);
    quickDlg.classList.remove('guide-0', 'guide-1', 'guide-2', 'guide-3');
    guide.first = guided && barcode ? 0 : 1;
    $('#q-guide-bar-step').hidden = guide.first !== 0;
    barcodePart.hidden = true;
    frontPart.hidden = true;
    labelPart.hidden = false;
    $('#quick-photo').classList.toggle('prompt', !!photoFirst && !guided);
    if (guided) showStep(guide.first, { focus: false });
  }

  // Many codes and photos in a row with Apple's scanner (owner, 2026-12-21: the Pantry's bulk add keeps the camera open):
  // { codes: [{ code, format }], photos: [Blob] }, or null when this is not the iPhone app. Codes are product numbers already.
  async function scanMany() {
    if (!(await nativeScanAvailable())) return null;
    const answer = await KH.mock.device.lookup({ kind: 'scanBarcode', many: true });
    if (!answer || answer.ok !== true || answer.many !== true) {
      if (answer && answer.error && answer.error !== 'cancelled') throw new Error(answer.message || 'The scanner could not be opened.');
      return { codes: [], photos: [] };
    }
    const codes = [];
    for (const c of Array.isArray(answer.codes) ? answer.codes : []) {
      const code = c && typeof c.code === 'string' ? KH.gtin.fromScan(c.code) : null;
      if (code) codes.push(plainCode(code, FORMATS.includes(c.format) ? c.format : 'unknown'));
    }
    const photos = (Array.isArray(answer.photos) ? answer.photos : []).map(jpegBlob).filter(Boolean);
    return { codes, photos };
  }
  KH.scan = { open, scanMany, nativeScanAvailable, lookup, decodeFile, getDetector, decoder: () => decoderKind, liveSupported, stopCamera, attributionsOf,
    offSwitch, renderProvenance, renderWarning, plainCode, quickOpened, guidePack, nameWithBrand, newTab, FORMATS };
})();
