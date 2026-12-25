// The board's own web page (http://192.168.4.1): one tab per device. Reads /api/status every 2 s,
// sends commands to /api/cmd. Truma code texts as in truma_heater.py.
#pragma once
#include <Arduino.h>

static const char PAGE[] PROGMEM = R"HTML(<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#000000">
<title>I/O extension</title>
<style>
/* same look as the Pi's dashboard and mods page */
:root{color-scheme:dark;--bg:#000;--fg:#e9edf1;--mut:#8b949e;--line:#2a3036;--card:#111417;--soft:#1b1f24;--acc:#387dc5;--accfg:#fff;--bad:#f35c58;--ok:#72b84c;--warn:#f0962e;--bt:#5b9be0;--water:#387dc5;--grey:#a89c84}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.45 Roboto,Inter,-apple-system,system-ui,sans-serif;-webkit-font-smoothing:antialiased}
main{max-width:680px;margin:0 auto;padding:max(14px,env(safe-area-inset-top)) 16px 48px}h1{font-size:24px;font-weight:400;margin:0;letter-spacing:.01em}
h2{font-size:12px;font-weight:600;margin:0 0 10px;text-transform:uppercase;letter-spacing:.12em;color:var(--mut)}
header{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0 14px}
#pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:6px;background:var(--card);border-radius:999px;padding:5px 12px;font-size:13px;white-space:nowrap;color:var(--fg)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--mut)}.dot.ok{background:var(--ok)}.dot.bad{background:var(--bad)}.dot.warn{background:var(--warn)}.dot.bt{background:var(--bt)}
nav{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px;margin-bottom:14px;scrollbar-width:none}nav::-webkit-scrollbar{display:none}
nav button{flex:none;padding:8px 15px;border-radius:999px;font-size:14px;background:var(--card);color:var(--mut);border:0}nav button.on{background:var(--acc);color:#fff;font-weight:500}
section{display:none;animation:in .25s ease}section.on{display:block}@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.card{background:var(--card);border:1px solid transparent;border-radius:18px;padding:18px;margin-bottom:12px}
.big{font-size:clamp(32px,9vw,46px);font-weight:300;line-height:1.05;letter-spacing:-.01em}.mut{color:var(--mut);font-size:14px}
.itip{all:unset;cursor:pointer;display:inline-grid;place-items:center;width:20px;height:20px;margin-top:8px;border-radius:50%;border:1px solid #333;color:var(--mut);font:italic 600 12px/1 Georgia,serif}[hidden]{display:none!important}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px 14px}.grid b{display:block;font-size:20px;font-weight:400}
.tile{background:var(--soft);border:0;border-radius:14px;padding:10px 12px}
button,input,select{font:inherit;border-radius:12px;border:1px solid transparent;padding:9px 14px;background:var(--soft);color:var(--fg)}
input:focus,select:focus{outline:0;border-color:var(--acc)}
button{cursor:pointer;border-radius:999px;font-weight:500;transition:filter .15s}button:hover{filter:brightness(1.15)}
button.p{background:var(--acc);color:#fff}button.bad{color:var(--bad);border-color:var(--bad);background:transparent}button:disabled{opacity:.4}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}.row input{flex:1;min-width:0}
.seg{display:inline-flex;background:var(--soft);border-radius:22px;padding:3px;gap:2px;flex-wrap:wrap}
.seg button{border:0;border-radius:999px;padding:7px 13px;background:transparent;color:var(--mut)}
.seg button.on{background:var(--acc);color:#fff}.seg button.wait{animation:pl 1s ease-in-out infinite}@keyframes pl{50%{opacity:.5}}button:active{filter:brightness(1.35);transform:scale(.96)}
.item{display:flex;align-items:center;gap:8px;padding:11px 0;border-top:1px solid var(--line);flex-wrap:wrap}.item:first-child,h2+.item{border-top:0}
.item .nm{flex:1;min-width:120px}
.net{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 0;border-top:1px solid var(--line);cursor:pointer}.net:first-child{border-top:0}
.msg{min-height:1.2em;margin:6px 0;font-weight:600}.msg.err{color:var(--bad)}.msg.ok{color:var(--ok)}.msg.busy{color:var(--acc)}.msg.busy::before{content:'';display:inline-block;width:.8em;height:.8em;margin-right:6px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:spin 1s linear infinite;vertical-align:-1px}
summary{cursor:pointer;color:var(--mut);padding:4px 0}
@keyframes spin{to{transform:rotate(360deg)}}.wst{margin-bottom:6px}.lnk{background:none;border:0;color:var(--acc);padding:0 4px;font:inherit;cursor:pointer}h3{font-size:14px;margin:12px 0 2px;color:var(--mut)}.hide{display:none!important}
.io{padding:10px 0;border-top:1px solid var(--line)}.io:first-child{border-top:0}.io.off .nmx{opacity:.55}.io .row{margin:4px 0}
.nmx{flex:1;min-width:0;font-weight:600}.tick{display:flex;align-items:center;gap:6px;cursor:pointer}.tick input{width:20px;height:20px;margin:0}
input[type=checkbox]{appearance:none;-webkit-appearance:none;position:relative;width:46px;height:28px;flex:none;margin:0;padding:0;border:0;border-radius:14px;background:#2b2f34;cursor:pointer;transition:background .2s}input[type=checkbox]::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#8d8f92;transition:left .2s,background .2s}input[type=checkbox]:checked{background:var(--acc)}input[type=checkbox]:checked::after{left:21px;background:#fff}
.sw{position:relative;width:46px;height:28px;flex:none;padding:0;border:0;border-radius:14px;background:#2b2f34;transition:background .2s}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#8d8f92;transition:left .2s,background .2s}
.sw.on{background:var(--acc)}.sw.on::after{left:21px;background:#fff}.sw.wait{animation:pl 1s ease-in-out infinite}.sw:active{transform:none}
.swr{display:flex;align-items:center;justify-content:space-between;gap:12px}html.in-mods #fwup{display:none}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px;background:#0a0c0e;border:1px solid var(--line);border-radius:12px;padding:10px;max-height:320px;overflow:auto;margin:6px 0}
dialog{border:0!important;border-radius:18px!important;padding:20px}dialog::backdrop{background:#000a;backdrop-filter:blur(4px)}
.chip{display:inline-block;background:var(--soft);border:1px solid transparent;border-radius:999px;padding:2px 10px;font-size:13px;margin:4px 4px 0 0}
.chip.bad{color:var(--bad);border-color:var(--bad)}.chip.ok{color:var(--ok);border-color:var(--ok)}.chip.warn{color:var(--warn);border-color:var(--warn)}
.tile{cursor:pointer}
.bar{height:12px;border-radius:6px;background:var(--soft);overflow:hidden}.bar i{display:block;height:100%;background:var(--water);border-radius:6px}
.rods{display:flex;flex-direction:column-reverse;gap:4px;width:100%}.rod{display:flex;gap:8px;align-items:center}
.rod span{flex:none;width:70px;padding:3px 0;text-align:center;border-radius:999px;background:var(--soft);font-size:13px}.rod span.wet{background:var(--grey);color:#fff}.rod span+span{background:none}
.van{display:grid;grid-template-columns:1fr 1fr;gap:6px;max-width:240px;margin:8px auto}.van div{background:var(--soft);border-radius:12px;padding:6px;text-align:center}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{text-align:left;padding:5px 6px;border-bottom:1px solid var(--line)}th{color:var(--mut);font-weight:500}td.mono{font-family:ui-monospace,monospace}
.tdial{width:220px;max-width:100%;margin:6px auto 0}.tdial svg{width:100%;display:block}.trow{display:flex;gap:18px;justify-content:center;align-items:center;margin:4px 0 8px}
.rb{width:52px;height:52px;border-radius:50%;padding:0;font-size:24px}.rb.pw{width:62px;height:62px}.rb.pw.on{background:#e8590c;color:#fff}
.tstep{text-align:center;font-size:14px;color:var(--bad)}.tstep:empty{display:none}.alloff{width:100%;margin-top:10px}
@property --ra{syntax:'<angle>';inherits:false;initial-value:0deg}
.hpend,.hdone,.hbad{position:relative}.hpend::after,.hdone::after{content:'';position:absolute;inset:0;border-radius:inherit;padding:3px;pointer-events:none;-webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude}
.hpend::after{background:conic-gradient(from var(--ra),transparent 0 40%,rgba(255,170,60,.45) 68%,#ffd9a0 90%,#fff 100%);animation:hring 1.4s linear infinite;animation-delay:var(--spin,0ms)}
.hdone::after{background:var(--ok);animation:hfade 1.6s ease-out forwards;animation-delay:var(--fade,0ms)}
.hdone::before{content:'✓';position:absolute;top:-7px;right:-5px;width:18px;height:18px;border-radius:50%;background:var(--ok);color:#000;font-size:11px;font-weight:700;display:grid;place-items:center;animation:hfade 1.6s ease-out forwards;animation-delay:var(--fade,0ms);z-index:2}
.hbad{animation:hshake .45s ease-in-out 1;animation-delay:var(--fade,0ms)}.tdial.hpend::after,.tdial.hdone::after{inset:-4px;border-radius:50%}.tdial.hdone::before{top:8%;right:8%}
@keyframes hring{to{--ra:360deg}}@keyframes hfade{0%,55%{opacity:1}100%{opacity:0}}@keyframes hshake{20%,60%{transform:translateX(-4px)}40%,80%{transform:translateX(4px)}}
@media (prefers-reduced-motion:reduce){.hpend::after{animation:none;background:#e8590c}.hbad{animation:none}}
.on-txt{color:var(--ok);font-weight:600}.off-txt{color:var(--mut)}.bad-txt{color:var(--bad);font-weight:600}
</style></head><body><main>
<header><h1>I/O extension</h1><div id="pills"></div></header>
<p id="ldg" class="mut">Loading… If this stays, the page did not arrive whole: reload it.</p>
<div id="ipl" style="display:none;margin:-8px 0 12px;font-size:15px"></div>
<div class="card" id="nopin" style="display:none;border-color:var(--warn)"><b>No PIN set</b> <span class="mut">· System → PIN</span></div>
<div class="card" id="rbk" style="display:none;border-color:var(--warn)"><b>Last update did not start</b> <span class="mut">· back on this firmware</span></div>
<div class="card" id="trial" style="display:none;border-color:var(--bt)"><b>New firmware on trial</b></div>
<div class="card row" id="fwban" style="display:none;border-color:var(--acc);align-items:center"><b id="fwban-t" style="flex:1"></b><button class="p" id="fwban-b" onclick="fwInstall()">Install</button></div>
<dialog id="pind" style="border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--fg);max-width:320px">
 <h2>PIN</h2><p class="mut" id="pinmsg">This change needs the board's 6-digit PIN.</p>
 <div class="row"><input id="pinin" type="password" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 digits" style="letter-spacing:.3em"></div>
 <div class="row"><button class="p" onclick="pinOk()">OK</button><button onclick="pinCancel()">Cancel</button></div></dialog>
<nav id="tabs"></nav>

<section id="t-overview"><div class="card"><div class="grid" id="ov"></div></div><p class="mut" id="ovmsg"></p></section>

<section id="t-ebl"><div class="card"><h2>12 V system</h2>
 <div class="row swr"><span>12 V system</span><button class="sw" id="ebl-sw" role="switch" aria-label="12 V system" onclick="swCmd(this,'ebl on','ebl off')"></button></div>
 <label class="row tick"><input type="checkbox" id="ebl-k" onchange="cmd(this.checked?'ebl keep on':'ebl keep off',1)"> Switch 12 V on at start-up</label>
 <div id="ebl-st"></div></div></section>

<section id="t-fresh"><div class="card"><h2>Fresh water</h2>
 <div class="big" id="fr-pct">–</div><div class="bar"><i id="fr-bar" style="width:0"></i></div>
 <div class="grid" style="margin-top:10px"><div><span class="mut">Litres</span><b id="fr-l">–</b></div><div><span class="mut">Height</span><b id="fr-mm">–</b></div>
 <div><span class="mut">Signal</span><b id="fr-sig">–</b></div><div><span class="mut" id="fr-tn">Water temperature</span><b id="fr-t">–</b></div></div>
 <div id="fr-flags"></div></div>
 <div class="card"><h2>Tank</h2><div class="row"><select id="fr-tank" onchange="cmd('tank use '+this.value)"></select></div>
 <div class="row"><button onclick="if(confirm('Is the tank EMPTY?'))cmd('zero')">Zero (tank empty)</button><span class="mut" id="fr-zero"></span></div></div>
 <div class="card"><h2>Calibrate a tank</h2>
 <p class="mut">Start (empty) → pour → Add litres → Save</p>
 <div class="row"><button onclick="cmd('cal start')">Start (empty)</button><input id="cal-l" type="number" step="0.1" placeholder="litres poured in"><button onclick="cmd('cal add '+$('cal-l').value)">Add</button></div>
 <div class="row"><button onclick="cmd('cal undo')">Undo</button><input id="cal-n" placeholder="name of the tank"><button class="p" onclick="cmd('cal save '+$('cal-n').value)">Save</button><button onclick="cmd('cal cancel')">Cancel</button></div>
 <div id="cal-pts" class="mut"></div></div>
</section>

<section id="t-grey"><div class="card"><h2>Grey water</h2>
 <div class="big" id="gr-lv">–</div><div id="gr-flags"></div>
 <div class="rods" id="gr-rods" style="margin-top:10px"></div>
 <div class="row"><input id="gr-thr" type="number" placeholder="threshold mV"><button onclick="cmd('grey threshold '+$('gr-thr').value)">Set threshold</button></div>
 <p class="mut tip">A rod counts as wet above the threshold (wet about 3200 mV, dry 0). A wet rod above a dry one is a fault (grease, a broken wire).</p></div></section>

<section id="t-outputs"><div class="card"><h2>Outputs</h2><div id="outs"></div></div></section>

<section id="t-inputs"><div class="card"><h2>Inputs</h2><div id="ins"></div></div></section>

<section id="t-usb"><div class="card"><h2>USB-C charging socket</h2>
 <div class="big" id="usb-on">–</div><div id="usb-st"></div>
 <div class="row swr"><span>USB-C socket</span><button class="sw" id="usb-sw" role="switch" aria-label="USB-C socket" onclick="swCmd(this,'usb on','usb off')"></button></div>
 <div class="row"><button onclick="cmd('usb reset')">Clear fault</button></div>
 <p class="mut tip">The tablet socket J2 in the front plate: IP6520 USB PD charger (up to 20 W) fed from 12 V AUX. The setting is kept over a restart. The charger switches itself off when the board is too warm or when the battery reading drops as it starts (a loose ground on J5: clear the fault after fixing it).</p></div></section>

<section id="t-tilt"><div class="card"><h2>Tilt</h2>
 <svg id="tl-van" viewBox="0 0 240 230" style="display:block;width:100%;max-width:260px;margin:0 auto 8px"><rect x="80" y="20" width="80" height="190" rx="16" fill="var(--soft)" stroke="var(--mut)"/><text x="120" y="38" fill="var(--mut)" font-size="11" text-anchor="middle">front</text><circle cx="120" cy="115" r="34" fill="none" stroke="var(--line)"/><line x1="120" y1="70" x2="120" y2="160" stroke="var(--line)"/><line x1="78" y1="115" x2="162" y2="115" stroke="var(--line)"/><circle id="tl-ball" cx="120" cy="115" r="9" fill="var(--acc)"/></svg>
 <div class="grid"><div><span class="mut">Pitch (front up +)</span><b id="tl-p">–</b></div><div><span class="mut">Roll (left up +)</span><b id="tl-r">–</b></div></div>
 <div id="tl-flags"></div>
 <p class="mut" style="text-align:center;margin:10px 0 0">Raise each wheel by (mm), front at the top:</p>
 <div class="van"><div id="w0">–</div><div id="w1">–</div><div id="w2">–</div><div id="w3">–</div></div>
 <div class="row"><button onclick="if(confirm('Does the van stand level now?'))cmd('tilt level')">Set as level</button></div></div>
 <div class="card"><h2>Mounting and van</h2>
 <div class="row"><span class="mut">Board axis forward / left</span><select id="ax-f"></select><select id="ax-l"></select><button onclick="cmd('tilt axes '+$('ax-f').value+' '+$('ax-l').value)">Set</button></div>
 <div class="row"><select id="tl-veh" onchange="vanPick()"><option value="">Van…</option><option value="3000/1790">Jumper / Ducato / Boxer 5.0 m (L1)</option><option value="3450/1790">Jumper / Ducato / Boxer 5.4 m (L2)</option><option value="4035/1790">Jumper / Ducato / Boxer 6.0 m (L3)</option><option value="4035/1790">Jumper / Ducato / Boxer 6.4 m (L4)</option></select></div>
 <div class="row"><input id="tl-wb" type="number" placeholder="wheelbase mm"><input id="tl-tr" type="number" placeholder="track mm"><button onclick="cmd('tilt wheelbase '+$('tl-wb').value+' '+$('tl-tr').value)">Set</button></div>
 <div class="mut" id="tl-dim"></div></div></section>

<section id="t-climate"><div class="card"><h2 id="cl-name">Living area</h2>
 <div class="big" id="cl-t">–</div>
 <div class="grid"><div><span class="mut">Humidity</span><b id="cl-rh">–</b></div><div><span class="mut">Dew point</span><b id="cl-dew">–</b></div></div>
 <div id="cl-flags"></div>
 <div class="row"><input id="cl-off" type="number" step="0.1" placeholder="offset °C"><button onclick="cmd('climate offset '+$('cl-off').value)">Set offset</button></div>
 <div class="row"><input id="cl-nm" placeholder="name"><button onclick="cmd('name 2 '+$('cl-nm').value)">Rename</button></div>
 <p class="mut tip">SHT40 on the board, behind the vent slot. It is also temperature 2 for Venus OS.</p></div></section>

<section id="t-truma"><div class="card"><h2>Truma heater</h2>
 <div id="tr-st"></div>
 <div class="row swr"><span class="mut">Control the heater (answer as iNet box)</span><button class="sw" id="tr-ans" role="switch" aria-label="Control the heater" onclick="swCmd(this,'truma answer on','truma answer off')"></button></div>
 <p class="mut" id="tr-ansh"></p>
 <div class="grid" style="margin-top:8px"><div><span class="mut">Water</span><b id="tr-water">–</b></div><div><span class="mut">Status</span><b id="tr-op">–</b></div></div>
 <div id="tr-err"></div>
 <div class="tdial" id="tr-dial"></div>
 <div class="trow"><button class="rb" aria-label="colder" onclick="tby(-1)">−</button><button class="rb pw" id="tr-pw" aria-label="heating" onclick="tset({heat:twant('heat',(S.truma||{}).heat?'on':'off')==='on'?'off':'on'},'pw')">⏻</button><button class="rb" aria-label="warmer" onclick="tby(1)">+</button></div>
 <div class="tstep" id="tr-step"></div>
 <div class="row"><span class="mut">Heater</span><span class="seg" id="tr-hs"></span></div>
 <div class="row"><span class="mut">Hot water</span><span class="seg" id="tr-wat"></span></div>
 <div class="row"><span class="mut">Fan</span><span class="seg" id="tr-fan"></span></div>
 <div class="row"><span class="mut">CP plus clock <b id="tr-clk"></b></span><button id="tr-clkb" onclick="cmd('truma clock '+new Date().toTimeString().slice(0,8))">Set to this device's time</button></div>
 <button class="alloff" id="tr-off" onclick="tset({heat:'off',water:'off'},'all')">⏻ All off</button>
 </div><details class="card"><summary>Debug</summary><div class="row swr"><span class="mut">Simulation</span><button class="sw" id="tr-sim" role="switch" aria-label="Simulation" onclick="swCmd(this,'truma sim on','truma sim off')"></button></div>
 <h3>LIN bus</h3><div class="mut" id="lin-sum"></div>
 <div class="row swr"><span class="mut">Log frames</span><button class="sw" id="lin-log" role="switch" aria-label="Log frames" onclick="swCmd(this,'truma log on','truma log off')"></button></div>
 <table><thead><tr><th>ID</th><th>Data</th><th>Count</th><th>Age</th></tr></thead><tbody id="lin-t"></tbody></table></details></section>


<section id="t-wifi"><div class="card"><h2>Wi-Fi</h2><div id="wf-st" class="wst"></div>
 <h3>Saved</h3><div id="wf-known"></div>
 <h3>Nearby <button class="lnk" onclick="scan()">search again</button></h3><div id="wf-nets" class="mut">–</div>
 <div id="wf-form" class="hide"><div class="row"><input id="wf-s" placeholder="network name"></div>
 <div class="row" id="wf-prow"><input id="wf-p" type="password" placeholder="password"><label class="mut"><input type="checkbox" onchange="$('wf-p').type=this.checked?'text':'password'"> show</label></div>
 <div class="row"><button class="p" onclick="wjoin()">Connect</button></div></div>
 <div class="msg" id="wf-msg"></div>
 <div class="row"><button class="lnk" onclick="wpick('',false)">Other network…</button></div>
 <details><summary>This board's own Wi-Fi</summary><div class="row"><span class="seg" id="wf-mode"></span></div>
 <div class="row"><input id="ap-p" type="password" placeholder="new password for this board's Wi-Fi"><button onclick="appass()">Save</button></div></details></div></section>

<section id="t-system"><div class="card"><h2>Firmware</h2><div class="mut" id="fw"></div>
 <p id="fwnew"></p>
 <div class="row"><button id="fwchk" onclick="cmd('fwcheck',1)">Check GitHub for an update</button><button class="p" id="fwinst" style="display:none" onclick="fwInstall()">Install</button></div>
 <div class="row" id="fwup"><input type="file" id="fwfile" accept=".bin"><button onclick="upload()">Upload a file</button></div>
 <div class="row"><button onclick="if(confirm('Restart the board?'))cmd('reboot')">Restart</button></div></div>
 <div class="card"><h2>Parts in use</h2><div id="use"></div></div>
 <div class="card"><h2>PIN</h2><div class="mut" id="pinst"></div>
 <div class="row"><input id="pinnew" type="password" inputmode="numeric" maxlength="6" placeholder="new PIN, 6 digits"><button onclick="pinSet()">Set PIN</button><button onclick="pinForget()">Forget on this device</button></div>
 <p class="mut tip">Forgotten: <code>pin clear</code> in the Serial Monitor over the USB cable.</p></div>
 <div class="card"><h2>iPhone (alarm)</h2><div class="mut" id="ph-st"></div>
 <div class="row swr"><span class="mut">Bluetooth for the iPhone (restarts the board)</span><button class="sw" id="ph-bt" role="switch" aria-label="Bluetooth for the iPhone" onclick="swCmd(this,'bt on','bt off')"></button></div>
 <div class="row"><button onclick="if(confirm('Restart into pairing mode for 3 minutes? Then on the iPhone: Settings → Bluetooth, tap \'Van alarm\', Pair.'))cmd('phone pair')">Pair the iPhone</button><button onclick="if(confirm('Forget the paired iPhone?'))cmd('phone forget')">Forget</button></div>
 <p class="mut tip">For the alarm's Auto mode: the board recognises your iPhone over Bluetooth, also while it sleeps. Pairing restarts the board as "Van alarm" for 3 minutes; on the iPhone open Settings → Bluetooth and tap "Van alarm" under Other devices.</p></div>
 <details class="card"><summary>Debug</summary><h3>Pins (GPIO)</h3><p class="mut" id="pins-hw"></p><table><thead><tr><th>GPIO</th><th>Function</th><th>Plug</th><th>Type</th><th>Level</th></tr></thead><tbody id="pins"></tbody></table>
 <div class="row"><button onclick="pins()">Refresh</button></div>
 <h3>Console</h3><div class="row"><input id="con" placeholder="command, e.g. help" onkeydown="if(event.key==='Enter')cmd(this.value)"><button onclick="cmd($('con').value)">Send</button></div>
 <div class="row"><button onclick="dlog()">Debug log</button></div></details></section>

<div class="card" id="replyc" style="display:none"><div class="row" style="margin:0"><b style="flex:1">Answer</b><button onclick="$('replyc').style.display='none'">×</button></div><pre id="reply"></pre></div>
</main>
<script>
const $=id=>document.getElementById(id);
$('ldg').remove();
const TABS=[['overview','Overview'],['ebl','12 V system'],['fresh','Fresh water'],['grey','Grey water'],['outputs','Outputs'],['inputs','Inputs'],['usb','USB'],['tilt','Tilt'],['climate','Climate'],['truma','Truma'],['wifi','Wi-Fi'],['system','System']];
let S=null,tab=(location.hash||'#overview').slice(1);
function show(t){tab=TABS.some(x=>x[0]===t)?t:'overview';location.hash=tab;if(tab==='system')pins();if(tab==='wifi'&&!scanL)scan();
 $('tabs').innerHTML=TABS.filter(([k])=>!tabOff(k)).map(([k,n])=>`<button class="${k===tab?'on':''}" onclick="show('${k}')">${n}</button>`).join('');
 for(const[k]of TABS)$('t-'+k).classList.toggle('on',k===tab);
 $('tabs').querySelector('.on').scrollIntoView({inline:'center',block:'nearest'});}
const f=(v,d=1,u='')=>v===null||v===undefined||isNaN(v)?'–':Number(v).toFixed(d)+u;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const chip=(t,c='')=>`<span class="chip ${c}">${esc(t)}</span>`;
const onoff=(b,a='on',o='off')=>`<span class="${b?'on-txt':'off-txt'}">${b?a:o}</span>`;
// PIN: kept for this browser tab only (sessionStorage), sent as the X-Pin header with every request
let pinWait=null;
const pinGet=()=>{try{return sessionStorage.getItem('pin')||''}catch(e){return ''}};
const pinPut=v=>{try{v?sessionStorage.setItem('pin',v):sessionStorage.removeItem('pin')}catch(e){}};
function askPin(msg){$('pinmsg').textContent=msg||'This change needs the board\'s 6-digit PIN.';$('pinin').value='';$('pind').showModal();setTimeout(()=>$('pinin').focus(),50);return new Promise(r=>pinWait=r)}
function pinOk(){const v=$('pinin').value.trim();if(!/^\d{6}$/.test(v)){$('pinin').focus();return}$('pind').close();pinPut(v);if(pinWait)pinWait(true);pinWait=null}
function pinCancel(){$('pind').close();if(pinWait)pinWait(false);pinWait=null}
$('pinin').addEventListener('keydown',e=>{if(e.key==='Enter')pinOk()});
// a request that may need the PIN: asks for it (again) when the board says so
async function pfetch(url,opt){opt=opt||{};for(let i=0;i<3;i++){opt.headers=Object.assign({},opt.headers||{},{'X-Pin':pinGet()});
 const r=await fetch(url,opt);const t=await r.text();
 if(/^denied: PIN locked/.test(t)){alert(t);return t}
 if(!/^denied: PIN/.test(t))return t;
 if(!await askPin(pinGet()?'Wrong PIN, try again.':''))return 'Cancelled: no PIN.'}return 'denied: PIN needed'}
async function pinSet(){const v=$('pinnew').value.trim();if(!/^\d{6}$/.test(v)){alert('The PIN needs 6 digits.');return}
 const t=await cmd('pin set '+v);if(t&&t.startsWith('ok')){pinPut(v);$('pinnew').value='';alert('PIN set')}}
function pinForget(){pinPut('');alert('This device forgot the PIN.')}
async function upload(){const f=$('fwfile').files[0];if(!f){alert('Choose the WEBPAGE-UPDATE-ONLY_… file first.');return}
 const fd=new FormData();fd.append('f',f,f.name);$('reply').textContent='Uploading…';$('replyc').style.display='block';
 $('reply').textContent=await pfetch('/update',{method:'POST',body:fd})}
// the one on/off switch (the same on Venus OS mods and the dashboard): flips at once, waits for the board
function setSw(id,on,wait){const b=$(id);if(!b)return;b.classList.toggle('on',!!on);b.classList.toggle('wait',!!wait);b.setAttribute('aria-checked',!!on)}
function swCmd(b,onCmd,offCmd){const on=!b.classList.contains('on');b.classList.toggle('on',on);b.classList.add('wait');b.setAttribute('aria-checked',on);cmd(on?onCmd:offCmd,1)}
async function cmd(c,quiet){if(!c)return;try{const t=await pfetch('/api/cmd',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'c='+encodeURIComponent(c)});if(!quiet){$('reply').textContent=t;$('replyc').style.display='block';}refresh();return t;}catch(e){$('reply').textContent='No answer: '+e;$('replyc').style.display='block';}}
// Same heater control as the mods page and the dashboard (labels and set points as in the Pi's truma_job.py; a test
// compares them). What was tapped shows at once until the heater reports it; taps within 0.6 s go out as one command.
// The tapped control carries the progress: a ring runs around it, green with a tick when the heater has it, a shake when not.
let TW={},TQ=null,TQt=0,TS=null,TD=null;
const THS=[8,17,21,23];
const TWAT=[['off','Off'],['eco','Eco 40°'],['hot','Hot 60°'],['boost','Boost']],TFAN=[['eco','Eco'],['high','High']];
// the van picker: wheelbase / track of the Jumper / Ducato / Boxer (X250 / X290) lengths, saved at once
function vanPick(){const v=$('tl-veh').value;if(!v)return;const[w,t]=v.split('/');$('tl-wb').value=w;$('tl-tr').value=t;cmd('tilt wheelbase '+w+' '+t)}
// src: the one control that was tapped last; only it carries the ring (taps merge into one command)
function tset(o,src){if(o.room!=null&&!(o.room>=5&&o.room<=30))return;TQ=Object.assign(TQ||{},o);
 for(const k in o)TW[k]={v:String(o[k]),until:Date.now()+120000};TS={t0:Date.now(),st:'wait',src:src||tkey(o),v:Object.assign({},TS&&TS.st!=='done'&&TS.st!=='fail'?TS.v:{},o)};if(S)render();clearTimeout(TQt);TQt=setTimeout(tsend,600)}
async function tsend(){const tr=S.truma||{},w=TQ||{},x=tr.tr||{};TQ=null;
 const c='truma set heat='+(w.heat||(tr.heat?'on':'off'))+' room='+(w.room!=null?w.room:Math.round(tr.set||20))+' fan='+(w.fan||(tr.fan==='high'?'high':'eco'))+(w.water?' water='+w.water:'');
 TS={t0:TS?TS.t0:Date.now(),v:TS?TS.v:w,st:'board',id:x.id||0,m:x.merged||0};render();
 const t=await cmd(c,1);if(!TS)return;
 if(!t||!/^ok/.test(t)){TS={t0:TS.t0,v:TS.v,st:'fail',why:t||'no answer',end:Date.now()};TW={}}else if(TS.st==='board')TS.st='cp';render()}
function tkey(o){return o.heat==='off'&&o.water==='off'?'all':o.room!=null?'dial':o.water?'water:'+o.water:o.fan?'fan:'+o.fan:'pw'}
function tby(d){const tr=S.truma||{};const v=+twant('room',tr.set==null?20:Math.round(tr.set))+d;tset({room:Math.max(5,Math.min(30,v)),heat:'on'},'dial')}
function twant(k,cur){const w=TW[k];if(!w)return cur;if(w.v===String(cur)&&!TQ||Date.now()>w.until){delete TW[k];return cur}return w.v}
function tseg(id,k,cur,opts,m){const v=twant(k,cur);$(id).innerHTML=opts.map(([x,n])=>`<button class="${v===x?'on':''}${m&&m.src===k+':'+x?' '+m.st:''}" onclick="tset({${k}:'${x}'},'${k}:${x}')">${n}</button>`).join('')}
// where the change is (board → CP plus asked → fetched → took it → heater shows it), from the board's trace: the ring
// on what was tapped (hpend), then hdone or hbad for 1.6 s; the ring's clocks survive redraws
function tmark(tr){const ln=tline(tr);if(!ln)return null;const v=TS.v||{},r=document.documentElement.style;
 r.setProperty('--spin',-(Date.now()%1400)+'ms');r.setProperty('--fade',-(TS.end?Math.min(1600,Date.now()-TS.end):0)+'ms');
 return{v,src:TS.src,st:ln[0]==='ok'?'hdone':ln[0]==='bad'?'hbad':'hpend',all:v.heat==='off'&&v.water==='off',why:ln[0]==='bad'?ln[1]:''}}
function tline(tr){if(!TS)return null;const s=Math.round((Date.now()-TS.t0)/1000),x=tr.tr,mine=x&&TS.id!=null&&(x.id>TS.id||x.id===TS.id&&x.merged>TS.m);
 if(TS.st==='done'||TS.st==='fail'){if(Date.now()-TS.end>(TS.st==='fail'?6000:1600)){TS=null;return null}return TS.st==='done'?['ok','✓ The heater has it ('+TS.s+' s)',100]:['bad','Not changed: '+TS.why,100]}
 const end=(st,why,sec)=>{TS=Object.assign(TS,{st,why,s:sec,end:Date.now()});if(st==='fail')TW={};return tline(tr)};
 if(TS.st==='wait')return['','Sending…',10];if(TS.st==='board')return['','Sent to the I/O extension…',30];
 if(mine){if(x.res==='refused')return end('fail','the CP plus refused it (code '+x.code+')');if(x.res==='none')return end('fail','the CP plus fetched it but never answered');
  if(x.st[3])return end('done','',((Date.now()-TS.t0)/1000).toFixed(1));if(x.st[2])return['','CP plus took it · waiting for the heater · '+s+' s',85];if(x.st[1])return['','CP plus is taking it · '+s+' s',70]}
 if(s>120)return end('fail','the CP plus never fetched it');return['','Waiting for the CP plus · '+s+' s',55]}
function tdial(set,room,on,live){const c=100,r=82,a=-135+270*(Math.max(5,Math.min(30,set))-5)/25,P=x=>[c+r*Math.sin(x*Math.PI/180),c-r*Math.cos(x*Math.PI/180)],
 arc=(x,y)=>{const[p,q]=P(x),[u,v]=P(y);return`M${p.toFixed(1)} ${q.toFixed(1)}A${r} ${r} 0 ${y-x>180?1:0} 1 ${u.toFixed(1)} ${v.toFixed(1)}`},[kx,ky]=P(a),col=!live?'#555':on?'#e8590c':'#888';
 return`<svg viewBox="0 0 200 200"><path d="${arc(-135,135)}" stroke="#2a2a2a" stroke-width="12" fill="none" stroke-linecap="round"/><path d="${arc(-135,Math.max(-134.9,a))}" stroke="${col}" stroke-width="12" fill="none" stroke-linecap="round"/>`+
 `<circle cx="${kx.toFixed(1)}" cy="${ky.toFixed(1)}" r="12" fill="#fff" style="cursor:grab"/><text x="100" y="104" text-anchor="middle" font-size="48" font-weight="300" fill="currentColor">${set}<tspan font-size="16" fill="#888"> °C</tspan></text>`+
 `<text x="100" y="128" text-anchor="middle" font-size="13" fill="#888">Room ${f(room,1,' °C')}</text><text x="100" y="150" text-anchor="middle" font-size="11" letter-spacing="1.5" fill="${col}">${!live?'NO DATA':on?'HEATING':'OFF'}</text></svg>`}
// only the knob drags; a finger elsewhere scrolls. Sent on release.
function tpt(ev){const r=$('tr-dial').getBoundingClientRect();return[(ev.clientX-r.left)/r.width*200-100,(ev.clientY-r.top)/r.height*200-100]}
$('tr-dial').addEventListener('pointerdown',ev=>{const tr=S&&S.truma;if(!tr||tr.lin!=='ok')return;const set=+twant('room',tr.set==null?20:Math.round(tr.set)),a=(-135+270*(set-5)/25)*Math.PI/180,[x,y]=tpt(ev);
 if(Math.hypot(x-82*Math.sin(a),y+82*Math.cos(a))>30)return;TD=set;$('tr-dial').setPointerCapture(ev.pointerId);ev.preventDefault()});
$('tr-dial').addEventListener('pointermove',ev=>{if(TD==null)return;const[x,y]=tpt(ev),a=Math.max(-135,Math.min(135,Math.atan2(x,-y)*180/Math.PI)),v=Math.round(5+25*(a+135)/270);if(v!==TD){TD=v;render()}});
$('tr-dial').addEventListener('pointerup',()=>{if(TD==null)return;const v=TD,tr=S.truma||{};TD=null;if(v!==+twant('room',Math.round(tr.set||20)))tset({room:v,heat:'on'},'dial');else render()});
$('tr-dial').addEventListener('pointercancel',()=>{TD=null;render()});
$('tr-dial').addEventListener('touchmove',ev=>{if(TD!=null)ev.preventDefault()},{passive:false});
function vnewer(a,b){a=String(a).split('.').map(Number);b=String(b).split('.').map(Number);for(let i=0;i<Math.max(a.length,b.length);i++){const x=a[i]||0,y=b[i]||0;if(x!==y)return x>y}return false}
// updates straight from GitHub: the board checks by itself on a Wi-Fi with internet (5.22); a new version shows on every tab
function fwAgo(x){return x<0?'':x<90?'just now':x<5400?Math.round(x/60)+' min ago':Math.round(x/3600)+' h ago'}
function fwShow(s){const n=s.fw_latest&&vnewer(s.fw_latest,s.version),net=!!s.sta_ip,busy=s.fw_busy;
 $('fwnew').textContent=busy?'Downloading… the board restarts by itself (1–2 min).':s.fw_check==='checking'?'Asking GitHub…':s.fw_err?'Update failed: '+s.fw_err
  :!net?'To update from GitHub, join a Wi-Fi with internet (Wi-Fi tab). Or update from Venus OS mods: Settings → Updates.'
  :s.fw_check?'Could not check: '+s.fw_check:s.fw_latest?(n?'Version '+s.fw_latest+' is available.':'Up to date'+(s.fw_checked_s>=0?' (checked '+fwAgo(s.fw_checked_s)+').':'.')):'Not checked yet.';
 $('fwnew').className=s.fw_err||s.fw_check&&s.fw_check!=='checking'?'bad-txt':n?'':'mut';
 $('fwchk').disabled=!net||busy||s.fw_check==='checking';$('fwinst').style.display=n&&!busy&&net&&!inMods?'':'none';
 $('fwban').style.display=n&&net&&!inMods||busy?'flex':'none';$('fwban-t').textContent=busy?'Updating the firmware… the board restarts by itself.':'Firmware '+s.fw_latest+' available (this is '+s.version+')';
 $('fwban-b').style.display=busy?'none':''}
// inside Venus OS mods its Updates page installs it, in the safe order (mods, this board, sensors) (5.29)
const inMods=self!==top;
function fwInstall(){if(confirm((S&&S.pi_ago_s>=0&&S.pi_ago_s<300?'Update Venus OS mods first, if it has an update.\n\n':'')+'Download firmware '+((S&&S.fw_latest)||'')+' from GitHub and install it? The board restarts by itself (1–2 min). If anything fails it keeps this firmware.'))cmd('fwget latest',1)}
const KIND={a:'analog in',i:'digital in',o:'output',b:'bus / other'};
async function pins(){try{const r=await fetch('/api/pins');const d=await r.json();
 $('pins-hw').textContent=d.devkit?'ESP32-S3 dev board build: only these pins are used.':'I/O board rev 0.5 build (pins.h).';
 $('pins').innerHTML=d.pins.sort((a,b)=>a.gpio-b.gpio).map(p=>`<tr><td class="mono">${p.gpio}</td><td>${esc(p.what)}</td><td>${esc(p.plug)}</td><td>${KIND[p.kind]||p.kind}</td><td class="mono">${p.level===undefined?'':p.level?'high':'low'}</td></tr>`).join('');}
 catch(e){$('pins-hw').textContent='Could not read the pins (firmware older than 5.3?)';}}
async function dlog(){$('reply').textContent=await pfetch('/api/dlog');$('replyc').style.display='block'}
// Wi-Fi, as on the micro sensor: saved networks, networks nearby (tap one), and what happens right under it
let scanL=null,wfLocal=null;
const bars=r=>r>-60?'▂▄▆█':r>-70?'▂▄▆':r>-80?'▂▄':'▂';
async function scan(){$('wf-nets').innerHTML='<span class="mut">searching…</span>';try{const r=await fetch('/api/wifiscan');scanL=await r.json()}catch(e){scanL=[]}
 $('wf-nets').innerHTML=scanL.length?scanL.sort((a,b)=>b.r-a.r).map(n=>`<div class="net" data-s="${esc(n.s)}" onclick="wpick(this.dataset.s,${!!n.o},${!!n.k})"><span>${n.o?'':'🔒 '}${esc(n.s)}${n.k?' <span class="mut">saved</span>':''}</span><span class="mut">${bars(n.r)}</span></div>`).join(''):'<span class="mut">No networks found (2.4 GHz only).</span>'}
function wpick(name,open,saved){if(saved){wgo(name,null);return}$('wf-form').classList.remove('hide');$('wf-s').value=name;$('wf-p').value='';$('wf-prow').classList.toggle('hide',!!open);(name?$('wf-p'):$('wf-s')).focus()}
function wgo(name,pass){wfLocal={ssid:name,t:Date.now()};$('wf-form').classList.add('hide');wmsg('busy','Connecting to \''+name+'\'…');cmd('wifi join '+name+(pass==null?'':'\t'+pass),1)}
function wjoin(){const n=$('wf-s').value.trim();if(n)wgo(n,$('wf-prow').classList.contains('hide')?'':$('wf-p').value)}
function wmsg(st,t){const m=$('wf-msg');m.className='msg '+(st==='ok'?'ok':st==='failed'?'err':st?'busy':'');m.textContent=t||''}
function wforget(n){if(confirm('Forget \''+n+'\'?'))cmd('wifi forget '+n)}
async function appass(){alert(await pfetch('/api/password',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'p='+encodeURIComponent($('ap-p').value)}))}
const TCODES={W17:["Water overtemperature (hot water mode with an empty water container)","Switch the heater off, let it cool down completely, fill the water container, then switch it on again."],
 W18:["Air overtemperature: warm-air ducts not connected, outlets or recirculation intake blocked","Connect all warm-air ducts and check them for kinks, clear the outlets and the recirculation intake, ventilate the installation space."],
 W21:["Room temperature sensor or its cable faulty","Check the cable and connectors of the room temperature sensor; it reads about 12.6 kΩ at 20 °C; replace it if faulty."],
 W24:["Imminent undervoltage: battery below 10.4 V","Check with the engine running; charge the battery, check the contacts, replace an old battery."],
 E29:["FrostControl heating element draws too much current","The FrostControl heating element needs replacing."],
 E41:["Electronics blocked","Acknowledge the fault. If it comes back: Truma Service."],
 W42:["Window above the flue open","Close and lock the window above or next to the flue cowl: its window switch stops the heater."],
 E43:["Overvoltage: 12 V supply above 16.4 V","Make sure the heater gets a proper 12 V under load; as a test, disconnect the charger and the solar charger."],
 E44:["Undervoltage: battery below 10.0 V","Charge the battery, check the contacts, replace an old battery."],
 W45:["No 230 V supply or 230 V overheating protection tripped (Combi E)","Make sure the heater has 230 V; have the 230 V fuse checked by a qualified person; reset the 230 V overheating protection."],
 E111:["Fault in the electronics","Make sure the heater gets a proper 12 V under load; as a test, disconnect the charger and the solar charger. If it stays: Truma Service."],
 E112:["Flame out or not detected, gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E121:["Flame unstable or out, gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E122:["Flame not detected, gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer. Also possible: flue blocked, regulator or electronics faulty (then Truma Service)."],
 E202:["Flame out or not detected, gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E211:["Flame out or not detected, gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E212:["Flame not detected: gas, flue or electronics","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer. Also possible: flue blocked, regulator or electronics faulty (then Truma Service)."],
 W255:["No 12 V at the heater or no connection to the control panel","Switch the heater's 12 V back on (often on the vehicle's own control panel), check that the panel cable sits firmly at the CP plus and the heater, check the fuses. Do NOT run RESET → PR SET. The warning goes away by itself."],
 W301:["Overvoltage: 12 V supply too high","Make sure the heater gets a proper 12 V under load; as a test, disconnect the charger and the solar charger."],
 W417:["Overvoltage: 12 V supply too high","Make sure the heater gets a proper 12 V under load; as a test, disconnect the charger and the solar charger."],
 W302:["Undervoltage: battery too low","Charge the battery, check the contacts, replace an old battery."],
 W418:["Undervoltage: battery too low","Charge the battery, check the contacts, replace an old battery."],
 W303:["Imminent undervoltage: battery below 10.4 V","Check with the engine running; charge the battery, check the contacts, replace an old battery."],
 W411:["Imminent undervoltage: battery below 10.4 V","Check with the engine running; charge the battery, check the contacts, replace an old battery."],
 W401:["Hot water mode with an empty water container","Switch the heater off, let it cool down completely, fill the water container, then switch it on again."],
 W402:["Air overtemperature","Connect all warm-air ducts and check them for kinks, clear the outlets and the recirculation intake, ventilate the installation space."],
 W407:["No 230 V supply (Combi E)","Make sure the heater has 230 V; have the 230 V fuse checked by a qualified person."],
 W408:["Gas supply interrupted in mixed mode (Combi E)","Restore the gas supply, start in gas mode, acknowledge the fault, then switch back to mixed mode."],
 W412:["Window above the flue open","Close and lock the window above or next to the flue cowl: its window switch stops the heater."],
 E507:["Gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E516:["Gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E517:["Gas supply interrupted","Check the gas: bottle not empty and open, quick-closing valve in the gas line open, regulator not iced up (a regulator heater such as EisEx helps), propane rather than butane (butane does not work well below 10 °C), and the flue cowl outside free of snow, ice or leaves. A faulty gas regulator is a job for a gas engineer."],
 E607:["Heater locked: more than four fault resets within 15 minutes","Remove the actual cause first, wait 15 minutes, then acknowledge the fault."],
 E621:["Room temperature sensor or its cable faulty","If the code flashes, wait out the 15-minute lockout and acknowledge. If it stays: check the cable and connectors; the sensor reads about 12.6 kΩ at 20 °C; replace it if faulty."],
 E624:["Short circuit in the FrostControl heating element","The FrostControl heating element needs replacing."],
 E632:["230 V overheating protection tripped (Combi E)","Reset the 230 V overheating protection (reset button, see the Combi manual)."]};
const TACK="Acknowledge on the CP plus: press the knob (from standby twice). Do not switch the CP plus off and on (it locks the heater for 15 minutes), and no more than 4 resets in 15 minutes (E 607 H). A flashing code: a 15-minute lockout is running, wait.";
// every number has one letter in Truma's list; the LIN bus sends only the number
function tcode(t){t=Object.assign({},t,{ecls:TCODES['W'+t.err]?'W':TCODES['E'+t.err]?'E':t.ecls});const k=t.ecls+t.err,c=TCODES[k];
 return {title:t.ecls+' '+t.err+' H'+(c?': '+c[0]:''),help:(c?'What to do: '+c[1]:(t.ecls==='E'?'Error: the heater stops.':'Warning: the heater keeps running.')+' Not in Truma\'s published list for the gas Combi: note the code and contact Truma Service.'),ack:t.ecls==='E'?TACK:''}}
const AX=['+x','-x','+y','-y','+z','-z'];
$('ax-f').innerHTML=AX.map(a=>`<option>${a}</option>`).join('');$('ax-l').innerHTML=AX.map(a=>`<option>${a}</option>`).join('');$('ax-l').value='+y';
let devkit=false,firstDone=false;
const BOARD_ONLY=['ebl','outputs','inputs','usb','tilt','climate'];
// parts in use (5.26): a tab whose parts are all "not used" is hidden
const TAB_PARTS={ebl:['ebl'],fresh:['fresh'],grey:['grey'],usb:['usb'],tilt:['tilt'],climate:['climate'],truma:['truma']};
const unused=()=>new Set((typeof S==='object'&&S&&(S.unused||(S.io||{}).unused))||[]);
const tabOff=k=>(devkit&&BOARD_ONLY.includes(k))||(TAB_PARTS[k]||[]).length>0&&TAB_PARTS[k].every(p=>unused().has(p));
function render(){const s=S,io=s.io||{},pw=io.power||{},e=io.ebl||{},fr=io.fresh||{},g=s.grey||{},cl=io.climate||{},tl=io.tilt||{},tr=s.truma||{},lin=io.lin||{};
 const venus=s.pi_ago_s>=0&&s.pi_ago_s<300;
 if(!firstDone){firstDone=true;if(!s.sta_ssid&&s.wifi_mode!=='ap'&&tab==='overview')show('wifi')}   // a new board: its Wi-Fi first
 if((io.board==='devkit')!==devkit){devkit=io.board==='devkit';show(devkit&&BOARD_ONLY.includes(tab)?'overview':tab);}
 $('pills').innerHTML=`<span class="pill"><span class="dot ${venus?'bt':''}"></span>Venus OS</span> <span class="pill"><span class="dot ${s.ap_on||s.sta_ip?'ok':''}"></span>${s.sta_ip?esc(s.sta_ssid)+(s.on_backup?' (hotspot)':''):s.ap_on?'own Wi-Fi':'Wi-Fi off'}</span> <span class="pill">${esc(s.version)}${devkit?' dev board':''}</span>`;
 // overview
 const outs=io.out||[],ins=io.in||[],un=unused(),uk=[...un].join();
 if(uk!==window._uk){window._uk=uk;show(tabOff(tab)?'overview':tab);}
 const T=(t,label,val,sub='')=>tabOff(t)?'':`<div class="tile" onclick="show('${t}')"><span class="mut">${label}</span><b>${val}</b>${sub?`<span class="mut">${sub}</span>`:''}</div>`;
 $('ov').innerHTML=(devkit?'':`<div class="tile"><span class="mut">Battery</span><b>${f(pw.v,2,' V')}</b></div>`)+T('ebl','12 V system',onoff(e.on),e.mains?'mains present':'no mains')
  +T('fresh','Fresh water',f(fr.pct,0,' %'),f(fr.l,0,' L'))+T('grey','Grey water',g.rods?g.wet+' / '+g.rods:'–',g.fault?'<span class="bad-txt">rod fault</span>':'rods wet')
  +outs.filter(o=>o.used!==false).map(o=>T('outputs',esc(o.name),onoff(o.on))).join('')+ins.filter(i=>i.used!==false).map(i=>T('inputs',esc(i.name),i.active?'<span class="bad-txt">ACTIVE</span>':'<span class="off-txt">inactive</span>')).join('')
  +T('usb','USB socket',onoff((io.usb||{}).on))+T('climate',esc(cl.name||'Climate'),f(cl.c,1,' °C'),f(cl.rh,0,' %'))
  +T('tilt','Tilt',f(tl.pitch,1,'°')+' / '+f(tl.roll,1,'°'),tl.moving?'moving':'')+T('truma','Truma',esc(tr.lin||'–'),tr.room!==null&&tr.room!==undefined?f(tr.room,1,' °C'):'');
 $('ovmsg').textContent=s.wifi_reason?'Own Wi-Fi on: '+s.wifi_reason:'';
 // power
 // ebl
  $('ebl-st').innerHTML=(e.busy?chip('switching…','warn'):'')+(e.result&&/stayed/.test(e.result)?chip(e.result,'bad'):'');
 setSw('ebl-sw',e.on,e.busy);if(e.keep!==undefined&&document.activeElement!==$('ebl-k'))$('ebl-k').checked=!!e.keep;
 // fresh
 $('fr-pct').textContent=f(fr.pct,0,' %');$('fr-bar').style.width=Math.max(0,Math.min(100,fr.pct||0))+'%';$('fr-l').textContent=f(fr.l,1)+' / '+f(fr.cap,0)+' L';
 $('fr-mm').textContent=f(fr.mm,0,' mm');$('fr-sig').textContent=f(fr.v,3,' V');const w=io.water||{};$('fr-tn').textContent=w.name||'Water temperature';$('fr-t').textContent=f(w.c,1,' °C');
 $('fr-flags').innerHTML=(fr.fault?chip('sensor fault','bad'):'')+(fr.slosh?chip('sloshing','warn'):'')+(fr.fill?chip('filling','ok'):'')+(fr.drain?chip('draining'):'')+(fr.sim?chip('SIMULATION','warn'):'')+(s.fast_s?chip('fast mode '+s.fast_s+' s','warn'):'')+(w.present?'':chip('no water temperature probe'));
 const sel=$('fr-tank');if(document.activeElement!==sel)sel.innerHTML=(s.tanks||[]).map(t=>`<option value="${t.n}" ${t.n==s.tank?'selected':''}>${esc(t.name)} (${f(t.cap,0)} L)</option>`).join('');
 $('fr-zero').textContent='zero offset '+f(s.zero_mm,1,' mm');
 $('cal-pts').innerHTML=s.cal_active?'Points: '+(s.cal_points||[]).map(p=>p[0]+' mm = '+p[1]+' L').join(', '):'';
 // grey
 $('gr-lv').textContent=g.rods?g.wet+' of '+g.rods+' rods':'–';$('gr-flags').innerHTML=g.fault?chip('a rod above a dry one: check the rods','bad'):'';
 const lv=['¼','½','¾','full'];$('gr-rods').innerHTML=(g.mv||[]).map((m,i)=>`<div class="rod"><span class="${g.mask>>i&1?'wet':''}">${g.rods===4?lv[i]:'rod '+(i+1)}</span><span class="mut" style="border:0;width:auto">${m} mV · GPIO${g.pins[i]}</span></div>`).join('');
 if(document.activeElement!==$('gr-thr'))$('gr-thr').placeholder='threshold mV (now '+g.thr+')';
 // outputs, inputs
 if(!$('outs').contains(document.activeElement))$('outs').innerHTML=outs.map(o=>{const u=o.used!==false;return`<div class="io${u?'':' off'}"><div class="row"><input class="nmx" value="${esc(o.name)}" aria-label="Name of output ${o.n}" onchange="cmd('out ${o.n} name '+this.value)">${u?`<button class="sw${o.on?' on':''}" role="switch" aria-checked="${!!o.on}" aria-label="${esc(o.name)}" onclick="swCmd(this,'out ${o.n} on','out ${o.n} off')"></button>`:''}</div><div class="row"><label class="tick"><input type="checkbox"${u?' checked':''} onchange="cmd('use out${o.n} '+(this.checked?'on':'off'))"> In use</label>${u?`<select aria-label="Wiring" onchange="cmd('out ${o.n} mode '+this.value)"><option value="direct"${o.mode!=='twoway'?' selected':''}>Direct</option><option value="twoway"${o.mode==='twoway'?' selected':''}>With wall switch</option></select><span class="mut">${o.load?'current flows':''}</span>`:''}</div></div>`}).join('');
 $('use').innerHTML=(io.use||[]).filter(u=>!devkit||['fresh','grey','water','truma'].includes(u.k)).map(u=>`<div class="row swr"><span>${esc(u.l)}</span><button class="sw${u.used?' on':''}" role="switch" aria-checked="${!!u.used}" aria-label="${esc(u.l)}" onclick="swCmd(this,'use ${u.k} on','use ${u.k} off')"></button></div>`).join('')||'<p class="mut">Needs firmware 5.26.</p>';
 if(!$('ins').contains(document.activeElement))$('ins').innerHTML=ins.map(x=>{const u=x.used!==false;return`<div class="io${u?'':' off'}"><div class="row"><input class="nmx" value="${esc(x.name)}" aria-label="Name of input ${x.n}" onchange="cmd('in ${x.n} name '+this.value)">${u?(x.active?'<span class="bad-txt">ACTIVE</span>':'<span class="off-txt">inactive</span>'):''}</div><div class="row"><label class="tick"><input type="checkbox"${u?' checked':''} onchange="cmd('use in${x.n} '+(this.checked?'on':'off'))"> In use</label>${u?`<select aria-label="Active when" onchange="cmd('in ${x.n} active '+this.value)"><option value="high"${x.when!=='low'?' selected':''}>Active with voltage</option><option value="low"${x.when==='low'?' selected':''}>Active without voltage</option></select>`:''}</div></div>`}).join('');
 {const u=io.usb||{};$('usb-on').innerHTML=onoff(u.on);setSw('usb-sw',u.on);$('usb-st').innerHTML=(u.state==='charging'?chip('charging '+f(u.v,1,' V'),'ok'):u.state==='idle'?chip('on, nothing charging'):u.state==='blocked'?chip('off: '+(u.block||'blocked'),'warn'):'')+chip('off below '+f(u.low_v,1,' V')+' battery');}
 // tilt
 if(tl.pitch!=null&&tl.roll!=null){const c=v=>Math.max(-5,Math.min(5,v))*14,b=$('tl-ball'),lv=Math.max(Math.abs(tl.pitch),Math.abs(tl.roll))<1;b.setAttribute('cx',(120-c(tl.roll)).toFixed(1));b.setAttribute('cy',(115-c(tl.pitch)).toFixed(1));b.setAttribute('fill',lv?'var(--ok)':'var(--acc)')}
 $('tl-p').textContent=f(tl.pitch,1,'°');$('tl-r').textContent=f(tl.roll,1,'°');$('tl-flags').innerHTML=(tl.ok?'':chip('LIS3DH not found','bad'))+(tl.moving?chip('moving','warn'):'');
 (tl.wheels||[]).forEach((v,i)=>$('w'+i).textContent=['front left','front right','rear left','rear right'][i]+': '+f(v,0));
 $('tl-dim').textContent='wheelbase '+tl.wb+' mm, track '+tl.track+' mm';
 if(document.activeElement!==$('tl-veh')){const o=[...$('tl-veh').options].find(x=>x.value===tl.wb+'/'+tl.track);if(o&&!$('tl-veh').value)$('tl-veh').value=o.value}
 // climate
 $('cl-name').textContent=cl.name||'Climate';$('cl-t').textContent=f(cl.c,1,' °C');$('cl-rh').textContent=f(cl.rh,0,' %');$('cl-dew').textContent=f(cl.dew,1,' °C');
 $('cl-flags').innerHTML=(cl.ok?'':chip('SHT40 not found','bad'))+(cl.ok&&cl.c-cl.dew<3?chip('condensation risk','warn'):'')+chip('offset '+f(cl.off,1,' °C'));
 // truma
 $('tr-st').innerHTML=chip('LIN: '+(tr.lin||'–'),tr.lin==='ok'?'ok':'')+(tr.sim?chip('SIMULATION','warn'):'');setSw('tr-sim',tr.sim);setSw('ph-bt',s.bt);setSw('lin-log',lin.log);
 const live=tr.lin==='ok',heat=twant('heat',tr.heat?'on':'off')==='on',rs=TD!=null?TD:+twant('room',tr.set==null?20:Math.round(tr.set));
 const m=tmark(tr),mk=c=>c&&m&&!(m.st==='hbad'&&Date.now()-TS.end>1600)?' '+m.st:'',hs=!live?'':heat?String(rs):'off';
 $('tr-dial').innerHTML=tdial(rs,tr.room,heat,live);$('tr-dial').className='tdial'+mk(m&&m.src==='dial');$('tr-pw').className='rb pw'+(heat?' on':'')+mk(m&&m.src==='pw');
 $('tr-hs').innerHTML=[['off','Off']].concat(THS.map(n=>[String(n),n+'°'])).map(([x,n])=>`<button class="${hs===x?'on':''}${mk(m&&m.src==='step:'+x)}" onclick="tset(${x==='off'?"{heat:'off'}":"{heat:'on',room:"+x+"}"},'step:${x}')">${n}</button>`).join('');
 tseg('tr-wat','water',tr.water||'',TWAT,m&&mk(1)?m:null);tseg('tr-fan','fan',tr.fan||'',TFAN,m&&mk(1)?m:null);$('tr-off').className='alloff'+mk(m&&m.src==='all');
 $('tr-step').textContent=m&&m.why?m.why:'';
 $('tr-clk').textContent=(tr.clock||'–')+({wait:' · setting…',ok:' · set',refused:' · refused',none:' · no answer'}[tr.clkset]||'');$('tr-clkb').disabled=!live||tr.clkset==='wait';
 $('tr-water').textContent=(tr.water||'–')+' · '+f(tr.wt,0,' °C');$('tr-op').textContent=(tr.op||'–')+(tr.burn?' · '+tr.burn:'');
 if(tr.err&&typeof tcode==='function'){const c=tcode(tr);$('tr-err').innerHTML=`<p class="bad-txt">${esc(c.title)}</p><p class="mut">${esc(c.help)}</p><p class="mut">${esc(c.ack)}</p>`}else $('tr-err').innerHTML='';
 setSw('tr-ans',lin.answer);
 $('tr-ansh').textContent=!lin.answer?'Off: the board only listens, the heater can\'t be switched from here.':lin.registered?'The CP plus knows the board ('+(lin.answers||0)+' answers).':(lin.headers?'Now on the CP plus: Settings → PR SET → Init.':'No LIN data yet: check the RJ12 cable (CP plus → J8).');
 $('lin-sum').textContent=`${lin.bytes||0} bytes, ${lin.headers||0} headers, ${lin.frames||0} answered frames, ${lin.bad||0} bad checksums${lin.log?' · logging':''}`;
 $('lin-t').innerHTML=(lin.ids||[]).map(x=>`<tr><td class="mono">${x.id.toString(16).toUpperCase().padStart(2,'0')}</td><td class="mono">${x.d.replace(/(..)/g,'$1 ')}</td><td>${x.n}</td><td>${x.ago} s</td></tr>`).join('');
 // system
 $('ipl').style.display=s.sta_ip?'block':'none';
 if(s.sta_ip)$('ipl').innerHTML='Address on '+esc(s.sta_ssid)+': <a href="http://'+esc(s.sta_ip)+'/"><b>'+esc(s.sta_ip)+'</b></a>';
 $('wf-st').innerHTML=s.sta_ip?`<b class="on-txt">Connected to ${esc(s.sta_ssid)}</b> <a href="http://${s.sta_ip}/" target="_blank">${s.sta_ip}</a>`:s.joining?`<b>Connecting to ${esc(s.sta_ssid)}…</b>`:s.sta_ssid?`<b class="bad-txt">Not connected to ${esc(s.sta_ssid)}</b> ${esc(s.sta_err||'')}`:'<b>Not on a Wi-Fi network</b>';
 {const jn=s.join||{};if(jn.st&&!(wfLocal&&wfLocal.ssid!==jn.ssid&&Date.now()-wfLocal.t<8000))wmsg(jn.st,jn.msg);else if(wfLocal&&Date.now()-wfLocal.t>40000)wmsg('','')}
 $('wf-known').innerHTML=(s.known||[]).length?s.known.map(k=>{const on=s.sta_ip&&k===s.sta_ssid;return`<div class="net"><span>${esc(k)}</span><span>${on?'<b class="on-txt">connected</b>':`<button data-s="${esc(k)}" onclick="wgo(this.dataset.s,null)">Connect</button>`} <button class="lnk" data-s="${esc(k)}" onclick="wforget(this.dataset.s)">Forget</button></span></div>`}).join(''):'<div class="mut">None yet</div>';
 $('wf-mode').innerHTML=[['van','Wi-Fi network'],['ap','Own Wi-Fi always']].map(([m,n])=>`<button class="${s.wifi_mode===m?'on':''}" onclick="${m==='ap'&&s.wifi_mode!=='ap'?"if(confirm('Own Wi-Fi only: the board leaves the van Wi-Fi, so Venus OS and the Pi lose it until you switch back here. Continue?'))":''}cmd('wifi mode ${m}',1)">${n}</button>`).join('');
 $('nopin').style.display=s.pin===false&&!s.pin_off?'block':'none';const fo=(s.io||{}).fw_ota||{};$('rbk').style.display=fo.rolled_back?'block':'none';$('trial').style.display=fo.trial?'block':'none';
 $('pinst').textContent=s.pin?('PIN set'+(s.pin_lock_s?' · locked for '+s.pin_lock_s+' s after wrong tries':'')+(pinGet()?' · this device knows it':'')):(s.pin_off?'PIN switched off in this firmware: no PIN is needed.':'No PIN set');
 fwShow(s);
 $('fw').textContent='Firmware '+s.version+' · device '+s.device_id+' · up '+Math.floor(s.uptime_s/3600)+' h '+Math.floor(s.uptime_s/60)%60+' min · MAC '+(s.mac||'–');
 const ph=io.phone||{};$('ph-st').textContent=ph.pairing?'Pairing mode: '+(ph.msg||''):ph.paired?'Paired: '+(ph.seen>=0?'seen '+ph.seen+' s ago, '+ph.rssi+' dBm':'not seen yet'):'Not paired.';}
async function refresh(){try{const r=await fetch('/api/status');S=await r.json();render()}catch(e){}}
function loop(){refresh().finally(()=>setTimeout(loop,TS?1000:2000))}
// explanations: hidden behind a small i in front of them
document.querySelectorAll('p.tip').forEach(p=>{p.hidden=true;const b=document.createElement('button');b.type='button';b.className='itip';b.textContent='i';
 b.setAttribute('aria-label','What is this?');b.onclick=()=>{p.hidden=!p.hidden};p.before(b)});
show(tab);loop();
</script></body></html>
)HTML";
