// Browser test of the mods page and the two firmware pages, at laptop (1280 px) and phone (390 px) width.
//
//   NODE_PATH=<global node_modules> node tests/ui_smoke.mjs [screenshot dir]
//
// Starts tests/ui_server.py (the real page on the unit tests' fake setup and test van, real login), and serves the
// I/O extension's page (firmware/io_board/web_page.h) and the micro sensor's page (firmware/microsensor/web/page.html)
// with made-up status answers. Needs Playwright with Chromium. Exits 1 when a check fails.

import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { readFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const shots = process.argv[2] || '';
if (shots) mkdirSync(shots, { recursive: true });
const failures = [];
const check = (cond, msg) => { if (!cond) { failures.push(msg); console.log('FAIL:', msg); } else console.log('ok  :', msg); };
const shot = (page, name) => shots ? page.screenshot({ path: `${shots}/${name}.png` }) : null;

// ---- the Pi's page server
const server = spawn('python3', [join(ROOT, 'tests', 'ui_server.py'), '0'], { stdio: ['ignore', 'pipe', 'inherit'] });
const { port, password } = await new Promise((resolve, reject) => {
  let out = '';
  server.stdout.on('data', d => { out += d; const m = out.match(/listening on (\d+) password (\S+)/); if (m) resolve({ port: m[1], password: m[2] }); });
  server.on('exit', c => reject(new Error('ui_server.py stopped: ' + c)));
  setTimeout(() => reject(new Error('ui_server.py did not start')), 20000);
});
const base = `http://127.0.0.1:${port}`;
const auth = 'Basic ' + Buffer.from('x:' + password).toString('base64');

const browser = await chromium.launch();
const WIDTHS = [1280, 390];

async function newPage(width, headers) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: 1, extraHTTPHeaders: headers || {} });
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(String(e)));
  // a 401 is the locked page asking, on purpose
  page.on('console', m => { if (m.type() === 'error' && !/status of 40[01]/.test(m.text())) page.errors.push(m.text()); });
  page.on('response', r => { if (r.status() >= 500) page.errors.push(r.status() + ' ' + r.url().replace(/^https?:\/\/[^/]+/, '')); });
  page.on('dialog', d => d.accept());
  return page;
}
const noHScroll = page => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
const section = async (page, name) => { await page.locator('#tabs button.nv', { hasText: name }).click(); await page.waitForTimeout(400); };
// explanation text on screen: blocks of 8+ words that are mostly plain words (not values like "13.1 V · 4 A")
const WORD_BUDGET = 25;
function explanationWords() {
  const counts = [], hits = [];
  const walk = el => {
    if (!el.offsetParent) return;
    if (['BUTTON', 'SELECT', 'INPUT', 'TEXTAREA', 'svg', 'TABLE', 'PRE', 'CODE', 'NAV', 'OL'].includes(el.tagName) || el.closest('#tabs, .chart, table, pre')) return;
    const txt = (el.children.length === 0 ? el.innerText : [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ')).trim();
    const tok = txt.split(/\s+/).filter(Boolean);
    if (tok.length >= 8 && tok.filter(x => /[a-z]{2,}/i.test(x) && !/\d/.test(x)).length / tok.length >= 0.7) { counts.push(tok.length); hits.push(txt.slice(0, 60)); }
    [...el.children].forEach(walk);
  };
  walk(document.querySelector('main') || document.body);
  return [counts.reduce((a, x) => a + x, 0), hits];
}
const card = (page, title) => page.locator('.card', { has: page.locator('h3', { hasText: title }) }).first();

try {
  for (const w of WIDTHS) {
    // ---- 1. locked: readings open, settings need the login
    let page = await newPage(w);
    await page.goto(base + '/#home');
    await page.locator('#tabs button.nv').first().waitFor();
    check((await page.locator('#tabs button.nv').count()) === 6, `${w}: six sections in the bar (Alarm is one)`);
    await page.getByRole('button', { name: 'Unlock' }).first().waitFor();
    check((await page.locator('.htile').count()) === 0, `${w}: without the PIN Home shows no readings, only Unlock`);
    await shot(page, `${w}-01-home-locked`);

    // unlock through the page's own dialog
    await page.getByRole('button', { name: 'Unlock' }).first().click();
    await page.locator('#wiz input[type=password]').fill(password);
    await page.locator('#wiz input[type=password]').press('Enter');
    await page.getByRole('button', { name: /^Unlocked/ }).waitFor();
    check(true, `${w}: the password unlocks the page`);
    check(page.errors.length === 0, `${w}: no errors while locked/unlocking: ` + page.errors.join(' | '));
    await page.context().close();

    // ---- 2. unlocked: every section
    page = await newPage(w, { Authorization: auth });
    await page.goto(base + '/#home');
    await page.getByRole('button', { name: /^Unlocked/ }).waitFor();
    await page.locator('.htile', { hasText: 'Outlook' }).waitFor();
    check(true, `${w}: Home has the Outlook tile`);
    check((await page.locator('.hsec', { has: page.locator('h3', { hasText: /^System$/ }) }).locator('.htile').count()) === 1, `${w}: Home has the system health tile`);
    // the switches tile is a normal tile, never squashed by the on/off switch style (.sw)
    const swBox = await page.locator('.hsec', { has: page.locator('h3', { hasText: 'Switches & inputs' }) }).locator('.htile').boundingBox();
    check(swBox && swBox.width > 180 && swBox.height > 150, `${w}: Home switches tile has its full size (${swBox && Math.round(swBox.width)}x${swBox && Math.round(swBox.height)})`);
    for (const sec of ['Energy', 'Climate', 'Levels', 'Switches & inputs', 'Alarm'])
      check((await page.locator('.hsec h3', { hasText: sec }).count()) === 1, `${w}: Home has the ${sec} section`);
    for (const t of ['Fresh water', 'Grey water', 'Gas'])
      check((await page.locator('.hsec', { has: page.locator('h3', { hasText: 'Levels' }) }).locator('.htile', { hasText: t }).count()) === 1, `${w}: Levels has ${t}`);
    {   // a refresh with nothing new keeps every tile (no blink on the phone)
      const kept = await page.evaluate(async () => { document.querySelectorAll('.htile').forEach(t => { t._k = 1; }); await homeRefresh();
        const all = [...document.querySelectorAll('.htile')]; return all.filter(t => t._k).length >= all.length - 3; });
      check(kept, `${w}: a Home refresh keeps the tiles that did not change`);
    }
    check(await noHScroll(page), `${w}: Home fits the width`);
    await shot(page, `${w}-02-home`);

    await section(page, 'Devices');
    check((await page.locator('.devlist .lrow').count()) >= 5, `${w}: Devices lists the devices`);
    check((await page.locator('.devlist .hbig, .devlist .ovv').count()) === 0, `${w}: Devices shows status only, no readings`);
    check((await page.locator('#devchip .chip').count()) === 1, `${w}: the devices chip is in the top bar`);
    await page.evaluate(() => selectTab('geofence', 'settings'));
    await page.locator('#alarmsave').waitFor();
    check((await page.locator('#main button', { hasText: /^Save$/ }).count()) === 1, `${w}: Alarm settings have one Save for everything`);
    await page.evaluate(() => selectTab('gas', 'settings'));
    await page.locator('#main h2', { hasText: 'Gas settings' }).waitFor();
    check(true, `${w}: Gas has a settings page`);
    const said = await page.evaluate(() => {
      const form = { fields: { dew_warning: { def: { type: 'bool', label: 'Condensation warning' } },
                               dew_margin: { def: { type: 'float', label: 'Condensation margin', unit: '°C' } } } };
      toast(savedText(form, { dew_warning: 'yes' })[0]);
      return [document.querySelector('#toast').textContent, savedText(form, { dew_margin: '2' })[0]];
    });
    check(said[0] === '✓Condensation warning on' && said[1] === 'Condensation margin: 2 °C', `${w}: a save says what changed in words (${said})`);
    await section(page, 'Devices');
    check(await noHScroll(page), `${w}: Devices fits the width`);
    await shot(page, `${w}-03-devices`);

    await section(page, 'Automations');
    await page.locator('#rules').getByRole('button', { name: '+ New rule' }).waitFor();
    check((await page.locator('#main h2', { hasText: /^(Heater|Water|Messages|Your rules)$/ }).count()) >= 3, `${w}: Automations is grouped by topic`);
    check((await page.getByText('Frost guard').count()) >= 1, `${w}: Automations has the frost guard`);
    const before = await page.locator('#rules .schedrow').count();
    await page.getByRole('button', { name: '+ New rule' }).click();
    await page.locator('#wiz[open]').waitFor();
    await page.locator('#wiz input[type=text]').first().fill('Smoke ' + w);
    await page.locator('#wiz button.btn.primary', { hasText: 'Save' }).click();
    await page.locator('#wiz').waitFor({ state: 'hidden' });
    await page.locator('#rules .schedrow', { hasText: 'Smoke ' + w }).waitFor();
    check((await page.locator('#rules .schedrow').count()) === before + 1, `${w}: a new rule is saved and listed`);
    check(await noHScroll(page), `${w}: Automations fits the width`);
    await shot(page, `${w}-04-auto`);
    await page.locator('#rules .schedrow', { hasText: 'Smoke ' + w }).locator('.schedtap').click();
    await page.locator('#wiz button.btn.danger', { hasText: 'Delete' }).click();
    await page.locator('dialog#ask[open]').getByRole('button', { name: 'OK' }).click();   // asked in the page
    await page.locator('#wiz').waitFor({ state: 'hidden' });
    await page.waitForTimeout(400);
    check((await page.locator('#rules .schedrow', { hasText: 'Smoke ' + w }).count()) === 0, `${w}: the rule can be deleted`);

    await section(page, 'History');
    await card(page, 'How long can we stay?').waitFor();
    check((await card(page, 'Day by day').locator('.usrow').count()) >= 3, `${w}: History has the day-by-day table`);
    await page.locator('.chart svg').first().waitFor();
    check(true, `${w}: History draws the graphs`);
    check(await noHScroll(page), `${w}: History fits the width`);
    await shot(page, `${w}-05-history`);

    await section(page, 'Settings');
    await page.locator('.lrow', { hasText: 'Wi-Fi' }).first().waitFor();
    check(await page.locator('.lrow', { hasText: 'PIN & backup' }).count() === 1 && await page.locator('.lrow', { hasText: 'iPhone app' }).count() === 1,
      `${w}: Settings lists Wi-Fi, Backup and iPhone app`);
    check((await card(page, 'System health').count()) === 1, `${w}: Settings has the system health card`);
    check(await noHScroll(page), `${w}: Settings fits the width`);
    await shot(page, `${w}-06-settings`);
    await page.goto(base + '/#backup');
    await card(page, 'Backup').waitFor();
    check(true, `${w}: the Backup page has the backup card`);
    await page.goto(base + '/#iphone');
    const iphone = page.locator('#iphone');
    await iphone.waitFor();
    check(await iphone.getByRole('link', { name: 'Open via Tailscale' }).getAttribute('href') === 'http://100.79.242.32:8088/'
      && await iphone.getByRole('link', { name: 'Open in the van' }).getAttribute('href') === 'http://192.168.1.10:8088/',
      `${w}: the iPhone card opens the page via Tailscale and in the van`);
    check(await page.locator('#connchip').textContent() === 'Van Wi-Fi', `${w}: the header says the page is on the van network`);

    // a few pages behind the sections
    for (const [hash, text] of [['update', 'Venus OS mods'], ['heater', 'Heater'], ['battery/settings', 'recommended LiFePO4'], ['water', 'Fresh water'], ['pi', 'Raspberry Pi']]) {
      await page.goto(base + '/#' + hash);
      await page.getByText(text).first().waitFor();
      check(await noHScroll(page), `${w}: #${hash} shows "${text}" and fits the width`);
    }
    await shot(page, `${w}-07-pi`);
    // Update asks in the page (iPhone Safari can drop window.confirm, and then the tap did nothing)
    await page.goto(base + '/#update');
    const updBtn = page.locator('#updbody button').filter({ hasText: /^(Update|Reinstall)$/ }).first();
    await updBtn.waitFor();
    await updBtn.click();
    await page.locator('dialog#ask[open]').waitFor({ timeout: 3000 }).catch(() => {});
    check(await page.locator('dialog#ask[open]').count() === 1, `${w}: Update now asks in the page`);
    await shot(page, `${w}-07a-update-ask`);
    await page.locator('dialog#ask').getByRole('button', { name: 'Cancel' }).click();
    check(await page.locator('dialog#ask[open]').count() === 0 && await page.locator('#prog-mods').count() === 0,
      `${w}: Cancel closes the question and starts nothing`);
    // the order: the server says who waits, Update all shows where it is
    await page.route('**/api/update_check*', async r => {
      const x = await r.fetch(), j = await x.json();
      await r.fulfill({ json: { ...j, installed: 'a'.repeat(40), latest: 'b'.repeat(40), available: true,
        waits: { mods: null, io: 'Update Venus OS mods first.', ms: 'Update Venus OS mods first.' }, all: null } });
    });
    await page.goto(base + '/#overview');
    await page.goto(base + '/#update');
    await page.locator('#updall').getByRole('button', { name: 'Update all' }).waitFor();
    check(await page.locator('#sendercard button', { hasText: 'Waits' }).isDisabled()
      && await page.locator('#msfwcard button', { hasText: 'Waits' }).count() === await page.locator('#msfwcard button').count(),
      `${w}: the I/O extension and the sensors wait for the mods`);
    await shot(page, `${w}-07b-update-order`);
    await page.unroute('**/api/update_check*');
    await page.route('**/api/update_check*', async r => {
      const x = await r.fetch(), j = await x.json(), on = 'Update all is running.';
      await r.fulfill({ json: { ...j, waits: { mods: on, io: on, ms: on }, all: { state: 'running', msg: 'I/O extension…', done: ['Venus OS mods'] } } });
    });
    await page.goto(base + '/#overview');
    await page.goto(base + '/#update');
    await page.locator('#updall').getByRole('button', { name: 'Stop' }).waitFor();
    check(/I\/O extension….*Done: Venus OS mods/s.test(await page.locator('#updall').innerText())
      && await page.locator('#updbody button', { hasText: 'Waits' }).isDisabled(), `${w}: Update all shows where it is`);
    await shot(page, `${w}-07c-update-all`);
    await page.unroute('**/api/update_check*');
    await page.goto(base + '/#connect');
    await page.locator('#netdevs .lrow').nth(3).waitFor();
    check(await page.locator('#netdevs .lrow').count() === 4 && await page.locator('#netdevs .lrow', { hasText: 'I/O extension' }).getByRole('link').count() === 1,
      `${w}: Wi-Fi lists every device, the I/O extension with a link to its page`);
    check(await page.locator('.netrow').count() === 3 && await page.locator('.netrow.cur', { hasText: 'Starlink' }).count() === 1,
      `${w}: Wi-Fi lists the networks with the Pi's own`);
    // joining: the password can be shown, the devices come along unless told not to; nothing is sent on Cancel
    await page.getByRole('button', { name: 'Other network…' }).click();
    const wiz = page.locator('#wiz');
    check(await wiz.locator('input[type=password]').count() === 1 && await wiz.getByLabel('Take the other devices along').isChecked(), `${w}: Wi-Fi: Other network asks name and password, devices come along`);
    await wiz.getByText('Show password').click();
    check(await wiz.locator('input[type=password]').count() === 0, `${w}: Wi-Fi: the password can be shown`);
    await wiz.getByRole('button', { name: 'Cancel' }).click();
    if (w === 390) {                                  // one join at a time: the test van is shared
    await page.locator('.netrow', { hasText: 'Campsite guest' }).getByRole('button', { name: 'Connect' }).click();
    await wiz.getByRole('button', { name: 'Connect' }).click();
    await page.locator('#joinmsg .wmsg').waitFor();
    check(/Connecting|devices go first/.test(await page.locator('#joinmsg').innerText()), `${w}: Wi-Fi says what the join is doing`);
    }
    await page.getByText('When the van Wi-Fi is gone', { exact: true }).click();
    check(await page.getByText('Hotspot password').isVisible() && await page.locator('.swline', { hasText: 'Venus OS access point' }).locator('.sw.on').count() === 1,
      `${w}: Wi-Fi: the phone hotspot and the access point are in one fold`);
    check(await noHScroll(page), `${w}: Wi-Fi fits the width`);
    await shot(page, `${w}-07b-connect`);
    check(page.errors.length === 0, `${w}: no errors on the unlocked pages: ` + page.errors.join(' | '));
    await page.context().close();
  }

  // ---- 2a. the iPhone on the Alarm page: status, log, and the set-up in Settings
  for (const w of [390, 1280]) {
    const page = await newPage(w, { Authorization: auth });
    let phone = { phone_set: false, phone_here: null, phone_away: null, phone_log: [], ble: { paired: false, fresh: true }, bt: 0 };
    const posts = [];
    page.on('dialog', d => d.dismiss());
    await page.route('**/api/security*', async route => {
      const rq = route.request();
      if (rq.method() === 'POST') { posts.push(rq.url().split('/api/')[1] + ' ' + rq.postData()); return route.fulfill({ json: { ok: true, message: 'x' } }); }
      const r = await route.fetch(); return route.fulfill({ json: Object.assign(await r.json(), phone) });
    });
    await page.route('**/api/sender_cmd', route => { posts.push('cmd ' + route.request().postData()); return route.fulfill({ json: { ok: true } }); });
    await page.goto(base + '/#geofence');
    const card = page.locator('#iphonecard');
    await card.locator('.chip').waitFor();
    check(/Not set up/i.test(await card.innerText()), `${w}: the Alarm page says the iPhone is not set up`);
    await card.locator('button', { hasText: 'Set up' }).click();
    await card.locator('#ph-ble').waitFor();
    check(/Bluetooth is off/.test(await card.innerText()) && await card.locator('button', { hasText: 'Pair' }).count() === 0, `${w}: iPhone set-up offers to switch the Bluetooth on first`);
    await card.locator('button', { hasText: 'Switch on' }).first().click();
    phone = Object.assign(phone, { bt: 1 });
    await page.evaluate(() => { selectTab('geofence', ''); selectTab('geofence', 'settings'); });
    await card.locator('button', { hasText: 'Pair the iPhone' }).click();
    await page.locator('dialog[open] button, #dlg[open] button').last().click();
    await card.locator('.help', { hasText: 'Van alarm' }).waitFor();
    check(posts[0] === 'cmd c=bt+on' && posts.some(x => x === 'security_phone action=pair'), `${w}: pairing starts from the mods page: ${posts.join(' | ')}`);
    await shot(page, `${w}-iphone-pairing`);
    const now = Math.floor(Date.now() / 1000);
    phone = { phone_set: true, phone_here: true, phone_away: false, phone_how: 'bluetooth', phone_seen_ago: 12, webhook: true, webhook_token: 'abc', webhook_hold_h: 12,
      phone_log: [[now - 600, 'here'], [now - 9000, 'away'], [now - 90000, 'here']], ble: { paired: true, fresh: true, seen: 12, rssi: -62 }, bt: 1 };
    await page.reload();
    await page.evaluate(() => selectTab('geofence', 'settings'));
    await card.locator('summary').first().click();
    check(/Paired · seen just now · -62 dBm/.test(await card.innerText()) && await card.locator('input[readonly]').first().inputValue().then(v => /token=abc&event=arrive$/.test(v)), `${w}: iPhone set-up shows the pairing and the Shortcuts link`);
    check(await noHScroll(page), `${w}: iPhone set-up fits the width`);
    await shot(page, `${w}-iphone-settings`);
    await page.evaluate(() => selectTab('geofence', ''));
    await card.locator('.hkv').first().waitFor();
    check(/In the van/i.test(await card.innerText()) && /Bluetooth, -62 dBm/.test(await card.innerText()) && (await card.locator('.hkv b').allInnerTexts()).join() === 'Came,Left,Came', `${w}: the Alarm page shows where the iPhone is, how it was found and when it came and left`);
    await shot(page, `${w}-iphone`);
    // the position on the map (OwnTracks)
    Object.assign(phone, { track_token: 'pos1', track_ago: 240 });
    await page.route('**/api/geofence', async route => route.fulfill({ json: { ok: true, gps: { lat: 52.09, lon: 5.12 }, gps_found: true, gps_fix: true, home: null, radius: 200, track: [],
      phone: { lat: 52.1, lon: 5.14, acc: 40, batt: 63, ago: 240, distance_m: 1764 } } }));
    await page.evaluate(() => { selectTab('home', ''); selectTab('geofence', ''); });
    await page.locator('#phonepos', { hasText: 'from the camper' }).waitFor();
    check(/^iPhone 1[.,]8 km from the camper · 4 min ago · battery 63 %$/.test(await page.locator('#phonepos').innerText())
      && (await page.locator('.fmap .phone').count()) === 1 && (await page.locator('.fmap .van').count()) === 1, `${w}: the map shows the iPhone and the camper: ${await page.locator('#phonepos').innerText()}`);
    await page.locator('.fmap').scrollIntoViewIfNeeded();
    await shot(page, `${w}-iphone-map`);
    await page.evaluate(() => selectTab('geofence', 'settings'));
    await card.locator('#ph-pos summary').click();
    const cfg = await card.locator('#ph-pos a').evaluate(a => JSON.parse(atob(new URL(a.href).searchParams.get('inline'))));
    check(cfg._type === 'configuration' && cfg.mode === 3 && /\/api\/phone_position\?token=pos1$/.test(cfg.url), `${w}: one tap sets OwnTracks up (${cfg.url})`);
    check(await noHScroll(page), `${w}: the position set-up fits the width`);
    await shot(page, `${w}-iphone-map-settings`);
    await page.close();
  }

  // ---- 2b. little text: every page at phone width stays under a budget of explanation words, help is behind ⓘ
  {
    const page = await newPage(390, { Authorization: auth });
    await page.goto(base + '/#home');
    await page.locator('#tabs button.nv').first().waitFor();
    const ids = await page.evaluate(() => TABS.map(t => t[0]));
    const over = [];
    for (const id of ids) for (const view of ['', '/settings']) {
      await page.goto(base + '/#' + id + view);
      await page.waitForTimeout(900);
      const [n, hits] = await page.evaluate(explanationWords);
      if (n > WORD_BUDGET) over.push(`#${id}${view}: ${n} words (${hits.join(' | ')})`);
    }
    check(over.length === 0, `every page has at most ${WORD_BUDGET} words of explanation` + (over.length ? ': ' + over.join('; ') : ''));
    await page.goto(base + '/#climate/settings');
    const tip = page.locator('.itip').first();
    await tip.waitFor();
    const help = page.locator('.field .help').first();
    check(await help.isHidden(), 'setting help is hidden');
    await tip.click();
    check(await help.isVisible(), 'ⓘ shows the setting help');
    check(page.errors.length === 0, 'no errors while walking every page: ' + page.errors.join(' | '));
    await page.context().close();
  }

  // ---- 3. the backup file
  const r = await fetch(base + '/api/backup', { headers: { Authorization: auth } });
  const b = await r.json();
  check(r.ok && b.venusosmods_backup === 1 && 'config.ini' in b.files, 'the backup holds config.ini');
  check((await fetch(base + '/api/backup')).status === 401, 'the backup needs the login');

  // ---- 4. the firmware pages, served from the sources with made-up answers
  const ioHeader = readFileSync(join(ROOT, 'firmware/io_board/web_page.h'), 'utf8');
  const ioHtml = ioHeader.slice(ioHeader.indexOf('R"HTML(') + 7, ioHeader.lastIndexOf(')HTML"'));
  const msHtml = readFileSync(join(ROOT, 'firmware/microsensor/web/page.html'), 'utf8');
  const io = { io: 1, fw: '5.10', power: { v: 12.74, low: false, low_v: 11.8, cal: 1 }, ebl: { on: true, mains: true, busy: false, result: 'on' },
    fresh: { mm: 412, l: 28.9, cap: 100, pct: 28.9 }, water: { present: true, c: 9.4, name: 'Water temperature' }, grey: { rods: 4, mask: 3, wet: 2, fault: false },
    out: [{ n: 1, name: 'Light', on: true, relay: false, load: true, mode: 'twoway' }, { n: 2, name: 'Output 2', on: false, relay: false, load: false, mode: 'direct' }],
    in: [{ n: 1, name: 'Input 1', v: true, active: true, when: 'high' }, { n: 2, name: 'Door', v: false, active: false, when: 'high' }],
    usb: { on: false }, tilt: { ok: true, pitch: 1.2, roll: -0.6, moving: false, raise: 91, wheels: [0, 28, 72, 91] },
    climate: { ok: true, c: 14, rh: 85, dew: 12.5, off: 0, name: 'Living area' }, truma: {}, lin: {}, fw_ota: { rolled_back: false, trial: false },
    unused: ['out2'], use: ['ebl', 'out1', 'out2', 'usb', 'in1', 'in2', 'in3', 'fresh', 'grey', 'water', 'climate', 'tilt', 'truma'].map(k => ({ k, l: k, used: k !== 'out2' })) };
  io.out[1].used = false;
  const ioStatus = { version: '5.10', fw_latest: '5.22', fw_check: '', fw_checked_s: 300, ap_on: true, pi_ago_s: 5, sta_ip: '192.168.1.40', sta_ssid: 'Van', io,
    known: ['Van', 'Camping'], join: { ssid: 'Camping', st: 'failed', msg: "Wrong password for 'Camping'. Back on 'Van'." },
    grey: { rods: 4, mask: 3, wet: 2, mv: [900, 850, 120, 100], pins: [4, 5, 6, 7], thr: 500 },
    truma: { lin: 'ok', heat: 1, set: 21, room: 19.5, water: 'off', wt: 18, fan: 'eco', op: 'on', tr: { id: 3, age: 9000, st: [900, 2100, 2300, 4100], res: 'ok', code: 0, offers: 1, merged: 0 } }, tanks: [{ n: 1, name: 'Fresh 100', cap: 100 }], tank: 1, zero_mm: 2 };
  const msStatus = { id: 'd4e5f6', type: 'presence', name: 'Van presence', fw: '1.0.3', up: 7300, detect: 'LD2410', led_on: true,
    net: { up: true, ssid: 'Van', rssi: -55, ap: false, ap_name: 'microsensor-d4e5f6', known: ['Van'], ip: '192.168.1.51' }, link: { paired: true, pi: '192.168.1.10' },
    ota: { state: 'idle', latest: '1.0.3', newer: false, rolled_back: false, trial: false },
    radar: { ok: true, fw: '2.44', present: true, moving: true, mv_cm: 180, still: true, st_cm: 240, range_cm: 450, gate_cm: 75, gm: [80, 60, 40, 30, 20, 10, 5, 3, 2], gs: [50, 70, 40, 20, 10, 5, 4, 3, 2], calib_s: 0 },
    alarm: { armed: false, intrusion: false, state: 'disarmed' } };
  const msConfig = { fields: [{ g: 'Radar', k: 'move_sens', l: 'Moving sensitivity', t: 'g', v: [50, 50, 40, 40, 40, 40, 30, 30, 30] },
    { g: 'LED', k: 'led_mode', l: 'LED', t: 'e', v: 'auto', o: 'off:Off|auto:Auto|on:On' }, { g: 'General', k: 'name', l: 'Name', t: 's', v: 'Van presence' }] };
  const fwPages = [
    ['io', ioHtml, ioStatus, {}, ['overview', 'ebl', 'fresh', 'grey', 'outputs', 'inputs', 'usb', 'tilt', 'climate', 'truma', 'wifi', 'system'], 'Light'],
    ['ms', msHtml, msStatus, msConfig, ['Status', 'Wi-Fi', 'Settings', 'System'], 'Van presence']];
  for (const [name, html, status, config, tabs, marker] of fwPages) {
    for (const w of WIDTHS) {
      const page = await newPage(w);
      await page.route('http://fw.test/**', route => {
        const path = new URL(route.request().url()).pathname;
        if (path === '/') return route.fulfill({ contentType: 'text/html', body: html });
        if (path === '/api/status') return route.fulfill({ json: status });
        if (path === '/api/config') return route.fulfill({ json: config });
        if (path === '/api/wifiscan') return route.fulfill({ json: name === 'io' ? [{ s: 'Van', r: -50, o: false, k: true }, { s: 'Cafe', r: -75, o: true, k: false }] : [] });
        return route.fulfill({ json: {} });
      });
      await page.goto('http://fw.test/');
      await page.getByText(marker).first().waitFor();
      let fits = true;
      const wordy = [];
      for (const t of tabs) {
        await page.evaluate(([n, t]) => { if (n === 'io') show(t); else [...document.querySelectorAll('nav button')].find(x => x.textContent === t).click(); }, [name, t]);
        await page.waitForTimeout(150);
        if (!await noHScroll(page)) { fits = false; console.log('     too wide:', name, t, w); }
        const [n, hits] = await page.evaluate(explanationWords);
        if (n > WORD_BUDGET) wordy.push(`${t}: ${n} words (${hits.join(' | ')})`);
      }
      check(fits, `${name} firmware page at ${w}: every tab fits the width`);
      if (name === 'io') {
        // a newer firmware on GitHub shows on every tab with one Install button, and in System → Firmware (first card)
        check(await page.locator('#fwban').isVisible() && /5\.22 available/.test(await page.locator('#fwban').innerText()), 'io firmware page: a newer version shows a banner with Install');
        check(await page.evaluate(() => document.querySelector('#t-system .card h2').textContent) === 'Firmware', 'io firmware page: Firmware is the first card under System');
        // parts in use (5.26): one switch per part; a part that is not used is left off the page
        check(await page.locator('#use .sw').count() === 13 && await page.locator('#use .sw.on').count() === 12, 'io firmware page: System → Parts in use has a switch per part');
        check(!(await page.locator('#ov').innerText()).includes('Output 2'), 'io firmware page: an output that is not used is left off the Overview');
        // Outputs and Inputs: one list each, every item with its name, an In use tick and its settings next to it
        await page.evaluate(() => show('outputs'));
        check(await page.locator('#outs .io').count() === 2 && await page.locator('#outs .io input[type=checkbox]:checked').count() === 1 &&
          await page.locator('#outs .io.off select').count() === 0 && await page.locator('#outs .io:not(.off) select').count() === 1, 'io firmware page: Outputs list both outputs, the unused one with just its tick');
        await page.evaluate(() => show('inputs'));
        check(await page.locator('#ins .io').count() === 2 && await page.locator('#ins .io input.nmx').count() === 2, 'io firmware page: Inputs list every input with its name');
        await page.evaluate(() => show('ebl'));
        check(await page.locator('#t-ebl .sw').count() === 1 && await page.locator('#ebl-k[type=checkbox]').count() === 1, 'io firmware page: 12 V is one switch and one start-up tick');
        check(!(await page.evaluate(() => TABS.map(t => t[0]))).includes('power'), 'io firmware page: no Battery tab');
        // Wi-Fi (5.28): saved networks, nearby networks, and how the last join went right under them
        await page.evaluate(() => show('wifi')); await page.waitForTimeout(400);
        check(await page.locator('#wf-known .net').count() === 2 && await page.locator('#wf-known').innerText().then(t => /connected/.test(t)), 'io firmware page: Wi-Fi lists the saved networks, the current one connected');
        check(await page.locator('#wf-nets .net').count() === 2 && /saved/.test(await page.locator('#wf-nets').innerText()), 'io firmware page: Wi-Fi lists the networks nearby, saved ones marked');
        check(/Wrong password/.test(await page.locator('#wf-msg').innerText()) && await page.locator('#wf-msg.err').count() === 1, 'io firmware page: a wrong password shows right under the list');
      }
      check(wordy.length === 0, `${name} firmware page at ${w}: at most ${WORD_BUDGET} words of explanation per tab` + (wordy.length ? ': ' + wordy.join('; ') : ''));
      await shot(page, `${w}-fw-${name}`);
      check(page.errors.length === 0, `${name} firmware page at ${w}: no errors: ` + page.errors.join(' | '));
      await page.context().close();
    }
  }

  // ---- the dashboard (the test van) on an upright phone: every page fits the width, nothing sticks out on the right
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    await ctx.addInitScript(a => { try { sessionStorage.setItem('venusAuth', a); } catch (e) { /* none */ } }, auth);
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(base + '/dashboard');
    await page.waitForFunction(() => S.data && S.data.authed);
    const wide = [];
    for (const pg of ['home', 'energy', 'bms', 'levels', 'climate', 'heater', 'weather', 'tilt', 'fridge', 'switches', 'venus']) {
      await page.evaluate(pg => { S.page = pg; render(); }, pg);
      await page.waitForTimeout(100);
      const out = await page.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        return [...document.querySelectorAll('#page *')].filter(e => { const b = e.getBoundingClientRect(); return b.width && (b.right > vw + 1 || b.left < -1); })
          .slice(0, 3).map(e => e.tagName + '.' + e.getAttribute('class'));
      });
      if (out.length) wide.push(pg + ': ' + out.join(', '));
      await shot(page, `dash-390-${pg}`);
    }
    check(wide.length === 0, 'dashboard at 390: every page fits the width' + (wide.length ? ': ' + wide.join('; ') : ''));
    // scrolled down, the heading with Back stays at the top and takes a tap (on the iPhone it sat under the clock)
    {
      const vp = page.viewportSize();
      await page.setViewportSize({ width: vp.width, height: 400 });
      await page.evaluate(() => { S.page = 'switches'; render(); window.scrollTo(0, 5000); });
      await page.waitForTimeout(100);
      const top = await page.evaluate(() => { const e = document.querySelector('.ph .back'), b = e.getBoundingClientRect();
        return [scrollY, b.top, e.contains(document.elementFromPoint(b.left + 10, b.top + 10))]; });
      check(top[0] > 0 && top[1] >= 0 && top[2], 'dashboard at 390: Back stays reachable when scrolled: ' + top);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.setViewportSize(vp);
    }
    // the van level is read about every second while its page is open
    {
      let live = 0;
      const count = r => { if (/\/api\/dashboard\?page=tilt$/.test(r.url())) live++; };
      page.on('request', count);
      await page.evaluate(() => { S.page = 'tilt'; render(); });
      await page.waitForTimeout(3500);
      page.off('request', count);
      check(live >= 2 && live <= 5, 'dashboard: Van level refreshes every second while it is open: ' + live + ' in 3.5 s');
    }
    // car radio (?view=car): fits a wide, a split and an upright screen; large targets; On and Off are separate
    {
      const car = await ctx.newPage(), sent = [];
      car.on('pageerror', e => errors.push(e.message));
      await car.addInitScript(() => { window.asked = []; window.VanApp = { version: () => '1.5.0', battery: () => '{"level":50,"charging":true}', setAuth() {}, setSun() {},
        setAlarm: () => asked.push('alarm'), snapshot: () => asked.push('photo'), sleep: () => asked.push('sleep'), openSettings: () => asked.push('settings'), drivingView: () => false, setDriving() {} }; });
      car.on('request', r => { if (r.method() === 'POST') sent.push(new URL(r.url()).pathname + ' ' + r.postData()); });
      await car.goto(base + '/dashboard?view=car');
      await car.waitForFunction(() => S.data && S.link && S.page === 'car' && document.querySelector('.car'));
      const bad = [];
      for (const [w, h] of [[1333, 800], [1000, 600], [1024, 600], [640, 360], [500, 600], [600, 1000]]) {
        await car.setViewportSize({ width: w, height: h });
        await car.waitForTimeout(80);
        const r = await car.evaluate(() => {
          const W = innerWidth, H = innerHeight, out = [];
          for (const e of document.querySelectorAll('.car button, .car .cp > *, .cfoot div')) { const b = e.getBoundingClientRect(), p = (e.closest('.cp') || document.body).getBoundingClientRect();
            if (b.right > W + 1 || b.bottom > Math.min(H, p.bottom) + 1 || b.left < -1) out.push('cut ' + (e.id || e.className.baseVal || e.className || e.textContent)); }
          if (document.querySelector('.clev').getBoundingClientRect().height < (H < 700 && W < H ? 60 : 120)) out.push('van drawing too small');
          for (const e of document.querySelectorAll('.car button')) { const b = e.getBoundingClientRect(); if (b.height < 44) out.push('low ' + e.textContent); }
          for (const e of document.querySelectorAll('.cb, .cfoot div')) if (e.scrollWidth > e.clientWidth + 1) out.push('text ' + e.textContent);
          return out;
        });
        if (r.length) bad.push(w + 'x' + h + ': ' + r.join(', '));
        await shot(car, `car-${w}x${h}`);
      }
      check(!bad.length, 'car page: everything fits and is large enough' + (bad.length ? ': ' + bad.join(' | ') : ''));
      await car.setViewportSize({ width: 1000, height: 600 });
      check(await car.locator('#car-level').innerText() === 'Raise rear left 9 cm' && await car.locator('.clev .wh').count() === 4, 'car page: which wheel to raise, and cm per wheel');
      check(!/12 V/.test(await car.locator('.car').innerText()), 'car page: no 12 V switch');
      await car.locator('[data-act=carheat][data-v=off]').click();
      await car.locator('[data-act=carheat][data-v=on]').click();
      const st = await car.locator('#car-heat').innerText();
      await car.waitForTimeout(400);
      check(st === 'Starting…' && sent.some(x => /^\/api\/truma /.test(x) && /heat=on/.test(x) && /room=21/.test(x)), 'car page: On sends 21 °C and shows Starting…: ' + st);
      await car.locator('[data-act=appset]').click();
      await car.evaluate(() => reportPhone());
      check((await car.evaluate(() => asked.join())) === 'settings' && !sent.some(x => x.startsWith('/api/phone')), 'car page: opens the app settings, never the camera, the sleep screen or the phone battery');
      await car.locator('.cp[data-page=tilt]').click();
      await car.locator('[data-act=tiltzero]').click();
      const asks = await car.locator('#confirm.on').count();
      check(asks === 1 && !sent.some(x => /tilt/.test(x)), 'Van level: Set as level asks on the page itself');
      check(await car.evaluate(() => carBack() && S.page === 'tilt' && carBack() && S.page === 'car' && carBack() === false), 'car page: Back closes the question, then the page, then the app');
      await car.evaluate(() => { S.data.sources = [{ kind: 'alternator', charging: true, a: 20, service: 'x', name: 'Orion' }]; S.page = 'energy'; driveCheck(S.data); S.driveOn = Date.now() - 11000; driveCheck(S.data); render(); });
      check(await car.evaluate(() => S.page === 'car' && !document.querySelector('.car [data-page=home]') && !document.querySelector('.drive')), 'car page: with the engine running only the large buttons');
      await car.evaluate(() => { S.link = false; render(); });
      check(await car.locator('.cb:not([disabled])').count() === 0 && /No connection to the van/.test(await car.locator('.car').innerText()), 'car page: without the van nothing can be tapped');
      await car.close();
    }
    // the CP plus's clock on the Heater page
    {
      const mods = await ctx.newPage();
      mods.on('pageerror', e => errors.push(e.message));
      await mods.goto(base + '/#heater');
      const card = mods.locator('.card', { hasText: 'CP plus clock' }).last();
      await card.waitFor();
      check(/06:02/.test(await card.innerText()) && await card.locator('button').isEnabled(), 'mods page: the Heater page shows the CP plus clock and can set it');
      await shot(mods, 'mods-390-heater-clock');
      await mods.close();
    }
    const heaterHead = await page.evaluate(() => { S.page = 'heater'; render(); return document.querySelector('.ph .r').textContent; });
    check(heaterHead === '', 'dashboard: the heater page shows the room temperature once (in the dial)');
    // the dial: only the knob turns it (a finger in the middle or elsewhere on the ring scrolls past and changes
    // nothing); the change shows at once with the step line from the Pi's job
    {
      const sent = [];
      await page.exposeFunction('noteSend', c => sent.push(c));
      await page.evaluate(() => { const old = window.api; window.api = (p, form, a) => { if (p === '/api/truma' && form) noteSend(JSON.stringify(form)); return old(p, form, a); }; });
      const box = await page.locator('#dial').boundingBox();
      const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
      const before = await page.evaluate(() => $('dial-set').textContent);
      await page.mouse.move(cx, cy); await page.mouse.down(); await page.mouse.move(cx, cy - 60); await page.mouse.up();
      const ring = box.width / 2 * (230 / 2 - 11) / (230 / 2);       // on the ring, at the bottom left: far from the knob
      await page.mouse.move(cx - ring * 0.7, cy + ring * 0.7); await page.mouse.down(); await page.mouse.up();
      await page.waitForTimeout(200);
      check(await page.evaluate(() => $('dial-set').textContent) === before && sent.length === 0, 'dashboard: a touch off the knob does not change the dial');
      const k = await page.locator('#dial-knob').boundingBox();
      await page.mouse.move(k.x + k.width / 2, k.y + k.height / 2); await page.mouse.down();
      await page.mouse.move(cx + ring, cy, { steps: 5 }); await page.mouse.up();   // to 3 o'clock: about 26 °C
      await page.waitForTimeout(400);
      check(sent.length === 1 && /"room":2[567]/.test(sent[0]), 'dashboard: dragging the knob sends the set point once: ' + sent.join(' | '));
      check(await page.locator('#dial.hpend').count() === 1, 'dashboard: a set point on its way rings the dial');
      await page.click('[data-act=hstep][data-v="21"]'); await page.waitForTimeout(200);
      check(await page.locator('[data-act=hstep][data-v="21"].hpend').count() === 1, 'dashboard: a tapped heater step carries the ring');
      // several taps in a row (they go out as one command): only the control tapped last carries a ring
      await page.click('[data-act=hstep][data-v="off"]'); await page.click('[data-act=fan][data-v="high"]'); await page.waitForTimeout(200);
      const rings = await page.locator('#page .hpend, #page .hdone, #page .hbad').count();
      check(rings === 1 && await page.locator('[data-act=fan][data-v="high"].hpend').count() === 1, `dashboard: after several taps only the last tapped control rings (${rings})`);
      check(!/Sending|Waiting for|CP plus/.test(await page.locator('#page').innerText()), 'dashboard: no step text while the heater takes a change');
    }
    // a refresh with the same content leaves the page alone (nothing blinks); the next open shows the last answer at once
    check(await page.evaluate(() => { S.page = 'home'; render(); document.getElementById('page').firstElementChild.dataset.keep = '1'; render();
      return !!document.querySelector('#page [data-keep]'); }), 'dashboard: a refresh with nothing new does not redraw the page');
    check(await page.evaluate(() => !!localStorage.getItem('venusDashSnap')), 'dashboard: the last answer is kept for the next open');
    check(errors.length === 0, 'dashboard at 390: no errors: ' + errors.join(' | '));
    await ctx.close();
  }
} catch (e) {
  failures.push(String(e));
  console.log('FAIL:', e);
} finally {
  await browser.close();
  server.kill();
}

console.log(failures.length ? `\n${failures.length} check(s) failed` : '\nall checks passed');
process.exit(failures.length ? 1 : 0);
