#!/usr/bin/python3
"""S2 control board: two-layer grid maze router (A* in astar.c) driven through pcbnew.

Run:  /usr/bin/python3 route_pcb.py [in.kicad_pcb] [out.kicad_pcb]
Defaults: s2-control.kicad_pcb (placed, unrouted) -> s2-control-routed.kicad_pcb.
Grid 0.05 mm, 8 directions, vias between F.Cu and B.Cu. Clearances are checked exactly against
pad polygons, tracks, vias, holes, the board edge and the U1 antenna keep-out. GND gets a via
fan-out per SMD pad, F.Cu and B.Cu pours and stitching vias. Final check is KiCad DRC.
"""
import ctypes, functools, math, os, subprocess, sys, time
print = functools.partial(print, flush=True)
import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SRC = ARGS[0] if len(ARGS) > 0 else os.path.join(HERE, "s2-control.kicad_pcb")
DST = ARGS[1] if len(ARGS) > 1 else os.path.join(HERE, "s2-control-routed.kicad_pcb")

PLACED = os.path.join(HERE, "s2-control.kicad_pcb")   # unrouted board written by build_pcb.py place
G = 0.05                      # grid pitch, mm
OX, OY, BW, BH = 50.0, 50.0, 110.0, 85.0
NX, NY = int(round(BW / G)) + 1, int(round(BH / G)) + 1
DMAX = 1.2                    # distance fields are exact up to this reach, mm
BIG = 9.0
M = 0.012                     # numerical margin on every clearance, mm
EDGE = 0.5                    # copper to board edge (KiCad default)
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)

# net classes: widths tried in order (full, then neck-downs), clearance, via dia/drill
POWER = ["PV_RAW", "PV_FUSED", "PV_PROT", "BAT_RAW", "BAT_FUSED", "BAT_PROT", "VIN_FILT",
         "BUCK_SW", "5V", "VBUS", "K1_COIL_LO"]
RAIL = ["3V3", "3V3_SW", "5V_SW"]
FINE = ["USB_DP", "USB_DN", "USB_CC1", "USB_CC2"]


def nclass(name):
    if name in POWER:
        return dict(w=[1.2, 0.5, 0.25], c=0.2, vd=0.8, vh=0.4, pen=[0, 2.0, 6.0], neck=[99, 99, 1.5])
    if name in RAIL:
        return dict(w=[0.6, 0.4, 0.25], c=0.2, vd=0.6, vh=0.3, pen=[0, 1.0, 4.0], neck=[99, 99, 1.5])
    if name == "GND":
        return dict(w=[0.6, 0.4, 0.25], c=0.2, vd=0.6, vh=0.3, pen=[0, 0.5, 1.0], neck=[99, 99, 99])
    if name in FINE:
        return dict(w=[0.2], c=0.2, vd=0.6, vh=0.3, pen=[0], neck=[99])
    return dict(w=[0.25, 0.2], c=0.2, vd=0.6, vh=0.3, pen=[0, 3.0], neck=[99, 1.2])


lib = None


def load_astar():
    global lib
    so = os.path.join("/tmp", "s2_astar.so")
    src = os.path.join(HERE, "astar.c")
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.check_call(["gcc", "-O2", "-shared", "-fPIC", src, "-o", so])
    lib = ctypes.CDLL(so)
    P = ctypes.c_void_p
    lib.astar.argtypes = [ctypes.c_int, ctypes.c_int, P, P, P, P, P, ctypes.c_float, ctypes.c_float,
                          ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, P, ctypes.c_int, ctypes.c_long]
    lib.astar.restype = ctypes.c_int


# ------------------------------------------------------------------ geometry on the grid
def cell(xmm, ymm):            # absolute mm -> (i, j) float
    return (xmm - OX) / G, (ymm - OY) / G


def window(x0, y0, x1, y1, reach=DMAX):
    i0 = max(0, int(math.floor((x0 - reach - OX) / G)))
    i1 = min(NX, int(math.ceil((x1 + reach - OX) / G)) + 1)
    j0 = max(0, int(math.floor((y0 - reach - OY) / G)))
    j1 = min(NY, int(math.ceil((y1 + reach - OY) / G)) + 1)
    return j0, j1, i0, i1


def grid_pts(win):
    j0, j1, i0, i1 = win
    xs = OX + np.arange(i0, i1) * G
    ys = OY + np.arange(j0, j1) * G
    return np.meshgrid(xs, ys)


def seg_dist(X, Y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return np.hypot(X - ax, Y - ay)
    t = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1)
    return np.hypot(X - ax - t * dx, Y - ay - t * dy)


def poly_dist(X, Y, pts):
    d = np.full(X.shape, BIG)
    inside = np.zeros(X.shape, bool)
    n = len(pts)
    for k in range(n):
        ax, ay = pts[k]; bx, by = pts[(k + 1) % n]
        d = np.minimum(d, seg_dist(X, Y, ax, ay, bx, by))
        cond = (ay > Y) != (by > Y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xint = ax + (Y - ay) * (bx - ax) / (by - ay)
        inside ^= cond & (X < xint)
    return np.where(inside, -d, d)


# ------------------------------------------------------------------ distance fields
class Fields:
    """Per layer: e1 = nearest item distance (clearance-adjusted), n1 = its net, e2 = nearest among other nets."""

    def __init__(self):
        self.e1 = np.full((2, NY, NX), BIG, np.float32)
        self.n1 = np.full((2, NY, NX), -9, np.int32)
        self.e2 = np.full((2, NY, NX), BIG, np.float32)

    def add(self, L, net, win, e):
        j0, j1, i0, i1 = win
        E1 = self.e1[L, j0:j1, i0:i1]; N1 = self.n1[L, j0:j1, i0:i1]; E2 = self.e2[L, j0:j1, i0:i1]
        e = e.astype(np.float32)
        same = N1 == net
        better = (~same) & (e < E1)
        other = (~same) & (~better)
        E2[:] = np.where(better, E1, np.where(other, np.minimum(E2, e), E2))
        E1[:] = np.where(same, np.minimum(E1, e), np.where(better, e, E1))
        N1[:] = np.where(better, net, N1)

    def foreign(self, L, net, win):
        j0, j1, i0, i1 = win
        E1 = self.e1[L, j0:j1, i0:i1]; N1 = self.n1[L, j0:j1, i0:i1]; E2 = self.e2[L, j0:j1, i0:i1]
        return np.where(N1 == net, E2, E1)


class Item:
    __slots__ = ("kind", "net", "layers", "geo", "adj", "bbox", "ref", "obj", "d")


def item_dist(it, win):
    X, Y = grid_pts(win)
    if it.kind == "poly":
        return poly_dist(X, Y, it.geo)
    if it.kind == "seg":
        ax, ay, bx, by, hw = it.geo
        return seg_dist(X, Y, ax, ay, bx, by) - hw
    cx, cy, r = it.geo
    return np.hypot(X - cx, Y - cy) - r


# ------------------------------------------------------------------ router
class Router:
    def __init__(self, board):
        self.b = board
        self.netnames = {}
        self.fixed = Fields()
        self.routed = Fields()
        self.pads = []            # Items for pads
        self.netpads = {}         # net -> [pad items]
        self.ritems = {}          # net -> [routed Items]
        self.keepd = np.full((2, NY, NX), BIG, np.float32)   # distance to rule-area keep-outs (<0 inside)
        self.hist = np.zeros((2, NY, NX), np.float32)        # congestion history cost
        X, Y = grid_pts((0, NY, 0, NX))
        self.edge = np.minimum(np.minimum(X - OX, OX + BW - X), np.minimum(Y - OY, OY + BH - Y)).astype(np.float32)
        self.netcode = {}
        self.ep_done = set()
        for name, ni in board.GetNetsByName().items():
            name = str(name)
            if name:
                self.netcode[name] = ni.GetNetCode()
                self.netnames[ni.GetNetCode()] = name
        self.build_fixed()

    def build_fixed(self):
        for fp in self.b.GetFootprints():
            for z in fp.Zones():
                if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                    ol = z.Outline()
                    pts = [(ol.CVertex(i).x / 1e6, ol.CVertex(i).y / 1e6) for i in range(ol.TotalVertices())]
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    win = window(min(xs), min(ys), max(xs), max(ys))
                    X, Y = grid_pts(win)
                    kd = poly_dist(X, Y, pts).astype(np.float32)
                    j0, j1, i0, i1 = win
                    for L in (0, 1):
                        if z.IsOnLayer(LAYERS[L]):
                            self.keepd[L, j0:j1, i0:i1] = np.minimum(self.keepd[L, j0:j1, i0:i1], kd)
            for pad in fp.Pads():
                net = pad.GetNetCode() if pad.GetNetCode() > 0 else -1
                lays = [L for L in (0, 1) if pad.IsOnLayer(LAYERS[L])]
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH or not lays:
                    if pad.GetDrillSize().x > 0:   # bare hole: hole clearance 0.25
                        it = Item(); it.kind = "circle"; it.net = -2; it.layers = [0, 1]
                        c = pad.GetPosition(); r = pad.GetDrillSize().x / 2e6
                        it.geo = (c.x / 1e6, c.y / 1e6, r); it.adj = 0.05
                        it.bbox = (it.geo[0] - r, it.geo[1] - r, it.geo[0] + r, it.geo[1] + r)
                        self.add_item(self.fixed, it)
                    continue
                ps = pcbnew.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(ps, LAYERS[lays[0]], 0, pcbnew.FromMM(0.003))
                o = ps.Outline(0)
                pts = [(o.CPoint(i).x / 1e6, o.CPoint(i).y / 1e6) for i in range(o.PointCount())]
                it = Item(); it.kind = "poly"; it.net = net; it.layers = lays; it.geo = pts
                name = self.netnames.get(net, "")
                it.adj = 0.0
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                it.bbox = (min(xs), min(ys), max(xs), max(ys))
                it.ref = f"{fp.GetReference()}.{pad.GetNumber()}"
                it.obj = pad
                self.add_item(self.fixed, it, keep_d=True)
                self.pads.append(it)
                if net > 0:
                    self.netpads.setdefault(net, []).append(it)

    def add_item(self, fields, it, keep_d=False):
        win = window(*it.bbox)
        d = item_dist(it, win)
        if keep_d:
            it.d = (win, d.astype(np.float32))
        for L in it.layers:
            fields.add(L, it.net, win, d - it.adj)

    def rebuild_routed(self):
        self.routed = Fields()
        for net, its in self.ritems.items():
            for it in its:
                self.add_item(self.routed, it)

    # -------------------------------------------------------------- one connection
    def own_mask(self, net, win, items, L):
        j0, j1, i0, i1 = win
        m = np.zeros((j1 - j0, i1 - i0), bool)
        for it in items:
            if L not in it.layers:
                continue
            bx0, by0, bx1, by1 = it.bbox
            w2 = window(bx0, by0, bx1, by1, 0.1)
            a0, a1, b0, b1 = max(w2[0], j0), min(w2[1], j1), max(w2[2], i0), min(w2[3], i1)
            if a0 >= a1 or b0 >= b1:
                continue
            sub = (a0, a1, b0, b1)
            if it.kind == "poly" and it.d is not None:
                (pj0, pj1, pi0, pi1), dd = it.d
                d = dd[a0 - pj0:a1 - pj0, b0 - pi0:b1 - pi0]
            else:
                d = item_dist(it, sub)
            m[a0 - j0:a1 - j0, b0 - i0:b1 - i0] |= d <= -0.005
        return m

    def connect(self, net, cls, tree_items, targets, margin=6.0, soft=False, via_target=False,
                maxexp=40_000_000):
        """targets: list of lists of pad items (groups). Returns (path, group index) or None."""
        allb = [it.bbox for it in tree_items] + [it.bbox for g in targets for it in g]
        x0 = min(b[0] for b in allb); y0 = min(b[1] for b in allb)
        x1 = max(b[2] for b in allb); y1 = max(b[3] for b in allb)
        win = window(x0, y0, x1, y1, margin)
        j0, j1, i0, i1 = win
        Hh, Ww = j1 - j0, i1 - i0
        ws, pens, necks, c = cls["w"], cls["pen"], cls["neck"], cls["c"]
        level = np.full((2, Hh, Ww), 99, np.int8)
        extra = np.zeros((2, Hh, Ww), np.float32)
        foreign = []
        # distance to own pads for neck-down permission
        dpad = np.full((Hh, Ww), BIG, np.float32)
        for it in self.netpads.get(net, []):
            (pj0, pj1, pi0, pi1), dd = it.d
            a0, a1, b0, b1 = max(pj0, j0), min(pj1, j1), max(pi0, i0), min(pi1, i1)
            if a0 < a1 and b0 < b1:
                dpad[a0 - j0:a1 - j0, b0 - i0:b1 - i0] = np.minimum(
                    dpad[a0 - j0:a1 - j0, b0 - i0:b1 - i0], dd[a0 - pj0:a1 - pj0, b0 - pi0:b1 - pi0])
        edge = self.edge[j0:j1, i0:i1]
        for L in (0, 1):
            ff = self.fixed.foreign(L, net, win)
            fr = self.routed.foreign(L, net, win)
            keep = self.keepd[L, j0:j1, i0:i1]
            f = np.minimum(ff, fr)
            foreign.append(f)
            for k in range(len(ws) - 1, -1, -1):
                req = ws[k] / 2 + c + M
                ok = (f >= req) & (edge >= ws[k] / 2 + EDGE + M) & (keep >= ws[k] / 2 + M) & (dpad <= necks[k])
                level[L][ok] = k
            if soft:   # cells blocked only by other nets' tracks/vias: passable at a price
                for k in range(len(ws) - 1, -1, -1):
                    req = ws[k] / 2 + c + M
                    oks = (ff >= req) & (edge >= ws[k] / 2 + EDGE + M) & (keep >= ws[k] / 2 + M) & (dpad <= necks[k])
                    level[L][oks & (level[L] >= 50)] = k + 50
            lv = level[L]
            for k in range(len(ws)):
                extra[L][lv == k] = pens[k]
                extra[L][lv == k + 50] = pens[k] + 25.0
        extra += self.hist[:, j0:j1, i0:i1]
        usable = (level < 99)
        # vias
        rv = cls["vd"] / 2
        vok = (foreign[0] >= rv + c + M) & (foreign[1] >= rv + c + M) & (edge >= rv + EDGE + M) & \
              (self.keepd[0, j0:j1, i0:i1] >= rv + M) & (self.keepd[1, j0:j1, i0:i1] >= rv + M)
        own_smd = np.zeros((Hh, Ww), bool)
        for it in self.netpads.get(net, []):     # no vias in own pads
            (pj0, pj1, pi0, pi1), dd = it.d
            a0, a1, b0, b1 = max(pj0, j0), min(pj1, j1), max(pi0, i0), min(pi1, i1)
            if a0 < a1 and b0 < b1:
                own_smd[a0 - j0:a1 - j0, b0 - i0:b1 - i0] |= dd[a0 - pj0:a1 - pj0, b0 - pi0:b1 - pi0] < rv + 0.05
        for it in self.ritems.get(net, []):      # keep own vias apart (hole to hole)
            if it.kind == "circle":
                X, Y = grid_pts(win)
                own_smd |= np.hypot(X - it.geo[0], Y - it.geo[1]) < it.geo[2] + rv + 0.3
        vok &= ~own_smd
        start = np.stack([self.own_mask(net, win, tree_items, L) for L in (0, 1)])
        tmask = np.zeros((2, Hh, Ww), bool)
        tgid = np.full((2, Hh, Ww), -1, np.int16)
        for gi, g in enumerate(targets):
            for L in (0, 1):
                m = self.own_mask(net, win, g, L)
                tmask[L] |= m
                tgid[L][m] = gi
        if via_target:
            tmask[1] = usable[1].copy()
        tmask &= usable
        start &= usable
        if not start.any() or not tmask.any():
            return None, "no usable start/target cells"
        tj, ti = np.nonzero(tmask.any(0))
        out = np.zeros(2 * 200000, np.int32)
        u8 = np.ascontiguousarray(usable.astype(np.uint8))
        v8 = np.ascontiguousarray(vok.astype(np.uint8))
        s8 = np.ascontiguousarray(start.astype(np.uint8))
        t8 = np.ascontiguousarray(tmask.astype(np.uint8))
        ex = np.ascontiguousarray(extra)
        n = lib.astar(Ww, Hh, u8.ctypes.data, v8.ctypes.data, s8.ctypes.data, t8.ctypes.data,
                      ex.ctypes.data, 1.0, 2.5, 40.0, 0.6, 2.0,
                      int(ti.min()), int(tj.min()), int(ti.max()), int(tj.max()),
                      out.ctypes.data, 200000, maxexp)
        if n <= 0:
            return None, f"astar {n}"
        path = []
        for k in range(n):
            L, cidx = int(out[2 * k]), int(out[2 * k + 1])
            jj, ii = divmod(cidx, Ww)
            lvl = int(level[L, jj, ii])
            path.append((L, ii + i0, jj + j0, lvl % 50, lvl >= 50))
        L, ii, jj = path[-1][:3]
        gi = int(tgid[L, jj - j0, ii - i0])
        return (path, gi), None

    # -------------------------------------------------------------- emit board items
    def emit(self, net, cls, path):
        """Convert a cell path to tracks and vias; returns list of new Items."""
        new = []
        ws = cls["w"]
        segs = []   # (L, (i,j)start, (i,j)end, width)
        k = 0
        cur = None
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:           # via at a's cell
                if cur:
                    segs.append(cur); cur = None
                new.append(self.make_via(net, cls, a[1], a[2]))
                continue
            d = (b[1] - a[1], b[2] - a[2])
            w = ws[max(a[3], b[3])]
            if cur and cur[0] == a[0] and cur[3] == w and cur[4] == d:
                cur = (cur[0], cur[1], (b[1], b[2]), w, d)
            else:
                if cur:
                    segs.append(cur)
                cur = (a[0], (a[1], a[2]), (b[1], b[2]), w, d)
        if cur:
            segs.append(cur)
        for L, s, e, w, _ in segs:
            new.append(self.make_track(net, L, s, e, w))
        # T-junctions: a path end inside an existing own track gets a stub to the track and a split
        for end in (path[0], path[-1]):
            self.tie_end(net, end, new)
        return new

    def mm(self, i, j):
        return OX + i * G, OY + j * G

    def make_track(self, net, L, s, e, w):
        x0, y0 = self.mm(*s); x1, y1 = self.mm(*e)
        it = Item(); it.kind = "seg"; it.net = net; it.layers = [L]; it.adj = 0
        it.geo = (x0, y0, x1, y1, w / 2); it.d = None
        it.bbox = (min(x0, x1) - w / 2, min(y0, y1) - w / 2, max(x0, x1) + w / 2, max(y0, y1) + w / 2)
        return it

    def make_via(self, net, cls, i, j):
        x, y = self.mm(i, j)
        it = Item(); it.kind = "circle"; it.net = net; it.layers = [0, 1]
        it.adj = 0
        it.geo = (x, y, cls["vd"] / 2); it.d = cls["vh"]
        r = cls["vd"] / 2
        it.bbox = (x - r, y - r, x + r, y + r)
        return it

    def tie_end(self, net, end, new):
        L, i, j = end[:3]
        x, y = self.mm(i, j)
        for p in self.netpads.get(net, []):
            if L in p.layers:
                (pj0, pj1, pi0, pi1), dd = p.d
                if pj0 <= j < pj1 and pi0 <= i < pi1 and dd[j - pj0, i - pi0] <= 0:
                    return
        lst = self.ritems.setdefault(net, [])
        for it in list(lst):
            if it.kind == "circle":
                if math.hypot(x - it.geo[0], y - it.geo[1]) <= it.geo[2]:
                    if math.hypot(x - it.geo[0], y - it.geo[1]) > 1e-6:
                        w = 0.25
                        t = self.make_track(net, L, (i, j), cell(it.geo[0], it.geo[1]), w)
                        t.geo = (x, y, it.geo[0], it.geo[1], w / 2)
                        new.append(t)
                    return
        for it in list(lst):
            if it.kind != "seg" or L not in it.layers:
                continue
            ax, ay, bx, by, hw = it.geo
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0 if L2 == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L2))
            px, py = ax + t * dx, ay + t * dy
            if math.hypot(x - px, y - py) <= hw + 1e-6:
                if 1e-6 < t < 1 - 1e-6:       # split the existing track at the projection
                    lst.remove(it)
                    for (sx, sy, ex, ey) in ((ax, ay, px, py), (px, py, bx, by)):
                        n2 = Item(); n2.kind = "seg"; n2.net = net; n2.layers = [L]; n2.adj = it.adj
                        n2.geo = (sx, sy, ex, ey, hw); n2.d = None
                        n2.bbox = (min(sx, ex) - hw, min(sy, ey) - hw, max(sx, ex) + hw, max(sy, ey) + hw)
                        lst.append(n2)
                if math.hypot(x - px, y - py) > 1e-6:
                    w = min(2 * hw, 0.25) if hw * 2 < 0.25 else 0.25
                    stub = Item(); stub.kind = "seg"; stub.net = net; stub.layers = [L]; stub.adj = it.adj
                    stub.geo = (x, y, px, py, w / 2); stub.d = None
                    stub.bbox = (min(x, px) - w / 2, min(y, py) - w / 2, max(x, px) + w / 2, max(y, py) + w / 2)
                    new.append(stub)
                return

    def commit(self, net, items):
        self.ritems.setdefault(net, []).extend(items)
        for it in items:
            self.add_item(self.routed, it)
            if net == self.netcode["GND"]:      # GND fan-out is never ripped up: treat as fixed
                self.add_item(self.fixed, it)

    def rip(self, net):
        self.ritems.pop(net, None)

    # -------------------------------------------------------------- whole nets
    def pad_groups(self, net):
        pads = self.netpads.get(net, [])
        groups = []
        for p in pads:       # pads that overlap physically form one node
            hit = [g for g in groups if any(self.overlap(p, q) for q in g)]
            ng = [p] + [q for g in hit for q in g]
            groups = [g for g in groups if g not in hit] + [ng]
        return groups

    def overlap(self, a, b):
        if not set(a.layers) & set(b.layers):
            return False
        A, B = a.bbox, b.bbox
        if A[0] > B[2] or B[0] > A[2] or A[1] > B[3] or B[1] > A[3]:
            return False
        (aj0, aj1, ai0, ai1), da = a.d
        (bj0, bj1, bi0, bi1), db = b.d
        j0, j1, i0, i1 = max(aj0, bj0), min(aj1, bj1), max(ai0, bi0), min(ai1, bi1)
        if j0 >= j1 or i0 >= i1:
            return False
        return bool(((da[j0 - aj0:j1 - aj0, i0 - ai0:i1 - ai0] <= 0) & (db[j0 - bj0:j1 - bj0, i0 - bi0:i1 - bi0] <= 0)).any())

    def route_net(self, name, soft=False):
        net = self.netcode[name]
        cls = nclass(name)
        groups = self.pad_groups(net)
        if len(groups) < 2:
            return True, []
        cx = np.mean([(g[0].bbox[0] + g[0].bbox[2]) / 2 for g in groups])
        cy = np.mean([(g[0].bbox[1] + g[0].bbox[3]) / 2 for g in groups])
        groups.sort(key=lambda g: math.hypot((g[0].bbox[0] + g[0].bbox[2]) / 2 - cx, (g[0].bbox[1] + g[0].bbox[3]) / 2 - cy))
        tree = list(groups[0])
        remaining = groups[1:]
        conflicts = set()
        while remaining:
            res = None
            for margin in (4.0, 10.0, 30.0):
                res, err = self.connect(net, cls, tree + self.ritems.get(net, []), remaining, margin, soft=soft)
                if res:
                    break
            if not res:
                return False, conflicts
            path, gi = res
            items = self.emit(net, cls, path)
            if soft:
                conflicts |= self.conflicting(net, cls, items)
                for p in path:          # remember contested cells
                    if p[4]:
                        L, i, j = p[:3]
                        self.hist[L, max(0, j - 4):j + 5, max(0, i - 4):i + 5] += 1.5
            self.commit(net, items)
            tree += remaining.pop(gi)
        return True, conflicts

    def conflicting(self, net, cls, items):
        """routed nets whose copper violates clearance against the new items"""
        out = set()
        for it in items:
            win = window(*it.bbox, reach=0.6)
            d = item_dist(it, win)
            for L in it.layers:
                fr = self.routed.foreign(L, net, win)
                j0, j1, i0, i1 = win
                bad = (d <= 0) & (fr < cls["c"] + M)
                if bad.any():
                    for onet, its in self.ritems.items():
                        if onet == net:
                            continue
                        for o in its:
                            if L not in o.layers:
                                continue
                            ob = o.bbox
                            if ob[0] > it.bbox[2] + 1 or it.bbox[0] > ob[2] + 1 or ob[1] > it.bbox[3] + 1 or it.bbox[1] > ob[3] + 1:
                                continue
                            od = item_dist(o, win)
                            if ((d <= 0) & (od - o.adj < cls["c"] + M + 0.0) ).any() or \
                               ((od <= 0) & (d - it.adj < cls["c"] + M)).any():
                                out.add(onet); break
        return out

    # -------------------------------------------------------------- GND
    def gnd_fanout(self):
        net = self.netcode["GND"]
        cls = nclass("GND")
        fails = []
        groups = self.pad_groups(net)
        for g in groups:
            if any(0 in p.layers and 1 in p.layers for p in g) or any(p.ref in self.ep_done for p in g):
                continue                       # THT or EP with vias: the pours reach it on both layers
            if self.ritems.get(net):           # already tied to routed GND copper (resume)
                win = window(*g[0].bbox, reach=0.1)
                pm = self.own_mask(net, win, g, 0)
                if (pm & self.own_mask(net, win, self.ritems[net], 0)).any():
                    continue
            ok = False
            for margin in (2.0, 4.0, 8.0):
                res, err = self.connect(net, cls, g, [], margin, via_target=True, maxexp=5_000_000)
                if res:
                    path, _ = res
                    items = self.emit(net, cls, path)
                    if not any(it.kind == "circle" for it in items):
                        # ended on B.Cu without a via means start was on B: nothing to do
                        pass
                    self.commit(net, items)
                    ok = True
                    break
            if not ok:     # no room for a via: run a track to the nearest other GND copper instead
                others = [h for h in groups if h is not g] + [self.ritems.get(net, [])]
                for margin in (3.0, 8.0):
                    res, err = self.connect(net, cls, g, [o for o in others if o], margin)
                    if res:
                        self.commit(net, self.emit(net, cls, res[0]))
                        ok = True
                        break
            if not ok:
                fails.append(g[0].ref)
        return fails

    def load_existing(self):
        """import tracks/vias already on the board (for --resume)"""
        n = 0
        for t in self.b.GetTracks():
            net = t.GetNetCode()
            if t.Type() == pcbnew.PCB_VIA_T:
                t = t.Cast()
                p = t.GetPosition()
                it = Item(); it.kind = "circle"; it.net = net; it.layers = [0, 1]; it.adj = 0
                r = t.GetWidth() / 2e6
                it.geo = (p.x / 1e6, p.y / 1e6, r); it.d = t.GetDrillValue() / 1e6
                it.bbox = (it.geo[0] - r, it.geo[1] - r, it.geo[0] + r, it.geo[1] + r)
            else:
                a, b = t.GetStart(), t.GetEnd()
                hw = t.GetWidth() / 2e6
                ax, ay, bx, by = a.x / 1e6, a.y / 1e6, b.x / 1e6, b.y / 1e6
                it = Item(); it.kind = "seg"; it.net = net; it.layers = [0 if t.GetLayer() == pcbnew.F_Cu else 1]
                it.adj = 0; it.geo = (ax, ay, bx, by, hw); it.d = None
                it.bbox = (min(ax, bx) - hw, min(ay, by) - hw, max(ax, bx) + hw, max(ay, by) + hw)
            self.ritems.setdefault(net, []).append(it)
            n += 1
        self.rebuild_routed()
        return n

    def stitch(self, pitch=6.0):
        net = self.netcode["GND"]
        cls = nclass("GND")
        rv = cls["vd"] / 2
        placed = 0
        for y in np.arange(4.0, BH - 3.9, pitch):
            for x in np.arange(4.0, BW - 3.9, pitch):
                best = None
                for dy in np.arange(-1.5, 1.51, 0.25):
                    for dx in np.arange(-1.5, 1.51, 0.25):
                        i, j = int(round((x + dx) / G)), int(round((y + dy) / G))
                        if not (0 <= i < NX and 0 <= j < NY):
                            continue
                        if self.keepd[:, j, i].min() < rv + 0.3 or self.edge[j, i] < rv + EDGE + 0.2:
                            continue
                        f = min(min(self.fixed.foreign(L, net, (j, j + 1, i, i + 1))[0, 0],
                                    self.routed.foreign(L, net, (j, j + 1, i, i + 1))[0, 0]) for L in (0, 1))
                        need = rv + 0.6           # leave room for the pour to wrap the via
                        if f >= need and (best is None or f > best[0]):
                            best = (f, i, j)
                if best:
                    _, i, j = best
                    near = any(it.kind == "circle" and math.hypot(it.geo[0] - (OX + i * G), it.geo[1] - (OY + j * G)) < 2.0
                               for it in self.ritems.get(net, []))
                    if not near:
                        self.commit(net, [self.make_via(net, cls, i, j)])
                        placed += 1
        return placed

    # -------------------------------------------------------------- write out
    def write(self, b):
        """add all routed items to board b (a fresh copy of the placed, unrouted board)"""
        nets = {net: b.FindNet(self.netnames[net]) for net in self.ritems}
        nt = nv = 0
        for net, its in self.ritems.items():
            for it in its:
                if it.kind == "seg":
                    ax, ay, bx, by, hw = it.geo
                    if math.hypot(bx - ax, by - ay) < 1e-6:
                        continue
                    t = pcbnew.PCB_TRACK(b)
                    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(bx), pcbnew.FromMM(by)))
                    t.SetWidth(pcbnew.FromMM(2 * hw))
                    t.SetLayer(LAYERS[it.layers[0]])
                    t.SetNet(nets[net])
                    b.Add(t); nt += 1
                else:
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(it.geo[0]), pcbnew.FromMM(it.geo[1])))
                    v.SetWidth(pcbnew.FromMM(2 * it.geo[2]))
                    v.SetDrill(pcbnew.FromMM(it.d))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    v.SetNet(nets[net])
                    b.Add(v); nv += 1
        return nt, nv


def setup_zones(board):
    """GND pours on both copper layers, thermal reliefs on THT pads, solid on SMD."""
    gnd = board.FindNet("GND")
    zones = list(board.Zones())
    for z in zones:
        board.Remove(z)
    for L in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(L)
        z.SetNet(gnd)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in [(0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)]:
            ol.Append(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
        z.SetLocalClearance(pcbnew.FromMM(0.3))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetThermalReliefGap(pcbnew.FromMM(0.4))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.5))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetAssignedPriority(0)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def gnd_components(board):
    """GND pour pieces joined through vias and pads; returns list of components, each a list of
    (name, x_mm, y_mm, is_via), largest first"""
    gnd = board.FindNet("GND").GetNetCode()
    polys = []
    for z in board.Zones():
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(L) and z.GetNetCode() == gnd:
                fpl = z.GetFilledPolysList(L)
                for i in range(fpl.OutlineCount()):
                    polys.append((L, fpl, i))
    par = list(range(len(polys)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    items = []
    for t in board.GetTracks():
        if t.GetNetCode() == gnd and t.Type() == pcbnew.PCB_VIA_T:
            items.append(("via", t.GetPosition(), (pcbnew.F_Cu, pcbnew.B_Cu), True))
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetNetCode() == gnd:
                lays = tuple(L for L in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(L))
                items.append((f"{fp.GetReference()}.{p.GetNumber()}", p.GetPosition(), lays, False))
    hits = []
    for name, pos, lays, isv in items:
        h = [k for k, (L, fpl, i) in enumerate(polys) if L in lays and fpl.Contains(pcbnew.VECTOR2I(pos), i)]
        for k in h[1:]:
            par[find(k)] = find(h[0])
        hits.append(h)
    comps = {}
    for (name, pos, lays, isv), h in zip(items, hits):
        if h:
            comps.setdefault(find(h[0]), []).append((name, pos.x / 1e6, pos.y / 1e6, isv))
    return sorted(comps.values(), key=len, reverse=True)


def island_fix(r, comps):
    """route each small GND piece to a via of the main piece"""
    net = r.netcode["GND"]
    cls = nclass("GND")
    main = []
    for name, x, y, isv in comps[0]:
        if isv:
            it = Item(); it.kind = "circle"; it.net = net; it.layers = [0, 1]; it.adj = 0
            it.geo = (x, y, 0.3); it.d = 0.3; it.bbox = (x - 0.3, y - 0.3, x + 0.3, y + 0.3)
            main.append(it)
    fixed = 0
    for comp in comps[1:]:
        pads = [p for p in r.netpads.get(net, []) if p.ref in {c[0] for c in comp}]
        if not pads:
            continue
        cx = sum(c[1] for c in comp) / len(comp); cy = sum(c[2] for c in comp) / len(comp)
        near = sorted(main, key=lambda it: math.hypot(it.geo[0] - cx, it.geo[1] - cy))[:40]
        done = False
        for soft in (False, True):
            for margin in (3.0, 8.0):
                res, err = r.connect(net, cls, pads, [[it] for it in near], margin, soft=soft)
                if res:
                    items = r.emit(net, cls, res[0])
                    conf = r.conflicting(net, cls, items) if soft else set()
                    for c in conf:
                        r.rip(c)
                    r.rebuild_routed()
                    r.commit(net, items)
                    if conf:
                        print("island fix ripped", sorted(r.netnames[c] for c in conf))
                        bad = route_queue(r, [r.netnames[c] for c in conf], time.time())
                        if bad:
                            print("re-route failed after island fix:", bad)
                    fixed += 1
                    done = True
                    break
            if done:
                break
        if not done:
            print("island not fixed:", [c[0] for c in comp if not c[3]])
    return fixed


def ep_vias(r):
    """0.3 mm GND vias in the exposed pads: U2 2x3 (layout-plan.md asks for >= 6), U1 3x3, U9 1x2"""
    net = r.netcode["GND"]
    n = 0
    for ref, nx, ny, pitch in (("U2.9", 2, 3, 1.0), ("U1.41", 3, 3, 1.2), ("U9.9", 1, 2, 1.0)):
        ep = [p for p in r.pads if p.ref == ref]
        if not ep:
            continue
        x0, y0, x1, y1 = ep[0].bbox
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if (x1 - x0) > (y1 - y0):
            nx, ny = ny, nx
        if ref == "U9.9" and max(x1 - x0, y1 - y0) < 2.2:
            continue
        items = []
        for a in range(nx):
            for b in range(ny):
                x = cx + (a - (nx - 1) / 2) * pitch; y = cy + (b - (ny - 1) / 2) * pitch
                it = Item(); it.kind = "circle"; it.net = net; it.layers = [0, 1]; it.adj = 0
                it.geo = (x, y, 0.3); it.d = 0.3
                it.bbox = (x - 0.3, y - 0.3, x + 0.3, y + 0.3)
                items.append(it)
        r.commit(net, items)
        r.ep_done.add(ref)
        n += len(items)
    return n


def route_queue(r, queue, t0):
    """route nets in order; on failure, route over other nets' tracks, rip those up and requeue them"""
    tries = {}
    failed = []
    while queue:
        name = queue.pop(0)
        net = r.netcode[name]
        r.rip(net); r.rebuild_routed() if tries.get(name) else None
        ok, _ = r.route_net(name)
        if not ok:
            tries[name] = tries.get(name, 0) + 1
            r.rip(net); r.rebuild_routed()
            if tries[name] > 8:
                failed.append(name)
                print("FAILED", name)
                continue
            ok, conf = r.route_net(name, soft=True)
            if not ok:
                r.rip(net); r.rebuild_routed()
                failed.append(name)
                print("FAILED (soft)", name)
                continue
            print(f"{name}: ripped up {sorted(r.netnames[c] for c in conf)}")
            for c in conf:
                r.rip(c)
                queue.insert(0, r.netnames[c]) if r.netnames[c] not in queue else None
            r.rebuild_routed()
            # put the soft route back as hard: re-route this net cleanly now that blockers are gone
            r.rip(net); r.rebuild_routed()
            ok, _ = r.route_net(name)
            if not ok:
                queue.append(name)
                continue
        print(f"routed {name:14s} {time.time() - t0:6.1f}s")
    return failed


def main():
    t0 = time.time()
    load_astar()
    resume = "--resume" in sys.argv
    board = pcbnew.LoadBoard(SRC)
    if not resume:
        for t in list(board.GetTracks()):
            board.Remove(t)
    r = Router(board)
    print(f"fields built {time.time() - t0:.1f}s, pads {len(r.pads)}")
    if resume:
        print("existing items", r.load_existing())
        for ref in ("U2.9", "U1.41", "U9.9"):
            r.ep_done.add(ref)
        fails = r.gnd_fanout()
        print("gnd fanout fails:", fails)
        for it in range(4):
            out = pcbnew.LoadBoard(PLACED)
            nt, nv = r.write(out)
            setup_zones(out)
            comps = gnd_components(out)
            print(f"GND pieces: {len(comps)}")
            if len(comps) <= 1 or not island_fix(r, comps):
                break
        pcbnew.SaveBoard(DST, out)
        print(f"tracks {nt} vias {nv}")
        return
    print("EP vias", ep_vias(r))
    fails = r.gnd_fanout()            # GND fan-out first, so signals route around it
    print(f"gnd fanout fails: {fails} {time.time() - t0:.0f}s")
    names = [n for n in r.netcode if n != "GND"]

    def span(n):
        ps = r.netpads.get(r.netcode[n], [])
        if not ps:
            return 0
        xs = [p.bbox[0] for p in ps] + [p.bbox[2] for p in ps]
        ys = [p.bbox[1] for p in ps] + [p.bbox[3] for p in ps]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))
    order = [n for n in POWER if n in names] + [n for n in RAIL if n in names] + \
            sorted([n for n in names if n not in POWER and n not in RAIL], key=span)
    failed = route_queue(r, list(order), t0)
    fails = r.gnd_fanout()
    print("gnd fanout fails (second pass):", fails)
    nst = r.stitch()
    print("stitching vias:", nst)
    for it in range(4):              # join GND pour pieces that tracks cut off
        out = pcbnew.LoadBoard(PLACED)
        nt, nv = r.write(out)
        setup_zones(out)
        comps = gnd_components(out)
        print(f"GND pieces: {len(comps)}")
        if len(comps) <= 1 or not island_fix(r, comps):
            break
    pcbnew.SaveBoard(DST, out)
    print(f"tracks {nt} vias {nv} failed {failed} total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
