#!/usr/bin/python3
"""S2 control board: place footprints from s2_control_board.py into a KiCad 7 PCB.

Run:  /usr/bin/python3 build_pcb.py place     -> s2-control.kicad_pcb (unrouted) + s2-control.dsn
      /usr/bin/python3 build_pcb.py import    -> reads s2-control.ses, fills zones, saves routed board
Rev A0 draft, 2026-11-10. Positions are bounding-box centres in mm from the board's top-left corner.
"""
import collections, json, re, os, runpy, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "..", "s2_control_board.py")
LIB = "/usr/share/kicad/footprints"
OUT = os.path.join(HERE, "s2-control.kicad_pcb")
W, H = 110.0, 85.0          # board outline
OX, OY = 50.0, 50.0         # page offset of the board's top-left corner
MM = pcbnew.FromMM

g = runpy.run_path(GEN, run_name="notmain")
PARTS, NETS = g["PARTS"], g["NETS"]

# ------------------------------------------------------------------ anchors: (x, y, rotation)
ANCHOR = {
    # field terminals: wire entry (footprint +y) faces the nearest edge -> left edge 270, bottom edge 0
    "J1": (6, 15, 270), "F2": (21, 9, 0), "D4": (17, 19, 0), "TVS1": (26, 19, 0),
    "J2": (6, 31, 270), "J3": (6, 48, 270), "F1": (16, 42, 90), "Q3": (16, 52, 90),
    "L2": (27, 50, 0),
    "U2": (43, 44, 0), "L1": (52, 53, 0), "D1": (43, 53, 90),
    "C9": (59, 49, 90), "C10": (59, 56, 90), "U3": (68, 42, 0),
    "J4": (72, 4.2, 180), "J12": (90, 4, 90),      # USB-C mouth (footprint +y) faces the top edge
    "U1": (94, 42, 270),
    "BT2": (46, 13, 0), "U8": (68, 27, 0), "J11": (76, 16, 90),
    "BZ1": (21, 29.2, 0), "Q2": (31, 33, 0),        # buzzer moved up to free the bottom connector strip
    "U9": (78.5, 64.5, 0), "Q1": (12, 64, 0),
    "Q4": (52, 64, 0), "Q6": (65, 64, 0),
    # bottom edge: J6 mouth (footprint -x) faces the edge at 90; J7-J9 housings 3 mm apart
    "J5": (13, 79, 0), "J6": (25.5, 77.6, 90), "J7": (39.7, 80, 0),
    "J8": (53.85, 80, 0), "J9": (66.75, 80, 0), "J10": (86, 78, 0),
    "SW1": (79, 31, 90), "SW2": (79, 38, 90), "SW3": (79, 46, 90), "SW4": (79, 53, 90),
    "H1": (3.5, 3.5, 0), "H2": (106.5, 3.5, 0), "H3": (3.5, 81.5, 0), "H4": (106.5, 81.5, 0),
}
# satellites: anchor -> (side, [refs]); side is where the row starts: below, above, left, right
SAT = {
    "Q3": ("right", ["R7", "D5"]),
    "U2": ("above", ["C7", "C8", "C1", "R3", "C6"]),
    "L1": ("above", ["R1", "R2"]),
    "U3": ("above", ["C11", "C12", "C13"]),
    "J4": ("below", ["U10", "R24", "R25", "D8"]),
    "U1": ("left", ["C2", "C3", "R11", "C4", "R12", "R22", "R23", "C18", "R26", "R27"]),
    "U8": ("left", ["R28", "C17"]),
    "U9": ("above", ["C14", "C5", "R17"]),
    "Q1": ("above", ["R13", "R31", "D6", "D11", "R38"]),
    "Q2": ("above", ["R16", "R18", "D7"]),
    "Q4": ("above", ["Q5", "R32", "R33", "R34"]),
    "Q6": ("above", ["Q7", "C21", "C22"]),
    "J6": ("above", ["R19", "R20", "C15", "R21", "R8", "C16", "D2", "D3"]),
    "J7": ("above", ["R5", "R6"]),
    "J8": ("above", ["R4"]),
    "J9": ("above", ["R10", "R36", "R37"]),
    "J10": ("above", ["R29", "R30", "C19", "C20"]),
    "SW4": ("below", ["D9", "R14", "D10", "R15"]),
}

GRIP = 3.5   # mm kept clear above the J7-J9 courtyards so the plugs can be gripped

# ------------------------------------------------------------------ net classes (mm)
CLASSES = [
    # name, track, clearance, via dia, via drill, patterns
    ("Power", 1.2, 0.2, 0.8, 0.4, ["PV_*", "BAT_*", "VIN_FILT", "BUCK_SW", "5V", "VBUS", "K1_COIL_LO"]),
    ("Rail3V3", 0.6, 0.2, 0.6, 0.3, ["3V3", "3V3_SW", "5V_SW"]),
    ("GND", 0.6, 0.2, 0.6, 0.3, ["GND"]),
]


# KiCad 7.0 library lacks four footprints named in the generator; nearest library matches
FP_SUB = {
    "Inductor_SMD:L_Bourns_SRP5050FA": "Inductor_SMD:L_Bourns_SRP5030T",          # check pads vs APS0550M8R2F
    "Button_Switch_SMD:SW_SPST_TS-1088": "Button_Switch_SMD:SW_SPST_B3U-1000P",     # check pads vs TS-1088
    "Package_SON:Texas_DRB0008A": "Package_SON:VSON-8-1EP_3x3mm_P0.65mm_EP1.65x2.4mm",
    "Connector_Audio:Jack_3.5mm_PJ320A_Horizontal": "Connector_Audio:Jack_3.5mm_PJ320D_Horizontal",
}


def load_fp(spec):
    spec = FP_SUB.get(spec, spec)
    lib, name = spec.split(":")
    fp = pcbnew.FootprintLoad(os.path.join(LIB, lib + ".pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint not found: {spec}")
    if name == "ESP32-S3-WROOM-1":   # library EP vias are 0.2 mm drill (< 0.3 mm fab minimum); route_pcb.py adds 0.3 mm vias
        for pad in list(fp.Pads()):
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pad.GetDrillSize().x < pcbnew.FromMM(0.3):
                fp.Remove(pad)
    return fp


def bbox(fp):
    if fp.GetReference() == "U1":   # module courtyard includes the antenna keep-out; use the pads
        xs, ys = [], []
        for pad in fp.Pads():
            pb = pad.GetBoundingBox()
            xs += [pb.GetLeft(), pb.GetRight()]; ys += [pb.GetTop(), pb.GetBottom()]
        return pcbnew.BOX2I(pcbnew.VECTOR2I(min(xs), min(ys)), pcbnew.VECTOR2I(max(xs) - min(xs), max(ys) - min(ys)))
    fp.BuildCourtyardCaches()
    for lay in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
        poly = fp.GetCourtyard(lay)
        if poly.OutlineCount():
            return poly.BBox()
    return fp.GetBoundingBox(False, False)


def place_center(fp, x, y, rot):
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(MM(OX + x), MM(OY + y)))
    b = bbox(fp)
    c = b.GetCenter()
    fp.Move(pcbnew.VECTOR2I(MM(OX + x) - c.x, MM(OY + y) - c.y))


def size(fp):
    b = bbox(fp)
    return pcbnew.ToMM(b.GetWidth()), pcbnew.ToMM(b.GetHeight())


def place():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(MM(1.6))

    nets = {}
    for name in NETS:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
    padnet = collections.defaultdict(dict)
    for name, nodes in NETS.items():
        for ref, pin in nodes:
            padnet[ref][str(pin)] = name

    fps, missing = {}, []
    for ref, p in PARTS.items():
        fp = load_fp(p["fp"])
        fp.SetReference(ref)
        fp.SetValue(p["value"])
        board.Add(fp)
        fps[ref] = fp
        for pin in list(padnet[ref]):                     # combined USB-C pad names, e.g. A1B12
            m = re.fullmatch(r"([AB]\d+)([AB]\d+)", pin)
            if m:
                padnet[ref][m.group(1)] = padnet[ref][m.group(2)] = padnet[ref].pop(pin)
            elif pin == "SH":
                padnet[ref]["S1"] = padnet[ref].pop(pin)
        have = {pad.GetNumber() for pad in fp.Pads()}
        for pad in fp.Pads():
            n = padnet[ref].get(pad.GetNumber())
            if n:
                pad.SetNet(nets[n])
        for pin in padnet[ref]:
            if pin not in have:
                missing.append(f"{ref}.{pin}")

    for ref, (x, y, r) in ANCHOR.items():
        place_center(fps[ref], x, y, r)

    for anc, (side, refs) in SAT.items():
        gap = 0.8
        off = GRIP if anc in ("J7", "J8", "J9") else (1.6 if anc == "U1" else gap)   # grip room for XH plugs; routing channel at U1
        ab = bbox(fps[anc])
        ax0, ay0 = pcbnew.ToMM(ab.GetLeft()) - OX, pcbnew.ToMM(ab.GetTop()) - OY
        ax1, ay1 = pcbnew.ToMM(ab.GetRight()) - OX, pcbnew.ToMM(ab.GetBottom()) - OY
        cur = None
        for ref in refs:
            fp = fps[ref]
            vertical = side in ("left", "right")
            place_center(fp, 0, 0, 90 if vertical else 0)
            w, h = size(fp)
            if side == "above":
                cur = ax0 if cur is None else cur
                place_center(fp, cur + w / 2, ay0 - off - h / 2, 0); cur += w + gap
            elif side == "below":
                cur = ax0 if cur is None else cur
                place_center(fp, cur + w / 2, ay1 + gap + h / 2, 0); cur += w + gap
            elif side == "left":
                cur = ay0 if cur is None else cur
                place_center(fp, ax0 - off - w / 2, cur + h / 2, 90); cur += h + gap
            else:
                cur = ay0 if cur is None else cur
                place_center(fp, ax1 + gap + w / 2, cur + h / 2, 90); cur += h + gap

    # resolve satellite overlaps: spiral search for the nearest free spot inside the board
    def box(fp, pad=0.25):
        bb = bbox(fp)
        return (pcbnew.ToMM(bb.GetLeft()) - OX - pad, pcbnew.ToMM(bb.GetTop()) - OY - pad,
                pcbnew.ToMM(bb.GetRight()) - OX + pad, pcbnew.ToMM(bb.GetBottom()) - OY + pad)
    def hit(A, B):
        return A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]
    def grip_zones():   # clear band above and beside each XH plug
        out = []
        for r in ("J7", "J8", "J9"):
            x0, y0, x1, y1 = box(fps[r], 0)
            out.append((x0 - 1.0, y0 - GRIP + 0.5, x1 + 1.0, y0))
        return out
    fixed = [box(fps[r]) for r in ANCHOR] + grip_zones()
    import math
    for anc, (side, refs) in SAT.items():
        for ref in refs:
            fp = fps[ref]
            A = box(fp)
            cx, cy = (A[0] + A[2]) / 2, (A[1] + A[3]) / 2
            ok = lambda B: B[0] >= 0.5 and B[1] >= 0.5 and B[2] <= W - 0.5 and B[3] <= H - 0.5 and not any(hit(B, F) for F in fixed)
            if not ok(A):
                for rad in [i * 0.5 for i in range(1, 40)]:
                    done = False
                    for k in range(int(8 * rad)):
                        t = 2 * math.pi * k / int(8 * rad)
                        dx, dy = rad * math.cos(t), rad * math.sin(t)
                        B = (A[0] + dx, A[1] + dy, A[2] + dx, A[3] + dy)
                        if ok(B):
                            fp.Move(pcbnew.VECTOR2I(MM(dx), MM(dy))); A = B; done = True; break
                    if done:
                        break
            fixed.append(A)

    unplaced = [r for r in PARTS if r not in ANCHOR and not any(r in v[1] for v in SAT.values())]

    # outline
    pts = [(0, 0), (W, 0), (W, H), (0, H), (0, 0)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(MM(OX + x0), MM(OY + y0)))
        s.SetEnd(pcbnew.VECTOR2I(MM(OX + x1), MM(OY + y1)))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)

    # bottom GND pour over the whole board
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu)
    z.SetNet(nets["GND"])
    ol = z.Outline()
    ol.NewOutline()
    for x, y in [(0.3, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 0.3), (0.3, H - 0.3)]:
        ol.Append(MM(OX + x), MM(OY + y))
    z.SetLocalClearance(MM(0.3))
    z.SetMinThickness(MM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    board.Add(z)

    # overlap report (bounding boxes, 0.2 mm tolerance)
    boxes = {}
    for ref, fp in fps.items():
        b = bbox(fp)
        boxes[ref] = (pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY,
                      pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)
    over = []
    refs = list(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            A, B = boxes[a], boxes[b]
            if A[0] < B[2] - 0.2 and B[0] < A[2] - 0.2 and A[1] < B[3] - 0.2 and B[1] < A[3] - 0.2:
                over.append(f"{a}/{b}")
    grip = [f"{r}@grip" for r, B in boxes.items() if r not in ("J7", "J8", "J9")
            for Z in grip_zones() if B[0] < Z[2] and Z[0] < B[2] and B[1] < Z[3] and Z[1] < B[3]]
    over += grip
    outside = [r for r, (x0, y0, x1, y1) in boxes.items()
               if r != "U1" and (x0 < -0.1 or y0 < -0.1 or x1 > W + 0.1 or y1 > H + 0.1)]

    pcbnew.SaveBoard(OUT, board)
    write_project()
    report = dict(missing_pads=missing, unplaced=unplaced, overlaps=over, outside=outside,
                  boxes={k: [round(v, 1) for v in b] for k, b in boxes.items()})
    json.dump(report, open(os.path.join(HERE, "placement-report.json"), "w"), indent=1)
    print("missing pads:", missing)
    print("unplaced:", unplaced)
    print("overlaps:", len(over), over)
    print("outside board:", outside)


def write_project():
    pro = {
        "board": {"design_settings": {"rules": {"min_clearance": 0.2, "min_track_width": 0.2,
                                                "min_via_diameter": 0.6, "min_through_hole_diameter": 0.3}}},
        "net_settings": {
            "classes": [{"name": "Default", "track_width": 0.25, "clearance": 0.2,
                         "via_diameter": 0.6, "via_drill": 0.3, "wire_width": 6, "bus_width": 12,
                         "diff_pair_width": 0.2, "diff_pair_gap": 0.15, "diff_pair_via_gap": 0.25,
                         "microvia_diameter": 0.3, "microvia_drill": 0.1, "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)",
                         "schematic_color": "rgba(0, 0, 0, 0.000)", "priority": 2147483647}]
                       + [{"name": n, "track_width": t, "clearance": c, "via_diameter": vd, "via_drill": vh,
                           "wire_width": 6, "bus_width": 12, "diff_pair_width": 0.2, "diff_pair_gap": 0.15,
                           "diff_pair_via_gap": 0.25, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                           "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)",
                           "schematic_color": "rgba(0, 0, 0, 0.000)", "priority": i}
                          for i, (n, t, c, vd, vh, _) in enumerate(CLASSES)],
            "meta": {"version": 3},
            "netclass_patterns": [{"netclass": n, "pattern": p} for n, *_r, pats in CLASSES for p in pats],
        },
        "meta": {"filename": "s2-control.kicad_pro", "version": 1},
    }
    json.dump(pro, open(OUT.replace(".kicad_pcb", ".kicad_pro"), "w"), indent=2)


def export_dsn():
    board = pcbnew.LoadBoard(OUT)
    ok = pcbnew.ExportSpecctraDSN(board, OUT.replace(".kicad_pcb", ".dsn"))
    print("dsn export:", ok)


def import_ses():
    board = pcbnew.LoadBoard(OUT)
    ok = pcbnew.ImportSpecctraSES(board, OUT.replace(".kicad_pcb", ".ses"))
    print("ses import:", ok)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(OUT.replace(".kicad_pcb", "-routed.kicad_pcb"), board)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "place"
    if cmd == "place":
        place()
    elif cmd == "dsn":
        export_dsn()
    elif cmd == "import":
        import_ses()
