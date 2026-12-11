# Smart Water Station S2: control board (rev A0)

This repository holds the control board of a solar-powered water pumping station, built around an ESP32-S3. The board measures tank level switches, water flow, temperature and pump current, keeps time on a DS3231, and drives the 12 V coil of a pilot relay that sits in a separate mains bay. No net on the board carries 230 V.

## Status

Rev A0 is placed but not routed. The schematic is held as Python in `s2_control_board.py`, because KiCad could not be installed where the design was made. Running the script writes the KiCad netlist, the bill of materials, the list of off-board parts and an electrical rules check. The current check reports 109 parts, 61 nets, 314 pins, 0 errors and 0 warnings. That check does not replace a KiCad ERC on a drawn schematic.

## Rebuilding the outputs

```
python3 s2_control_board.py
```

This regenerates `s2-control.net`, `s2-bom.csv`, `s2-offboard.csv` and `s2-erc.txt`. To start a layout, open Pcbnew and use File > Import > Netlist with `s2-control.net`. The placed board is `layout/s2-control.kicad_pcb`, and `layout/s2-control.dsn` exports it for an autorouter.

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
| `layout/` | Placed KiCad board, placement script, placement report and Specctra DSN |
| `wokwi/` | Firmware simulation: sketch, wiring table and diagram |

## Open work

The board still needs routing, a KiCad DRC, and a hand check of footprint pad numbering beyond the diodes, transistors and P-FET.
