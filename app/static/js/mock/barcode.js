/* Kidney Diet Log — demo API: POST /api/foods/barcode (twin of app/barcode.py as seen from a demo server).

   The demo never contacts Open Food Facts or USDA. It answers like a server where Open Food Facts lookups are
   on (js/mock/settings.js locks OFF_ENABLED on, as an environment variable would) and USDA has no key, but its
   "Open Food Facts" knows only three products, recorded from Open Food Facts (ODbL, © Open Food Facts
   contributors; insubstantial single-product extracts, as tests/fixtures/off/README.md describes):

     Diet Coke 049000028911 (UPC-A) · Kraft Macaroni & Cheese 021000658831 (UPC-A) · Nutella 3017624010701 (EAN-13)

   Everything else follows the server: the body model (BarcodeLookup, unknown fields refused), normalising and
   classifying the code (js/engine/gtin.js; the same 400 reasons and texts), the person's own custom food with
   that barcode first, then a shared food they already scanned, the 60-an-hour limit, the person's choice
   (food.off_consent: Open Food Facts is never used until they pick it), one shared read-only `off` row per product
   linked to the person, attribution and quality notes. A product barcode the demo does not know answers 404
   like an Open Food Facts miss, with a demo sentence naming the three samples.

   DEMO_PRODUCTS are the rows the server stores for those fixtures (generated: tests/data/gen_barcode_vectors.py
   writes them into tests/data/barcode_vectors.json "demo_products"; tests/test_barcode_vectors.py keeps this
   block equal to it, and `node tests/js/run_vectors.mjs` rebuilds the server's answers from it). */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const G = KH.gtin;
  const { route, MockApi, Check, fail } = M;

  /* DEMO_PRODUCTS:BEGIN (generated; see above) */
  const DEMO_PRODUCTS = [
    {
      "fixture": "diet_coke_v3.4",
      "code": "049000028911",
      "format": "upc_a",
      "row": {
        "name": "Diet Coke Soft Drink",
        "brand": "Coke",
        "category": "Beverages",
        "source": "off",
        "serving_desc": "1 can (354.9 mL)",
        "serving_g": 354.9,
        "kidney_notes": "Contains phosphoric acid (E338), a phosphate additive. Contains potassium benzoate (E212): a small amount of potassium (no warning).",
        "gtin": "00049000028911",
        "source_url": "https://world.openfoodfacts.org/product/0049000028911",
        "source_license": "ODbL-1.0",
        "ingredients_text": "CARBONATED WATER, CARAMEL COLOR, ASPARTAME acts PHOSPHORIC ACID, POTASSIUM BENZOATE (TO PROTECT TASTE), NATURAL FLAVORS, CITRIC ACID, CAFFEINE",
        "nutrients": {
          "calories_kcal": 0.0,
          "protein_g": 0.0,
          "fat_g": 0.0,
          "sat_fat_g": null,
          "carbs_g": 0.0,
          "fiber_g": null,
          "sugar_g": null,
          "sodium_mg": 40.0,
          "potassium_mg": null,
          "phosphorus_mg": null,
          "calcium_mg": null,
          "fluid_ml": 355.0
        },
        "flags": [
          "phosphate_additive",
          "counts_as_fluid",
          "processed"
        ],
        "additives": [
          "e338"
        ],
        "quality": [
          "crowd_sourced",
          "ml_as_g",
          "potassium_unknown",
          "phosphorus_unknown"
        ]
      },
      "pack": {
        "amount": 4258.6,
        "unit": "ml"
      }
    },
    {
      "fixture": "kraft_mac_cheese_v3.4",
      "code": "021000658831",
      "format": "upc_a",
      "row": {
        "name": "mac & cheese",
        "brand": "Kraft",
        "category": "Grains & Breads",
        "source": "off",
        "serving_desc": "1 serving (70.874 g) as sold, prepared",
        "serving_g": 70.9,
        "kidney_notes": "Contains triphosphates (E451), a phosphate additive. Contains calcium phosphates (E341), a phosphate additive. Contains sodium phosphates (E339), a phosphate additive.",
        "gtin": "00021000658831",
        "source_url": "https://world.openfoodfacts.org/product/0021000658831",
        "source_license": "ODbL-1.0",
        "ingredients_text": "ENRICHED MACARONI (WHEAT FLOUR, DURUM FLOUR, NIACIN, FERROUS SULFATE [IRON], THIAMIN MONONITRATE [VITAMIN B1], RIBOFLAVIN [VITAMIN B2], FOLIC ACID), CHEESE SAUCE MIX (WHEY, MILKFAT, SALT, MILK PROTEIN CONCENTRATE, SODIUM TRIPHOSPHATE, TAPIOCA FLOUR, CITRIC ACID, CALCIUM PHOSPHATE, SODIUM PHOSPHATE, LACTIC ACID, PAPRIKA, TURMERIC, ANNATTO, CHEESE CULTURE, ENZYMES)",
        "nutrients": {
          "calories_kcal": 350.0,
          "protein_g": 10.0,
          "fat_g": 1.0,
          "sat_fat_g": 4.0,
          "carbs_g": 50.0,
          "fiber_g": 2.0,
          "sugar_g": 10.0,
          "sodium_mg": 710.0,
          "potassium_mg": 370.0,
          "phosphorus_mg": null,
          "calcium_mg": 130.0,
          "fluid_ml": 0.0
        },
        "flags": [
          "phosphate_additive",
          "processed"
        ],
        "additives": [
          "e451",
          "e341",
          "e339"
        ],
        "quality": [
          "crowd_sourced",
          "prepared_values",
          "energy_mismatch",
          "phosphorus_unknown"
        ]
      },
      "pack": {
        "amount": 205.5,
        "unit": "g"
      }
    },
    {
      "fixture": "nutella_v3.4",
      "code": "3017624010701",
      "format": "ean_13",
      "row": {
        "name": "Nutella",
        "brand": "Ferrero",
        "category": null,
        "source": "off",
        "serving_desc": "100 g",
        "serving_g": 100.0,
        "kidney_notes": null,
        "gtin": "03017624010701",
        "source_url": "https://world.openfoodfacts.org/product/3017624010701",
        "source_license": "ODbL-1.0",
        "ingredients_text": "sugar, palm oil, hazelnuts (13%), skimmed milk powder (8.7%), fat reduced cocoa (7.4%), emulsifier: lecithins (soya), vanillin",
        "nutrients": {
          "calories_kcal": 539.0,
          "protein_g": 6.3,
          "fat_g": 30.9,
          "sat_fat_g": 10.6,
          "carbs_g": 57.5,
          "fiber_g": null,
          "sugar_g": 56.3,
          "sodium_mg": 43.0,
          "potassium_mg": null,
          "phosphorus_mg": null,
          "calcium_mg": null,
          "fluid_ml": 0.0
        },
        "flags": [],
        "additives": [],
        "quality": [
          "crowd_sourced",
          "no_serving",
          "carbs_available",
          "sodium_from_salt",
          "potassium_unknown",
          "phosphorus_unknown"
        ]
      },
      "pack": {
        "amount": 400.0,
        "unit": "g"
      }
    }
  ];
  /* DEMO_PRODUCTS:END */

  const LOOKUPS_PER_HOUR = 60;
  const LIMIT_MESSAGE = 'Too many barcode lookups this hour. Try again later, or enter the food from its label.';
  const DEMO_NOT_FOUND = 'This demo knows only three sample products, recorded from Open Food Facts: Diet Coke (049000028911), '
    + 'Kraft Macaroni & Cheese (021000658831) and Nutella (3017624010701). Enter this food from its label; in the installed app '
    + 'the server asks Open Food Facts for any product barcode.';
  const LOOKUPS_OFF = 'Barcode lookups are switched off on this server. Enter the food from its label, or ask your admin to '
    + 'turn on Open Food Facts lookups in Settings.';
  // foods.USDA_UNAVAILABLE["not_configured"]
  const NO_USDA_KEY = 'No USDA key is set up. Add your own key in Settings → Food data, or ask your admin to share one.';
  const USDA_NOT_FOUND = 'USDA does not list this barcode. Add it from its label, once: the app keeps the barcode for next time.';
  const USDA_UNREACHABLE = 'USDA could not be reached just now, so this barcode was not looked up. Try again in a minute, or add it from its label.';
  const NO_NUTRITION_USDA = 'USDA knows this product but has no nutrition facts for it. Enter them from the label.';
  const PY_TRUE = new Set(['1', 'on', 't', 'true', 'y', 'yes']);
  const PY_FALSE = new Set(['0', 'off', 'f', 'false', 'n', 'no']);
  const BY_GTIN = new Map(DEMO_PRODUCTS.map((p) => [p.row.gtin, p.row]));
  const PACK_BY_GTIN = new Map(DEMO_PRODUCTS.map((p) => [p.row.gtin, p.pack]));

  // BarcodeLookup: code (1–64 characters, not stripped), format, refresh (pydantic's lax bool); no other field.
  function lookupBody(body) {
    const c = new Check(body);
    if (!c.has('code')) c.err('code', 'Field required');
    else if (typeof body.code !== 'string') c.err('code', 'Input should be a valid string');
    else if (body.code.length < 1) c.err('code', 'String should have at least 1 character');
    else if (body.code.length > 64) c.err('code', 'String should have at most 64 characters');
    else c.out.code = body.code;
    c.choice('format', G.FORMATS, { def: 'unknown' });
    if (!c.has('refresh')) c.out.refresh = false;
    else {
      const v = body.refresh;
      if (typeof v === 'boolean') c.out.refresh = v;
      else if (typeof v === 'number' && (v === 0 || v === 1)) c.out.refresh = v === 1;
      else if (typeof v === 'string' && (PY_TRUE.has(v.toLowerCase()) || PY_FALSE.has(v.toLowerCase()))) c.out.refresh = PY_TRUE.has(v.toLowerCase());
      else c.err('refresh', typeof v === 'string' || (typeof v === 'number' && Number.isInteger(v))
        ? 'Input should be a valid boolean, unable to interpret input' : 'Input should be a valid boolean');
    }
    for (const k of Object.keys(c.body)) if (!['code', 'format', 'refresh'].includes(k)) c.err(k, 'Extra inputs are not permitted');
    return c.done();
  }

  // barcode.off_copy: the person's own food that is Open Food Facts' data as it came, never edited.
  const offCopy = (f) => f.source === 'custom' && (f.source_license || '').includes('ODbL-1.0') && f.created_at === f.updated_at;
  // barcode.mixed: a USDA food with Open Food Facts' numbers in it, saved by an older version. barcode.from_off: any food with its
  // data that the person never corrected.
  const mixed = (f) => f.source === 'usda' && (f.source_license || '').includes('ODbL-1.0');
  const fromOff = (f) => f.source === 'off' || mixed(f) || offCopy(f);
  // barcode.OFF_QUALITY
  const OFF_QUALITY = ['crowd_sourced', 'carbs_available', 'sodium_from_salt', 'prepared_values', 'no_serving', 'serving_weight_unknown'];
  // barcode._take_out_off: what USDA said stays, the numbers filled in from Open Food Facts become unknown. `food` is changed.
  function takeOutOff(food) {
    const codes = (food.quality || []).map(String);
    const filled = codes.filter((q) => q.startsWith('filled_from_off:')).map((q) => q.slice('filled_from_off:'.length));
    const nutrients = { ...(food.nutrients || {}) };
    for (const k of filled) if (k in nutrients) nutrients[k] = null;
    food.nutrients = nutrients;
    food.quality = codes.filter((q) => !q.startsWith('filled_from_') && !OFF_QUALITY.includes(q));
    for (const [code, key] of [['potassium_unknown', 'potassium_mg'], ['phosphorus_unknown', 'phosphorus_mg']]) {
      if (filled.includes(key) && !food.quality.includes(code)) food.quality.push(code);
    }
    food.source_license = KH.off.usdaAttribution().license;
    food.source_url = KH.off.usdaAttribution().url;
  }

  // barcode.recheck_printed, for one food; true when it changed.
  function recheckPrinted(food) {
    if (!['off', 'usda'].includes(food.source) || !food.gtin || food.hidden
      || (food.quality || []).some((c) => ['no_serving', 'prepared_values', 'carbs_available'].includes(String(c)))) return false;
    const after = KH.rules.asPrinted(food.nutrients || {});
    const size = food.source === 'usda' && (food.quality || []).includes('ml_as_g') ? KH.usda.containerMl(food.serving_g, food.serving_desc) : null;
    if (!size && Object.keys(after).every((k) => after[k] === food.nutrients[k])) return false;
    if (size && after.fluid_ml === food.serving_g) after.fluid_ml = size[0];
    if (size) [food.serving_g, food.serving_desc] = size;
    food.nutrients = after;
    return true;
  }
  // barcode.recheck_off, for one food; true when it changed.
  function recheckOff(food) {
    const codes = (food.quality || []).map(String);
    if (food.source !== 'off' || food.hidden || !(food.serving_g >= 100) || codes.some((c) => c === 'no_serving' || c === 'prepared_values'
      || c === 'sodium_zero' || c.startsWith('whole_serving') || c.startsWith('per_serving'))) return false;
    const nutrients = { ...(food.nutrients || {}) };
    const found = KH.off.doubtful(nutrients, food.serving_g, food.ingredients_text, !codes.includes('carbs_available'));
    if (!found.length) return false;
    const doubts = KH.off.settle(nutrients, found, food.serving_g);
    food.nutrients = nutrients;
    food.quality = [...codes, ...doubts, ...[['potassium_unknown', 'potassium_mg'], ['phosphorus_unknown', 'phosphorus_mg']]
      .filter(([code, key]) => nutrients[key] == null && !codes.includes(code)).map(([code]) => code)];
    return true;
  }

  // barcode.ask_again, for a phone that looks things up itself: its saved food may be wrong or incomplete.
  const askAgain = (row) => row.source === 'off' && (row.quality || []).some((c) => /^(whole_serving|per_serving|sodium_zero|two_amounts)/.test(String(c)));

  Object.assign(MockApi.prototype, {
    // barcode.separate_sources, for the foods this phone or browser holds (it keeps no USDA answers): run when they are read back.
    _separateSources() {
      let n = 0;
      for (const f of this._foods || []) if (!f.hidden && mixed(f)) { takeOutOff(f); f.updated_at = this._stamp(); n += 1; }
      for (const f of this._foods || []) {
        const doubted = recheckOff(f);
        if (recheckPrinted(f) || doubted) { f.updated_at = this._stamp(); n += 1; }
      }
      return n;
    },
    // barcode._attributions_of_row
    _attributionsOfRow(row) {
      const license = row.source_license || '';
      const out = [];
      if (license.includes('CC0-1.0') && row.source === 'usda') out.push(KH.off.usdaAttribution());
      if (license.includes('ODbL-1.0') && row.gtin) out.push(KH.off.attribution(row.gtin));
      if (license.includes('CC0-1.0') && row.source !== 'usda') out.push(KH.off.usdaAttribution());
      return out;
    },
    // `pack`: the whole pack's printed size (barcode._pack_of), when this lookup has it.
    // `usda`: what USDA said, for the warning on an Open Food Facts food.
    _barcodeResult(row, gtin14, source, attributions, pack = null, usda = null) {
      const food = this._foodView(row);
      return { food, gtin: gtin14, source, attribution: attributions[0] || null, attributions, quality: food.quality,
        pack: pack || PACK_BY_GTIN.get(gtin14) || null, warning: source === 'off' || offCopy(row) ? KH.off.warning(usda) : null,
        ...(usda === 'not_connected' ? { connect: true } : {}) }; // the phone's page offers to connect a server
    },
    // The person's own custom food with this barcode (newest first), else a shared food they already have.
    _barcodeLocal(gtin14) {
      const newest = (rows) => rows.sort((a, b) => (a.updated_at < b.updated_at ? 1 : a.updated_at > b.updated_at ? -1 : b.id - a.id))[0] || null;
      const own = newest(this._foods.filter((f) => f.source === 'custom' && f.gtin === gtin14 && !f.hidden));
      if (own) return [own, 'local'];
      const shared = (s) => newest(this._foods.filter((f) => f.source === s && f.gtin === gtin14 && !f.hidden && this._foodLinks().has(f.id)));
      const linked = shared('usda') || shared('off');
      return linked ? [linked, linked.source] : [null, ''];
    },
    // barcode.replace_off_food: USDA's food takes the place of the ones with the same barcode that hold Open Food Facts' data. The old row leaves
    // the lists and stays readable by id, so past entries keep their values; the pantry counts the new one.
    _replaceOffFood(gtin14, foodId, own = null) {
      const old = this._foods.filter((f) => f.id !== foodId && ((f.gtin === gtin14 && !f.hidden && (f.source === 'off' || mixed(f))) || (f === own && offCopy(f))));
      for (const f of old) {
        this._foodLinks().add(foodId);
        if (this._pantry) for (const it of this._pantry.items) if (it.food_id === f.id) it.food_id = foodId;
        f.hidden = true;
        f.updated_at = this._stamp();
      }
    },
    // The per-person limit (60 lookups an hour, sliding): 429 with retry_after.
    _takeBarcodeLookup() {
      const now = Date.now();
      const hits = (this._barcodeHits || []).filter((t) => now - t < 3600 * 1000);
      if (hits.length >= LOOKUPS_PER_HOUR) {
        const wait = Math.max(1, Math.ceil((hits[0] + 3600 * 1000 - now) / 1000));
        this._barcodeHits = hits;
        fail(429, LIMIT_MESSAGE, { retry_after: wait });
      }
      hits.push(now);
      this._barcodeHits = hits;
    },
    // barcode.store: the one shared `off` row for the barcode, updated in place; then linked to the person.
    _storeDemoProduct(product) {
      let row = this._foods.find((f) => f.source === 'off' && f.gtin === product.gtin) || null;
      const values = { name: product.name, brand: product.brand, category: product.category, serving_desc: product.serving_desc,
        serving_g: product.serving_g, nutrients: { ...product.nutrients }, flags: [...product.flags], kidney_notes: product.kidney_notes };
      const provenance = { gtin: product.gtin, source_url: product.source_url, source_license: product.source_license,
        ingredients_text: product.ingredients_text, additives: [...product.additives], quality: [...product.quality] };
      if (row) this._updateFood(row.id, { ...values, hidden: false, provenance });
      else row = this._food(this._insertFood({ source: 'off', ...values, ...provenance }));
      this._foodLinks().add(row.id);
      return row;
    },
  });

  // Device mode (design note 38, step 2): the iPhone app asks USDA first, with the person's own key, then Open Food Facts, if the
  // person turned it on, and the page maps the
  // answer with the server's rules (KH.off.trimProduct, mapProduct, row). The answers and errors are the server's (app/barcode.py):
  // only a found product is stored, a product without nutrition facts is a 404 with its name, a miss a 404, a lookup that could
  // not be made a 502. Open Food Facts is asked only when the person picked it (`_offPicked`: the one switch, food.off_consent).
  const UNREACHABLE = 'The food databases could not be reached just now. Try again in a minute, or enter the food from its label.';
  const NO_NUTRITION = 'Open Food Facts knows this product but has no nutrition facts for it. Enter them from the label.';
  const NO_SERVING_WEIGHT = "Open Food Facts lists this product's values per serving but not how much a serving weighs, so they "
    + 'cannot be used. Enter them from the label.';
  const NOT_FOUND_OFF = 'No product with this barcode in Open Food Facts. Enter it from the label; the app keeps the barcode for next time.';
  // Design note 39 §7 (step 3): with a token both ways the person's server looks the barcode up: USDA Branded, then Open Food
  // Facts if the person picked it, then its shared rows, with its own limits and keys. Its answer is kept on this phone
  // (js/mock/foods.js _storeServerFood). The person's switch here is told to the server before it is asked (js/mock/server_account.js
  // tellOff), and an answer with Open Food Facts' data is not taken when they did not pick it (owner, 2026-12-26). When the server
  // cannot be asked, the person is told so and may try again; Open Food Facts is a choice there only when they picked it.
  const SERVER_OFFLINE = 'Your server could not be asked, so this barcode was not looked up in USDA. Try again, or enter the food from its label.';
  const ONLY_OFF = 'Your server has only Open Food Facts\' numbers for this one, and you have Open Food Facts turned off. Add it from its label.';
  const NEEDS_CONNECTING = 'To look barcodes up in USDA, connect this app to your server, or add your own free USDA key in Keys and services. '
    + 'Or add the food from its label.';
  Object.assign(MockApi.prototype, {
    // { result } when the server answered with a food, { failed } with its error answer, or null when the phone must look it up.
    async _serverBarcode(b) {
      const S = M.serverApi;
      if (!S) return null;
      const picked = () => this._offPicked();
      // A paired phone always asks its server, which has USDA (owner, 2026-12-25). When the server cannot be asked, the person
      // hears so and can try again. Open Food Facts is asked instead only when they say so (`backup`).
      const cannot = () => {
        if (b.backup && picked()) return null;
        return fail(502, SERVER_OFFLINE, { gtin: G.normalize(b.code, b.format), reason: 'server_unreachable' });
      };
      if (await S.unreachable()) return cannot();
      if (M.serverAccount) await M.serverAccount.tellOff(this); // the server uses its own copy of the switch: this one's first
      if (!(await S.offers('barcode'))) return null;
      const body = { code: b.code, format: b.format, refresh: b.refresh };
      let res = await S.call('POST', '/api/foods/barcode', { body });
      const ofOff = () => !picked() && res.status === 200 && M.isDict(res.json) && M.isDict(res.json.food) && res.json.food.source === 'off';
      if (ofOff() && M.serverAccount && await M.serverAccount.tellOff(this, true)) res = await S.call('POST', '/api/foods/barcode', { body });
      if (res.offline || res.error || res.status >= 500 && res.status !== 502 && res.status !== 503) return cannot();
      const gtin14 = G.normalize(b.code, b.format);
      // What a server says that did not take the switch (an older one, or a token that only adds): the person's choice here wins.
      const notUsda = (word) => fail(word === 'not_found' || word === 'no_nutrition' ? 404 : 502,
        word === 'not_found' ? USDA_NOT_FOUND : word === 'no_nutrition' ? NO_NUTRITION_USDA : USDA_UNREACHABLE,
        { gtin: gtin14, name: null, checked: { off: 'consent_required', usda: word || 'error' } });
      if (res.status >= 200 && res.status < 300 && res.json && M.isDict(res.json.food)) {
        if (ofOff()) fail(404, ONLY_OFF, { gtin: gtin14, name: res.json.food.name || null, checked: { off: 'consent_required', usda: 'error' } });
        return { result: res.json };
      }
      if (res.status === 503) {
        const services = await M.device.lookup({ kind: 'services' });
        if (services && (services.usda || picked())) return null; // the server cannot look it up; this phone can
        if (res.json && res.json.reason === 'off_consent_required') return notUsda(M.isDict(res.json.checked) ? res.json.checked.usda : null);
      }
      return { failed: res };
    },
    // USDA by barcode with the person's own key (foods.usda_find_by_gtin): { status, food?, pack? }, status as the server's
    // checked.usda. A miss is remembered for a day, and a failed call gives USDA a pause, as on the server.
    async _deviceUsdaBarcode(gtin14) {
      const now = Date.now();
      const misses = this._usdaMisses || (this._usdaMisses = new Map()); // memory only
      if (now - (misses.get(gtin14) || -Infinity) < 24 * 3600 * 1000) return { status: 'not_found' };
      if (now < (this._usdaPausedUntil || 0)) return { status: 'error' };
      const failed = (error) => {
        this._usdaPausedUntil = Date.now() + 30 * 1000;
        return { status: error === 'rate_limited' ? 'paced' : 'error' };
      };
      const ask = async (request) => {
        const answer = await M.device.lookup(request);
        if (answer.error) return { error: answer.error };
        try { const data = JSON.parse(answer.json); return M.isDict(data) ? { data } : { error: 'refused' }; } catch (e) { return { error: 'refused' }; }
      };
      for (const form of G.usdaCandidates(gtin14)) {
        const found = await ask({ kind: 'usdaSearch', q: form, branded: true });
        if (found.error) return failed(found.error);
        const hit = (Array.isArray(found.data.foods) ? found.data.foods : [])
          .find((f) => M.isDict(f) && G.looseGtin14(f.gtinUpc) === gtin14 && Number.isInteger(f.fdcId) && f.fdcId > 0);
        if (!hit) continue;
        const got = await ask({ kind: 'usdaFood', fdcId: hit.fdcId });
        if (got.error) return failed(got.error);
        const code = G.looseGtin14(got.data.gtinUpc);
        if (code !== null && code !== gtin14) break;
        let mapped;
        try { mapped = KH.usda.mapRecord(got.data, hit.fdcId); } catch (e) { return failed('refused'); }
        const n = KH.usda.row(mapped, hit.fdcId).nutrients;
        if (!['calories_kcal', 'carbs_g', 'protein_g', 'fat_g'].some((k) => n[k] != null)) return { status: 'no_nutrition', name: mapped.kwargs ? mapped.kwargs.name : null };
        const view = this._usdaFromRecord({ ...got.data, gtinUpc: gtin14 }, hit.fdcId);
        return { status: 'found', food: this._food(view.id), pack: KH.off.packSize(got.data.packageWeight) };
      }
      misses.set(gtin14, now);
      return { status: 'not_found' };
    },
    // `kept`: the Open Food Facts food the person already has, asked about only to see whether USDA has the product.
    async _deviceBarcode(gtin14, row, stands, source, kept) {
      const standing = (word) => this._barcodeResult(row, gtin14, source, this._attributionsOfRow(row), null, word);
      try { this._takeBarcodeLookup(); } catch (e) { if (kept) return standing('paced'); throw e; }
      const services = await M.device.lookup({ kind: 'services' });
      // No key on this phone: a paired server that did not answer could not be asked; with no server, connecting one is the way.
      const state = M.serverApi ? (await M.serverApi.check()).state : 'not_paired';
      const none = state === 'both' ? 'not_configured' : state === 'offline' || state === 'error' ? 'error' : 'not_connected';
      const byUsda = services.usda ? await this._deviceUsdaBarcode(gtin14) : { status: none };
      const usda = byUsda.status;
      if (usda === 'found') {
        this._replaceOffFood(gtin14, byUsda.food.id, row);
        return this._barcodeResult(byUsda.food, gtin14, 'usda', this._attributionsOfRow(byUsda.food), byUsda.pack);
      }
      if (kept) return standing(usda);
      if (!this._offPicked()) { // Open Food Facts is not asked, and the answer says what USDA said
        const checked = { off: 'consent_required', usda };
        if (usda === 'not_found') fail(404, USDA_NOT_FOUND, { gtin: gtin14, name: null, checked });
        if (usda === 'no_nutrition') fail(404, NO_NUTRITION_USDA, { gtin: gtin14, name: byUsda.name || null, checked });
        if (usda === 'paced') fail(429, 'Too many barcode lookups just now. Try again in a minute.', { retry_after: 60, gtin: gtin14, checked });
        if (usda === 'error') fail(502, USDA_UNREACHABLE, { gtin: gtin14, checked });
        fail(503, usda === 'not_connected' ? NEEDS_CONNECTING : NO_USDA_KEY, { reason: usda, gtin: gtin14, checked });
      }
      if (!services.off) await M.device.lookup({ kind: 'enableOff' }); // the person picked it in the page: the app may fetch from it
      const answer = await M.device.lookup({ kind: 'offProduct', code: G.offCode(gtin14), fields: KH.off.FIELDS.join(',') });
      const contribute = KH.off.CONTRIBUTE_URL + G.offCode(gtin14);
      if (answer.error === 'rate_limited') fail(429, 'Too many barcode lookups just now. Try again in a minute.', { retry_after: 60, gtin: gtin14 });
      let doc = null;
      if (!answer.error) { try { doc = JSON.parse(answer.json); } catch (e) { doc = null; } }
      const missing = answer.error === 'not_found' || (doc && doc.status === 'failure');
      if (!missing && (answer.error || !doc || typeof doc.product !== 'object' || doc.product === null)) {
        if (stands) return standing(usda);
        fail(502, UNREACHABLE, { gtin: gtin14, checked: { off: 'error', usda } });
      }
      if (missing) {
        if (stands) return standing(usda);
        fail(404, NOT_FOUND_OFF, { gtin: gtin14, name: null, checked: { off: 'not_found', usda }, contribute_url: contribute });
      }
      let product = KH.off.trimProduct(doc.product);
      if (KH.off.wantsServing(product)) { // the label's own numbers for one serving; the first answer stands without them
        const more = await M.device.lookup({ kind: 'offLabel', code: G.offCode(gtin14) });
        let label = null;
        try { label = more.error ? null : JSON.parse(more.json); } catch (e) { label = null; }
        const nutrition = label && M.isDict(label.product) ? label.product.nutrition : null;
        if (M.isDict(nutrition)) product = KH.off.trimProduct({ ...product, nutrition: { ...nutrition, aggregated_set: null } });
      }
      const mapped = KH.off.mapProduct(product, gtin14);
      if (mapped.status !== 'found') {
        if (stands) return standing(usda);
        const noWeight = (mapped.quality || []).includes('serving_weight_unknown');
        fail(404, noWeight ? NO_SERVING_WEIGHT : NO_NUTRITION, { gtin: gtin14, name: mapped.name, checked: { off: 'not_found', usda },
          contribute_url: contribute });
      }
      const stored = this._storeDemoProduct(KH.off.row(mapped, gtin14));
      return this._barcodeResult(stored, gtin14, 'off', [KH.off.attribution(gtin14)], KH.off.packSize(KH.off.trimProduct(doc.product).quantity), usda);
    },
  });

  route('POST', '/api/foods/barcode', function ({ body }) {
    // `backup` is this page's own word, never the server's: the person chose Open Food Facts while their server cannot be asked.
    const backup = !!(KH.flags && KH.flags.DEVICE) && M.isDict(body) && body.backup === true;
    const b = lookupBody(backup ? Object.fromEntries(Object.entries(body).filter(([k]) => k !== 'backup')) : body);
    b.backup = backup;
    let gtin14;
    try { gtin14 = G.normalize(b.code, b.format); } catch (e) {
      if (!(e instanceof G.GtinError)) throw e;
      fail(400, e.message, { reason: e.reason });
    }
    const kind = G.classify(gtin14);
    if (kind !== 'retail') fail(400, G.CLASS_MESSAGES[kind], { reason: kind, gtin: gtin14 });

    const [row, source] = this._barcodeLocal(gtin14);
    const copy = !!row && offCopy(row);
    if (row && !fromOff(row) && (source === 'local' || !b.refresh)) return this._barcodeResult(row, gtin14, source, this._attributionsOfRow(row));

    const picked = this._offPicked();
    const stands = row && (picked || !fromOff(row)) ? row : null; // Open Food Facts not picked: its food is not the answer
    const kept = !!stands && (!b.refresh || source === 'local'); // answered without asking Open Food Facts again

    if (KH.flags && KH.flags.DEVICE && M.device) {
      const standing = () => this._barcodeResult(row, gtin14, source, this._attributionsOfRow(row), null, 'error');
      return this._serverBarcode(b).catch((e) => { if (kept) return { standing: true }; throw e; }).then((served) => {
        if (!served) return this._deviceBarcode(gtin14, row, stands, source, kept && !(source !== 'local' && askAgain(row)));
        if (served.standing) return standing();
        if (served.failed) {
          if (stands) return standing(); // nothing better was found
          return M.serverApi.failWith(served.failed);
        }
        const r = served.result;
        // An older server's food with both sources in it: only what USDA said is kept.
        if (r.food.source === 'usda' && (r.food.source_license || '').includes('ODbL-1.0')) r.attributions = null;
        const stored = this._storeServerFood(r.food);
        if (mixed(stored)) takeOutOff(stored);
        const attributions = Array.isArray(r.attributions) ? r.attributions : this._attributionsOfRow(stored);
        const kind = r.source === 'local' ? 'local' : stored.source === 'custom' ? 'local' : r.source || stored.source;
        if (stored.source === 'usda') this._replaceOffFood(gtin14, stored.id, row);
        const result = this._barcodeResult(stored, gtin14, kind, attributions, M.isDict(r.pack) ? r.pack : null);
        // The server knows why USDA did not answer. An older one sends no `warning` at all, and asks Open Food Facts first.
        if (result.warning) result.warning = typeof r.warning === 'string' ? r.warning : r.warning === undefined ? KH.off.warning('old_server') : result.warning;
        return result;
      });
    }
    // USDA first, as on the server; the demo has no USDA key, so it is never usable.
    const usda = this._effectiveSetting('food.usda_branded_barcode', null).value ? 'not_configured' : 'disabled';
    const standing = (word) => this._barcodeResult(row, gtin14, source, this._attributionsOfRow(row), null, word);
    try { this._takeBarcodeLookup(); } catch (e) { if (kept) return standing('paced'); throw e; }
    if (kept) return standing(usda);
    const u = this._currentUser();
    const offEnabled = !!this._effectiveSetting('food.off_enabled', null).value;
    const consent = !!this._effectiveSetting('food.off_consent', u.id).value;
    const product = BY_GTIN.get(gtin14) || null;
    const offStatus = !offEnabled ? 'disabled' : !consent ? 'consent_required' : product ? 'found' : 'not_found';
    const checked = { off: offStatus, usda };
    if (offStatus === 'found') {
      const stored = this._storeDemoProduct(product);
      return this._barcodeResult(stored, gtin14, 'off', [KH.off.attribution(gtin14)], null, usda);
    }
    if (stands) return standing(usda); // a refresh found nothing new
    if (offStatus === 'consent_required') {
      fail(503, usda === 'disabled' ? LOOKUPS_OFF : NO_USDA_KEY, { reason: usda === 'disabled' ? 'lookups_off' : usda, gtin: gtin14, checked });
    }
    if (offStatus === 'disabled') fail(503, LOOKUPS_OFF, { reason: 'lookups_off', gtin: gtin14, checked });
    fail(404, DEMO_NOT_FOUND, { gtin: gtin14, name: null, checked, contribute_url: KH.off.CONTRIBUTE_URL + G.offCode(gtin14) });
    return null;
  });

  Object.assign(M, { DEMO_PRODUCTS, barcodeLookupBody: lookupBody });
})();
