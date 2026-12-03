# I/O board rev 0.5 – case (3D-printed)

Parametric OpenSCAD model: [`io-board-case.scad`](io-board-case.scad). Every opening is placed from
the rev 0.5 KiCad board (`../io-board.kicad_pcb`: outline, mounting holes H1–H4, connector courtyards),
so the case fits the board as ordered; the board itself is not changed.

| Case open (seen from the back) | Front plate |
|---|---|
| ![open](render-open.png) | ![front](render-front.png) |

## Sizes

| | |
|---|---|
| Box outside | **126 × 55 mm**, **167 mm deep** behind the front plate (170 mm with the plate) |
| Front plate | 150 × 75 × 3 mm, overlaps the LT 100 opening (≈ 135 × 60 mm) by 7.5 mm on every side |
| Board | on 4 standoffs, 5 mm above the floor; 22 mm clear above the board up to the tray/lid split, 43 mm up to the lid |

> **Check the depth before printing.** The ST1/ST2/ST3 Micro-Fit plugs face the front plate, so
> the case has a **24 mm cable chamber** between the board's front edge and the plate (the mated
> plug plus a bend in its cable). That makes the box 167 mm deep behind the plate, more than the
> 145 mm planned earlier; the depth measured behind the panel was "at least 150 mm". Measure the
> real depth. If it is short, `plug_room` (in the .scad) can go down to about 15 mm with tight
> cable bends; below that the plugs don't fit.

## Parts

| File | What | Print |
|---|---|---|
| `io-board-case-tray.stl` | Floor, side and back walls up to 22 mm above the board, standoffs, plate bosses, guides for the push-rod and light pipes | floor down, no supports |
| `io-board-case-lid.stl` | Top, upper walls, 4 hollow pillars that clamp the board onto the standoffs | top down, no supports |
| `io-board-case-plate.stl` | Front plate with USB-C cut-out, push-rod hole, 2 light-pipe holes, vent slots for the SHT40, engraved labels | face down |
| `io-board-case-pushrod.stl` | Push-rod for SW3 (nub 2 mm proud of the plate) | standing |

PETG or ASA (it sits in a van wall: PLA softens in summer heat). 0.2 mm layers, 3 walls, 20 % infill.

## Openings – every plug on the board

Checked against the rev 0.5 board: all 12 connectors (J1, J2, J4–J12; J3 was removed in rev 0.5),
the 3 buttons and the 2 front LEDs. Positions from the KiCad footprints, heights above the board from
the datasheets.

| Plug | Part | Where on the board | In the case | Height / fit |
|---|---|---|---|---|
| J1 programming | USB-C GCT USB4105 | back edge, x 120 | back wall, 13 × 8 mm window | shell 3.3 mm; sticks out 0.5 mm, inside the window |
| J2 tablet | USB-C GCT USB4105 | front edge, x 113.8 | chamber → panel USB-C extension in the plate | sticks out 0.5 mm into the chamber |
| J4 ST1 EBL | Micro-Fit 43045, 2 × 3 | front, x 120–134 | cable chamber, cable out through floor slot / left notch | face 2.2 mm inside the board edge |
| J6 ST2 fresh | Micro-Fit 43650, 1 × 6 | front, x 135–158 | cable chamber | face 3.6 mm inside the edge |
| J7 ST3 grey | Micro-Fit 43650, 1 × 5 | front, x 159–179 | cable chamber | face 3.6 mm inside the edge |
| J5 power | WAGO 2604-1104 | left, y 188–212 | left wall window | 16.7 mm above the board (window 22 mm); wire face flush with the outside wall |
| J11 OUT1 | WAGO 2601-1103 | left, y 146–159 | left wall window | 12.75 mm |
| J12 OUT2 | WAGO 2601-1103 | left, y 170–183 | left wall window | 12.75 mm |
| J10 inputs | WAGO 2601-1104 | right, y 129–145 | right wall window | 12.75 mm |
| J8 Truma | RJ12 Connfly DS1133-S60 | right, y 148–161 | right wall window, 14.4 mm wide | about 13–16 mm |
| J9 Truma | RJ12 Connfly DS1133-S60 | right, y 165–178 | right wall window, 14.4 mm wide | about 13–16 mm |
| SW3 12 V on/off | Alps SKHHLQA010 | front, x 187.4 | push-rod through the plate | plunger at the board edge, rod tip 0.3 mm before it |
| SW1 RESET, SW2 BOOT | XKB TS-1187A | back, x 192 / 203 | 3 mm pin holes in the lid | – |
| D9 "12 V on", D5 status | 0603 LED, SK6812MINI-HS | front, x 203.8 / 209.6 | 3 mm light pipes | rod 1.7 mm above the board |

Other openings: lid vent slots over the USB charger (U80/L80), plate vent slots in front of the SHT40 (U91).

The side windows are open to the top of the tray wall, so the board drops in from above with the
WAGO terminals and RJ12 sockets in their windows; the lid closes them.

## Bought parts

| Qty | Part |
|---|---|
| 4 | M3 × 40 cylinder-head screws (ISO 4762 / 7380): lid → board → standoff. Self-tapping into the printed 2.6 mm pilot holes |
| 4 | M3 × 10 countersunk screws: front plate → tray and lid bosses |
| 4 | M4 countersunk screws (or what the panel needs): flange → van panel. These also hold the case still for the tilt sensor |
| 2 | 3 mm acrylic (PMMA) rod: light pipes, **28 mm** (D9, "on") and **30 mm** (D5, status), measured from the plate's front face. Cut the inner end at 45°, slope facing down, so it catches the LED's light; a drop of glue at the plate |
| 1 | USB-C panel-mount extension, female in the plate, male into J2, rated 3 A / 20 W PD or more; a 90° male end and 15–30 cm of cable fit the chamber best. **Measure its screw pitch and set `usbc_pitch`** (default 28 mm) and `usbc_cut` before printing the plate |

J2 sits 24 mm behind the plate, so the tablet can't plug into it directly: the extension carries
it to the plate. Check the charger through the extension with the USB-C power meter (BENCH-TEST).

## Assembly

1. Solder and test the board first (BENCH-TEST.md).
2. Push the push-rod into its guide tube in the tray from the front (collar first goes in, nub
   points to the front).
3. Drop the board in, onto the 4 standoffs.
4. Screw the panel USB-C socket into the plate and plug its other end into J2.
5. Put the plate on (the push-rod nub through its hole) and screw it to the tray bosses.
6. Put the lid on, 4 × M3 × 40 through the pillars and board into the standoffs, 2 × M3 × 10
   through the plate into the lid bosses. Don't over-tighten: the pillars clamp the board.
7. Push the two light pipes in through the plate until they are flush.
8. Press the nub: SW3 should click. If it doesn't, or is pressed all the time, change `sw_z`
   (plunger height) or the rod length and reprint the push-rod only.

## Values to check on the real parts

The model uses these from datasheets / footprints; check them on the delivered board and change
them at the top of the .scad if they differ:

* `sw_z = 1.8` – SW3 (Alps SKHHLQA010) plunger centre above the board.
* Connector heights for the side windows are covered by the 22 mm window height; the WAGO levers
  are operated with the lid off.
* `usbc_cut`, `usbc_pitch` – the USB-C panel socket you buy.

## Rebuilding the STLs

```
for p in tray lid plate pushrod; do
  openscad -D "part=\"$p\"" -o io-board-case-$p.stl io-board-case.scad
done
```

`part="assembly"` and `part="open"` show the case with a simple board model (blocks at the real
part positions) for checking.
