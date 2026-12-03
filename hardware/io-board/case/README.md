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

## Openings

| Where | For |
|---|---|
| Left wall | J11 OUT1, J12 OUT2, J5 power (WAGO wire entries; J5 sits flush with the outside wall) |
| Right wall | J10 inputs (WAGO), J8 / J9 Truma RJ12 |
| Back wall | J1 programming USB-C (13 × 8 mm, room for the plug's moulding) |
| Lid | 2 pin holes over RESET (SW1) and BOOT (SW2); 6 vent slots over the USB charger (U80/L80) |
| Front plate | panel USB-C socket, SW3 push-rod, light pipes for D9 (green "12 V on") and D5 (status), vent slots in front of the SHT40 |
| Cable chamber | slot in the floor under ST1–ST3 and a notch in the left wall: the EBL and tank cables leave there |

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
