# Enclosure

Two rounded cubes, styled after the "glowing top" desk sensors (e.g. AirCube): the bottom half is opaque and the top half is diffused.

| | Presence cube | Air-quality cube |
|---|---|---|
| Outside size | 36.2 × 36.2 × 26.2 mm | 36.2 × 36.2 × 26.2 mm |
| Parts | `presence_cube_base.stl`, `presence_cube_top.stl`, `presence_cube_led_bridge.stl` | `air_quality_cube_base.stl`, `air_quality_cube_top.stl`, `air_quality_cube_led_bridge.stl` |
| Plastic | about 12 g | about 12 g |
| Vents | base, far end only (ESP heat) | base: long wall beside the SCD40 and far end |
| LED bridge | spans the ESP half only, so nothing sits above the radar antenna | sits in the middle of the box, clear of the SCD40 |

![Air-quality cube](../renders/air_green.png) ![Presence cube opened](../renders/presence_open.png)

## Features

- **Two-part shell:** the base holds the board stack. The top cap pushes on with an inner lip, which is joined to the cap wall all the way round.
- **Rails:** the base floor has a **slotted rail**, 4 mm tall with a 1.0 × 2.5 mm slot, under row A. The trimmed pin tails press into it. A **plain rail** under row B supports the other edge.
- **Hold-downs:** two posts and a pad inside the cap press on the ESP's bare edge and on the USB-C socket.
- **USB-C:**
  - A 9.8 × 4.0 mm slot for the socket, plus a recess for the plug body.
  - There's a 1.0 mm web between the recess and the socket, so the plug sits about 1 mm short of the socket face, like on a phone.
  - Plug bodies up to 12.6 mm wide fit.
- **Even glow:**
  - The LED sits on a white drop-in bridge about 10–12 mm below a 1.0 mm translucent cover.
  - Directly above the LED, the cover thickens to 2.6 mm, fading back to 1.0 mm over an 11 mm radius. That soaks up the hot spot.
- **Mounting:** flat bottom for VHB tape.

## Printing at JLC3DP (SLA resin)

| Part | Material | Finish |
|---|---|---|
| Top caps | **8001 Resin – Translucent** | default (supports removed, no sanding) |
| Bases + LED bridges | white resin (e.g. 9000R / 8228) | default |

- **Don't use "Transparent" 8001.** JLC sands and oil-sprays it, so it comes out clear: the LED would show as a dot, not a glow.
- **Heat:** resin softens at roughly 46–60 °C and degrades in UV. Mount the cubes out of direct sun; a closed van gets hotter than that in summer.
- **DFM history:** the first upload was flagged for two problems, both now fixed:
  - A vent slot cut through a rounded corner, leaving a 0.13 mm sliver.
  - The cap lip was attached only through the posts.

  Current files: each part is one watertight piece, and the thinnest wall is 0.95 mm (≥ 1.0 mm almost everywhere).

## Printing yourself (FDM)

- **Material:** PETG or ASA, 0.2 mm layers, 3 walls, no supports.
- **Orientation:** bases floor-down; top caps top-face-down.
- **Top caps:** natural/white PETG at **100 % infill**, or the infill pattern shows through the glow.

## Regenerating the files

```
pip install manifold3d trimesh numpy
python cad/scripts/cube.py            # writes cad/stl/*.stl and cad/build/* (viewer parts)
python cad/scripts/viewer_build.py    # rebuilds drawings/case-3d-viewer.html
```

All dimensions are at the top of `cube.py`:
- `IN`: inner cavity
- `HI`: inner height
- `HS`: split height
- `W`, `F`, `TOP`: wall, floor and top thickness
- `CLR`: lip clearance
- the `pres_bridge` / `aq_bridge` dicts: LED bridge positions
