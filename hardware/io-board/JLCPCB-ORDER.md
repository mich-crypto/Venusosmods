# Ordering the I/O board at JLCPCB (board + SMD assembly, through-hole by you)

The same guide as a page with tick boxes and the extras to buy: `ORDER-GUIDE.html`.

Step by step, for rev 0.5. JLCPCB changes its order pages from time to time: if a label below
looks different, pick the option with the same meaning. Prices and stock change daily.

**Cheapest way (chosen):** JLCPCB makes the board and fits the **SMD parts only**. The 14
through-hole parts (connectors, relays, the TSR-1 regulator, the front button, C82) come
loose from LCSC and you solder them: that saves JLCPCB's hand-soldering fee and the
extended-part fee of 11 BOM lines. Where JLCPCB has a basic part of the same rating, the BOM
uses it (30 of 62 lines are basic, 5 more are "preferred extended").

![Who solders what](io-board-hand-solder.png)

## 0. The files

They are already made from the final board, in `hardware\io-board` (the generator scripts were moved
to `io-board-removed-2026-11-30\tools`):

| File | Upload where |
|---|---|
| `fab\io-board-gerbers.zip` | step 1 (the PCB) |
| `fab\jlc\io-board-bom-jlc.csv` | step 3 (BOM, 62 lines, SMD only) |
| `fab\jlc\io-board-cpl-jlc.csv` | step 3 (CPL = placement, 168 parts) |
| `fab\jlc\io-board-hand-solder.csv` | step 6 (what you order from LCSC and solder yourself) |

Before ordering, check the board once more in KiCad: **Inspect → Design Rules Checker**
(0 errors, 0 warnings, 0 unconnected).

## 1. The PCB

1. Go to **jlcpcb.com**, log in, click **Order now** (or "Instant quote").
2. Click **Add gerber file** and choose `fab\io-board-gerbers.zip`.
   The viewer should show a 120 × 140 mm, **4-layer** board. Check top and bottom look right and that
   the small U-shaped slot around the humidity sensor (SHT40, near the right front corner) is there.
3. Set these options (everything else: leave the default):

| Option | Choose | Why |
|---|---|---|
| Base material | FR-4 | |
| Layers | **4** | inner layer 1 = GND plane, inner layer 2 = the charger's USB output + GND |
| Impedance control / stackup | No impedance control; take the default 1.6 mm stackup the page offers for 1 oz inner copper | the layer order is top, In1, In2, bottom – JLCPCB reads it from the file names |
| **Inner copper weight** | **1 oz** (not the 0.5 oz default) | the charger's USB output runs 78 mm on In2: 1 oz halves its loss and heating (0.5 oz: ≈ 0.27 V drop and 0.8 W at 5 V 3 A). If the page offers only 0.5 oz for 4 layers, take it: the board works, the output trace just runs warmer |
| Dimensions | 120 × 140 mm (filled in automatically) | |
| PCB qty | 5 (the minimum) | |
| Product type | Industrial/Consumer electronics | |
| Different design | 1 | |
| Delivery format | Single PCB | |
| PCB thickness | 1.6 mm | |
| PCB color | green (cheapest/fastest) | |
| Silkscreen | white (default for the colour) | |
| **Surface finish** | **LeadFree HASL** | cheap, stores and hand-solders well; small risk on the two tiny sensors (LIS3DH LGA-16, SHT40 DFN), which can be reworked. ENIG is the safer, dearer choice (flat pads); not leaded HASL (the rest is lead-free); not OSP (pads oxidise between JLCPCB's reflow and your hand soldering, 6-month shelf life) |
| Outer copper weight | 1 oz | |
| Via covering | Tented if offered, else Plugged, else Epoxy Filled & Capped (if free or cheap), else Untented | the options depend on finish and layer count; all work for this board (vias are kept clear of SMD pads; the vias inside the U3/U80 ground pads are not affected) |
| Min via hole size / diameter | 0.3 mm / (0.4/0.45 mm) | the board's vias are 0.3 mm / 0.6 mm |
| Board outline tolerance | ±0.2 mm (regular) | |
| Confirm production file | Yes (free; you approve their file before production) | |
| Mark on PCB | default, or "Remove mark" if you want no order number printed | |
| Electrical test | Flying probe fully test | |
| Gold fingers / castellated holes / edge plating | No | |

## 2. Assembly

1. Further down, switch **PCB Assembly** on.
2. Options:

| Option | Choose | Why |
|---|---|---|
| **PCBA type** | **Economic** if the page offers it for this board (4 layers, 120 × 140 mm), otherwise **Standard** | the assembly files are SMD only now, which is what Economic takes; it has a lower setup fee and no fee for "preferred extended" parts. If JLCPCB says a part needs Standard, switch |
| Assembly side | Top side | all parts are on the top |
| PCBA qty | 2 | enough for a prototype; the other 3 boards come bare |
| Tooling holes / edge rails | Added by JLCPCB (if asked) | the board has its own fiducials (FID1–FID3). SMD parts within 3 mm of an edge are only at the front and back; the left and right edges carry only through-hole parts, so JLCPCB can run the board on those edges |
| Confirm parts placement | Yes | you check the rotations before they build it (step 4) |

3. Click **Next**. Check the board preview and click **Next** again.

## 3. BOM and placement files

1. **Add BOM file**: `fab\jlc\io-board-bom-jlc.csv`.
2. **Add CPL file**: `fab\jlc\io-board-cpl-jlc.csv`.
3. Click **Process BOM & CPL**.
4. The parts list opens. Check every line:
   * Each line shows a matched LCSC part with a tick. The numbers come from `tools\lcsc.py`
     (stock checked 2026-11-29; lowest: L80 inductor 835, LIS3DH 1069, IP6520 1412, slow-blow fuses ≈ 930–1040).
   * A line marked out of stock or "shortfall": click **Search** on that line and pick an
     equivalent (same value, package and rating). For the fuses F2/F4/F5 keep a **slow-blow**
     Nano2 (0453 series), not the very-fast 0451.
   * **Extended parts** cost a one-off fee per part type (about 3 USD each); 32 lines are extended.
   * **Not in the BOM on purpose:** the through-hole parts (you solder them, step 6).
   * JLCPCB may warn that the CPL has positions for parts not in the BOM or the other way round:
     both files come from the same script and list the same 168 parts.
5. Click **Next**.

## 4. Placement preview (important)

JLCPCB's library sometimes has the part rotated differently from KiCad. In the preview, a red/green
dot or a "1" marks pin 1. Check these parts one by one and turn any wrong one with the rotate
button (90° steps) until pin 1 sits on the marked pad of the footprint:

| Part | What to check |
|---|---|
| U3 ESP32-S3 module | antenna end at the back board edge |
| U80 IP6520 (USB charger, behind J7) | the chip is turned 180°: pin 1 dot at the corner towards the inductor L80 and towards the front edge (next to C83); the exposed pad centred |
| U90 LIS3DH, U91 SHT40 | pin 1 corner |
| U60 TJA1021, U2 AP7361C, U4 ESD array | pin 1 |
| Q120–Q123 (SOT-23, EBL toggle) | the single pin on the side the footprint shows |
| U5, U6, U7, U8, U71–U73 (opto/photoMOS) | pin 1 dot |
| D1–D4, D13, D14, D61, D71–D73, D11/D12, D6, D7, D8, D120, D121 | the band (cathode) on the side the board's silkscreen shows |
| D20, D21, D31–D34, D80–D83 (ESD), D60 | bidirectional: either way round |
| D5 RGB LED, D9 and D41/D42 LEDs | pin 1 / cathode mark |
| J1, J2 (USB-C) | openings towards the board edge, the socket front flush with the edge |
| L80 inductor | not polarised; just centred on its two pads |

Then click **Next**.

## 5. Quote and order

1. Check the price summary (board + assembly + parts + extended-part fees).
2. Product description for customs: e.g. "DIY / hobby electronics" (use what fits you).
3. **Save to cart**, then **Secure checkout**. Pick the shipping method and pay — this step is yours.
4. With "Confirm production file" and "Confirm parts placement" on, JLCPCB emails you (or shows
   in your order list) the files to approve before they start: check the placement images again.

## 6. Order separately at LCSC (lcsc.com): the parts you solder

JLCPCB and LCSC belong together: LCSC can ship in the same parcel as the boards if the site offers
"combine shipping" or "add to JLCPCB order". All numbers are in `fab\jlc\io-board-hand-solder.csv`;
quantities below are **per board** (for 2 boards order twice as many).

**Ready to upload:** `fab/lcsc/io-board-lcsc-bom.csv` in LCSC's **BOM Tool** (lcsc.com → BOM Tool → upload,
then check that "Quantity" and "LCSC Part Number" are matched to the right columns), or paste
`fab/lcsc/io-board-lcsc-quick-order.txt` (one `part number,quantity` per line) into a quick-order / batch-add box.
Both files hold one board plus one spare button (SW3).

| Qty | Refs | Part | LCSC |
|---|---|---|---|
| 1 | J4 | Molex Micro-Fit 43045-0600 (ST1, EBL) | C127367 |
| 1 | J6 | Molex Micro-Fit 43650-0600 (ST2, fresh) | C492352 |
| 1 | J7 | Molex Micro-Fit 43650-0500 (ST3, grey) | C492351 |
| 1 | J5 | WAGO 2604-1104 push-in, lever, 5 mm, 4-pole (12 V AUX, CP plus) | C3309598 |
| 2 | J11, J12 | WAGO 2601-1103 push-in, lever, 3.5 mm, 3-pole (outputs) | C7472698 |
| 1 | J10 | WAGO 2601-1104 push-in, lever, 3.5 mm, 4-pole (inputs) | C7472748 |
| 2 | J8, J9 | Connfly DS1133-S60BPX RJ12 (Truma) | C77859 |
| 2 | K1, K2 | Songle SRD-12VDC-SL-C relay | C30431 |
| 1 | U1 | Traco TSR 1-2450 (5 V regulator) | C53183920 |
| 1 | SW3 | Alps SKHHLQA010 right-angle button (front plate, EBL on/off) | C125034 |
| 1 | C82 | 100 µF 16 V polymer, radial 5 mm (charger output) | C46550447 |

No plugs to order: the WAGO terminals take the wires directly (strip 9–11 mm for J5, 8–9 mm for
the others; push a solid wire or a ferrule straight in, or lift the lever for a stranded wire).
LCSC stock of the WAGO parts is small (about 100–200 each): order them together with the board.
Order a spare button in case one gets bent.

## 7. Soldering the through-hole parts

The picture at the top shows where each part goes (orange). Order of work: low parts first.

1. **C82** (polymer capacitor): the **+ lead (longer) into the square pad**.
2. **SW3** button and **U1** (TSR-1, pin 1 marked on its side and on the silkscreen).
3. **J4, J6, J7** (Micro-Fit), **J10, J5, J11, J12** (WAGO): wire openings towards the board edge,
   levers on top; each pole has two pins, solder both.
4. **J8, J9** (RJ12 sockets): they click into their holes; openings to the right edge.
5. **K1, K2** relays last (tallest).

For each part: push it flat onto the board, solder **one** pin, check that it sits flat and
straight, reheat that pin if not, then solder the rest. Large pins on GND or 12 V (relays, J5)
need a bigger tip and a few seconds more heat because of the copper planes.

## 8. When the boards arrive

Follow [BENCH-TEST.md](BENCH-TEST.md) on the desk with a current-limited supply before the board
goes into the van, and test the USB-C charging port with a USB-C power meter before plugging in
the tablet.
