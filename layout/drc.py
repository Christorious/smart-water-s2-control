#!/usr/bin/python3
"""KiCad 7 DRC from Python (kicad-cli 7 has no 'pcb drc').  Refills zones first.

Run:  /usr/bin/python3 drc.py board.kicad_pcb [report.rpt] [--save]
Prints error/warning counts by type and the unconnected count.
"""
import collections, re, sys
import pcbnew

pcb = sys.argv[1]
rpt = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else pcb.replace(".kicad_pcb", "-drc.rpt")
b = pcbnew.LoadBoard(pcb)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
if "--save" in sys.argv:
    pcbnew.SaveBoard(pcb, b)
pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
txt = open(rpt).read()
cnt = collections.Counter()
for m in re.finditer(r"^\[(\w+)\]: .*\n\s+.*Severity: (\w+)", txt, re.M):
    cnt[(m.group(2), m.group(1))] += 1  # (severity, type)
for (sev, kind), n in sorted(cnt.items()):
    print(f"{sev:8s} {kind:28s} {n}")
for line in txt.splitlines():
    if line.startswith("**"):
        print(line)
print("report:", rpt)
