# Smart Water Station S2: control board, rev A0 (2026-11-10)

## What is here

KiCad could not be installed in the build environment, so the schematic is held as code in `s2_control_board.py`. Running it writes `s2-control.net` (KiCad netlist, version E, which Pcbnew imports through File > Import > Netlist), `s2-bom.csv` (JLCPCB layout, 63 lines), `s2-offboard.csv` (items wired to the board but not soldered on it) and `s2-erc.txt`. The ERC in the script checks that every pin is either wired or marked no-connect, that no net has a single pin, that no net has two driving outputs and that every power input sees a source or flag. The current result is 109 parts, 61 nets, 314 pins, 0 errors and 0 warnings. It does not replace a KiCad ERC on a drawn schematic, and footprint pad numbering has been checked by hand only for the diodes, transistors and the P-FET.

The board ends at J5 (12 V coil drive for the pilot relay) and J6 (clamp-CT input). No net on it carries 230 V, which is the reading of 07-Safety section 7.1 that the design rests on.

## Contradictions between the documents, with the default taken

**Pilot relay K1 and 230 V.** The ICD places K1 on the control PCB, but its contacts switch the 230 VAC coil of contactor K2, which would bring mains onto the board and break section 7.1. K1 is moved to the mains bay as a DIN-rail relay with a 12 VDC coil (confirmed by Christian on 2026-11-10). The board supplies switched 12 V on J5 through Q1 and carries the flyback diode D6, which the ICD omits.

**TVS on the panel input.** Section 7 specifies SMBJ16A across the panel, yet a nominal 12 V, 20 W panel has an open-circuit voltage near 21 to 22 V, above the SMBJ16A breakdown of about 17.8 V, so the TVS would conduct whenever the panel is unloaded in sun. SMBJ24A is fitted instead.

**Regulators and sleep current.** The ICD uses MP1584 and AMS1117. The AMS1117 alone draws about 5 mA of quiescent current, three orders of magnitude above a deep-sleep budget measured in tens of microamperes. Both are replaced by the LMR16030 buck and AP2112K LDO from the compressor-control board, whose quiescent currents are roughly 40 µA and 55 µA.

**Power budget.** Document 05 lists the flow sensor, CT and DS18B20 at 5 mA continuous yet books them as 0.0004 Wh/day; 5 mA at 3.3 V for 24 h is about 0.40 Wh/day. Document 05 then totals 0.6 Wh/day and the ICD quotes 0.15 to 0.4 Wh/day, and neither figure follows from the line items. The 10 s/day active time also conflicts with TRS-03 (sampling every 30 to 60 s) and TRS-06 (remote commands acted on within 5 s), which together rule out long deep sleep. A modem-sleep design lands near 1.5 to 3 Wh/day, which the 128 Wh battery still covers for more than seven days without sun. The board therefore power-gates the sensors (Q6 for 3V3_SW, Q7 for 5V_SW, controlled by SENS_EN on IO5) so that the firmware can choose either strategy.

**CT bias.** The 1.65 V bias divider draws current whenever 3V3 is on. It now hangs from 3V3_SW (R19, R20 at 22 kΩ with C15 at 10 µF), so it is off while the sensors are off.

**SCT013 variant.** Christian chose a 3 HP pump and the SCT013-030 on 2026-11-10. The -030 has an internal burden and gives 1 V RMS at 30 A, so R21 stays DNP. A 3 HP single-phase motor on 230 V runs at roughly 15 A (2.24 kW at a power factor near 0.8 and efficiency near 0.8), which is ±0.71 V peak around the 1.65 V bias. Full scale, 30 A RMS, reaches ±1.41 V peak, or 0.24 to 3.06 V. Inrush of five to six times running current saturates the reading for a few hundred milliseconds, and D2 and D3 clamp it. The firmware converts with I_rms = 30 x V_rms, where V_rms is taken over whole mains cycles after subtracting the measured bias.

**Battery voltage.** The MQTT health message reports vbat, but no pin measures it. IO1 (ADC1_CH0) now reads the battery through R22 (1 MΩ) and R23 (150 kΩ), which maps 14.6 V to 1.90 V.

**Flow sensor level.** The YF-S201 can drive its output to the 5 V supply, while the ICD pulls it up to 3V3 on a 3.3 V GPIO. The pull-up R10 (4.7 kΩ) goes to 5V_SW and the signal passes through the R36/R37 divider before IO12.

**Missing pull-ups.** The ICD shows no I2C pull-ups; R26 and R27 (4.7 kΩ to 3V3_SW) are added. The DS3231 SQW line gets R28 (100 kΩ) to the always-on 3V3 so that an RTC alarm can wake the MCU while the sensor rail is off; the firmware must set BBSQW.

**Watchdog and sleep.** The TPS3431 from the compressor board would reset the MCU during deep sleep. Its EN pin is tied to PUMP_CTRL, so the watchdog is armed only while the pump is commanded on, and WDI is kicked from IO21. A watchdog reset floats IO11, R17 pulls it low and the pump drops out, which satisfies TRS-09.

**Strapping pins.** IO3 is sampled only when the STRAP_JTAG_SEL eFuse is burned, so using it for ECHO is safe on a stock module. IO0 keeps its 10 kΩ pull-up and BOOT button. IO19 and IO20 carry native USB, protected by U10 (USBLC6-2SC6). IO35 to IO37 belong to the octal PSRAM of the N16R8 and are left unconnected.

**Smaller points.** TRS-05 rates the relay path for pumps up to 1.5 HP, while document 06 section 6.6 says a 16 A relay is fine only up to 0.5 HP; a 1.5 HP single-phase motor also strains the 10 A F3. Leak detection through the flow sensor needs 5V_SW powered whenever the pump is off, which costs current.

## GPIO changes the ICD needs

IO1 becomes VBAT_SENSE, IO5 becomes SENS_EN and IO21 becomes WDT_KICK. RXD0 and TXD0 go to the debug header J12. IO35 to IO42 and IO45 to IO48 are unused.

## Remaining decisions (defaults confirmed by Christian on 2026-11-10; see icd-addendum.md)

**Sleep strategy.** The firmware should use light sleep with WiFi modem sleep, waking every 30 to 60 s to sample (TRS-03) and keeping the MQTT session alive so a command lands within 5 s (TRS-06). SENS_EN switches the sensor rails on only for each sample, and for the whole run whenever the pump is on, so flow and current are watched continuously while water moves. Deep sleep with RTC alarm wake stays available on the same board as a low-battery mode. The expected draw is 1.5 to 3 Wh/day.

**ICD pin changes.** The ICD should adopt IO1 = VBAT_SENSE (ADC1_CH0), IO5 = SENS_EN (high turns both switched rails on), IO21 = WDT_KICK (toggled while the pump runs, at the period the compressor firmware uses with the same 12 nF CWD capacitor; check against the TPS3431 datasheet), and RXD0/TXD0 on J12.

## Known behaviour to check on the bench

When the board runs from USB alone, VBUS reaches 5 V through D8 and back-feeds the buck input through the high-side body diode, lifting VIN_FILT to about 4.3 V. The LMR16030 stays below UVLO and the leakage path is a few hundred microamperes, but it is worth confirming.

## BOM status

LCSC numbers marked "compressor BOM" were copied from the existing compressor-control BOM. Those marked "JLCPCB search 2026-11-10" came from a JLCPCB parts search on that date, and every line except F2 and J10 now has one. Substitutions: C13 is FOJAN FCC0805X226M250FT (22 µF, 25 V X5R) for the Samsung part; C16 is FOJAN FCC0603B103K500CT; D11 is a yellow KT-0603Y for amber; U8 is DS3231SN#T&R (C9866). The green LED KT-0603G has a 3.1 V forward voltage, so on 3.3 V its 220 Ω gives only about 1 mA; the matching resistor could drop to about 47 Ω if it looks too dim. J6 (PJ-320A-4P DIP, C18185602), J7 (JST B4B-XH, C144395) and J12 (C2337, a 1x40 strip) need their footprints checked against these parts. F2 (fuse holder) has no JLCPCB stock match and J10 (KF128-5.08-4P, C5296490) shows zero stock; both are hand-fitted. Nothing has been ordered.

## Bench test

wokwi/ holds a Wokwi project (diagram.json, sketch.ino, libraries.txt) and WIRING.md, a breadboard version of the low-voltage connections on an ESP32-S3-DevKitC-1.

## Layout status (2026-12-11)

The PCB is placed and routed in KiCad 7.0.11 (110 mm x 85 mm, two layers). KiCad DRC: 0 errors, 0 unconnected items; warnings are footprint-library references, silkscreen overlaps and silkscreen past the edge at U1 and J4. Fab files are in `release/`; see `layout-plan.md` (Rev A1 section) and `release/README-s2.md`. Current-rating correction: F1 is a 2 A PTC and the panel gives about 1.2 A, so the Power net class is 1.2 mm rather than the 2.5 mm/5 A in the earlier plan. Footprint substitutes for L1, SW1–SW4, U9 and J6 still need checking against the real parts.
