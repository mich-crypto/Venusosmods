#!/usr/bin/env python3
"""Pictures for the installation manual (docs/io-extension/installation.md).

    python3 tools/installation_drawings.py

Writes docs/io-extension/io-board/install-wiring.svg (+ .png): the board seen from the top with every
cable going to its place in the van, and install-outputs.svg (+ .png): how to wire the outputs and
the inputs. Connector positions and pin order are read from hardware/io-board/io-board.kicad_pcb;
the PNG needs node + Playwright (as tools/io_board_drawings.py).
"""
import math, os, re, sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, 'hardware/io-board/io-board.kicad_pcb')
OUT = os.path.join(ROOT, 'docs/io-extension/io-board')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

COL = {'red': '#d32f2f', 'black': '#1b1b1b', 'blue': '#2367d1', 'brown': '#7a4a1e', 'pink': '#ff8fc2',
       'white': '#ffffff', 'green': '#2e9d3f', 'yellow': '#f5d000', 'grey': '#9aa0a6', 'orange': '#f08a00',
       'redblack': 'url(#rb)', 'none': '#cccccc'}
INK, MUTE, BOARD, PART = '#1d2330', '#5f6b7a', '#e8f0e6', '#f6c86b'


def footprints():
    """ref -> {'pads': {pin: (x, y)}, 'box': (x0, y0, x1, y1)} in board mm."""
    t = open(PCB, encoding='utf-8').read()
    starts = [m.start() for m in re.finditer(r'\n\t\(footprint "', t)] + [len(t)]
    out = {}
    for a, b in zip(starts, starts[1:]):
        seg = t[a:b]
        ref = re.search(r'\(property "Reference" "([^"]+)"', seg).group(1)
        at = re.search(r'\n\t\t\(at ([\d.\-]+) ([\d.\-]+)(?: ([\d.\-]+))?\)', seg)
        fx, fy, r = float(at.group(1)), float(at.group(2)), math.radians(float(at.group(3) or 0))
        tr = lambda px, py: (fx + px * math.cos(r) + py * math.sin(r), fy - px * math.sin(r) + py * math.cos(r))
        pads = {}
        for m in re.finditer(r'\(pad "([^"]*)" \w+ \w+\s*\(at ([\d.\-]+) ([\d.\-]+)', seg):
            pads.setdefault(m.group(1), tr(float(m.group(2)), float(m.group(3))))
        pts = []
        for m in re.finditer(r'\(fp_(?:line|rect)\s*\(start ([\d.\-]+) ([\d.\-]+)\)\s*\(end ([\d.\-]+) ([\d.\-]+)\)'
                             r'(?:(?!\(fp_|\(pad ).)*?\(layer "F\.CrtYd"\)', seg, re.S):
            pts += [tr(float(m.group(1)), float(m.group(2))), tr(float(m.group(3)), float(m.group(4)))]
        if not pts:
            pts = list(pads.values())
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out[ref] = {'pads': pads, 'box': (min(xs), min(ys), max(xs), max(ys))}
    return out


class Svg:
    def __init__(self, w, h, title, sub):
        self.w, self.h, self.el = w, h, []
        self.title, self.sub = title, sub

    def add(self, s):
        self.el.append(s)

    def line(self, pts, col=INK, w=2, dash=None, outline=False):
        d = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        if outline:
            self.add(f'<polyline points="{d}" fill="none" stroke="#333" stroke-width="{w + 2}" stroke-linejoin="round"/>')
        self.add(f'<polyline points="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linejoin="round"'
                 + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def rect(self, x, y, w, h, fill='#fff', stroke=INK, sw=1.5, rx=6):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def text(self, x, y, s, size=13, anchor='start', col=INK, bold=False, rot=None):
        tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ''
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{col}"'
                 f'{" font-weight=\"700\"" if bold else ""}{tr}>{escape(s)}</text>')

    def swatch(self, x, y, col, w=26, h=10):
        self.rect(x, y - h + 1, w, h, COL[col], '#555', 1, 5)

    def box(self, x, y, w, title, rows, head='#eef3fb'):
        """A destination box: title and rows of (swatch colour or None, text)."""
        h = 30 + 22 * len(rows) + 8
        self.rect(x, y, w, h, '#fff', '#8a97a8', 1.5, 8)
        self.add(f'<path d="M{x},{y + 8} a8,8 0 0 1 8,-8 h{w - 16} a8,8 0 0 1 8,8 v20 h-{w} z" fill="{head}"/>')
        self.text(x + 10, y + 19, title, 13.5, bold=True)
        for i, (c, s) in enumerate(rows):
            yy = y + 48 + 22 * i
            if c:
                self.swatch(x + 10, yy, c)
            self.text(x + (44 if c else 10), yy, s, 12.5)
        return h

    def svg(self, foot):
        defs = ('<defs><pattern id="rb" width="12" height="12" patternUnits="userSpaceOnUse">'
                '<rect width="6" height="12" fill="#d32f2f"/><rect x="6" width="6" height="12" fill="#1b1b1b"/></pattern></defs>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
                f'font-family="Helvetica, Arial, sans-serif">{defs}<rect width="{self.w}" height="{self.h}" fill="#fff"/>'
                f'<text x="30" y="46" font-size="24" font-weight="700">{escape(self.title)}</text>'
                f'<text x="30" y="72" font-size="14" fill="{MUTE}">{escape(self.sub)}</text>'
                + ''.join(self.el) +
                f'<text x="{self.w - 30}" y="{self.h - 18}" font-size="11" fill="{MUTE}" text-anchor="end">{escape(foot)}</text></svg>')


# ------------------------------------------------------------------ the whole board

def wiring():
    fp = footprints()
    s = Svg(1800, 1270, 'I/O board rev 0.5: where every cable goes',
            'Board seen from the top: back edge (ESP32) at the top, front plate at the bottom. Connector positions from the KiCad board.')
    S, OX, OY = 5.0, 600, 250
    X = lambda x: OX + (x - 100) * S
    Y = lambda y: OY + (y - 100) * S
    P = lambda ref, pin: (X(fp[ref]['pads'][pin][0]), Y(fp[ref]['pads'][pin][1]))

    # board and parts
    s.rect(X(100), Y(100), 120 * S, 140 * S, BOARD, '#2e6b3a', 3, 4)
    s.text(X(160), Y(100) - 14, 'BACK EDGE (ESP32 antenna)', 13, 'middle', MUTE, True)
    s.text(X(160), Y(219), 'FRONT EDGE (front plate) ↓', 13, 'middle', MUTE, True)
    s.text(X(100) + 16, Y(225), 'LEFT EDGE', 13, 'middle', MUTE, True, rot=-90)
    s.text(X(220) - 16, Y(215), 'RIGHT EDGE', 13, 'middle', MUTE, True, rot=90)
    s.rect(X(141), Y(101), 38, 26, '#cfd8e3', '#7b8794', 1, 3)
    s.text(X(160), Y(114), 'ESP32-S3', 12, 'middle', MUTE, True)
    labels = {'J1': 'J1', 'J2': 'J2', 'J4': 'ST1', 'J5': 'J5', 'J6': 'ST2', 'J7': 'ST3', 'J8': 'J8', 'J9': 'J9',
              'J10': 'J10', 'J11': 'J11', 'J12': 'J12', 'K1': 'K1', 'K2': 'K2', 'SW1': 'RESET', 'SW2': 'BOOT', 'SW3': 'SW3',
              'U1': 'U1', 'C82': 'C82', 'JP1': 'JP1', 'JP2': 'JP2', 'JP10': 'JP10', 'D9': 'D9', 'D5': 'D5'}
    for ref, lab in labels.items():
        x0, y0, x1, y1 = fp[ref]['box']
        small = ref in ('JP1', 'JP2', 'JP10', 'D9', 'D5', 'C82')
        s.rect(X(x0), Y(y0), (x1 - x0) * S, (y1 - y0) * S, '#fff3c4' if small else PART, '#b07a12', 1.2, 3)
        s.text((X(x0) + X(x1)) / 2, (Y(y0) + Y(y1)) / 2 + 4, lab, 11 if small else 13, 'middle', INK, True)

    # ---- left edge: J11, J12, J5 (pin 1 at the top)
    def fan_left(ref, pins, x_end, ys, cols, w=3):
        for pin, yy, c in zip(pins, ys, cols):
            px, py = P(ref, pin)
            x0 = X(100) - 10
            s.line([(px, py), (x0, py), (x0 - 40, yy), (x_end, yy)], COL[c] if c != 'redblack' else '#d32f2f', w, outline=c in ('white', 'yellow'))

    y = Y(140)
    h = s.box(40, y - 40, 390, 'Output 1 · J11 (WAGO, lever on top)', [
        ('none', '1 C: leave free (fed from 12 V AUX)'), ('orange', '2 NO: wall switch tab A, or the load +'),
        ('blue', '3 NC: wall switch tab B (two-way only)')])
    fan_left('J11', ['2', '3'], 430, [y - 40 + 70, y - 40 + 92], ['orange', 'blue'])
    y2 = y - 40 + h + 20
    h2 = s.box(40, y2, 390, 'Output 2 · J12 (WAGO, lever on top)', [
        ('none', '1 C: leave free (fed from 12 V AUX)'), ('orange', '2 NO: the load + (e.g. pump)'),
        ('blue', '3 NC: wall switch tab B (two-way only)')])
    fan_left('J12', ['2', '3'], 430, [y2 + 70, y2 + 92], ['orange', 'blue'])
    y3 = y2 + h2 + 20
    s.box(40, y3, 390, 'J5 · WAGO 2604, strip 9–11 mm', [
        ('red', '1 AUX+: EBL block 5 pin 4 (Spare 4 +), 2.5 mm²'), ('black', '2 GND: EBL block 5 pin 5 (Spare 4 −), 2.5 mm²'),
        ('red', '3 CP+: Truma CP plus red (its 12 V +)'), ('redblack', '4 GND: CP plus red/black (its 12 V −)')])
    fan_left('J5', ['1', '2', '3', '4'], 430, [y3 + 48 - 4 + 22 * i for i in range(4)], ['red', 'black', 'red', 'redblack'])

    # ---- right edge: J10 (pin 1 at the bottom), J8, J9
    def fan_right(ref, pins, x_end, ys, cols, w=3):
        for pin, yy, c in zip(pins, ys, cols):
            px, py = P(ref, pin)
            x0 = X(220) + 10
            s.line([(px, py), (x0, py), (x0 + 40, yy), (x_end, yy)], COL[c], w, outline=c in ('white', 'yellow'))

    ry = Y(118)
    s.box(1370, ry - 40, 400, 'Inputs · J10 (WAGO, 9–30 V = on)', [
        ('none', '4 IN3: free input'), ('none', '3 IN2: free input (e.g. +12 V via a dry contact)'),
        ('white', '2 IN1: Karman 3Gas+ white "Alarm out"'), ('none', '1 COM: leave free (JP10 ties it to GND)')])
    fan_right('J10', ['2'], 1370, [ry - 40 + 48 - 4 + 44], ['white'])
    for ref, yy, title, rows in (
            ('J8', Y(150), 'J8 · RJ12 "in"', [(None, '1:1 RJ12 cable to the CP plus TIN socket'), (None, '(or to a Truma TIN distributor)')]),
            ('J9', Y(178), 'J9 · RJ12 "out"', [(None, '1:1 RJ12 cable on to the heater'), (None, '(leave empty if nothing follows)')])):
        x0, y0, x1, y1 = fp[ref]['box']
        cy = (Y(y0) + Y(y1)) / 2
        s.line([(X(220), cy), (X(220) + 50, cy), (X(220) + 90, yy + 30), (1370, yy + 30)], '#8a8f98', 7)
        s.box(1370, yy, 400, title, rows)
    s.text(1370, Y(200), 'RJ12: pin 3 = LIN, pin 5 = GND; the sockets are wired 1:1.', 12, 'start', MUTE)
    s.text(1370, Y(200) + 18, 'Use Truma\'s 1:1 cables, not crossed telephone cables.', 12, 'start', MUTE)

    # ---- front edge: J2, ST1, ST2, ST3, SW3, LEDs
    by = Y(240) + 90

    def bundle(ref, pins, cols, x_box, level):
        """Wires straight down, then sideways at their own height to the box (no wire crosses another)."""
        ws = sorted(zip(pins, cols), key=lambda pc: P(ref, pc[0])[0])
        left = x_box is not None and x_box + 40 < P(ref, ws[0][0])[0]
        for i, (p, c) in enumerate(ws):
            px, py = P(ref, p)
            tx = px if x_box is None else x_box + 40 + i * 9
            ly = level + (i if left else len(ws) - 1 - i) * 6
            s.line([(px, py), (px, ly), (tx, ly), (tx, by)], COL[c], 3, outline=c in ('white', 'yellow', 'pink', 'grey'))

    st1 = [('6', 'blue', '6 blue: +12 V permanent'), ('5', 'brown', '5 brown: ground'), ('4', 'pink', '4 pink: mains indicator'),
           ('3', 'white', '3 white: "12 V on" indicator'), ('2', 'green', '2 green: ON button'), ('1', 'yellow', '1 yellow: OFF button')]
    bundle('J4', [p for p, _, _ in st1], [c for _, c, _ in st1], 300, by - 42)
    s.box(300, by, 300, 'ST1 · EBL 119 cable (from the LT 100)', [(c, t) for _, c, t in st1])
    st2 = [('5', 'white', '5 white → probe red (+3.3 V)'), ('4', 'brown', '4 brown → QDY30A red (+5 V)'),
           ('3', 'green', '3 green → QDY30A green + probe blk'), ('2', 'yellow', '2 yellow → QDY30A yellow'),
           ('1', 'grey', '1 grey → probe yellow (data)'), ('6', 'none', '6: not used')]
    bundle('J6', [p for p, _, _ in st2[:5]], [c for _, c, _ in st2[:5]], None, by - 34)
    s.box(770, by, 290, 'ST2 · fresh water cable (to the sensors)', [(c, t) for _, c, t in st2])
    st3 = [('5', 'grey', '5 grey: common rod'), ('4', 'yellow', '4 yellow: ¼ rod (lowest)'), ('3', 'green', '3 green: ½ rod'),
           ('2', 'brown', '2 brown: ¾ rod'), ('1', 'white', '1 white: full rod')]
    bundle('J7', [p for p, _, _ in st3], [c for _, c, _ in st3], 1080, by - 34)
    s.box(1080, by, 260, 'ST3 · grey water rod cable', [(c, t) for _, c, t in st3] + [(None, 'rod order: confirm with the beep test')])
    # J2
    jx, jy = (X(fp['J2']['box'][0]) + X(fp['J2']['box'][2])) / 2, Y(fp['J2']['box'][3])
    s.line([(jx, jy), (jx, by - 52), (160, by - 52), (160, by)], '#555', 6)
    s.box(40, by, 230, 'J2 · USB-C charging', [(None, 'tablet / phone (USB-C cable)'), (None, 'up to 20 W USB PD'), (None, 'in the front plate')])
    # SW3 and LEDs
    sx, sy = (X(fp['SW3']['box'][0]) + X(fp['SW3']['box'][2])) / 2, Y(fp['SW3']['box'][3])
    s.line([(sx, sy), (sx, by - 50), (1400, by - 50), (1400, by)], '#b07a12', 2, dash='6,4')
    s.box(1360, by, 410, 'Front plate: button and lights', [
        (None, 'SW3 12 V on/off toggle: push-rod or cap'),
        (None, 'D9 green "12 V on" LED: light pipe'), (None, 'D5 RGB status LED: 3 mm light pipe'),
        (None, 'SHT40 vent slots next to them (no glue over them)')])

    # ---- back edge: J1, RESET, BOOT
    jx, jy = (X(fp['J1']['box'][0]) + X(fp['J1']['box'][2])) / 2, Y(fp['J1']['box'][1])
    s.line([(jx, jy), (jx, 150), (560, 150)], '#555', 6)
    s.box(250, 100, 310, 'J1 · USB-C programming (desk only)', [(None, 'PC: flashing + serial log; runs the board'), (None, 'from USB without 12 V. RESET / BOOT beside')])
    s.box(1370, 100, 400, 'Solder jumpers and links on the board', [
        (None, 'JP1 / JP2: 1 mΩ links feeding relay C from 12 V AUX;'), (None, 'desolder one for a dry (potential-free) contact'),
        (None, 'JP10: ties input COM to GND; cut it for a floating COM')])
    return s


# ------------------------------------------------------------------ outputs and inputs

def outputs():
    s = Svg(1800, 1000, 'Wiring the outputs and the inputs',
            'Outputs J11 / J12: changeover relay, C fed from 12 V AUX through a 5 A fuse. Inputs J10: optocoupler, 9–30 V = on.')

    def term(x, y, title, pins, side='r'):
        s.rect(x, y, 120, 40 + 34 * len(pins), '#eef6ee', '#2e6b3a', 2, 6)
        s.text(x + 60, y - 8, title, 13, 'middle', '#2e6b3a', True)
        out = {}
        for i, p in enumerate(pins):
            yy = y + 30 + 34 * i
            cx = x + 120 if side == 'r' else x
            s.text(x + 12 if side == 'r' else x + 108, yy + 5, p, 13, 'start' if side == 'r' else 'end', INK, True)
            s.add(f'<circle cx="{cx}" cy="{yy}" r="5" fill="#fff" stroke="{INK}" stroke-width="2"/>')
            out[p] = (cx + (5 if side == 'r' else -5), yy)
        return out

    def lamp(x, y, label):
        s.add(f'<circle cx="{x}" cy="{y}" r="18" fill="#fff8d6" stroke="{INK}" stroke-width="2"/>')
        s.line([(x - 12, y - 12), (x + 12, y + 12)], INK, 1.5); s.line([(x - 12, y + 12), (x + 12, y - 12)], INK, 1.5)
        s.text(x, y + 40, label, 12, 'middle', MUTE)

    def gnd(x, y):
        s.line([(x, y), (x, y + 14)]); s.line([(x - 12, y + 14), (x + 12, y + 14)], INK, 2.5)
        s.line([(x - 7, y + 20), (x + 7, y + 20)]); s.line([(x - 3, y + 26), (x + 3, y + 26)])

    # A: direct load
    s.text(60, 120, 'A · One load, switched by the board only', 16, 'start', INK, True)
    t = term(80, 160, 'J11 (or J12)', ['C', 'NO', 'NC'])
    s.line([t['NO'], (400, t['NO'][1]), (400, 252)], COL['orange'], 3)
    lamp(400, 270, '')
    s.text(430, 275, 'load (lamp, pump)', 12.5, 'start', MUTE)
    s.line([(400, 288), (400, 316)], INK, 3); gnd(400, 316)
    s.text(420, 340, 'load − to van ground', 12, 'start', MUTE)
    s.text(80, 370, 'C stays free: the board feeds it.', 12.5, 'start', MUTE)
    s.text(80, 390, 'NC stays free. Firmware: out 1 mode direct.', 12.5, 'start', MUTE)

    # B: two-way with a wall switch
    s.text(640, 120, 'B · Light with its wall switch (two-way / stairway)', 16, 'start', INK, True)
    t = term(660, 160, 'J11 (or J12)', ['C', 'NO', 'NC'])
    sx, sy = 1060, 230
    s.rect(sx - 10, sy - 70, 130, 140, '#fafafa', '#8a97a8', 1.5, 10)
    s.text(sx + 55, sy - 80, 'ON-ON rocker (3 tabs)', 12.5, 'middle', MUTE, True)
    for lab, yy in (('A', sy - 40), ('C', sy), ('B', sy + 40)):
        s.add(f'<circle cx="{sx + 10}" cy="{yy}" r="5" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        s.text(sx + 24, yy + (5 if lab != 'C' else 22), lab + (' (middle)' if lab == 'C' else ''), 13, 'start', INK, True)
    s.line([(sx + 10, sy), (sx + 60, sy - 32)], INK, 3)
    s.line([t['NO'], (980, t['NO'][1]), (980, sy - 40), (sx + 5, sy - 40)], COL['orange'], 3)
    s.line([t['NC'], (1000, t['NC'][1]), (1000, sy + 40), (sx + 5, sy + 40)], COL['blue'], 3)
    s.line([(sx + 15, sy), (sx + 100, sy), (sx + 100, sy + 0)], INK, 3)
    s.line([(sx + 100, sy), (1300, sy)], INK, 3)
    lamp(1318, sy, 'lamp')
    s.line([(1336, sy), (1400, sy), (1400, sy + 40)], INK, 3); gnd(1400, sy + 40)
    s.text(660, 370, 'Replace the round on/off rocker by an ON-ON changeover rocker of the same size. NO → tab A,', 12.5, 'start', MUTE)
    s.text(660, 390, 'NC → tab B, the lamp wire stays on the middle tab. Both the switch and the board then toggle the', 12.5, 'start', MUTE)
    s.text(660, 410, 'light; "output on" is measured on the board. Firmware: out 1 mode twoway.', 12.5, 'start', MUTE)

    # C: dry contact
    s.text(60, 480, 'C · Dry (potential-free) contact', 16, 'start', INK, True)
    s.text(60, 504, 'Desolder link JP1 (Output 1) or JP2 (Output 2): C is then no longer fed from 12 V AUX.', 12.5, 'start', MUTE)
    t = term(80, 540, 'J11 (JP1 removed)', ['C', 'NO', 'NC'])
    s.line([t['C'], (380, t['C'][1])], COL['grey'], 3, outline=True); s.line([t['NO'], (380, t['NO'][1])], COL['grey'], 3, outline=True)
    s.rect(380, t['C'][1] - 20, 200, t['NO'][1] - t['C'][1] + 40, '#fff', '#8a97a8', 1.5, 8)
    s.text(480, (t['C'][1] + t['NO'][1]) / 2 - 4, 'e.g. a heater\'s', 12.5, 'middle')
    s.text(480, (t['C'][1] + t['NO'][1]) / 2 + 14, '"remote on" contact', 12.5, 'middle')
    s.text(80, 720, 'Max 5 A, 30 V DC. The current sense ("output on")', 12.5, 'start', MUTE)
    s.text(80, 740, 'then reads nothing.', 12.5, 'start', MUTE)

    # D: inputs
    s.text(640, 480, 'D · Inputs J10: gas alarm and a switch', 16, 'start', INK, True)
    t = term(1400, 540, 'J10', ['IN3', 'IN2', 'IN1', 'COM'], side='l')
    ax = 680
    s.rect(ax, 545, 240, 90, '#fff', '#8a97a8', 1.5, 8)
    s.text(ax + 12, 569, 'Any on/off contact', 13, 'start', INK, True)
    s.text(ax + 12, 591, 'switch, relay, door contact', 12.5, 'start', MUTE)
    s.line([(ax - 60, 612), (ax + 60, 612)], COL['red'], 3); s.text(ax - 60, 634, '+12 V (fused)', 12, 'start', MUTE)
    s.line([(ax + 60, 612), (ax + 90, 597)], INK, 3)
    s.line([(ax + 100, 612), (1180, 612), (1180, t['IN2'][1]), (1400, t['IN2'][1])], COL['orange'], 3)
    s.rect(ax, 680, 240, 110, '#fff', '#8a97a8', 1.5, 8)
    s.text(ax + 12, 704, 'Karman 3Gas+ gas / CO alarm', 13, 'start', INK, True)
    s.text(ax + 12, 726, 'white "Alarm out": 12 V on alarm', 12.5, 'start', MUTE)
    s.text(ax + 12, 746, 'its own + / − from the 12 V system', 12.5, 'start', MUTE)
    s.line([(ax + 240, 760), (1200, 760), (1200, t['IN1'][1]), (1400, t['IN1'][1])], COL['white'], 3, outline=True)
    s.text(1210, 752, 'white', 12, 'start', MUTE)
    s.text(1400, t['COM'][1] + 58, 'COM: leave free.', 12.5, 'start', MUTE)
    s.text(1400, t['COM'][1] + 78, 'JP10 ties it to GND.', 12.5, 'start', MUTE)
    s.text(640, 840, '9–30 V between an input and COM (= van ground) switches the input on (about 2 mA). The alarm and the', 12.5, 'start', MUTE)
    s.text(640, 860, 'contact must share the van ground. What an input does (alarm, warning, status, active high or low)', 12.5, 'start', MUTE)
    s.text(640, 880, 'is set on the mods page and in the board\'s Inputs tab.', 12.5, 'start', MUTE)
    return s


# ------------------------------------------------------------------ placement plan (io-board.md)

def placement():
    fp = footprints()
    s = Svg(1500, 1260, 'I/O board rev 0.5: placement plan, top view to scale',
            'Board 120 × 140 mm · casing about 130 × 55 × 145 mm · replaces the LT 100 · blocks drawn from the KiCad board')
    S, OX, OY = 6.0, 390, 170
    X = lambda x: OX + (x - 100) * S
    Y = lambda y: OY + (y - 100) * S

    def bounds(refs):
        bs = [fp[r]['box'] for r in refs]
        return (min(b[0] for b in bs), max(100.5, min(b[1] for b in bs)), max(b[2] for b in bs), max(b[3] for b in bs))

    s.rect(X(100), Y(100), 120 * S, 140 * S, '#1f6b3c', '#0f3d22', 3, 10)
    for h in ('H1', 'H2', 'H3', 'H4'):
        x, y = fp[h]['box'][:2]
        s.add(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="11" fill="#fff" stroke="#0f3d22" stroke-width="2"/>')
    blocks = [
        (('U3',), 'ESP32-S3', 'WROOM-1-N8 · antenna at the back', '#d5dbe3'),
        (('K1', 'Q1'), 'Relay 1', '5 A changeover (K1)', '#f2b8b5'),
        (('K2', 'Q2'), 'Relay 2', '5 A changeover (K2)', '#f2b8b5'),
        (('F4', 'F5', 'U11', 'U12', 'U21', 'U22'), 'Fuses + load sense', 'F4 / F5 5 A', '#f6d2c4'),
        (('U5', 'U6', 'U7', 'U8'), 'EBL interface', 'ON / OFF · 12 V on · mains', '#dccff3'),
        (('U71', 'U72', 'U73'), 'Inputs', '3 optocouplers', '#dccff3'),
        (('U60', 'D60', 'D61'), 'LIN', 'TJA1021', '#c9e4f6'),
        (('D1', 'F1', 'U1', 'U2', 'F2', 'Q3', 'D14', 'D2', 'D4', 'D3'), 'Power', 'fuses · TVS · 12→5 V (U1) · 3.3 V', '#f6dcaa'),
        (('U80', 'L80', 'F7', 'Q80', 'Q81'), 'USB-C charger', 'IP6520 PD · F7 4 A', '#fbd79a'),
        (('U90',), 'Tilt', 'LIS3DH', '#fff1a8'),
        (('U91',), 'SHT40', '', '#fbd3e9'),
    ]
    for refs, title, sub, fill in blocks:
        x0, y0, x1, y1 = bounds(refs)
        x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
        s.rect(X(x0), Y(y0), (x1 - x0) * S, (y1 - y0) * S, fill, '#0f3d22', 1.2, 5)
        cx, cy, w, h = (X(x0) + X(x1)) / 2, (Y(y0) + Y(y1)) / 2, (x1 - x0) * S, (y1 - y0) * S
        if w < 40:                                   # tiny part: label beside it
            s.text(X(x0) - 6, cy + 4, title, 12, 'end', '#fff', True)
        elif h > 2 * w and w < 90:                   # tall and narrow: vertical label
            s.text(cx + 5, cy, title, 13, 'middle', INK, True, rot=-90)
        else:
            small = w < 90
            s.text(cx, cy + (4 if not sub or small else -2), title, 11 if small else 14, 'middle', INK, True)
            if sub and not small:
                s.text(cx, cy + 16, sub, 11, 'middle', MUTE)

    conn = {'J1': ('USB-C', 'program'), 'SW1': ('RESET', ''), 'SW2': ('BOOT', ''),
            'J2': ('USB-C', 'tablet'), 'J4': ('ST1', 'EBL'), 'J6': ('ST2', 'fresh'), 'J7': ('ST3', 'grey'),
            'SW3': ('SW3', '12 V'), 'J5': ('J5', 'power'), 'J11': ('J11', 'OUT1'), 'J12': ('J12', 'OUT2'),
            'J8': ('J8', 'Truma'), 'J9': ('J9', 'Truma'), 'J10': ('J10', 'inputs')}
    for ref, (a, b) in conn.items():
        x0, y0, x1, y1 = fp[ref]['box']
        fill = '#7a5a12' if ref == 'J2' else '#9aa0a6' if ref.startswith('SW') else '#3a3f47' if ref in ('J8', 'J9') else '#46b06a' if ref in ('J5', 'J10', 'J11', 'J12') else '#222'
        s.rect(X(x0), Y(y0), (x1 - x0) * S, (y1 - y0) * S, fill, '#111', 1.5, 3)
        cx, cy = (X(x0) + X(x1)) / 2, (Y(y0) + Y(y1)) / 2
        col = '#111' if ref.startswith('SW') else '#fff'
        s.text(cx, cy + (0 if b else 4), a, 12, 'middle', col, True)
        if b:
            s.text(cx, cy + 15, b, 10.5, 'middle', col)
    for ref, col, lab, dx in (('D9', '#4cd964', '12 V on (D9)', -14), ('D5', '#5aa0ff', 'status (D5)', 0)):
        x0, y0, x1, y1 = fp[ref]['box']
        cx, cy = (X(x0) + X(x1)) / 2, (Y(y0) + Y(y1)) / 2
        s.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="{col}" stroke="#111" stroke-width="1.5"/>')
        if dx:
            s.text(cx + dx, cy - 14, lab, 11, 'end', '#fff', True)
        else:
            s.text(cx, cy - 34, lab, 11, 'middle', '#fff', True)

    # edge labels
    s.text(X(160), Y(100) - 16, 'BACK (deep inside, behind the panel): programming USB-C J1, RESET, BOOT', 15, 'middle', MUTE)
    s.text(X(160), Y(240) + 34, '▼ FRONT PLATE: ST1 · ST2 · ST3 (LT 100 plugs), USB-C tablet J2, 12 V button SW3, LEDs ▼', 16, 'middle', '#1f6b3c', True)
    left = [('J11', ['OUT1 C', 'OUT1 NO', 'OUT1 NC']), ('J12', ['OUT2 C', 'OUT2 NO', 'OUT2 NC']),
            ('J5', ['12 V AUX +', 'GND', 'CP plus +', 'GND'])]
    for ref, names in left:
        for i, n in enumerate(names):
            y = fp[ref]['pads'][str(i + 1)][1]
            s.text(X(min(100, fp[ref]['box'][0])) - 12, Y(y) + 5, n, 14, 'end')
    for i, n in enumerate(['COM', 'IN1 gas / CO', 'IN2', 'IN3']):
        s.text(X(220) + 16, Y(fp['J10']['pads'][str(i + 1)][1]) + 5, n, 14)
    s.text(X(220) + 16, Y(155) + 5, '↔ Truma CP plus', 14)
    s.text(X(220) + 16, Y(172) + 5, '↔ heater', 14)
    # dimensions
    s.line([(X(100), Y(240) + 60), (X(220), Y(240) + 60)], INK, 1.2)
    s.text(X(160), Y(240) + 82, '120 mm', 15, 'middle')
    s.line([(X(220) + 210, Y(100)), (X(220) + 210, Y(240))], INK, 1.2)
    s.text(X(220) + 222, Y(170), '140 mm', 15)
    s.text(30, 1195, 'Left edge: the two relay outputs and power (WAGO push-in, 5 mm). Right edge: 3 inputs, Truma J8 / J9 (RJ12, wired 1:1).', 14, 'start', MUTE)
    s.text(30, 1217, 'Leave about 20 cm of slack on the side cables so the casing slides out. The SHT40 sits at the front behind the vent slots.', 14, 'start', MUTE)
    return s


def main():
    from io_board_drawings import render_png
    os.makedirs(OUT, exist_ok=True)
    out = []
    for name, fn in (('install-wiring', wiring), ('install-outputs', outputs), ('placement', placement)):
        path = os.path.join(OUT, name + '.svg')
        open(path, 'w', encoding='utf-8').write(fn().svg('Venus OS mods · I/O board rev 0.5 · tools/installation_drawings.py'))
        out.append((path, path[:-4] + '.png'))
    render_png(out)
    print('written:', ', '.join(os.path.relpath(p, ROOT) for p, _ in out))


if __name__ == '__main__':
    main()
