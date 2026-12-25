"""Builds the micro sensor board (KiCad 9) from board_geometry.py: parts, nets, outline, holes, silkscreen.

  python3 build_board.py            places everything; if routes.ses is here, imports its tracks, pours GND, saves
                                    microsensor-board.kicad_pcb; without it, writes microsensor-board.dsn to route
  java -jar freerouting.jar -de microsensor-board.dsn -do routes.ses     (Freerouting 2.x), then run this again

The netlist lives here (NETS): the board has no separate KiCad schematic; the drawing is microsensor-board-schematic.svg.
"""
import os, sys
sys.path.insert(0, '/usr/lib/python3/dist-packages')
import pcbnew
import board_geometry as g

HERE = os.path.dirname(os.path.abspath(__file__))
FP = '/usr/share/kicad/footprints'
PCB = os.path.join(HERE, 'microsensor-board.kicad_pcb')
DSN = os.path.join(HERE, 'microsensor-board.dsn')
SES = os.path.join(HERE, 'routes.ses')

mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(x), mm(y))

board = pcbnew.BOARD()
board.SetCopperLayerCount(2)
ds = board.GetDesignSettings()
ds.SetBoardThickness(mm(1.6))

# ------------------------------------------------------------------ nets
POWER = ['VBAT', 'VFUSE', 'VIN', 'V5REG', '+5V', 'GND', 'VLED']
SIGNAL = ['+3V3', 'RADAR_TX', 'RADAR_RX', 'RADAR_OUT', 'SDA', 'SCL', 'LED_IO', 'LED_DIN']
nets = {}
for n in POWER + SIGNAL:
    ni = pcbnew.NETINFO_ITEM(board, n)
    board.Add(ni)
    nets[n] = ni

ns = ds.m_NetSettings
default = ns.GetDefaultNetclass()
default.SetTrackWidth(mm(0.3)); default.SetClearance(mm(0.25)); default.SetViaDiameter(mm(0.8)); default.SetViaDrill(mm(0.4))
pw = pcbnew.NETCLASS('Power')
pw.SetTrackWidth(mm(0.6)); pw.SetClearance(mm(0.25)); pw.SetViaDiameter(mm(1.0)); pw.SetViaDrill(mm(0.5))
ns.SetNetclass('Power', pw)
for n in POWER:
    ns.SetNetclassPatternAssignment(n, 'Power')
ds.m_MinClearance = mm(0.2)
ds.m_TrackMinWidth = mm(0.25)
ds.m_HoleToHoleMin = mm(0.5)
ds.m_CopperEdgeClearance = mm(0.3)          # JLCPCB: 0.3 mm for a routed outline


def lib(libname, name):
    return pcbnew.FootprintLoad(os.path.join(FP, libname + '.pretty'), name)


def place(fp, ref, value, x, y, rot=0, padnets=None, hide_value=True):
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(V(x, y))
    fp.SetOrientationDegrees(rot)
    board.Add(fp)
    for p in fp.Pads():
        n = (padnets or {}).get(p.GetNumber())
        if n:
            p.SetNet(nets[n])
    fp.Value().SetVisible(not hide_value)
    return fp


def module(ref, value, pins, outline, labels=None, label_side=1):
    """a module on a 2.54 mm header: pins = [(number, x, y, net), ...] in board mm; outline = body rect on F.Fab"""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('microsensor', value.replace(' ', '_')))
    x0, y0 = pins[0][1], pins[0][2]
    fp.SetPosition(V(x0, y0))
    for num, x, y, net in pins:
        p = pcbnew.PAD(fp)
        p.SetNumber(str(num))
        p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        p.SetShape(pcbnew.PAD_SHAPE_RECT if num == 1 else pcbnew.PAD_SHAPE_CIRCLE)
        p.SetSize(V(1.7, 1.7))
        p.SetDrillSize(V(1.0, 1.0))
        p.SetLayerSet(p.PTHMask())
        p.SetPosition(V(x, y))
        if net:
            p.SetNet(nets[net])
        fp.Add(p)
    bx0, by0, bx1, by1 = outline
    for layer, w in ((pcbnew.F_Fab, 0.1), (pcbnew.F_CrtYd, 0.05)):
        r = pcbnew.PCB_SHAPE(fp)
        r.SetShape(pcbnew.SHAPE_T_RECT)
        d = 0.25 if layer == pcbnew.F_CrtYd else 0
        r.SetStart(V(bx0 - d, by0 - d)); r.SetEnd(V(bx1 + d, by1 + d))
        r.SetLayer(layer); r.SetWidth(mm(w))
        fp.Add(r)
    fp.SetReference(ref); fp.SetValue(value)
    fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    board.Add(fp)
    return fp


def silk_text(t, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS, bold=False, just=0):
    tx = pcbnew.PCB_TEXT(board)
    tx.SetText(t)
    tx.SetPosition(V(x, y))
    tx.SetLayer(layer)
    tx.SetTextSize(V(size, size))
    tx.SetTextThickness(mm(size * (0.2 if bold else 0.15)))
    tx.SetTextAngleDegrees(rot)
    if just < 0: tx.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    if just > 0: tx.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    board.Add(tx)


def silk_line(x0, y0, x1, y1, w=0.15, layer=pcbnew.F_SilkS):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(x0, y0)); s.SetEnd(V(x1, y1))
    s.SetLayer(layer); s.SetWidth(mm(w))
    board.Add(s)


def silk_rect(x0, y0, x1, y1, w=0.15):
    for a in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        silk_line(*a, w=w)


# ------------------------------------------------------------------ outline (rounded rectangle)
def edge(shape, *pts):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(shape)
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(mm(0.1))
    if shape == pcbnew.SHAPE_T_SEGMENT:
        s.SetStart(V(*pts[0])); s.SetEnd(V(*pts[1]))
    else:
        s.SetArcGeometry(V(*pts[0]), V(*pts[1]), V(*pts[2]))
    board.Add(s)


r, W, H = g.CORNER_R, g.W, g.H
k = r * (1 - 0.70710678)
edge(pcbnew.SHAPE_T_SEGMENT, (r, 0), (W - r, 0))
edge(pcbnew.SHAPE_T_ARC, (W - r, 0), (W - k, k), (W, r))
edge(pcbnew.SHAPE_T_SEGMENT, (W, r), (W, H - r))
edge(pcbnew.SHAPE_T_ARC, (W, H - r), (W - k, H - k), (W - r, H))
edge(pcbnew.SHAPE_T_SEGMENT, (W - r, H), (r, H))
edge(pcbnew.SHAPE_T_ARC, (r, H), (k, H - k), (0, H - r))
edge(pcbnew.SHAPE_T_SEGMENT, (0, H - r), (0, r))
edge(pcbnew.SHAPE_T_ARC, (0, r), (k, k), (r, 0))

for i, (x, y) in enumerate(g.HOLES):
    place(lib('MountingHole', 'MountingHole_3.2mm_M3'), 'H%d' % (i + 1), 'M3', x, y).Reference().SetVisible(False)

# ------------------------------------------------------------------ power
x1, y1 = g.J1_PIN1
j1 = place(lib('TerminalBlock_Phoenix', 'TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal'), 'J1', '12V IN',
           x1, y1, 270, {'1': 'VBAT', '2': 'GND'})
place(lib('Fuse', 'Fuse_Bourns_MF-RG300'), 'F1', 'PTC 0.2A', 11.5, 9.0, 0, {'1': 'VBAT', '2': 'VFUSE'})
place(lib('Diode_THT', 'D_DO-41_SOD81_P7.62mm_Horizontal'), 'D1', '1N5819', 18.5, 21.12, 90, {'1': 'VIN', '2': 'VFUSE'})
place(lib('Capacitor_THT', 'CP_Radial_D5.0mm_P2.00mm'), 'C1', '22u 35V', 13.0, 26.0, 0, {'1': 'VIN', '2': 'GND'})
ux, uy = g.U1_PIN1
place(lib('Converter_DCDC', 'Converter_DCDC_RECOM_R-78E-0.5_THT'), 'U1', 'K7805-500R3', ux, uy, 0, {'1': 'VIN', '2': 'GND', '3': 'V5REG'})
place(lib('Capacitor_THT', 'CP_Radial_D5.0mm_P2.00mm'), 'C2', '22u 16V', 20.5, 26.5, 0, {'1': 'V5REG', '2': 'GND'})
place(lib('Diode_THT', 'D_DO-41_SOD81_P7.62mm_Horizontal'), 'D3', '1N5817', 27.82, 37.2, 180, {'1': '+5V', '2': 'V5REG'})

# ------------------------------------------------------------------ ESP32-C3 SuperMini
espnet = {'5V': '+5V', 'GND': 'GND', '3V3': '+3V3', 'IO4': 'SCL', 'IO3': 'SDA', 'IO2': 'RADAR_RX', 'IO1': 'RADAR_TX',
          'IO5': 'RADAR_OUT', 'IO7': 'LED_IO'}
pins = []
for i, n in enumerate(g.ESP_PINS_A):
    pins.append((i + 1, g.ESP_COL_A, g.ESP_ROW0 + i * g.P, espnet.get(n)))
for i, n in enumerate(g.ESP_PINS_B):
    pins.append((9 + i, g.ESP_COL_B, g.ESP_ROW0 + i * g.P, espnet.get(n)))
module('U2', 'ESP32-C3 SuperMini', pins, (g.ESP_X, g.ESP_Y, g.ESP_X + g.ESP_W, g.ESP_Y + g.ESP_L))

# ------------------------------------------------------------------ LD2410C radar, SCD40
rnet = {'VCC': '+5V', 'GND': 'GND', 'OUT': 'RADAR_OUT', 'RX': 'RADAR_RX', 'TX': 'RADAR_TX'}
module('U3', 'HLK-LD2410C', [(i + 1, g.RADAR_PIN_X, g.RADAR_PIN_Y0 + i * g.P, rnet[n]) for i, n in enumerate(g.RADAR_PINS)],
       (g.RADAR_X, g.RADAR_Y, g.RADAR_X + g.RADAR_W, g.RADAR_Y + g.RADAR_L))
snet = {'GND': 'GND', 'VCC': '+3V3', 'SCL': 'SCL', 'SDA': 'SDA'}
module('U4', 'SCD40 module', [(i + 1, g.SCD_PIN_X0 + i * g.P, g.SCD_PIN_Y, snet[n]) for i, n in enumerate(g.SCD_PINS)],
       (g.SCD_X, g.SCD_Y, g.SCD_X + g.SCD_W, g.SCD_Y + g.SCD_L))

# ------------------------------------------------------------------ LED
place(lib('Resistor_THT', 'R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal'), 'R1', '330', 29.0, 23.6, 0, {'1': 'LED_IO', '2': 'LED_DIN'})
place(lib('Diode_THT', 'D_DO-35_SOD27_P7.62mm_Horizontal'), 'D2', '1N4148', 29.0, 26.6, 0, {'1': 'VLED', '2': '+5V'})
J2X, J2Y = 26.2, 28.8
module('J2', 'LED', [(1, J2X, J2Y, 'VLED'), (2, J2X, J2Y + g.P, 'GND'), (3, J2X, J2Y + 2 * g.P, 'LED_DIN')],
       (J2X - 1.27, J2Y - 1.27, J2X + 1.27, J2Y + 2 * g.P + 1.27))

# ------------------------------------------------------------------ rule area: no copper under the ESP's antenna
def rule_area(rect):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    try: z.SetDoNotAllowZoneFills(True)
    except AttributeError: z.SetDoNotAllowCopperPour(True)
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    x0, y0, x1, y1 = rect
    o = z.Outline(); o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(mm(x), mm(y))
    z.SetZoneName('antenna keep-out')
    board.Add(z)


rule_area(g.ANTENNA_KEEPOUT)

# ------------------------------------------------------------------ silkscreen
silk_text('MICRO SENSOR  rev 1', 41.0, 39.0, 1.0, bold=True)
silk_text('12V+', 5.0 + 4.6, 15.0, 0.9, just=-1)
silk_text('GND', 5.0 + 4.6, 20.08, 0.9, just=-1)
for i, n in enumerate(g.RADAR_PINS):
    silk_text(n, g.RADAR_PIN_X - 1.2, g.RADAR_PIN_Y0 + i * g.P, 0.8, just=1)
silk_text('LD2410C', g.RADAR_X + g.RADAR_W / 2, g.RADAR_Y + g.RADAR_L / 2, 1.0)
silk_text('antenna side up', g.RADAR_X + g.RADAR_W / 2, g.RADAR_Y + g.RADAR_L / 2 + 1.6, 0.8)
silk_rect(g.RADAR_X, g.RADAR_Y, g.RADAR_X + g.RADAR_W, g.RADAR_Y + g.RADAR_L)
for i, n in enumerate(g.SCD_PINS):
    silk_text(n, g.SCD_PIN_X0 + i * g.P, g.SCD_PIN_Y + 1.7, 0.8)
silk_text('SCD40', g.SCD_X + g.SCD_W / 2, g.SCD_Y + 6.5, 1.0)
silk_rect(g.SCD_X, g.SCD_Y, g.SCD_X + g.SCD_W, g.SCD_Y + g.SCD_L)
silk_text('ESP32-C3', g.ESP_X + g.ESP_W / 2, 5.6, 0.9)
silk_text('SuperMini', g.ESP_X + g.ESP_W / 2, 7.0, 0.8)
silk_text('USB-C', g.ESP_X + g.ESP_W / 2, 1.4, 0.8)
for i, n in enumerate(['5V', 'G', '3V3', '4', '3', '2', '1', '0']):
    silk_text(n, g.ESP_COL_A + 1.4, g.ESP_ROW0 + i * g.P, 0.8, just=-1)
for i, n in enumerate(['5', '6', '7', '8', '9', '10', '20', '21']):
    silk_text(n, g.ESP_COL_B - 1.4, g.ESP_ROW0 + i * g.P, 0.8, just=1)
for i, n in enumerate(['5V', 'G', 'DIN']):
    silk_text(n, J2X - 1.3, J2Y + i * g.P, 0.8, just=1)
la = g.LED_AREA
silk_rect(*la, w=0.12)
silk_text('LED module here', (la[0] + la[2]) / 2, (la[1] + la[3]) / 2, 0.9)
silk_text('(glue face up)', (la[0] + la[2]) / 2, (la[1] + la[3]) / 2 + 1.5, 0.8)

# ------------------------------------------------------------------ the home-made footprints, as a project library
LIBDIR = os.path.join(HERE, 'microsensor.pretty')
io = pcbnew.PCB_IO_KICAD_SEXPR()
if not os.path.isdir(LIBDIR):
    io.CreateLibrary(LIBDIR)
for fp in board.GetFootprints():
    if fp.GetFPID().GetLibNickname() == 'microsensor':
        c = pcbnew.FOOTPRINT(fp)
        c.SetPosition(V(0, 0)); c.SetOrientationDegrees(0)
        for pd in c.Pads():
            pd.SetNetCode(0)
        io.FootprintSave(LIBDIR, c)
open(os.path.join(HERE, 'fp-lib-table'), 'w').write(
    '(fp_lib_table\n  (version 7)\n  (lib (name "microsensor")(type "KiCad")(uri "${KIPRJMOD}/microsensor.pretty")(options "")(descr "micro sensor board: ESP32-C3 SuperMini, LD2410C, SCD40, LED pads"))\n)\n')

# ------------------------------------------------------------------ route or finish
if not os.path.exists(SES):
    pcbnew.ExportSpecctraDSN(board, DSN)
    board.Save(PCB)
    print('no routes.ses: wrote', DSN, '- route it with Freerouting, then run again')
    sys.exit(0)

pcbnew.ImportSpecctraSES(board, SES)
# GND pour on both sides (not under the antenna: the rule area keeps it out)
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(nets['GND'])
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.4))
    z.SetThermalReliefSpokeWidth(mm(0.5))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline(); o.NewOutline()
    for x, y in ((0, 0), (W, 0), (W, H), (0, H)):
        o.Append(mm(x), mm(y))
    z.SetZoneName('GND ' + ('top' if layer == pcbnew.F_Cu else 'bottom'))
    board.Add(z)
board.Save(PCB)
# the zone filler crashes on a board made in memory: fill a freshly loaded copy
filled = pcbnew.LoadBoard(PCB)
pcbnew.ZONE_FILLER(filled).Fill(filled.Zones())
filled.Save(PCB)
print('saved', PCB, ':', len(filled.GetTracks()), 'tracks/vias')

# ------------------------------------------------------------------ fabrication files (kicad-cli)
import subprocess, shutil, zipfile
FAB = os.path.join(HERE, 'fab')
GERB = os.path.join(FAB, 'gerbers')
shutil.rmtree(GERB, ignore_errors=True)
os.makedirs(GERB)
subprocess.run(['kicad-cli', 'pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts',
                '-o', GERB + '/', PCB], check=True, capture_output=True)
subprocess.run(['kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th', '-o', GERB + '/', PCB],
               check=True, capture_output=True)
with zipfile.ZipFile(os.path.join(FAB, 'microsensor-board-gerbers.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(GERB)):
        z.write(os.path.join(GERB, f), f)
drc = os.path.join(FAB, 'drc-report.txt')
subprocess.run(['kicad-cli', 'pcb', 'drc', '-o', drc, PCB], capture_output=True)
print('fab/microsensor-board-gerbers.zip written;', [l.strip() for l in open(drc) if l.startswith('** Found')])
