#!/usr/bin/env python3
"""Easy-to-read schematic drawings of the I/O board, checked against the KiCad netlist.

    python3 tools/io_board_drawings.py

Writes docs/io-extension/io-board/schematic/sheet1-7.svg, and with node + Playwright also sheet1-7.png
and docs/io-extension/io-board-drawings.pdf (one page per sheet).

The KiCad schematic (hardware/io-board/io-board.kicad_sch) is the source of truth. These drawings
show the same circuit grouped by function, with real wires instead of a sea of net labels. Every
wire, ground, supply and flag drawn here names the net it belongs to, and the script stops if the
KiCad netlist disagrees, or if any pin of any part is missing from the drawings.
Needs kicad-cli (KiCad 7 or newer) for the netlist; see tools/schematic_pdf.py.
"""
import json, os, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCH = os.path.join(ROOT, 'hardware/io-board/io-board.kicad_sch')
OUT = os.path.join(ROOT, 'docs/io-extension/io-board/schematic')
REV = '0.5'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ------------------------------------------------------------------ netlist from KiCad

def load_netlist():
    from schematic_pdf import to_kicad7
    tmp = tempfile.mkdtemp()
    for f in ('io-board.kicad_pro', 'sym-lib-table', 'io_board.kicad_sym'):
        shutil.copy(os.path.join(ROOT, 'hardware/io-board', f), tmp)
    sch = os.path.join(tmp, 'io-board.kicad_sch')
    xml = os.path.join(tmp, 'net.xml')
    cmd = ['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', xml, 'io-board.kicad_sch']
    shutil.copy(SCH, sch)
    subprocess.run(cmd, cwd=tmp, capture_output=True)
    if not os.path.exists(xml):
        to_kicad7(SCH, sch)
        subprocess.run(cmd, cwd=tmp, capture_output=True)
    if not os.path.exists(xml):
        sys.exit('kicad-cli could not export the netlist')
    root = ET.parse(xml).getroot()
    parts = {}
    for c in root.iter('comp'):
        parts[c.get('ref')] = {'value': c.findtext('value'), 'pins': {}, 'names': {}, 'fn': {}}
    for n in root.iter('net'):
        name = n.get('name').lstrip('/')
        for nd in n.iter('node'):
            r = nd.get('ref')
            if r in parts:
                parts[r]['pins'][nd.get('pin')] = name
                if nd.get('pinfunction'):
                    parts[r]['names'][nd.get('pinfunction')] = nd.get('pin')
                    parts[r]['fn'][nd.get('pin')] = nd.get('pinfunction')
    shutil.rmtree(tmp)
    return parts

NET = load_netlist()
USED = set()          # (ref, pin) drawn somewhere
ERRORS = []

def netof(ref, pin):
    return NET[ref]['pins'][pin]

def check(ref, pin, net):
    USED.add((ref, pin))
    got = netof(ref, pin)
    if got != net:
        ERRORS.append(f'{ref} pin {pin}: drawn on {net}, KiCad has {got}')

def val(ref):
    return NET[ref]['value']

# ------------------------------------------------------------------ drawing

INK, BLUE, GREEN, MUTE, FILL = '#1a1a1a', '#0b5394', '#1f6b3b', '#555', '#fff8e1'

class Sheet:
    def __init__(self, no, title, sub, w=1700, h=1150):
        self.no, self.title, self.sub, self.w, self.h = no, title, sub, w, h
        self.el = []
        self.pins = {}          # 'R12.1' -> (x, y)

    # --- low level
    def add(self, s): self.el.append(s)
    def line(self, x1, y1, x2, y2, w=2, c=INK):
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}"/>')
    def poly(self, pts, w=2, c=INK, fill='none'):
        p = ' '.join(f'{x},{y}' for x, y in pts)
        self.add(f'<polyline points="{p}" fill="{fill}" stroke="{c}" stroke-width="{w}" stroke-linejoin="round"/>')
    def text(self, x, y, s, size=12, anchor='start', c=INK, bold=False, italic=False):
        fw = ' font-weight="700"' if bold else ''
        fs = ' font-style="italic"' if italic else ''
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{c}"{fw}{fs}>{escape(str(s))}</text>')
    def heading(self, x, y, s):
        self.text(x, y, s, 17, bold=True)
    def note(self, x, y, s, size=13):
        for i, ln in enumerate(s.split('\n')):
            self.text(x, y + i * 19, ln, size, c=MUTE)
    def dot(self, p):
        self.add(f'<circle cx="{p[0]}" cy="{p[1]}" r="4" fill="{INK}"/>')

    # --- pins and nets
    def P(self, key):
        return self.pins[key] if isinstance(key, str) else key

    def wire(self, net, *pts, dots=()):
        """Polyline through points or pin keys ('R12.1'); pin keys are checked against net."""
        xy = []
        for p in pts:
            if isinstance(p, str):
                ref, pin = p.split('.')
                check(ref, pin, net)
                xy.append(self.pins[p])
            else:
                xy.append(p)
        self.poly(xy)
        for d in dots:
            self.dot(self.P(d))

    def gnd(self, key, d=(0, 22)):
        """Ground symbol below (or offset d from) a pin."""
        x, y = self._pin(key, 'GND')
        gx, gy = x + d[0], y + d[1]
        self.poly([(x, y), (gx, y), (gx, gy)] if d[0] else [(x, y), (gx, gy)])
        self.line(gx - 13, gy, gx + 13, gy, 2.5)
        self.line(gx - 8, gy + 5, gx + 8, gy + 5, 2)
        self.line(gx - 3, gy + 10, gx + 3, gy + 10, 2)

    def supply(self, key, net, d=(0, -22)):
        x, y = self._pin(key, net)
        sx, sy = x + d[0], y + d[1]
        self.poly([(x, y), (sx, y), (sx, sy)] if d[0] else [(x, y), (sx, sy)])
        self.line(sx - 12, sy, sx + 12, sy, 2.5)
        self.text(sx, sy - 7, net, 12, 'middle', bold=True)

    def flag(self, key, net, label=None, side='r', length=24):
        """Net flag (pentagon) at a pin; side = where the flag sits relative to the pin."""
        x, y = self._pin(key, net)
        label = label or net
        wdt = 18 + 8.0 * len(label)
        if side == 'r':
            fx = x + length; self.line(x, y, fx, y)
            pts = [(fx, y), (fx + 10, y - 11), (fx + wdt, y - 11), (fx + wdt, y + 11), (fx + 10, y + 11), (fx, y)]
            tx = fx + 12
        elif side == 'l':
            fx = x - length; self.line(x, y, fx, y)
            pts = [(fx, y), (fx - 10, y - 11), (fx - wdt, y - 11), (fx - wdt, y + 11), (fx - 10, y + 11), (fx, y)]
            tx = fx - wdt + 4
        elif side == 'u':
            fy = y - length; self.line(x, y, x, fy)
            pts = [(x, fy), (x - 11, fy - 10), (x - 11, fy - 10 - wdt), (x + 11, fy - 10 - wdt), (x + 11, fy - 10), (x, fy)]
            self.add(f'<polygon points="{" ".join(f"{a},{b}" for a, b in pts)}" fill="#e8f0fb" stroke="{BLUE}" stroke-width="1.5"/>')
            self.add(f'<text x="{x + 4}" y="{fy - 14}" font-size="12" fill="{BLUE}" font-weight="700" transform="rotate(-90 {x + 4} {fy - 14})">{escape(label)}</text>')
            return
        else:  # 'd'
            fy = y + length; self.line(x, y, x, fy)
            pts = [(x, fy), (x - 11, fy + 10), (x - 11, fy + 10 + wdt), (x + 11, fy + 10 + wdt), (x + 11, fy + 10), (x, fy)]
            self.add(f'<polygon points="{" ".join(f"{a},{b}" for a, b in pts)}" fill="#e8f0fb" stroke="{BLUE}" stroke-width="1.5"/>')
            self.add(f'<text x="{x + 4}" y="{fy + 14}" font-size="12" fill="{BLUE}" font-weight="700" transform="rotate(90 {x + 4} {fy + 14})">{escape(label)}</text>')
            return
        self.add(f'<polygon points="{" ".join(f"{a},{b}" for a, b in pts)}" fill="#e8f0fb" stroke="{BLUE}" stroke-width="1.5"/>')
        self.text(tx, y + 4, label, 12, c=BLUE, bold=True)

    def _pin(self, key, net):
        if isinstance(key, str):
            ref, pin = key.split('.')
            if net is not None:
                check(ref, pin, net)
            return self.pins[key]
        return key

    # --- two-pin parts: pin 1 at a, pin 2 at b (axis aligned)
    def two(self, kind, ref, a, b, value=None, lab='auto', body=36):
        x1, y1 = a; x2, y2 = b
        self.pins[f'{ref}.1'] = a; self.pins[f'{ref}.2'] = b
        horiz = y1 == y2
        L = abs(x2 - x1) if horiz else abs(y2 - y1)
        sgn = (1 if (x2 > x1 if horiz else y2 > y1) else -1)
        mid = ((x1 + x2) / 2, (y1 + y2) / 2)
        h = body / 2
        # leads
        if horiz:
            self.line(x1, y1, mid[0] - sgn * h, y1); self.line(mid[0] + sgn * h, y1, x2, y1)
        else:
            self.line(x1, y1, x1, mid[1] - sgn * h); self.line(x1, mid[1] + sgn * h, x1, y2)
        # local frame: u along a->b, v across
        def T(u, v):
            return (mid[0] + sgn * u, mid[1] + v) if horiz else (mid[0] + v, mid[1] + sgn * u)
        def seg(u1, v1, u2, v2, w=2):
            p, q = T(u1, v1), T(u2, v2); self.line(p[0], p[1], q[0], q[1], w)
        def pg(pts, fill='none', w=2):
            self.add(f'<polygon points="{" ".join("%s,%s" % T(u, v) for u, v in pts)}" fill="{fill}" stroke="{INK}" stroke-width="{w}"/>')
        k = kind
        if k in ('R', 'F', 'PTC', 'LINK'):
            pg([(-h, -7), (h, -7), (h, 7), (-h, 7)], '#fff')
            if k == 'F': seg(-h, 0, h, 0, 1.5)
            if k == 'PTC': seg(-h + 4, 9, h - 4, -9, 1.5)
            if k == 'LINK': pg([(-h, -7), (h, -7), (h, 7), (-h, 7)], '#ddd')
        elif k in ('C', 'CP'):
            seg(-h, 0, -4, 0); seg(4, 0, h, 0)
            seg(-4, -13, -4, 13, 3); seg(4, -13, 4, 13, 3)
            if k == 'CP':
                pp = T(-12, -14); self.text(pp[0], pp[1], '+', 13, 'middle', bold=True)
        elif k in ('D', 'Z', 'LED', 'TVS', 'ESD'):
            # pin 1 = cathode (a), pin 2 = anode (b): arrow points from b to a, i.e. towards -u
            seg(-h, 0, -9, 0); seg(9, 0, h, 0)
            pg([(9, -10), (9, 10), (-9, 0)], '#fff')
            seg(-9, -10, -9, 10, 2.5)
            if k in ('Z', 'TVS', 'ESD'):
                seg(-9, -10, -4, -13, 2); seg(-9, 10, -14, 13, 2)
            if k == 'LED':
                for o in (0, 7):
                    p, q = T(-2 + o, -13), T(6 + o, -21)
                    self.line(p[0], p[1], q[0], q[1], 1.5)
                    self.add(f'<circle cx="{q[0]}" cy="{q[1]}" r="2" fill="{INK}"/>')
        elif k == 'L':
            for i in range(4):
                p = T(-h + 4 + i * 8 + 4, 0)
                self.add(f'<path d="M{T(-h + 4 + i * 8, 0)[0]},{T(-h + 4 + i * 8, 0)[1]} A4,4 0 0 1 {T(-h + 12 + i * 8, 0)[0]},{T(-h + 12 + i * 8, 0)[1]}" fill="none" stroke="{INK}" stroke-width="2"/>')
            seg(-h, 0, -h + 4, 0); seg(h - 4, 0, h, 0)
        elif k == 'SW':
            seg(-h, 0, -10, 0); seg(10, 0, h, 0)
            self.dot(T(-10, 0)); self.dot(T(10, 0))
            seg(-10, 0, 10, -12, 2)
            seg(0, -6, 0, -18, 2); seg(-6, -18, 6, -18, 2)
        elif k == 'TIE':
            seg(-h, 0, h, 0, 4)
        # labels
        value = val(ref) if value is None else value
        if lab == 'auto':
            lab = 'tb' if horiz else 'r'
        if lab == 'tb':
            self.text(mid[0], mid[1] - 16, ref, 11, 'middle', MUTE)
            self.text(mid[0], mid[1] + 27, value, 12, 'middle', bold=True)
        elif lab == 'r':
            self.text(mid[0] + 20, mid[1] - 3, ref, 11, c=MUTE)
            self.text(mid[0] + 20, mid[1] + 12, value, 12, bold=True)
        elif lab == 't':
            self.text(mid[0], mid[1] - 16, f'{ref} {value}', 12, 'middle', bold=True)
        elif lab == 'b':
            self.text(mid[0], mid[1] + 27, f'{ref} {value}', 12, 'middle', bold=True)
        elif lab == 'l':
            self.text(mid[0] - 20, mid[1] - 3, ref, 11, 'end', MUTE)
            self.text(mid[0] - 20, mid[1] + 12, value, 12, 'end', bold=True)

    # --- transistors: (x, y) = channel centre; gate on the left
    def mos(self, ref, x, y, ch='n', mirror=False, label_side='r'):
        s = -1 if mirror else 1
        names = NET[ref]['names']
        g, d, src = names['G'], names['D'], names['S']
        top, bot = (d, src) if ch == 'n' else (src, d)
        gx = x - s * 30
        self.line(gx, y, x - s * 8, y)
        self.line(x - s * 8, y - 14, x - s * 8, y + 14, 2.5)
        for o in (-12, 0, 12):
            self.line(x - s * 2, y + o - 5, x - s * 2, y + o + 5, 2.5)
        self.line(x - s * 2, y - 12, x + s * 12, y - 12); self.line(x + s * 12, y - 12, x + s * 12, y - 30)
        self.line(x - s * 2, y + 12, x + s * 12, y + 12); self.line(x + s * 12, y + 12, x + s * 12, y + 30)
        self.line(x - s * 2, y, x + s * 12, y); self.line(x + s * 12, y, x + s * 12, y + 12)
        if ch == 'n':
            self.add(f'<polygon points="{x - s * 2},{y} {x + s * 6},{y - 4} {x + s * 6},{y + 4}" fill="{INK}"/>')
        else:
            self.add(f'<polygon points="{x + s * 8},{y} {x},{y - 4} {x},{y + 4}" fill="{INK}"/>')
        self.add(f'<circle cx="{x + s * 2}" cy="{y}" r="22" fill="none" stroke="{INK}" stroke-width="1.5"/>')
        self.pins[f'{ref}.{g}'] = (gx, y)
        self.pins[f'{ref}.{top}'] = (x + s * 12, y - 30)
        self.pins[f'{ref}.{bot}'] = (x + s * 12, y + 30)
        tx = x + s * 30 if s > 0 else x - 34
        anc = 'start' if s > 0 else 'end'
        if label_side == 'l':
            tx, anc = x - s * 40, ('end' if s > 0 else 'start')
        self.text(tx, y - 2, ref, 11, anc, MUTE)
        self.text(tx, y + 13, val(ref), 12, anc, bold=True)

    # --- boxes: pins = [(side, offset, pin, label)]; side l/r/t/b; offset along the side
    def box(self, ref, x, y, w, h, title, sub=None, pins=(), fill=FILL, lead=22, stroke=INK, ref_in=True):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2.5" rx="3"/>')
        if title:
            ty = y + h / 2 + (0 if sub else 5)
            self.text(x + w / 2, ty, title, 14, 'middle', bold=True)
            if sub:
                self.text(x + w / 2, ty + 18, sub, 11, 'middle', MUTE)
        for side, off, pin, label in pins:
            if side == 'l':
                p, q, tx, ty, anc = (x, y + off), (x - lead, y + off), x + 6, y + off + 4, 'start'
            elif side == 'r':
                p, q, tx, ty, anc = (x + w, y + off), (x + w + lead, y + off), x + w - 6, y + off + 4, 'end'
            elif side == 't':
                p, q, tx, ty, anc = (x + off, y), (x + off, y - lead), x + off, y + 15, 'middle'
            else:
                p, q, tx, ty, anc = (x + off, y + h), (x + off, y + h + lead), x + off, y + h - 7, 'middle'
            self.line(p[0], p[1], q[0], q[1])
            if label:
                self.text(tx, ty, label, 11, anc)
            if pin is not None:
                self.pins[f'{ref}.{pin}'] = q
                if side in 'lr':
                    self.text((p[0] + q[0]) / 2, p[1] - 4, pin, 9, 'middle', '#b00')
                else:
                    self.text(p[0] + 4, (p[1] + q[1]) / 2 + 3, pin, 9, 'start', '#b00')

    def conn(self, ref, x, y, title, rows, side='r', w=190, pitch=34):
        """Connector drawn as a green box with one pin per row: rows = [(pin, text)]."""
        h = pitch * len(rows) + 14
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#eef6ee" stroke="{GREEN}" stroke-width="2.5" rx="4"/>')
        self.text(x + w / 2, y - 8, title, 13, 'middle', GREEN, bold=True)
        for i, (pin, t) in enumerate(rows):
            yy = y + 24 + i * pitch
            if side == 'r':
                self.line(x + w, yy, x + w + 22, yy); self.pins[f'{ref}.{pin}'] = (x + w + 22, yy)
                self.text(x + 8, yy + 4, f'{pin}  {t}', 12)
            else:
                self.line(x, yy, x - 22, yy); self.pins[f'{ref}.{pin}'] = (x - 22, yy)
                self.text(x + w - 8, yy + 4, f'{t}  {pin}', 12, 'end')

    def svg(self):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" font-family="Helvetica, Arial, sans-serif">'
                f'<rect width="{self.w}" height="{self.h}" fill="#fff"/>'
                f'<rect x="10" y="10" width="{self.w - 20}" height="{self.h - 20}" fill="none" stroke="#999" stroke-width="2"/>')
        tb = (f'<rect x="{self.w - 610}" y="{self.h - 80}" width="600" height="70" fill="#f7f7f7" stroke="#999"/>'
              f'<text x="{self.w - 600}" y="{self.h - 52}" font-size="15" font-weight="700">I/O board rev {REV} · {self.no} · {escape(self.title)}</text>'
              f'<text x="{self.w - 600}" y="{self.h - 28}" font-size="12" fill="#555">Sheet {self.no}/7 · drawn from the KiCad netlist (tools/io_board_drawings.py)</text>')
        top = (f'<text x="30" y="46" font-size="24" font-weight="700">{self.no} · {escape(self.title)}</text>'
               f'<text x="30" y="72" font-size="14" fill="#555">{escape(self.sub)}</text>')
        return head + top + ''.join(self.el) + tb + '</svg>'

SHEETS = []
def sheet(fn):
    SHEETS.append(fn)
    return fn

# ------------------------------------------------------------------ shared blocks

def photomos(s, ref, x, y, sub):
    s.box(ref, x, y, 150, 80, 'AQY212EH', f'{ref} {sub}',
          [('l', 22, '1', 'LED+'), ('l', 58, '2', 'LED−'), ('r', 22, '4', 'S1'), ('r', 58, '3', 'S2')])

def pc817(s, ref, x, y):
    s.box(ref, x, y, 140, 80, 'PC817', ref,
          [('l', 22, '1', 'A'), ('l', 58, '2', 'K'), ('r', 22, '4', 'C'), ('r', 58, '3', 'E')])

def gpio(net):
    """'GPIO37 EBL_12V_SENSE' for a net on the ESP32, from the netlist."""
    for pin, n in NET['U3']['pins'].items():
        if n == net:
            for name, p in NET['U3']['names'].items():
                if p == pin and name.startswith('IO'):
                    return f'GPIO{name[2:]} {net}'
    return net

# ------------------------------------------------------------------ sheet 3

@sheet
def sheet3():
    s = Sheet(3, 'EBL 119 interface and the front toggle button',
              'Replaces the LT 100 on ST1: ON/OFF from the ESP32 and from one front toggle button, "12 V on" and mains inputs, front LED')
    # ST1
    s.conn('J4', 60, 120, 'ST1 (EBL 119) · J4', [('2', 'ON (green)'), ('1', 'OFF (yellow)'), ('3', '12 V on (white)'),
                                                 ('4', 'mains (pink)'), ('6', '+12 V (blue)'), ('5', 'GND (brown)')])
    s.flag('J4.2', 'EBL_ON'); s.flag('J4.1', 'EBL_OFF'); s.flag('J4.3', 'EBL_12V'); s.flag('J4.4', 'EBL_MAINS')
    s.gnd('J4.5', (30, 16)); s.flag('J4.6', 'ST1_12V', 'ST1_12V → sheet 1')

    for i, (ref, r, d, drv, out, tgl, y, what) in enumerate([
            ('U5', 'R10', 'D120', 'EBL_ON_DRV', 'EBL_ON', 'TGL_ON', 420, 'EBL ON: pulse ST1.2 (green) to GND, 300 ms, like the LT 100 button'),
            ('U6', 'R11', 'D121', 'EBL_OFF_DRV', 'EBL_OFF', 'TGL_OFF', 610, 'EBL OFF: pulse ST1.1 (yellow) to GND, 300 ms')]):
        s.heading(60, y - 45, what)
        s.two('R', r, (230, y), (290, y))
        s.flag(f'{r}.1', drv, gpio(drv), 'l', 20)
        photomos(s, ref, 380, y - 22, 'photoMOS')
        led = f'{ref}_LED'
        s.wire(led, f'{r}.2', f'{ref}.1', dots=[(320, y)])
        s.two('D', d, (320, y + 40), (320, y + 100), lab='l')
        s.wire(led, (320, y), f'{d}.1')
        s.flag(f'{d}.2', tgl, f'{tgl} (toggle button)', 'l', 20)
        s.gnd(f'{ref}.2'); s.gnd(f'{ref}.3')
        s.flag(f'{ref}.4', out)

    # 12 V on and mains inputs
    for ref, r, z, pull, inp, sense, y, title, nt in [
            ('U7', 'R12', 'D7', 'R15', 'EBL_12V', 'EBL_12V_SENSE', 140, '"12 V on" (white)',
             'on above ≈ 6 V: the ≈ 2 V the EBL leaves on the wire when off reads as off'),
            ('U8', 'R13', 'D8', 'R16', 'EBL_MAINS', 'EBL_MAINS_SENSE', 350, 'Mains present (pink)',
             '≈ 8 V with shore power → on (threshold ≈ 4 V)')]:
        s.heading(880, y - 45, title)
        s.two('R', r, (940, y), (1000, y)); s.flag(f'{r}.1', inp, side='l', length=20)
        s.two('Z', z, (1040, y), (1100, y))
        s.wire(f'N_{"12V" if ref == "U7" else "MAINS"}_Z', f'{r}.2', f'{z}.1')
        pc817(s, ref, 1170, y - 22)
        s.wire(f'N_{"12V" if ref == "U7" else "MAINS"}_A', f'{z}.2', f'{ref}.1')
        s.gnd(f'{ref}.2'); s.gnd(f'{ref}.3')
        s.two('R', pull, (1380, y - 70), (1380, y - 10))
        s.supply(f'{pull}.1', '+3V3', (0, -10))
        s.wire(sense, f'{ref}.4', (1380, y), f'{pull}.2', dots=[(1380, y)])
        s.flag((1380, y), None, gpio(sense), 'r', 40)
        s.note(880, y + 80, nt)

    # front LED
    s.heading(880, 545, 'Front plate: green "12 V on" LED, straight from the EBL wire')
    s.two('R', 'R14', (940, 590), (1000, 590)); s.flag('R14.1', 'EBL_12V', side='l', length=20)
    s.two('LED', 'D9', (1100, 590), (1040, 590), 'green', lab='b')
    s.wire('N_LED12', 'R14.2', 'D9.2'); s.gnd('D9.1', (20, 18))
    s.note(880, 640, 'Lights whenever the EBL reports 12 V on, even with the ESP32 off.')

    # toggle circuit
    s.heading(60, 735, 'Front plate: one 12 V on/off toggle button SW3 (works with the ESP32 off)')
    s.two('R', 'R120', (120, 775), (120, 830), lab='l'); s.supply('R120.1', '+5V', (0, -8))
    s.two('SW', 'SW3', (120, 870), (120, 930), lab='l'); s.gnd('SW3.2')
    s.wire('EBL_BTN', 'R120.2', 'SW3.1', dots=[(120, 830)])
    s.two('C', 'C120', (170, 830), (230, 830))
    s.wire('EBL_BTN', (120, 830), 'C120.1')
    s.two('R', 'R121', (265, 775), (265, 830), lab='l'); s.supply('R121.1', '+5V', (0, -8))
    s.mos('Q120', 330, 830, 'p')
    s.wire('TGL_G', 'C120.2', 'R121.2', 'Q120.1', dots=[(265, 830)])
    s.supply('Q120.2', '+5V', (0, -10))
    s.two('R', 'R122', (380, 900), (440, 900))
    s.two('R', 'R123', (380, 1000), (440, 1000))
    s.wire('TGL_P', 'Q120.3', (342, 1000), 'R123.1')
    s.wire('TGL_P', (342, 900), 'R122.1'); s.dot((342, 900))
    s.mos('Q121', 532, 930, 'n', mirror=True)
    s.mos('Q122', 532, 1030, 'n', mirror=True)
    s.wire('TGL_ON', 'R122.2', 'Q121.3', dots=[(480, 900)])
    s.wire('TGL_ON', (480, 900), (480, 862)); s.flag((480, 862), None, 'TGL_ON → D120 (ON)', 'r', 14)
    s.wire('TGL_OFF', 'R123.2', 'Q122.3', dots=[(480, 1000)])
    s.wire('TGL_OFF', (480, 1000), (480, 1075)); s.flag((480, 1075), None, 'TGL_OFF → D121 (OFF)', 'l', 14)
    s.gnd('Q121.2', (0, 14)); s.gnd('Q122.2', (0, 14))
    s.mos('Q123', 900, 960, 'n')
    s.two('R', 'R125', (980, 870), (980, 930)); s.supply('R125.1', '+3V3', (0, -8))
    s.wire('TGL_VETO_ON', 'Q121.1', 'Q123.3', 'R125.2', dots=['Q123.3'])
    s.gnd('Q123.2', (0, 14))
    s.two('R', 'R124', (960, 1030), (900, 1030), lab='tb')
    s.wire('TGL_DLY', 'Q122.1', (840, 1030), (840, 960), 'Q123.1', dots=[(840, 1030), (800, 1030)])
    s.wire('TGL_DLY', (840, 1030), 'R124.2')
    s.two('C', 'C121', (800, 1050), (800, 1090), lab='l'); s.wire('TGL_DLY', (800, 1030), 'C121.1')
    s.gnd('C121.2', (0, 10))
    s.flag('R124.1', 'EBL_12V_SENSE', 'EBL_12V_SENSE (U7, GPIO37)', 'r', 20)
    s.note(1080, 770, 'How it works\n'
           '• A press pulls EBL_BTN low; C120 passes the edge to Q120\'s gate, so Q120 conducts\n'
           '   for about 0.3–0.75 s (C120 × R121), however long the button is held.\n'
           '• The pulse goes through R122 / D120 to the ON photoMOS, or R123 / D121 to OFF.\n'
           '• "12 V on" (U7 output, low = on) picks the path through R124 / C121 (≈ 10 s):\n'
           '   12 V on  → TGL_DLY low → Q122 off (OFF free), Q123 off → Q121 on (ON shorted)\n'
           '   12 V off → TGL_DLY high → Q122 on (OFF shorted), Q123 on → Q121 off (ON free)\n'
           '• Wait about 15 s between presses: until C121 has followed the new state,\n'
           '   a second press repeats the same command and does nothing.\n'
           '• The ESP32 drives the same photoMOS relays through R10 / R11.', 13)
    return s

# ------------------------------------------------------------------ sheet 1

@sheet
def sheet1():
    s = Sheet(1, 'Power', 'ST1 and 12 V AUX in, fuses, reverse-polarity MOSFET, OR-ing diodes, transient clamps, 12 → 5 V module, 3.3 V LDO, battery voltage')
    s.heading(60, 125, 'Electronics supply from the EBL cable (ST1 pin 6, blue)')
    y = 180
    s.two('PTC', 'F1', (250, y), (310, y))
    s.two('D', 'D1', (420, y), (360, y))
    s.wire('ST1_12V', (160, y), 'F1.1', dots=[(190, y)]); s.flag((160, y), None, 'ST1_12V (ST1.6)', 'l', 0)
    s.wire('ST1_12V_F', 'F1.2', 'D1.2')
    s.two('R', 'R1', (190, 215), (190, 275), lab='r')
    s.wire('ST1_12V', (190, y), 'R1.1')
    s.two('R', 'R2', (190, 325), (190, 385), lab='l'); s.gnd('R2.2')
    s.two('C', 'C4', (270, 325), (270, 385), lab='r'); s.gnd('C4.2')
    s.wire('VBAT_SENSE', 'R1.2', (190, 300), 'R2.1', dots=[(190, 300)])
    s.wire('VBAT_SENSE', (190, 300), (270, 300), 'C4.1', dots=[(270, 300)])
    s.wire('VBAT_SENSE', (270, 300), (330, 300)); s.flag((330, 300), None, gpio('VBAT_SENSE'), 'r', 0)
    s.note(60, 440, 'Battery voltage: 100 k / 22 k → 0–18 V reads 0–3.25 V on GPIO10,\nmeasured before the fuse and the diode (the EBL\'s +12 V itself).')

    # V12_SYS bus
    s.wire('V12_SYS', 'D1.1', (1015, y))
    s.text(560, y - 10, 'V12_SYS', 13, 'middle', BLUE, bold=True)
    s.two('TVS', 'D4', (720, 215), (720, 275), lab='r'); s.gnd('D4.2'); s.wire('V12_SYS', (720, y), 'D4.1', dots=[(720, y)])
    s.two('CP', 'C1', (800, 215), (800, 275), lab='r'); s.gnd('C1.2'); s.wire('V12_SYS', (800, y), 'C1.1', dots=[(800, y)])
    s.box('U1', 880, 150, 140, 90, 'TSR 1-2450', 'U1 12 → 5 V, 1 A',
          [('l', 30, '1', 'Vin'), ('r', 30, '3', 'Vout'), ('b', 70, '2', 'GND')], lead=0)
    s.wire('V12_SYS', (860, y), 'U1.1')
    s.gnd('U1.2')
    # +5V
    s.wire('+5V', 'U1.3', (1210, y))
    s.text(1065, y - 10, '+5V', 13, 'middle', BLUE, bold=True)
    s.two('CP', 'C9', (1060, 215), (1060, 275), lab='r'); s.gnd('C9.2'); s.wire('+5V', (1060, y), 'C9.1', dots=[(1060, y)])
    s.two('CP', 'C2', (1130, 215), (1130, 275), lab='r'); s.gnd('C2.2'); s.wire('+5V', (1130, y), 'C2.1', dots=[(1130, y)])
    s.box('U2', 1260, 150, 150, 90, 'AP7361C-33E', 'U2 LDO 3.3 V, 1 A',
          [('l', 30, '1', 'VI'), ('r', 30, '3', 'VO'), ('b', 75, '2', 'GND')], lead=0)
    s.wire('+5V', (1210, y), 'U2.1'); s.gnd('U2.2')
    s.wire('+3V3', 'U2.3', (1600, y))
    s.text(1520, y - 10, '+3V3', 13, 'middle', BLUE, bold=True)
    s.two('CP', 'C3', (1480, 215), (1480, 275), lab='r'); s.gnd('C3.2'); s.wire('+3V3', (1480, y), 'C3.1', dots=[(1480, y)])
    s.note(1260, 330, '+5V: pressure sensor (F3), comparators, status LED, toggle circuit\n+3V3: ESP32, sensors, pull-ups')
    # D3 from USB VBUS (bench work from the programming port)
    s.heading(1100, 420, 'USB power for bench work (programming port J1)')
    s.two('D', 'D3', (1360, 470), (1300, 470), lab='tb')
    s.flag('D3.2', 'VBUS_PROG', 'VBUS_PROG (J1, sheet 2)', 'l', 20)
    s.wire('+5V', 'D3.1', (1400, 470))
    s.line(1400, 470, 1400, 450); s.line(1388, 450, 1412, 450, 2.5); s.text(1400, 442, '+5V', 12, 'middle', bold=True)
    s.note(1100, 530, 'With only USB plugged in, the board runs from\nthe USB 5 V (minus about 0.4 V).')

    # 12 V AUX
    s.heading(60, 535, '12 V AUX (J5 pin 1)')
    s.conn('J5', 60, 580, 'J5 · WAGO 2604-1104', [('1', 'AUX+ (Spare 4)'), ('2', 'GND'), ('3', 'CP+ (CP plus 12 V)'), ('4', 'GND')], w=200)
    s.gnd('J5.2', (24, 12)); s.gnd('J5.4', (24, 12))
    s.flag('J5.3', 'TRUMA_12V', 'TRUMA_12V ← F6 (sheet 6)', 'r', 20)
    s.two('F', 'F2', (310, 604), (370, 604))
    s.wire('V12_AUX_IN', 'J5.1', 'F2.1')
    s.mos('Q3', 474, 574, 'p', mirror=True)
    s.wire('V12_AUX_F', 'F2.2', 'Q3.2')
    s.wire('V12_AUX', 'Q3.3', (462, 500), (900, 500))
    s.text(830, 492, 'V12_AUX', 13, 'middle', BLUE, bold=True)
    s.two('Z', 'D13', (530, 500), (530, 545), lab='r')
    s.two('R', 'R7', (530, 600), (530, 660), lab='r'); s.gnd('R7.2')
    s.wire('Q3_G', 'Q3.1', (530, 574), 'D13.2', dots=[(530, 574)])
    s.wire('Q3_G', (530, 574), 'R7.1')
    s.wire('V12_AUX', (530, 500), 'D13.1', dots=[(530, 500)])
    s.two('TVS', 'D14', (640, 530), (640, 590), lab='r'); s.gnd('D14.2'); s.wire('V12_AUX', (640, 500), 'D14.1', dots=[(640, 500)])
    s.two('D', 'D2', (720, 340), (720, 420), lab='r')
    s.wire('V12_AUX', (720, 500), 'D2.2', dots=[(720, 500)])
    s.wire('V12_SYS', 'D2.1', (720, y))
    s.flag((900, 500), None, 'V12_AUX → sheets 5, 6, 7', 'r', 0)
    s.note(60, 790, 'Reverse polarity: Q3 (P-MOSFET) only conducts when AUX+ is positive; D13 limits its gate to 12 V, R7 turns it on.\n'
           'D14 (SMBJ15A) clamps transients on V12_AUX at 24.4 V, below the 26 V of the current-sense amplifiers.\n'
           'D1 / D2 pick whichever input has power for the electronics (V12_SYS); D4 (SMBJ18A) clamps V12_SYS at 29.2 V.\n'
           'Heavy loads only run from V12_AUX, so ST1 (blue) stays an accurate battery measurement.')
    return s

# ------------------------------------------------------------------ sheet 2

@sheet
def sheet2():
    s = Sheet(2, 'ESP32-S3, USB-C programming, status LED',
              'Module ESP32-S3-WROOM-1-N8 with every pin, reset and boot, programming USB-C J1 with ESD protection, RGB status LED')
    u = NET['U3']
    order = sorted(u['pins'], key=int)
    left = [p for p in order if int(p) <= 20]
    right = [p for p in order if int(p) > 20]
    pitch = 38
    x, y, w = 720, 130, 260
    h = pitch * max(len(left), len(right)) + 20
    name = u['fn']
    s.box('U3', x, y, w, h, 'ESP32-S3', 'U3 WROOM-1-N8',
          [('l', 30 + i * pitch, p, name.get(p, p)) for i, p in enumerate(left)] +
          [('r', 30 + i * pitch, p, name.get(p, p)) for i, p in enumerate(right)], lead=24)
    for p in order:
        n = u['pins'][p]
        key = f'U3.{p}'
        side = 'l' if p in left else 'r'
        if n.startswith('unconnected'):
            USED.add(('U3', p)); qx, qy = s.pins[key]
            s.line(qx - 6, qy - 6, qx + 6, qy + 6, 2, '#b00'); s.line(qx - 6, qy + 6, qx + 6, qy - 6, 2, '#b00')
        elif n == 'GND':
            s.gnd(key, (-30 if side == 'l' else 30, 14))
        elif n == '+3V3':
            s.flag(key, '+3V3', '+3V3', side, 10)
        else:
            s.flag(key, n, n, side, 10)
    # EN / reset
    s.heading(60, 125, 'Reset (EN) and boot')
    s.two('R', 'R3', (130, 160), (130, 220), lab='l'); s.supply('R3.1', '+3V3', (0, -8))
    s.two('C', 'C7', (130, 260), (130, 310), lab='l'); s.gnd('C7.2')
    s.two('SW', 'SW1', (230, 260), (230, 320), 'RESET', lab='r'); s.gnd('SW1.2')
    s.wire('EN', 'R3.2', 'C7.1', dots=[(130, 240)]); s.wire('EN', (130, 240), (230, 240), 'SW1.1', dots=[(230, 240)])
    s.wire('EN', (230, 240), (300, 240)); s.flag((300, 240), None, 'EN', 'r', 0)
    s.two('SW', 'SW2', (230, 420), (230, 480), 'BOOT', lab='r'); s.gnd('SW2.2')
    s.wire('BOOT', 'SW2.1', (230, 390), (300, 390)); s.flag((300, 390), None, 'BOOT (GPIO0)', 'r', 0)
    s.note(60, 540, 'EN: 10 k / 1 µF start delay. GPIO0 has the ESP32\'s\nown pull-up; BOOT also turns the own Wi-Fi on.')
    s.heading(60, 600, 'Supply decoupling at the module')
    for i, c in enumerate(['C5', 'C6']):
        cx = 110 + i * 110
        s.two('C', c, (cx, 650), (cx, 700), lab='r'); s.supply(f'{c}.1', '+3V3', (0, -8)); s.gnd(f'{c}.2')
    # USB-C J1
    pins_j1 = ['A4', 'A9', 'B4', 'B9', 'A5', 'B5', 'A6', 'B6', 'A7', 'B7', 'A8', 'B8', 'A1', 'A12', 'B1', 'B12', 'SH']
    lbl = {'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS', 'A5': 'CC1', 'B5': 'CC2', 'A6': 'D+', 'B6': 'D+',
           'A7': 'D−', 'B7': 'D−', 'A8': 'SBU1', 'B8': 'SBU2', 'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'SH': 'shield'}
    jx, jy, jp = 1420, 130, 30
    s.box('J1', jx, jy, 120, jp * len(pins_j1) + 10, 'USB-C', 'J1 programming',
          [('l', 20 + i * jp, p, lbl[p]) for i, p in enumerate(pins_j1)], fill='#eef6ee', lead=26)
    P = lambda p: s.pins[f'J1.{p}']
    def bundle(net, ps, bx):
        ys = [P(p)[1] for p in ps]
        for p in ps:
            s.wire(net, f'J1.{p}', (bx, P(p)[1]))
        s.line(bx, min(ys), bx, max(ys))
        return (bx, min(ys))
    vb = bundle('VBUS_PROG', ['A4', 'A9', 'B4', 'B9'], 1370)
    dp = bundle('USB_DP', ['A6', 'B6'], 1370)
    dm = bundle('USB_DM', ['A7', 'B7'], 1350)
    gg = bundle('GND', ['A1', 'A12', 'B1', 'B12', 'SH'], 1380)
    s.gnd((1380, P('SH')[1]), (0, 16))
    for p in ('A8', 'B8'):
        USED.add(('J1', p)); qx, qy = P(p)
        s.line(qx - 6, qy - 6, qx + 6, qy + 6, 2, '#b00'); s.line(qx - 6, qy + 6, qx + 6, qy - 6, 2, '#b00')
    s.two('R', 'R4', (1310, P('A5')[1]), (1250, P('A5')[1]), lab='t'); s.wire('CC1_PROG', 'J1.A5', 'R4.1'); s.gnd('R4.2', (-20, 14))
    s.two('R', 'R5', (1310, P('B5')[1]), (1250, P('B5')[1]), lab='b'); s.wire('CC2_PROG', 'J1.B5', 'R5.1'); s.gnd('R5.2', (-20, 14))
    s.wire('VBUS_PROG', vb, (1370, 120), (1120, 120)); s.flag((1120, 120), None, 'VBUS_PROG → D3 (sheet 1)', 'l', 0)
    # U4 ESD
    s.box('U4', 1150, 560, 120, 200, 'USBLC6-2', 'U4 USB ESD',
          [('r', 20, '4', 'I/O2'), ('r', 45, '3', 'I/O2'), ('r', 90, '6', 'I/O1'), ('r', 115, '1', 'I/O1'),
           ('b', 60, '5', 'VBUS'), ('l', 180, '2', 'GND')])
    s.wire('USB_DP', dp, (1340, dp[1]), (1340, s.pins['U4.4'][1]), 'U4.4')
    s.wire('USB_DP', 'U4.3', (1310, s.pins['U4.3'][1]), (1310, s.pins['U4.4'][1]), dots=[(1310, s.pins['U4.4'][1])])
    s.wire('USB_DM', dm, (1350, s.pins['U4.6'][1]), 'U4.6')
    s.wire('USB_DM', 'U4.1', (1310, s.pins['U4.1'][1]), (1310, s.pins['U4.6'][1]), dots=[(1310, s.pins['U4.6'][1])])
    s.wire('VBUS_PROG', 'U4.5', (1210, 800)); s.flag((1210, 800), None, 'VBUS_PROG', 'r', 0)
    s.gnd('U4.2', (-16, 14))
    s.note(1400, 700, 'CC1 / CC2: 5.1 k to GND\n= USB device. D+ / D−\ngo to the ESP32\'s native\nUSB; U4 clamps ESD.')
    # status LED
    s.heading(1100, 840, 'RGB status LED (front edge, light pipe)')
    s.two('D', 'D6', (1250, 900), (1190, 900), lab='tb')
    s.line(1190, 900, 1170, 900); s.line(1170, 900, 1170, 880); s.line(1158, 880, 1182, 880, 2.5); s.text(1170, 872, '+5V', 12, 'middle', bold=True)
    check('D6', '2', '+5V')
    s.box('D5', 1400, 880, 140, 90, 'SK6812MINI-HS', 'D5',
          [('l', 20, '4', 'VDD'), ('l', 60, '3', 'DIN'), ('r', 20, '1', 'DOUT'), ('r', 60, '2', 'VSS')])
    s.wire('LED_VDD', 'D6.1', 'D5.4', dots=[(1300, 900)])
    s.two('C', 'C8', (1300, 920), (1300, 960), lab='l'); s.wire('LED_VDD', (1300, 900), 'C8.1'); s.gnd('C8.2')
    s.two('R', 'R6', (1250, 1030), (1320, 1030), lab='b')
    s.wire('LED_DIN', 'R6.2', (1360, 1030), (1360, 940), 'D5.3')
    s.flag('R6.1', 'LED_DATA', gpio('LED_DATA'), 'l', 20)
    s.gnd('D5.2', (16, 14)); USED.add(('D5', '1')); qx, qy = s.pins['D5.1']
    s.line(qx - 6, qy - 6, qx + 6, qy + 6, 2, '#b00'); s.line(qx - 6, qy + 6, qx + 6, qy - 6, 2, '#b00')
    s.note(60, 760, 'Red × = pin left open on purpose.\nFlags name the net; the same name on another\nsheet is the same wire.')
    return s

def nc(s, key):
    ref, pin = key.split('.')
    USED.add((ref, pin)); x, y = s.pins[key]
    s.line(x - 6, y - 6, x + 6, y + 6, 2, '#b00'); s.line(x - 6, y + 6, x + 6, y - 6, 2, '#b00')

# ------------------------------------------------------------------ sheet 4

@sheet
def sheet4():
    s = Sheet(4, 'Tanks: ST2 fresh water, ST3 grey water',
              'ST2: pressure sensor QDY30A (0–3.3 V) and DS18B20 probe on the old fresh water cable; ST3: 4-rod grey water sender, pulsed')
    s.heading(60, 115, 'ST2 (J6): fresh water cable')
    s.conn('J6', 60, 150, 'ST2 · J6 · Micro-Fit 1 × 6', [('1', 'temperature data (grey)'), ('2', 'pressure signal (yellow)'),
           ('3', 'GND (green)'), ('4', '+5 V sensor (brown)'), ('5', '+3.3 V probe (white)'), ('6', 'spare')], w=240)
    s.flag('J6.1', 'FRESH_T_RAW'); s.flag('J6.2', 'FRESH_P_RAW'); s.gnd('J6.3', (24, 12))
    s.flag('J6.4', 'FRESH_5V'); s.flag('J6.5', 'FRESH_3V3'); nc(s, 'J6.6')

    s.heading(640, 115, 'Temperature probe DS18B20 (1-Wire)')
    y = 200
    s.two('R', 'R23', (760, y), (820, y)); s.two('ESD', 'D21', (700, y + 25), (700, y + 75), lab='r'); s.gnd('D21.2', (0, 12))
    s.wire('FRESH_T_RAW', (660, y), 'R23.1', dots=[(700, y)]); s.wire('FRESH_T_RAW', (700, y), 'D21.1')
    s.flag((660, y), None, 'FRESH_T_RAW', 'l', 0)
    s.two('R', 'R24', (880, y - 45), (880, y), lab='r'); s.supply('R24.1', '+3V3', (0, -4))
    s.wire('FRESH_TEMP', 'R23.2', 'R24.2', (940, y), dots=['R24.2']); s.flag((940, y), None, gpio('FRESH_TEMP'), 'r', 0)

    s.heading(640, 320, 'Pressure sensor QDY30A, 0–3.3 V')
    y = 370
    s.two('R', 'R21', (760, y), (820, y)); s.two('ESD', 'D20', (700, y + 25), (700, y + 75), lab='r'); s.gnd('D20.2', (0, 12))
    s.wire('FRESH_P_RAW', (660, y), 'R21.1', dots=[(700, y)]); s.wire('FRESH_P_RAW', (700, y), 'D20.1')
    s.flag((660, y), None, 'FRESH_P_RAW', 'l', 0)
    s.two('R', 'R22', (880, y + 25), (880, y + 85), lab='r'); s.gnd('R22.2', (0, 12))
    s.two('C', 'C20', (960, y + 30), (960, y + 75), lab='r'); s.gnd('C20.2', (0, 12))
    s.wire('FRESH_PRESSURE', 'R21.2', (880, y), (960, y), (1020, y), dots=[(880, y), (960, y)])
    s.wire('FRESH_PRESSURE', (880, y), 'R22.1'); s.wire('FRESH_PRESSURE', (960, y), 'C20.1')
    s.flag((1020, y), None, gpio('FRESH_PRESSURE'), 'r', 0)

    s.heading(640, 545, 'Sensor supplies on ST2')
    s.two('PTC', 'F3', (760, 600), (820, 600)); s.supply('F3.1', '+5V', (-40, -12)); s.flag('F3.2', 'FRESH_5V', 'FRESH_5V → ST2.4', 'r', 20)
    s.two('R', 'R20', (760, 680), (820, 680)); s.supply('R20.1', '+3V3', (-40, -12)); s.flag('R20.2', 'FRESH_3V3', 'FRESH_3V3 → ST2.5', 'r', 20)
    s.note(1150, 160, 'ST2 pin 5 (white) carries only the probe\'s 3.3 V through 100 Ω, so\n'
           'plugging an LT 100 back in (12 V on white) can\'t reach the pressure\n'
           'sensor. F3 (50 mA PTC) protects the sensor\'s 5 V.\n\n'
           'Pressure input: 10 k + 100 nF filter, 1 M pull-down (an open wire\n'
           'reads 0 V). D20 / D21: 5 V ESD diodes at the plug.\n\n'
           'The firmware turns 0–3.3 V into height (2 m H₂O range) and litres.')

    s.heading(60, 520, 'ST3 (J7): grey water rod sender')
    s.conn('J7', 60, 560, 'ST3 · J7 · Micro-Fit 1 × 5', [('5', 'common / base (grey)'), ('4', 'rod 1 ¼, lowest (yellow)'),
           ('3', 'rod 2 ½ (green)'), ('2', 'rod 3 ¾ (brown)'), ('1', 'rod 4 full (white)')], w=240)
    s.two('R', 'R30', (420, 584), (360, 584), lab='t')
    s.wire('GREY_COM', 'J7.5', 'R30.2'); s.flag('R30.1', 'GREY_COM_DRV', gpio('GREY_COM_DRV'), 'r', 20)
    for i, pin in enumerate(['4', '3', '2', '1']):
        s.flag(f'J7.{pin}', f'ROD{i + 1}_RAW')
    s.heading(60, 790, 'Rod inputs (one per rod, the same four times)')
    for i in range(4):
        n = i + 1
        y = 840 + i * 68
        x0 = 120 + 0
        raw, rod = f'ROD{n}_RAW', f'GREY_ROD{n}'
        bx = 160 + (i % 2) * 0
        xs = 220
        X = lambda dx: xs + dx + (0 if i < 2 else 0)
    # four chains side by side
    for i in range(4):
        n = i + 1
        x = 90 + i * 400
        y = 870
        raw, rod = f'ROD{n}_RAW', f'GREY_ROD{n}'
        s.flag((x + 70, y), None, raw, 'l', 0) if False else None
        s.two('ESD', f'D3{n}', (x + 40, y + 25), (x + 40, y + 70), lab='l'); s.gnd(f'D3{n}.2', (0, 10))
        s.two('R', f'R4{n}', (x + 100, y + 25), (x + 100, y + 85), lab='l'); s.gnd(f'R4{n}.2', (0, 10))
        s.two('R', f'R3{n}', (x + 140, y), (x + 200, y))
        s.wire(raw, (x, y), f'R3{n}.1', dots=[(x + 40, y), (x + 100, y)])
        s.wire(raw, (x + 40, y), f'D3{n}.1'); s.wire(raw, (x + 100, y), f'R4{n}.1')
        s.two('C', f'C3{n}', (x + 240, y + 25), (x + 240, y + 70), lab='r'); s.gnd(f'C3{n}.2', (0, 10))
        s.wire(rod, f'R3{n}.2', (x + 240, y), (x + 260, y), dots=[(x + 240, y)]); s.wire(rod, (x + 240, y), f'C3{n}.1')
        s.flag((x, y), None, raw, 'u', 0) if False else None
        s.text(x - 4, y - 14, raw, 12, 'start', BLUE, bold=True)
        s.flag((x + 260, y), None, gpio(rod).split()[0], 'r', 0)
    s.note(60, 1010, 'Each rod: 5 V ESD diode, 100 k pull-down and 10 k + 100 nF into the ESP32. The common (grey) is driven from GPIO9 through 1 k for 20 ms\n'
           'every 5 s, polarity reversed after each pulse, so the rods never see DC (no electrolysis). A wet rod reads above the 400 mV threshold.')
    return s

# ------------------------------------------------------------------ sheet 5

def output(s, n, y0):
    F, R, JP, K, J, Q = f'F{3 + n}', f'R5{n - 1}', f'JP{n}', f'K{n}', f'J1{n}', f'Q{n}'
    Dfly, Dled, Rled, Rg, Rgd, Rpu = f'D1{n}', f'D4{n}', f'R{n}07', f'R{n}05', f'R{n}06', f'R{n}08'
    Uina, Ucmp = f'U{n}1', f'U{n}2'
    SP, SN = f'SH{n}_P', f'SH{n}_N'
    y = y0 + 60
    s.heading(60, y0, f'Output {n}: relay {K} (changeover), fused 5 A, with "output on" current sense')
    s.two('F', F, (150, y), (210, y)); s.flag(f'{F}.1', 'V12_AUX', side='l', length=10)
    s.two('R', R, (300, y), (360, y), '0.05 Ω shunt')
    s.two('LINK', JP, (440, y), (500, y), 'link (remove = dry contact)', lab='t')
    s.wire(SP, f'{F}.2', f'{R}.1', dots=[(250, y)])
    s.wire(SN, f'{R}.2', f'{JP}.1', dots=[(400, y)])
    s.box(K, 600, y0 + 30, 150, 130, 'SRD-12VDC', f'{K} · 10 A changeover',
          [('l', 30, '1', 'C'), ('r', 30, '3', 'NO'), ('r', 60, '4', 'NC'), ('b', 40, '2', 'coil−'), ('b', 110, '5', 'coil+')])
    out = f'OUT{n}_C'
    s.wire(out, f'{JP}.2', f'{K}.1', dots=[(540, y)])
    s.conn(J, 900, y0 + 40, f'{J} · OUT{n} · WAGO', [('1', 'C'), ('2', 'NO'), ('3', 'NC')], side='l', w=110)
    s.wire(out, (540, y), (540, y0 + 20), (860, y0 + 20), (860, s.pins[f'{J}.1'][1]), f'{J}.1')
    s.wire(f'OUT{n}_NO', f'{K}.3', (830, y), (830, s.pins[f'{J}.2'][1]), f'{J}.2')
    s.wire(f'OUT{n}_NC', f'{K}.4', (800, y0 + 90), (800, s.pins[f'{J}.3'][1]), f'{J}.3')
    # coil
    R_ = y0 + 230; C_ = y0 + 330
    s.wire('V12_AUX', f'{K}.5', (710, R_), (920, R_), dots=[(780, R_), (860, R_)]); s.flag((920, R_), None, 'V12_AUX', 'r', 0)
    coil = f'K{n}_COIL'
    s.two('D', Dfly, (780, R_ + 15), (780, C_ - 15), lab='l')
    s.two('R', Rled, (860, R_ + 10), (860, R_ + 50), lab='r')
    s.two('LED', Dled, (860, C_), (860, R_ + 60), 'red', lab='r')
    s.wire('V12_AUX', (780, R_), f'{Dfly}.1'); s.wire('V12_AUX', (860, R_), f'{Rled}.1')
    s.wire(f'K{n}_LED', f'{Rled}.2', f'{Dled}.2')
    s.mos(Q, 628, C_ + 60, 'n')
    s.wire(coil, f'{K}.2', (640, C_), (860, C_), dots=[(640, C_), (780, C_)])
    s.wire(coil, f'{Dfly}.2', (780, C_)); s.wire(coil, (640, C_), f'{Q}.3'); USED.add((Dled, '1')); check(Dled, '1', coil)
    s.gnd(f'{Q}.2', (0, 10))
    s.two('R', Rg, (470, C_ + 60), (530, C_ + 60))
    s.two('R', Rgd, (560, C_ + 80), (560, C_ + 130), lab='l'); s.gnd(f'{Rgd}.2', (0, 10))
    s.wire(f'Q{n}_G', f'{Rg}.2', f'{Q}.1', dots=[(560, C_ + 60)]); s.wire(f'Q{n}_G', (560, C_ + 60), f'{Rgd}.1')
    s.flag(f'{Rg}.1', f'OUT{n}_DRV', gpio(f'OUT{n}_DRV'), 'l', 14)
    # current sense
    nt_p, nt_n = f'NT{n}1', f'NT{n}2'
    s.two('TIE', nt_p, (250, y + 25), (250, y + 55), 'net tie', lab='l')
    s.two('TIE', nt_n, (400, y + 25), (400, y + 55), 'net tie', lab='r')
    s.wire(SP, (250, y), f'{nt_p}.1'); s.wire(SN, (400, y), f'{nt_n}.1')
    s.box(Uina, 110, y0 + 150, 120, 80, 'INA180A3', f'{Uina} × 100',
          [('r', 20, '3', '+'), ('r', 60, '4', '−'), ('l', 65, '1', 'OUT'), ('t', 60, '5', 'V+'), ('b', 60, '2', 'GND')])
    s.wire(f'SH{n}_SP', f'{nt_p}.2', (250, y0 + 170), f'{Uina}.3')
    s.wire(f'SH{n}_SN', f'{nt_n}.2', (400, y0 + 210), f'{Uina}.4')
    s.supply(f'{Uina}.5', '+3V3', (0, -4)); s.gnd(f'{Uina}.2', (0, 6))
    s.box(Ucmp, 110, y0 + 330, 120, 80, 'LMV331', f'{Ucmp} comparator',
          [('l', 25, '1', '+'), ('b', 30, '3', '−'), ('r', 40, '4', 'OUT'), ('t', 60, '5', 'V+'), ('b', 90, '2', 'V−')])
    s.wire(f'ISENSE{n}', f'{Uina}.1', (70, y0 + 215), (70, y0 + 355), f'{Ucmp}.1')
    s.supply(f'{Ucmp}.5', '+5V', (0, -4)); s.gnd(f'{Ucmp}.2', (0, 6))
    s.wire('VREF', f'{Ucmp}.3', (140, y0 + 450)); s.flag((140, y0 + 450), None, 'VREF', 'l', 0) if False else s.flag((140, y0 + 450), None, 'VREF', 'r', 0)
    s.two('R', Rpu, (290, y0 + 310), (290, y0 + 370), lab='r'); s.supply(f'{Rpu}.1', '+3V3', (0, -6))
    s.wire(f'OUT{n}_SENSE', f'{Ucmp}.4', (290, y0 + 370), dots=[(290, y0 + 370)])
    s.wire(f'OUT{n}_SENSE', f'{Rpu}.2', (290, y0 + 370))
    s.wire(f'OUT{n}_SENSE', (290, y0 + 370), (290, y0 + 430)); s.flag((290, y0 + 430), None, gpio(f'OUT{n}_SENSE'), 'r', 0)

@sheet
def sheet5():
    s = Sheet(5, 'Output 1 and Output 2 (relays with current sense)',
              'Two changeover relays fed from 12 V AUX through a 5 A fuse and a 0.05 Ω shunt; "output on" whichever way relay and wall switch stand')
    output(s, 1, 110)
    output(s, 2, 620)
    s.heading(1080, 130, 'Shared threshold VREF')
    s.two('R', 'R59', (1140, 200), (1140, 260), lab='r'); s.supply('R59.1', '+3V3', (0, -8))
    s.two('R', 'R58', (1140, 300), (1140, 360), lab='r'); s.gnd('R58.2')
    s.wire('VREF', 'R59.2', 'R58.1', dots=[(1140, 280)]); s.wire('VREF', (1140, 280), (1200, 280)); s.flag((1200, 280), None, 'VREF', 'r', 0)
    s.note(1080, 430, 'VREF = 3.3 V × 4.7 k / 104.7 k ≈ 148 mV.\n'
           'INA180A3: 100 × the shunt voltage, so "on" above\n'
           '148 mV / 100 / 0.05 Ω ≈ 30 mA of load current.\n'
           'The comparator output is open drain, pulled up to\n'
           '3.3 V (R108 / R208): high = load on.\n\n'
           'The shunt sits before the relay contact, so the\n'
           'sense works whichever way relay and a two-way wall\n'
           'switch stand (stairway mode in the firmware).\n\n'
           'Remove the link JP1 / JP2 for a dry contact\n'
           '(the relay\'s C is then not fed from 12 V).\n\n'
           'Red LED D41 / D42: lit while the coil is on.')
    s.heading(1080, 760, 'Decoupling at the sense chips')
    for i, (c, net, chip) in enumerate([('C94', '+3V3', 'U11'), ('C95', '+5V', 'U12'), ('C96', '+3V3', 'U21'), ('C97', '+5V', 'U22')]):
        x = 1120 + i * 120
        s.two('C', c, (x, 830), (x, 880), lab='r'); s.supply(f'{c}.1', net, (0, -8)); s.gnd(f'{c}.2')
        s.text(x, 930, f'at {chip}', 11, 'middle', MUTE)
    return s

# ------------------------------------------------------------------ sheet 6

@sheet
def sheet6():
    s = Sheet(6, 'Truma LIN, CP plus 12 V, inputs',
              'TJA1021 LIN slave on two RJ12 sockets (in / out, 1:1), fused 12 V for the CP plus panel, three optocoupler inputs')
    s.heading(60, 115, 'Truma CP plus bus: two RJ12 sockets wired 1:1')
    rows = [('1', 'TR1'), ('2', 'TR2'), ('3', 'LIN'), ('4', 'TR4'), ('5', 'GND'), ('6', 'TR6')]
    s.conn('J8', 60, 150, 'J8 · RJ12 in', [(p, n) for p, n in rows], w=130)
    s.conn('J9', 560, 150, 'J9 · RJ12 out', [(p, n) for p, n in rows], side='l', w=130)
    for p, n in rows:
        if n == 'GND':
            s.wire('GND', f'J8.{p}', f'J9.{p}', dots=[(470, s.pins[f'J8.{p}'][1])])
            s.gnd((470, s.pins[f'J8.{p}'][1]), (0, 16))
        elif n == 'LIN':
            s.wire('LIN', f'J8.{p}', f'J9.{p}', dots=[(400, s.pins[f'J8.{p}'][1])])
        else:
            s.wire(n, f'J8.{p}', f'J9.{p}')
    ylin = s.pins['J8.3'][1]
    s.box('U60', 840, 380, 190, 180, 'TJA1021T/20', 'U60 LIN transceiver',
          [('l', 150, '6', 'LIN'), ('l', 30, '7', 'VBAT'), ('l', 90, '3', 'WAKE'), ('r', 30, '1', 'RXD'), ('r', 90, '4', 'TXD'),
           ('r', 150, '2', 'SLP'), ('b', 95, '5', 'GND'), ('t', 95, '8', 'INH')])
    nc(s, 'U60.8')
    s.wire('LIN', (400, ylin), (400, 530), 'U60.6', dots=[(500, 530)])
    s.two('ESD', 'D60', (500, 550), (500, 590), 'PESD1LIN', lab='r'); s.wire('LIN', (500, 530), 'D60.1'); s.gnd('D60.2', (0, 8))
    s.two('D', 'D61', (660, 410), (600, 410), lab='tb'); s.flag('D61.2', 'V12_SYS', side='l', length=14)
    s.wire('LIN_VBAT', 'D61.1', 'U60.7', dots=[(700, 410), (760, 410)])
    s.two('C', 'C60', (700, 430), (700, 480), lab='l'); s.wire('LIN_VBAT', (700, 410), 'C60.1'); s.gnd('C60.2', (0, 10))
    s.two('R', 'R61', (760, 415), (760, 470), lab='r'); s.wire('LIN_VBAT', (760, 410), 'R61.1'); s.wire('LIN_WAKE', 'R61.2', 'U60.3')
    s.gnd('U60.5', (0, 8))
    s.two('R', 'R62', (1100, 350), (1100, 410), lab='r'); s.supply('R62.1', '+3V3', (0, -8))
    s.wire('LIN_RXD', 'U60.1', 'R62.2', (1150, 410), dots=['R62.2']); s.flag((1150, 410), None, gpio('LIN_RXD'), 'r', 0)
    s.flag('U60.4', 'LIN_TXD', gpio('LIN_TXD'), 'r', 70)
    s.two('R', 'R63', (1100, 545), (1100, 595), lab='r'); s.gnd('R63.2', (0, 6))
    s.wire('LIN_SLP', 'U60.2', (1100, 530), 'R63.1', dots=[(1100, 530)]); s.wire('LIN_SLP', (1100, 530), (1150, 530))
    s.flag((1150, 530), None, gpio('LIN_SLP'), 'r', 0)
    s.note(60, 420, 'Slave like Truma\'s iNet box: no 1 k master\npull-up, the CP plus stays the master.\n'
           'RXD is open drain: pulled up to 3.3 V (R62).\nSLP held low by R63 until the firmware\nenables the transceiver.')
    s.note(1300, 150, 'RJ12 pin 3 = LIN, pin 5 = GND\n(inetbox.py, Combi 4 + CP plus).\nMeasured in the van: pin 3 ≈ 10 V,\npin 4 11.7 V, 1 / 2 / 5 / 6 0 V.\nUse a 1:1 cable.')
    s.heading(1300, 300, 'CP plus 12 V supply')
    s.two('PTC', 'F6', (1360, 360), (1420, 360)); s.flag('F6.1', 'V12_AUX', side='l', length=14)
    s.flag('F6.2', 'TRUMA_12V', 'TRUMA_12V → J5.3', 'r', 14)
    s.note(1300, 410, 'For the CP plus panel\'s own supply\n(red, red/black), so heating and\nfrost guard work with the EBL off.')

    s.heading(60, 600, 'Three inputs: 9–30 V = on (J10)')
    s.conn('J10', 60, 640, 'J10 · WAGO 2601-1104', [('1', 'COM'), ('2', 'IN1 (3Gas+ alarm)'), ('3', 'IN2'), ('4', 'IN3')], w=200)
    s.two('LINK', 'JP10', (300, 664), (360, 664), 'solder jumper', lab='t')
    s.wire('IN_COM', 'J10.1', 'JP10.1'); s.wire('GND', 'JP10.2', (380, 664)); s.gnd((380, 664), (0, 14))
    for i in range(3):
        n = i + 1
        y = 760 + i * 120
        s.flag(f'J10.{n + 1}', f'IN{n}_T') if False else None
        D, Rs, U, Rp = f'D7{n}', f'R7{n}', f'U7{n}', f'R7{3 + n}'
        s.two('D', D, (620, y), (560, y))
        s.flag(f'{D}.2', f'IN{n}_T', side='l', length=14)
        s.two('R', Rs, (660, y), (720, y), lab='t')
        s.wire(f'IN{n}_D', f'{D}.1', f'{Rs}.1')
        pc817(s, U, 800, y - 22)
        s.wire(f'IN{n}_A', f'{Rs}.2', f'{U}.1')
        s.flag(f'{U}.2', 'IN_COM', side='l', length=14)
        s.gnd(f'{U}.3', (0, 10))
        s.two('R', Rp, (1010, y - 60), (1010, y), lab='r'); s.supply(f'{Rp}.1', '+3V3', (0, -8))
        s.wire(f'IN{n}', f'{U}.4', f'{Rp}.2', (1060, y), dots=[f'{Rp}.2']); s.flag((1060, y), None, gpio(f'IN{n}'), 'r', 0)
    for i in range(3):
        s.flag(f'J10.{i + 2}', f'IN{i + 1}_T')
    s.note(1250, 760, 'Optocoupler PC817, ≈ 2.1 mA at 12 V\n(4.7 k, 0.25 W: up to 30 V).\n1N4148W: reverse polarity.\nJP10 ties COM to GND; open it for a\nfloating common.\nInput 1 = Karman 3Gas+ alarm out.\nESP32 sees LOW = input active.')
    return s

# ------------------------------------------------------------------ sheet 7

@sheet
def sheet7():
    s = Sheet(7, 'USB-C charging port, tilt and humidity sensors',
              'IP6520 USB PD charger (20 W) from 12 V AUX, switched by GPIO41, output voltage sense; LIS3DH tilt and SHT40 climate on I²C')
    s.heading(60, 115, 'Charger supply switch')
    s.two('F', 'F7', (320, 170), (380, 170)); s.flag('F7.1', 'V12_AUX', side='l', length=14)
    s.mos('Q80', 518, 230, 'p')
    s.wire('PD_SUPPLY', 'F7.2', (530, 170), 'Q80.2', dots=[(450, 170)])
    s.two('R', 'R80', (450, 180), (450, 230), lab='l') if False else None
    s.two('R', 'R80', (450, 185), (450, 230), lab='l'); s.wire('PD_SUPPLY', (450, 170), 'R80.1')
    s.two('R', 'R83', (450, 300), (450, 245), lab='l')
    s.wire('PD_G', 'R80.2', 'Q80.1', dots=['R80.2']); s.wire('PD_G', 'R80.2', 'R83.2')
    s.mos('Q81', 438, 340, 'n')
    s.wire('PD_G_DRV', 'R83.1', 'Q81.3'); s.gnd('Q81.2', (0, 10))
    s.two('R', 'R81', (330, 340), (390, 340))
    s.two('R', 'R82', (400, 360), (400, 410), lab='l') if False else None
    s.two('R', 'R82', (400, 370), (400, 420), lab='l'); s.gnd('R82.2', (0, 10))
    s.wire('PD_EN_G', 'R81.2', 'Q81.1', dots=[(400, 340)]); s.wire('PD_EN_G', (400, 340), 'R82.1')
    s.flag('R81.1', 'USB_PD_EN', gpio('USB_PD_EN'), 'l', 14)
    # 12 V into the charger
    for x, c in ((590, 'C80'), (660, 'C81'), (730, 'C83')):
        s.two('C', c, (x, 320), (x, 365), '', lab='r'); s.wire('PD_12V', (x, 300), f'{c}.1'); s.gnd(f'{c}.2', (0, 8))
    s.text(560, 450, 'C80 / C81 10u/50V, C83 100n', 11, 'start', MUTE)
    s.box('U80', 800, 240, 180, 230, 'IP6520', 'U80 USB PD 20 W',
          [('l', 60, '2', 'VIN'), ('r', 40, '3', 'SW'), ('r', 80, '4', 'BST'), ('t', 150, '1', 'VOUT'),
           ('b', 30, '5', 'DM'), ('b', 70, '6', 'DP'), ('b', 110, '7', 'CC1'), ('b', 150, '8', 'CC2'), ('l', 190, '9', 'GND')])
    s.gnd('U80.9', (-10, 10))
    s.wire('PD_12V', 'Q80.3', (530, 300), 'U80.2', dots=[(590, 300), (660, 300), (730, 300)])
    s.two('C', 'C85', (1040, 320), (1040, 280), lab='r')
    s.wire('PD_BST', 'U80.4', 'C85.1')
    s.two('L', 'L80', (1130, 280), (1210, 280), lab='tb')
    s.wire('PD_SW', 'U80.3', 'C85.2', 'L80.1', dots=['C85.2', (1090, 280)])
    s.two('R', 'R84', (1090, 340), (1090, 390), lab='l') if False else None
    s.two('R', 'R84', (1090, 345), (1090, 395), lab='r'); s.two('C', 'C86', (1090, 420), (1090, 460), lab='r'); s.gnd('C86.2', (0, 8))
    s.wire('PD_SW', (1090, 280), 'R84.1'); s.wire('PD_SNUB', 'R84.2', 'C86.1')
    s.wire('PD_VBUS', 'U80.1', (950, 200), (1250, 200), (1250, 280), dots=[(1250, 280)])
    s.wire('PD_VBUS', 'L80.2', (1430, 280), dots=[(1280, 280), (1330, 280), (1380, 280)])
    for x, c in ((1280, 'C82'), (1330, 'C84'), (1380, 'C87')):
        s.two('CP' if c == 'C82' else 'C', c, (x, 300), (x, 345), '', lab='r'); s.wire('PD_VBUS', (x, 280), f'{c}.1'); s.gnd(f'{c}.2', (0, 8))
    s.text(1270, 385, 'C82 100u polymer, C84 / C87 100n', 11, 'start', MUTE)
    for i, (pin, net) in enumerate([('5', 'PD_DM'), ('6', 'PD_DP'), ('7', 'PD_CC1'), ('8', 'PD_CC2')]):
        s.flag(f'U80.{pin}', net, net, 'd', 8)
    # VBUS sense
    s.heading(1150, 470, 'Output voltage sense')
    s.two('R', 'R130', (1200, 500), (1200, 555), lab='l'); s.flag('R130.1', 'PD_VBUS', side='u', length=10) if False else None
    s.wire('PD_VBUS', 'R130.1', (1200, 490)) if False else None
    s.pins.setdefault('x', 0)
    s.two('R', 'R131', (1200, 600), (1200, 655), lab='l'); s.gnd('R131.2', (0, 8))
    s.two('C', 'C130', (1260, 605), (1260, 650), lab='r'); s.gnd('C130.2', (0, 8))
    s.wire('PD_VBUS_SENSE', 'R130.2', 'R131.1', dots=[(1200, 580)]); s.wire('PD_VBUS_SENSE', (1200, 580), (1260, 580), 'C130.1', dots=[(1260, 580)])
    s.wire('PD_VBUS_SENSE', (1260, 580), (1280, 580)); s.flag((1280, 580), None, gpio('PD_VBUS_SENSE'), 'r', 0)
    s.flag('R130.1', 'PD_VBUS', 'PD_VBUS', 'l', 14)
    # J2
    pins_j2 = ['A4', 'A9', 'B4', 'B9', 'A5', 'B5', 'A6', 'B6', 'A7', 'B7', 'A8', 'B8', 'A1', 'A12', 'B1', 'B12', 'SH']
    lbl = {'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS', 'A5': 'CC1', 'B5': 'CC2', 'A6': 'D+', 'B6': 'D+',
           'A7': 'D−', 'B7': 'D−', 'A8': 'SBU1', 'B8': 'SBU2', 'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'SH': 'shield'}
    jx, jy, jp = 1530, 150, 28
    s.box('J2', jx, jy, 110, jp * len(pins_j2) + 10, 'USB-C', 'J2 front plate', [('l', 20 + i * jp, p, lbl[p]) for i, p in enumerate(pins_j2)],
          fill='#eef6ee', lead=26)
    P = lambda p: s.pins[f'J2.{p}']
    def bundle(net, ps, bx):
        ys = [P(p)[1] for p in ps]
        for p in ps:
            s.wire(net, f'J2.{p}', (bx, P(p)[1]))
        s.line(bx, min(ys), bx, max(ys))
        for y in ys[1:-1]:
            s.dot((bx, y))
        return (bx, min(ys)), (bx, max(ys))
    vb = bundle('PD_VBUS', ['A4', 'A9', 'B4', 'B9'], 1490)
    s.wire('PD_VBUS', (1430, 280), (1430, 212), (1490, 212), dots=[(1490, 212)])
    dp = bundle('PD_DP', ['A6', 'B6'], 1485); dm = bundle('PD_DM', ['A7', 'B7'], 1485)
    gg = bundle('GND', ['A1', 'A12', 'B1', 'B12', 'SH'], 1490); s.gnd(gg[1], (0, 14))
    for p in ('A8', 'B8'):
        nc(s, f'J2.{p}')
    s.flag('J2.A5', 'PD_CC1', 'PD_CC1', 'l', 4); s.flag('J2.B5', 'PD_CC2', 'PD_CC2', 'l', 4)
    s.wire('PD_DP', dp[1], (1470, dp[1][1])); s.flag((1470, dp[1][1]), None, 'PD_DP', 'l', 0)
    s.wire('PD_DM', dm[1], (1470, dm[1][1])); s.flag((1470, dm[1][1]), None, 'PD_DM', 'l', 0)
    s.heading(1150, 715, 'ESD on CC and D±')
    for i, (d, net) in enumerate([('D80', 'PD_CC1'), ('D83', 'PD_CC2'), ('D82', 'PD_DP'), ('D81', 'PD_DM')]):
        y = 760 + i * 40
        s.two('ESD', d, (1260, y), (1310, y), '', lab='r')
        s.flag(f'{d}.1', net, net, 'l', 6); s.gnd(f'{d}.2', (14, 10))
    s.note(1400, 760, 'PESD5V0S1BA\n5 V ESD diodes,\nnext to J2.')
    # sensors
    s.heading(60, 640, 'Tilt (LIS3DH) and climate (SHT40) on I²C')
    sda_y, scl_y = 760, 730
    s.two('R', 'R90', (230, 700), (230, sda_y), lab='l'); s.supply('R90.1', '+3V3', (0, -8))
    s.two('R', 'R91', (290, 670), (290, scl_y), lab='r'); s.supply('R91.1', '+3V3', (0, -8))
    s.box('U90', 380, 820, 200, 200, 'LIS3DH', 'U90 tilt, 0x18',
          [('t', 30, '6', 'SDI'), ('t', 70, '4', 'SPC'), ('t', 120, '1', 'VDD_IO'), ('t', 170, '14', 'VDD'),
           ('l', 40, '8', 'CS'), ('l', 90, '7', 'SDO'), ('r', 30, '11', 'INT1'), ('r', 60, '9', 'INT2'),
           ('r', 90, '13', 'ADC3'), ('r', 115, '15', 'ADC2'), ('r', 140, '16', 'ADC1'), ('r', 170, '2', 'NC'), ('l', 170, '3', 'NC'),
           ('b', 50, '5', 'GND'), ('b', 100, '10', 'GND'), ('b', 150, '12', 'GND')])
    s.box('U91', 820, 830, 140, 90, 'SHT40', 'U91 0x44', [('t', 30, '1', 'SDA'), ('t', 70, '2', 'SCL'), ('l', 45, '3', 'VDD'), ('b', 70, '4', 'VSS')])
    s.wire('SDA', 'R90.2', (850, sda_y), dots=[(410, sda_y)]); s.wire('SDA', (410, sda_y), 'U90.6'); s.wire('SDA', (850, sda_y), 'U91.1')
    s.wire('SCL', 'R91.2', (890, scl_y), dots=[(450, scl_y)]); s.wire('SCL', (450, scl_y), 'U90.4'); s.wire('SCL', (890, scl_y), 'U91.2')
    s.flag((230, sda_y), None, 'SDA (GPIO15)', 'l', 0)
    s.flag((890, scl_y), None, 'SCL (GPIO16)', 'r', 0)
    s.supply('U90.1', '+3V3', (0, -1)) if False else None
    s.wire('+3V3', 'U90.1', 'U90.14') if False else None
    for k in ('U90.1', 'U90.14'):
        x, y = s.pins[k]; check(*k.split('.'), '+3V3'); s.line(x, y, x, y - 6) 
    s.text(560, 790, '+3V3', 12, 'middle', bold=True); s.line(500, 798, 550, 798, 2.5) if False else None
    s.line(500, 792, 550, 792, 2.5)
    s.flag('U90.8', '+3V3', '+3V3', 'l', 14); s.gnd('U90.7', (-20, 12))
    for k in ('U90.5', 'U90.10', 'U90.12'):
        s.gnd(k, (0, 8))
    for k in ('U90.9', 'U90.13', 'U90.15', 'U90.16', 'U90.2', 'U90.3'):
        nc(s, k)
    s.flag('U90.11', 'TILT_INT', gpio('TILT_INT'), 'r', 14)
    s.flag('U91.3', '+3V3', '+3V3', 'l', 14); s.gnd('U91.4', (0, 8))
    s.two('C', 'C90', (1000, 860), (1000, 905), lab='r'); s.supply('C90.1', '+3V3', (0, -8)); s.gnd('C90.2', (0, 8))
    s.two('C', 'C91', (1080, 860), (1080, 905), lab='r'); s.supply('C91.1', '+3V3', (0, -8)); s.gnd('C91.2', (0, 8))
    s.note(60, 1092, 'CS to 3.3 V = I²C mode, SDO to GND = address 0x18. INT1 (push-pull) wakes the firmware on movement.\nSHT40 sits behind a vent slot, cut off from the warm parts by a routed slot in the board.')
    return s

# ------------------------------------------------------------------ main

PDF = os.path.join(ROOT, 'docs/io-extension/io-board-drawings.pdf')

def render_png(svgs, pdf=None):
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const a=JSON.parse(process.argv[1]);"
          "const p=await b.newPage({deviceScaleFactor:2});for(const [svg,png] of a.svgs){"
          "await p.goto('file://'+svg);const e=await p.$('svg');await e.screenshot({path:png});}"
          "if(a.pdf){const fs=require('fs');const h='<html><head><title>I/O board rev " + REV + " - schematic drawings</title>"
          "<style>@page{size:1700px 1150px;margin:0}body{margin:0}svg{display:block;page-break-after:always}</style></head><body>'"
          "+a.svgs.map(([s])=>{const t=fs.readFileSync(s,'utf8');return t.slice(t.indexOf('<svg'));}).join('')+'</body></html>';"
          "await p.goto('about:blank');await p.setContent(h);await p.pdf({path:a.pdf,width:'1700px',height:'1150px',printBackground:true});}"
          "await b.close()})()")
    try:
        subprocess.run(['node', '-e', js, json.dumps({'svgs': svgs, 'pdf': pdf})], check=True, capture_output=True, timeout=300)
        return True
    except Exception as e:
        print('PNG not written (needs node + playwright):', getattr(e, 'stderr', '') or e)
        return False

def main():
    only = [int(a) for a in sys.argv[1:] if a.isdigit()]
    out = []
    for fn in SHEETS:
        s = fn()
        if only and s.no not in only:
            continue
        path = os.path.join(OUT, f'sheet{s.no}.svg')
        open(path, 'w', encoding='utf-8').write(s.svg())
        out.append((path, path[:-4] + '.png'))
    if not only:
        drawn = {r for r, _ in USED}
        for ref, part in NET.items():
            if ref.startswith('#'):
                continue
            for pin, n in part['pins'].items():
                if (ref, pin) not in USED and not n.startswith('unconnected'):
                    ERRORS.append(f'{ref} pin {pin} ({n}) is not drawn')
    if ERRORS:
        print('\n'.join(ERRORS)); sys.exit(1)
    pdf = None if only else PDF
    if render_png(out, pdf) and pdf:
        print('written:', os.path.relpath(pdf, ROOT))
    print('written:', ', '.join(os.path.relpath(p, ROOT) for p, _ in out))

if __name__ == '__main__':
    main()
