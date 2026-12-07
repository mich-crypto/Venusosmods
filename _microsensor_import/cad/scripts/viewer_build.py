import base64, json, sys
local = len(sys.argv) > 1 and sys.argv[1] == "local"
import os
HERE = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(HERE, "..", "build") + "/"
S = os.path.join(HERE, "..", "stl") + "/"
off = json.load(open(C + "cube_offsets.json"))
P = 2.54
EX = [2.36 + P * i for i in range(8)]
RA = 16.62

def b64(p):
    return base64.b64encode(open(p, "rb").read()).decode()

common = [
    (0, 0, 4, 22.5, 18, 5, "#1f6b3a"),          # ESP PCB
    (-0.6, 4.5, 5, 6.7, 13.5, 8.2, "#c9ced6"),  # USB-C
    (10, 6.5, 5, 15, 11.5, 5.8, "#222222"),     # SoC
    (18.6, 6.0, 5, 21.9, 12.0, 6.0, "#d9d2c3"),  # chip antenna
    (14.8, -0.8, 7.0, 23.4, 31.8, 8.6, "#f4f2ec"),      # drop-in LED bridge
    (14.6, 9.0, 8.2, 23.6, 22.0, 9.8, "#5b2d86"),       # WS2812B board on the bridge
    (16.6, 13.0, 9.8, 21.6, 18.0, 11.4, "#f2f6ff"),     # 5050 LED facing up
]
boards = {
    "radar_node": common + [
        (-0.4, 3.3, 10.1, 32.2, 13.7, 11.7, "#eeeeee"),   # LED bridge over the ESP half
        (9.5, 4.0, 11.3, 22.5, 13.0, 12.9, "#5b2d87"),    # WS2812B board
        (13.5, 6.0, 12.9, 18.5, 11.0, 14.5, "#f2f6fe"),   # LED
        (EX[2] - 1.27, RA - 1.27, 5, EX[6] + 1.27, RA + 1.27, 7.5, "#1b1b1b"),
        (1.52, 15.12, 7.5, 23.52, 31.12, 8.5, "#1e4f7a"),
        (5.02, 21.1, 8.5, 10.52, 27.1, 8.6, "#d8b24c"),
        (14.52, 21.1, 8.5, 20.02, 27.1, 8.6, "#d8b24c"),
        (9.52, 19.6, 8.5, 15.52, 24.6, 9.3, "#222222"),
    ],
    "co2_node": common + [
        (EX[1] - 1.27, RA - 1.27, 5, EX[4] + 1.27, RA + 1.27, 7.5, "#1b1b1b"),
        (3.46, 15.32, 7.5, 13.96, 28.72, 9.1, "#6a2c8f"),
        (3.66, 18.32, 9.1, 13.76, 28.42, 15.6, "#cfd3d8"),
    ],
}
data = {}
CASE = {"radar_node": "presence_cube", "co2_node": "air_quality_cube"}
boards["radar_node"] = [b for b in boards["radar_node"] if b[6] not in ("#5b2d86", "#f2f6ff", "#f4f2ec")]
for n in ("radar_node", "co2_node"):
    U = CASE[n]
    data[n] = dict(base=b64(S + f"{U}_base.stl"), lid=b64(C + f"view_{U}_top.stl"), off=off[U], boards=boards[n])

if local:
    nm = os.path.join(HERE, "node_modules", "three") + "/"   # npm i three@0.128.0 (only for the local variant)
    libs = "".join(f"<script>{open(nm + p).read()}</script>" for p in ("build/three.min.js", "examples/js/controls/OrbitControls.js", "examples/js/loaders/STLLoader.js"))
else:
    libs = ('<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>'
            '<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>'
            '<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/loaders/STLLoader.js"></script>')

html = '''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Van sensor cases 3D</title>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Condensed:wght@600;700&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
/* VOICE: workshop part viewer. IDEA: a turntable on a bench. PICTURE: the spinning part fills the screen.
   COLOUR and TYPE: neutral grey studio, case in signal orange PETG, real board colours; IBM Plex. LAYOUT: viewer on top, controls under it, specs last. */
:root{color-scheme:light dark;--bg:light-dark(#f4f5f7,#12161c);--ink:light-dark(#15191f,#e8ecf1);--mut:light-dark(#5d6774,#9aa5b2);--line:light-dark(#d7dce2,#2b3440);--acc:#e8692a}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "IBM Plex Sans",system-ui,sans-serif;overflow-x:clip}
h1{font:700 clamp(26px,4vw,38px)/1.08 "IBM Plex Sans Condensed",sans-serif;margin:0;text-wrap:balance}
.band{padding:clamp(16px,3vw,36px) max(4vw,14px);max-width:1240px;margin:0 auto}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>''' + libs + '''</head><body>
<style>
#stage{position:relative;height:min(70vh,620px);min-height:340px;border:1px solid var(--line);border-radius:6px;background:radial-gradient(circle at 50% 35%,light-dark(#ffffff,#222a35),var(--bg) 75%);overflow:hidden;touch-action:none}
#stage canvas{display:block;width:100%;height:100%}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}
.seg button{font:600 15px "IBM Plex Sans Condensed",sans-serif;min-height:44px;padding:0 16px;border:0;background:transparent;color:var(--ink);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.seg button:focus-visible{outline:3px solid var(--acc);outline-offset:-3px}
.hint{font-size:13px;color:var(--mut);margin:0}
.specs{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px 28px;margin-top:18px}
.specs div{border-top:1.5px solid var(--ink);padding-top:8px}.specs b{font-family:"IBM Plex Sans Condensed";display:block;font-size:18px}
#msg{position:absolute;inset:auto 12px 10px;font-size:13px;color:var(--mut)}
</style>
<main class="band">
<h1>Presence and air-quality cubes</h1>
<p class="hint" style="margin:6px 0 12px">Drag to rotate, pinch or scroll to zoom. The case is PETG orange, and the boards are shown in their real colours.</p>
<div id="stage"><div id="msg">Loading 3D view…</div></div>
<div class="bar">
<div class="seg" role="group" aria-label="Node"><button id="n-radar" aria-pressed="true">Presence</button><button id="n-co2" aria-pressed="false">Air quality</button></div>
<div class="seg" role="group" aria-label="View"><button id="v-closed" aria-pressed="false">Closed</button><button id="v-ex" aria-pressed="true">Exploded</button><button id="v-x" aria-pressed="false">See-through</button></div>
</div>
<section class="specs">
<div><b>Both · 36.2 × 36.2 × 26 mm</b>Both are rounded cubes in two parts: a base that holds the board stack and a top cap that pushes on with an inner lip. They print without supports and mount with VHB tape.</div>
<div><b>Air quality</b>About 11 g of plastic. The top cap is unbroken. A drop-in white bridge holds the WS2812B in the middle of the box, about 12 mm below the cover, and the cover is thicker right above the LED, so the whole cap glows evenly. The vents are in the base, beside the SCD40 and at the far end. Any USB-C plug fits.</div>
<div><b>Presence</b>About 11.7 g of plastic. It has the same glowing cap. Its LED bridge spans the ESP half only, so nothing sits above the radar antenna. The radar sits on ESP pins 3–7, so any USB-C plug fits.</div>
</section>
</main>
<script>
{
const DATA = ''' + json.dumps(data) + ''';
const stage = document.getElementById('stage'), msg = document.getElementById('msg');
let node = 'radar_node', view = 'ex';
function dec(b){const s=atob(b),u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u.buffer}
if (!window.THREE) { msg.textContent = 'The 3D library did not load. Check your connection and reload.'; }
else {
const R = new THREE.WebGLRenderer({antialias:true, alpha:true, preserveDrawingBuffer:true});
R.setPixelRatio(Math.min(devicePixelRatio,2)); stage.appendChild(R.domElement);
const S = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(32, 1, 1, 2000);
const ctl = new THREE.OrbitControls(cam, R.domElement); ctl.enableDamping = true;
S.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 0.75));
const d1 = new THREE.DirectionalLight(0xffffff, 0.8); d1.position.set(60, 120, 80); S.add(d1);
const d2 = new THREE.DirectionalLight(0xffffff, 0.35); d2.position.set(-80, 40, -60); S.add(d2);
const loader = new THREE.STLLoader();
const root = new THREE.Group(); root.rotation.x = -Math.PI/2; S.add(root);
const caseMat = () => new THREE.MeshStandardMaterial({color:0xe8692a, roughness:.55, metalness:0, side:THREE.DoubleSide});
const groups = {};
for (const n of Object.keys(DATA)) {
  const d = DATA[n], g = new THREE.Group();
  const base = new THREE.Mesh(loader.parse(dec(d.base)), caseMat());
  const lid = new THREE.Mesh(loader.parse(dec(d.lid)), caseMat());
  const brd = new THREE.Group();
  for (const [x0,y0,z0,x1,y1,z1,c] of d.boards) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(x1-x0, y1-y0, z1-z0), new THREE.MeshStandardMaterial({color:c, roughness:.6, metalness: c==='#c9ced6'||c==='#cfd3d8'?.6:.05}));
    m.position.set((x0+x1)/2 + d.off[0], (y0+y1)/2 + d.off[1], (z0+z1)/2 + d.off[2]); brd.add(m);
  }
  g.add(base, lid, brd); g.userData = {base, lid, brd};
  base.geometry.computeBoundingBox(); const bb = base.geometry.boundingBox;
  g.position.set(-(bb.max.x)/2, -(bb.max.y)/2, 0);
  root.add(g); groups[n] = g;
}
function apply() {
  for (const [n,g] of Object.entries(groups)) {
    g.visible = n === node;
    const {base, lid, brd} = g.userData;
    lid.position.z = view === 'ex' ? 22 : 0;
    brd.position.z = view === 'ex' ? 9 : 0;
    for (const m of [base, lid]) { m.material.transparent = view === 'x'; m.material.opacity = view === 'x' ? .28 : 1; m.material.depthWrite = view !== 'x'; }
  }
}
function size(){const w=stage.clientWidth,h=stage.clientHeight;R.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix()}
new ResizeObserver(size).observe(stage); size();
cam.position.set(62, 70, 92); ctl.target.set(0, 10, 0); ctl.update();
const btn = (id, f) => document.getElementById(id).addEventListener('click', e => { e.currentTarget.parentNode.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b === e.currentTarget)); f(); apply(); });
btn('n-radar', () => node = 'radar_node'); btn('n-co2', () => node = 'co2_node');
btn('v-closed', () => view = 'closed'); btn('v-ex', () => view = 'ex'); btn('v-x', () => view = 'x');
apply(); msg.textContent = '';
(function loop(){ ctl.update(); R.render(S, cam); requestAnimationFrame(loop); })();
window.__set = (n, v, az) => { node = n; view = v; apply(); const r = 128; cam.position.set(r*Math.cos(az), 78, r*Math.sin(az)); ctl.update(); };
}
}
</script></body></html>'''
open(os.path.join(HERE, "..", "..", "drawings", "case-3d-viewer.html") if not local else os.path.join(HERE, "local.html"), "w").write(html)
print("ok", len(html))
