## S2 control board (Smart Water Station), PCB rev A1

**What it is.** The S2 control board runs the Smart Water Station's pump controller. It is a 110 mm x 85 mm, two-layer, 1.6 mm FR-4 board with an ESP32-S3-WROOM-1 module. Power comes from a 12 V solar panel and a 12.8 V LiFePO4 battery, through reverse-polarity protection and an LMR16030 buck (5 V) into an AP2112K LDO (3.3 V). On board are a DS3231 RTC with coin cell, a TPS3431 watchdog, USB-C for programming and power, and switched sensor rails. Field connectors run along the left and bottom edges: panel, charger and battery terminals; 12 V pilot-relay coil drive; clamp-CT jack; ultrasonic, DS18B20 and flow-sensor JST XH headers; and float switches. No net on the board carries 230 V. The schematic is held as code in `s2_control_board.py` (109 parts, 61 nets).

**What's done.**
- Placement (`layout/build_pcb.py place`) has 0 courtyard overlaps. Wire entries and plug mouths face the nearest board edge. J7–J9 have 3 mm between housings, and there is a 3.5 mm grip zone behind each.
- Every net is routed by a scripted two-layer maze router (`layout/route_pcb.py`, using pcbnew with A* in C; no autorouter): 1022 tracks and 477 vias. The vias break down as about 180 GND stitching vias, 17 in exposed pads, and fan-out and signal vias.
- Copper widths:
  - Power nets: 1.2 mm, necked down only at pads.
  - 3V3 and the switched rails: 0.6 mm.
  - Signals: 0.25 mm.
  - USB: 0.2 mm.
- GND is poured on both layers. The ESP32 antenna keep-out has no copper on either layer.
- Release files in this folder:
  - Gerbers + Excellon drill: `s2-control-gerbers.zip` (JLCPCB layer set)
  - BOM with LCSC numbers: `s2-control-bom.csv`
  - Pick-and-place: `s2-control-cpl.csv` (origin at the board's lower-left corner)
  - Top and bottom plots: `s2-control-top/bottom.svg/.png` (KiCad 7 has no 3D render in kicad-cli)
  - DRC report: `s2-control-drc.rpt`
  - Board and project: `s2-control.kicad_pcb` / `.kicad_pro`

**DRC result** (KiCad 7.0.11, run through `pcbnew.WriteDRCReport`, zones refilled, no schematic parity because there is no drawn schematic): **0 errors, 0 unconnected items.** There are 155 warnings, all cosmetic or bookkeeping:
- 109 footprints carry no library nickname because they were loaded by script.
- 42 silkscreen overlaps or silkscreen over copper.
- 4 silkscreen past the board edge at U1 and J4.

**Not verified.**
- **Substitute footprints.** The KiCad 7 library lacks the named parts, so substitutes were used: L1 (SRP5030T for APS0550M8R2F), SW1–SW4 (B3U-1000P for TS-1088), U9 (generic VSON-8 3x3 for TI DRB0008A) and J6 (PJ320D for PJ-320A-4P). Their pads have not been compared with the real parts' datasheets. J7 and J12 footprints are also unchecked against the LCSC parts.
- **Fuse placement.** The netlist puts F1 (2 A PTC) in the battery path and F2 (5 A blade, hand-fitted, no LCSC stock) in the panel path. The earlier layout plan described F2 in the battery path, and nobody has confirmed which is intended.
- **Connector orientation.** The orientation of the terminal blocks (J1–J3 at 270°, J5 and J10 at 0°) assumes the KiCad Phoenix footprint's wire entry is on its +y side. J4 (USB-C) was turned 180° so its mouth faces the edge. Check both on the 3D view or a printout.
- **Routing quality.**
  - The buck switch node is about 20 mm of track rather than minimal.
  - The CT input was not kept 10 mm from the switch node.
  - The USB pair is not impedance-controlled.
  - Power traces neck to 0.25–0.5 mm at small pads.
- **Assembly data.** CPL rotations have not been checked against JLCPCB's part orientations. Diode and LED polarity marks have not been checked against the parts.
- **No hardware testing.** No board has been built, powered or tested, and nothing has been ordered.
