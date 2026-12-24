// letballout "LOOP" format: one ball in a circle multiplies on x2/x3 parts until the circle is too full, the ring breaks,
// the balls spill out, then everything rebuilds (endless loop). Physics only; render.py draws and mixes the sound.
// build: gcc -O3 -march=native -ffast-math -o sim sim.c -lm      run: ./sim level.txt outdir
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include <stdint.h>

#define MAXB 8000
#define MAXO 32
typedef struct { float x, y, vx, vy, cd; int c; } Ball;
typedef struct { int type, mult, arms; float cx, cy, len, thick, omega, phase; } Obs;   // 0 blades, 1 peg, 2 wall zone, 3 splitter nozzle, 4 arc wall, 5 rules

static Ball B[MAXB]; static int NB = 0;
static Obs O[MAXO]; static int NO = 0;
static int W, H, SUB, NMAX, BURST = 0;
static float CX, CY, R, BR, G, EW, EB, EO, FRIC, FPS, TMAX, LAMP, N0, COOL, TF, TB = 1e9f, TFULL = -1;
static uint64_t rs = 88172645463325252ULL;
// type 5 "rules" (one per level, optional): weightless swarm that keeps its speed, every ball that touches the ring divides in two
// cx = speed px/s, cy = how fast speed returns (1/s), len = angle between the two halves, thick = speed left when full,
// phase = gravity after the burst, omega = seconds the full ring holds before it bursts, mult = halves (2), arms = 1 colour by birth
static int RULES = 0, WSPLIT = 0, HUEMODE = 0; static float V0 = 0, VRATE = 0, SPREADA = 0.5f, VEND = 1, GPOST = 0, HOLD = 0.9f;
static float SWIRL = 0, SWEXP = 1.5f;
// type 8 launch zone on the ring: phase = centre angle, len = width (rad), mult = balls that come out, cx/cy = launch speed min/max,
// omega = fan spread (rad), thick = launch direction (rad). The balls that come out are the next generation (colour = parent + 1).
// type 9 timing: cx = seconds the full ring holds before it bursts
static int GENCOL = 0;   // type 6: cx = swirl push px/s^2 when full, cy = how late it starts (fill^cy)
static double rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (rs >> 11) * (1.0 / 9007199254740992.0); }
static FILE *EV; static int nev_hit = 0;

static float target(float t) {                    // how many balls may exist at time t (smooth exponential growth)
    float u = t / TF; if (u > 1) u = 1;
    return N0 * expf(logf(NMAX / N0) * powf(u, LAMP));
}
static int wave(int n) { return (int)floorf(log2f((float)n + 1.0f)); }   // colour = doubling generation
static int colof(int n) {                                                   // rules mode: colour 0..255 by birth order (log + linear mix)
    if (!HUEMODE) return wave(n);
    float u = 0.5f * logf(n + 1.0f) / logf(NMAX + 1.0f) + 0.5f * (float)n / NMAX; if (u > 1) u = 1; return (int)(u * 255.0f);
}
static void wall_split(Ball *b, float nx, float ny, float t) {              // a ball divides where it touches the ring
    if (NB >= MAXB || NB >= NMAX) return;
    Ball *c = &B[NB++]; float a = SPREADA * 0.5f, ca = cosf(a), sa = sinf(a), vx = b->vx, vy = b->vy, tx = -ny, ty = nx;
    b->vx = vx * ca - vy * sa; b->vy = vx * sa + vy * ca; c->vx = vx * ca + vy * sa; c->vy = -vx * sa + vy * ca;
    float s = (b->vx * tx + b->vy * ty) >= (c->vx * tx + c->vy * ty) ? 1.f : -1.f, ox = b->x, oy = b->y;
    b->x = ox + tx * BR * 0.75f * s; b->y = oy + ty * BR * 0.75f * s; c->x = ox - tx * BR * 0.75f * s; c->y = oy - ty * BR * 0.75f * s;
    b->cd = COOL; c->cd = COOL; c->c = colof(NB - 1);
    fprintf(EV, "%.4f 0 %.1f %.1f %d %d -2\n", t, ox, oy, NB, wave(NB));
}

static void spawn(Ball *b, int k, float nx, float ny, float t, int src) {
    for (int i = 1; i < k && NB < MAXB && NB < NMAX; i++) {
        Ball *c = &B[NB++]; float side = (i % 2) ? 1.f : -1.f, off = BR * 2.05f * ((i + 1) / 2);
        c->x = b->x - ny * off * side; c->y = b->y + nx * off * side;           // next to the parent, along the surface
        float a = 0.45f * side * ((i + 1) / 2) + 0.25f * (float)(rnd() - 0.5), ca = cosf(a), sa = sinf(a);
        c->vx = b->vx * ca - b->vy * sa; c->vy = b->vx * sa + b->vy * ca; c->cd = COOL; c->c = colof(NB - 1);
    }
    b->cd = COOL;
    fprintf(EV, "%.4f 0 %.1f %.1f %d %d %d\n", t, b->x, b->y, k, wave(NB), src);
}

static int resolve(Ball *b, float qx, float qy, float rad, float px, float py, float om, float *vn_out, float *nx_o, float *ny_o, float fx, float fy) {
    float dx = b->x - qx, dy = b->y - qy, d2 = dx * dx + dy * dy, rr = BR + rad;
    if (d2 >= rr * rr) return 0;
    float d = sqrtf(d2), nx, ny;
    if (d > 1e-5f) { nx = dx / d; ny = dy / d; } else { nx = fx; ny = fy; d = 0; }
    b->x += nx * (rr - d); b->y += ny * (rr - d);
    float vsx = -om * (qy - py), vsy = om * (qx - px), rvx = b->vx - vsx, rvy = b->vy - vsy, vn = rvx * nx + rvy * ny;
    if (vn < 0) {
        rvx -= (1 + EO) * vn * nx; rvy -= (1 + EO) * vn * ny;
        float tx = -ny, ty = nx, vt = rvx * tx + rvy * ty; rvx -= FRIC * vt * tx; rvy -= FRIC * vt * ty;
        b->vx = rvx + vsx; b->vy = rvy + vsy;
    }
    *vn_out = vn; *nx_o = nx; *ny_o = ny; return 1;
}

static void fountain(Ball *b, int k, float x, float y, float dir, float spread, float v0, float v1, float t, int src) {
    int g = b->c + 1; float px = -sinf(dir), py = cosf(dir);
    for (int i = 0; i < k && (i == 0 || (NB < MAXB && NB < NMAX)); i++) {
        Ball *c = i == 0 ? b : &B[NB++]; float u = (k == 1) ? 0 : (2.0f * i / (k - 1) - 1);
        float a = dir + spread * u + 0.08f * (float)(rnd() - 0.5), sp = v0 + (v1 - v0) * (float)rnd(), off = u * (k - 1) * BR * 1.08f;
        c->x = x + px * off; c->y = y + py * off; c->vx = cosf(a) * sp; c->vy = sinf(a) * sp; c->cd = COOL; c->c = g;
    }
    fprintf(EV, "%.4f 0 %.1f %.1f %d %d %d\n", t, x, y, k, g, src);
}

static void burst_split(Ball *b, int k, float ox, float oy, float ux, float uy, float t, int src) {   // a ball touches a nozzle: k balls fan out of it
    float base = atan2f(uy, ux), spread = 0.55f + 0.12f * k;
    b->x = ox; b->y = oy;
    for (int i = 0; i < k && (i == 0 || (NB < MAXB && NB < NMAX)); i++) {
        Ball *c = i == 0 ? b : &B[NB++];
        float a = base + spread * ((k == 1) ? 0 : (2.0f * i / (k - 1) - 1)) + 0.12f * (float)(rnd() - 0.5), sp = 230 + 140 * (float)rnd();
        c->x = ox + cosf(a) * BR * 1.2f * (i > 0); c->y = oy + sinf(a) * BR * 1.2f * (i > 0);
        c->vx = cosf(a) * sp; c->vy = sinf(a) * sp; c->cd = COOL; if (i > 0) c->c = colof(NB - 1);
    }
    if (!HUEMODE) b->c = wave(NB);
    fprintf(EV, "%.4f 0 %.1f %.1f %d %d %d\n", t, ox, oy, k, wave(NB), src);
}

static int hit_capsule(Ball *b, float ax, float ay, float bx, float by, float rad, float px, float py, float om, float *vn_out, float *nx_o, float *ny_o) {
    float abx = bx - ax, aby = by - ay, l2 = abx * abx + aby * aby + 1e-9f;
    float tt = ((b->x - ax) * abx + (b->y - ay) * aby) / l2; if (tt < 0) tt = 0; if (tt > 1) tt = 1;
    float qx = ax + abx * tt, qy = ay + aby * tt, dx = b->x - qx, dy = b->y - qy, d2 = dx * dx + dy * dy, rr = BR + rad;
    if (d2 >= rr * rr) return 0;
    float d = sqrtf(d2), nx, ny;
    if (d > 1e-5f) { nx = dx / d; ny = dy / d; } else { nx = -aby / sqrtf(l2); ny = abx / sqrtf(l2); d = 0; }
    b->x += nx * (rr - d); b->y += ny * (rr - d);
    float vsx = -om * (qy - py), vsy = om * (qx - px);                      // surface speed of the rotating part
    float rvx = b->vx - vsx, rvy = b->vy - vsy, vn = rvx * nx + rvy * ny;
    if (vn < 0) {
        rvx -= (1 + EO) * vn * nx; rvy -= (1 + EO) * vn * ny;
        float tx = -ny, ty = nx, vt = rvx * tx + rvy * ty; rvx -= FRIC * vt * tx; rvy -= FRIC * vt * ty;
        b->vx = rvx + vsx; b->vy = rvy + vsy;
    }
    *vn_out = vn; *nx_o = nx; *ny_o = ny; return 1;
}

// spatial grid for ball-ball contacts
static int GW, GH, *head, nxt[MAXB]; static float CS;
static void grid(void) {
    for (int i = 0; i < GW * GH; i++) head[i] = -1;
    for (int i = 0; i < NB; i++) {
        int gx = (int)(B[i].x / CS) + 2, gy = (int)(B[i].y / CS) + 2;
        if (gx < 0) gx = 0; if (gy < 0) gy = 0; if (gx >= GW) gx = GW - 1; if (gy >= GH) gy = GH - 1;
        int k = gy * GW + gx; nxt[i] = head[k]; head[k] = i;
    }
}
static void balls(void) {
    float d0 = 2 * BR, d02 = d0 * d0;
    for (int i = 0; i < NB; i++) {
        int gx = (int)(B[i].x / CS) + 2, gy = (int)(B[i].y / CS) + 2;
        for (int oy = -1; oy <= 1; oy++) for (int ox = -1; ox <= 1; ox++) {
            int x = gx + ox, y = gy + oy; if (x < 0 || y < 0 || x >= GW || y >= GH) continue;
            for (int j = head[y * GW + x]; j >= 0; j = nxt[j]) {
                if (j <= i) continue;
                float dx = B[j].x - B[i].x, dy = B[j].y - B[i].y, d2 = dx * dx + dy * dy;
                if (d2 >= d02 || d2 < 1e-8f) continue;
                float d = sqrtf(d2), nx = dx / d, ny = dy / d, p = (d0 - d) * 0.5f;
                B[i].x -= nx * p; B[i].y -= ny * p; B[j].x += nx * p; B[j].y += ny * p;
                float vn = (B[j].vx - B[i].vx) * nx + (B[j].vy - B[i].vy) * ny;
                if (vn < 0) { float im = -(1 + EB) * vn * 0.5f; B[i].vx -= nx * im; B[i].vy -= ny * im; B[j].vx += nx * im; B[j].vy += ny * im; }
            }
        }
    }
}

static void step(float t, float dt) {
    for (int i = 0; i < NB; i++) {                                         // integrate
        Ball *b = &B[i]; b->vy += (RULES && BURST ? GPOST : G) * dt; if (!RULES) { b->vx *= 0.9996f; b->vy *= 0.9996f; }
        b->x += b->vx * dt; b->y += b->vy * dt; b->cd -= dt;
    }
    if (RULES && !BURST) {                                                  // the swarm keeps buzzing, a little slower the fuller it gets
        float fill = (float)NB / NMAX; if (fill > 1) fill = 1;
        float vt = V0 * (1 - (1 - VEND) * fill * fill), k = VRATE * dt; if (k > 1) k = 1;
        for (int i = 0; i < NB; i++) {
            Ball *b = &B[i]; float sp = sqrtf(b->vx * b->vx + b->vy * b->vy);
            if (sp < 1e-3f) { float a = 6.2831853f * (float)rnd(); b->vx = cosf(a) * vt * 0.2f; b->vy = sinf(a) * vt * 0.2f; continue; }
            if (SWIRL > 0) { float dx = b->x - CX, dy = b->y - CY, d = sqrtf(dx * dx + dy * dy) + 1e-3f, sw = SWIRL * powf(fill, SWEXP) * dt;
                b->vx -= dy / d * sw; b->vy += dx / d * sw; sp = sqrtf(b->vx * b->vx + b->vy * b->vy) + 1e-6f; }   // the swarm starts to spin
            float f = 1 + (vt / sp - 1) * k; b->vx *= f; b->vy *= f;
        }
    }
    grid(); balls(); balls();
    int can = !BURST && TFULL < 0 && NB < target(t);
    for (int i = 0; i < NB; i++) {
        Ball *b = &B[i]; float vn, nx, ny;
        for (int o = 0; o < NO && (!BURST || t < TB + 0.35f); o++) {          // parts inside the circle (let go soon after the burst)
            Obs *q = &O[o]; float ang = q->phase + q->omega * t;
            if (q->type == 0) {
                for (int a = 0; a < q->arms; a++) {
                    float aa = ang + a * 6.2831853f / q->arms, ex = q->cx + cosf(aa) * q->len, ey = q->cy + sinf(aa) * q->len;
                    float sx = q->arms == 2 && a == 1 ? q->cx : q->cx, sy = q->cy;
                    if (hit_capsule(b, sx, sy, ex, ey, q->thick, q->cx, q->cy, q->omega, &vn, &nx, &ny)) {
                        if (q->mult > 1 && can && b->cd <= 0 && NB < target(t)) spawn(b, q->mult, nx, ny, t, o);
                        else if (vn < -250 && nev_hit < 4000) { fprintf(EV, "%.4f 2 %.1f %.1f %.0f 0 %d\n", t, b->x, b->y, -vn, o); nev_hit++; }
                    }
                }
            } else if (q->type == 3) {                                        // splitter nozzle on the rim
                float ux = cosf(ang), uy = sinf(ang), ax = CX + ux * (R + 4), ay = CY + uy * (R + 4), bx = CX + ux * (R - q->len), by = CY + uy * (R - q->len);
                if (hit_capsule(b, ax, ay, bx, by, q->thick, CX, CY, q->omega, &vn, &nx, &ny)) {
                    if (q->mult > 1 && can && b->cd <= 0 && NB < target(t))
                        burst_split(b, q->mult, bx - ux * (q->thick + BR * 1.3f), by - uy * (q->thick + BR * 1.3f), -ux, -uy, t, o);
                    else if (vn < -250 && nev_hit < 4000) { fprintf(EV, "%.4f 2 %.1f %.1f %.0f 0 %d\n", t, b->x, b->y, -vn, o); nev_hit++; }
                }
            } else if (q->type == 4) {                                        // arc wall (hook / inner track), cx = span
                float a = atan2f(b->y - CY, b->x - CX) - ang, span = q->cx; a = fmodf(a, 6.2831853f); if (a < 0) a += 6.2831853f;
                float qa = a <= span ? a : (a - span < 6.2831853f - a ? span : 0); qa += ang;
                float qx = CX + cosf(qa) * q->len, qy = CY + sinf(qa) * q->len;
                if (resolve(b, qx, qy, q->thick, CX, CY, q->omega, &vn, &nx, &ny, cosf(qa), sinf(qa)) && vn < -250 && nev_hit < 4000) {
                    fprintf(EV, "%.4f 2 %.1f %.1f %.0f 0 %d\n", t, b->x, b->y, -vn, o); nev_hit++; }
            } else if (q->type == 1) {
                float px = q->cx, py = q->cy;
                if (q->omega != 0) { float dx = q->cx - CX, dy = q->cy - CY, c = cosf(q->omega * t), s = sinf(q->omega * t); px = CX + dx * c - dy * s; py = CY + dx * s + dy * c; }
                if (hit_capsule(b, px, py, px, py, q->len, CX, CY, q->omega, &vn, &nx, &ny)) {
                    if (q->mult > 1 && can && b->cd <= 0 && NB < target(t)) spawn(b, q->mult, nx, ny, t, o);
                    else if (vn < -250 && nev_hit < 4000) { fprintf(EV, "%.4f 2 %.1f %.1f %.0f 0 %d\n", t, b->x, b->y, -vn, o); nev_hit++; }
                }
            }
        }
        if (!BURST) {                                                      // the circle
            float dx = b->x - CX, dy = b->y - CY, d = sqrtf(dx * dx + dy * dy);
            if (GENCOL && d > R - BR - 1.5f && can && b->cd <= 0 && NB < target(t)) {   // launch zone: the ball shoots out as k new ones
                int fired = 0; float aa = atan2f(dy, dx);
                for (int o = 0; o < NO && !fired; o++) if (O[o].type == 8 && O[o].mult > 1) {
                    float a = remainderf(aa - O[o].phase, 6.2831853f);
                    if (fabsf(a) < O[o].len * 0.5f) {
                        float nx3 = dx / d, ny3 = dy / d;
                        fountain(b, O[o].mult, CX + nx3 * (R - BR - 4), CY + ny3 * (R - BR - 4), O[o].thick, O[o].omega, O[o].cx, O[o].cy, t, o); fired = 1;
                    }
                }
                if (fired) continue;
            }
            if (d > R - BR) {
                float nx2 = dx / d, ny2 = dy / d; b->x = CX + nx2 * (R - BR); b->y = CY + ny2 * (R - BR);
                float v = b->vx * nx2 + b->vy * ny2;
                if (v > 0) {
                    b->vx -= (1 + EW) * v * nx2; b->vy -= (1 + EW) * v * ny2;
                    int z = 0;
                    for (int o = 0; o < NO; o++) if (O[o].type == 2) {           // x2/x3 zones on the ring
                        float a = atan2f(ny2, nx2) - (O[o].phase + O[o].omega * t); a = fmodf(a, 6.2831853f); if (a < 0) a += 6.2831853f;
                        if (a < O[o].len && O[o].mult > 1 && can && b->cd <= 0 && NB < target(t)) { spawn(b, O[o].mult, -nx2, -ny2, t, o); z = 1; break; }
                    }
                    if (!z && WSPLIT > 1 && can && b->cd <= 0 && NB < target(t)) { wall_split(b, -nx2, -ny2, t); z = 1; }
                    if (!z && v > 250 && nev_hit < 4000) { fprintf(EV, "%.4f 1 %.1f %.1f %.0f 0 -1\n", t, b->x, b->y, v); nev_hit++; }
                }
            }
        }
    }
    if (TFULL < 0 && (NB >= NMAX || (GENCOL && t >= TF + 7.0f))) { TFULL = t; TB = t + HOLD;   // safety: never longer than TF + 7 s
        fprintf(EV, "%.4f 5 0 0 0 0 -1\n", t); }
    if (!BURST && t >= TB) {                                              // the ring breaks: pressure pushes everything out
        BURST = 1; fprintf(EV, "%.4f 6 0 0 0 0 -1\n", t);
        for (int i = 0; i < NB; i++) {
            float dx = B[i].x - CX, dy = B[i].y - CY, d = sqrtf(dx * dx + dy * dy) + 1e-3f, k = (260 + 520 * d / R) * (0.8f + 0.4f * (float)rnd()) * (RULES ? 0.72f : 1.0f);
            B[i].vx += dx / d * k; B[i].vy += dy / d * k - 120;
        }
    }
    if (BURST) for (int i = 0; i < NB; i++)                                // gone once off screen
        if (B[i].y > H + 80 || B[i].x < -80 || B[i].x > W + 80 || B[i].y < -900) { B[i] = B[--NB]; i--; }
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "sim level.txt outdir\n"); return 1; }
    FILE *f = fopen(argv[1], "r"); if (!f) return 1;
    float sx, sy, svx, svy; unsigned long long seed;
    if (fscanf(f, "%d %d %f %f %f %f %f %f %f %f %f %f %d %f %d %f %f %f %f %llu %f %f %f %f %d",
               &W, &H, &CX, &CY, &R, &BR, &G, &EW, &EB, &EO, &FRIC, &FPS, &SUB, &TMAX, &NMAX, &TF, &LAMP, &N0, &COOL, &seed, &sx, &sy, &svx, &svy, &NO) != 25) { fprintf(stderr, "bad header\n"); return 1; }
    for (int i = 0; i < NO; i++)
        if (fscanf(f, "%d %f %f %f %f %f %f %d %d", &O[i].type, &O[i].cx, &O[i].cy, &O[i].len, &O[i].thick, &O[i].omega, &O[i].phase, &O[i].mult, &O[i].arms) != 9) { fprintf(stderr, "bad obstacle %d\n", i); return 1; }
    fclose(f); rs ^= seed * 0x9E3779B97F4A7C15ULL; if (!rs) rs = 1;
    for (int i = 0; i < NO; i++) if (O[i].type == 5) {
        RULES = 1; V0 = O[i].cx; VRATE = O[i].cy; SPREADA = O[i].len; VEND = O[i].thick; GPOST = O[i].phase; HOLD = O[i].omega;
        WSPLIT = O[i].mult; HUEMODE = O[i].arms == 1;
    }
    for (int i = 0; i < NO; i++) if (O[i].type == 6) { SWIRL = O[i].cx; SWEXP = O[i].cy; }
    for (int i = 0; i < NO; i++) { if (O[i].type == 8) GENCOL = 1; if (O[i].type == 9) HOLD = O[i].cx; }
    CS = 2 * BR; GW = (int)(W / CS) + 6; GH = (int)((H + 1000) / CS) + 6; head = malloc(sizeof(int) * GW * GH);
    char p[512]; snprintf(p, sizeof p, "%s/events.txt", argv[2]); EV = fopen(p, "w");
    snprintf(p, sizeof p, "%s/frames.bin", argv[2]); FILE *fo = fopen(p, "wb");
    B[0] = (Ball){sx, sy, svx, svy, RULES ? 0.0f : 0.6f, 0}; NB = 1;
    float dt = 1.0f / (FPS * SUB), t = 0; int fr = 0, empty = 0;
    while (t < TMAX) {
        int32_t n = NB; fwrite(&n, 4, 1, fo);
        for (int i = 0; i < NB; i++) { float xy[2] = {B[i].x, B[i].y}; fwrite(xy, 4, 2, fo); }
        for (int i = 0; i < NB; i++) { uint8_t c = (uint8_t)(B[i].c & 255); fwrite(&c, 1, 1, fo); }
        fr++;
        for (int s = 0; s < SUB; s++) { step(t, dt); t += dt; }
        if (BURST && NB == 0 && ++empty > 1) break;                       // everything left the screen
    }
    fclose(fo); fclose(EV);
    snprintf(p, sizeof p, "%s/meta.txt", argv[2]); FILE *fm = fopen(p, "w");
    fprintf(fm, "%d %.4f %.4f %.4f\n", fr, TFULL, TB, t); fclose(fm);
    printf("frames %d  full %.2f  burst %.2f  empty %.2f\n", fr, TFULL, TB, t);
    return 0;
}
