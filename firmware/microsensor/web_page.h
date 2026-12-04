// Generated from firmware/web/page.html by firmware/tools/embed_page.py: edit the HTML, not this file.
#pragma once
#include <Arduino.h>

static const char PAGE[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Micro sensor</title>
<style>
:root{--bg:#000;--card:#050505;--ink:#fff;--muted:#a0a0a0;--faint:#6e6e6e;--line:#2b2b2b;--ok:#30d158;--warn:#ff9f0a;--bad:#ff3b30;--blue:#3b82d6}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 "D-DIN","DIN Alternate","Bahnschrift","Helvetica Neue",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
header{padding:18px 16px 10px;border-bottom:1px solid var(--line)}
.lbl{font-size:11px;letter-spacing:.17em;text-transform:uppercase;color:var(--muted)}
h1{margin:2px 0 8px;font-size:24px;font-weight:600;letter-spacing:.01em}
.chips{display:flex;gap:6px;flex-wrap:wrap}
/* the same status pills, tabs and choice buttons as the I/O extension's page */
.pill{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--line);border-radius:999px;padding:3px 9px;font-size:13px;white-space:nowrap}
.pdot{width:9px;height:9px;border-radius:50%;background:var(--faint)}.pdot.ok{background:var(--ok)}.pdot.bad{background:var(--bad)}.pdot.warn{background:var(--warn)}.pdot.bt{background:#4d94ff}
nav{display:flex;gap:6px;overflow-x:auto;padding:8px 14px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:2}
nav button{flex:none;background:none;border:1px solid var(--line);border-radius:999px;color:var(--ink);padding:6px 11px;font:inherit;font-size:14px}
nav button.on{background:var(--ink);color:#000;border-color:var(--ink);font-weight:600}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{background:none;color:var(--ink);border:0;border-right:1px solid var(--line);padding:7px 11px;font:inherit}.seg button:last-child{border-right:0}
.seg button.on{background:var(--ink);color:#000;font-weight:600}
main{padding:14px 14px 60px;max-width:560px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:14px;margin-bottom:12px}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:7px 0;border-top:1px solid #151515}
.row:first-of-type{border-top:0}
.row .v{color:var(--ink);text-align:right}.row .k{color:var(--muted)}
.big{font-size:64px;font-weight:600;line-height:1;letter-spacing:-.01em}
.unit{font-size:16px;color:var(--muted);margin-left:6px}
.btn{background:none;color:var(--ink);border:1px solid #444;border-radius:4px;padding:10px 14px;font:inherit;font-size:12px;letter-spacing:.12em;text-transform:uppercase;cursor:pointer}
.btn.primary{background:var(--ink);color:#000;border-color:var(--ink)}
.btn.danger{color:var(--bad);border-color:#6b1d19}
.btn:disabled{opacity:.4}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
input,select{width:100%;background:#0b0b0b;color:var(--ink);border:1px solid var(--line);border-radius:4px;padding:9px 10px;font:inherit}
input[type=checkbox]{width:auto;transform:scale(1.3)}
.f{padding:10px 0;border-top:1px solid #151515}.f:first-child{border-top:0}
.f label{display:flex;justify-content:space-between;gap:10px;align-items:center}
.f small{display:block;color:var(--faint);margin-top:4px;font-size:12px}
.f .in{max-width:150px}
.gates{display:grid;grid-template-columns:repeat(9,1fr);gap:4px}
.gates input{padding:6px 2px;text-align:center}
.msg{margin-top:10px;font-size:13px;color:var(--muted);min-height:1em}
.msg.err{color:var(--bad)}.msg.ok{color:var(--ok)}
.scale{position:relative;height:10px;border-radius:5px;margin:16px 0 6px;background:linear-gradient(90deg,var(--ok) 0 var(--w1),var(--warn) var(--w1) var(--w2),var(--bad) var(--w2))}
.scale i{position:absolute;top:-5px;width:4px;height:20px;border-radius:2px;background:#fff;box-shadow:0 0 0 2px #000;transform:translateX(-2px)}
.ticks{display:flex;justify-content:space-between;color:var(--faint);font-size:11px}
.dot{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:-1px;margin-right:6px;box-shadow:0 0 10px currentColor}
.bars{display:grid;grid-template-columns:repeat(9,1fr);gap:5px;align-items:end;height:110px;margin-top:10px}
.bar{position:relative;height:100%;background:#0d0d0d;border-radius:2px}
.bar b{position:absolute;bottom:0;left:0;width:50%;background:#3b82d6;border-radius:2px 2px 0 0}
.bar b.s{left:50%;background:#7a5cff}
.bar u{position:absolute;left:0;width:50%;height:2px;background:#fff}
.bar u.s{left:50%}
.bars+.ticks span{flex:1;text-align:center}
.legend{display:flex;gap:14px;font-size:11px;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.state{font-size:30px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}
.net{display:flex;justify-content:space-between;padding:10px 0;border-top:1px solid #151515;cursor:pointer}
.net:first-child{border-top:0}
pre{white-space:pre-wrap;font:11px/1.4 ui-monospace,Menlo,monospace;color:var(--muted);max-height:300px;overflow:auto}
.hide{display:none!important}
</style></head><body>
<header>
  <div class="lbl" id="kind">Micro sensor</div>
  <h1 id="name">…</h1>
  <div class="chips" id="chips"></div>
</header>
<nav id="tabs"></nav>
<main>
  <section data-tab="Status">
    <div id="st-air" class="hide">
      <div class="card">
        <div class="lbl">CO₂</div>
        <div><span class="big" id="co2">–</span><span class="unit">ppm</span></div>
        <div class="scale" id="scale"><i id="needle"></i></div>
        <div class="ticks"><span>400</span><span id="t-warn">800</span><span id="t-bad">1200</span><span>2000</span></div>
        <div class="msg" id="co2txt"></div>
      </div>
      <div class="card">
        <div class="row"><span class="k">Temperature</span><span class="v" id="temp">–</span></div>
        <div class="row"><span class="k">Humidity</span><span class="v" id="rh">–</span></div>
        <div class="row"><span class="k">LED</span><span class="v" id="ledA"></span></div>
      </div>
      <div class="card">
        <div class="lbl">Calibrate</div>
        <p class="msg">Take the sensor outside (or open everything) for 3 minutes, then press the button. Outside air is about 420 ppm.</p>
        <div class="btns"><button class="btn" onclick="cmd('frc 420')">Set to outside air (420 ppm)</button>
        <button class="btn" id="ledToggle" onclick="cmd(S.led_on?'led off':'led on')">LED off</button></div>
        <div class="msg" id="m-air"></div>
      </div>
    </div>
    <div id="st-pres" class="hide">
      <div class="card">
        <div class="lbl">Alarm</div>
        <div class="state" id="alarm">–</div>
        <div class="msg" id="alarmtxt"></div>
        <div class="btns"><button class="btn primary" id="armBtn" onclick="cmd(S.alarm.armed?'disarm':'arm')">Arm</button></div>
        <div class="msg" id="m-arm"></div>
      </div>
      <div class="card">
        <div class="lbl">Radar now</div>
        <div class="row"><span class="k">Target</span><span class="v" id="target">–</span></div>
        <div class="row"><span class="k">Moving</span><span class="v" id="mv">–</span></div>
        <div class="row"><span class="k">Still</span><span class="v" id="stl">–</span></div>
        <div class="row"><span class="k">LED</span><span class="v" id="ledP"></span></div>
        <div class="bars" id="bars"></div>
        <div class="ticks" id="gticks"></div>
        <div class="legend"><span><i style="background:#3b82d6"></i>moving energy</span><span><i style="background:#7a5cff"></i>still energy</span><span><i style="background:#fff;height:2px;vertical-align:3px"></i>threshold</span></div>
      </div>
      <div class="card">
        <div class="lbl">Calibrate empty van</div>
        <p class="msg">Measures the van empty for 60 s and sets every threshold just above what it sees (fridge, fans, curtains). Leave the van and close the door.</p>
        <div class="btns"><button class="btn" id="calBtn" onclick="cmd('calibrate 60')">Start (60 s)</button></div>
        <div class="msg" id="m-cal"></div>
      </div>
    </div>
    <div id="st-unknown" class="hide card">
      <div class="lbl">No sensor found</div>
      <p class="msg err" id="detect"></p>
      <p class="msg">Check the solder joints, then restart. The radar needs 5 V; the SCD40 3.3 V.</p>
      <div class="btns"><button class="btn" onclick="cmd('reboot')">Restart</button></div>
    </div>
  </section>

  <section data-tab="Wi-Fi" class="hide">
    <div class="card">
      <div class="row"><span class="k">Network</span><span class="v" id="w-ssid">–</span></div>
      <div class="row"><span class="k">Address</span><span class="v" id="w-ip">–</span></div>
      <div class="row"><span class="k">Signal</span><span class="v" id="w-rssi">–</span></div>
      <div class="row"><span class="k">Own Wi-Fi</span><span class="v" id="w-ap">–</span></div>
    </div>
    <div class="card">
      <div class="lbl">Own Wi-Fi</div>
      <p class="msg" style="margin-top:4px">The sensor's own network <b id="w-apname"></b> with this page at 192.168.4.1. Automatic: it comes on by itself when the sensor can't reach its network or Venus OS.</p>
      <div id="cfg-wifi"></div>
      <div class="btns"><button class="btn primary" onclick="save('Wi-Fi','m-ap')">Save</button></div>
      <div class="msg" id="m-ap"></div>
    </div>
    <div class="card">
      <div class="lbl">Join a network</div>
      <p class="msg">Tap the van's Wi-Fi: the same network as Venus OS.</p>
      <div id="nets"><div class="msg">Scanning …</div></div>
      <div id="joinForm" class="hide">
        <div class="f"><label>Network<input class="in" id="j-ssid" style="max-width:220px"></label></div>
        <div class="f" id="passRow"><label>Password<input class="in" id="j-pass" type="password" style="max-width:220px"></label></div>
      </div>
      <div class="btns"><button class="btn primary hide" id="joinBtn" onclick="join()">Join</button><button class="btn" onclick="scan()">Scan again</button><button class="btn" onclick="pickNet('',false)">Other network</button></div>
      <div class="msg" id="m-wifi"></div>
    </div>
    <div class="card" id="knownCard">
      <div class="lbl">Remembered</div>
      <div id="known"></div>
    </div>
  </section>

  <section data-tab="Venus OS" class="hide">
    <div class="card">
      <div class="lbl">Venus OS</div>
      <div class="state" id="vm-state" style="font-size:22px">–</div>
      <div class="row"><span class="k">Venus OS address</span><span class="v" id="vm-pi">–</span></div>
      <div class="row"><span class="k">Last contact</span><span class="v" id="vm-ago">–</span></div>
      <div class="row"><span class="k">Sensor ID</span><span class="v" id="vm-id">–</span></div>
      <div class="msg" id="vm-help"></div>
    </div>
  </section>

  <section data-tab="Settings" class="hide">
    <div id="cfg"></div>
    <div class="btns" style="position:sticky;bottom:10px"><button class="btn primary" onclick="save()">Save</button></div>
    <div class="msg" id="m-cfg"></div>
  </section>

  <section data-tab="System" class="hide">
    <div class="card">
      <div class="row"><span class="k">Firmware</span><span class="v" id="s-fw">–</span></div>
      <div class="row"><span class="k">Sensor</span><span class="v" id="s-det">–</span></div>
      <div class="row"><span class="k">Up</span><span class="v" id="s-up">–</span></div>
      <div class="row"><span class="k">Radar firmware</span><span class="v" id="s-rfw">–</span></div>
    </div>
    <div class="card">
      <div class="lbl">Update</div>
      <div class="row"><span class="k">On GitHub</span><span class="v" id="s-gh">not checked</span></div>
      <div class="btns"><button class="btn" onclick="cmd('github-check')">Check GitHub</button>
        <button class="btn primary hide" id="ghInstall" onclick="if(confirm('Install the new firmware? The sensor restarts.'))cmd('github-install')">Install</button></div>
      <p class="msg">Venus OS also updates all sensors (mods page, Update tab). Or upload <b>microsensor.bin</b>:</p>
      <input type="file" id="file" accept=".bin">
      <div class="btns"><button class="btn" onclick="upload()">Upload</button></div>
      <div class="msg" id="m-sys"></div>
    </div>
    <div class="card">
      <div class="lbl">Restart and reset</div>
      <p class="msg">Factory reset wipes Wi-Fi, the Venus OS pairing and all settings. Without the page: power the sensor on 5 times in a row, unplugging within 5 s each time (it blinks yellow 2, 3, 4 times, then white).</p>
      <div class="btns"><button class="btn" onclick="cmd('reboot')">Restart</button>
      <button class="btn danger" onclick="if(confirm('Factory reset: wipe everything?'))cmd('factory-reset')">Factory reset</button></div>
    </div>
    <div class="card"><div class="lbl">Log</div><div class="btns"><button class="btn" onclick="showLog()">Show</button></div><pre id="log"></pre></div>
  </section>
</main>
<script>
const $=id=>document.getElementById(id);
let S=null,C=null,tab='Status',pass=sessionStorage.getItem('pass')||'';
const TABS=['Status','Wi-Fi','Venus OS','Settings','System'];
$('tabs').innerHTML=TABS.map(t=>`<button data-t="${t}">${t}</button>`).join('');
$('tabs').onclick=e=>{const t=e.target.dataset.t;if(t)show(t)};
function show(t){tab=t;document.querySelectorAll('section').forEach(s=>s.classList.toggle('hide',s.dataset.tab!==t));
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
const ago=s=>s<0?'never':s<60?s+' s ago':s<3600?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago';
const rgb=l=>`rgb(${l.map(v=>Math.min(255,v*2.5|0)).join(',')})`;
function ledDot(l){const on=l.some(v=>v>0);return on?`<span class="dot" style="color:${rgb(l)};background:${rgb(l)}"></span>`:'<span class="dot" style="color:#222;background:#222;box-shadow:none"></span>off'}
const pill=(dot,text)=>`<span class="pill">${dot!==null?`<span class="pdot ${dot}"></span>`:''}${text}</span>`;
function chips(){const c=[],l=S.link,n=S.net;
  c.push(pill(l.connected?'bt':l.paired?'warn':'',l.paired&&!l.connected?'Venus OS: no contact':'Venus OS'));
  c.push(pill(n.up||n.ap?'ok':n.ssid?'warn':'',n.up?esc(n.ssid):n.ap?'own Wi-Fi':n.ssid?'Wi-Fi: connecting':'Wi-Fi not set up'));
  if(n.up&&n.ap)c.push(pill('ok','own Wi-Fi'));
  c.push(pill(S.type==='air'||S.type==='presence'?null:'bad',S.type==='presence'?'Presence · LD2410C':S.type==='air'?'Air quality · SCD40':'No sensor'));
  c.push(pill(S.ota.newer?'warn':null,esc(S.fw)+(S.ota.newer?' · update':'')));
  $('chips').innerHTML=c.join(' ');}
function air(){const a=S.air;$('st-air').classList.remove('hide');
  const lvl={good:'var(--ok)',warn:'var(--warn)',bad:'var(--bad)'}[a.level]||'var(--faint)';
  $('co2').textContent=a.co2??'–';$('co2').style.color=lvl;
  $('co2txt').textContent=!a.ok?'Waiting for the sensor …'+(a.err?' ('+a.err+')':''):a.level==='good'?'Fresh air.':a.level==='warn'?'Getting stuffy: air the van soon.':'CO₂ high: open a window.';
  $('temp').textContent=a.t!=null?a.t.toFixed(1)+' °C':'–';$('rh').textContent=a.rh!=null?a.rh+' %':'–';
  $('ledA').innerHTML=ledDot(S.led);$('ledToggle').textContent=S.led_on?'LED off':'LED on';
  if(C){const w=C.fields.find(f=>f.k==='co2_warn'),b=C.fields.find(f=>f.k==='co2_bad');if(w&&b)setScale(w.v,b.v)}
  const pos=Math.max(0,Math.min(100,((a.co2||400)-400)/16));$('needle').style.left=pos+'%';}
function setScale(w,b){$('scale').style.setProperty('--w1',(w-400)/16+'%');$('scale').style.setProperty('--w2',(b-400)/16+'%');$('t-warn').textContent=w;$('t-bad').textContent=b}
const ALARM={disarmed:['Disarmed','var(--muted)'],exit_delay:['Leaving …','var(--warn)'],armed:['Armed','var(--bad)'],intrusion:['Intrusion!','var(--bad)']};
function pres(){const r=S.radar,a=S.alarm;$('st-pres').classList.remove('hide');
  const [t,col]=ALARM[a.state];$('alarm').textContent=t;$('alarm').style.color=col;
  $('alarmtxt').textContent=a.state==='exit_delay'?`Armed in ${a.exit_left_s} s: leave the van now.`:a.state==='intrusion'?'Someone was detected while armed. Venus OS raised the alarm.':a.armed?(S.link.connected?'LED: red flash, then blue (Venus OS connected).':'LED: red flash (no contact with Venus OS!).'):'LED off.';
  const paired=S.link.paired;$('armBtn').textContent=a.armed?'Disarm':'Arm';$('armBtn').disabled=paired;
  if(paired)$('m-arm').textContent='Armed and disarmed from Venus OS (Alarm card, dashboard, Telegram).';
  $('target').textContent=!r.ok?'radar not answering':r.target?(['','moving','still','moving + still'][r.target]+(r.present?'':' (ignored)')):'nobody';
  $('mv').textContent=r.moving?`${r.mv_cm} cm · energy ${r.mv_e}`:'–';$('stl').textContent=r.still?`${r.st_cm} cm · energy ${r.st_e}`:'–';
  $('ledP').innerHTML=ledDot(S.led);
  const ms=(C&&C.fields.find(f=>f.k==='move_sens')||{}).v||[],ss=(C&&C.fields.find(f=>f.k==='still_sens')||{}).v||[];
  $('bars').innerHTML=r.gm.map((m,i)=>`<div class="bar"><b style="height:${m}%"></b><b class="s" style="height:${r.gs[i]}%"></b>${ms[i]!=null?`<u style="bottom:${ms[i]}%"></u><u class="s" style="bottom:${ss[i]}%"></u>`:''}</div>`).join('');
  $('gticks').innerHTML=r.gm.map((_,i)=>`<span>${(i*r.gate_cm/100).toFixed(i&&r.gate_cm<75?1:i?2:0)}</span>`).join('');
  $('calBtn').disabled=r.calib_s>0;$('m-cal').textContent=r.calib_s>0?`Calibrating: ${r.calib_s} s left. Keep the van empty.`:$('m-cal').textContent;}
function render(){if(!S)return;$('name').textContent=S.name;$('kind').textContent='Micro sensor · '+S.id;chips();
  ['st-air','st-pres','st-unknown'].forEach(i=>$(i).classList.add('hide'));
  if(S.type==='air'&&S.air)air();else if(S.type==='presence'&&S.radar)pres();else{$('st-unknown').classList.remove('hide');$('detect').textContent=S.detect}
  const n=S.net;$('w-ssid').textContent=n.ssid||'not set up';$('w-ip').textContent=n.up?n.ip+' · '+n.host:'–';$('w-rssi').textContent=n.up?n.rssi+' dBm':'–';
  $('w-ap').textContent=(n.ap?'on: '+n.ap_name+(n.ap_open?' (open)':''):'off')+(n.ap_why?' · '+n.ap_why:'');$('w-apname').textContent=n.ap_name;
  $('known').innerHTML=n.known.length?n.known.map(k=>`<div class="row"><span>${esc(k)}</span><button class="btn" onclick="forget('${esc(k).replace(/'/g,"\\'")}')">Forget</button></div>`).join(''):'<div class="msg">None yet.</div>';
  const l=S.link;$('vm-state').textContent=l.connected?'Connected':l.paired?'Added, no contact':'Not added yet';
  $('vm-state').style.color=l.connected?'#7fb0ff':l.paired?'var(--warn)':'var(--muted)';
  $('vm-pi').textContent=l.pi?l.pi+':'+l.port:'–';$('vm-ago').textContent=ago(l.ago_s);$('vm-id').textContent=S.id;
  $('vm-help').innerHTML=l.paired?(l.connected?'Values go to Venus OS. Remove the sensor on the mods page to release it.':'Is the Pi on? Is the sensor on the same Wi-Fi as Venus OS?'+(l.push_err?' Last push: '+esc(l.push_err):'')):
    n.up?'Open the Venus OS mods page on your phone: a popup <b>“New micro sensor found”</b> appears within a minute. Check the ID <b>'+S.id+'</b> and press <b>Add</b>.':'First join the van Wi-Fi (Wi-Fi tab). Then Venus OS finds the sensor by itself.';
  $('s-fw').textContent=S.fw;$('s-det').textContent=S.detect;$('s-up').textContent=Math.floor(S.up/3600)+' h '+Math.floor(S.up/60%60)+' min';
  $('s-rfw').textContent=S.radar?S.radar.fw||'–':'–';
  const o=S.ota;$('s-gh').textContent=o.err?o.err:o.latest?(o.newer?o.latest+' (newer)':o.latest+' (up to date)'):'not checked';$('ghInstall').classList.toggle('hide',!o.newer);
  if(o.state.startsWith('install')||o.state==='downloading')$('m-sys').textContent='Update: '+o.state;}
async function poll(){try{const r=await fetch('/api/status');S=await r.json();if(!C)loadCfg(true);render()}catch(e){}}
async function loadCfg(quiet){const r=await fetch('/api/config');C=await r.json();if(!quiet||tab==='Settings')renderCfg();render()}
function renderCfg(){const groups={};C.fields.forEach(f=>(groups[f.g]=groups[f.g]||[]).push(f));
  const order=['LED','Sensor','Radar','Alarm','General'];
  $('cfg').innerHTML=order.filter(g=>groups[g]).map(g=>`<div class="card"><div class="lbl">${g}</div>${groups[g].map(field).join('')}</div>`).join('');
  $('cfg-wifi').innerHTML=(groups['Wi-Fi']||[]).map(field).join('');}
function segPick(b){b.parentNode.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));b.parentNode.dataset.v=b.dataset.v}
function field(f){const id='c-'+f.k,u=f.u?` <span style="color:var(--faint)">${esc(f.u)}</span>`:'';let inp;
  if(f.t==='b')inp=`<input type="checkbox" id="${id}" ${f.v?'checked':''}>`;
  else if(f.t==='e')return `<div class="f"><div style="margin-bottom:6px">${esc(f.l)}</div><span class="seg" id="${id}" data-v="${esc(f.v)}">${f.o.split('|').map(o=>{const[k,n]=o.split(':');return `<button type="button" data-v="${esc(k)}" class="${k===f.v?'on':''}" onclick="segPick(this)">${esc(n)}</button>`}).join('')}</span><small>${esc(f.h)}</small></div>`;
  else if(f.t==='g')return `<div class="f"><div class="lbl" style="margin-bottom:6px">${esc(f.l)}</div><div class="gates">${f.v.map((v,i)=>`<input id="${id}-${i}" type="number" min="0" max="100" value="${v}" title="gate ${i}">`).join('')}</div><small>${esc(f.h)}</small></div>`;
  else if(f.t==='p')inp=`<input class="in" id="${id}" type="password" placeholder="${f.set?'set (unchanged)':'not set'}" data-p="1">`;
  else if(f.t==='s')inp=`<input class="in" id="${id}" value="${esc(f.v)}">`;
  else inp=`<input class="in" id="${id}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.v}">`;
  return `<div class="f"><label><span>${esc(f.l)}${u}</span>${inp}</label><small>${esc(f.h)}</small></div>`;}
async function save(group,out){const body={};C.fields.forEach(f=>{const id='c-'+f.k;
  if(group?f.g!==group:f.g==='Wi-Fi')return;
  if(f.t==='b')body[f.k]=$(id).checked?'1':'0';
  else if(f.t==='e')body[f.k]=$(id).dataset.v;
  else if(f.t==='g')body[f.k]=f.v.map((_,i)=>$(id+'-'+i).value).join(',');
  else if(f.t==='p'){if($(id).value!=='')body[f.k]=$(id).value}
  else body[f.k]=$(id).value});
  const r=await post('/api/config',body);msg(out||'m-cfg',r);if(r.ok){C=null;await loadCfg(true);renderCfg();poll()}}
async function scan(){$('nets').innerHTML='<div class="msg">Scanning …</div>';try{const l=await (await fetch('/api/wifiscan')).json();
  $('nets').innerHTML=l.length?l.map(n=>`<div class="net" onclick="pickNet(this.dataset.s,${n.o?'true':'false'})" data-s="${esc(n.s)}"><span>${esc(n.s)}${n.o?' <span style=color:var(--faint)>(open)</span>':''}</span><span style="color:var(--muted)">${n.r} dBm</span></div>`).join(''):'<div class="msg">No networks found.</div>'}catch(e){$('nets').innerHTML='<div class="msg err">Scan failed.</div>'}}
function pickNet(s,open){$('joinForm').classList.remove('hide');$('joinBtn').classList.remove('hide');$('j-ssid').value=s;$('j-pass').value='';
  $('passRow').classList.toggle('hide',open);(s?(open?$('joinBtn'):$('j-pass')):$('j-ssid')).focus()}
async function join(){const s=$('j-ssid').value.trim();if(!s)return;const b={ssid:s};if($('j-pass').value)b.pass=$('j-pass').value;msg('m-wifi',await post('/api/wifi',b))}
async function forget(s){msg('m-wifi',await post('/api/wifi/forget',{ssid:s}));poll()}
async function upload(){const f=$('file').files[0];if(!f)return;$('m-sys').textContent='Uploading …';const fd=new FormData();fd.append('f',f);
  const r=await fetch('/update',{method:'POST',headers:{'X-Pass':pass},body:fd});msg('m-sys',{ok:r.ok,text:await r.text()})}
async function showLog(){$('log').textContent=await (await fetch('/api/log')).text()}
show('Status');poll();setInterval(poll,1500);
</script></body></html>
)rawliteral";
