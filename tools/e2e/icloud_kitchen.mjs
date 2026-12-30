#!/usr/bin/env node
// Walks the kitchen's screens on an iPhone size and an iPad size that share one iCloud (a stand-in, tests/js/icloud_lab.mjs): pantry,
// shopping, meal prep, batches, pots, Today, Plan, recipes, Add and Settings, with changes on both while offline (design note 58).
//
//   python3 scripts/build_preview.py --device /tmp/khdev && node tools/e2e/icloud_kitchen.mjs /tmp/khdev /tmp/walk
//
// Needs Playwright for Node. Prints PASS and FAIL lines, keeps pictures in the second folder, and exits 1 when something failed.
import http from 'node:http'; import { readFileSync, readdirSync, mkdirSync } from 'node:fs'; import { dirname, extname, join, relative, sep } from 'node:path'; import { fileURLToPath } from 'node:url'; import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
let pw; try { pw = require('playwright'); } catch { pw = createRequire('/usr/lib/node_modules/')('playwright'); }
const TYPES={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.woff2':'font/woff2'};
const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const { cloud } = await import('../../tests/js/icloud_lab.mjs');
async function lab(dir, out) {
  mkdirSync(out,{recursive:true});
  // Only the files the folder holds are served: the address is looked up in this list and never becomes a path.
  const files = new Map(readdirSync(dir,{recursive:true,withFileTypes:true}).filter(f=>f.isFile()).map(f=>{ const p=join(f.parentPath,f.name); return ['/'+relative(dir,p).split(sep).join('/'), p]; }));
  files.set('/', files.get('/index.html'));
  const srv = http.createServer((q,r)=>{ const p=files.get(decodeURIComponent(q.url.split('?')[0])); if(!p){r.writeHead(404);r.end();return;} r.writeHead(200,{'content-type':TYPES[extname(p)]||'application/octet-stream'}); r.end(readFileSync(p)); });
  await new Promise(k=>srv.listen(0,'127.0.0.1',k)); const base=`http://127.0.0.1:${srv.address().port}`;
  const browser = await pw.chromium.launch(); const c = cloud();
  const device = async (name, width, height, opt={}) => {
    const ctx = await browser.newContext({ viewport:{width,height}, hasTouch:true, isMobile: width<500 });
    const d = { name, errors:[], offline:false, paired:false, ctx, api:opt.api||null };
    await ctx.exposeBinding('__bridge', async (_s, req) => {
      if (/^icloud/.test(req.kind) && d.offline && req.kind!=='icloudStatus') return { error:'offline' };
      if (/^(icloud|serverInfo)/.test(req.kind)) return c.handle(req, d);
      if (req.kind==='serverApi' && d.paired && d.api) return d.offline ? { error:'offline' } : d.api(req);
      if (req.kind==='services') return { ok:true, off:false, usda:false, scan:true };
      if (req.kind==='aiStatus') return { ok:true, available:false, reason:'x' };
      if (req.kind==='serverApi') return { error:'not_paired' };
      return { error:'off_off', message:'off' };
    });
    await ctx.addInitScript(()=>{ window.webkit={messageHandlers:{ bridge:{postMessage:(r)=>window.__bridge(JSON.parse(JSON.stringify(r)))}, safetyCopy:{postMessage(){}}, phone:{postMessage(){}} }}; });
    const page = await ctx.newPage(); d.page=page; page.setDefaultTimeout(6000);
    page.on('pageerror',e=>d.errors.push(String(e))); page.on('console',m=>{ if(m.type()==='error') d.errors.push(m.text()); });
    await page.goto(base+'/index.html#today'); await page.waitForSelector('#sheet-welcome[open]');
    d.tap=(s)=>page.locator(s).first().click({timeout:6000}); d.text=(s)=>page.locator(s).first().innerText({timeout:4000});
    d.btn=(t,scope='')=>page.locator(`${scope} button:visible`,{hasText:new RegExp('^\\s*'+t+'\\s*$')}).first().click({timeout:6000});
    d.go=async(h)=>{ await page.evaluate(x=>{ const [v]=x.split('/'); if (location.hash==='#'+x) return; location.hash='#'+x; if (KH.state.view!==v) KH.router.show(v); }, h); await page.waitForTimeout(500); };
    d.sync=async()=>{ await page.evaluate(()=>KH.mock.icloud.run({force:true})); await page.waitForTimeout(600); };
    d.shot=async(n)=>{ await page.screenshot({path:`${out}/${name}-${n}.png`}); };
    d.req=(m,p,b)=>page.evaluate(([m,p,b])=>KH.request(m,p,b??undefined),[m,p,b]);
    d.wide=()=>page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    return d;
  };
  return { c, base, browser, device, close: async()=>{ await browser.close(); srv.close(); } };
}

const DIR = process.argv[2] || '/tmp/khdev'; const OUT = process.argv[3] || '/tmp/walk';
const L = await lab(DIR, OUT); const a = await L.device('iphone',390,844), b = await L.device('ipad',834,1112);
let bad=0; const ok=(n,v,more='')=>{ if(!v) bad++; console.log((v?'PASS ':'FAIL ')+n+(v?'':'  '+JSON.stringify(more).slice(0,600))); };
const flat=(s)=>s.replace(/\s+/g,' ');
for (const d of [a,b]) { await d.tap('#welcome-next'); for (const [id,v] of [['stage','3a'],['diabetes','none']]) if (await d.page.locator('#welcome-'+id).isVisible()) await d.page.selectOption('#welcome-'+id,v); await d.tap('#welcome-about-next'); await d.tap('#welcome-icloud'); await d.page.waitForTimeout(500); await d.tap('#welcome-backup-next'); await d.tap('#welcome-ai-next'); await d.tap('#welcome-done'); await d.page.waitForTimeout(300); }
const w=(d,ms=500)=>d.page.waitForTimeout(ms);
const both=async()=>{ await a.sync(); await b.sync(); await a.sync(); };
const body=async(d,s)=>flat(await d.text(s));
const add=async(d,f)=>{ await d.tap('#kp-add'); await d.page.fill('#pantry-name',f.name); if(f.food){ await d.page.fill('#pantry-food',f.food); await w(d,700); await d.shot('foodsearch'); await d.page.locator('#sheet-pantry .row-btn, #sheet-pantry li button').filter({hasText:new RegExp(f.food,'i')}).first().click(); }
 if(f.place) await d.page.locator('#pantry-place label',{hasText:f.place}).click(); if(f.packs!=null) await d.page.fill('#pantry-packs',String(f.packs)); if(f.g) await d.page.locator('#sheet-pantry').getByLabel(/Grams in a full pack/).fill(String(f.g)); if(f.best) await d.page.fill('#pantry-best',f.best);
 await d.btn('Add','#sheet-pantry .sheet-foot'); await w(d,700); };
await b.go('kitchen/pantry'); await a.go('kitchen/pantry');
await add(a,{name:'Rice bag',food:'rice',place:'Cupboard',packs:2,g:1000}); await add(a,{name:'Milk',place:'Fridge',packs:3,g:500,best:'2027-01-01'}); await add(a,{name:'Beans',packs:4});
await a.shot('pantry1'); await both();
let t=await body(b,'#kx-pantry'); ok('iPad pantry page shows the three without reopening', /Rice bag/.test(t)&&/Milk/.test(t)&&/Beans/.test(t),t); await b.shot('pantry1');
// both change, offline
a.offline=b.offline=true;
await a.tap('[aria-label="One more pack of Rice bag"]'); await w(a);  await b.tap('[aria-label="One pack fewer of Milk"]'); await w(b);
await a.tap('[aria-label="Edit Milk"]'); await w(a); await a.page.locator('#pantry-place label',{hasText:'Freezer'}).click(); await a.btn('Save','#sheet-pantry'); await w(a,700);
await b.tap('[aria-label="Edit Beans"]'); await w(b); await b.shot('editsheet'); await b.btn('Remove','#sheet-pantry'); await w(b,300); await b.shot('removeconfirm'); await b.btn('Remove','#sheet-pantry .confirm-actions'); await w(b,700);
await both(); a.offline=b.offline=false; await both();
const card=async(d,n)=>flat(await d.page.locator('.kp-card',{hasText:n}).first().innerText().catch(()=>'gone'));
for (const d of [a,b]) { ok(d.name+' rice 3 packs', /3 packs/.test(await card(d,'Rice bag')), await card(d,'Rice bag')); const m=await card(d,'Milk'); ok(d.name+' milk 2 packs', /2 packs/.test(m), m); ok(d.name+' milk in freezer', /Freezer/.test(await body(d,'#kx-pantry')), await body(d,'#kx-pantry')); ok(d.name+' beans gone', await card(d,'Beans')==='gone'); await d.shot('pantry2'); }
// shopping
await a.go('kitchen/pantry'); await a.page.locator('.kp-card',{hasText:'Milk'}).locator('button',{hasText:'To the list'}).click(); await w(a);
await a.go('kitchen/lists'); await b.go('kitchen/lists'); await w(b);
const put=async(d,n,m)=>{ await d.page.fill('#lists-add-name',n); if(m) await d.page.fill('#lists-add-amount',m); await d.btn('Add','#lists-add'); await w(d,400); };
await put(a,'Bread','1'); await put(a,'Tea'); await put(b,'Bread','2'); await put(b,'Eggs','12');
await a.page.evaluate(()=>document.activeElement.blur()); await b.page.evaluate(()=>document.activeElement.blur());
await both(); for (const d of [a,b]) { t=await body(d,'#lists-items'); ok(d.name+' one bread, all four', (t.match(/Bread/g)||[]).length===1&&/Tea/.test(t)&&/Eggs/.test(t)&&/Milk/.test(t),t); await d.shot('lists1'); }
a.offline=b.offline=true; const tick=(d,n)=>d.page.locator('#lists-items .shop-item',{hasText:n}).locator('label').click();
await tick(a,'Eggs'); await w(a); await b.page.locator('[aria-label="Edit Eggs"]').click(); await b.page.locator('.lists-row-edit input').nth(1).fill('24'); await b.btn('Save','.lists-row-edit'); await w(b);
await b.page.locator('[aria-label="Edit Tea"]').click(); await b.btn('Remove','.lists-row-edit'); await b.btn('Remove','.confirm-actions'); await w(b);
a.offline=b.offline=false; await both(); for (const d of [a,b]) { t=await body(d,'#lists-items'); ok(d.name+' eggs 24 in the cart, tea gone', /In the cart.*Eggs 24/i.test(t)&&!/Tea/.test(t),t); }
// clear to pantry on b while a editing
await a.page.locator('[aria-label="Edit Bread"]').click(); await b.tap('#lists-to-pantry'); await b.btn('Add to the pantry','.confirm-actions'); await w(b,600); await both();
ok('iphone keeps the open row editor', await a.page.locator('.lists-row-edit').count()===1); await a.btn('Cancel','.lists-row-edit'); await w(a,900); t=await body(a,'#lists-items'); ok('then shows eggs gone', !/Eggs/.test(t),t);
await b.go('kitchen/pantry'); await a.go('kitchen/pantry'); for (const d of [a,b]) ok(d.name+' eggs in the pantry once', await d.page.locator('.kp-card',{hasText:'Eggs'}).count()===1);
await a.go('kitchen/lists'); await b.go('kitchen/lists'); await w(b); await a.shot('lists2'); 
// new list, rename, delete, on both
await b.tap('#lists-new'); await b.page.fill('#lists-edit-name','Lake'); await b.btn('Save','#lists-editor'); await w(b); await put(b,'Ice'); await b.page.evaluate(()=>document.activeElement.blur()); await both(); t=await body(a,'#lists-chips'); ok('iphone sees Lake',/Lake/.test(t),t);
await a.page.locator('.lists-chip',{hasText:'Lake'}).click(); await w(a); await a.tap('#lists-edit'); await a.page.fill('#lists-edit-name','Lake house'); await a.btn('Save','#lists-editor'); await w(a); await both(); t=await body(b,'#lists-chips'); ok('ipad sees the new name',/Lake house/.test(t),t);
await b.tap('#lists-edit'); await b.tap('#lists-delete'); await b.btn('Delete','.confirm-actions'); await w(b,600); await both(); t=await body(a,'#kitchen-lists'); ok('iphone: list gone, another one shown',!/Lake/.test(t),t); await a.shot('lists3'); await b.shot('lists3');
ok('buy again on ipad', /Eggs/.test(await body(b,'#shop-again').catch(()=>'')), await body(b,'#kx-shop')); ok('buy again on iphone', /Eggs/.test(await body(a,'#shop-again').catch(()=>'')));
await a.shot('lists4');

// ---- meal prep, pots and batches ----
const S='#sheet-prep'; const press=(d,t,s)=>d.btn(t,s);
const foods=await a.req('GET','/api/foods?q=oats&limit=5'); const banana=(await a.req('GET','/api/foods?q=banana, raw&limit=3')).foods[0]; const oats=foods.foods[0]; 
await a.req('POST','/api/meals',{name:'Jar oats',meal_hint:'breakfast',servings_made:1,items:[{food_id:oats.id,servings:1},{food_id:banana.id,servings:1}]});
await a.go('kitchen/pantry'); await add(a,{name:'Oats box',food:oats.name.split(',')[0],place:'Cupboard',packs:1,g:1000}); await add(a,{name:'Bananas',food:'Banana, raw',place:'Cupboard',packs:1,g:1000});
await a.go('kitchen/prep'); await b.go('kitchen/prep'); await a.tap('#prep-new'); await w(a); await a.page.locator(S+' .make-card',{hasText:'Jar oats'}).click(); await w(a); await a.page.fill('#prep-containers','4'); await a.shot('prep-setup'); await press(a,'Prep now',S); await w(a,600); await press(a,'They are ready',S); await w(a,600); await a.shot('prep-finish'); await a.page.fill('#prep-days','2'); await press(a,'Done',S); await w(a,1200);
await both(); await w(b); t=await body(b,'#prep-body'); ok('ipad prep page shows the jars by itself',/Jar oats 4 of 4 left/.test(t),t); await b.shot('prep1');
const stock=async(d,n)=>flat(await d.page.locator('.kp-card',{hasText:n}).first().innerText().catch(()=>'gone'));
await b.go('kitchen/pantry'); t=await stock(b,'Oats box');  await b.go('kitchen/prep');
a.offline=b.offline=true;
await press(a,'Eat one','#prep-body'); await w(a,600); await a.shot('eat'); await press(a,'Log it',S); await w(a,900);
await press(b,'Eat one','#prep-body'); await w(b,600); await b.page.locator(S+' label',{hasText:'Dinner'}).click(); await press(b,'Log it',S); await w(b,900);
await b.page.locator('.prep-open',{hasText:'Jar oats'}).click(); await w(b); await b.shot('prepdetail'); await press(b,'Throw one out',S); await w(b,300); await b.page.locator(S+' .confirm-actions button').nth(1).click(); await w(b,700); await press(b,'Close',S);
await both(); a.offline=b.offline=false; await both(); await w(a); await w(b);
for (const d of [a,b]) { t=await body(d,'#prep-body'); ok(d.name+' one jar left of 4',/Jar oats 1 of 4 left/.test(t),t); await d.go('today'); await w(d,700); t=await body(d,'#view-today'); ok(d.name+' Today lists both jars', (t.match(/Oats/gi)||[]).length>=2, t); await d.shot('today1'); await d.go('plan'); await w(d,900); t=await body(d,'#view-plan'); ok(d.name+' Plan has the planned jars',/Jar oats|Oats/i.test(t),t.slice(0,500)); await d.shot('plan1'); }
// Today: take from pantry on add, then delete on the other
// batches: a pot cooked together
await a.go('kitchen/prep'); await b.go('kitchen/prep'); await a.tap('#cook-new'); await w(a); await a.page.fill('#cook-name','Soup'); await a.btn('Start an empty pot','#sheet-cook'); await w(a,600); await both();
t=await body(b,'#prep-body'); ok('ipad sees the pot',/Cooking now Soup/.test(t),t);
await b.btn('Open','#prep-body'); await w(b,600);
const pot=async(d,food,g)=>{ await d.tap('#cook-more'); await w(d,300); await d.page.fill('#cook-q',food); await w(d,800); await d.page.locator('#sheet-cook .row-btn').first().click(); await w(d,400); await d.page.fill('#cook-amount',String(g)); await d.btn('It is in','#sheet-cook'); await w(d,600); };
a.offline=b.offline=true; await pot(a,'carrots',200); await pot(b,'onions',150); a.offline=b.offline=false; await both(); await w(a,10500);
for (const d of [a,b]) { t=await body(d,'#sheet-cook'); ok(d.name+' open pot shows both foods',/carrot/i.test(t)&&/onion/i.test(t),t); await d.shot('pot'); }
await a.btn('Everything is in','#sheet-cook'); await w(a,400); await a.page.fill('#cook-extra','650').catch(()=>{}); await a.shot('potfinish'); await a.btn('Save the batch','#sheet-cook'); await w(a,900); await a.shot('batchsaved'); await a.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); await both(); await w(b,10500); await b.shot('potgone'); 
await b.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); await w(b,900);
t=await body(b,'#prep-body'); ok('ipad shows the batch, pot gone, without reopening',/Batches Soup 1000 g left/.test(t)&&!/Cooking now/.test(t),t);
const bowl=async(d,g)=>{ await d.page.locator('[aria-label="Log a bowl: Soup"]').click(); await w(d,600); await d.shot('bowl'); const inp=d.page.locator('dialog[open] input[type=number]').first(); await inp.fill(String(g)); await d.page.locator('dialog[open] .sheet-foot button.primary').first().click(); await w(d,900); await d.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); await w(d); };
a.offline=b.offline=true; await bowl(a,300); await bowl(b,200); await both(); a.offline=b.offline=false; await both(); await w(b);
for (const d of [a,b]) { t=await body(d,'#prep-body'); ok(d.name+' 500 g left',/Soup 500 g left/.test(t),t); }
await b.go('kitchen/prep'); await b.page.locator('.prep-open',{hasText:'Jar oats'}).click(); await w(b); await b.btn('Remove',S); await w(b,300); await b.page.locator(S+' .confirm-actions button').nth(1).click(); await w(b,700); await both(); t=await body(a,'#prep-body'); ok('prep removed on both',!/Jar oats/.test(t),t);

// ---- recipes, photos, Add and Settings ----
let before=''; const step=async(n,f)=>{ try { await f(); } catch(e) { ok('step '+n,false,String(e).slice(0,300)); for(const d of [a,b]) { await d.shot('err-'+n); await d.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); } } };
const food=async(q)=>(await a.req('GET','/api/foods?q='+encodeURIComponent(q)+'&limit=3')).foods[0]; const ban=banana;
await a.req('POST','/api/meals',{name:'Banana porridge',meal_hint:'breakfast',servings_made:2,items:[{food_id:oats.id,servings:2},{food_id:ban.id,servings:1}]});
await a.go('kitchen/pantry'); await both();
await step('recipe',async()=>{
 await b.go('kitchen/recipes'); await w(b,800); t=await body(b,'#kx-library'); ok('ipad recipes show it',/Banana porridge/.test(t),t.slice(0,300)); await b.shot('recipes');
 const id=(await b.req('GET','/api/recipes')).recipes.find(x=>x.name==='Banana porridge').id; await b.go('kitchen/recipe/'+id); await w(b,900); await b.shot('recipe'); t=await body(b,'#kx-recipe');  });
await step('make',async()=>{ before=(await body(a,'#kx-pantry')).match(/Bananas .*?left/)?.[0]||''; await b.page.locator('#kx-recipe button:visible',{hasText:/Cooked it|I cooked/}).first().click(); await w(b,700); await b.shot('cooked');  });
await step('cooked2',async()=>{ const dlg=b.page.locator('dialog[open]').first(); if(await dlg.count()) await dlg.locator('.sheet-foot button.primary, .sheet-foot .btn.primary').first().click(); else { await b.page.locator('#kx-recipe .confirm-row input[type=checkbox]').check(); await b.page.locator('#kx-recipe .confirm-actions button').nth(1).click(); } await w(b,900); await b.shot('cooked3'); await b.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); await both(); await a.go('kitchen/recipes'); await a.go('kitchen/pantry'); await w(a,600); t=await body(a,'#kx-pantry'); ok('cooked on the ipad: bananas went out of the iphone\'s pantry',before&&before!==(t.match(/Bananas .*?left/)||[''])[0],[before,t]);  });
await step('photo',async()=>{ const png=Buffer.from(await b.page.screenshot({type:'jpeg',quality:60})); await a.tap('[aria-label="Take a photo of Oats box"]'); await w(a,600); await a.shot('photosheet'); await a.page.locator('dialog[open] input[type=file]').last().setInputFiles({name:'x.jpg',mimeType:'image/jpeg',buffer:png}); await w(a,1500); await a.shot('photosheet2'); await a.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); await both(); await b.go('kitchen/pantry'); await w(b,800); ok('photo on both',await a.page.locator('.kp-photo img').count()===1&&await b.page.locator('.kp-photo img').count()===1); await b.shot('photo'); 
  });
await step('weigh',async()=>{ await b.tap('[aria-label="Weigh Oats box"]'); await w(b,600); await b.shot('weigh');  await b.page.evaluate(()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())); });
await step('add',async()=>{ await a.go('add'); await w(a,500); await a.page.locator('#view-add input[type=search]').first().fill('oats box'); await w(a,1200); t=await body(a,'#view-add'); ok('Add search finds the pantry item',/Oats box/.test(t),t.slice(0,400)); await a.shot('add'); });
await step('settings',async()=>{ for(const d of [a,b]) { await d.go('settings'); await w(d,700); await d.page.locator('#set-icloud').scrollIntoViewIfNeeded(); await w(d,300); await d.shot('settings'); }  await a.tap('#set-icloud-erase'); await w(a,300); await a.shot('erase'); await a.btn('Delete the copy','#set-icloud'); await w(a,900);  await b.sync(); await w(b,400);  for(const d of [a,b]) ok(d.name+' keeps its pantry',(await d.req('GET','/api/pantry')).items.length>1); });
await step('help',async()=>{ await a.go('kitchen/pantry'); });

for (const d of [a,b]) { ok(d.name+' no errors',!d.errors.length,d.errors); ok(d.name+' no sideways scroll',await d.wide()<=0); }
console.log(`${bad} failed`); await L.close(); process.exit(bad ? 1 : 0);
