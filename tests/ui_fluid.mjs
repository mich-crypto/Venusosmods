// Browser test: every control on the dashboard and the mods page reacts at once and never flips back.
//
//   node tests/ui_fluid.mjs
//
// A fake device behind the page's API: a write is accepted at once, but the device reports the new state only after
// STALE more reads (like a relay, the board's next poll and D-Bus). Each control must:
//   - show the new state within 100 ms of the tap,
//   - keep it through the stale reads (no flip-back),
//   - say "✓" once the device reports it,
//   - go back to the real state with "did not change" when the device never takes it (time sped up),
// and a change pushed by the Pi (/api/events) must be read within 300 ms.
// The dashboard runs on the fake API alone; the mods page runs on tests/ui_server.py with the switch routes faked.

import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WEB = join(ROOT, 'data', 'shared_drivers', 'web');
const failures = [];
const check = (cond, msg) => { if (!cond) { failures.push(msg); console.log('FAIL:', msg); } else console.log('ok  :', msg); };
const STALE = 3;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const copy = x => JSON.parse(JSON.stringify(x));

// ---------------------------------------------------------------- the fake device
// dev: what the device has; pending: writes it takes after STALE more reads of the dashboard (never: not at all)
function device(data) {
  const m = { dev: copy(data), pending: [], never: false, reads: [], push: false };
  m.read = () => {
    m.reads.push(Date.now());
    for (const p of m.pending) if (--p.n <= 0) p.apply(m.dev);
    m.pending = m.pending.filter(p => p.n > 0);
    return copy(m.dev);
  };
  m.write = (path, f) => {
    const v = +f.value, d = m.dev;
    let apply = null;
    if (path === '/api/ioboard_set') apply = x => { x.switches.find(s => s.output === f.output).state = v; };
    if (path === '/api/fridge_set') apply = x => { if (f.output in x.fridge && f.output !== 'zones') x.fridge[f.output] = v; else x.fridge.zones.find(z => z.output === f.output).target = v; };
    if (path === '/api/dashboard_set') {
      if (f.what === 'switch' || f.what === 'relay') apply = x => { x.vswitches.find(s => s.service === f.service && s.output === f.output).state = v; };
      else if (f.what === 'multi_mode') apply = x => { x.multi.mode = v; };
      else if (f.what === 'multi_limit') apply = x => { x.multi.limit_a = v; };
      else apply = x => { x.sources.find(s => s.service === f.service).mode = v; };
    }
    if (!apply) return false;
    if (!m.never) m.pending.push({ n: STALE, apply });
    void d;
    return true;
  };
  return m;
}

async function fakeApi(page, m, passOn) {
  await page.route('**/api/**', async route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    if (path === '/api/dashboard') return route.fulfill({ json: Object.assign({ ok: true }, m.read()) });
    if (path === '/api/ioboard' && m.board) {
      const d = m.read();
      return route.fulfill({ json: Object.assign({}, m.board, { outputs: m.board.outputs.map(o => Object.assign({}, o, { state: (d.switches.find(s => s.output === o.output) || {}).state })) }) });
    }
    if (path === '/api/events') {
      if (!m.push) return route.fulfill({ status: 503, json: { ok: false } });
      m.push = false; m.pushedAt = Date.now();
      return route.fulfill({ status: 200, contentType: 'text/event-stream', body: 'retry: 3000\n\nevent: changed\ndata: {"s":["x"]}\n\n' });
    }
    if (req.method() === 'POST' && /_set$/.test(path)) {
      const f = Object.fromEntries(new URLSearchParams(req.postData() || ''));
      return route.fulfill({ json: { ok: m.write(path, f) } });
    }
    if (passOn) return route.continue();
    return route.fulfill({ json: { ok: true } });
  });
}

const browser = await chromium.launch();
async function newPage(headers, clock) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, extraHTTPHeaders: headers || {} });
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(String(e)));
  if (clock) await page.clock.install();
  return page;
}
// the state of a control as the screen shows it
const stateOf = (page, sel) => page.evaluate(s => {
  const el = document.querySelector(s);
  if (!el) return null;
  const box = el.closest('.step') || el.closest('.seg') || el;
  return box === el ? (el.classList.contains('on') || el.getAttribute('aria-pressed') === 'true' ? 'on' : 'off')
    : box.classList.contains('step') ? box.querySelector('.v').textContent.trim()
    : [...box.querySelectorAll('button')].map(b => b.classList.contains('on') || b.getAttribute('aria-pressed') === 'true' ? 1 : 0).join('');
}, sel);
const toastText = page => page.evaluate(() => (document.querySelector('#toast') || {}).textContent || '');
async function confirmIfAsked(page) {
  const yes = page.locator('#c-yes');
  if (await yes.isVisible().catch(() => false)) await yes.click();
}

// one control: tap, then the four checks
async function tapAndFollow(page, m, name, sel, opts = {}) {
  const before = await stateOf(page, sel);
  if (before == null) { check(false, name + ': control on screen (' + sel + ')'); return; }
  await page.click(sel);
  await confirmIfAsked(page);
  await sleep(opts.collect ? 0 : 100);
  const shown = await stateOf(page, sel);
  check(shown !== before, name + ': shows the change within 100 ms (' + before + ' → ' + shown + ')');
  check(await page.evaluate(() => /\bon\b/.test((document.getElementById('actbar') || {}).className || '')), name + ': the progress bar runs');
  let flipped = false;
  const until = Date.now() + (opts.follow || 4500);
  while (Date.now() < until) {
    await sleep(150);
    const s = await stateOf(page, sel);
    if (s !== shown && s !== null) { flipped = s; break; }
  }
  check(!flipped, name + ': no flip-back during ' + STALE + ' stale reads' + (flipped ? ' (showed ' + flipped + ')' : ''));
  check(m.pending.length === 0, name + ': the device has it now');
  await sleep(200);
  check(await page.evaluate(() => !Object.values(ACT).some(a => a.state === 'run')), name + ': the progress bar finished (confirmed)');
}

// ---------------------------------------------------------------- dashboard
{
  const demo = await (async () => {
    const p = await newPage();
    await p.goto('file://' + join(WEB, 'dashboard.html') + '?demo');
    const d = await p.evaluate(() => JSON.parse(JSON.stringify(DEMO_STATE)));
    await p.context().close();
    return d;
  })();
  demo.authed = true;
  // the page's own HTML, served from a fake origin so it talks to the fake API (not demo mode)
  const html = readFileSync(join(WEB, 'dashboard.html'), 'utf8');
  const serve = async (page, m) => {
    await fakeApi(page, m);
    await page.route('http://fluid.test/dashboard.html', r => r.fulfill({ contentType: 'text/html', body: html }));
    await page.goto('http://fluid.test/dashboard.html');
    await page.waitForSelector('[data-page]');
  };
  const goPage = async (page, sel) => {
    if (await page.locator(sel).count()) return true;
    const pages = await page.evaluate(() => [...new Set([...PAGES.map(p => p[0]), ...[...document.querySelectorAll('[data-page]')].map(e => e.dataset.page)])]);
    for (const p of ['home', ...pages]) {
      await page.evaluate(pg => { S.page = pg; render(); }, p);
      await sleep(50);
      if (await page.locator(sel).count()) return true;
    }
    return false;
  };

  const m = device(demo);
  const page = await newPage();
  await serve(page, m);
  const d = demo;
  const cases = [];
  const sw = (d.switches || []).find(s => s.available !== false && s.output !== 'ebl');
  if (sw) cases.push(['I/O output ' + sw.output, `[data-act=switch][data-o="${sw.output}"]`]);
  const vs = (d.vswitches || []).find(s => s.available !== false);
  if (vs) cases.push(['Venus OS switch ' + vs.name, `[data-act=vswitch][data-s="${vs.service}"][data-o="${vs.output}"]`]);
  if (d.multi) {
    const mode = [3, 2].find(v => v !== d.multi.mode);
    cases.push(['MultiPlus mode', `[data-act=multimode][data-v="${mode}"]`]);
    if (d.multi.limit_ok) cases.push(['Shore limit', '[data-act=limit][data-v="1"]', { collect: true }]);
  }
  const solar = (d.sources || []).find(s => s.kind === 'solar');
  if (solar) cases.push(['Solar charger', '[data-act=solarmode]']);
  if (d.fridge) {
    cases.push(['Fridge eco', '[data-act=fridgeeco]']);
    const z = (d.fridge.zones || [])[0];
    if (z) cases.push(['Fridge set point', `[data-act=fz][data-z="${z.output}"][data-v="-1"]`, { collect: true }]);
  }
  for (const [name, sel, opts] of cases) {
    if (!await goPage(page, sel)) { check(false, 'dashboard: ' + name + ' is on a page'); continue; }
    await tapAndFollow(page, m, 'dashboard: ' + name, sel, opts);
    await sleep(300);
  }
  check(cases.length >= 5, 'dashboard: ' + cases.length + ' controls tested');

  // a change on the device (the wall switch) pushed by the Pi: read at once
  if (sw) {
    const sel = `[data-act=switch][data-o="${sw.output}"]`;
    await goPage(page, sel);
    const before = await stateOf(page, sel);
    m.dev.switches.find(s => s.output === sw.output).state ^= 1;
    m.push = true;
    const t0 = Date.now();
    while (m.push && Date.now() - t0 < 6000) await sleep(20);
    const n = m.reads.length;
    while (m.reads.length === n && Date.now() - t0 < 8000) await sleep(10);
    const lag = m.reads[n] - m.pushedAt;
    check(m.reads.length > n && lag < 300, 'dashboard: a pushed change is read within 300 ms (' + lag + ' ms)');
    await sleep(150);
    check(await stateOf(page, sel) !== before, 'dashboard: the pushed change is on screen');
  }
  check(page.errors.length === 0, 'dashboard: no errors ' + page.errors.join(' | '));
  await page.context().close();

  // a device that never takes it: the real state again after 20 s, with a toast
  if (sw) {
    const m2 = device(demo);
    m2.never = true;
    const p2 = await newPage(null, true);
    await serve(p2, m2);
    const sel = `[data-act=switch][data-o="${sw.output}"]`;
    await goPage(p2, sel);
    const before = await stateOf(p2, sel);
    await p2.click(sel);
    await p2.clock.runFor(300);
    check(await stateOf(p2, sel) !== before, 'dashboard, never confirmed: shows the change first');
    await p2.clock.runFor(22000);
    await sleep(200);
    check(await stateOf(p2, sel) === before, 'dashboard, never confirmed: back to the real state after 20 s');
    check(/did not change/.test(await toastText(p2)), 'dashboard, never confirmed: says it did not change');
    await p2.context().close();
  }
}

// ---------------------------------------------------------------- mods page (tests/ui_server.py)
{
  const server = spawn('python3', [join(ROOT, 'tests', 'ui_server.py'), '0'], { stdio: ['ignore', 'pipe', 'inherit'] });
  const { port, password } = await new Promise((resolve, reject) => {
    let out = '';
    server.stdout.on('data', x => { out += x; const mm = out.match(/listening on (\d+) password (\S+)/); if (mm) resolve({ port: mm[1], password: mm[2] }); });
    server.on('exit', c => reject(new Error('ui_server.py stopped: ' + c)));
    setTimeout(() => reject(new Error('ui_server.py did not start')), 20000);
  });
  const base = `http://127.0.0.1:${port}`;
  const auth = 'Basic ' + Buffer.from('x:' + password).toString('base64');
  try {
    const get = async p => (await fetch(base + p, { headers: { Authorization: auth } })).json();
    const dash = await get('/api/dashboard'), board = await get('/api/ioboard');
    const m = device(dash);
    if (board && board.available) m.board = board;
    const page = await newPage({ Authorization: auth });
    await fakeApi(page, m, true);
    try { await page.addInitScript(() => { try { localStorage.setItem('wizSeen', '1'); } catch (e) { /* none */ } }); } catch (e) { /* older */ }

    // Home: the Switches tile
    await page.goto(base + '/#home');
    await page.waitForSelector('.hsw', { timeout: 15000 }).catch(() => null);
    const n = await page.locator('.hsw:not([disabled])').count();
    check(n > 0, 'mods page Home: switches on the tile (' + n + ')');
    if (n) await tapAndFollow(page, m, 'mods page Home: first switch', '.hsw:not([disabled])', { toast: false, follow: 7500 });

    // Switches & inputs: every output row
    await page.goto(base + '/#io');
    await page.waitForSelector('.ovr .seg', { timeout: 15000 }).catch(() => null);
    const rows = await page.locator('.ovr .seg').count();
    check(rows > 0, 'mods page Switches & inputs: output rows (' + rows + ')');
    for (let i = 0; i < rows; i++) {
      const cur = await page.evaluate(k => [...document.querySelectorAll('.ovr .seg')][k].querySelector('[aria-pressed=true]')?.textContent, i);
      const btn = cur === 'On' ? 1 : 2;
      await page.evaluate(k => { document.querySelectorAll('.ovr .seg')[k].dataset.t = 'row' + k; }, i);
      const sel = `.seg[data-t="row${i}"]`;
      const disabled = await page.locator(sel + ` button:nth-child(${btn})`).isDisabled();
      if (disabled) continue;
      const before = await stateOf(page, sel + ' button');
      await page.click(sel + ` button:nth-child(${btn})`);
      await sleep(100);
      // the row is drawn again: mark it again to read it
      await page.evaluate(k => { const s = document.querySelectorAll('.ovr .seg')[k]; if (s) s.dataset.t = 'row' + k; }, i);
      const shown = await stateOf(page, sel + ' button');
      check(shown !== before, 'mods page Switches & inputs row ' + (i + 1) + ': shows the change within 100 ms');
      let flipped = false;
      const until = Date.now() + 5000;
      while (Date.now() < until) {
        await sleep(200);
        await page.evaluate(k => { const s = document.querySelectorAll('.ovr .seg')[k]; if (s) s.dataset.t = 'row' + k; }, i);
        const s = await stateOf(page, sel + ' button');
        if (s !== null && s !== shown) { flipped = true; break; }
      }
      check(!flipped, 'mods page Switches & inputs row ' + (i + 1) + ': no flip-back');
    }
    check(page.errors.length === 0, 'mods page: no errors ' + page.errors.join(' | '));
    await page.context().close();
  } finally {
    server.kill();
  }
}

await browser.close();
console.log(failures.length ? '\n' + failures.length + ' failed' : '\nall checks passed');
process.exit(failures.length ? 1 : 0);
