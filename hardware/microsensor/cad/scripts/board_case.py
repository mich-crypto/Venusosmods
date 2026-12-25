"""Bolted case for the micro sensor board (../../board): opaque base + translucent cap, 4 x M3 x 10 countersunk.

The screws go in from below: through the base's posts, the board's 4 holes and into M3 nuts pressed into the cap's
posts. The same screws close the case and clamp the board between the posts, so nothing else holds it.

CAD frame: x = board x, y = H - board y (the USB edge at +y), z up, z 0 = top of the base floor.
Run: python3 board_case.py  ->  ../stl/board_case_base.stl, ../stl/board_case_top.stl (+ in-place copies in ../build)
"""
import os, sys, json
import numpy as np, trimesh
from manifold3d import Manifold, CrossSection, JoinType

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "board"))
import board_geometry as g

OUT = os.path.join(HERE, "..", "stl")
VIEW = os.path.join(HERE, "..", "build")
os.makedirs(VIEW, exist_ok=True)

WALL, FLOOR, CAP_T = 1.8, 1.6, 1.2
CLR = 0.5                       # board edge to inner wall
SO = 3.0                        # posts under the board: room for the solder joints
PCB_Z0 = SO                     # board bottom
PCB_Z1 = SO + g.PCB_T           # board top
HI = PCB_Z1 + g.TALLEST_Z + 1.5 # inner ceiling
HS = 12.5                       # split height: base wall top
LIP_T, LIP_H, LIP_CLR = 1.2, 2.0, 0.15
RO = 3.0                        # outer corner radius
CH = 1.0                        # chamfer: base bottom edge, cap top edge
POST_R = 3.2
SCREW_D = 3.4                   # M3 clearance
CSK_D, CSK_H = 6.6, 1.75        # 90 degree countersink for DIN 965 M3 heads (6.3 mm)
NUT_AF, NUT_H = 5.6, 2.6        # M3 nut (5.5 across flats, 2.4 thick), pressed in from below

by = lambda y: g.H - y          # board y -> CAD y
IX0, IX1 = -CLR, g.W + CLR
IY0, IY1 = by(g.H + CLR), by(g.USB_FACE_Y)       # inner wall flush with the USB-C socket face
OX0, OX1, OY0, OY1 = IX0 - WALL, IX1 + WALL, IY0 - WALL, IY1 + WALL
OW, OD = OX1 - OX0, OY1 - OY0
TOP = HI + CAP_T


def _round(cs, r):
    try:                                        # manifold3d 2.x
        return cs.offset(r, JoinType.Round, circular_segments=48)
    except TypeError:                           # 3.x
        return cs.offset(r, JoinType.Round, quality=48)


def rr(x0, y0, w, h, r):
    r = max(r, 0.01)
    return _round(CrossSection.square([w - 2 * r, h - 2 * r]), r).translate([x0 + r, y0 + r])


def slab(d, z0, z1):
    """the outer rounded rectangle inset by d, from z0 to z1"""
    return Manifold.extrude(rr(OX0 + d, OY0 + d, OW - 2 * d, OD - 2 * d, RO - d), z1 - z0).translate([0, 0, z0])


def inner(d, z0, z1):
    return slab(WALL + d, z0, z1)


def chamfered(z0, z1, bottom):
    """outer shell block with a CH chamfer at the bottom (base) or the top (cap)"""
    body = slab(0, z0 + (CH if bottom else 0), z1 - (0 if bottom else CH))
    e = z0 if bottom else z1
    thin = slab(CH, e - (0 if bottom else 0.01), e + (0.01 if bottom else 0))
    edge = slab(0, (z0 + CH - 0.01) if bottom else (z1 - CH), (z0 + CH) if bottom else (z1 - CH + 0.01))
    return body + Manifold.batch_hull([thin, edge])


def box(x0, y0, z0, x1, y1, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl(x, y, z0, z1, r, seg=48):
    return Manifold.cylinder(z1 - z0, r, r, seg).translate([x, y, z0])


def slot_x(y0, y1, z0, z1, x0, x1, r):
    """a rounded slot through a wall facing x (spans y0..y1, z0..z1)"""
    cs = rr(y0, z0, y1 - y0, z1 - z0, r)
    return Manifold.extrude(cs, x1 - x0).transform([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]]).translate([x0, 0, 0])


def slot_y(x0, x1, z0, z1, y0, y1, r):
    """a rounded slot through a wall facing y (spans x0..x1, z0..z1)"""
    cs = rr(x0, z0, x1 - x0, z1 - z0, r)
    return Manifold.extrude(cs, y1 - y0).transform([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0]]).translate([0, y1, 0])


def hexagon(x, y, z0, z1, af):
    r = af / np.sqrt(3)
    pts = [(x + r * np.cos(np.pi / 3 * k), y + r * np.sin(np.pi / 3 * k)) for k in range(6)]
    return Manifold.extrude(CrossSection([pts]), z1 - z0).translate([0, 0, z0])


def tm(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=True)


holes = [(x, by(y)) for x, y in g.HOLES]

# ---- openings, shared by base and cap where they cross the split
usb_x = g.USB_X
usb_z = PCB_Z1 + g.USB_Z
usb_socket = slot_y(usb_x - 4.9, usb_x + 4.9, usb_z - 2.0, usb_z + 2.0, IY1 - 0.5, OY1 + 1, 1.6)      # through the wall
usb_plug = slot_y(usb_x - 6.3, usb_x + 6.3, usb_z - 3.5, usb_z + 3.5, IY1 + 0.8, OY1 + 1, 2.2)       # plug body, 1.0 web left
j1_y0, j1_y1 = by(g.J1_PIN1[1] + 5.08 + 1.7), by(g.J1_PIN1[1] - 1.7)
wire_z = PCB_Z1 + g.J1_WIRE_Z
wire_slot = slot_x(j1_y0, j1_y1, wire_z - 1.7, wire_z + 1.7, OX0 - 1, IX0 + 0.5, 1.5)               # 2 wires to the 12 V terminal
vents = []
scd_x0, scd_x1 = g.SCD_X + 1, g.SCD_X + g.SCD_W - 1
for i in range(5):                                                   # bottom wall beside the SCD40
    x = scd_x0 + i * (scd_x1 - scd_x0 - 1.2) / 4
    vents.append(box(x, OY0 - 1, PCB_Z1 + 0.8, x + 1.2, IY0 + 0.5, HS - 1.2))
for i in range(4):                                                   # right wall beside the SCD40
    y = by(g.SCD_Y + g.SCD_L) + 0.5 + i * 2.6
    vents.append(box(IX1 - 0.5, y, PCB_Z1 + 0.8, OX1 + 1, y + 1.2, HS - 1.2))
for i in range(4):                                                   # bottom wall beside the converter
    x = g.U1_PIN1[0] - 1.5 + i * 2.6
    vents.append(box(x, OY0 - 1, PCB_Z1 + 0.8, x + 1.2, IY0 + 0.5, HS - 1.2))

# ---------------- base ----------------
base = chamfered(-FLOOR, HS, bottom=True) - inner(0, 0, HS + 1)
for (x, y) in holes:
    base += cyl(x, y, 0, PCB_Z0, POST_R) ^ inner(-0.01, -0.1, PCB_Z0 + 0.1)    # posts (clipped to the cavity's outline)
    base -= cyl(x, y, -FLOOR - 1, PCB_Z0 + 1, SCREW_D / 2)
    base -= Manifold.cylinder(CSK_H, CSK_D / 2, SCREW_D / 2 - 0.01, 48).translate([x, y, -FLOOR - 0.001])   # countersink
base -= usb_socket + usb_plug + wire_slot
for v in vents:
    base -= v

# ---------------- cap (modelled in place) ----------------
cap = chamfered(HS, TOP, bottom=False) - inner(0, HS - 1, HI)
lip_o = inner(LIP_CLR, HS - LIP_H, HS + 0.01)
lip_i = inner(LIP_CLR + LIP_T, HS - LIP_H - 1, HS + 1)
cap += lip_o - lip_i
cap += inner(-0.01, HS - 0.01, HS + 2.0) - inner(LIP_CLR + LIP_T, HS - 1, HS + 3)   # joins the lip to the cap wall all round
# lip notches where the USB-C socket and the 12 V wires come through
cap -= box(usb_x - 6.5, IY1 - LIP_CLR - LIP_T - 0.5, HS - LIP_H - 1, usb_x + 6.5, IY1 + 0.1, HS + 0.6)
cap -= box(IX0 - 0.1, j1_y0 - 1.0, HS - LIP_H - 1, IX0 + LIP_CLR + LIP_T + 0.5, j1_y1 + 1.0, HS + 0.6)
for (x, y) in holes:
    cap += cyl(x, y, PCB_Z1, HI + 0.01, POST_R) ^ inner(-0.01, PCB_Z1 - 0.1, HI + 0.1)
    cap -= hexagon(x, y, PCB_Z1 - 0.1, PCB_Z1 + NUT_H, NUT_AF)
    cap -= cyl(x, y, PCB_Z1, PCB_Z1 + NUT_H + 4.0, 3.3 / 2)
# thicker diffuser above the LED: +1.6 mm at the centre, fading out at r = 11, so it glows without a hot spot
lx, ly = g.LED[0], by(g.LED[1])
cap += Manifold.cylinder(1.6, 0.6, 11.0, 64).translate([lx, ly, HI - 1.6]) ^ inner(0, HI - 2, HI + 0.01)
cap -= usb_plug
for v in vents:
    cap -= v

# ---------------- checks ----------------
for name, part in (("base", base), ("cap", cap)):
    assert part.status().name == "NoError", (name, part.status())
clear = HI - (PCB_Z1 + g.TALLEST_Z)
assert clear >= 1.0, clear

# ---------------- export ----------------
b = tm(base.translate([0, 0, FLOOR])); b_in = b.copy()
b.apply_translation(-b.bounds[0])
t_in = tm(cap.translate([0, 0, FLOOR]))
t = tm(cap.mirror([0, 0, 1]).translate([0, 0, TOP])); t.apply_translation(-t.bounds[0])   # printed top face down
for part, mesh in (("base", b), ("top", t)):
    assert mesh.is_watertight, part
    mesh.export(os.path.join(OUT, f"board_case_{part}.stl"))
b_in.export(os.path.join(VIEW, "view_board_case_base.stl"))
t_in.export(os.path.join(VIEW, "view_board_case_top.stl"))
info = dict(outer=[round(OW, 1), round(OD, 1), round(FLOOR + TOP, 1)], pcb_z0=PCB_Z0 + FLOOR, frame="x = board x, y = H - board y, z 0 = case bottom",
            screw="4 x M3 x 10 countersunk (DIN 965), 4 x M3 nut (DIN 934)")
json.dump(info, open(os.path.join(VIEW, "board_case.json"), "w"), indent=1)
gr = lambda m: m.volume / 1000 * 1.27
print("outer %.1f x %.1f x %.1f mm, inner ceiling %.1f above the floor, %.1f mm above the tallest part" % (OW, OD, FLOOR + TOP, HI, clear))
print("base %.1f g, cap %.1f g (resin)" % (gr(b), gr(t)))
