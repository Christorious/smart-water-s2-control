#!/usr/bin/env python3
"""Smart Water Station S2 - control PCB, schematic-as-code (rev A0, 2026-11-10).

KiCad is not installable in the build environment, so the schematic is kept here
as a typed netlist. Running this file writes:
  s2-control.net   KiCad netlist (version E), importable in Pcbnew (File > Import > Netlist)
  s2-bom.csv       JLCPCB-style BOM for the on-board parts
  s2-offboard.csv  items wired to the board but not soldered on it
  s2-erc.txt       electrical-rules report (pin types, single-pin nets, drivers)

Scope rule (07-Safety 7.1): no 230 V on this board. It ends at J5 (12 V coil
drive for the off-board pilot relay K1) and J6 (SCT013 clamp-CT input).
Designators from 04-ICD are kept where the ICD names them.
"""
import csv, collections, datetime, os, sys

OUT = os.path.dirname(os.path.abspath(__file__))

# pin electrical types (KiCad names)
PI, PO, IN, OUT_, BI, PA, OC, NC = ("power_in", "power_out", "input", "output",
                                     "bidirectional", "passive", "open_collector", "no_connect")

PARTS = {}   # ref -> dict
NETS = collections.OrderedDict()
PWR_FLAG = set()  # nets driven by a source the ERC cannot see (connector, FET, inductor)
NOCONNECT = set()


# LCSC numbers found by JLCPCB parts search on 2026-11-10 (nothing ordered)
FILL = {
 "TVS1": ("C908801", "SMBJ24A"), "D4": ("C22452", "SS54"), "Q1": ("C8512", "MMBT2222A"), "Q2": ("C8512", "MMBT2222A"),
 "D2": ("C7502694", "BAT54WS"), "D3": ("C7502694", "BAT54WS"), "U8": ("C9866", "DS3231SN#T&R"),
 "R14": ("C22962", "0603WAF2200T5E"), "R15": ("C22962", "0603WAF2200T5E"), "R19": ("C31850", "0603WAF2202T5E"),
 "R20": ("C31850", "0603WAF2202T5E"), "R21": ("C23140", "0603WAF330JT5E"), "R22": ("C22935", "0603WAF1004T5E"),
 "R23": ("C22807", "0603WAF1503T5E"), "C13": ("C7419435", "FCC0805X226M250FT"), "C16": ("C5137477", "FCC0603B103K500CT"),
 "D9": ("C12624", "KT-0603G"), "D10": ("C2286", "KT-0603R"), "D11": ("C2287", "KT-0603Y"),
 "J1": ("C474952", "KF128-5.08-2P-AA"), "J2": ("C474952", "KF128-5.08-2P-AA"), "J3": ("C474952", "KF128-5.08-2P-AA"),
 "J5": ("C474952", "KF128-5.08-2P-AA"), "J6": ("C18185602", "PJ-320A-4P DIP"), "BT2": ("C70377", "CR2032-BS-6-1"),
 "BZ1": ("C96093", "TMB12A05"), "J11": ("C2718488", "2.54-1*4P female"),
}

def part(ref, value, fp, pins, lcsc="", mpn="", src="", note="", dnp=False):
    if ref in FILL and not lcsc:
        lcsc, mpn, src = FILL[ref][0], FILL[ref][1], "JLCPCB search 2026-11-10"
    PARTS[ref] = dict(ref=ref, value=value, fp=fp, pins=pins, lcsc=lcsc, mpn=mpn,
                      src=src, note=note, dnp=dnp)


def two(kind="R"):
    return {"1": ("1", PA), "2": ("2", PA)}


def R(ref, val, a, b, lcsc="", mpn="", src="", note="", dnp=False, fp="Resistor_SMD:R_0603_1608Metric"):
    part(ref, val, fp, two(), lcsc, mpn, src, note, dnp)
    conn(a, (ref, "1")); conn(b, (ref, "2"))


def C(ref, val, a, b, lcsc="", mpn="", src="", note="", fp="Capacitor_SMD:C_0603_1608Metric"):
    part(ref, val, fp, two(), lcsc, mpn, src, note)
    conn(a, (ref, "1")); conn(b, (ref, "2"))


def D(ref, val, anode, cathode, fp, lcsc="", mpn="", src="", note=""):
    part(ref, val, fp, {"1": ("K", PA), "2": ("A", PA)}, lcsc, mpn, src, note)
    conn(cathode, (ref, "1")); conn(anode, (ref, "2"))


def conn(net, *nodes):
    NETS.setdefault(net, [])
    NETS[net].extend(nodes)


def nc(ref, *pins):
    for p in pins:
        NOCONNECT.add((ref, p))

# ---------------------------------------------------------------- solar input
part("J1", "SOLAR_IN 20W", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
     {"1": ("PV+", PA), "2": ("PV-", PA)}, mpn="KF128-5.08-2P", note="panel +/-; to look up LCSC")
conn("PV_RAW", ("J1", "1")); conn("GND", ("J1", "2"))
part("F2", "5A fast", "Fuse:Fuseholder_Blade_Mini_Keystone_3568",
     {"1": ("1", PA), "2": ("2", PA)}, mpn="Keystone 3568 + 5A mini blade", note="06/07: F2 5 A solar input")
conn("PV_RAW", ("F2", "1")); conn("PV_FUSED", ("F2", "2"))
D("D4", "SS54", "PV_FUSED", "PV_PROT", "Diode_SMD:D_SMA", mpn="SS54",
  note="panel reverse-polarity block; not in docs, added")
part("TVS1", "SMBJ24A", "Diode_SMD:D_SMB", {"1": ("K", PA), "2": ("A", PA)}, mpn="SMBJ24A",
     note="docs say SMBJ16A; changed because 20 W panel Voc ~21-22 V exceeds SMBJ16A breakdown (17.8 V)")
conn("PV_PROT", ("TVS1", "1")); conn("GND", ("TVS1", "2"))
part("J2", "TO_CN3791_PV_IN", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
     {"1": ("PV_OUT", PA), "2": ("GND", PA)}, mpn="KF128-5.08-2P",
     note="protected panel feed to off-board CN3791 module; module BAT out wires straight to the battery")
conn("PV_PROT", ("J2", "1")); conn("GND", ("J2", "2"))
PWR_FLAG.update({"PV_RAW", "PV_FUSED", "PV_PROT"})

# ---------------------------------------------------------------- battery input + reverse protection (reused block)
part("J3", "BATTERY 12.8V LiFePO4", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
     {"1": ("BAT+", PA), "2": ("BAT-", PA)}, mpn="KF128-5.08-2P")
conn("BAT_RAW", ("J3", "1")); conn("GND", ("J3", "2"))
part("F1", "2A 60V PTC", "Fuse:Fuse_2920_7451Metric", {"1": ("1", PA), "2": ("2", PA)},
     lcsc="C49326266", mpn="2920L200/60GR", src="compressor BOM")
conn("BAT_RAW", ("F1", "1")); conn("BAT_FUSED", ("F1", "2"))
part("Q3", "DMP10H400SE-13", "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
     {"1": ("G", PA), "2": ("D", PA), "3": ("S", PA), "4": ("D", PA)},
     lcsc="C156277", mpn="DMP10H400SE-13", src="compressor BOM", note="P-FET reverse-polarity, replaces series diode")
conn("BAT_FUSED", ("Q3", "2"), ("Q3", "4")); conn("BAT_PROT", ("Q3", "3")); conn("REV_GATE", ("Q3", "1"))
R("R7", "100k", "REV_GATE", "GND", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM")
D("D5", "BZT52C12", "REV_GATE", "BAT_PROT", "Diode_SMD:D_SOD-123", lcsc="C19077410", mpn="BZT52C12", src="compressor BOM")
PWR_FLAG.update({"BAT_RAW", "BAT_FUSED", "BAT_PROT"})

# battery voltage sense (not in ICD; needed for $home/health vbat)
R("R22", "1M 1%", "BAT_PROT", "VBAT_SENSE", mpn="0603WAF1004T5E", note="14.6 V -> 1.90 V")
R("R23", "150k 1%", "VBAT_SENSE", "GND", mpn="0603WAF1503T5E")
C("C18", "100nF", "VBAT_SENSE", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")

# ---------------------------------------------------------------- 12 V -> 5 V buck (LMR16030 block reused from compressor board)
part("L2", "10uH 4A", "Inductor_SMD:L_7.3x7.3_H4.5", {"1": ("1", PA), "2": ("2", PA)},
     lcsc="C5189958", mpn="CYA0630-10UH", src="compressor BOM", note="input filter")
conn("BAT_PROT", ("L2", "1")); conn("VIN_FILT", ("L2", "2"))
PWR_FLAG.add("VIN_FILT")
C("C7", "2.2uF 100V", "VIN_FILT", "GND", lcsc="C153036", mpn="FS32X225K101EGG", src="compressor BOM", fp="Capacitor_SMD:C_1210_3225Metric")
C("C8", "2.2uF 100V", "VIN_FILT", "GND", lcsc="C153036", mpn="FS32X225K101EGG", src="compressor BOM", fp="Capacitor_SMD:C_1210_3225Metric")
part("U2", "LMR16030SDDAR", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm",
     {"1": ("BOOT", PA), "2": ("VIN", PI), "3": ("EN", IN), "4": ("RT/SYNC", PA), "5": ("FB", IN),
      "6": ("SS/PGOOD", PA), "7": ("GND", PI), "8": ("SW", PO), "9": ("EP", PI)},
     lcsc="C136648", mpn="LMR16030SDDAR", src="compressor BOM", note="replaces MP1584 in ICD; Iq ~40 uA")
conn("VIN_FILT", ("U2", "2"), ("U2", "3"))
conn("GND", ("U2", "7"), ("U2", "9"))
C("C1", "100nF", "BUCK_BOOT", "BUCK_SW", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")
conn("BUCK_BOOT", ("U2", "1")); conn("BUCK_SW", ("U2", "8"))
D("D1", "SS310", "GND", "BUCK_SW", "Diode_SMD:D_SMA", lcsc="C7420364", mpn="SS310", src="compressor BOM")
part("L1", "8.2uH 6.1A", "Inductor_SMD:L_Bourns_SRP5050FA", {"1": ("1", PA), "2": ("2", PA)},
     lcsc="C49261271", mpn="APS0550M8R2F", src="compressor BOM")
conn("BUCK_SW", ("L1", "1")); conn("5V", ("L1", "2"))
R("R1", "100k", "5V", "BUCK_FB", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM", note="Vout=0.75*(1+100/17.8)=4.96 V")
R("R2", "17.8k", "BUCK_FB", "GND", lcsc="C403030", mpn="ERJ3EKF1782V", src="compressor BOM")
conn("BUCK_FB", ("U2", "5"))
R("R3", "49.9k", "BUCK_RT", "GND", lcsc="C23184", mpn="0603WAF4992T5E", src="compressor BOM")
conn("BUCK_RT", ("U2", "4"))
C("C6", "100nF", "BUCK_SS", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")
conn("BUCK_SS", ("U2", "6"))
C("C9", "47uF 16V", "5V", "GND", lcsc="C77101", mpn="GRM32ER61C476KE15L", src="compressor BOM", fp="Capacitor_SMD:C_1210_3225Metric")
C("C10", "47uF 16V", "5V", "GND", lcsc="C77101", mpn="GRM32ER61C476KE15L", src="compressor BOM", fp="Capacitor_SMD:C_1210_3225Metric")
PWR_FLAG.add("5V")

# ---------------------------------------------------------------- 5 V -> 3V3 LDO (AP2112K reused; replaces AMS1117)
part("U3", "AP2112K-3.3TRG1", "Package_TO_SOT_SMD:SOT-23-5",
     {"1": ("VIN", PI), "2": ("GND", PI), "3": ("EN", IN), "4": ("NC", NC), "5": ("VOUT", PO)},
     lcsc="C51118", mpn="AP2112K-3.3TRG1", src="compressor BOM", note="Iq 55 uA vs ~5 mA for AMS1117")
conn("5V", ("U3", "1"), ("U3", "3")); conn("GND", ("U3", "2")); conn("3V3", ("U3", "5")); nc("U3", "4")
C("C11", "1uF", "5V", "GND", lcsc="C15849", mpn="CL10A105KB8NNNC", src="compressor BOM")
C("C12", "1uF", "3V3", "GND", lcsc="C15849", mpn="CL10A105KB8NNNC", src="compressor BOM")
C("C13", "22uF 10V", "3V3", "GND", mpn="CL21A226MAQNNNE", fp="Capacitor_SMD:C_0805_2012Metric", note="bulk for WiFi TX bursts")

# ---------------------------------------------------------------- USB-C (native USB on IO19/IO20, programming + bench power)
part("J4", "USB-C 16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
     {"A1B12": ("GND", PA), "A4B9": ("VBUS", PA), "A5": ("CC1", PA), "A6": ("DP1", PA), "A7": ("DN1", PA),
      "A8": ("SBU1", NC), "B1A12": ("GND", PA), "B4A9": ("VBUS", PA), "B5": ("CC2", PA), "B6": ("DP2", PA),
      "B7": ("DN2", PA), "B8": ("SBU2", NC), "SH": ("SHIELD", PA)},
     lcsc="C165948", mpn="TYPE-C-31-M-12", src="JLC basic part, check stock")
conn("GND", ("J4", "A1B12"), ("J4", "B1A12"), ("J4", "SH"))
conn("VBUS", ("J4", "A4B9"), ("J4", "B4A9")); nc("J4", "A8", "B8")
conn("USB_DP", ("J4", "A6"), ("J4", "B6")); conn("USB_DN", ("J4", "A7"), ("J4", "B7"))
R("R24", "5.1k", "USB_CC1", "GND", lcsc="C23186", mpn="0603WAF5101T5E", src="JLC basic part, check stock")
R("R25", "5.1k", "USB_CC2", "GND", lcsc="C23186", mpn="0603WAF5101T5E", src="JLC basic part, check stock")
conn("USB_CC1", ("J4", "A5")); conn("USB_CC2", ("J4", "B5"))
part("U10", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
     {"1": ("IO1", PA), "2": ("GND", PI), "3": ("IO2", PA), "4": ("IO2", PA), "5": ("VBUS", PA), "6": ("IO1", PA)},
     lcsc="C7519", mpn="USBLC6-2SC6", src="JLC basic part, check stock")
conn("USB_DN", ("U10", "1"), ("U10", "6")); conn("USB_DP", ("U10", "3"), ("U10", "4"))
conn("GND", ("U10", "2")); conn("VBUS", ("U10", "5"))
D("D8", "SS14", "VBUS", "5V", "Diode_SMD:D_SMA", lcsc="C2480", mpn="SS14", src="JLC basic part, check stock",
  note="lets USB power the board for flashing; blocks back-feed into the host")
PWR_FLAG.add("VBUS")

# ---------------------------------------------------------------- switched sensor rails (not in ICD; makes the sleep budget real)
part("Q4", "2N7002", "Package_TO_SOT_SMD:SOT-23", {"1": ("G", IN), "2": ("S", PA), "3": ("D", PA)},
     lcsc="C8545", mpn="2N7002", src="JLC basic part, check stock")
part("Q5", "2N7002", "Package_TO_SOT_SMD:SOT-23", {"1": ("G", IN), "2": ("S", PA), "3": ("D", PA)},
     lcsc="C8545", mpn="2N7002", src="JLC basic part, check stock")
part("Q6", "AO3401A", "Package_TO_SOT_SMD:SOT-23", {"1": ("G", PA), "2": ("S", PA), "3": ("D", PA)},
     lcsc="C15127", mpn="AO3401A", src="JLC basic part, check stock", note="3V3 -> 3V3_SW")
part("Q7", "AO3401A", "Package_TO_SOT_SMD:SOT-23", {"1": ("G", PA), "2": ("S", PA), "3": ("D", PA)},
     lcsc="C15127", mpn="AO3401A", src="JLC basic part, check stock", note="5V -> 5V_SW")
conn("SENS_EN", ("Q4", "1"), ("Q5", "1")); conn("GND", ("Q4", "2"), ("Q5", "2"))
conn("G_3V3SW", ("Q4", "3"), ("Q6", "1")); conn("G_5VSW", ("Q5", "3"), ("Q7", "1"))
conn("3V3", ("Q6", "2")); conn("3V3_SW", ("Q6", "3"))
conn("5V", ("Q7", "2")); conn("5V_SW", ("Q7", "3"))
R("R32", "100k", "3V3", "G_3V3SW", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM")
R("R33", "100k", "5V", "G_5VSW", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM")
R("R34", "100k", "SENS_EN", "GND", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM", note="rails off during reset/sleep")
C("C21", "10uF", "5V_SW", "GND", lcsc="C15850", mpn="CL21A106KAYNNNE", src="JLC basic part, check stock", fp="Capacitor_SMD:C_0805_2012Metric")
C("C22", "10uF", "3V3_SW", "GND", lcsc="C15850", mpn="CL21A106KAYNNNE", src="JLC basic part, check stock", fp="Capacitor_SMD:C_0805_2012Metric")
PWR_FLAG.update({"3V3_SW", "5V_SW"})

# ---------------------------------------------------------------- MCU
esp_pins = {
    "1": ("GND", PI), "2": ("3V3", PI), "3": ("EN", IN), "4": ("IO4", BI), "5": ("IO5", BI), "6": ("IO6", BI),
    "7": ("IO7", BI), "8": ("IO15", BI), "9": ("IO16", BI), "10": ("IO17", BI), "11": ("IO18", BI),
    "12": ("IO8", BI), "13": ("IO19", BI), "14": ("IO20", BI), "15": ("IO3", BI), "16": ("IO46", BI),
    "17": ("IO9", BI), "18": ("IO10", BI), "19": ("IO11", BI), "20": ("IO12", BI), "21": ("IO13", BI),
    "22": ("IO14", BI), "23": ("IO21", BI), "24": ("IO47", BI), "25": ("IO48", BI), "26": ("IO45", BI),
    "27": ("IO0", BI), "28": ("IO35", BI), "29": ("IO36", BI), "30": ("IO37", BI), "31": ("IO38", BI),
    "32": ("IO39", BI), "33": ("IO40", BI), "34": ("IO41", BI), "35": ("IO42", BI), "36": ("RXD0", BI),
    "37": ("TXD0", BI), "38": ("IO2", BI), "39": ("IO1", BI), "40": ("GND", PI), "41": ("EPAD", PI)}
part("U1", "ESP32-S3-WROOM-1-N16R8", "RF_Module:ESP32-S3-WROOM-1", esp_pins,
     lcsc="C2913202", mpn="ESP32-S3-WROOM-1-N16R8", note="IO35-37 taken by octal PSRAM, left NC")
U1 = {v[0]: ("U1", k) for k, v in esp_pins.items() if v[0] not in ("GND",)}
conn("GND", ("U1", "1"), ("U1", "40"), ("U1", "41")); conn("3V3", U1["3V3"])
C("C2", "100nF", "3V3", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")
C("C3", "10uF", "3V3", "GND", lcsc="C15850", mpn="CL21A106KAYNNNE", src="JLC basic part, check stock", fp="Capacitor_SMD:C_0805_2012Metric")
# EN / reset
conn("MCU_EN", U1["EN"])
R("R11", "10k", "3V3", "MCU_EN", lcsc="C25804", mpn="0603WAF1002T5E", src="compressor BOM")
C("C4", "1uF", "MCU_EN", "GND", lcsc="C15849", mpn="CL10A105KB8NNNC", src="compressor BOM")
part("SW1", "RESET", "Button_Switch_SMD:SW_SPST_TS-1088", {"1": ("1", PA), "2": ("2", PA)},
     lcsc="C720477", mpn="TS-1088-AR02016", src="compressor BOM")
conn("MCU_EN", ("SW1", "1")); conn("GND", ("SW1", "2"))
# IO0 boot strap
conn("BOOT", U1["IO0"])
R("R12", "10k", "3V3", "BOOT", lcsc="C25804", mpn="0603WAF1002T5E", src="compressor BOM")
part("SW2", "BOOT", "Button_Switch_SMD:SW_SPST_TS-1088", {"1": ("1", PA), "2": ("2", PA)},
     lcsc="C720477", mpn="TS-1088-AR02016", src="compressor BOM")
conn("BOOT", ("SW2", "1")); conn("GND", ("SW2", "2"))
conn("USB_DN", U1["IO19"]); conn("USB_DP", U1["IO20"])
# debug UART header
part("J12", "UART0 debug", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
     {"1": ("3V3", PA), "2": ("TXD0", PA), "3": ("RXD0", PA), "4": ("GND", PA)}, lcsc="C2337", mpn="1x4 2.54 header",
     src="to verify", note="optional, DNP-able")
conn("3V3", ("J12", "1")); conn("UART_TX", ("J12", "2"), U1["TXD0"]); conn("UART_RX", ("J12", "3"), U1["RXD0"])
conn("GND", ("J12", "4"))
# unused GPIO
for g in ("IO35", "IO36", "IO37", "IO38", "IO39", "IO40", "IO41", "IO42", "IO45", "IO46", "IO47", "IO48"):
    nc(*U1[g])

# ---------------------------------------------------------------- pump pilot-relay drive (K1 is off-board, in the mains bay)
conn("PUMP_CTRL", U1["IO11"])
R("R17", "100k", "PUMP_CTRL", "GND", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM",
  note="holds Q1 off and the watchdog disabled while IO11 floats (reset, boot, brown-out)")
R("R13", "1k", "PUMP_CTRL", "Q1_B", lcsc="C21190", mpn="0603WAF1001T5E", src="JLC basic part, check stock")
R("R31", "10k", "Q1_B", "GND", lcsc="C25804", mpn="0603WAF1002T5E", src="compressor BOM")
part("Q1", "MMBT2222A", "Package_TO_SOT_SMD:SOT-23", {"1": ("B", IN), "2": ("E", PA), "3": ("C", OC)},
     mpn="MMBT2222A", note="600 mA NPN; Ib ~2.5 mA -> forced beta 16 at 40 mA coil")
conn("Q1_B", ("Q1", "1")); conn("GND", ("Q1", "2")); conn("K1_COIL_LO", ("Q1", "3"))
D("D6", "SS14", "K1_COIL_LO", "BAT_PROT", "Diode_SMD:D_SMA", lcsc="C2480", mpn="SS14", src="JLC basic part, check stock",
  note="K1 coil flyback; missing from ICD")
part("J5", "PILOT_RELAY_K1_COIL 12V", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
     {"1": ("COIL+", PA), "2": ("COIL-", PA)}, mpn="KF128-5.08-2P",
     note="ONLY low-voltage leaves the board here; K1 contacts/K2 coil live in the mains bay")
conn("BAT_PROT", ("J5", "1")); conn("K1_COIL_LO", ("J5", "2"))
part("D11", "LED amber PUMP", "LED_SMD:LED_0603_1608Metric", {"1": ("K", PA), "2": ("A", PA)}, mpn="0603 amber LED",
     note="lit while coil drive is on")
R("R38", "4.7k", "BAT_PROT", "LED_PUMP_A", lcsc="C23162", mpn="0603WAF4701T5E", src="JLC basic part, check stock")
conn("LED_PUMP_A", ("D11", "2")); conn("K1_COIL_LO", ("D11", "1"))

# ---------------------------------------------------------------- external watchdog -> fail-safe (TRS-09), reused TPS3431 block
part("U9", "TPS3431SQDRBRQ1", "Package_SON:Texas_DRB0008A",
     {"1": ("VDD", PI), "2": ("CWD", PA), "3": ("EN", IN), "4": ("GND", PI), "5": ("SET1", IN), "6": ("WDI", IN),
      "7": ("~WDO", OC), "8": ("ENOUT", OUT_), "9": ("EP", PI)},
     lcsc="C2878091", mpn="TPS3431SQDRBRQ1", src="compressor BOM",
     note="EN tied to PUMP_CTRL: armed only while the pump is commanded on, so deep sleep is unaffected")
conn("3V3", ("U9", "1"), ("U9", "5")); conn("GND", ("U9", "4"), ("U9", "9"))
conn("WDT_TIMING", ("U9", "2")); conn("PUMP_CTRL", ("U9", "3")); conn("WDT_KICK", ("U9", "6"), U1["IO21"])
conn("MCU_EN", ("U9", "7")); nc("U9", "8")
C("C14", "12nF C0G", "WDT_TIMING", "GND", lcsc="C97906", mpn="GRM2195C1H123JA01D", src="compressor BOM", fp="Capacitor_SMD:C_0805_2012Metric")
C("C5", "100nF", "3V3", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")

# ---------------------------------------------------------------- SCT013 clamp CT (T1 off-board)
part("J6", "CT_IN 3.5mm", "Connector_Audio:Jack_3.5mm_PJ320A_Horizontal",
     {"S": ("SLEEVE", PA), "T": ("TIP", PA), "R": ("RING", PA)}, mpn="PJ-320A", note="SCT013 plug; tip/sleeve")
nc("J6", "R")
conn("CT_BIAS", ("J6", "S")); conn("CT_TIP", ("J6", "T"))
R("R19", "22k", "3V3_SW", "CT_BIAS", mpn="0603WAF2202T5E", note="bias = 1.65 V, only powered while awake")
R("R20", "22k", "CT_BIAS", "GND", mpn="0603WAF2202T5E")
C("C15", "10uF", "CT_BIAS", "GND", lcsc="C15850", mpn="CL21A106KAYNNNE", src="JLC basic part, check stock", fp="Capacitor_SMD:C_0805_2012Metric")
R("R21", "33R DNP", "CT_TIP", "CT_BIAS", mpn="0603 33R", dnp=True,
  note="burden: fit only if a current-output SCT013-000 is used; SCT013-030 has an internal burden")
R("R8", "1k", "CT_TIP", "CT_SENSE", lcsc="C21190", mpn="0603WAF1001T5E", src="JLC basic part, check stock")
C("C16", "10nF", "CT_SENSE", "GND", mpn="CL10B103KB8NNNC")
D("D2", "BAT54WS", "CT_SENSE", "3V3", "Diode_SMD:D_SOD-323", mpn="BAT54WS", note="ICD D2 clamp high")
D("D3", "BAT54WS", "GND", "CT_SENSE", "Diode_SMD:D_SOD-323", mpn="BAT54WS", note="ICD D3 clamp low")
conn("CT_SENSE", U1["IO4"])

# ---------------------------------------------------------------- JSN-SR04T ultrasonic (U5 off-board)
part("J7", "ULTRASONIC JSN-SR04T", "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
     {"1": ("5V", PA), "2": ("TRIG", PA), "3": ("ECHO", PA), "4": ("GND", PA)}, lcsc="C144395", mpn="B4B-XH-A",
     src="to verify")
conn("5V_SW", ("J7", "1")); conn("ULTRA_TRIG", ("J7", "2"), U1["IO2"]); conn("ECHO_5V", ("J7", "3")); conn("GND", ("J7", "4"))
R("R5", "10k", "ECHO_5V", "ECHO_3V3", lcsc="C25804", mpn="0603WAF1002T5E", src="compressor BOM")
R("R6", "20k", "ECHO_3V3", "GND", lcsc="C4184", mpn="0603WAF2002T5E", src="compressor BOM")
conn("ECHO_3V3", U1["IO3"])

# ---------------------------------------------------------------- floats FS1/FS2 (off-board)
part("J10", "FLOATS FS1/FS2", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal",
     {"1": ("FS1", PA), "2": ("GND", PA), "3": ("FS2", PA), "4": ("GND", PA)}, mpn="KF128-5.08-4P")
conn("FS_TANK_FULL", ("J10", "1"), U1["IO6"]); conn("FS_SOURCE_LOW", ("J10", "3"), U1["IO7"])
conn("GND", ("J10", "2"), ("J10", "4"))
R("R29", "100k", "3V3", "FS_TANK_FULL", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM",
  note="external pull-up for long cable; 33 uA while float closed")
R("R30", "100k", "3V3", "FS_SOURCE_LOW", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM")
C("C19", "100nF", "FS_TANK_FULL", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")
C("C20", "100nF", "FS_SOURCE_LOW", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")

# ---------------------------------------------------------------- DS18B20 (U6 off-board probe)
part("J8", "DS18B20", "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical",
     {"1": ("VDD", PA), "2": ("DQ", PA), "3": ("GND", PA)}, lcsc="C144394", mpn="B3B-XH-A", src="to verify")
conn("3V3_SW", ("J8", "1")); conn("DS18B20_DATA", ("J8", "2"), U1["IO10"]); conn("GND", ("J8", "3"))
R("R4", "4.7k", "3V3_SW", "DS18B20_DATA", lcsc="C23162", mpn="0603WAF4701T5E", src="JLC basic part, check stock")

# ---------------------------------------------------------------- YF-S201 flow (FL1 off-board)
part("J9", "FLOW YF-S201", "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical",
     {"1": ("5V", PA), "2": ("PULSE", PA), "3": ("GND", PA)}, lcsc="C144394", mpn="B3B-XH-A", src="to verify")
conn("5V_SW", ("J9", "1")); conn("FLOW_RAW", ("J9", "2")); conn("GND", ("J9", "3"))
R("R10", "4.7k", "5V_SW", "FLOW_RAW", lcsc="C23162", mpn="0603WAF4701T5E", src="JLC basic part, check stock",
  note="ICD: 10k to 3V3. Moved to 5V + divider: sensor output can be 5 V")
R("R36", "10k", "FLOW_RAW", "FLOW_PULSE", lcsc="C25804", mpn="0603WAF1002T5E", src="compressor BOM")
R("R37", "20k", "FLOW_PULSE", "GND", lcsc="C4184", mpn="0603WAF2002T5E", src="compressor BOM",
  note="high = 2.88 V (open collector) / 3.33 V (push-pull)")
conn("FLOW_PULSE", U1["IO12"])

# ---------------------------------------------------------------- I2C: OLED (U7 module) + DS3231 RTC (U8 on board)
conn("I2C_SDA", U1["IO8"]); conn("I2C_SCL", U1["IO9"])
R("R26", "4.7k", "3V3_SW", "I2C_SDA", lcsc="C23162", mpn="0603WAF4701T5E", src="JLC basic part, check stock", note="missing from ICD")
R("R27", "4.7k", "3V3_SW", "I2C_SCL", lcsc="C23162", mpn="0603WAF4701T5E", src="JLC basic part, check stock")
part("J11", "OLED SSD1306 0x3C", "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
     {"1": ("GND", PA), "2": ("VCC", PA), "3": ("SCL", PA), "4": ("SDA", PA)}, mpn="1x4 2.54 female header")
conn("GND", ("J11", "1")); conn("3V3_SW", ("J11", "2")); conn("I2C_SCL", ("J11", "3")); conn("I2C_SDA", ("J11", "4"))
ds = {"1": ("32kHz", OC), "2": ("VCC", PI), "3": ("~INT/SQW", OC), "4": ("~RST", BI), "13": ("GND", PI),
      "14": ("VBAT", PI), "15": ("SDA", BI), "16": ("SCL", IN)}
ds.update({str(i): ("NC_GND", PA) for i in range(5, 13)})
part("U8", "DS3231SN", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm", ds, mpn="DS3231SN#",
     note="pins 5-12 to GND per datasheet; set BBSQW so alarms run on the coin cell while 3V3_SW is off")
conn("3V3_SW", ("U8", "2")); conn("RTC_SQW", ("U8", "3"), U1["IO17"]); conn("GND", ("U8", "13"))
conn("GND", *[("U8", str(i)) for i in range(5, 13)])
conn("RTC_VBAT", ("U8", "14")); conn("I2C_SDA", ("U8", "15")); conn("I2C_SCL", ("U8", "16")); nc("U8", "1", "4")
R("R28", "100k", "3V3", "RTC_SQW", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM",
  note="always-on pull-up so the alarm can wake the MCU")
C("C17", "100nF", "3V3_SW", "GND", lcsc="C14663", mpn="CC0603KRX7R9BB104", src="compressor BOM")
part("BT2", "CR2032 holder", "Battery:BatteryHolder_Keystone_3034_1x20mm", {"1": ("+", PA), "2": ("-", PA)},
     mpn="Keystone 3034 / CR2032-BS-6-1")
conn("RTC_VBAT", ("BT2", "1")); conn("GND", ("BT2", "2"))
PWR_FLAG.add("RTC_VBAT")

# ---------------------------------------------------------------- UI: LEDs, buttons, buzzer
part("D9", "LED green", "LED_SMD:LED_0603_1608Metric", {"1": ("K", PA), "2": ("A", PA)}, mpn="0603 green LED")
part("D10", "LED red", "LED_SMD:LED_0603_1608Metric", {"1": ("K", PA), "2": ("A", PA)}, mpn="0603 red LED")
R("R14", "220R", "LED_GREEN", "D9_A", mpn="0603WAF2200T5E"); R("R15", "220R", "LED_RED", "D10_A", mpn="0603WAF2200T5E")
conn("D9_A", ("D9", "2")); conn("D10_A", ("D10", "2")); conn("GND", ("D9", "1"), ("D10", "1"))
conn("LED_GREEN", U1["IO13"]); conn("LED_RED", U1["IO14"])
for sw, net, gpio in (("SW3", "BTN_MODE", "IO15"), ("SW4", "BTN_CAL", "IO16")):
    part(sw, net, "Button_Switch_SMD:SW_SPST_TS-1088", {"1": ("1", PA), "2": ("2", PA)},
         lcsc="C720477", mpn="TS-1088-AR02016", src="compressor BOM")
    conn(net, (sw, "1"), U1[gpio]); conn("GND", (sw, "2"))
conn("BUZZER", U1["IO18"])
R("R16", "1k", "BUZZER", "Q2_B", lcsc="C21190", mpn="0603WAF1001T5E", src="JLC basic part, check stock")
R("R18", "100k", "BUZZER", "GND", lcsc="C25803", mpn="0603WAF1003T5E", src="compressor BOM")
part("Q2", "MMBT2222A", "Package_TO_SOT_SMD:SOT-23", {"1": ("B", IN), "2": ("E", PA), "3": ("C", OC)}, mpn="MMBT2222A")
conn("Q2_B", ("Q2", "1")); conn("GND", ("Q2", "2")); conn("BZ_LO", ("Q2", "3"))
part("BZ1", "5V active buzzer", "Buzzer_Beeper:Buzzer_12x9.5RM7.6", {"1": ("+", PA), "2": ("-", PA)},
     mpn="12x9.5 mm 5 V active buzzer")
conn("5V", ("BZ1", "1")); conn("BZ_LO", ("BZ1", "2"))
D("D7", "1N4148W", "BZ_LO", "5V", "Diode_SMD:D_SOD-123", lcsc="C81598", mpn="1N4148W", src="JLC basic part, check stock")

# ---------------------------------------------------------------- remaining ICD-extra GPIO
conn("VBAT_SENSE", U1["IO1"])   # ADC1_CH0
conn("SENS_EN", U1["IO5"])
# mounting holes
for h in ("H1", "H2", "H3", "H4"):
    part(h, "M3", "MountingHole:MountingHole_3.2mm_M3", {}, note="no copper")


# =============================================================== checks
def erc():
    lines, errs, warns = [], 0, 0
    pinnet = {}
    for n, nodes in NETS.items():
        for nd in nodes:
            if nd in pinnet:
                lines.append(f"ERROR pin {nd} on two nets: {pinnet[nd]} and {n}"); errs += 1
            pinnet[nd] = n
    for ref, p in PARTS.items():
        for num, (name, typ) in p["pins"].items():
            k = (ref, num)
            if k not in PARTS[ref]["pins"]:
                continue
            if k in pinnet and k in NOCONNECT:
                lines.append(f"ERROR {ref}.{num} ({name}) marked no-connect but wired"); errs += 1
            elif k not in pinnet and k not in NOCONNECT:
                lines.append(f"ERROR {ref}.{num} ({name}) unconnected"); errs += 1
    for n, nodes in NETS.items():
        for ref, num in nodes:
            if ref not in PARTS or num not in PARTS[ref]["pins"]:
                lines.append(f"ERROR net {n} references missing pin {ref}.{num}"); errs += 1
        if len(set(nodes)) < 2:
            lines.append(f"ERROR net {n} has a single pin {nodes}"); errs += 1
        types = [PARTS[r]["pins"][p][1] for r, p in nodes if r in PARTS and p in PARTS[r]["pins"]]
        drivers = [t for t in types if t in (PO, OUT_)]
        if len(drivers) > 1 and not (len(drivers) == 2 and n == "5V"):
            lines.append(f"ERROR net {n}: {len(drivers)} outputs drive it"); errs += 1
        if PI in types and PO not in types and n not in PWR_FLAG and n != "GND":
            lines.append(f"ERROR net {n}: power input with no power source/flag"); errs += 1
        if IN in types and not any(t in (OUT_, BI, PA, OC, PO) for t in types):
            lines.append(f"WARN net {n}: inputs only, nothing drives it"); warns += 1
    hdr = [f"S2 control board ERC  {datetime.date.today()}",
           f"parts {len(PARTS)}  nets {len(NETS)}  pins {sum(len(p['pins']) for p in PARTS.values())}"
           f"  no-connect {len(NOCONNECT)}  power-flagged nets {len(PWR_FLAG)}",
           f"errors {errs}  warnings {warns}", ""]
    return hdr + (lines or ["No violations."]), errs


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def netlist():
    o = ['(export (version "E")', ' (design (source "s2_control_board.py") (date ' + q(datetime.datetime.now().isoformat(timespec="seconds")) + ') (tool "s2_control_board.py")',
         '  (sheet (number "1") (name "/") (tstamps "/") (title_block (title "Smart Water Station S2 control board") (rev "A0") (date "2026-11-10"))))',
         ' (components']
    for ref in sorted(PARTS, key=sortkey):
        p = PARTS[ref]
        f = f'   (comp (ref {q(ref)}) (value {q(p["value"])}) (footprint {q(p["fp"])})'
        if p["lcsc"] or p["mpn"]:
            f += f' (fields (field (name "LCSC") {q(p["lcsc"])}) (field (name "MPN") {q(p["mpn"])}))'
        if p["dnp"]:
            f += ' (property (name "dnp"))'
        o.append(f + f' (libsource (lib "s2") (part {q(ref.rstrip("0123456789"))}) (description {q(p["note"])})) (sheetpath (names "/") (tstamps "/")) (tstamps {q(ref)}))')
    o.append(' )')
    o.append(' (nets')
    code = 1
    for n, nodes in NETS.items():
        o.append(f'   (net (code {q(code)}) (name {q("/" + n if n not in ("GND",) else n)})')
        for ref, num in dict.fromkeys(nodes):
            o.append(f'    (node (ref {q(ref)}) (pin {q(num)}) (pinfunction {q(PARTS[ref]["pins"][num][0])}) (pintype {q(PARTS[ref]["pins"][num][1])}))')
        o.append('   )')
        code += 1
    for ref, num in sorted(NOCONNECT):
        o.append(f'   (net (code {q(code)}) (name {q(f"unconnected-({ref}-Pad{num})")}) (node (ref {q(ref)}) (pin {q(num)}) (pinfunction {q(PARTS[ref]["pins"][num][0])}) (pintype "no_connect")))')
        code += 1
    o.append(' ))')
    return "\n".join(o) + "\n"


def sortkey(r):
    pre = r.rstrip("0123456789"); return (pre, int(r[len(pre):] or 0))


def bom():
    groups = collections.OrderedDict()
    for ref in sorted(PARTS, key=sortkey):
        p = PARTS[ref]
        if ref.startswith("H"):
            continue
        k = (p["value"], p["fp"], p["lcsc"], p["mpn"], p["dnp"])
        groups.setdefault(k, []).append(ref)
    rows = []
    for (val, fp, lcsc, mpn, dnp), refs in groups.items():
        notes = "; ".join(dict.fromkeys(PARTS[r]["note"] for r in refs if PARTS[r]["note"]))
        src = PARTS[refs[0]]["src"] or ("to look up" if not lcsc else "")
        rows.append({"Comment": val, "Designator": ",".join(refs), "Footprint": fp.split(":")[-1],
                     "LCSC Part #": lcsc, "Quantity": 0 if dnp else len(refs), "MPN": mpn,
                     "LCSC source": src, "DNP": "yes" if dnp else "", "Notes": notes})
    return rows


OFFBOARD = [
    ("BT1", "LiFePO4 12.8 V 10 Ah battery with BMS", "J3", "06 6.4"),
    ("PV1", "20 W 12 V mono panel", "J1", "05 5.2"),
    ("U4", "CN3791 MPPT charger module set for 4S LiFePO4 (14.6 V)", "J2 in, battery direct", "06 6.5; confirm module CV setpoint"),
    ("K1", "Pilot relay, 12 VDC coil, DIN-rail, contact rated for K2 coil (230 VAC)", "J5", "mains bay per 07 7.1; decided 2026-11-10"),
    ("K2", "25 A contactor, 230 VAC coil", "via K1", "mains bay; RC snubber 0.1 uF X2 + 100R 5 W, MOV 275 V, F3"),
    ("T1", "SCT013-030 (1 V RMS @ 30 A, internal burden)", "J6", "3 HP pump, decided 2026-11-10; I_rms = 30 x V_rms at IO4"),
    ("U5", "JSN-SR04T ultrasonic probe", "J7", "in 3/4 in PVC stilling well"),
    ("U6", "DS18B20 waterproof probe", "J8", ""),
    ("FL1", "YF-S201 flow sensor", "J9", "check output stage (open collector vs 5 V)"),
    ("FS1", "Float switch, tank full", "J10.1-2", "GND-active"),
    ("FS2", "Float switch, source low", "J10.3-4", "GND-active"),
    ("U7", "SSD1306 0.96 in I2C OLED module, 3.3 V", "J11", "address 0x3C"),
    ("ANT", "none needed: WROOM-1 has a PCB antenna; keep it at the board edge, no copper under it", "", ""),
]


def main():
    lines, errs = erc()
    open(os.path.join(OUT, "s2-erc.txt"), "w").write("\n".join(lines) + "\n")
    open(os.path.join(OUT, "s2-control.net"), "w").write(netlist())
    rows = bom()
    with open(os.path.join(OUT, "s2-bom.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(os.path.join(OUT, "s2-offboard.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["Ref", "Item", "Connects at", "Notes"]); w.writerows(OFFBOARD)
    print("\n".join(lines[:4])); print(f"BOM lines {len(rows)}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
