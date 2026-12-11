#!/usr/bin/python3
"""S2 control board: write the fab/assembly package into ../release/.

Run:  /usr/bin/python3 export_release.py [routed.kicad_pcb]
Outputs: Gerbers + Excellon drill zip (JLCPCB layer set), BOM and CPL CSVs (JLCPCB columns),
top/bottom SVG+PNG views, DRC report, and the board/project files.
"""
import collections, csv, os, runpy, shutil, subprocess, sys, zipfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "s2-control-routed.kicad_pcb")
REL = os.path.join(HERE, "..", "release")
NAME = "s2-control"
OX, OY, BH = 50.0, 50.0, 85.0


def run(*a):
    print(" ".join(a))
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL)


def main():
    os.makedirs(REL, exist_ok=True)
    pcb = os.path.join(REL, NAME + ".kicad_pcb")
    # board with the drill/place origin at the lower-left corner of the outline
    b = pcbnew.LoadBoard(SRC)
    b.GetDesignSettings().SetAuxOrigin(pcbnew.VECTOR2I(pcbnew.FromMM(OX), pcbnew.FromMM(OY + BH)))
    pcbnew.SaveBoard(pcb, b)
    shutil.copy(SRC.replace(".kicad_pcb", ".kicad_pro"), pcb.replace(".kicad_pcb", ".kicad_pro"))

    # Gerbers + drill
    gdir = os.path.join(REL, "gerbers")
    shutil.rmtree(gdir, ignore_errors=True); os.makedirs(gdir)
    run("kicad-cli", "pcb", "export", "gerbers", "--layers",
        "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
        "--subtract-soldermask", "--use-drill-file-origin", "-o", gdir + "/", pcb)
    run("kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "plot",
        "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", gdir + "/", pcb)
    zpath = os.path.join(REL, NAME + "-gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)

    # BOM (JLCPCB: Comment, Designator, Footprint, LCSC Part #) from the generator's PARTS
    g = runpy.run_path(os.path.join(HERE, "..", "s2_control_board.py"), run_name="notmain")
    fpsub = runpy.run_path(os.path.join(HERE, "build_pcb.py"), run_name="notmain")["FP_SUB"]
    groups = collections.OrderedDict()
    skipped = []
    for ref, p in g["PARTS"].items():
        if p["dnp"] or ref.startswith("H"):
            skipped.append(ref); continue
        key = (p["value"], fpsub.get(p["fp"], p["fp"]).split(":")[1], p.get("lcsc", ""), p.get("mpn", ""))
        groups.setdefault(key, []).append(ref)
    with open(os.path.join(REL, NAME + "-bom.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN"])
        for (val, fp, lcsc, mpn), refs in groups.items():
            w.writerow([val, ",".join(refs), fp, lcsc, mpn])
    print("BOM lines", len(groups), "not assembled:", skipped)

    # CPL from KiCad's position file, origin at the board's lower-left corner
    tmp = os.path.join(REL, "pos.csv")
    run("kicad-cli", "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
        "--use-drill-file-origin", "-o", tmp, pcb)
    with open(tmp) as f, open(os.path.join(REL, NAME + "-cpl.csv"), "w", newline="") as o:
        w = csv.writer(o)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in csv.DictReader(f):
            if row["Ref"].startswith("H") or g["PARTS"].get(row["Ref"], {}).get("dnp"):
                continue
            w.writerow([row["Ref"], row["PosX"] + "mm", row["PosY"] + "mm",
                        "Top" if row["Side"] == "top" else "Bottom", row["Rot"]])
    os.remove(tmp)

    # views (KiCad 7 has no 3D render in kicad-cli): SVG plots -> PNG
    for side, layers, mirror in (("top", "F.Cu,F.SilkS,F.Mask,Edge.Cuts", []),
                                 ("bottom", "B.Cu,B.SilkS,B.Mask,Edge.Cuts", ["--mirror"])):
        svg = os.path.join(REL, f"{NAME}-{side}.svg")
        run("kicad-cli", "pcb", "export", "svg", "--layers", layers, "--exclude-drawing-sheet",
            "--page-size-mode", "2", *mirror, "-o", svg, pcb)
        run("rsvg-convert", "-w", "2000", "-b", "white", svg, "-o", svg.replace(".svg", ".png"))

    # DRC report on the release copy (kicad-cli 7 has no 'pcb drc'; drc.py uses pcbnew.WriteDRCReport)
    subprocess.run(["/usr/bin/python3", os.path.join(HERE, "drc.py"), pcb,
                    os.path.join(REL, NAME + "-drc.rpt")], check=True)


if __name__ == "__main__":
    main()
