// Generated from firmware/web/page.html by firmware/tools/embed_page.py: edit the HTML, not this file.
#pragma once
#include <Arduino.h>

static const char PAGE[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#000000">
<title>Micro sensor</title>
<style>
/* same look as the Pi's dashboard and mods page (and the I/O extension) */
:root{color-scheme:dark;--teal:#2ec4b6;--bg:#000;--fg:#e9edf1;--mut:#8b949e;--line:#2a3036;--card:#111417;--soft:#1b1f24;--acc:#387dc5;--accfg:#fff;--bad:#f35c58;--ok:#72b84c;--warn:#f0962e;--bt:#5b9be0;--still:#9b85ff;--zone:#ffffff12}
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
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px 14px}.grid b{display:block;font-size:20px;font-weight:400}
.tile{background:var(--soft);border:0;border-radius:14px;padding:10px 12px}
button,input,select{font:inherit;border-radius:12px;border:1px solid transparent;padding:9px 14px;background:var(--soft);color:var(--fg)}
input:focus,select:focus{outline:0;border-color:var(--acc)}
button{cursor:pointer;border-radius:999px;font-weight:500;transition:filter .15s}button:hover{filter:brightness(1.15)}
button.p{background:var(--acc);color:#fff}button.bad{color:var(--bad);border-color:var(--bad);background:transparent}button:disabled{opacity:.4}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}.row input{flex:1;min-width:0}
.seg{display:inline-flex;background:var(--soft);border-radius:22px;padding:3px;gap:2px;flex-wrap:wrap}
.seg button{border:0;border-radius:999px;padding:7px 13px;background:transparent;color:var(--mut)}
.seg button.on{background:var(--acc);color:#fff}
.item{display:flex;align-items:center;gap:8px;padding:11px 0;border-top:1px solid var(--line);flex-wrap:wrap}.item:first-child,h2+.item{border-top:0}
.item .nm{flex:1;min-width:120px}
input[type=checkbox]{appearance:none;-webkit-appearance:none;position:relative;width:46px;height:28px;flex:none;margin:0;padding:0;border:0;border-radius:14px;background:#2b2f34;cursor:pointer;transition:background .2s}input[type=checkbox]::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#8d8f92;transition:left .2s,background .2s}input[type=checkbox]:checked{background:var(--acc)}input[type=checkbox]:checked::after{left:21px;background:#fff}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px;background:#0a0c0e;border:1px solid var(--line);border-radius:12px;padding:10px;max-height:320px;overflow:auto;margin:6px 0}
dialog{border:0!important;border-radius:18px!important;padding:20px}dialog::backdrop{background:#000a;backdrop-filter:blur(4px)}
.seg.wide{display:flex;width:100%;flex-wrap:nowrap}.seg.wide button{flex:1;padding:7px 0;font-size:14px;white-space:nowrap}
.save{position:sticky;bottom:0;background:linear-gradient(transparent,var(--bg) 30%);padding:14px 0 10px;margin:0}
.item .v{text-align:right}.item input:not([type=checkbox]){width:130px}
.item small{flex-basis:100%;color:var(--mut);font-size:13px;margin-top:-4px}
.itip{all:unset;cursor:pointer;display:inline-grid;place-items:center;width:18px;height:18px;margin-left:8px;border-radius:50%;border:1px solid #333;color:var(--mut);font:italic 600 11px/1 Georgia,serif;vertical-align:middle}[hidden]{display:none!important}
.gates{display:grid;grid-template-columns:repeat(9,minmax(0,1fr));gap:3px;flex-basis:100%}.item .gates input{padding:6px 0;text-align:center;width:100%;min-width:0;border-radius:8px;font-size:14px;-moz-appearance:textfield}.gates input::-webkit-inner-spin-button,.gates input::-webkit-outer-spin-button{-webkit-appearance:none;margin:0}
.msg{font-size:14px;color:var(--mut);min-height:1em;margin-top:6px}.msg.err{color:var(--bad);font-weight:600}.msg.ok{color:var(--ok);font-weight:600}
.msg.busy{color:var(--acc);font-weight:600}.msg.busy::before{content:'';display:inline-block;width:.8em;height:.8em;margin-right:6px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:spin 1s linear infinite;vertical-align:-1px}
@keyframes spin{to{transform:rotate(360deg)}}@keyframes tap{0%{r:6;opacity:.9}70%{r:16;opacity:0}100%{r:16;opacity:0}}.tap{animation:tap 1.4s ease-out infinite}.phDot{width:7px;height:7px;border-radius:50%;background:var(--line);border:0;padding:0}.phDot.on{background:var(--fg)}#phArt svg{width:165px;height:auto;display:block;margin:0 auto}.lnk{background:none;border:0;color:var(--acc);padding:0 4px;font:inherit;cursor:pointer}
.scale{position:relative;height:10px;border-radius:5px;margin:14px 0 4px;background:linear-gradient(90deg,var(--ok) 0 var(--w1),var(--warn) var(--w1) var(--w2),var(--bad) var(--w2))}
.scale i{position:absolute;top:-5px;width:4px;height:20px;border-radius:2px;background:var(--fg);box-shadow:0 0 0 2px var(--card);transform:translateX(-2px)}
.ticks{display:flex;justify-content:space-between;color:var(--mut);font-size:12px}
.led{display:inline-block;width:8px;height:8px;border-radius:50%;vertical-align:-1px;margin-right:5px}
#fan{display:block;width:100%;max-width:360px;margin:4px auto 0}
.bars{display:grid;grid-template-columns:repeat(9,1fr);gap:4px;align-items:end;height:90px;margin-top:8px}
.bars div{position:relative;height:100%;background:var(--soft);border-radius:6px;overflow:hidden}
.bars b{position:absolute;bottom:0;left:0;width:50%;background:var(--bt)}.bars b.s{left:50%;background:var(--still)}
.bars u{position:absolute;left:0;width:50%;height:2px;background:var(--fg)}.bars u.s{left:50%}
.bars+.ticks span{flex:1;text-align:center}
details summary{cursor:pointer;color:var(--mut);font-size:14px;padding:4px 0}
.net{display:flex;justify-content:space-between;padding:12px 0;border-top:1px solid var(--line);cursor:pointer}.net:first-child{border-top:0}
.hide{display:none!important}
.hc{display:block;width:100%;height:120px;touch-action:pan-y}.hl{font-size:13px;color:var(--mut);margin:10px 0 2px;min-height:19px}
.hl b{font-weight:500;color:var(--fg)}.hday{color:var(--mut);font-size:12px;margin:10px 0 2px}.hev{font-variant-numeric:tabular-nums;font-size:15px}
.hhead{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px}.hhead h2{margin:0}.seg.hwin button{padding:4px 11px;font-size:13px}
</style></head><body><main>
<header><h1 id="name">Micro sensor</h1><div id="pills"></div></header>
<nav id="tabs"></nav>

<section data-tab="Status">
  <div class="card hide" id="phSt" style="padding:12px 18px"></div>
  <div class="card hide" id="addHint" style="border-color:var(--bt)"><b>Add in Venus OS</b><div class="mut">Mods page → popup “New micro sensor” → Add</div></div>


  <dialog id="phTst" style="background:var(--card);color:var(--fg);max-width:340px;width:calc(100% - 40px);text-align:center">
    <div style="font-size:20px;font-weight:600" id="tsN">–</div>
    <div class="mut" style="margin:2px 0 14px">Live test · updates every second</div>
    <svg id="tsBars" viewBox="0 0 120 64" style="width:150px;display:block;margin:0 auto"></svg>
    <div id="tsV" style="font-size:22px;font-weight:600;margin:12px 0 2px">–</div>
    <div class="mut" id="tsS" style="min-height:40px">–</div>
    <div style="text-align:left;background:var(--soft);border-radius:14px;padding:12px 14px;margin:14px 0;font-size:14px;line-height:1.55">
      <b>How to test</b>
      <ol style="margin:6px 0 0 18px;padding:0">
        <li>Next to the sensor the bars are full: <b>Hearing it</b>.</li>
        <li>Then either walk away 30 m or more with the phone, or switch Bluetooth off in <b>Settings → Bluetooth</b> (not in Control Center: that leaves Bluetooth on).</li>
        <li>The bars empty and <b>last heard</b> counts up. After <b id="tsAway">2 min</b> it shows Away.</li></ol></div>
    <div class="row" style="margin:0;justify-content:center"><button class="p" onclick="tsId=-1;$('phTst').close()">Done</button></div>
  </dialog>

  <dialog id="phDlg" style="background:var(--card);color:var(--fg);max-width:340px;width:calc(100% - 40px);text-align:center">
    <div id="phT" style="font-size:20px;font-weight:600">Add your iPhone</div>
    <div class="mut" id="phS" style="margin:4px 0 12px;min-height:20px">–</div>
    <div id="phArt"></div>
    <div id="phCap" style="font-weight:600;margin:12px 0 4px;min-height:22px"></div>
    <div id="phDots" style="display:flex;gap:6px;justify-content:center;margin-bottom:14px"></div>
    <div class="row" style="margin:0;justify-content:center" id="phBtns"></div>
  </dialog>

  <div id="st-air" class="hide">
    <div class="card">
      <div class="mut">CO₂</div>
      <div><span class="big" id="co2">–</span> <span class="mut">ppm</span></div>
      <div class="scale" id="scale"><i id="needle"></i></div>
      <div class="ticks"><span>400</span><span id="t-warn">800</span><span id="t-bad">1200</span><span>2000</span></div>
    </div>
    <div class="grid">
      <div class="tile"><span class="mut">Temperature</span><b id="temp">–</b></div>
      <div class="tile"><span class="mut">Humidity</span><b id="rh">–</b></div>
      <div class="tile"><span class="mut">LED</span><b id="ledA">–</b></div>
    </div>
    <div class="row" style="margin-top:12px"><button id="ledToggle" onclick="cmd(S.led_on?'led off':'led on')">LED off</button>
      <button onclick="if(confirm('Sensor outside for 3 min?'))cmd('frc 420')">Calibrate outside</button></div>
    <div class="msg" id="m-air"></div>
    <div class="card" style="margin-top:12px">
      <div class="hhead"><h2>History</h2><div class="seg hwin"><button data-w="86400" class="on">24 h</button><button data-w="172800">48 h</button></div></div>
      <div class="hl" id="hl-co2">CO₂ ppm</div><svg class="hc" id="h-co2"></svg>
      <div class="hl" id="hl-th"><span style="color:var(--warn)">Temperature °C</span> · <span style="color:var(--teal)">Humidity %</span></div><svg class="hc" id="h-th"></svg>
      <div class="mut h-since" style="margin-top:6px"></div>
    </div>
  </div>

  <div id="st-pres" class="hide">
    <div class="card">
      <div class="row" style="margin:0;justify-content:space-between">
        <div><div class="big" id="who">–</div><div class="mut" id="alarm">–</div></div>
        <button class="p" id="armBtn" onclick="cmd(S.alarm.armed?'disarm':'arm')">Arm</button>
      </div>
      <svg id="fan" viewBox="0 0 300 170" role="img" aria-label="What the radar sees, from above"></svg>
      <div class="ticks" style="justify-content:center;gap:14px;font-size:12px"><span><span class="led" style="background:var(--bt)"></span>moving</span><span><span class="led" style="background:var(--still)"></span>still</span><span><span class="led" style="background:#000;border:1px solid var(--line)"></span>ignored</span></div>
      <div class="msg" id="m-arm"></div>
    </div>
    <div class="row"><button id="calBtn" onclick="if(confirm('Leave the van and close the door. 60 s.'))cmd('calibrate 60')">Calibrate empty van</button></div>
    <div class="msg" id="m-cal"></div>
    <div class="card">
      <div class="hhead"><h2>Activity</h2><div class="seg hwin"><button data-w="86400" class="on">24 h</button><button data-w="172800">48 h</button></div></div>
      <svg class="hc" id="h-pres" style="height:44px"></svg>
      <div id="h-log" style="max-height:300px;overflow:auto"></div>
      <div class="mut h-since" style="margin-top:6px"></div>
    </div>
    <details class="card"><summary>Radar energy</summary>
      <div class="bars" id="bars"></div><div class="ticks" id="gticks"></div>
    </details>
  </div>

  <div id="st-unknown" class="hide card">
    <b>No sensor found</b><div class="mut" id="detect"></div>
    <div class="row"><button onclick="cmd('reboot')">Restart</button></div>
  </div>
</section>

<section data-tab="Wi-Fi">
  <div class="grid" style="margin-bottom:12px">
    <div class="tile"><span class="mut">Network</span><b id="w-ssid">–</b></div>
    <div class="tile"><span class="mut">Signal</span><b id="w-rssi">–</b></div>
    <div class="tile"><span class="mut">AP</span><b id="w-ap">–</b></div>
  </div>
  <div class="card">
    <h2>Saved</h2><div id="known"></div>
    <h2 style="margin-top:14px">Nearby <button class="lnk" onclick="scan()">search again</button></h2>
    <div id="nets"><div class="mut">Scanning …</div></div>
    <div id="joinForm" class="hide">
      <div class="row"><input id="j-ssid" placeholder="Network name"></div>
      <div class="row" id="passRow"><input id="j-pass" type="password" placeholder="Password"><label class="mut"><input type="checkbox" onchange="$('j-pass').type=this.checked?'text':'password'"> show</label></div>
      <div class="row"><button class="p" onclick="join()">Connect</button></div>
    </div>
    <div class="msg" id="m-wifi"></div>
    <div class="row"><button class="lnk" onclick="pickNet('',false)">Other network…</button></div>
  </div>
  <div class="card">
    <div class="mut" id="w-apname"></div>
    <div id="cfg-wifi"></div>
    <div class="row"><button class="p" onclick="save('Wi-Fi','m-ap')">Save</button></div>
    <div class="msg" id="m-ap"></div>
  </div>
</section>

<section data-tab="Settings">
  <div class="card hide" id="ph">
    <div class="hhead"><h2>Phones</h2><button id="phAdd" class="p" onclick="phOpen()">Add iPhone</button></div>
    <div id="phList"></div>
    <details id="phHist" class="hide" style="margin-top:6px"><summary class="mut">History</summary><div id="phLog" style="max-height:260px;overflow:auto"></div></details>
  </div>
  <div id="cfg"></div>
  <div class="row save"><button class="p" onclick="save()">Save</button></div>
  <div class="msg" id="m-cfg"></div>
</section>

<section data-tab="System">
  <div class="grid" style="margin-bottom:12px">
    <div class="tile"><span class="mut">Firmware</span><b id="s-fw">–</b></div>
    <div class="tile"><span class="mut">Up</span><b id="s-up">–</b></div>
    <div class="tile"><span class="mut">ID</span><b id="s-id">–</b></div>
  </div>
  <div class="card">
    <h2>Update</h2>
    <div class="mut" id="s-gh">GitHub: not checked</div>
    <div class="row"><button onclick="cmd('github-check')">Check</button>
      <button class="p hide" id="ghInstall" onclick="if(confirm('Update Venus OS mods and the I/O extension first. Install now? The sensor restarts.'))cmd('github-install')">Install</button></div>
    <div class="row"><input type="file" id="file" accept=".bin"><button onclick="upload()">Upload</button></div>
    <div class="msg" id="m-sys"></div>
  </div>
  <div class="card">
    <div class="row" style="margin:0"><button onclick="cmd('reboot')">Restart</button><button onclick="cmd('led test')">Test LED</button>
      <button class="bad" onclick="if(confirm('Wipe Wi-Fi, Venus OS link and settings?\n\nWithout this page: plug in 5× in a row, unplugging within 5 s.'))cmd('factory-reset')">Factory reset</button></div>
  </div>
  <details class="card"><summary>Details</summary>
    <div class="item"><span class="nm mut">Sensor</span><span class="v" id="s-det">–</span></div>
    <div class="item"><span class="nm mut">Radar firmware</span><span class="v" id="s-rfw">–</span></div>
    <div class="item"><span class="nm mut">Address</span><span class="v" id="s-ip">–</span></div>
    <div class="item"><span class="nm mut">Venus OS</span><span class="v" id="s-pi">–</span></div>
    <div class="row"><button onclick="showLog()">Log</button></div><pre id="log" class="hide"></pre>
  </details>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
let S=null,C=null,tab='Status',pass=sessionStorage.getItem('pass')||'';
const TABS=['Status','Wi-Fi','Settings','System'];
$('tabs').innerHTML=TABS.map(t=>`<button data-t="${t}">${t}</button>`).join('');
$('tabs').onclick=e=>{const t=e.target.dataset.t;if(t)show(t)};
function show(t){tab=t;document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.dataset.tab===t));
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
  if(t==='Wi-Fi'){scan();loadCfg()}if(t==='Settings')loadCfg();}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function post(url,body){
  for(let i=0;i<2;i++){
    const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded','X-Pass':pass},body:new URLSearchParams(body)});
    if(r.status===403&&i===0){const p=prompt('Page password');if(p===null)return{ok:false,text:'Cancelled.'};pass=p;sessionStorage.setItem('pass',p);continue}
    return{ok:r.ok,text:await r.text()};
  }
  return{ok:false,text:'Wrong password.'};
}
function msg(id,r){const m=$(id);if(!m)return;m.textContent=r.text;m.className='msg '+(r.ok?'ok':'err')}
async function cmd(c){const r=await post('/api/cmd',{c});const id=c==='led test'?'m-sys':{arm:'m-arm',disarm:'m-arm',calibrate:'m-cal',frc:'m-air',led:'m-air'}[c.split(' ')[0]]||'m-sys';msg(id,r);poll()}
const rgb=l=>`rgb(${l.map(v=>Math.min(255,v*2.5|0)).join(',')})`;
const ledDot=l=>l.some(v=>v>0)?`<span class="led" style="background:${rgb(l)}"></span>on`:'off';
const pill=(dot,text)=>`<span class="pill">${dot!==null?`<span class="dot ${dot}"></span>`:''}${text}</span>`;
const cfgV=k=>C&&(C.fields.find(f=>f.k===k)||{}).v;
function pills(){const c=[],l=S.link,n=S.net;
  c.push(pill(l.connected?'bt':l.paired?'warn':'','Venus OS'));
  c.push(pill(n.up?'ok':n.ssid?'warn':'',n.up?esc(n.on_bk?n.bk:n.ssid)+(n.on_bk?' (hotspot)':''):'Wi-Fi'));
  if(n.ap)c.push(pill('ok','AP'));
  if(S.ota.newer)c.push(pill('warn','Update'));
  $('pills').innerHTML=c.join('');}
function air(){const a=S.air;$('st-air').classList.remove('hide');
  const lvl={good:'var(--ok)',warn:'var(--warn)',bad:'var(--bad)'}[a.level]||'var(--mut)';
  $('co2').textContent=a.ok?a.co2:'–';$('co2').style.color=lvl;
  $('temp').textContent=a.t!=null?a.t.toFixed(1)+' °C':'–';$('rh').textContent=a.rh!=null?a.rh+' %':'–';
  $('ledA').innerHTML=ledDot(S.led);$('ledToggle').textContent=S.led_on?'LED off':'LED on';
  const w=cfgV('co2_warn'),b=cfgV('co2_bad');if(w&&b)setScale(w,b);
  $('needle').style.left=Math.max(0,Math.min(100,((a.co2||400)-400)/16))+'%';}
function setScale(w,b){$('scale').style.setProperty('--w1',(w-400)/16+'%');$('scale').style.setProperty('--w2',(b-400)/16+'%');$('t-warn').textContent=w;$('t-bad').textContent=b}
// radar seen from above: the sensor at the bottom, its ±60° view as a fan, rings every metre
const CX=150,CY=162,R=150,A=60*Math.PI/180;
const pt=(r,a)=>[(CX+r*Math.sin(a)).toFixed(1),(CY-r*Math.cos(a)).toFixed(1)];
function sector(r0,r1){const[a,b]=pt(r1,-A),[c,d]=pt(r1,A),[e,f]=pt(r0,A),[g,h]=pt(r0,-A);
  return `M${g} ${h}L${a} ${b}A${r1} ${r1} 0 0 1 ${c} ${d}L${e} ${f}`+(r0>0?`A${r0} ${r0} 0 0 0 ${g} ${h}`:'')+'Z'}
function arc(r){const[a,b]=pt(r,-A),[c,d]=pt(r,A);return `M${a} ${b}A${r} ${r} 0 0 1 ${c} ${d}`}
function fan(r){const max=Math.max(150,r.range_cm||450),k=R/max,lo=cfgV('min_cm')||0,hi=Math.min(cfgV('max_cm')||600,max);
  let s=`<defs><radialGradient id="fg" cx="${CX}" cy="${CY}" r="${R}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#5b9be0" stop-opacity=".16"/><stop offset="1" stop-color="#5b9be0" stop-opacity=".02"/></radialGradient>`+
    `<filter id="gl" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="3"/></filter></defs>`;
  s+=`<path d="${sector(0,R)}" fill="url(#fg)"/>`;
  if(lo>0)s+=`<path d="${sector(0,lo*k)}" fill="#000" opacity=".45"/>`;
  if(hi<max)s+=`<path d="${sector(hi*k,R)}" fill="#000" opacity=".45"/>`;
  for(let m=100;m<max;m+=100){const[x,y]=pt(m*k,A);s+=`<path d="${arc(m*k)}" fill="none" stroke="#ffffff" stroke-opacity=".07" stroke-width=".6"/><text x="${+x+5}" y="${+y+3}" font-size="8" fill="var(--mut)" opacity=".7">${m/100} m</text>`}
  const[ex1,ey1]=pt(R,-A),[ex2,ey2]=pt(R,A);
  s+=`<path d="M${ex1} ${ey1}L${CX} ${CY}L${ex2} ${ey2}" fill="none" stroke="#ffffff" stroke-opacity=".1" stroke-width=".6"/>`;
  const tgt=(cm,col)=>{const rr=Math.min(cm,max)*k;return `<path d="${arc(rr)}" fill="none" stroke="${col}" stroke-width="6" opacity=".35" filter="url(#gl)"/><path d="${arc(rr)}" fill="none" stroke="${col}" stroke-width="1.8" stroke-linecap="round"/>`};
  if(r.ok&&r.still)s+=tgt(r.st_cm,'var(--still)');
  if(r.ok&&r.moving)s+=tgt(r.mv_cm,'var(--bt)');
  s+=`<circle cx="${CX}" cy="${CY-1}" r="3" fill="var(--fg)"/><circle cx="${CX}" cy="${CY-1}" r="3" fill="none" stroke="var(--fg)" opacity=".5"><animate attributeName="r" values="3;12" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values=".5;0" dur="2.4s" repeatCount="indefinite"/></circle>`;
  $('fan').innerHTML=s;}
const ALARM={disarmed:'Disarmed',exit_delay:'Leaving',armed:'Armed',intrusion:'Intrusion!'};
function pres(){const r=S.radar,a=S.alarm;$('st-pres').classList.remove('hide');
  const d=r.moving?r.mv_cm:r.still?r.st_cm:0;
  $('who').textContent=!r.ok?'No radar':r.present?'Someone · '+(d/100).toFixed(1)+' m':'Nobody';
  $('alarm').textContent=ALARM[a.state]+(a.state==='exit_delay'?' · '+a.exit_left_s+' s':'');
  $('alarm').style.color=a.state==='intrusion'||a.state==='armed'?'var(--bad)':a.state==='exit_delay'?'var(--warn)':'';
  const paired=S.link.paired;$('armBtn').textContent=a.armed?'Disarm':'Arm';$('armBtn').classList.toggle('hide',paired);
  fan(r);
  const ms=cfgV('move_sens')||[],ss=cfgV('still_sens')||[];
  $('bars').innerHTML=r.gm.map((m,i)=>`<div><b style="height:${m}%"></b><b class="s" style="height:${r.gs[i]}%"></b>${ms[i]!=null?`<u style="bottom:${ms[i]}%"></u><u class="s" style="bottom:${ss[i]}%"></u>`:''}</div>`).join('');
  $('gticks').innerHTML=r.gm.map((_,i)=>`<span>${(i*r.gate_cm/100).toFixed(i?2:0)}</span>`).join('');
  $('calBtn').disabled=r.calib_s>0;if(r.calib_s>0)$('m-cal').textContent=r.calib_s+' s left';}
async function phCmd(c){const r=await post('/api/cmd',{c});if(!r.ok)alert(r.text);poll()}
let phWant=false,phStep=0,phMode='',phTimer=null;
// a drawn iPhone with the three screens to tap: Settings, Bluetooth, the pairing question
function phPhone(step,nm,busy){const W=180,H=360,F='font-family="-apple-system,system-ui,sans-serif"';
  const row=(y,ic,t,hl,sub)=>`<rect x="14" y="${y}" width="152" height="30" rx="${hl?8:0}" fill="${hl?'#2c2c2e':'none'}"/>`+(ic?`<rect x="22" y="${y+7}" width="16" height="16" rx="4" fill="${ic}"/>`:'')+
    `<text x="${ic?46:24}" y="${y+19.5}" font-size="10.5" fill="#fff" ${F}>${t}</text>`+(sub?`<text x="158" y="${y+19.5}" font-size="9" fill="#8e8e93" text-anchor="end" ${F}>${sub}</text>`:`<path d="M154 ${y+11}l4 4-4 4" stroke="#5a5a5e" stroke-width="1.5" fill="none"/>`);
  const tap=(x,y)=>`<circle class="tap" cx="${x}" cy="${y}" r="6" fill="none" stroke="#fff" stroke-width="2"/><circle cx="${x}" cy="${y}" r="5" fill="#fff" opacity=".45"/>`;
  const sep=y=>`<line x1="46" x2="166" y1="${y}" y2="${y}" stroke="#38383a" stroke-width=".6"/>`;
  let sc='';
  if(busy){sc=`<g transform="translate(90 170)"><circle r="16" fill="none" stroke="#38383a" stroke-width="3"/><path d="M0-16a16 16 0 0 1 16 16" stroke="#5b9be0" stroke-width="3" fill="none" stroke-linecap="round"><animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="1s" repeatCount="indefinite"/></path></g><text x="90" y="215" font-size="10" fill="#8e8e93" text-anchor="middle" ${F}>sensor restarting …</text>`}
  else if(step===0){sc=`<text x="22" y="74" font-size="20" font-weight="700" fill="#fff" ${F}>Settings</text>`+
    `<rect x="14" y="88" width="152" height="94" rx="10" fill="#1c1c1e"/>`+row(90,'#ff9f0a','Airplane Mode',0,' ')+sep(120)+row(120,'#0a84ff','Wi-Fi',0,'Van')+sep(150)+row(151,'#0a84ff','Bluetooth',1,'On')+
    `<path d="M27 165l6-5-3-2.5v10l3-2.5-6-5" stroke="#fff" stroke-width="1.3" fill="none"/>`+
    `<rect x="14" y="192" width="152" height="62" rx="10" fill="#1c1c1e"/>`+row(194,'#ff453a','Notifications',0,'')+sep(224)+row(224,'#5e5ce6','Focus',0,'')+tap(132,166)}
  else{sc=`<text x="20" y="62" font-size="10" fill="#0a84ff" ${F}>‹ Settings</text><text x="22" y="86" font-size="20" font-weight="700" fill="#fff" ${F}>Bluetooth</text>`+
    `<rect x="14" y="98" width="152" height="30" rx="10" fill="#1c1c1e"/><text x="24" y="117" font-size="10.5" fill="#fff" ${F}>Bluetooth</text><rect x="132" y="105" width="28" height="16" rx="8" fill="#30d158"/><circle cx="152" cy="113" r="6.5" fill="#fff"/>`+
    `<text x="22" y="146" font-size="8" fill="#8e8e93" ${F}>MY DEVICES</text><rect x="14" y="151" width="152" height="30" rx="10" fill="#1c1c1e"/><text x="24" y="170" font-size="10.5" fill="#fff" ${F}>AirPods</text><text x="158" y="170" font-size="9" fill="#8e8e93" text-anchor="end" ${F}>Not Connected</text>`+
    `<text x="22" y="200" font-size="8" fill="#8e8e93" ${F}>OTHER DEVICES</text><rect x="14" y="205" width="152" height="30" rx="10" fill="${step===1?'#2c2c2e':'#1c1c1e'}"/><text x="24" y="224" font-size="10.5" fill="#fff" ${F}>${esc(nm)}</text>`;
    if(step===1)sc+=tap(146,220);
    else sc+=`<rect x="8" y="30" width="164" height="320" fill="#000" opacity=".55"/><rect x="26" y="138" width="128" height="106" rx="14" fill="#2c2c2e"/>`+
      `<text x="90" y="160" font-size="10" font-weight="600" fill="#fff" text-anchor="middle" ${F}>Bluetooth Pairing</text><text x="90" y="173" font-size="10" font-weight="600" fill="#fff" text-anchor="middle" ${F}>Request</text>`+
      `<text x="90" y="190" font-size="8.5" fill="#d1d1d6" text-anchor="middle" ${F}>“${esc(nm.slice(0,18))}” would</text><text x="90" y="201" font-size="8.5" fill="#d1d1d6" text-anchor="middle" ${F}>like to pair with your iPhone.</text>`+
      `<line x1="26" x2="154" y1="212" y2="212" stroke="#48484a" stroke-width=".6"/><line x1="90" x2="90" y1="212" y2="244" stroke="#48484a" stroke-width=".6"/>`+
      `<text x="58" y="232" font-size="10.5" fill="#0a84ff" text-anchor="middle" ${F}>Cancel</text><text x="122" y="232" font-size="10.5" font-weight="600" fill="#0a84ff" text-anchor="middle" ${F}>Pair</text>`+tap(142,236)}
  return `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><rect x="2" y="2" width="176" height="356" rx="30" fill="#0b0b0c" stroke="#3a3a3c" stroke-width="2"/>`+
    `<rect x="8" y="8" width="164" height="344" rx="25" fill="#000"/><rect x="64" y="16" width="52" height="15" rx="7.5" fill="#0b0b0c"/>`+
    `<text x="28" y="27" font-size="9" font-weight="600" fill="#fff" ${F}>9:41</text><rect x="146" y="20" width="16" height="8" rx="2" fill="none" stroke="#fff" stroke-width=".8"/><rect x="147.5" y="21.5" width="11" height="5" rx="1" fill="#fff"/>`+
    sc+`<rect x="62" y="340" width="56" height="4" rx="2" fill="#fff" opacity=".8"/></svg>`}
function phResult(ok){const c=ok?'var(--ok)':'var(--bad)';return `<svg viewBox="0 0 120 120" style="width:96px!important"><circle cx="60" cy="60" r="44" fill="none" stroke="${c}" stroke-width="4" opacity=".25"/><circle cx="60" cy="60" r="44" fill="none" stroke="${c}" stroke-width="4" stroke-dasharray="277" stroke-dashoffset="277" stroke-linecap="round" transform="rotate(-90 60 60)"><animate attributeName="stroke-dashoffset" to="0" dur=".6s" fill="freeze"/></circle>`+
  (ok?`<path d="M40 61l13 13 27-28" stroke="${c}" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`:`<path d="M44 44l32 32M76 44l-32 32" stroke="${c}" stroke-width="6" stroke-linecap="round"/>`)+`</svg>`}
const PHCAP=['Open Settings → Bluetooth','Tap the sensor under Other Devices','Tap Pair'];
function phDraw(){const nm=(S.phones&&S.phones.name)||'Micro sensor',busy=phMode==='wait';
  if(phMode==='done')return;
  $('phArt').innerHTML=phPhone(phStep,nm,busy);
  $('phCap').innerHTML=busy?'':`<span style="display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--acc);font-size:12px;margin-right:6px">${phStep+1}</span>`+PHCAP[phStep];
  $('phDots').innerHTML=busy?'':[0,1,2].map(i=>`<button class="phDot${i===phStep?' on':''}" onclick="phStep=${i};phDraw()" aria-label="Step ${i+1}"></button>`).join('')}
function phSet(mode,t,sub,btns){if(phMode!==mode){phMode=mode;phStep=0;$('phBtns').innerHTML=btns}
  $('phT').textContent=t;$('phS').textContent=sub;
  clearInterval(phTimer);phTimer=null;
  if(mode==='intro'||mode==='open')phTimer=setInterval(()=>{phStep=(phStep+1)%3;phDraw()},2600);
  phDraw()}
function phOpen(){phWant=false;phMode='';phSet('intro','Add your iPhone','Takes about a minute. The sensor only listens.','<button onclick="phClose()">Cancel</button><button class="p" onclick="phStart()">Start</button>');$('phDlg').showModal()}
function phClose(){phWant=false;clearInterval(phTimer);phMode='';$('phDlg').close()}
function phStart(){phWant=true;phSet('wait','Getting ready …','About 15 seconds','<button onclick="phCmd(\'phone-stop\');phClose()">Cancel</button>');phCmd('phone-pair')}
// set HTML only when it changed: rebuilding buttons every poll swallows taps on phones
function setH(id,h){const e=$(id);if(e._h!==h){e._h=h;e.innerHTML=h}}
let tsId=-1;
function phTest(i){tsId=i;$('phTst').showModal();phTestDraw()}
function phTestDraw(){if(tsId<0||!$('phTst').open)return;const p=S.phones,x=p&&p.list.find(y=>y.i===tsId);if(!x)return;
  const away=cfgV('ph_away')||120,thr=cfgV('ph_rssi')||-85,fresh=x.ago_s>=0&&x.ago_s<6,r=x.rssi==null?-120:x.rssi;
  const lv=!fresh?0:r>=-60?4:r>=-70?3:r>=-80?2:r>=thr?1:0;
  $('tsN').textContent=x.name;$('tsAway').textContent=away>=120?Math.round(away/60)+' min':away+' s';
  $('tsBars').innerHTML=[0,1,2,3].map(k=>`<rect x="${8+k*28}" y="${50-k*14}" width="20" height="${14+k*14}" rx="4" fill="${k<lv?'var(--ok)':'var(--line)'}"/>`).join('');
  $('tsV').textContent=fresh?'Hearing it':x.ago_s<0?'Not heard yet':'Not heard for '+(x.ago_s<120?x.ago_s+' s':Math.round(x.ago_s/60)+' min');
  $('tsV').style.color=fresh?'var(--ok)':'var(--warn)';
  $('tsS').textContent=(x.near?'Shows: Here':'Shows: Away')+(fresh?' · signal '+r+' dBm':!x.near?'':' · Away in '+Math.max(0,away-x.ago_s)+' s')}
function phRen(i,old){const n=prompt('Name',old);if(n&&n.trim())phCmd('phone-name '+i+' '+n.trim())}
function phAgo(s){return s<0?'not seen yet':s<90?'just now':s<3600?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago'}
function phWhen(e,p){if(!e[3])return Math.round((p.up-e[0])/60)+' min ago';const d=new Date(e[0]*1000),t=d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}),
  days=Math.floor(new Date().setHours(0,0,0,0)/864e5)-Math.floor(new Date(d).setHours(0,0,0,0)/864e5);return (days==0?'today':days==1?'yesterday':d.toLocaleDateString([],{day:'numeric',month:'short'}))+' '+t}
function phones(){const p=S.phones;$('ph').classList.toggle('hide',!p||!p.on);$('phSt').classList.toggle('hide',!p||!p.on||!p.list.length);if(!p||!p.on)return;
  $('phSt').classList.toggle('hide',!p.list.length);
  setH('phSt',p.list.map(x=>`<div style="display:flex;align-items:center;gap:8px;padding:4px 0"><b style="color:${x.near?'var(--ok)':'var(--mut)'}">●</b><span style="flex:1">${esc(x.name)}</span><span class="mut">${x.near?'Here':'Away · last seen '+phAgo(x.ago_s)}</span></div>`).join(''));
  phTestDraw();
  document.querySelectorAll('.phNm').forEach(e=>e.textContent=p.name);
  setH('phList',p.list.length?p.list.map(x=>`<div class="item"><span class="nm"><b style="color:${x.near?'var(--ok)':'var(--mut)'}">●</b> ${esc(x.name)}<br><span class="mut" style="font-size:13px">${x.near?'Here':'Away · last seen '+phAgo(x.ago_s)}</span></span><button class="lnk" onclick="phTest(${x.i})">Test</button><button class="lnk" onclick="phRen(${x.i},this.dataset.n)" data-n="${esc(x.name)}">Rename</button><button class="lnk" onclick="if(confirm('Remove this phone?'))phCmd('phone-forget ${x.i}')">Remove</button></div>`).join(''):'<div class="mut">Add your iPhone so the sensor knows when you\'re in the van. It then shows on the Status tab.</div>');
  const lg=p.log||[],nm=i=>(p.list.find(x=>x.i===i)||{}).name||'A removed phone';$('phHist').classList.toggle('hide',!lg.length);
  setH('phLog',lg.map(e=>`<div class="item" style="padding:7px 0"><span class="nm"><b style="color:${e[2]?'var(--ok)':'var(--mut)'}">●</b> ${esc(nm(e[1]))} ${e[2]?'arrived':'left'}</span><span class="mut">${phWhen(e,p)}</span></div>`).join(''));
  const d=$('phDlg'),m=p.msg||'',cancel='<button onclick="phCmd(\'phone-stop\');phClose()">Cancel</button>';
  if(p.pairing!==0||phWant){if(!d.open)d.showModal();phWant=true;
    if(p.pairing>0)phSet('open','Now on your iPhone',Math.floor(p.pairing/60)+':'+String(p.pairing%60).padStart(2,'0')+' left',cancel);
    else phSet('wait','Getting ready …','About 15 seconds',cancel)}
  if(m&&p.pairing===0&&(phWant||d.open||m.startsWith('ok:'))){if(!d.open)d.showModal();phWant=false;clearInterval(phTimer);const ok=m.startsWith('ok:');
    if(phMode!=='done'){phMode='done';$('phArt').innerHTML=phResult(ok);$('phDots').innerHTML='';$('phBtns').innerHTML='<button class="p" onclick="phCmd(\'phone-ack\');phClose()">OK</button>'}
    $('phT').textContent=ok?'iPhone added':'Not added';$('phS').textContent='';
    $('phCap').innerHTML=`<span class="mut" style="font-weight:400">${esc(m.replace(/^(ok|fail):/,''))}</span>`}}
function render(){if(!S)return;$('name').innerHTML=esc(S.name)+` <span class="mut" style="font-size:14px;vertical-align:middle">v${esc(S.fw)}</span>`;pills();phones();
  ['st-air','st-pres','st-unknown'].forEach(i=>$(i).classList.add('hide'));
  if(S.type==='air'&&S.air)air();else if(S.type==='presence'&&S.radar)pres();else{$('st-unknown').classList.remove('hide');$('detect').textContent=S.detect}
  const n=S.net,l=S.link;$('addHint').classList.toggle('hide',l.paired||!n.up);
  $('w-ssid').textContent=n.ssid||'–';$('w-rssi').textContent=n.up?n.rssi+' dBm':'–';
  $('w-ap').textContent=n.ap?'on':'off';$('w-apname').textContent=n.ap_name;
  $('known').innerHTML=n.known.length?n.known.map(k=>`<div class="item"><span class="nm">${esc(k)}</span>${n.up&&k===n.ssid?'<b style="color:var(--ok)">connected</b>':`<button data-s="${esc(k)}" onclick="joinSaved(this.dataset.s)">Connect</button>`}<button class="lnk" data-s="${esc(k)}" onclick="forget(this.dataset.s)">Forget</button></div>`).join(''):'<div class="mut">None yet</div>';
  $('s-fw').textContent=S.fw;$('s-id').textContent=S.id;$('s-up').textContent=Math.floor(S.up/3600)+' h '+Math.floor(S.up/60%60)+' m';
  $('s-det').textContent=S.detect;$('s-rfw').textContent=S.radar?S.radar.fw||'–':'–';
  $('s-ip').textContent=n.up?n.ip:'–';$('s-pi').textContent=l.pi||'–';
  const o=S.ota;$('s-gh').textContent='GitHub: '+(o.err?o.err.replace(/^GitHub: /,''):o.latest?o.latest+(o.newer?' (new)':' (up to date)'):'not checked')+(o.rolled_back?' · last update did not start':'')+(o.trial?' · new firmware on trial':'');$('ghInstall').classList.toggle('hide',!o.newer);
  if(o.state.startsWith('install')||o.state==='downloading')$('m-sys').textContent='Update: '+o.state;}
async function poll(){try{const r=await fetch('/api/status?t='+Math.round(Date.now()/1000));S=await r.json();if(!C)loadCfg(true);render();if(!H&&(S.type==='air'||S.type==='presence'))loadHist();else histLive()}catch(e){}}
// ---- history (GET /api/history: clock times when "now" is set, else seconds since the sensor started; t= gives it the phone's clock)
let H=null,HW=86400;
let hAt=0,hBusy=false;
async function loadHist(){if(hBusy)return;hBusy=true;hAt=Date.now();try{const h=await (await fetch('/api/history?t='+Math.round(Date.now()/1000))).json();h.off=Date.now()/1000-(h.now||h.up);H=h;drawHist()}catch(e){}hBusy=false}
// presence: the log every 5 s and the "now" durations at every status poll; air: a new point is due every 15 min
function histLive(){if(!H||tab!=='Status')return;if(S.type==='presence'){if(Date.now()-hAt>5000)loadHist();else drawHist()}else if(Date.now()-hAt>(H.air&&H.air.length>1?60000:10000))loadHist()}
document.querySelectorAll('.hwin').forEach(g=>g.onclick=e=>{const w=+e.target.dataset.w;if(!w)return;HW=w;
  document.querySelectorAll('.hwin button').forEach(b=>b.classList.toggle('on',+b.dataset.w===w));drawHist()});
addEventListener('resize',()=>drawHist());
const hm=t=>{const d=new Date(t*1000),p=n=>String(n).padStart(2,'0');return p(d.getHours())+':'+p(d.getMinutes())};
const dm=t=>new Date(t*1000).toLocaleDateString(undefined,{weekday:'short',day:'numeric',month:'short'});
const dur=s=>{s=Math.max(0,Math.round(s/60));return s<60?s+' min':Math.floor(s/60)+' h '+(s%60)+' min'};
function nice(lo,hi){const raw=(hi-lo)/3,m=Math.pow(10,Math.floor(Math.log10(raw))),st=[1,2,2.5,5,10].map(x=>x*m).find(x=>x>=raw);
  const out=[];for(let v=Math.ceil(lo/st)*st;v<=hi+1e-9;v+=st)out.push(+v.toFixed(6));return out}
// series: [{pts:[[t,v]],col,dec,unit,right,inc}]; lines: [{y,col}] on the first series' scale
function chart(el,lab,labText,t0,t1,series,lines){
  const W=el.clientWidth;if(!W)return;const HH=120,two=series.length>1,L=36,R=two?36:10,T=8,B=18;
  el.setAttribute('viewBox',`0 0 ${W} ${HH}`);
  const X=t=>L+(t-t0)/(t1-t0)*(W-L-R);let s='';
  for(const sr of series){let lo=Infinity,hi=-Infinity;for(const p of sr.pts){lo=Math.min(lo,p[1]);hi=Math.max(hi,p[1])}
    for(const v of sr.inc||[]){lo=Math.min(lo,v);hi=Math.max(hi,v)}if(!isFinite(lo)){lo=0;hi=1}
    const pad=(hi-lo)*.12||1;sr.lo=lo-pad;sr.hi=hi+pad;sr.Y=v=>T+(1-(v-sr.lo)/(sr.hi-sr.lo))*(HH-T-B)}
  series.forEach((sr,k)=>nice(sr.lo,sr.hi).forEach(v=>{if(!k)s+=`<line x1="${L}" x2="${W-R}" y1="${sr.Y(v)}" y2="${sr.Y(v)}" stroke="var(--line)"/>`;
    s+=`<text x="${sr.right?W-R+4:L-4}" y="${sr.Y(v)+3.5}" font-size="10" fill="${two?sr.col:'var(--mut)'}" text-anchor="${sr.right?'start':'end'}">${v}</text>`}));
  for(const ln of lines||[])if(ln.y>series[0].lo&&ln.y<series[0].hi)s+=`<line x1="${L}" x2="${W-R}" y1="${series[0].Y(ln.y)}" y2="${series[0].Y(ln.y)}" stroke="${ln.col}" stroke-dasharray="4 4"/>`;
  for(const sr of series){let d='',prev=null;for(const p of sr.pts){d+=(prev!==null&&p[0]-prev<=1800?'L':'M')+X(p[0]).toFixed(1)+' '+sr.Y(p[1]).toFixed(1);prev=p[0]}
    s+=`<path d="${d}" fill="none" stroke="${sr.col}" stroke-width="2" stroke-linejoin="round"/>`;
    sr.pts.forEach((p,i)=>{const a=sr.pts[i-1],b=sr.pts[i+1];if((!a||p[0]-a[0]>1800)&&(!b||b[0]-p[0]>1800))s+=`<circle cx="${X(p[0]).toFixed(1)}" cy="${sr.Y(p[1]).toFixed(1)}" r="3" fill="${sr.col}"/>`})}
  const long=t1-t0>86400*1.5;[t0,(t0+t1)/2,t1].forEach((t,i)=>s+=`<text x="${X(t)}" y="${HH-4}" font-size="10" fill="var(--mut)" text-anchor="${['start','middle','end'][i]}">${long?dm(t):hm(t)}</text>`);
  s+=`<line id="${el.id}-x" y1="${T}" y2="${HH-B}" stroke="var(--mut)" visibility="hidden"/>`;
  if(!series[0].pts.length)s+=`<text x="${W/2}" y="${HH/2}" font-size="12" fill="var(--mut)" text-anchor="middle">No points yet: the first comes with the first reading</text>`;
  el.innerHTML=s;
  el.onpointermove=e=>{const r=el.getBoundingClientRect(),t=t0+(e.clientX-r.left-L)/(W-L-R)*(t1-t0),pts=series[0].pts;if(!pts.length)return;
    let b=0;pts.forEach((p,i)=>{if(Math.abs(p[0]-t)<Math.abs(pts[b][0]-t))b=i});const x=$(el.id+'-x');x.setAttribute('x1',X(pts[b][0]));x.setAttribute('x2',X(pts[b][0]));x.setAttribute('visibility','visible');
    lab.innerHTML=`<b>${long?dm(pts[b][0])+' ':''}${hm(pts[b][0])}</b> · `+series.map(sr=>{const p=sr.pts.find(q=>q[0]===pts[b][0]);return `<span style="color:${sr.col}">${p?p[1].toFixed(sr.dec):'–'} ${sr.unit}</span>`}).join(' · ')};
  el.onpointerleave=()=>{$(el.id+'-x').setAttribute('visibility','hidden');lab.innerHTML=labText};}
function drawHist(){if(!H||!S)return;const now=Date.now()/1000,t0=now-HW,abs=t=>t+H.off;
  const since=H.now?'Kept for 48 h, also through a restart.':H.up<HW?'Since the sensor started '+dur(H.up)+' ago. Older points come back once the sensor has the time (internet, Venus OS or this phone).':'';
  document.querySelectorAll('.h-since').forEach(e=>e.textContent=since);
  if(S.type==='air'&&H.air){const p=H.air.map(q=>[abs(q[0]),q[1],q[2],q[3]]).filter(q=>q[0]>=t0);
    const w=cfgV('co2_warn')||800,b=cfgV('co2_bad')||1200;
    chart($('h-co2'),$('hl-co2'),'CO₂ ppm',t0,now,[{pts:p.map(q=>[q[0],q[1]]),col:'var(--bt)',dec:0,unit:'ppm',inc:[400,900]}],[{y:w,col:'var(--warn)'},{y:b,col:'var(--bad)'}]);
    chart($('h-th'),$('hl-th'),'<span style="color:var(--warn)">Temperature °C</span> · <span style="color:var(--teal)">Humidity %</span>',t0,now,
      [{pts:p.map(q=>[q[0],q[2]]),col:'var(--warn)',dec:1,unit:'°C'},{pts:p.map(q=>[q[0],q[3]]),col:'var(--teal)',dec:0,unit:'%',right:true}]);}
  if(S.type==='presence'&&H.events){const rows=[];let st=null;
    for(const [t,k] of H.events){const a=abs(t);if(k==='seen')st=a;else if(k==='empty'&&st!==null){rows.push({t:st,to:a});st=null}else if(k==='intrusion')rows.push({t:a,alarm:1})}
    if(st!==null)rows.push({t:st,to:null});
    const el=$('h-pres'),W=el.clientWidth;if(W){const X=t=>Math.max(0,(t-t0)/HW*W);let s=`<rect x="0" y="0" width="${W}" height="44" rx="6" fill="var(--soft)"/>`;
      for(const r of rows){if(r.alarm){if(r.t>=t0)s+=`<rect x="${X(r.t)-1}" y="0" width="3" height="44" fill="var(--bad)"/>`;continue}
        const e=r.to===null?now:r.to;if(e<t0)continue;s+=`<rect x="${X(r.t)}" y="8" width="${Math.max(2,X(e)-X(r.t))}" height="28" rx="2" fill="var(--bt)"/>`}
      el.setAttribute('viewBox',`0 0 ${W} 44`);el.innerHTML=s}
    const list=rows.filter(r=>(r.to===null?now:r.to||r.t)>=t0).sort((a,b)=>b.t-a.t);let html='',day='';
    for(const r of list){const d=dm(r.t);if(d!==day){day=d;html+=`<div class="hday">${d}</div>`}
      html+=r.alarm?`<div class="hev" style="color:var(--bad)">${hm(r.t)} &nbsp;intrusion alarm</div>`
        :`<div class="hev">${hm(r.t)} – ${r.to===null?'now':hm(r.to)} <span class="mut">&nbsp;someone there · ${dur((r.to===null?now:r.to)-r.t)}</span></div>`}
    $('h-log').innerHTML=html||'<div class="mut">Nobody seen in this time.</div>';}}

async function loadCfg(quiet){const r=await fetch('/api/config');C=await r.json();if(!quiet||tab==='Settings')renderCfg();render()}
function renderCfg(){const groups={};C.fields.forEach(f=>(groups[f.g]=groups[f.g]||[]).push(f));
  const order=['Radar','Alarm','LED','Sensor','Phones','General'];
  $('cfg').innerHTML=order.filter(g=>groups[g]).map(g=>`<div class="card"><h2>${g}</h2>${groups[g].map(field).join('')}</div>`).join('')+
    (groups.Advanced?`<details class="card"><summary>Advanced</summary>${groups.Advanced.map(field).join('')}</details>`:'');
  $('cfg-wifi').innerHTML=(groups['Wi-Fi']||[]).map(field).join('');}
function segPick(b){b.parentNode.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));b.parentNode.dataset.v=b.dataset.v}
function field(f){const id='c-'+f.k,u=f.u&&f.t!=='e'?` <span class="mut">${esc(f.u)}</span>`:'',h=f.h?`<small hidden>${esc(f.h)}</small>`:'',ib=f.h?`<button type="button" class="itip" aria-label="What is this?" onclick="const s=this.closest('.item').querySelector('small');s.hidden=!s.hidden">i</button>`:'';let inp;
  if(f.t==='b')inp=`<input type="checkbox" id="${id}" ${f.v?'checked':''}>`;
  else if(f.t==='e')inp=`<span class="seg${f.o.split('|').length>3?' wide':''}" id="${id}" data-v="${esc(f.v)}">${f.o.split('|').map(o=>{const[k,n]=o.split(':');return `<button type="button" data-v="${esc(k)}" class="${k===f.v?'on':''}" onclick="segPick(this)">${esc(n)}</button>`}).join('')}</span>`;
  else if(f.t==='g')inp=`<div class="gates">${f.v.map((v,i)=>`<input id="${id}-${i}" type="number" min="0" max="100" value="${v}" title="${(i*0.75).toFixed(2)} m">`).join('')}</div>`;
  else if(f.t==='p')inp=`<input id="${id}" type="password" placeholder="${f.set?'••••':'–'}">`;
  else if(f.t==='s')inp=`<input id="${id}" value="${esc(f.v)}">`;
  else inp=`<input id="${id}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.v}">`;
  return `<div class="item"><span class="nm">${esc(f.l)}${u}${ib}</span>${inp}${h}</div>`;}
async function save(group,out){const body={};C.fields.forEach(f=>{const id='c-'+f.k;
  if(group?f.g!==group:f.g==='Wi-Fi')return;
  if(f.t==='b')body[f.k]=$(id).checked?'1':'0';
  else if(f.t==='e')body[f.k]=$(id).dataset.v;
  else if(f.t==='g')body[f.k]=f.v.map((_,i)=>$(id+'-'+i).value).join(',');
  else if(f.t==='p'){if($(id).value!=='')body[f.k]=$(id).value}
  else body[f.k]=$(id).value});
  const r=await post('/api/config',body);msg(out||'m-cfg',r);if(r.ok){C=null;await loadCfg(true);renderCfg();poll()}}
// the sensor scans in the background: 202 until the list is there (up to ~15 s)
let scanning=false;
async function scan(){if(scanning)return;scanning=true;$('nets').innerHTML='<div class="mut">Scanning …</div>';try{await scanWait()}finally{scanning=false}}
async function scanWait(){let r=null;
  for(let i=0;i<25;i++){try{r=await fetch('/api/wifiscan')}catch(e){r=null}if(r&&r.status!==202)break;await new Promise(z=>setTimeout(z,i?1000:1500))}
  if(!r){$('nets').innerHTML='<div class="msg err">No answer from the sensor. Try Scan again.</div>';return}
  if(r.status===202){$('nets').innerHTML='<div class="msg err">The scan takes too long. Try Scan again.</div>';return}
  try{if(!r.ok){$('nets').innerHTML=`<div class="msg err">${esc(await r.text())}</div>`;return}const l=await r.json();
  const kn=(S.net&&S.net.known)||[],bars=r=>r>-60?'▂▄▆█':r>-70?'▂▄▆':r>-80?'▂▄':'▂';
  $('nets').innerHTML=l.length?l.sort((a,b)=>b.r-a.r).map(n=>`<div class="net" onclick="pickNet(this.dataset.s,${n.o?'true':'false'},${kn.includes(n.s)})" data-s="${esc(n.s)}"><span>${n.o?'':'🔒 '}${esc(n.s)}${kn.includes(n.s)?' <span class="mut">saved</span>':''}</span><span class="mut">${bars(n.r)}</span></div>`).join(''):'<div class="mut">No networks found (2.4 GHz only).</div>'}catch(e){$('nets').innerHTML='<div class="msg err">Scan failed: '+esc(e.message)+'</div>'}}
function pickNet(s,open,saved){if(saved){joinSaved(s);return}$('joinForm').classList.remove('hide');$('j-ssid').value=s;$('j-pass').value='';
  $('passRow').classList.toggle('hide',open);(s?(open?$('j-ssid'):$('j-pass')):$('j-ssid')).focus()}
async function join(){const s=$('j-ssid').value.trim();if(!s)return;const b={ssid:s};if(!$('passRow').classList.contains('hide'))b.pass=$('j-pass').value;joinSend(b)}
function joinSaved(s){joinSend({ssid:s})}   // no password: the sensor uses the saved one
async function joinSend(b){$('joinForm').classList.add('hide');const m=$('m-wifi');m.className='msg busy';m.textContent='Connecting to \''+b.ssid+'\' …';
  const r=await post('/api/wifi',b);if(!r.ok){msg('m-wifi',r);return}joinWatch(b.ssid,Date.now())}
// the join's result from /api/status (net.join): connected, wrong password, not in range ... for up to 45 s
async function joinWatch(s,t0){await new Promise(z=>setTimeout(z,2000));let j=null;
  try{S=await (await fetch('/api/status?t='+Math.round(Date.now()/1000))).json();render();j=S.net.join}catch(e){}
  if(j&&j.ssid===s&&j.st==='ok'){msg('m-wifi',{ok:true,text:j.msg+' The sensor shows up in Venus OS within a minute.'});scan();return}
  if(j&&j.ssid===s&&j.st==='failed'){msg('m-wifi',{ok:false,text:j.msg});$('joinForm').classList.remove('hide');$('j-ssid').value=s;$('j-pass').value='';$('j-pass').focus();return}
  if(Date.now()-t0>45000){msg('m-wifi',{ok:false,text:(j&&j.ssid===s?j.msg+' ':'')+'No connection after 45 s. Check the password and the signal.'});return}
  const m=$('m-wifi');m.textContent=j&&j.ssid===s&&j.msg?j.msg:'Connecting to \''+s+'\' …';m.className='msg busy';joinWatch(s,t0)}
async function forget(s){msg('m-wifi',await post('/api/wifi/forget',{ssid:s}));poll()}
async function upload(){const f=$('file').files[0];if(!f)return;$('m-sys').textContent='Uploading …';const fd=new FormData();fd.append('f',f);
  const r=await fetch('/update',{method:'POST',headers:{'X-Pass':pass},body:fd});msg('m-sys',{ok:r.ok,text:await r.text()})}
async function showLog(){$('log').classList.remove('hide');$('log').textContent=await (await fetch('/api/log')).text()}
show('Status');poll();setInterval(poll,1500);
</script></body></html>
)rawliteral";
