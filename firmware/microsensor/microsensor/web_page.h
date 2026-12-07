// Generated from firmware/web/page.html by firmware/tools/embed_page.py: edit the HTML, not this file.
#pragma once
#include <Arduino.h>

static const char PAGE[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Micro sensor</title>
<style>
/* same look as the I/O extension's page */
:root{--bg:#fff;--fg:#111;--mut:#666;--line:#ddd;--card:#f6f6f6;--acc:#111;--accfg:#fff;--bad:#c62828;--ok:#2e7d32;--warn:#d89a00;--bt:#1e6fe8;--still:#7a5cff;--zone:#0000000f}
@media(prefers-color-scheme:dark){:root{--bg:#000;--fg:#eee;--mut:#999;--line:#333;--card:#111;--acc:#eee;--accfg:#000;--bad:#ef5350;--ok:#66bb6a;--warn:#f0b400;--bt:#4d94ff;--still:#9b85ff;--zone:#ffffff12}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.4 -apple-system,system-ui,sans-serif}
main{max-width:620px;margin:0 auto;padding:12px 16px 40px}h1{font-size:20px;margin:0}h2{font-size:16px;margin:0 0 8px}
header{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0 10px}
#pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--line);border-radius:999px;padding:3px 9px;font-size:13px;white-space:nowrap}
.dot{width:9px;height:9px;border-radius:50%;background:var(--mut)}.dot.ok{background:var(--ok)}.dot.bad{background:var(--bad)}.dot.warn{background:var(--warn)}.dot.bt{background:var(--bt)}
nav{display:flex;gap:6px;overflow-x:auto;padding-bottom:8px;margin-bottom:8px;border-bottom:1px solid var(--line)}
nav button{flex:none;padding:6px 11px;border-radius:999px;font-size:14px}nav button.on{background:var(--acc);color:var(--accfg);border-color:var(--acc);font-weight:600}
section{display:none}section.on{display:block}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:12px}
.big{font-size:40px;font-weight:700;line-height:1.1}.mut{color:var(--mut);font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:8px 12px}.grid b{display:block;font-size:18px}
.tile{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 10px}
button,input,select{font:inherit;border-radius:8px;border:1px solid var(--line);padding:8px 12px;background:var(--bg);color:var(--fg)}
button{cursor:pointer}button.p{background:var(--acc);color:var(--accfg);border-color:var(--acc)}button.bad{color:var(--bad);border-color:var(--bad)}button:disabled{opacity:.4}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}.row input{flex:1;min-width:0}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;flex-wrap:wrap}
.seg button{border:0;border-radius:0;border-right:1px solid var(--line);padding:7px 11px}.seg button:last-child{border-right:0}
.seg button.on{background:var(--acc);color:var(--accfg);font-weight:600}
.seg.wide{display:flex;width:100%}.seg.wide button{flex:1;padding:7px 0;font-size:14px;white-space:nowrap}
.save{position:sticky;bottom:0;background:var(--bg);padding:8px 0;margin:0}
.item{display:flex;align-items:center;gap:8px;padding:9px 0;border-top:1px solid var(--line);flex-wrap:wrap}.item:first-child{border-top:0}
.item .nm{flex:1;min-width:120px}.item .v{text-align:right}.item input:not([type=checkbox]){width:130px}
.item small{flex-basis:100%;color:var(--mut);font-size:13px;margin-top:-4px}
input[type=checkbox]{width:22px;height:22px;accent-color:var(--acc)}
.gates{display:grid;grid-template-columns:repeat(9,1fr);gap:3px;flex-basis:100%}.gates input{padding:6px 0;text-align:center;width:100%}
.msg{font-size:14px;color:var(--mut);min-height:1em;margin-top:6px}.msg.err{color:var(--bad)}.msg.ok{color:var(--ok)}
.scale{position:relative;height:10px;border-radius:5px;margin:14px 0 4px;background:linear-gradient(90deg,var(--ok) 0 var(--w1),var(--warn) var(--w1) var(--w2),var(--bad) var(--w2))}
.scale i{position:absolute;top:-5px;width:4px;height:20px;border-radius:2px;background:var(--fg);box-shadow:0 0 0 2px var(--bg);transform:translateX(-2px)}
.ticks{display:flex;justify-content:space-between;color:var(--mut);font-size:12px}
.led{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:-1px;margin-right:5px}
#fan{display:block;width:100%;max-width:360px;margin:4px auto 0}
.bars{display:grid;grid-template-columns:repeat(9,1fr);gap:4px;align-items:end;height:90px;margin-top:8px}
.bars div{position:relative;height:100%;background:var(--bg);border-radius:3px}
.bars b{position:absolute;bottom:0;left:0;width:50%;background:var(--bt);border-radius:3px 3px 0 0}.bars b.s{left:50%;background:var(--still)}
.bars u{position:absolute;left:0;width:50%;height:2px;background:var(--fg)}.bars u.s{left:50%}
.bars+.ticks span{flex:1;text-align:center}
details summary{cursor:pointer;color:var(--mut);font-size:14px;padding:4px 0}
.net{display:flex;justify-content:space-between;padding:10px 0;border-top:1px solid var(--line);cursor:pointer}.net:first-child{border-top:0}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px;max-height:320px;overflow:auto}
.hide{display:none!important}
</style></head><body><main>
<header><h1 id="name">Micro sensor</h1><div id="pills"></div></header>
<nav id="tabs"></nav>

<section data-tab="Status">
  <div class="card hide" id="addHint" style="border-color:var(--bt)"><b>Add in Venus OS</b><div class="mut">Mods page → popup “New micro sensor” → Add</div></div>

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
  </div>

  <div id="st-pres" class="hide">
    <div class="card">
      <div class="row" style="margin:0;justify-content:space-between">
        <div><div class="big" id="who">–</div><div class="mut" id="alarm">–</div></div>
        <button class="p" id="armBtn" onclick="cmd(S.alarm.armed?'disarm':'arm')">Arm</button>
      </div>
      <svg id="fan" viewBox="0 0 300 170" role="img" aria-label="What the radar sees, from above"></svg>
      <div class="ticks" style="justify-content:center;gap:14px"><span><span class="led" style="background:var(--bt)"></span>moving</span><span><span class="led" style="background:var(--still)"></span>still</span><span><span class="led" style="background:var(--zone);border:1px solid var(--line)"></span>ignored</span></div>
      <div class="msg" id="m-arm"></div>
    </div>
    <div class="row"><button id="calBtn" onclick="if(confirm('Leave the van and close the door. 60 s.'))cmd('calibrate 60')">Calibrate empty van</button></div>
    <div class="msg" id="m-cal"></div>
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
    <h2>Join</h2>
    <div id="nets"><div class="mut">Scanning …</div></div>
    <div id="joinForm" class="hide">
      <div class="row"><input id="j-ssid" placeholder="Network"></div>
      <div class="row" id="passRow"><input id="j-pass" type="password" placeholder="Password"></div>
      <div class="row"><button class="p" onclick="join()">Join</button></div>
    </div>
    <div class="row"><button onclick="scan()">Scan</button><button onclick="pickNet('',false)">Other</button></div>
    <div class="msg" id="m-wifi"></div>
  </div>
  <div class="card" id="knownCard"><h2>Remembered</h2><div id="known"></div></div>
  <div class="card">
    <div class="mut" id="w-apname"></div>
    <div id="cfg-wifi"></div>
    <div class="row"><button class="p" onclick="save('Wi-Fi','m-ap')">Save</button></div>
    <div class="msg" id="m-ap"></div>
  </div>
</section>

<section data-tab="Settings">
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
      <button class="p hide" id="ghInstall" onclick="if(confirm('Install? The sensor restarts.'))cmd('github-install')">Install</button></div>
    <div class="row"><input type="file" id="file" accept=".bin"><button onclick="upload()">Upload</button></div>
    <div class="msg" id="m-sys"></div>
  </div>
  <div class="card">
    <div class="row" style="margin:0"><button onclick="cmd('reboot')">Restart</button>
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
async function cmd(c){const r=await post('/api/cmd',{c});const id={arm:'m-arm',disarm:'m-arm',calibrate:'m-cal',frc:'m-air',led:'m-air'}[c.split(' ')[0]]||'m-sys';msg(id,r);poll()}
const rgb=l=>`rgb(${l.map(v=>Math.min(255,v*2.5|0)).join(',')})`;
const ledDot=l=>l.some(v=>v>0)?`<span class="led" style="background:${rgb(l)}"></span>on`:'off';
const pill=(dot,text)=>`<span class="pill">${dot!==null?`<span class="dot ${dot}"></span>`:''}${text}</span>`;
const cfgV=k=>C&&(C.fields.find(f=>f.k===k)||{}).v;
function pills(){const c=[],l=S.link,n=S.net;
  c.push(pill(l.connected?'bt':l.paired?'warn':'','Venus OS'));
  c.push(pill(n.up?'ok':n.ssid?'warn':'',n.up?esc(n.ssid):'Wi-Fi'));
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
  let s=`<path d="${sector(0,R)}" fill="var(--bg)" stroke="var(--line)"/>`;
  if(lo>0)s+=`<path d="${sector(0,lo*k)}" fill="var(--zone)"/>`;
  if(hi<max)s+=`<path d="${sector(hi*k,R)}" fill="var(--zone)"/>`;
  for(let m=100;m<max;m+=100){const[x,y]=pt(m*k,A);s+=`<path d="${arc(m*k)}" fill="none" stroke="var(--line)" stroke-dasharray="3 4"/><text x="${+x+4}" y="${y}" font-size="10" fill="var(--mut)">${m/100} m</text>`}
  const tgt=(cm,col)=>`<path d="${arc(Math.min(cm,max)*k)}" fill="none" stroke="${col}" stroke-width="9" stroke-linecap="round" opacity=".85"/>`;
  if(r.ok&&r.still)s+=tgt(r.st_cm,'var(--still)');
  if(r.ok&&r.moving)s+=tgt(r.mv_cm,'var(--bt)');
  s+=`<rect x="${CX-9}" y="${CY-4}" width="18" height="8" rx="2" fill="var(--fg)"/>`;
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
function render(){if(!S)return;$('name').textContent=S.name;pills();
  ['st-air','st-pres','st-unknown'].forEach(i=>$(i).classList.add('hide'));
  if(S.type==='air'&&S.air)air();else if(S.type==='presence'&&S.radar)pres();else{$('st-unknown').classList.remove('hide');$('detect').textContent=S.detect}
  const n=S.net,l=S.link;$('addHint').classList.toggle('hide',l.paired||!n.up);
  $('w-ssid').textContent=n.ssid||'–';$('w-rssi').textContent=n.up?n.rssi+' dBm':'–';
  $('w-ap').textContent=n.ap?'on':'off';$('w-apname').textContent=n.ap_name;
  $('known').innerHTML=n.known.length?n.known.map(k=>`<div class="item"><span class="nm">${esc(k)}</span><button onclick="forget('${esc(k).replace(/'/g,"\\'")}')">Forget</button></div>`).join(''):'<div class="mut">–</div>';
  $('s-fw').textContent=S.fw;$('s-id').textContent=S.id;$('s-up').textContent=Math.floor(S.up/3600)+' h '+Math.floor(S.up/60%60)+' m';
  $('s-det').textContent=S.detect;$('s-rfw').textContent=S.radar?S.radar.fw||'–':'–';
  $('s-ip').textContent=n.up?n.ip:'–';$('s-pi').textContent=l.pi||'–';
  const o=S.ota;$('s-gh').textContent='GitHub: '+(o.err?o.err:o.latest?o.latest+(o.newer?' (new)':' (up to date)'):'not checked');$('ghInstall').classList.toggle('hide',!o.newer);
  if(o.state.startsWith('install')||o.state==='downloading')$('m-sys').textContent='Update: '+o.state;}
async function poll(){try{const r=await fetch('/api/status');S=await r.json();if(!C)loadCfg(true);render()}catch(e){}}
async function loadCfg(quiet){const r=await fetch('/api/config');C=await r.json();if(!quiet||tab==='Settings')renderCfg();render()}
function renderCfg(){const groups={};C.fields.forEach(f=>(groups[f.g]=groups[f.g]||[]).push(f));
  const order=['Radar','Alarm','LED','Sensor','General'];
  $('cfg').innerHTML=order.filter(g=>groups[g]).map(g=>`<div class="card"><h2>${g}</h2>${groups[g].map(field).join('')}</div>`).join('')+
    (groups.Advanced?`<details class="card"><summary>Advanced</summary>${groups.Advanced.map(field).join('')}</details>`:'');
  $('cfg-wifi').innerHTML=(groups['Wi-Fi']||[]).map(field).join('');}
function segPick(b){b.parentNode.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));b.parentNode.dataset.v=b.dataset.v}
function field(f){const id='c-'+f.k,u=f.u&&f.t!=='e'?` <span class="mut">${esc(f.u)}</span>`:'',h=f.h?`<small>${esc(f.h)}</small>`:'';let inp;
  if(f.t==='b')inp=`<input type="checkbox" id="${id}" ${f.v?'checked':''}>`;
  else if(f.t==='e')inp=`<span class="seg${f.o.split('|').length>3?' wide':''}" id="${id}" data-v="${esc(f.v)}">${f.o.split('|').map(o=>{const[k,n]=o.split(':');return `<button type="button" data-v="${esc(k)}" class="${k===f.v?'on':''}" onclick="segPick(this)">${esc(n)}</button>`}).join('')}</span>`;
  else if(f.t==='g')inp=`<div class="gates">${f.v.map((v,i)=>`<input id="${id}-${i}" type="number" min="0" max="100" value="${v}" title="${(i*0.75).toFixed(2)} m">`).join('')}</div>`;
  else if(f.t==='p')inp=`<input id="${id}" type="password" placeholder="${f.set?'••••':'–'}">`;
  else if(f.t==='s')inp=`<input id="${id}" value="${esc(f.v)}">`;
  else inp=`<input id="${id}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.v}">`;
  return `<div class="item"><span class="nm">${esc(f.l)}${u}</span>${inp}${h}</div>`;}
async function save(group,out){const body={};C.fields.forEach(f=>{const id='c-'+f.k;
  if(group?f.g!==group:f.g==='Wi-Fi')return;
  if(f.t==='b')body[f.k]=$(id).checked?'1':'0';
  else if(f.t==='e')body[f.k]=$(id).dataset.v;
  else if(f.t==='g')body[f.k]=f.v.map((_,i)=>$(id+'-'+i).value).join(',');
  else if(f.t==='p'){if($(id).value!=='')body[f.k]=$(id).value}
  else body[f.k]=$(id).value});
  const r=await post('/api/config',body);msg(out||'m-cfg',r);if(r.ok){C=null;await loadCfg(true);renderCfg();poll()}}
async function scan(){$('nets').innerHTML='<div class="mut">Scanning …</div>';try{const l=await (await fetch('/api/wifiscan')).json();
  $('nets').innerHTML=l.length?l.map(n=>`<div class="net" onclick="pickNet(this.dataset.s,${n.o?'true':'false'})" data-s="${esc(n.s)}"><span>${n.o?'':'🔒 '}${esc(n.s)}</span><span class="mut">${n.r} dBm</span></div>`).join(''):'<div class="mut">None found</div>'}catch(e){$('nets').innerHTML='<div class="msg err">Scan failed</div>'}}
function pickNet(s,open){$('joinForm').classList.remove('hide');$('j-ssid').value=s;$('j-pass').value='';
  $('passRow').classList.toggle('hide',open);(s?(open?$('j-ssid'):$('j-pass')):$('j-ssid')).focus()}
async function join(){const s=$('j-ssid').value.trim();if(!s)return;const b={ssid:s};if($('j-pass').value)b.pass=$('j-pass').value;msg('m-wifi',await post('/api/wifi',b))}
async function forget(s){msg('m-wifi',await post('/api/wifi/forget',{ssid:s}));poll()}
async function upload(){const f=$('file').files[0];if(!f)return;$('m-sys').textContent='Uploading …';const fd=new FormData();fd.append('f',f);
  const r=await fetch('/update',{method:'POST',headers:{'X-Pass':pass},body:fd});msg('m-sys',{ok:r.ok,text:await r.text()})}
async function showLog(){$('log').classList.remove('hide');$('log').textContent=await (await fetch('/api/log')).text()}
show('Status');poll();setInterval(poll,1500);
</script></body></html>
)rawliteral";
