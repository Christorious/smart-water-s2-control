# Smart Water Station S2: control board (rev A0)

This repository holds the control board of a solar-powered water pumping station, built around an ESP32-S3. The board measures tank level switches, water flow, temperature and pump current, keeps time on a DS3231, and drives the 12 V coil of a pilot relay that sits in a separate mains bay. No net on the board carries 230 V.

## Status

Rev A0 is placed, fully routed and exported for fabrication. KiCad 7.0.11 reports 0 DRC errors and 0 unconnected items on the routed board. The 155 remaining DRC entries are warnings: 109 footprints carry no library nickname because a script loaded them, 42 silkscreen items overlap each other or copper, and 4 silkscreen lines run past the board edge at U1 and J4. The board carries 1499 track and via items on two layers, with a GND pour on B.Cu.

The schematic is held as Python in `s2_control_board.py`. Running it writes the KiCad netlist, the bill of materials, the list of off-board parts and an electrical rules check, which reports 109 parts, 61 nets, 314 pins, 0 errors and 0 warnings. That check does not replace a KiCad ERC on a drawn schematic.

Routing was done by a grid A* router written for this board (`layout/route_pcb.py` with `layout/astar.c`), not by a general-purpose autorouter. The board has not been built or tested in hardware.

## Rebuilding the outputs

```
python3 s2_control_board.py
```

This regenerates `s2-control.net`, `s2-bom.csv`, `s2-offboard.csv` and `s2-erc.txt`. To start a layout, open Pcbnew and use File > Import > Netlist with `s2-control.net`. The placed board is `layout/s2-control.kicad_pcb`. `layout/build_pcb.py place` rebuilds the placement, `layout/route_pcb.py` routes it, `layout/drc.py` runs the design rule check and `layout/export_release.py` writes the fabrication files to `release/`.

## Folder guide

| Path | Contents |
|---|---|
| `s2_control_board.py` | Schematic as code, with the ERC |
| `s2-control.net` | KiCad netlist (version E) |
| `s2-bom.csv` | Bill of materials in JLCPCB layout |
| `s2-offboard.csv` | Parts wired to the board but not soldered on it |
| `s2-erc.txt` | Result of the script's rules check |
| `design-notes.md` | Design decisions and the reasoning behind each |
| `icd-addendum.md` | Interface changes made for this board |
| `layout-plan.md` | Placement plan |
| `layout/` | Placement, routing, DRC and export scripts, with the placed and routed boards |
| `release/` | Gerbers and drill files (zip), BOM with LCSC numbers, pick-and-place, top and bottom plots, DRC report, final KiCad board, `README-s2.md` |
| `wokwi/` | Firmware simulation: sketch, wiring table and diagram |

## Open work

Before ordering, the pads of the substituted footprints (L1, SW1 to SW4, U9, J6, J7 and J12) should be checked against the real parts, the wire-entry side of each screw terminal confirmed in a 3D view or on a 1:1 printout, and the pick-and-place rotations checked against JLCPCB's part orientations. The netlist places the 2 A PTC F1 in the battery path and F2 in the panel path, which differs from the earlier layout plan. The buck switch node runs about 20 mm of track, the 10 mm spacing between the current-transformer input and that node was not enforced, and the USB pair is not impedance-controlled.
