# S2 control board: layout plan, rev A0 (2026-11-10)

KiCad cannot be installed in this build environment, so this plan is written to be followed in Pcbnew after importing `s2-control.net` (File > Import > Netlist). Every footprint in the netlist is named from the standard KiCad libraries.

## Board

Two layers, 1.6 mm FR-4, 1 oz copper, 100 mm x 80 mm as a starting outline with four M3 holes 4 mm in from each corner. The bottom layer is a solid GND pour, broken only where a trace must cross; the top carries signals and is filled with GND around them, stitched to the bottom every 5 to 8 mm.

## Zones, left to right

The power entry sits on the left edge: J1 (solar panel), J2 (link to the CN3791 charger), J3 (battery), F1, F2, TVS1, the reverse-polarity FET Q3 with D5 and R7, then the input filter L2, C7 and C8. The LMR16030 buck (U2, C1, D1, L1, R1 to R3, C6, C9, C10) follows directly, with the AP2112K LDO and its capacitors next to it. The ESP32-S3 module occupies the right edge with its antenna end overhanging the board edge or, failing that, a copper-free keep-out on both layers for the full antenna width and at least 15 mm back from the edge, per Espressif's module guidance. Screw terminals J5 and J10, the jack J6 and the XH headers J7 and J8 line the bottom edge so that all field wiring leaves on one side. USB-C (J4) and the debug header J12 go on the top edge near the module. The RTC, coin cell, LEDs and buzzer fill the middle.

## Routing rules

The battery path from J3 through F2, Q3 and the input filter carries up to 5 A and should be a top-layer pour or a trace at least 2.5 mm wide (IPC-2221 external layer, about 10 °C rise). The 5 V rail out of the buck is 1.0 mm, 3V3 is 0.6 mm, the coil drive to J5 is 0.5 mm and general signals are 0.25 mm with 0.2 mm clearance, which every common fab accepts.

The buck needs the most care. The input capacitors C7 and C8 go within 3 mm of U2's VIN and GND pins, the switch node joining U2, D1 and L1 stays as small as possible and away from every analog trace, and the feedback divider R1 and R2 sits beside the FB pin with its top tapped at the output capacitors, not at L1. U2's thermal pad needs at least six 0.3 mm vias into the bottom GND pour.

The CT input from J6 through R19 to R21, C15, D2 and D3 to IO4 should be short, routed over unbroken ground, and kept at least 10 mm from the buck switch node and the J5 coil wiring. The battery divider R22 and R23 with C18 belongs next to IO1 rather than next to J1, so that the high-impedance node stays short. The USB pair from J4 through U10 to IO19 and IO20 runs as a 90 Ω differential pair, about 0.2 mm traces with 0.15 mm gap over solid ground on 1.6 mm board, as short as possible.

## Checks before release

Run KiCad ERC and DRC, confirm the J6 PJ-320A-4P, J7 XH-4 and J12 footprints against the LCSC parts in the BOM, and check that D9 to D11 and the SOD-323 diodes face the right way on the silkscreen.

## Rev A1 layout as built (2026-12-11)

KiCad 7.0.11 was installed and the board is now placed and routed by script: `layout/build_pcb.py place` (placement), `layout/route_pcb.py` (own two-layer grid router, no autorouter jar), `layout/drc.py` (KiCad DRC through pcbnew) and `layout/export_release.py` (fab package in `release/`). What differs from the plan above:

- **Board** is 110 mm x 85 mm (not 100 x 80), M3 holes 3.5 mm in from each corner.
- **Current rating.** F1 is a 2 A PTC, so the battery path is limited to about 2 A, and a 20 W panel gives about 1.2 A. The 5 A / 2.5 mm figure above is replaced by the Power net class at 1.2 mm (about 2.7 A at 10 °C rise, IPC-2221 external, 1 oz), necked to 0.5 mm or 0.25 mm only at fine-pitch pads. Netlist note: F1 (not F2) is in the battery path; F2 (5 A blade) is in the panel path J1 → F2 → D4.
- **Net classes:** Power 1.2 mm (PV_\*, BAT_\*, VIN_FILT, BUCK_SW, 5V, VBUS, K1_COIL_LO), Rail3V3 0.6 mm (3V3, 3V3_SW, 5V_SW), GND 0.6 mm, Default 0.25 mm; clearance 0.2 mm in every class (Power was 0.25, which the USB-C footprint's own VBUS/GND pad spacing cannot meet). USB D+/D− and CC are routed at 0.2 mm but not as a controlled-impedance pair.
- **Footprint substitutes** (KiCad 7 library lacks the named parts): L1 L_Bourns_SRP5030T for SRP5050FA/APS0550M8R2F, SW1–SW4 SW_SPST_B3U-1000P for TS-1088, U9 VSON-8-1EP 3x3 for TI DRB0008A, J6 Jack_3.5mm_PJ320D for PJ-320A. U1's library 0.2 mm EP vias are removed and replaced by nine 0.3 mm vias.
- **Placement changes:** J1–J3 turned to 270° and J6 to 90° so wire entry / plug mouth face the board edge; J4 (USB-C) turned to 180° so its mouth faces the top edge; J7–J9 spread to 3 mm between housings with their resistors 3.5 mm back; buzzer BZ1 and Q2 moved up beside J2; Q4/Q6/U9 groups moved up out of the connector strip; U1's support parts set 1.6 mm from the module for a routing channel.
- **GND:** pours on both layers, every SMD GND pad fanned out to a via, 6 vias in U2's thermal pad, about 180 stitching vias. U1's antenna sits on the board edge with the footprint keep-out (no copper, both layers) left empty.
- Not met from the plan: the switch node (U2.8–C1–D1–L1) is about 20 mm of 1.2 mm track rather than minimal, and the CT path and 10 mm spacing from the switch node were not enforced by the router.
