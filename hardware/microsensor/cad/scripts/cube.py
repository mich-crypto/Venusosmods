"""AirCube-style two-part cases (opaque base + top cap) for the presence and air-quality stacks.
ESP frame: USB end x=0 (socket face x=-0.6), board y 0..18, floor top z=0, row A at y=16.62.
"""
import numpy as np, trimesh, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "stl")            # print files
VIEW = os.path.join(HERE, "..", "build")         # in-place parts for the 3D viewer
os.makedirs(VIEW, exist_ok=True)
from manifold3d import Manifold, CrossSection, JoinType

W, F, TOP = 1.6, 1.2, 1.2
CLR, LIP_T, LIP_H = 0.15, 1.2, 2.0
RA = 16.62
IX0, IY0, IN = -0.6, -1.0, 33.0          # square inner cavity 33 x 33; port wall right against the USB-C socket face
HI = 24.0                                 # inner height
HS = 14.0                                 # split height (base walls top, above floor top)
RO = 5.0                                  # outer corner radius
CH = 1.2                                  # chamfer on the top edge and base bottom edge
OX0, OY0, ON = IX0 - W, IY0 - W, IN + 2 * W

def box(x0, y0, z0, x1, y1, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

def rr(x0, y0, w, h, r):
    r = max(r, 0.01)
    return CrossSection.square([w - 2 * r, h - 2 * r]).offset(r, JoinType.Round, circular_segments=48).translate([x0 + r, y0 + r])

def slab(x0, y0, w, h, r, z0, z1):
    return Manifold.extrude(rr(x0, y0, w, h, r), z1 - z0).translate([0, 0, z0])

def chamfer_block(d, z0, z1, bottom=False):
    """rounded-square block inset by d (d>0 = smaller), with a CH chamfer on top (or bottom)"""
    full = slab(OX0 + d, OY0 + d, ON - 2 * d, ON - 2 * d, RO - d, z0 + (CH if bottom else 0), z1 - (0 if bottom else CH))
    e = z0 if bottom else z1
    thin = slab(OX0 + d + CH, OY0 + d + CH, ON - 2 * d - 2 * CH, ON - 2 * d - 2 * CH, RO - d - CH, e - (0 if bottom else 0.01), e + (0.01 if bottom else 0))
    edge = slab(OX0 + d, OY0 + d, ON - 2 * d, ON - 2 * d, RO - d, (z0 + CH - 0.01) if bottom else (z1 - CH), (z0 + CH) if bottom else (z1 - CH + 0.01))
    return full + Manifold.batch_hull([thin, edge])

def rslot(cy, cz, w, h, x0, x1, r):
    cs = rr(-w / 2, -h / 2, w, h, r)
    m = Manifold.extrude(cs, x1 - x0).transform([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]])
    return m.translate([x0, cy, cz])

def tm(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=True)

def make(name, plug_w, port_y1, vents_base, vents_top, floor_led=None, top_t=TOP, bridge=None):
    # ---------------- base ----------------
    base = chamfer_block(0, -F, HS, bottom=True) - slab(IX0, IY0, IN, IN, RO - W, 0, HS + 1)
    # chamfer only at the bottom: cut top chamfer back to a flat rim
    base += box(1.0, RA - 1.5, 0, 21.5, RA + 1.5, 4.0) - box(0.5, RA - 0.5, 1.5, 22, RA + 0.5, 4.1)   # slotted rail
    base += box(1.0, 0.2, 0, 21.5, 3.2, 4.0)                                                         # plain rail
    base -= box(0.9, RA - 1.6, 1.0, 6.1, RA + 1.6, 4.1)                                              # wire notch
    # USB-C: plug-body recess 0.8 deep in the 1.6 wall (0.8 web left), socket slot through
    base -= rslot(9, 6.6, plug_w, 7.0, OX0 - 1, -1.6, 2.2)   # 1.0 mm web left
    base -= rslot(9, 6.6, 9.8, 4.0, OX0 - 1, 0.5, 1.6)             # socket slot
    if floor_led:
        fx0, fy0, fx1, fy1 = floor_led
        base -= box(fx0, fy0, -0.4, fx1, fy1, 0.01)
    for v in vents_base:
        base -= box(*v)
    if bridge:   # ledges that carry the drop-in LED bridge
        for (a0, b0, a1, b1) in bridge["ledges"]:
            base += box(a0, b0, bridge["z"] - 1.5, a1, b1, bridge["z"])
    # ---------------- top cap (modelled in place) ----------------
    top = chamfer_block(0, HS, HI + top_t) - slab(IX0, IY0, IN, IN, RO - W, HS - 1, HI)
    lo = slab(IX0 + CLR, IY0 + CLR, IN - 2 * CLR, IN - 2 * CLR, RO - W - CLR, HS - LIP_H, HS + 0.01)
    li = slab(IX0 + CLR + LIP_T, IY0 + CLR + LIP_T, IN - 2 * (CLR + LIP_T), IN - 2 * (CLR + LIP_T), RO - W - CLR - LIP_T, HS - LIP_H - 1, HS + 1)
    top += lo - li
    # join the lip to the cap wall all round: fill from the cap's inner face to the lip's inner face, 2 mm tall
    jo = slab(IX0 - 0.01, IY0 - 0.01, IN + 0.02, IN + 0.02, RO - W, HS - 0.01, HS + 2.0)
    li2 = slab(IX0 + CLR + LIP_T, IY0 + CLR + LIP_T, IN - 2 * (CLR + LIP_T), IN - 2 * (CLR + LIP_T), RO - W - CLR - LIP_T, HS - 1, HS + 3)
    top += jo - li2
    for px in (bridge["posts"] if bridge else (2.4, 19.6)):          # hold-down posts onto the ESP edge strip
        top += box(px, IY0 + CLR, 5.05, px + 2.4, 0.75, HI + 0.01)
    top += box(1.5, 7.5, 8.25, 4.5, 10.5, HI + 0.01)                 # pad onto the USB-C shell
    for v in vents_top:
        top -= box(*v)
    if bridge:   # thicker diffuser right above the LED: +1.6 mm at the centre, fading to 0 at r = 11
        lx, ly = bridge["led"]
        top += Manifold.cylinder(1.6, 0.6, 11.0, 64).translate([lx, ly, HI - 1.6])
        # drop-in LED bridge (separate part): 1.6 plate with a 0.4 glue recess for the WS2812B board
        bz = bridge["z"]; p0, q0, p1, q1 = bridge["plate"]
        br = box(p0, q0, 0, p1, q1, 1.6)
        hw, hh = (6.65, 4.65) if bridge.get("led_rot") else (4.65, 6.65)
        br -= box(lx - hw, ly - hh, 1.2, lx + hw, ly + hh, 1.7)
        for h in bridge.get("holes", []):
            br -= box(h[0], h[1], -1, h[2], h[3], 3)
        bm = tm(br); bm.apply_translation(-bm.bounds[0])
        assert bm.is_watertight
        bm.export(os.path.join(OUT, f"{name}_led_bridge.stl"))
        bv = tm(br.translate([0, 0, bz + F])); bv.apply_translation([-(OX0), -(OY0), 0]); bv.export(os.path.join(VIEW, f"view_{name}_bridge.stl"))
        print("  led bridge %.2f g" % (bm.volume / 1000 * 1.27))
    # export: base floor-down, top cap printed upside down (top face on the bed)
    b = tm(base.translate([0, 0, F])); b.apply_translation(-b.bounds[0])
    t_in = tm(top.translate([0, 0, F])); t_in.apply_translation([-(OX0), -(OY0), 0])
    t = tm(top.mirror([0, 0, 1]).translate([0, 0, HI + top_t])); t.apply_translation(-t.bounds[0])
    for part, mesh in (("base", b), ("top", t)):
        assert mesh.is_watertight, (name, part)
        mesh.export(os.path.join(OUT, f"{name}_{part}.stl"))
    t_in.export(os.path.join(VIEW, f"view_{name}_top.stl"))
    g = lambda m: m.volume / 1000 * 1.27
    print(name, "outer %.1f x %.1f x %.1f mm" % (ON, ON, F + HI + top_t), "base %.1f g top %.1f g" % (g(b), g(t)))
    return (-OX0, -OY0, F)

ox = IX0 + IN  # far-end inner wall x
offs = {}
# Presence: radar beside the port -> port block stops at y 14.6, plug body max 9.4 wide. Heat vents low in base far end, high in cap far end.
vb = [(ox - 0.1, 15.5 + i * 3.0, 2.0, ox + W + 0.1, 16.7 + i * 3.0, 11.0) for i in range(4)]   # stops at y 25.7, clear of the corner
pres_bridge = dict(z=10.1, plate=(IX0 + 0.2, 2.6, ox - 0.2, 14.4), led=(16.0, 8.5), led_rot=True,
                   ledges=[(IX0 - 0.01, 2.6, IX0 + 1.2, 14.4), (ox - 1.2, 2.6, ox + 0.01, 14.4)],
                   holes=[(1.2, 7.2, 4.8, 10.8), (IX0 + 0.2 - 1, 2.0, IX0 + 2.0, 4.6)],   # cap pad passes through; wire notch
                   posts=(2.4, 19.6))
offs["presence_cube"] = make("presence_cube", 12.6, 0, vb, [], top_t=1.0, bridge=pres_bridge)
# Air quality: full-width plug pocket; vents in the base wall beside the SCD40 and the far end; cap is unbroken so it glows evenly
iy1 = IY0 + IN
vb = [(4.5 + i * 3.0, iy1 - 0.1, 2.5, 5.7 + i * 3.0, iy1 + W + 0.1, 11.5) for i in range(4)]     # beside the SCD40, clear of the corner
vb += [(ox - 0.1, 4.5 + i * 3.0, 2.0, ox + W + 0.1, 5.7 + i * 3.0, 11.0) for i in range(7)]   # y 4.5..23.7, clear of both corners
aq_bridge = dict(z=7.0, plate=(14.8, IY0 + 0.2, 23.4, IY0 + IN - 0.2), led=(19.1, IY0 + IN / 2),
                 ledges=[(14.6, IY0 - 0.01, 23.6, IY0 + 0.8), (14.6, IY0 + IN - 1.0, 23.6, IY0 + IN + 0.01)],
                 holes=[(14.0, IY0 + IN / 2 - 10.5, 16.4, IY0 + IN / 2 - 8.5)], posts=(2.4, 11.0))
offs["air_quality_cube"] = make("air_quality_cube", 12.6, 17.0, vb, [], top_t=1.0, bridge=aq_bridge)
json.dump(offs, open(os.path.join(VIEW, "cube_offsets.json"), "w"))
