/* Two-layer grid A* for route_pcb.py.  Build: gcc -O2 -shared -fPIC astar.c -o astar.so
 * State = (layer, arrival direction 0..7 or 8 = none, cell).  45/90 degree turns only.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef struct { float f; int32_t s; } HN;
static HN *heap; static long hn, hcap;
static void hpush(float f, int32_t s) {
    if (hn >= hcap) { hcap = hcap ? hcap * 2 : 1 << 20; heap = realloc(heap, hcap * sizeof(HN)); }
    long i = hn++;
    while (i > 0) { long p = (i - 1) / 2; if (heap[p].f <= f) break; heap[i] = heap[p]; i = p; }
    heap[i].f = f; heap[i].s = s;
}
static HN hpop(void) {
    HN top = heap[0], last = heap[--hn];
    long i = 0;
    for (;;) {
        long c = 2 * i + 1; if (c >= hn) break;
        if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++;
        if (heap[c].f >= last.f) break;
        heap[i] = heap[c]; i = c;
    }
    heap[i] = last; return top;
}

static const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1};
static const int DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};

/* usable[2*N], viaok[N], start[2*N], target[2*N], extra[2*N] (cost added on entering a cell)
 * returns number of (layer, cell) pairs written to out (start first), -1 if no path */
int astar(int W, int H, const uint8_t *usable, const uint8_t *viaok, const uint8_t *start,
          const uint8_t *target, const float *extra, float lc0, float lc1, float viacost,
          float t45, float t90, int tx0, int ty0, int tx1, int ty1, int32_t *out, int maxout,
          long maxexp)
{
    long N = (long)W * H, S = 18 * N;
    float *g = malloc(S * sizeof(float));
    int32_t *par = malloc(S * sizeof(int32_t));
    uint8_t *closed = calloc(S, 1);
    if (!g || !par || !closed) { free(g); free(par); free(closed); return -2; }
    for (long i = 0; i < S; i++) g[i] = INFINITY;
    hn = 0;
    float lc[2] = {lc0, lc1};
#define HEUR(c) ({ int _x = (c) % W, _y = (c) / W; \
        int _dx = _x < tx0 ? tx0 - _x : (_x > tx1 ? _x - tx1 : 0); \
        int _dy = _y < ty0 ? ty0 - _y : (_y > ty1 ? _y - ty1 : 0); \
        int _mn = _dx < _dy ? _dx : _dy, _mx = _dx < _dy ? _dy : _dx; \
        (float)(_mx - _mn) + 1.41421356f * _mn; })
    for (int l = 0; l < 2; l++)
        for (long c = 0; c < N; c++)
            if (start[l * N + c] && usable[l * N + c]) {
                long s = (long)(l * 9 + 8) * N + c;
                g[s] = 0; par[s] = -1; hpush(HEUR(c), (int32_t)s);
            }
    long exp = 0; long goal = -1;
    while (hn > 0) {
        HN h = hpop(); long s = h.s;
        if (closed[s]) continue;
        closed[s] = 1;
        long c = s % N; int ld = (int)(s / N); int l = ld / 9, d = ld % 9;
        if (target[l * N + c]) { goal = s; break; }
        if (++exp > maxexp) break;
        float gs = g[s];
        int x = (int)(c % W), y = (int)(c / W);
        for (int nd = 0; nd < 8; nd++) {
            float tp = 0;
            if (d != 8) {
                int df = abs(nd - d); if (df > 4) df = 8 - df;
                if (df > 2) continue;
                tp = df == 1 ? t45 : (df == 2 ? t90 : 0);
            }
            int nx = x + DX[nd], ny = y + DY[nd];
            if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
            long nc = (long)ny * W + nx;
            if (!usable[l * N + nc]) continue;
            if (nd & 1) {   /* no corner cutting */
                if (!usable[l * N + (long)y * W + nx] || !usable[l * N + (long)ny * W + x]) continue;
            }
            long ns = (long)(l * 9 + nd) * N + nc;
            if (closed[ns]) continue;
            float ng = gs + ((nd & 1) ? 1.41421356f : 1.0f) * lc[l] + extra[l * N + nc] + tp;
            if (ng < g[ns]) { g[ns] = ng; par[ns] = (int32_t)s; hpush(ng + HEUR(nc), (int32_t)ns); }
        }
        if (viaok[c]) {
            int nl = 1 - l;
            if (usable[nl * N + c]) {
                long ns = (long)(nl * 9 + 8) * N + c;
                float ng = gs + viacost;
                if (!closed[ns] && ng < g[ns]) { g[ns] = ng; par[ns] = (int32_t)s; hpush(ng + HEUR(c), (int32_t)ns); }
            }
        }
    }
    int n = -1;
    if (goal >= 0) {
        n = 0;
        for (long s = goal; s >= 0; s = par[s]) {
            if (n >= maxout) { n = -3; break; }
            long c = s % N; int l = (int)(s / N) / 9;
            out[2 * n] = l; out[2 * n + 1] = (int32_t)c; n++;
        }
        if (n > 0) for (int i = 0; i < n / 2; i++) {   /* reverse */
            int32_t a = out[2 * i], b = out[2 * i + 1];
            out[2 * i] = out[2 * (n - 1 - i)]; out[2 * i + 1] = out[2 * (n - 1 - i) + 1];
            out[2 * (n - 1 - i)] = a; out[2 * (n - 1 - i) + 1] = b;
        }
    }
    free(g); free(par); free(closed);
    return n;
}
