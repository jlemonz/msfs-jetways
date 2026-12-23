// EDDM Jetways - jetway controller (standalone WASM module) for sim-wings Munich, MSFS 2024.
// Not affiliated with sim-wings. Port of the EHAM Double Jetways controller (ft-eham-jetway2/tools/wasm/jw2.cpp),
// generalised to up to 3 jetways per stand, each with its own geometry measured from its model.
//
// At a multi-jetway stand every jetway is a code-driven copy of sim-wings' own jetway model:
//   - "R" jetways stand on the spot of a sim jetway record (the airport's jetway record spawns our copy,
//     so the sim and GSX still see a normal jetway there),
//   - "S" jetways replace sim-wings' static (non-moving) jetways.
// The module docks them to the aircraft's doors (front-to-back without crossing: L1, L2, upper deck U1;
// a door chosen in the EFB app wins), in steps like a real jetway (swing, turn the head, extend, canopy),
// and retracts them again.
// Triggers: the sim's jetway command (GSX's jetway button), GSX boarding/deboarding, arrival at the stand,
// the EFB app; retract on beacon on, GSX departure, or when the aircraft moves.
//
// Log:      <LocalState>\WASM\MSFS2024\<package>\work\mujw.log
// Commands: <same folder>\cmd.txt  (first line "seq <n>", executed when n goes up; tools\cmd.ps1)
//   dock | undock | park | status | doors | jetways | cfg | cfg <NAME> <v>
//   prefix <P> then <NAME> <v>: set L:<P><NAME> (moving a jetway by hand)

#include <MSFS/MSFS.h>
#include <MSFS/Legacy/gauges.h>
#include <MSFS/MSFS_CommBus.h>
#include <SimConnect.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "stands.h"

static const char *AV = "MUJW_APP_";         // EFB app channel
enum { MAXJW = 3 };

// ---------------------------------------------------------------- settings --
struct Cfg { const char *name; double v; };
static Cfg CFG[] = {
    {"ROT_OFFSET", -90},           // tunnel bearing at rest = heading + ROT_OFFSET (model file: +X = left, as at EHAM)
    {"ROT_SIGN", 1},               // +1: positive turn = counter-clockwise seen from above
    {"CAB_SIGN", 1},               // cab turns the same way as the tunnel
    {"ALONG_OFFSET", 0.4},         // shift the cab along the fuselage (m, + = towards the nose); 0.4 as at EHAM (door centred in the cab)
    {"STANDOFF", 0},               // stop this far from the door contact point (m)
    // A fuselage wider than WIDE_FUSELAGE_W (the A380, 6.9 m; a 777 is 6.2) - tuned live at EDDM A113 with the cabs turned
    // to the doors' headings: front and upper-deck canopy at WIDE_HOOD_SCALE of the aircraft's values, main-deck doors
    // behind the front one with a flat canopy and the cab WIDE_MAIN_STANDOFF further out (it touched the fuselage's bulge)
    {"WIDE_FUSELAGE_W", 6.6},
    {"WIDE_HOOD_SCALE", 0.55},
    {"WIDE_MAIN_STANDOFF", 0.15},
    {"HEIGHT_OFFSET", -0.2},       // extra door-height correction (m); sim-wings' cab sat ~20 cm high with 0 (seen at A204)
    {"TILT_MAX", 12},              // largest tunnel tilt we use (deg; model range 15)
    {"DOOR_TYPE", 0},              // interactive point types used for passenger doors:
    {"DOOR_TYPE2", 2},             //   0 = main exit, 2 = other passenger door (1 = cargo)
    {"LAT_SIGN", 1},               // +1: POSX > 0 is the aircraft's right side
    {"LON_SIGN", 1},               // +1: POSZ > 0 is towards the nose
    {"MAX_DOOR_GAP", 20},          // L2 must be this close behind L1 (m)
    {"UPPER_DECK_H", 6.5},         // door sill higher than this (m) = upper deck
    {"WIDEBODY_HALF_W", 2.2},      // fuselage half width (m) from which a second main-deck door is used
    {"NEAR_M", 45},                // without parking data: at a stand when this close to its first jetway
    {"ARRIVE_DELAY_S", 5},         // dock this long after parked, brake set and engines off
    {"AUTO", 1},                   // automatic docking (GSX boarding / arrival / beacon); the app switch, on by default
    {"WHEEL_STEER_SIGN", -1},      // wheel steering direction (+1 / -1)
    {"WHEEL_ROLL_SIGN", -1},       // wheel rolling direction (+1 / -1)
    {"HOOD_DEF", 20},              // canopy fit when the aircraft gives none (% of each part's motion)
    {"HOOD_TOP_SCALE", 0.5},       // top hood: our value = 50 + sim percent x this
#ifdef MUJW_DEV
    {"DEV_LOG", 1},                // development build: log (and read the command file) even when the app's debug log is off
#else
    {"DEV_LOG", 0},                // release: the log and command file only when "Debug log" is on in the app (as EHAM)
#endif
    {"AI_DELAY_S", 20},            // AI traffic: dock this long after an AI aircraft stopped at one of our stands
    {"AI_RANGE_M", 6000},          // AI traffic: aircraft this close to the user's aircraft (and only near EDDM)
    {"AI_SCAN_S", 10},             // AI traffic: how often to look at the aircraft around the terminals (s)
};
static double cfg(const char *n) { for (auto &c : CFG) if (!strcmp(c.name, n)) return c.v; return 0; }
static bool setCfg(const char *n, double v) { for (auto &c : CFG) if (!strcmp(c.name, n)) { c.v = v; return true; } return false; }

static const double D2R = M_PI / 180.0, FT = 0.3048;
static const double TILT_SPEED = 2.0;   // JW2_TILT / CABLEVEL / LEGLEVEL smoothing (L:var units per s, tools/build_jetways.py)
static const double LEG_MIN = -6.0, LEG_MAX = 14.0;   // JW2_LEG range in model units (tools/build_jetways.py)

// ------------------------------------------------------------------ helpers --
static HANDLE g_sim = 0;
static FILE *g_log = 0;
static bool g_logOn = false, g_quiet = false;   // g_quiet: no log lines (plans made only to answer GSX)
static double g_tick = 0;
static void logf_(const char *fmt, ...) {
    if (!g_logOn || g_quiet) return;
    char buf[700];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (!g_log) g_log = fopen("\\work\\mujw.log", "w");
    if (g_log) { fprintf(g_log, "[%6.0f] %s\n", g_tick, buf); fflush(g_log); }
}
static double calc(const char *code) { FLOAT64 v = 0; execute_calculator_code(code, &v, nullptr, nullptr); return v; }
static double getLP(const char *p, const char *n) { char c[128]; snprintf(c, sizeof c, "(L:%s%s, number)", p, n); return calc(c); }
static void setLP(const char *p, const char *n, double v) {
    char c[128];
    snprintf(c, sizeof c, "%.3f (>L:%s%s, number)", v, p, n);
    execute_calculator_code(c, nullptr, nullptr, nullptr);
}
// AI traffic: while the module works on an AI aircraft's stand, g_ai points at that aircraft's data. The
// docking code then takes the doors and canopy fit from it and leaves the app's L:vars alone (as at EHAM).
enum { AI_PTS = 10 };
struct AiData { double lat, lon, hdg, agl, gs, ground, beacon; double pt[AI_PTS][4]; double fit[AI_PTS][6]; double ph[AI_PTS]; char model[32]; char title[128]; };
// pt: type, x, y, z (feet); fit: the aircraft's own canopy fit per point (bend L/R %, deploy L/R deg, top H/V %)
static const AiData *g_ai = nullptr;
static double getA(const char *n) { return getLP(AV, n); }
static void setA(const char *n, double v) { if (!g_ai) setLP(AV, n, v); }
static double aVar(const char *name, int idx, const char *unit) {
    char c[128];
    if (idx >= 0) snprintf(c, sizeof c, "(A:%s:%d, %s)", name, idx, unit);
    else snprintf(c, sizeof c, "(A:%s, %s)", name, unit);
    return calc(c);
}
static double wrap180(double a) { a = fmod(a + 180.0, 360.0); if (a < 0) a += 360.0; return a - 180.0; }
static double bearing(double e, double n) { double b = atan2(e, n) / D2R; return b < 0 ? b + 360 : b; }
static double clamp(double v, double lo, double hi) { return v < lo ? lo : (v > hi ? hi : v); }

// --------------------------------------------------------------- the jetways --
struct Pose { double rot, tilt, ext2, ext3, cab, leg; };
struct Seq { bool active, out; int phase; Pose goal; double until; bool steered; };   // steered: wheels turned for this phase
struct Jw {
    const JwDef *d;
    double lat, lon, hdg;               // rotunda and heading (from the sim's object list when found)
    bool found, docked, wheelInit;
    Seq seq;
    double hoodAt;                      // tick at which to lower the canopy (-1 = none)
    int door, hoodPoint, frontPoint;    // docked door (1 = front-most), interactive point of that door and of the front door
    bool wide, upper, front;            // that door: on a wide fuselage, on the upper deck, the front main-deck door
    bool right;                         // docked (or docking) to the A380's front right door R1 of a neighbouring stand
    double servicedAt;                  // tick of its last serviceJw (a jetway is moved once per tick)
    double curRot, curE2, curE3, curCab, curTilt, steer, rollDeg;   // our mirror of the model's smoothing
};
static Jw g_jw[NJWS];
static Jw *J = &g_jw[0];
static const char *LV() { return J->d->lv; }
static double getL(const char *n) { return getLP(LV(), n); }
static void setL(const char *n, double v) { setLP(LV(), n, v); }
static double park(const char *name) {   // parked value of J's L:var
    for (int i = 0; i < J->d->nPark; i++) if (!strcmp(J->d->park[i].name, name)) return J->d->park[i].v;
    return 50;
}
// metres east/north of J's rotunda
static void toEN(double lat, double lon, double &e, double &n) {
    n = (lat - J->lat) * 111320.0;
    e = (lon - J->lon) * 111320.0 * cos(J->lat * D2R);
}
static double tunnelAtRest() { return J->hdg + cfg("ROT_OFFSET"); }
static double rotValue(double tunnelBearing) { return 50 + wrap180((tunnelAtRest() - tunnelBearing) * cfg("ROT_SIGN")) / 3.6; }

static void setHood(double bl, double br, double dl, double dr, double th, double tv) {
    setL("HOOD_BEND_L", bl); setL("HOOD_BEND_R", br); setL("HOOD_DEP_L", dl); setL("HOOD_DEP_R", dr);
    setL("HOOD_TOP_H", th); setL("HOOD_TOP_V", tv);
}
static void hoodUp() { setHood(0, 0, 0, 0, park("HOOD_TOP_H"), park("HOOD_TOP_V")); }

static void parkJw() {
    J->docked = false; J->seq.active = false; J->hoodAt = -1; J->door = 0; J->hoodPoint = -1; J->right = false;
    for (int i = 0; i < J->d->nPark; i++) setL(J->d->park[i].name, J->d->park[i].v);
    setL("READY", 1);
    J->curRot = park("ROT"); J->curE2 = park("EXT2"); J->curE3 = park("EXT3"); J->curCab = park("CAB"); J->curTilt = park("TILT");
    J->steer = 50; J->rollDeg = 0; J->wheelInit = true;
}
static void initJw(Jw &j, const JwDef *d) {
    memset(&j, 0, sizeof j);
    j.d = d; j.lat = d->lat; j.lon = d->lon; j.hdg = d->hdg; j.hoodAt = -1; j.hoodPoint = -1; j.servicedAt = -1;
}
// telescope: L:var value (0..100) <-> metres of each section (the animation runs from lo to max)
static double extM2(double v) { const Geom &g = J->d->g; return g.e2Lo + v / 100 * (g.e2Max - g.e2Lo); }
static double extM3(double v) { const Geom &g = J->d->g; return g.e3Max > 0 ? g.e3Lo + v / 100 * (g.e3Max - g.e3Lo) : 0; }
static double extV2(double m) { const Geom &g = J->d->g; return (m - g.e2Lo) / (g.e2Max - g.e2Lo) * 100; }
static double extV3(double m) { const Geom &g = J->d->g; return g.e3Max > 0 ? (m - g.e3Lo) / (g.e3Max - g.e3Lo) * 100 : 0; }
static void apply(const Pose &p) {
    setL("ROT", p.rot); setL("TILT", p.tilt); setL("TILT_INV", 100 - p.tilt);
    setL("EXT2", p.ext2); setL("EXT3", p.ext3); setL("CAB", p.cab); setL("LEG", p.leg);
}
// Leg value for tunnel tilt t (deg) and extension of both sections (m): the wheel on the ground.
static double legValue(double tDeg, double e2m, double e3m) {
    const Geom &g = J->d->g;
    double t = tDeg * D2R;
    double hTop = g.h1 + (e2m + e3m + g.legX) * sin(t) + g.legDy * cos(t);
    double local = (hTop - g.legContact) / g.scale;   // LegsBottom X in its own units (the rig is scaled)
    return clamp((local - LEG_MIN) / (LEG_MAX - LEG_MIN) * 100.0, 0, 100);
}

// The door's own heading (INTERACTIVE POINT HEADING) as the sim's jetway uses it; values far from a left door's -90
// (none given: 0) count as -90. At a nose door the fuselage narrows: e.g. -80 turns the cab 10 deg towards the tail
// (A380 M1 at EDDM A113: square to the centre line the cab stood crooked and the canopy did not fit).
static bool g_rightDoor = false;     // solving for a right door (R1, mirrored from L1): headings around +90
static double doorHeading(double ph) {
    ph = wrap180(ph);
    if (g_rightDoor) return (ph > 45 && ph < 135) ? ph : 90;
    return (ph > -135 && ph < -45) ? ph : -90;
}
// Cab of jetway J on a left door at (e, n) m from its rotunda, sill height h, aircraft heading acHdg.
// Model geometry (stands.h, measured from the model's rig in metres, incl. the rig's 0.85 scale): tilt pivot Bone01 at p0 from the axis and
// h1 high; tunnel to the cab pivot = e2 + e3 + pivX, pivDy below the axis; door contact cabFwd from the
// cab pivot, cabDir0 (deg) off the tunnel direction at rest, cabDy above it.
static double g_skew = 0;           // cab angle to the door (deg) when the door is inside the shortest reach
static double g_extraStandoff = 0;   // per door: WIDE_MAIN_STANDOFF for a wide fuselage's main-deck doors behind the front one
static bool g_wide = false;          // the aircraft being docked has a wide fuselage (set in dockJw)
static int g_l1Pos = 0;              // its front main-deck door (position from the front, set in dockJw)
static bool solve(double e, double n, double h, double acHdg, Pose &out, bool verbose = true, double doorHdg = -90) {
    const Geom &g = J->d->g;
    double face = fmod(acHdg + 180.0 + doorHeading(doorHdg) + g_skew + 720.0, 360.0);   // the cab looks into the door
    double reach = g.cabFwd + cfg("STANDOFF") + g_extraStandoff;
    double pe = e - sin(face * D2R) * reach, pn = n - cos(face * D2R) * reach;   // cab pivot
    double ph = h - g.cabDy + cfg("HEIGHT_OFFSET");
    double tun = bearing(pe, pn);
    double u = hypot(pe, pn) - g.p0, w = ph - g.h1;
    double r2 = u * u + w * w - g.pivDy * g.pivDy;
    if (r2 <= 0) return false;
    double L = sqrt(r2), tilt = (atan2(w, u) - atan2(g.pivDy, L)) / D2R;
    double ext = L - g.pivX;                                   // both telescope sections together
    double eMin = g.e2Min + g.e3Min, eMax = g.e2Max + g.e3Max;   // the model's telescope limits (Terminal 3: min > 0)
    if (verbose) logf_("  solve %s: tunnel %.1f deg, %.1f m (extend %.1f of %.1f), tilt %.1f, cab faces %.1f",
                       J->d->id, tun, L, ext, eMax, tilt, face);
    // a door just beyond full reach (up to 0.5 m; EHAM: a 787-10's L2 at F6, 3 cm too far) is docked at full
    // extension - the canopy ends a few centimetres short, which can't be seen
    if (ext > eMax && ext <= eMax + 0.5) { if (verbose) logf_("  door %.2f m beyond full reach - docking at full extension", ext - eMax); ext = eMax; }
    // a door just inside the shortest reach (up to 2 m: AI that pulled in too far, EDDM 206 A321 and 250 A350, 0.9 /
    // 1.0 m - user saw them stand too far forward): the cab meets the door at an angle (up to 35 deg), as real
    // jetways do, which moves the cab pivot away from the rotunda (206: ~31 deg needed; the canopy allows 45)
    if (ext < eMin && eMin - ext <= 2.0 && g_skew == 0 && fabs(tilt) <= cfg("TILT_MAX")) {
        static const double SK[] = {5, -5, 10, -10, 15, -15, 20, -20, 25, -25, 30, -30, 35, -35};
        for (double s : SK) {
            g_skew = s;
            bool ok = solve(e, n, h, acHdg, out, false, doorHdg);
            g_skew = 0;
            if (ok) { if (verbose) logf_("  door %.2f m inside the shortest reach - cab at %.0f deg to it", eMin - ext, s); return true; }
        }
    }
    if (ext < eMin || ext > eMax || fabs(tilt) > cfg("TILT_MAX")) return false;
    double e2 = eMax > eMin ? g.e2Min + (ext - eMin) * (g.e2Max - g.e2Min) / (eMax - eMin) : g.e2Min, e3 = ext - e2;
    double cab = wrap180((tun + g.cabDir0 - face) * cfg("CAB_SIGN"));   // 0 = the cab's rest direction
    out = {rotValue(tun), 50 + tilt / 15.0 * 50, extV2(e2), extV3(e3), 50 + cab / 3.6,
           legValue(tilt, e2, e3)};
    return true;
}

// ------------------------------------------------------------------- aircraft --
struct Ac { double lat, lon, hdg, agl; };
struct Door { int idx; double lon_m, lat_m, h, e, n, ph; };   // ph: direction the door faces, deg from the nose (-90 = straight left)
static double doorStandoff(const Door &x, int pos) {
    return g_wide && pos != g_l1Pos && x.h < cfg("UPPER_DECK_H") ? cfg("WIDE_MAIN_STANDOFF") : 0;
}
static Ac g_ac;
// L1 -> L2 distance (m) for an estimated L2, by the aircraft's ATC model code / title (from EHAM).
static double l2Gap(const char *model, const char *title, double halfW) {
    char m[170];
    snprintf(m, sizeof m, "%.32s %.128s", model, title);
    for (char *c = m; *c; c++) { if (*c >= 'a' && *c <= 'z') *c -= 32; if (*c == '-') *c = '_'; }
    if (strstr(m, "B788")) return 9.0;
    if (strstr(m, "B789")) return 12.1;
    if (strstr(m, "B78X") || strstr(m, "B781")) return 15.1;
    if (strstr(m, "B77") || strstr(m, "B772") || strstr(m, "B773")) return 10.3;
    if (strstr(m, "A333") || strstr(m, "A34")) return 12.0;
    if (strstr(m, "A35")) return 12.1;
    return halfW >= 3.0 && halfW < 3.25 ? 10.3 : 12.1;
}
// Left passenger doors of an AI aircraft, relative to J (EHAM's rules for simplified AI models: an A380
// listing only M2 gets M1 13 m in front; a wide-body without a door within MAX_DOOR_GAP behind L1 gets an
// estimated L2; an A330 listing only L2 gets L1 in front; points 97 / 98 / 99 = estimated, no canopy fit).
static int aiDoors(const AiData &a, const Ac &ac, Door *out, int maxN, bool verbose) {
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R), ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    // FSLTL's 747-8 (B748 / B748F) gives its L1 point without the model's 83.5 ft reference datum offset, so the sim
    // reports it 25.45 m ahead of the real door - in front of the nose (seen at EDDF B23: the front jetway swung to
    // that point, and the second found no L2). Its other points are right. Put such a point back on the fuselage.
    char mdl[170];
    snprintf(mdl, sizeof mdl, "%.32s %.128s", a.model, a.title);
    for (char *c = mdl; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
    bool fsltl748 = strstr(mdl, "FSLTL") && strstr(mdl, "B748");
    int k = 0;
    for (int i = 0; i < AI_PTS && k < maxN; i++) {
        int t = (int)a.pt[i][0];
        double x = a.pt[i][1], y = a.pt[i][2], z = a.pt[i][3];
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT;
        if (fsltl748 && lon_m > 40) {   // a 747-8's nose is ~37 m ahead of its reference point
            if (verbose) logf_("  AI point %d: %.1f m ahead is beyond a 747-8's nose - FSLTL data without the datum offset, moved back 25.45 m", i, lon_m);
            lon_m -= 83.5 * FT;
        }
        if (verbose) logf_("  AI point %d type %d: along %.1f m, side %.1f m, height %.1f m, faces %.1f deg", i, t, lon_m, lat_m, h, a.ph[i]);
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0)
            out[k++] = {i, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m, a.ph[i]};
    }
    int l1 = -1;
    double halfW = 0;
    for (int x = 0; x < k; x++) {
        halfW = fmax(halfW, -out[x].lat_m);
        if (out[x].h < cfg("UPPER_DECK_H") && (l1 < 0 || out[x].lon_m > out[l1].lon_m)) l1 = x;
    }
    if (l1 >= 0 && k < maxN) {
        char m[170];
        snprintf(m, sizeof m, "%.32s %.128s", a.model, a.title);
        for (char *c = m; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        if (strstr(m, "A388") || strstr(m, "A380")) {
            bool ahead = false, behind = false;
            for (int x = 0; x < k; x++) if (x != l1 && out[x].h < cfg("UPPER_DECK_H") && out[x].lon_m - out[l1].lon_m > 3) ahead = true;
            for (int x = 0; x < k; x++) { double g = out[l1].lon_m - out[x].lon_m; if (x != l1 && g > 3 && g <= cfg("MAX_DOOR_GAP")) behind = true; }
            if (!ahead && !behind) {
                double lon_m = out[l1].lon_m + 13.0, lat_m = out[l1].lat_m;
                out[k++] = {98, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m, -90};
                l1 = k - 1;
            }
        }
    }
    // AI A330 that lists one main-deck door on the left: that door is L2 (seen at B42: FSLTL A332 lists only
    // 14.0 m ahead of its reference point; the FSLTL A333 models list L1 at 25.9 and L2 at 13.9). Add L1 in
    // front of it - 12.0 m on the -300 (as those models), ~10 m on the shorter -200 - instead of an L2 behind.
    if (l1 >= 0 && halfW >= cfg("WIDEBODY_HALF_W") && k < maxN) {
        char m[170];
        snprintf(m, sizeof m, "%.32s %.128s", a.model, a.title);
        for (char *c = m; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        int mains = 0;
        for (int x = 0; x < k; x++) if (out[x].h < cfg("UPPER_DECK_H")) mains++;
        // the FSLTL A340 AI models do the same (seen at EDDF): A342 10 m, the others 12 m, as the A330
        if (mains == 1 && (strstr(m, "A33") || strstr(m, "A34"))) {
            double gap = (strstr(m, "A332") || strstr(m, "A342")) ? 10.0 : 12.0, lon_m = out[l1].lon_m + gap, lat_m = out[l1].lat_m;
            if (verbose) logf_("  AI A330 / A340 with one left door: that is L2 - L1 estimated %.1f m in front of it", gap);
            out[k++] = {97, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m, -90};
            l1 = k - 1;
        }
    }
    if (l1 >= 0 && halfW >= cfg("WIDEBODY_HALF_W") && k < maxN) {
        bool l2 = false;
        for (int x = 0; x < k; x++) { double gap = out[l1].lon_m - out[x].lon_m; if (x != l1 && gap > 3 && gap <= cfg("MAX_DOOR_GAP")) l2 = true; }
        if (!l2) {
            double lon_m = out[l1].lon_m - l2Gap(a.model, a.title, halfW), lat_m = out[l1].lat_m;
            out[k++] = {99, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m, -90};
        }
    }
    return k;
}
static int readDoors(const Ac &ac, Door *out, int maxN, bool verbose) {   // left passenger doors, relative to J
    if (g_ai) return aiDoors(*g_ai, ac, out, maxN, verbose);
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R), ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    int k = 0;
    for (int i = 0; i < 16 && k < maxN; i++) {
        double type = aVar("INTERACTIVE POINT TYPE", i, "number");
        double x = aVar("INTERACTIVE POINT POSX", i, "feet"), y = aVar("INTERACTIVE POINT POSY", i, "feet");
        double z = aVar("INTERACTIVE POINT POSZ", i, "feet");
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT;
        double ph = aVar("INTERACTIVE POINT HEADING", i, "degrees");
        if (verbose) logf_("  point %d type %.0f: along %.1f m, side %.1f m, height %.1f m, faces %.1f deg", i, type, lon_m, lat_m, h, ph);
        int t = (int)type;
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0)
            out[k++] = {i, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m, ph};
    }
    // A "door" well inside the fuselage side is a cockpit window, not a door (from EHAM / EDDF: TFDi MD-11 points 5/6,
    // type 2, 1.2 m from the centre line, ahead of L1 at 2.4 m).
    {
        double hw = 0;
        for (int x = 0; x < k; x++) hw = fmax(hw, -out[x].lat_m);
        for (int x = 0; x < k;) {
            if (hw > 1.5 && -out[x].lat_m < 0.6 * hw) {
                if (verbose) logf_("  point %d: %.1f m from the centre line (doors at %.1f m) - a window, ignored", out[x].idx, -out[x].lat_m, hw);
                for (int y = x; y < k - 1; y++) out[y] = out[y + 1];
                k--;
            } else x++;
        }
    }
    return k;
}

// ------------------------------------------------------------------- stand --
static int g_stand = -1;                  // the user's stand (index in STANDS), -1 = none
static int g_n = 0;                       // its jetways
static Jw *g_sj[MAXJW];                   // its jetways, front to back along the aircraft (app: Jetway 1..3)
static Jw *g_r1 = nullptr;                // its R1 jetway (a neighbouring stand's, for an A380; user aircraft only)
static void sortJw(Jw **sj, int n) {   // front to back along the aircraft g_ac
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    auto along = [&](const Jw *j) {
        double nn = (j->lat - g_ac.lat) * 111320.0, e = (j->lon - g_ac.lon) * 111320.0 * cos(g_ac.lat * D2R);
        return e * fe + nn * fn;
    };
    for (int a = 0; a < n; a++) for (int b = a + 1; b < n; b++)
        if (along(sj[b]) > along(sj[a])) { Jw *t = sj[a]; sj[a] = sj[b]; sj[b] = t; }
}
static void sortStandJw() { sortJw(g_sj, g_n); }
static bool busy(Jw *const *sj, int n) {
    for (int k = 0; k < n; k++) if (sj[k]->docked || (sj[k]->seq.active && sj[k]->seq.out)) return true;
    return false;
}
static bool r1Busy() { return g_r1 && g_r1->right && (g_r1->docked || (g_r1->seq.active && g_r1->seq.out)); }
static bool anyDocked() { return busy(g_sj, g_n) || r1Busy(); }
static int jwState(const Jw &j) { return j.seq.active ? 2 : (j.docked ? (j.hoodAt < 0 ? 3 : 2) : 1); }

// ------------------------------------------------------------------- docking --
// Canopy fitted like the sim's own jetway would: the aircraft gives, per door, how far each canopy part has to move
// to meet its fuselage (with the cab turned to the door's heading, see solve). Used for the front door and the upper
// deck. Main-deck doors behind the front one sit on the straight part of the fuselage (aircraft often give the nose
// door's curved fit for every door - seen at EHAM): straight light fit there (777 L2 at EDDM A204: fitted).
// Wide fuselage (A380, tuned at A113): aircraft values x WIDE_HOOD_SCALE, main-deck doors behind the front one flat.
static void readFit(int i, double *f) {
    for (int w = 0; w < 6; w++) f[w] = 0;
    if (g_ai) { if (i >= 0 && i < AI_PTS) for (int w = 0; w < 6; w++) f[w] = g_ai->fit[i][w]; return; }
    if (i < 0) return;
    f[0] = aVar("INTERACTIVE POINT JETWAY LEFT BEND", i, "percent");
    f[1] = aVar("INTERACTIVE POINT JETWAY RIGHT BEND", i, "percent");
    f[2] = aVar("INTERACTIVE POINT JETWAY LEFT DEPLOYMENT", i, "degrees");
    f[3] = aVar("INTERACTIVE POINT JETWAY RIGHT DEPLOYMENT", i, "degrees");
    f[4] = aVar("INTERACTIVE POINT JETWAY TOP HORIZONTAL", i, "percent");
    f[5] = aVar("INTERACTIVE POINT JETWAY TOP VERTICAL", i, "percent");
}
// R1 is docked with L1's fit, mirrored: the cab's left and right swap
static void readFitFor(int i, double *f) {
    readFit(i, f);
    if (J->right) { double t = f[0]; f[0] = f[1]; f[1] = t; t = f[2]; f[2] = f[3]; f[3] = t; }
}
static void hoodDown(bool verbose) {
    const Geom &g = J->d->g;
    int i = J->hoodPoint;
    double f[6], ff[6];
    readFitFor(i, f);
    double lb = f[0], rb = f[1], ld = f[2], rd = f[3], th = f[4], tv = f[5];
    bool none = lb == 0 && rb == 0 && ld == 0 && rd == 0 && th == 0 && tv == 0;
    (void)ff;
    bool behind = !J->front && !J->upper;   // a main-deck door behind the front one: the straight part of the fuselage
    if (verbose) logf_("canopy %s (point %d): aircraft fit bend L %.0f%% R %.0f%%, deploy L %.1f R %.1f deg, top H %.0f%% V %.0f%%%s",
                       J->d->id, i, lb, rb, ld, rd, th, tv, none ? " - none given" : "");
    double def = cfg("HOOD_DEF"), ts = cfg("HOOD_TOP_SCALE");
    if (none || behind) {
        double d = J->wide && behind ? 0 : def;   // wide fuselage (A380 M2 at A113): flat, the cab stands a bit further out
        if (verbose && behind) logf_("  door %d is a main-deck door behind the front one - %s canopy", J->door, d ? "straight" : "flat");
        setHood(d, d, d, d, 50 + d * ts, 50 + d * ts);
        return;
    }
    double sc = J->wide ? cfg("WIDE_HOOD_SCALE") : 1;
    if (verbose && sc != 1) logf_("  wide fuselage: bend and deploy at %.0f%%", sc * 100);
    setHood(clamp(lb * sc, 0, 100), clamp(rb * sc, 0, 100), clamp(ld * sc / g.depMaxL * 100, 0, 100), clamp(rd * sc / g.depMaxR * 100, 0, 100),
            clamp(50 + th * ts, 0, 100), clamp(50 + tv * ts, 0, 100));
}

static bool beginDock(const Door &t, int pos) {
    Pose p;
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    g_extraStandoff = doorStandoff(t, pos);
    J->wide = g_wide; J->upper = t.h >= cfg("UPPER_DECK_H"); J->front = pos == g_l1Pos;
    if (!solve(t.e + fe * cfg("ALONG_OFFSET"), t.n + fn * cfg("ALONG_OFFSET"), t.h, g_ac.hdg, p, true, t.ph)) {
        logf_("dock: %s - point %d out of reach", J->d->id, t.idx); setA("MSG", 3); return false;
    }
    J->door = pos; J->hoodPoint = t.idx;
    logf_("dock: jetway %s to point %d (door %d from the front): ROT %.1f TILT %.1f EXT %.1f/%.1f CAB %.1f LEG %.1f",
          J->d->id, t.idx, pos, p.rot, p.tilt, p.ext2, p.ext3, p.cab, p.leg);
    setL("SNAP", 0);   // from now on the parts move smoothly
    hoodUp();
    J->seq.goal = p;
    J->seq.active = true; J->seq.out = true; J->seq.phase = 1; J->seq.until = 0; J->seq.steered = false;
    J->docked = true; J->hoodAt = -1;
    logf_("dock: %s step 1 - swing", J->d->id);
    return true;
}
static void undock() {
    if (!J->docked && !(J->seq.active && J->seq.out)) return;
    logf_("undock: %s step 1 - canopy up", J->d->id);
    setL("SNAP", 0);
    hoodUp();
    J->docked = false; J->hoodAt = -1;
    J->seq.goal = {park("ROT"), park("TILT"), park("EXT2"), park("EXT3"), park("CAB"), park("LEG")};
    J->seq.active = true; J->seq.out = false; J->seq.phase = 1; J->seq.until = g_tick + 3; J->seq.steered = false;
}

// Which door each jetway of the stand takes. Candidates: L1 (front-most main-deck door), L2 (the next
// main-deck door behind it, within MAX_DOOR_GAP, on a wide-body) and U1 (front-most upper-deck door,
// when the app's upper-deck switch is on or the stand has 3 jetways). Every combination is tried
// (at most 4^3): each jetway a different door or none; it must reach it; jetways keep their front-to-back
// order on the doors (no crossing), except jetways whose rotundas differ in height by more than 2 m
// (an upper-deck bridge passes over the main-deck one). Best: most jetways docked, then L1 served, then
// the shortest total extension. A door chosen in the app is fixed for that jetway.
struct Plan { int door[MAXJW]; };   // index into the candidate list, -1 = stays parked
// GSX (see "GSX passengers"): g_forceK / g_forcePoint: that jetway goes to that interactive point (GSX's summon);
// g_onlyK: start only that jetway; g_dry: plan only - the result in g_dryPoint / g_dryAlt, nothing moves.
static int g_forceK = -1, g_forcePoint = -1, g_onlyK = -1;
static bool g_dry = false;
static int g_dryPoint[MAXJW], g_dryAlt[MAXJW];   // per jetway: the planned door's interactive point, a main-deck alternative (-1 = none)
static bool segCross(double ax, double ay, double bx, double by, double cx, double cy, double dx, double dy) {
    auto side = [](double px, double py, double qx, double qy, double rx, double ry) { return (qx - px) * (ry - py) - (qy - py) * (rx - px); };
    return side(ax, ay, bx, by, cx, cy) * side(ax, ay, bx, by, dx, dy) < 0 && side(cx, cy, dx, dy, ax, ay) * side(cx, cy, dx, dy, bx, by) < 0;
}
static void dockR1(Jw *r1, const Door *d, const int *order, int l1);
static void dockJw(Jw **g_sj, int g_n, Jw *r1 = nullptr) {   // parameters named like the user-stand globals: same code for AI stands
    if (!g_n) return;
    sortJw(g_sj, g_n);
    Door d[16];
    J = g_sj[0];
    for (int k = 0; k < MAXJW; k++) g_dryPoint[k] = g_dryAlt[k] = -1;
    int n = readDoors(g_ac, d, 16, true);
    if (!n) { logf_("dock: no left passenger doors found"); if (!g_dry) setA("MSG", 1); return; }
    int order[16];
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
    double halfW = 0, upperMask = 0;
    for (int i = 0; i < n; i++) halfW = fmax(halfW, -d[i].lat_m);
    g_wide = 2 * halfW > cfg("WIDE_FUSELAGE_W");
    if (g_wide) logf_("  wide fuselage (%.1f m): front / upper canopy at %.0f%% of the aircraft's values, main-deck doors behind the front one flat and %.2f m further out",
                      2 * halfW, cfg("WIDE_HOOD_SCALE") * 100, cfg("WIDE_MAIN_STANDOFF"));
    // positions, for checking against what is seen in the sim
    logf_("  aircraft at %.7f, %.7f heading %.1f, %.1f m above ground", g_ac.lat, g_ac.lon, g_ac.hdg, g_ac.agl);
    for (int k = 0; k < g_n; k++) {
        Jw *keep = J; J = g_sj[k];
        Door dk[16];
        int nk = readDoors(g_ac, dk, 16, false);
        logf_("  jetway %d %s (%s) at %.7f, %.7f heading %.1f%s: door 1 (front-most) %.1f m away", k + 1, J->d->id, J->d->model,
              J->lat, J->lon, J->hdg, J->found ? "" : " (not found in the sim - configured spot)",
              nk ? hypot(dk[order[0]].e, dk[order[0]].n) : -1.0);
        J = keep;
    }
    for (int i = 0; i < n; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) upperMask += pow(2.0, i);
    setA("NDOORS", n); setA("DOOR_UPPER", upperMask);
    // candidate doors (positions 1..n from the front)
    int cand[MAXJW], nc = 0, l1 = 0;
    for (int p = 1; p <= n && !l1; p++) if (d[order[p - 1]].h < cfg("UPPER_DECK_H")) l1 = p;
    if (l1) cand[nc++] = l1;
    g_l1Pos = l1;
    if (l1 && halfW >= cfg("WIDEBODY_HALF_W"))
        for (int p = l1 + 1; p <= n; p++) {
            const Door &x = d[order[p - 1]];
            if (x.h >= cfg("UPPER_DECK_H")) continue;
            if (d[order[l1 - 1]].lon_m - x.lon_m <= cfg("MAX_DOOR_GAP")) cand[nc++] = p;
            break;
        }
    if (r1 && !g_ai && !g_dry && g_onlyK < 0) dockR1(r1, d, order, l1);
    bool upperOn = (!g_ai && getA("UPPER") >= 1) || g_n >= 3;
    for (int p = 1; p <= n && upperOn && nc < MAXJW; p++) if (d[order[p - 1]].h >= cfg("UPPER_DECK_H")) { cand[nc++] = p; break; }
    logf_("dock: %d doors, fuselage %.1f m wide; candidates:%s%s%s", n, 2 * halfW, nc > 0 ? " door" : " none",
          nc > 0 ? "" : "", "");
    for (int c = 0; c < nc; c++) logf_("  candidate door %d (point %d, %s deck)", cand[c], d[order[cand[c] - 1]].idx,
                                       d[order[cand[c] - 1]].h >= cfg("UPPER_DECK_H") ? "upper" : "main");
    // per jetway: reach and extension for every candidate (and the app's own choice)
    int fixedPos[MAXJW];
    double offE[MAXJW], offN[MAXJW], doorE[MAXJW][MAXJW + 1], doorN[MAXJW][MAXJW + 1], parkE[MAXJW], parkN[MAXJW];
    bool ok[MAXJW][MAXJW + 1];
    double ext[MAXJW][MAXJW + 1];
    Pose pose[MAXJW][MAXJW + 1];
    for (int k = 0; k < g_n; k++) {
        J = g_sj[k];
        char nm[16];
        snprintf(nm, sizeof nm, "DOOR_SEL_%d", k + 1);
        int sel = g_ai ? 0 : (int)getA(nm);
        if (k == g_forceK) { sel = -1; for (int p = 1; p <= n; p++) if (d[order[p - 1]].idx == g_forcePoint) sel = p; }   // GSX's door
        fixedPos[k] = (sel >= 1 && sel <= n) ? sel : 0;
        if (k == g_forceK && !fixedPos[k]) { logf_("dock: GSX's door point %d is not a left passenger door", g_forcePoint); return; }
        Door dk[16];
        readDoors(g_ac, dk, 16, false);
        // positions in one frame (east/north of the first jetway's rotunda), for the crossing check:
        // this jetway, the end of its parked tunnel, and the doors
        offN[k] = (J->lat - g_sj[0]->lat) * 111320.0; offE[k] = (J->lon - g_sj[0]->lon) * 111320.0 * cos(g_sj[0]->lat * D2R);
        const Geom &gk = J->d->g;
        double Lp = gk.p0 + extM2(park("EXT2")) + extM3(park("EXT3")) + gk.pivX + gk.cabFwd, pb = tunnelAtRest() * D2R;
        parkE[k] = offE[k] + sin(pb) * Lp; parkN[k] = offN[k] + cos(pb) * Lp;
        for (int c = 0; c <= nc; c++) {
            int pos = c < nc ? cand[c] : fixedPos[k];
            ok[k][c] = false;
            if (!pos) continue;
            const Door &x = dk[order[pos - 1]];
            doorE[k][c] = offE[k] + x.e; doorN[k][c] = offN[k] + x.n;
            double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
            g_extraStandoff = doorStandoff(x, pos);
            ok[k][c] = solve(x.e + fe * cfg("ALONG_OFFSET"), x.n + fn * cfg("ALONG_OFFSET"), x.h, g_ac.hdg, pose[k][c], false, x.ph);
            if (!ok[k][c]) {   // say why (out of reach / too steep): solve again with its log line
                logf_("  jetway %s cannot dock door %d:", J->d->id, pos);
                Pose dummy;
                solve(x.e + fe * cfg("ALONG_OFFSET"), x.n + fn * cfg("ALONG_OFFSET"), x.h, g_ac.hdg, dummy, true, x.ph);
            }
            ext[k][c] = extM2(pose[k][c].ext2) + extM3(pose[k][c].ext3);
        }
    }
    // try every plan
    int best[MAXJW], bestScore = -1000000;
    for (int k = 0; k < MAXJW; k++) best[k] = -1;
    int choices = nc + 2, combos = 1;   // per jetway: candidate 0..nc-1, nc = the app's door, nc+1 = none
    for (int k = 0; k < g_n; k++) combos *= choices;
    for (int c = 0; c < combos; c++) {
        int pl[MAXJW], v = c, posOf[MAXJW];
        bool valid = true;
        for (int k = 0; k < g_n; k++) { pl[k] = v % choices; v /= choices; }
        for (int k = 0; k < g_n && valid; k++) {
            if (fixedPos[k] && pl[k] != nc) valid = false;          // app choice is fixed
            if (!fixedPos[k] && pl[k] == nc) valid = false;
            if (pl[k] <= nc && !ok[k][pl[k]]) valid = false;
            posOf[k] = pl[k] < nc ? cand[pl[k]] : (pl[k] == nc ? fixedPos[k] : 0);
        }
        for (int a = 0; a < g_n && valid; a++) for (int b = a + 1; b < g_n && valid; b++) {
            if (!posOf[a] || !posOf[b]) continue;
            if (posOf[a] == posOf[b]) valid = false;
            bool overpass = fabs(g_sj[a]->d->g.h1 - g_sj[b]->d->g.h1) > 2.0;
            if (!overpass && posOf[a] > posOf[b]) valid = false;   // a is in front of b: its door must be too
        }
        if (!valid) continue;
        int cnt = 0, l1s = 0, crosses = 0;
        double sumExt = 0;
        for (int k = 0; k < g_n; k++) if (posOf[k]) { cnt++; if (posOf[k] == l1) l1s = 1; sumExt += ext[k][pl[k]]; }
        // a docking tunnel across a jetway that stays parked (EHAM: seen at D49 with a narrow-body)
        for (int k = 0; k < g_n; k++) if (posOf[k])
            for (int m = 0; m < g_n; m++) if (!posOf[m] && m != k && fabs(g_sj[k]->d->g.h1 - g_sj[m]->d->g.h1) <= 2.0 &&
                segCross(offE[k], offN[k], doorE[k][pl[k]], doorN[k][pl[k]], offE[m], offN[m], parkE[m], parkN[m])) crosses++;
        // never through a parked jetway (was only a penalty, so 2 docked + 1 crossing beat 1 docked; EDDM 250 with an
        // AI A350 1 m too close for the front jetway: the 2nd and 3rd jetways docked through it - user saw it)
        if (crosses) continue;
        int score = cnt * 10000 + l1s * 1000 - crosses * 5000 - (int)(sumExt * 10);
        if (score > bestScore) { bestScore = score; for (int k = 0; k < g_n; k++) best[k] = posOf[k]; }
    }
    if (bestScore <= -1000000) { logf_("dock: no jetway reaches a door"); if (!g_dry) setA("MSG", 3); return; }
    if (g_dry) {
        for (int k = 0; k < g_n; k++) {
            if (best[k]) g_dryPoint[k] = d[order[best[k] - 1]].idx;
            // upper deck planned: also offer a main-deck door this jetway reaches that no other jetway takes (GSX sends
            // a jetway only to an exit in the aircraft's gsx.cfg; many A380 / 747 profiles have no upper-deck exit - EHAM)
            if (best[k] && d[order[best[k] - 1]].h >= cfg("UPPER_DECK_H"))
                for (int c = 0; c < nc && g_dryAlt[k] < 0; c++) {
                    bool taken = false;
                    for (int m = 0; m < g_n; m++) if (best[m] == cand[c]) taken = true;
                    if (!taken && ok[k][c] && d[order[cand[c] - 1]].h < cfg("UPPER_DECK_H")) g_dryAlt[k] = d[order[cand[c] - 1]].idx;
                }
        }
        return;
    }
    for (int k = 0; k < g_n; k++) {
        if (g_onlyK >= 0 && k != g_onlyK) continue;
        J = g_sj[k];
        if (J->docked || (J->seq.active && J->seq.out)) { logf_("dock: jetway %s is already docked or docking", J->d->id); continue; }
        if (!best[k]) { logf_("dock: jetway %d (%s) stays parked", k + 1, J->d->id); continue; }
        Door dk[16];
        readDoors(g_ac, dk, 16, false);
        logf_("dock: jetway %d (%s) -> door %d%s", k + 1, J->d->id, best[k], fixedPos[k] ? (k == g_forceK ? " (GSX's choice)" : " (chosen in the app)") : "");
        J->frontPoint = dk[order[0]].idx;
        beginDock(dk[order[best[k] - 1]], best[k]);
    }
    setA("MSG", 0);
}
// A380 at a stand with an R1 jetway (StandDef r1): that neighbouring stand's jetway docks the front right door,
// as at the real airport (224). R1 = L1 mirrored to the right side (the aircraft is symmetric; its own right
// points are often odd - seen: an A380 R1 point 1 m higher than L1 and facing 86 deg), canopy with L1's fit mirrored.
static void dockR1(Jw *r1, const Door *d, const int *order, int l1) {
    if (!l1) return;
    if (!g_wide) { logf_("dock: R1 jetway %s is for an A380 only - stays parked", r1->d->id); return; }
    if (r1->docked || r1->seq.active) { logf_("dock: R1 jetway %s is already docked or moving", r1->d->id); return; }
    Jw *keep = J;
    J = r1;
    Door dk[16];
    readDoors(g_ac, dk, 16, false);
    Door t = dk[order[l1 - 1]];
    double re = cos(g_ac.hdg * D2R), rn = -sin(g_ac.hdg * D2R);
    t.e -= 2 * re * t.lat_m; t.n -= 2 * rn * t.lat_m; t.lat_m = -t.lat_m; t.ph = -t.ph;
    logf_("dock: R1 jetway %s (%s) -> front right door (L1 point %d mirrored: along %.1f m, side %.1f m, height %.1f m), %.1f m away",
          r1->d->id, r1->d->model, t.idx, t.lon_m, t.lat_m, t.h, hypot(t.e, t.n));
    J->frontPoint = t.idx;
    J->right = true;
    g_rightDoor = true;
    if (!beginDock(t, l1)) J->right = false;
    g_rightDoor = false;
    J = keep;
}
// The app's R1 row (Dock): R1 alone, with the doors read as dockJw does
static void dockR1Only() {
    if (!g_r1 || g_stand < 0 || !g_n) return;
    J = g_sj[0];
    Door d[16];
    int n = readDoors(g_ac, d, 16, true), order[16], l1 = 0;
    if (!n) { logf_("dock R1: no left passenger doors found"); setA("MSG", 1); return; }
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
    double halfW = 0;
    for (int i = 0; i < n; i++) halfW = fmax(halfW, -d[i].lat_m);
    g_wide = 2 * halfW > cfg("WIDE_FUSELAGE_W");
    for (int p = 1; p <= n && !l1; p++) if (d[order[p - 1]].h < cfg("UPPER_DECK_H")) l1 = p;
    g_l1Pos = l1;
    dockR1(g_r1, d, order, l1);
}
static void undockJw(Jw **sj, int n) { for (int k = 0; k < n; k++) { J = sj[k]; undock(); } }
static void dockAll() { if (g_stand >= 0) dockJw(g_sj, g_n, g_r1); }
static void undockAll() { undockJw(g_sj, g_n); if (r1Busy()) { J = g_r1; undock(); } }

// Wheels: the model's own wheel animations do not run on these objects, so steer and roll them from here.
// Mirror the model's smoothing (same speeds as in the model XML) to know how the wheel bogie moves.
static double approach(double cur, double tgt, double maxStep) {
    double d = tgt - cur;
    return cur + (d > maxStep ? maxStep : (d < -maxStep ? -maxStep : d));
}
static void updateWheels(double dt) {
    const Geom &g = J->d->g;
    double tRot = getL("ROT"), tE2 = getL("EXT2"), tE3 = getL("EXT3"), tCab = getL("CAB");
    if (!J->wheelInit) { J->curRot = tRot; J->curE2 = tE2; J->curE3 = tE3; J->curCab = tCab; J->curTilt = getL("TILT"); J->wheelInit = true; return; }
    J->curTilt = approach(J->curTilt, getL("TILT"), TILT_SPEED * dt);
    J->curCab = approach(J->curCab, tCab, 3.0 * dt);
    double oRot = J->curRot, oE = extM2(J->curE2) + extM3(J->curE3);
    J->curRot = approach(J->curRot, tRot, 1.2 * dt);
    J->curE2 = approach(J->curE2, tE2, J->d->spdExt2 * dt);
    J->curE3 = approach(J->curE3, tE3, J->d->spdExt3 * dt);
    double eM = extM2(J->curE2) + extM3(J->curE3);
    double s = g.p0 + eM + g.legX;                 // wheels: distance from the rotunda
    double along = eM - oE, perp = s * (J->curRot - oRot) * 3.6 * D2R;
    double dist = hypot(along, perp);
    if (dist < 0.005) return;
    double a = atan2(perp, along) / D2R, dir = 1;
    if (a > 90) { a -= 180; dir = -1; } else if (a < -90) { a += 180; dir = -1; }
    J->steer = 50 + cfg("WHEEL_STEER_SIGN") * a / 90 * 50;
    J->rollDeg += cfg("WHEEL_ROLL_SIGN") * dir * dist / (2 * M_PI * g.wheelR) * 360;
    setL("WHEEL_STEER", J->steer);
    setL("WHEEL_ROLL", clamp(50 + J->rollDeg / 36, 0, 100));
}

// Before the jetway drives (swing or extend / retract), its wheels first turn to the direction it will go,
// as a real jetway's do (user request, as EDDF 1.0.4); the model turns them at 60 %/s, so give it up to 2 s.
static bool steerFirst(double tRot, double tE2, double tE3) {
    if (J->seq.steered) return g_tick >= J->seq.until;
    J->seq.steered = true;
    const Geom &g = J->d->g;
    double along = extM2(tE2) + extM3(tE3) - (extM2(J->curE2) + extM3(J->curE3));
    double perp = (g.p0 + extM2(J->curE2) + extM3(J->curE3) + g.legX) * (tRot - J->curRot) * 3.6 * D2R;
    if (hypot(along, perp) < 0.05) return true;
    double a = atan2(perp, along) / D2R;
    if (a > 90) a -= 180; else if (a < -90) a += 180;
    double st = 50 + cfg("WHEEL_STEER_SIGN") * a / 90 * 50;
    if (fabs(st - J->steer) < 3) return true;
    J->seq.until = g_tick + (fabs(st - J->steer) > 60 ? 2 : 1);
    J->steer = st; setL("WHEEL_STEER", st);
    return false;
}
// The wheel leg follows the tunnel as it pitches and extends (user saw the wheels lift off first: the leg got its
// end length at once, at 0.6 m/s, while the tunnel tilts and extends slower). Once a second: the leg for where the
// tunnel will be half a second from now (the leg reaches each step quickly, so it is a little ahead, then behind).
static void followLeg(const Pose &g) {
    double t = approach(J->curTilt, g.tilt, TILT_SPEED * 0.5);
    double e2 = approach(J->curE2, g.ext2, J->d->spdExt2 * 0.5), e3 = approach(J->curE3, g.ext3, J->d->spdExt3 * 0.5);
    setL("LEG", legValue((t - 50) / 50 * 15.0, extM2(e2), extM3(e3)));
}
static void nextPhase() { J->seq.phase++; J->seq.steered = false; }

// One step of the docking / undocking sequence (once per second, after mirroring the model's movement).
static void runSequence() {
    if (!J->seq.active) return;
    const Pose &g = J->seq.goal;
    auto reached = [](double cur, double tgt) { return fabs(cur - tgt) < 0.15; };
    if (J->seq.out) {
        switch (J->seq.phase) {
        case 1: if (!steerFirst(g.rot, J->curE2, J->curE3)) break;
            setL("ROT", g.rot);
            if (reached(J->curRot, g.rot)) { nextPhase(); logf_("dock: %s step 2 - turn the head", J->d->id); }
            break;
        case 2: setL("CAB", g.cab);
            if (reached(J->curCab, g.cab)) { nextPhase(); logf_("dock: %s step 3 - extend", J->d->id); }
            break;
        case 3: if (!steerFirst(J->curRot, g.ext2, g.ext3)) break;
            setL("EXT2", g.ext2); setL("EXT3", g.ext3); setL("TILT", g.tilt); setL("TILT_INV", 100 - g.tilt); followLeg(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) {
                setL("LEG", g.leg); J->seq.active = false; J->hoodAt = g_tick + 2; logf_("dock: %s step 4 - canopy", J->d->id);
            }
            break;
        }
    } else {
        switch (J->seq.phase) {
        case 1: if (g_tick >= J->seq.until) { nextPhase(); logf_("undock: %s step 2 - retract", J->d->id); } break;
        case 2: if (!steerFirst(J->curRot, g.ext2, g.ext3)) break;
            setL("EXT2", g.ext2); setL("EXT3", g.ext3); setL("TILT", g.tilt); setL("TILT_INV", 100 - g.tilt); followLeg(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) { setL("LEG", g.leg); nextPhase(); logf_("undock: %s step 3 - head straight", J->d->id); }
            break;
        case 3: setL("CAB", g.cab);
            if (reached(J->curCab, g.cab)) { nextPhase(); logf_("undock: %s step 4 - swing to park", J->d->id); }
            break;
        case 4: if (!steerFirst(g.rot, J->curE2, J->curE3)) break;
            setL("ROT", g.rot);
            if (reached(J->curRot, g.rot)) { J->seq.active = false; J->door = 0; J->right = false; logf_("jetway %s parked (end of undock)", J->d->id); }
            break;
        }
    }
}
static void serviceJw() {
    if (J->servicedAt == g_tick) return;
    J->servicedAt = g_tick;
    updateWheels(1.0);
    runSequence();
    if (J->hoodAt > 0 && g_tick >= J->hoodAt) { J->hoodAt = -1; hoodDown(true); }
}
static void status() {
    logf_("status %s: docked=%d moving=%d door %d | ROT %.1f TILT %.1f EXT %.1f/%.1f CAB %.1f LEG %.1f", J->d->id, J->docked,
          J->seq.active, J->door, getL("ROT"), getL("TILT"), getL("EXT2"), getL("EXT3"), getL("CAB"), getL("LEG"));
}

// Parking, as at EHAM (parkOthers): every jetway is put in its parked pose on the module's first tick (also
// after a reload of the module, when the L:vars still hold the old docked pose), when a flight (re)loads,
// once more 5 s later for objects that load late, and whenever a jetway's READY is 0 (L:vars wiped).
// The model's own XML cannot do it (its housekeeping does not run - seen live).
static double g_reparkAt = -1;
// SNAP: while it is 1 the model shows its targets at once. A parked jetway keeps it on all the time, so it
// never slides into place, however late its model loads (seen: after Build All the models come after the
// module's start-up parking); it is off only while the jetway docks, is docked or undocks.
static void updateSnap() {
    for (int i = 0; i < NJWS; i++) {
        Jw &j = g_jw[i];
        double want = (j.docked || j.seq.active) ? 0 : 1;
        if (getLP(j.d->lv, "SNAP") != want) setLP(j.d->lv, "SNAP", want);
    }
}
static void parkAll(const char *why) {
    for (int i = 0; i < NJWS; i++) { J = &g_jw[i]; parkJw(); }
    updateSnap();
    logf_("parked all %d jetways (%s)", NJWS, why);
}
static void parkWhereNeeded() {
    if (g_tick < 2) { parkAll("module start"); g_reparkAt = g_tick + 5; return; }
    if (g_reparkAt > 0 && g_tick >= g_reparkAt) { g_reparkAt = -1; parkAll("again, for late objects"); return; }
    int n = 0;
    for (int i = 0; i < NJWS; i++) {
        J = &g_jw[i];
        if (getL("READY") != 0 || J->docked || J->seq.active) continue;
        parkJw(); n++;
    }
    updateSnap();
    if (n) logf_("parked %d jetway(s) (READY was 0)", n);
}

// ------------------------------------------------------------- stand detection --
// EDDM's parking spots as the sim has them. The aircraft is at one of our stands when the parking spot
// nearest to it has that stand's number and lies within 80 m of the stand's first jetway (MARS sub-spots
// such as D4A / D4B belong to stand D4). Without parking data: nearest stand within NEAR_M.
enum { DEF_AC = 1, REQ_AC = 1, DEF_OBJ = 2, REQ_OBJ = 2, DEF_AI = 3, REQ_AI = 3, DEF_FAC = 4, REQ_FAC = 4, DEF_PAX = 5, REQ_PAX = 5,
       EV_SIMSTART = 10, EV_TOGGLE = 11, GROUP_KEYS = 1 };
enum { MAX_PARK = 800 };
struct ParkSpot { double lat, lon; float r; int num, stand, code, jwStand; bool foreign; };
// code: parking name (10 GATE, 12.. GATE_A..); jwStand: the stand of our jetway that the sim's jetway list gives this
// spot (-1 none); foreign: the list gives it a jetway that is not ours (an airport add-on's own: the sim drives it)
static ParkSpot g_park[MAX_PARK];
static int g_nPark = 0;
static double g_apLat = 0, g_apLon = 0;
static bool g_parkAsked = false, g_parkOk = false;
static void onFacility(const SIMCONNECT_RECV_FACILITY_DATA *f) {
    if (f->UserRequestId != REQ_FAC) return;
    if (f->Type == SIMCONNECT_FACILITY_DATA_AIRPORT) {
        const double *v = (const double *)&f->Data;
        g_apLat = v[0]; g_apLon = v[1];
    } else if (f->Type == SIMCONNECT_FACILITY_DATA_TAXI_PARKING && g_nPark < MAX_PARK) {
        struct P { int name; unsigned number; float heading, radius, bx, bz; };
        const P *v = (const P *)&f->Data;
        g_park[g_nPark++] = {v->bz, v->bx, v->radius, (int)v->number, -1, v->name, -1, false};
    }
}
// EDDM stand names are the sim's parking names: "203" (GATE 203) or "A217" (GATE_A 217): letter (or none) + number.
static int standNum(const char *name) { while (*name && (*name < '0' || *name > '9')) name++; return atoi(name); }
static int standCode(const char *name) { return (name[0] >= 'A' ? name[0] * 1000 : 0) + standNum(name); }   // app: 65113 = A113
static void requestJetways();
static void onFacilityEnd() {
    if (g_apLat == 0 && g_apLon == 0) { logf_("parking spots: no airport data - using the jetway distance"); return; }
    int matched = 0;
    for (int k = 0; k < g_nPark; k++) {
        double n = g_park[k].lat, e = g_park[k].lon;
        g_park[k].lat = g_apLat + n / 111320.0;
        g_park[k].lon = g_apLon + e / (111320.0 * cos(g_apLat * D2R));
        // the stand with this number within 80 m: the one with the spot's letter (spot A318 -> stand A318, not B318),
        // else the nearest (a spot without a stand of its letter, e.g. zparking's 318 for stands A318 / B318)
        int bestI = -1;
        double bestD = 80;
        bool bestExact = false;
        for (int i = 0; i < NSTANDS; i++) {
            if (standNum(STANDS[i].name) != g_park[k].num || STANDS[i].single == 2) continue;   // zparking's own: by its jetway only
            double d = hypot((g_park[k].lat - STANDS[i].lat) * 111320.0, (g_park[k].lon - STANDS[i].lon) * 111320.0 * cos(g_apLat * D2R));
            const char *nm = STANDS[i].name;
            bool exact = (nm[0] >= 'A' && nm[0] <= 'Z') ? g_park[k].code == 12 + nm[0] - 'A' : g_park[k].code == 10;
            if (d >= 80 || (bestExact && !exact)) continue;
            if ((exact && !bestExact) || d < bestD) { bestI = i; bestD = d; bestExact = exact; }
        }
        if (bestI >= 0) { g_park[k].stand = bestI; matched++; }
    }
    g_parkOk = matched >= 1;
    logf_("parking spots: %d at EDDM, %d belong to our %d stand(s)", g_nPark, matched, NSTANDS);
    requestJetways();   // which spot each sim jetway serves (spotFromJetway)
}
static void requestParking() {
    g_parkAsked = true; g_nPark = 0; g_apLat = g_apLon = 0;
    SimConnect_RequestFacilityData(g_sim, DEF_FAC, REQ_FAC, "EDDM", "");
}
// Single stands (installer option, as EHAM 1.2): only driven when their jetway object is really in the sim.
static bool standOn(int i) { return !STANDS[i].single || g_jw[STANDS[i].first].found; }
static double g_lastScan = -1e9;   // last object scan (tick)
static void findObjects();
static int standAt(double lat, double lon) {
    if (g_parkOk) {
        // the spot the aircraft is most inside of, relative to its size: an A380 on zparking's 318 (radius 40 m) is
        // 19 m from the centre of the small A318 next to it (radius 18 m) - nearest centre took A318 (user saw it)
        int bestK = -1;
        double best = 1e9, bestQ = 1e9, c = cos(lat * D2R);
        for (int k = 0; k < g_nPark; k++) {
            double d = hypot((g_park[k].lat - lat) * 111320.0, (g_park[k].lon - lon) * 111320.0 * c);
            double q = d / fmax(10.0, g_park[k].r);
            if (q < bestQ) { bestQ = q; best = d; bestK = k; }
        }
        static int s_lastK = -2;
        if (bestK != s_lastK && lat == g_ac.lat) {
            s_lastK = bestK;
            if (bestK >= 0) logf_("nearest parking spot: number %d (name code %d), %.1f m away (radius %.1f), %s", g_park[bestK].num, g_park[bestK].code, best, g_park[bestK].r,
                                  g_park[bestK].stand >= 0 ? STANDS[g_park[bestK].stand].name : "not one of our stands");
        }
        if (bestK < 0) return -1;
        const ParkSpot &ps = g_park[bestK];
        int st = ps.jwStand >= 0 ? ps.jwStand : (ps.foreign ? -1 : ps.stand);
        // 10 m more to leave the stand the aircraft is at than to arrive (user at B318, 24 m from the spot's centre
        // against 25: "left stand" 2 s after docking, from the position's jitter)
        if (best > fmax(25.0, ps.r) + (st >= 0 && st == g_stand && lat == g_ac.lat ? 10.0 : 0.0)) return -1;
        // a single stand whose jetway the object scan (every 60 s) has not seen yet: scan now (user slewed from
        // stand to stand within seconds and got "park at a multi-jetway stand" at 301, 317, 318)
        if (st >= 0 && !standOn(st) && lat == g_ac.lat && g_tick - g_lastScan >= 3) { g_lastScan = g_tick; findObjects(); }
        return st >= 0 && standOn(st) ? st : -1;
    }
    int best = -1;
    double bestD = cfg("NEAR_M");
    for (int i = 0; i < NSTANDS; i++) {
        if (!standOn(i)) continue;
        double d = hypot((lat - STANDS[i].lat) * 111320.0, (lon - STANDS[i].lon) * 111320.0 * cos(lat * D2R));
        if (d < bestD) { bestD = d; best = i; }
    }
    return best;
}

// Where our jetway objects really are (title scan): lat/lon/heading from the sim.
static bool g_verboseJw = false;   // 'jetways' command: list the sim jetways and jetway objects near the stand
struct ObjData { char title[256]; double lat, lon, hdg; };
static void findObjects() { SimConnect_RequestDataOnSimObjectType(g_sim, REQ_OBJ, DEF_OBJ, 2000, SIMCONNECT_SIMOBJECT_TYPE_ALL); }
static void onObject(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *d) {
    const ObjData *o = (const ObjData *)&d->dwData;
    char t[64];
    strncpy(t, o->title, 63); t[63] = 0;
    for (char *c = t; *c; c++) if (*c >= 'A' && *c <= 'Z') *c += 32;
    if (g_verboseJw && g_stand >= 0 && (strstr(t, "jetway") || !strncmp(t, "mujw_", 5))) {
        double dn = (o->lat - STANDS[g_stand].lat) * 111320.0, de = (o->lon - STANDS[g_stand].lon) * 111320.0 * cos(o->lat * D2R);
        if (hypot(de, dn) < 80) logf_("  object %s at %.7f, %.7f hdg %.2f (%.1f m from the stand's first jetway)", o->title, o->lat, o->lon, o->hdg, hypot(de, dn));
    }
    if (!strncmp(t, "mujw_", 5))
        for (int i = 0; i < NJWS; i++) {
            Jw &j = g_jw[i];
            if (strcmp(t, j.d->title)) continue;
            double dn = (o->lat - j.d->lat) * 111320.0, de = (o->lon - j.d->lon) * 111320.0 * cos(o->lat * D2R);
            if (!j.found) logf_("found jetway %s: %.2f m E, %.2f m N of its record/placement; heading %.2f (configured %.2f)",
                                j.d->id, de, dn, o->hdg, j.d->hdg);
            j.lat = o->lat; j.lon = o->lon; j.hdg = o->hdg; j.found = true;
        }
    if (d->dwentrynumber >= d->dwoutof) g_verboseJw = false;
    if (d->dwentrynumber >= d->dwoutof && g_stand >= 0)
        for (int k = 0; k < g_n; k++) if (!g_sj[k]->found) logf_("jetway %s is not in the sim's object list - using the configured spot", g_sj[k]->d->id);
}

// ---------------------------------------------------------------- AI traffic --
// Option "Jetways for AI traffic" (from EHAM): the sim cannot move our jetways (they are code-driven
// models), so neither the sim nor BeyondATC can dock them for AI aircraft. Every AI_SCAN_S the module
// asks for the aircraft around; an AI aircraft belongs to one of our stands when its nearest parking spot
// is that stand's (MARS sub-spots included). After AI_DELAY_S standing still (or at once when BeyondATC /
// the sim requests the stand's jetway) the stand's jetways dock to its doors with the same plan as for
// the user; they retract on beacon on, when it moves, or when it is gone.
struct AiStand { bool init; DWORD obj; double stillSince, lastSeen; bool done, req; Ac ac; AiData d; };
static AiStand g_aiSt[NSTANDS];
static DWORD g_aiSeenObj[NSTANDS];
static double g_aiSeenDist[NSTANDS];
static AiData g_aiSeen[NSTANDS];
static int g_aiJwStatus[NJWS];
static bool g_aiOnPrev = false;
template <class F> static void aiWith(int i, F f) {   // run f(jetways, n) with the docking code pointed at stand i's AI aircraft
    AiStand &a = g_aiSt[i];
    const StandDef &st = STANDS[i];
    Jw *sj[MAXJW];
    int n = st.n > MAXJW ? MAXJW : st.n;
    for (int k = 0; k < n; k++) sj[k] = &g_jw[st.first + k];
    Jw *keepJ = J;
    Ac keepAc = g_ac;
    g_ai = &a.d; g_ac = a.ac;
    f(sj, n);
    g_ai = nullptr; g_ac = keepAc; J = keepJ;
}
static void aiDock(int i) {
    logf_("AI at %s: %s (%s) - docking", STANDS[i].name, g_aiSt[i].d.model, g_aiSt[i].d.title);
    aiWith(i, [&](Jw **sj, int n) { dockJw(sj, n); });
}
static void aiUndock(int i, const char *why) {
    bool b = false;
    aiWith(i, [&](Jw **sj, int n) { b = busy(sj, n); if (b) undockJw(sj, n); });
    if (b) logf_("AI at %s: %s - retracting", STANDS[i].name, why);
}
static void aiInit(int i) {
    AiStand &a = g_aiSt[i];
    memset(&a, 0, sizeof a);
    a.init = true; a.stillSince = -1;
}
static void aiReset() { for (int i = 0; i < NSTANDS; i++) { g_aiSt[i].init = false; g_aiSt[i].obj = 0; } }
// A sim jetway record of one of our stands left its rest state: BeyondATC or the sim asked for that jetway.
static void aiJetwayRecord(const SIMCONNECT_JETWAY_DATA &j) {
    for (int k = 0; k < NJWS; k++) {
        if (!JWS[k].record) continue;
        double dn = (j.Lla.Latitude - JWS[k].lat) * 111320.0, de = (j.Lla.Longitude - JWS[k].lon) * 111320.0 * cos(j.Lla.Latitude * D2R);
        if (hypot(de, dn) > 3) continue;
        int prev = g_aiJwStatus[k];
        g_aiJwStatus[k] = j.Status;
        int i = -1;
        for (int s2 = 0; s2 < NSTANDS && i < 0; s2++) if (k >= STANDS[s2].first && k < STANDS[s2].first + STANDS[s2].n) i = s2;   // its own stand (not a combined one)
        if (i < 0 || i == g_stand || j.Status == prev) return;
        logf_("AI at %s: sim jetway %s status %d -> %d", STANDS[i].name, JWS[k].id, prev, j.Status);
        if (prev == 0 && j.Status != 0) {
            AiStand &a = g_aiSt[i];
            if (!a.init) aiInit(i);
            a.req = true;
            if (a.obj && !a.done) { a.done = true; logf_("AI at %s: jetway requested - docking now", STANDS[i].name); aiDock(i); }
        }
        return;
    }
}
static void onAi(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *r) {
    const AiData *o = (const AiData *)&r->dwData;
    if (fabs(o->lat - g_ac.lat) * 111320.0 < 1 && fabs(o->lon - g_ac.lon) * 68000.0 < 1) o = nullptr;   // the user's aircraft
    if (o) {
        int best = standAt(o->lat, o->lon);
        if (best >= 0) {
            double d = hypot((o->lat - STANDS[best].lat) * 111320.0, (o->lon - STANDS[best].lon) * 111320.0 * cos(o->lat * D2R));
            if (d < g_aiSeenDist[best]) { g_aiSeenDist[best] = d; g_aiSeenObj[best] = r->dwObjectID; g_aiSeen[best] = *o; }
        }
    }
    if (r->dwentrynumber < r->dwoutof) return;
    for (int i = 0; i < NSTANDS; i++) {   // last one of the list: update every stand
        if (i == g_stand) continue;
        AiStand &a = g_aiSt[i];
        if (!g_aiSeenObj[i]) {
            if (a.init && a.obj) { aiUndock(i, "aircraft gone"); a.obj = 0; }
            continue;
        }
        if (!a.init) aiInit(i);
        if (a.obj != g_aiSeenObj[i]) {
            if (a.obj) aiUndock(i, "another aircraft");
            a.obj = g_aiSeenObj[i]; a.stillSince = -1; a.done = false;
            logf_("AI at %s: aircraft %lu (%s)", STANDS[i].name, a.obj, g_aiSeen[i].title);
        }
        a.d = g_aiSeen[i]; a.lastSeen = g_tick;
        a.ac = {a.d.lat, a.d.lon, a.d.hdg, a.d.agl * FT};
        bool still = a.d.gs < 0.5 && a.d.ground >= 1, beacon = a.d.beacon >= 1;
        if (!still) a.stillSince = -1; else if (a.stillSince < 0) a.stillSince = g_tick;
        bool b = false;
        aiWith(i, [&](Jw **sj, int n) { b = busy(sj, n); });
        if (b && (beacon || a.d.gs > 1)) aiUndock(i, beacon ? "beacon on" : "aircraft moving");
        else if (!a.done && a.req && still) { a.done = true; logf_("AI at %s: jetway requested - docking now", STANDS[i].name); aiDock(i); }
        else if (!a.done && still && !beacon && g_tick - a.stillSince >= cfg("AI_DELAY_S")) { a.done = true; aiDock(i); }
    }
}
static void serviceJw();
static void requestJetways();
// Every second: move the AI stands' jetways; every AI_SCAN_S: ask the sim for the aircraft around.
static void aiTick(bool nearEddm) {
    bool on = getA("AI") >= 1;
    long scan = (long)fmax(2, cfg("AI_SCAN_S"));
    if (on != g_aiOnPrev) logf_("AI traffic jetways: %s (EFB)", on ? "on" : "off");
    g_aiOnPrev = on;
    for (int i = 0; i < NSTANDS; i++) {
        AiStand &a = g_aiSt[i];
        if (!a.init) continue;
        if (i == g_stand) { a.init = false; a.obj = 0; continue; }   // the user's stand: the normal code owns it now
        if (a.obj && (!on || !nearEddm || g_tick - a.lastSeen > 3 * scan)) { aiUndock(i, !on ? "option switched off" : "no longer listed"); a.obj = 0; }
        aiWith(i, [&](Jw **sj, int n) { for (int k = 0; k < n; k++) { J = sj[k]; serviceJw(); } });
    }
    if (on && nearEddm && ((long)g_tick % scan) == 0) {
        for (int i = 0; i < NSTANDS; i++) { g_aiSeenObj[i] = 0; g_aiSeenDist[i] = 1e9; }
        SimConnect_RequestDataOnSimObjectType(g_sim, REQ_AI, DEF_AI, (DWORD)cfg("AI_RANGE_M"), SIMCONNECT_SIMOBJECT_TYPE_AIRCRAFT);
    }
    if (on && nearEddm && ((long)g_tick % scan) == scan / 2 && g_stand < 0) requestJetways();   // jetway requests (BeyondATC / sim)
}

// The stand's R1 jetway, when its own stand is ours (a single stand: installer option, object seen in the sim).
// Checked every second: after a flight loads at the stand the object list comes a few seconds later.
static Jw *r1For(int i) {
    int k = STANDS[i].r1;
    if (k < 0) return nullptr;
    for (int s2 = 0; s2 < NSTANDS; s2++)
        if (k >= STANDS[s2].first && k < STANDS[s2].first + STANDS[s2].n && standOn(s2)) return &g_jw[k];
    return nullptr;
}
static void selectStand(int i) {
    const StandDef &st = STANDS[i];
    g_n = st.n > MAXJW ? MAXJW : st.n;
    for (int k = 0; k < g_n; k++) g_sj[k] = &g_jw[st.first + k];
    sortStandJw();
    logf_("aircraft at stand %s: %d jetways (front to back:%s%s %s%s %s)", st.name, g_n, "", g_sj[0]->d->id,
          g_n > 1 ? g_sj[1]->d->id : "", g_n > 2 ? " " : "", g_n > 2 ? g_sj[2]->d->id : "");
    g_r1 = r1For(i);
    if (st.r1 >= 0) logf_("  R1 jetway for an A380: %s%s", JWS[st.r1].id, g_r1 ? "" : " - not seen in the sim yet (or single-stand option off)");
    findObjects();
}

// ------------------------------------------------------------------- triggers --
static double g_arriveSince = -1;
static bool g_arrived = false, g_hasMoved = false;
static int g_gsxPrevB = 0, g_gsxPrevD = 0, g_gsxPrevDep = 0, g_prevBeacon = -1;
static volatile int g_toggleReq = 0;   // TOGGLE_JETWAY seen (key handler and SimConnect event)
static double g_lastToggle = -100;
static double g_busAsked = -1e9, g_busSummon = -1e9, g_gsxDockAt = -1;   // GSX talks to us on the CommBus (see "GSX passengers")
static bool gsxTalks() { return g_tick - g_busAsked < 1800; }
// GSX's jetway button and the sim's jetway key send TOGGLE_JETWAY. GSX always sees the sim jetway at rest
// (the model is ours), so its command nearly always means "connect" - it sends it again when boarding starts.
// Only retract when jetways are docked and no GSX boarding / deboarding is going on.
static void handleToggle(const char *src) {
    if (g_tick - g_lastToggle < 5) return;
    g_lastToggle = g_tick;
    if (g_tick - g_busSummon < 15) { logf_("%s: ignored, GSX operates the jetways itself", src); return; }   // as EHAM / EDDF
    int b = (int)calc("(L:FSDT_GSX_BOARDING_STATE, number)"), d = (int)calc("(L:FSDT_GSX_DEBOARDING_STATE, number)");
    bool paxBusy = b == 4 || b == 5 || d == 4 || d == 5;
    if (anyDocked() && !paxBusy) { logf_("%s: jetway request with jetways docked - retracting", src); undockAll(); }
    else { logf_("%s: jetway request - docking%s", src, paxBusy ? " (GSX boarding/deboarding)" : ""); dockAll(); }
}
static void autoDock() {
    double gs = aVar("GROUND VELOCITY", -1, "knots");
    bool brake = aVar("BRAKE PARKING POSITION", -1, "bool") >= 1, engines = false;
    for (int e = 1; e <= 4; e++) if (aVar("GENERAL ENG COMBUSTION", e, "bool") >= 1) engines = true;
    int beacon = aVar("LIGHT BEACON", -1, "bool") >= 1 ? 1 : 0;
    int b = (int)calc("(L:FSDT_GSX_BOARDING_STATE, number)"), d = (int)calc("(L:FSDT_GSX_DEBOARDING_STATE, number)");
    int dep = (int)calc("(L:FSDT_GSX_DEPARTURE_STATE, number)");
    if (gs > 3) g_hasMoved = true;
    if (b != g_gsxPrevB || d != g_gsxPrevD || dep != g_gsxPrevDep || beacon != g_prevBeacon)
        logf_("state: GSX boarding %d deboarding %d departure %d | beacon %d brake %d engines %d moved %d", b, d, dep, beacon, brake, engines, g_hasMoved);
    bool settled = g_hasMoved && gs < 0.5 && brake && !engines && !beacon;
    if (!settled) { g_arriveSince = -1; g_arrived = false; }
    else if (g_arriveSince < 0) g_arriveSince = g_tick;
    if (cfg("AUTO") >= 1) {
        const char *why = nullptr;
        if (settled && !g_arrived && g_tick - g_arriveSince >= cfg("ARRIVE_DELAY_S")) { g_arrived = true; why = "parked with engines off"; }
        const char *pax = nullptr;
        if ((b == 4 || b == 5) && !(g_gsxPrevB == 4 || g_gsxPrevB == 5)) pax = "GSX boarding";
        if ((d == 4 || d == 5) && !(g_gsxPrevD == 4 || g_gsxPrevD == 5)) pax = "GSX deboarding";
        // a GSX that talks to us (busJetways) sends the jetways itself, with its passengers: dock only if it has not after 20 s
        if (pax && gsxTalks()) { if (!anyDocked()) g_gsxDockAt = g_tick + 20; }
        else if (pax) why = pax;
        if (g_gsxDockAt > 0 && g_tick >= g_gsxDockAt) {
            g_gsxDockAt = -1;
            if (b == 4 || b == 5 || d == 4 || d == 5) why = "GSX boarding / deboarding, and GSX did not send the jetways";
        }
        if (why && gs < 0.5 && !anyDocked()) { logf_("auto: %s - docking", why); dockAll(); }
    }
    const char *out = nullptr;
    if (beacon && g_prevBeacon == 0) out = "beacon on";
    if (dep >= 4 && g_gsxPrevDep < 4) out = "GSX departure requested";
    if (gs > 2) out = "aircraft moving";
    if (out && anyDocked()) { logf_("%s - retracting", out); undockAll(); }
    g_gsxPrevB = b; g_gsxPrevD = d; g_gsxPrevDep = dep; g_prevBeacon = beacon;
}

// --------------------------------------------------------- GSX passengers --
// GSX 4.1+ walks its passengers through jetways that answer on the sim's CommBus with the jetway interface
// iniBuilds introduced (the same messages as in EHAM 2.0's module, jw2.cpp; written from the message contents
// in GSX's own log, not from anyone's code; ported from EDDF Jetways 2.x, asjw.cpp):
//   GSX asks JetwayVersionNumberRequest, AircraftDoorCountRequest and JetwayDataRequest; we answer with
//   JetwayVersionNumber, DoorDataResponse and JetwayDataResponse (the jetways at the user's stand only, index =
//   app order: front to back). JetwaySummonRequest {"jetway_index","target_index"} docks that jetway to that
//   interactive point; for a docked jetway it means "go back". Every step is reported with JetwayAnimUpdate
//   (0 parked, 1-5 moving, 6 docked). A docked jetway's "path" is the line the passengers walk, in the
//   aircraft's own frame, feet: x right, y up, z forward, from the rotunda to the door. GSX moves the whole path
//   so it ends at the exit height in the aircraft's gsx.cfg: only the heights along the way matter.
//   GSX only asks while L:INI_JETWAYS_ENABLED is 1.
static const char *GSX_IF_VERSION = "1.0.5";   // the interface version GSX knows as supported
static char g_bus[6000];
static int g_busLen = 0;
static int g_busStage[MAXJW] = {-1, -1, -1};
static void busPut(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(g_bus + g_busLen, sizeof g_bus - g_busLen, fmt, ap);
    va_end(ap);
    if (n > 0) g_busLen += n;
    if (g_busLen >= (int)sizeof g_bus) g_busLen = sizeof g_bus - 1;
}
static void busCall(const char *event, const char *text) {
    if (!fsCommBusCall(event, text, (unsigned)strlen(text), FsCommBusBroadcast_Default)) logf_("GSX: sending %s failed", event);
}
static int busStageOf(const Jw &j) {
    if (j.seq.active) return j.seq.out ? 1 + j.seq.phase : 6 - j.seq.phase;   // out 2, 3, 4; back 5, 4, 3, 2
    return j.docked ? (j.hoodAt < 0 ? 6 : 5) : 0;
}
// The rotunda's floor below the tilt pivot (m): sim-wings' jetways have the pivot at floor height (h1 5.17 m; the
// GSX profile's floor for them is 5.22 m).
static double floorBelowPivot(const Jw &) { return 0.0; }
// The way the passengers walk: from the rotunda through the tunnel to the cab and out to the door point itself.
// The floor runs straight from the rotunda's floor up (or down) to the door sill, where the cab meets it.
// g_paxUp: the passengers' way this much higher (m). GSX places them by the aircraft's height above the ground, which
// is not measured at the same point for every aircraft, so they can walk a little in (or above) the floor. While
// they walk in a docked tunnel their real height is compared with the floor, and the way is corrected (as at EHAM).
static double g_paxUp = 0;
struct PaxLine { double tun, total, f0, f1, p0, L, tilt; };   // the tunnel as docked; floors above the ground
static PaxLine paxLine(const Jw &j) {
    const Geom &g = j.d->g;
    Jw *keep = J;
    J = (Jw *)&j;
    const Pose &p = j.seq.goal;   // docked: the pose it was sent to
    double tun = (tunnelAtRest() - (p.rot - 50) * 3.6 * cfg("ROT_SIGN")) * D2R, tilt = (p.tilt - 50) / 50 * 15 * D2R;
    double L = g.pivX + extM2(p.ext2) + extM3(p.ext3);   // tilt pivot to cab pivot
    J = keep;
    double noseUp = -aVar("PLANE PITCH DEGREES", -1, "degrees");
    double dy = aVar("INTERACTIVE POINT POSY", j.hoodPoint, "feet"), dz = aVar("INTERACTIVE POINT POSZ", j.hoodPoint, "feet");
    return {tun, g.p0 + L * cos(tilt) + g.cabFwd, g.h1 - floorBelowPivot(j), g_ac.agl + dy * FT + dz * FT * sin(noseUp * D2R), g.p0, L, tilt};
}
static double paxFloor(const PaxLine &t, double s) { return t.f0 + (t.f1 - t.f0) * clamp(s / t.total, 0, 1); }
static void busPath(const Jw &j) {
    PaxLine t = paxLine(j);
    double tun = t.tun, tilt = t.tilt, L = t.L;
    const Geom &g = j.d->g;
    double jn = (j.lat - g_ac.lat) * 111320.0, je = (j.lon - g_ac.lon) * 111320.0 * cos(j.lat * D2R);
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    double noseUp = -aVar("PLANE PITCH DEGREES", -1, "degrees");
    double dx = aVar("INTERACTIVE POINT POSX", j.hoodPoint, "feet"), dy = aVar("INTERACTIVE POINT POSY", j.hoodPoint, "feet");
    double dz = aVar("INTERACTIVE POINT POSZ", j.hoodPoint, "feet");
    double up0 = g_paxUp - g_ac.agl - dz * FT * sin(noseUp * D2R);   // height above the ground -> the aircraft's frame
    double f0 = t.f0;
    auto node = [&](double s, double side, double floor) {   // s metres along the tunnel from the rotunda, side: to its right
        double e = sin(tun) * s + cos(tun) * side, n = cos(tun) * s - sin(tun) * side;
        double E = je + e, N = jn + n;
        busPut("{\"x\":%.4f,\"y\":%.4f,\"z\":%.4f},", (E * fn - N * fe) / FT, (floor + up0) / FT, (E * fe + N * fn) / FT);
    };
    auto floorAt = [&](double s) { return paxFloor(t, s); };
    node(0, 0, f0);
    const double at[3] = {g.p0 + 0.7, g.p0 + L * cos(tilt) / 2, g.p0 + (L - 0.3) * cos(tilt)};
    for (double a : at) node(a, 0, floorAt(a));
    busPut("{\"x\":%.4f,\"y\":%.4f,\"z\":%.4f}", dx, dy, dz);
}
static void busJetways() {
    Jw *keep = J;
    bool qWas = g_quiet;
    g_quiet = true;
    int planPt[MAXJW], planAlt[MAXJW];
    for (int k = 0; k < MAXJW; k++) planPt[k] = planAlt[k] = -1;
    if (g_stand >= 0 && g_n && !busy(g_sj, g_n)) {   // what we would do ourselves now
        g_dry = true; dockJw(g_sj, g_n); g_dry = false;
        for (int k = 0; k < g_n; k++) { planPt[k] = g_dryPoint[k]; planAlt[k] = g_dryAlt[k]; }
    } else if (g_stand >= 0 && g_n) {   // some are out: plan the parked ones with those left alone
        g_dry = true; dockJw(g_sj, g_n); g_dry = false;
        for (int k = 0; k < g_n; k++) { planPt[k] = g_dryPoint[k]; planAlt[k] = g_dryAlt[k]; }
        for (int k = 0; k < g_n; k++) for (int m = 0; m < g_n; m++)
            if (m != k && (g_sj[m]->docked || (g_sj[m]->seq.active && g_sj[m]->seq.out)) && planPt[k] == g_sj[m]->hoodPoint) planPt[k] = -1;
    }
    g_busLen = 0;
    busPut("{\"jetway_data\":[");
    for (int k = 0; g_stand >= 0 && k < g_n; k++) {
        Jw &j = *g_sj[k];
        J = &j;
        Door d[16];
        int n = readDoors(g_ac, d, 16, false), stage = busStageOf(j);
        bool out = j.docked || (j.seq.active && j.seq.out);
        int door = out ? j.hoodPoint : planPt[k], alt = out ? -1 : planAlt[k];
        if (!out && door < 0) { door = alt; alt = -1; }
        int near = -1;
        double best = 1e9;
        for (int i = 0; i < n; i++) if (hypot(d[i].e, d[i].n) < best) { best = hypot(d[i].e, d[i].n); near = d[i].idx; }
        for (int i = 0; i < n; i++) if (d[i].idx == door) { best = hypot(d[i].e, d[i].n); near = door; }
        busPut("%s{\"index\":%d,\"nearest_door_idx\":%d,\"is_default_jetway\":false,\"anim_stage\":%d,\"connected_door_interactive_point\":%d,"
               "\"nearest_door_dist_ft\":%.3f,\"path\":[", k ? "," : "", k, near, stage, out ? door : -1, near < 0 ? 0.0 : best / FT);
        if (stage == 6) busPath(j);
        busPut("],\"reachable_door_idxs\":[");
        if (door >= 0) busPut("%d", door);
        if (alt >= 0) busPut(",%d", alt);
        busPut("]}");
    }
    busPut("]}");
    g_quiet = qWas;
    J = keep;
    busCall("JetwayDataResponse", g_bus);
    static unsigned s_prev = 0;
    unsigned h = 0;
    for (const char *c = g_bus; *c; c++) h = h * 31 + (unsigned char)*c;
    if (h != s_prev) for (int i = 0; i < g_busLen; i += 500) logf_("GSX: %s%.500s", i ? "    " : "jetways ", g_bus + i);
    s_prev = h;
}
static void busDoors() {
    g_busLen = 0;
    busPut("{\"door_data\":[");
    bool first = true;
    for (int i = 0; i < 16; i++) {
        double x = aVar("INTERACTIVE POINT POSX", i, "feet"), y = aVar("INTERACTIVE POINT POSY", i, "feet"), z = aVar("INTERACTIVE POINT POSZ", i, "feet");
        if (x == 0 && y == 0 && z == 0) continue;
        busPut("%s{\"interactive_point\":%d,\"type\":%d,\"open_pct\":%.4f,\"pos_x\":%.4f,\"pos_y\":%.4f,\"pos_z\":%.4f,\"p\":0.0,\"b\":0.0,\"h\":%.1f}",
               first ? "" : ",", i, (int)aVar("INTERACTIVE POINT TYPE", i, "number"), aVar("INTERACTIVE POINT OPEN", i, "percent over 100"), x, y, z,
               aVar("INTERACTIVE POINT HEADING", i, "degrees"));
        first = false;
    }
    busPut("]}");
    busCall("DoorDataResponse", g_bus);
}
static void busStages() {   // tell GSX about every step a jetway made
    for (int k = 0; k < MAXJW; k++) {
        int st = g_stand >= 0 && k < g_n ? busStageOf(*g_sj[k]) : -1;
        if (st == g_busStage[k]) continue;
        bool first = g_busStage[k] < 0;
        g_busStage[k] = st;
        if (st < 0 || (first && st == 0)) continue;
        char t[64];
        snprintf(t, sizeof t, "{\"jetway_index\":%d,\"anim_stage\":%d}", k, st);
        busCall("JetwayAnimUpdate", t);
    }
}
static bool busNumber(const char *buf, const char *key, int &v) {   // "key": 12
    const char *p = strstr(buf, key);
    if (!p || !(p = strchr(p, ':'))) return false;
    return sscanf(p + 1, " %d", &v) == 1;
}
static void onBusAsk(const char *, unsigned, void *what) {
    g_busAsked = g_tick;
    switch ((int)(size_t)what) {
    case 0: busCall("JetwayVersionNumber", GSX_IF_VERSION); break;
    case 1: busDoors(); break;
    case 2: busJetways(); break;
    }
}
static void onBusSummon(const char *buf, unsigned size, void *) {
    char t[200];
    unsigned n = buf && size < sizeof t ? size : (buf ? sizeof t - 1 : 0);
    if (n) memcpy(t, buf, n);
    t[n] = 0;
    int k = -1, door = -1;
    if (!busNumber(t, "\"jetway_index\"", k) || k < 0 || g_stand < 0 || k >= g_n) { logf_("GSX: request not for us: %s", t); return; }
    busNumber(t, "\"target_index\"", door);
    g_busAsked = g_busSummon = g_tick;
    g_gsxDockAt = -1;
    Jw *keep = J;
    J = g_sj[k];
    logf_("GSX: jetway %s asked to door point %d (now %s)", J->d->id, door, J->seq.active ? "moving" : J->docked ? "docked" : "parked");
    if (J->seq.active || (J->docked && J->hoodAt >= 0)) logf_("GSX: it is moving - request ignored");   // e.g. we already started it ourselves
    else if (J->docked) undock();
    else {
        Jw *me = J;
        g_forceK = k; g_forcePoint = door; g_onlyK = k;
        dockJw(g_sj, g_n);
        g_forceK = g_forcePoint = g_onlyK = -1;
        if (!me->docked) {   // out of reach, or that door is taken
            char m[160];
            snprintf(m, sizeof m, "{\"level\":\"error\",\"message\":\"{jetway} cannot dock to {door}\",\"meta\":{\"jetway_index\":%d,\"target_index\":%d}}", k, door);
            busCall("JetwayNotification", m);
        }
    }
    J = keep;
    busStages();
}
static void busInit() {
    bool ok = fsCommBusRegister("JetwayVersionNumberRequest", onBusAsk, (void *)0);
    ok = fsCommBusRegister("AircraftDoorCountRequest", onBusAsk, (void *)1) && ok;
    ok = fsCommBusRegister("JetwayDataRequest", onBusAsk, (void *)2) && ok;
    ok = fsCommBusRegister("JetwaySummonRequest", onBusSummon, nullptr) && ok;
    if (!ok) logf_("GSX: could not register for the jetway messages - GSX boards without visible passengers");
}
// Every second, near EDDM: the L:vars by which GSX finds us (something resets them now and then - EHAM).
// Switched off once when the aircraft leaves, so an airport with its own system (KORD, LOWW) is not disturbed.
// GSX's passengers in our docked tunnels: their height above the ground against the floor there
enum { PAX_MAX = 24 };
static double g_paxDiff[PAX_MAX];
static int g_paxN = 0;
static bool g_paxDone = false;
static void onPax(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *d) {
    struct P { char title[256]; double lat, lon, agl; };
    const P *o = (const P *)&d->dwData;
    if (!d->dwoutof || g_paxDone || g_paxN >= PAX_MAX || strncmp(o->title, "FSDT_Passenger", 14)) return;
    for (int k = 0; g_stand >= 0 && k < g_n; k++) {
        const Jw &j = *g_sj[k];
        if (busStageOf(j) != 6 || j.hoodPoint < 0) continue;
        PaxLine t = paxLine(j);
        double e = (o->lon - j.lon) * 111320.0 * cos(j.lat * D2R), n = (o->lat - j.lat) * 111320.0;
        double s = e * sin(t.tun) + n * cos(t.tun), side = e * cos(t.tun) - n * sin(t.tun);
        double diff = o->agl - paxFloor(t, s);
        if (s > t.p0 + 1 && s < t.total - 2 && fabs(side) < 0.8 && fabs(diff) < 1.5) { g_paxDiff[g_paxN++] = diff; return; }
    }
}
static void busPaxHeight() {
    static double s_asked = -100;
    bool docked = false;
    for (int k = 0; g_stand >= 0 && k < g_n; k++) if (busStageOf(*g_sj[k]) == 6) docked = true;
    if (!docked) { g_paxDone = false; g_paxN = 0; return; }
    int b = (int)calc("(L:FSDT_GSX_BOARDING_STATE, number)"), d = (int)calc("(L:FSDT_GSX_DEBOARDING_STATE, number)");
    if (g_paxDone || !(b == 4 || b == 5 || d == 4 || d == 5)) return;
    if (g_paxN >= 6) {
        double *v = g_paxDiff;
        for (int i = 1; i < g_paxN; i++) for (int m = i; m > 0 && v[m] < v[m - 1]; m--) { double x = v[m]; v[m] = v[m - 1]; v[m - 1] = x; }
        double diff = v[g_paxN / 2];
        g_paxDone = true;
        logf_("GSX: passengers walk %.2f m above the floor (%d seen)%s", diff, g_paxN, fabs(diff) < 0.03 ? "" : " - way corrected");
        if (fabs(diff) >= 0.03) { g_paxUp = fmax(-1.5, fmin(1.5, g_paxUp - diff)); busJetways(); }
        return;
    }
    if (g_tick - s_asked >= 3) { s_asked = g_tick; SimConnect_RequestDataOnSimObjectType(g_sim, REQ_PAX, DEF_PAX, 120, SIMCONNECT_SIMOBJECT_TYPE_ALL); }
}
static void busTick(bool inRange) {
    static bool s_on = false;
    if (!inRange) { if (s_on) { setLP("INI_", "JETWAYS_ENABLED", 0); setLP("INI_", "JETWAYS_READY", 0); setLP("INI_", "JETWAYS_READY_STATE", 0); s_on = false; } return; }
    double ready = g_stand >= 0 && g_n ? 3 : 0;   // 3 = the jetways at the stand are known
    if (calc("(L:INI_JETWAYS_ENABLED, number)") != 1) { setLP("INI_", "JETWAYS_ENABLED", 1); if (s_on) logf_("GSX: L:INI_JETWAYS_ENABLED was reset - set again"); }
    if (calc("(L:INI_JETWAYS_READY_STATE, number)") != ready) { setLP("INI_", "JETWAYS_READY_STATE", ready); setLP("INI_", "JETWAYS_READY", ready > 0); }
    s_on = true;
    busStages();
    busPaxHeight();
}

// ------------------------------------------------------------------- commands --
static long g_cmdSeq = 0;
static void requestJetways() { SimConnect_RequestJetwayData(g_sim, "EDDM", 0, nullptr); }
static void readCommands() {
    FILE *f = fopen("\\work\\cmd.txt", "r");
    if (!f) return;
    char line[160];
    long seq = -1;
    if (fgets(line, sizeof line, f)) sscanf(line, "seq %ld", &seq);
    if (seq <= g_cmdSeq) { fclose(f); return; }
    g_cmdSeq = seq;
    logf_("command file #%ld:", seq);
    static char prefix[64] = "";
    while (fgets(line, sizeof line, f)) {
        char a[64];
        double v;
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0]) continue;
        if (sscanf(line, "cfg %63s %lf", a, &v) == 2) logf_(setCfg(a, v) ? "  cfg %s = %.4f" : "  unknown setting %s (%.4f)", a, v);
        else if (sscanf(line, "prefix %63s", a) == 1) { snprintf(prefix, sizeof prefix, "%s", a); logf_("  prefix %s", prefix); }
        else if (sscanf(line, "%63s %lf", a, &v) == 2) {
            if (prefix[0]) { setLP(prefix, a, v); logf_("  set %s%s = %.3f", prefix, a, v); }
            else logf_("  no prefix set - use 'prefix MUJW_<id>_' first");
        } else if (!strcmp(line, "dock")) dockAll();
        else if (!strcmp(line, "undock")) undockAll();
        else if (!strcmp(line, "park")) { for (int i = 0; i < NJWS; i++) { J = &g_jw[i]; parkJw(); } logf_("  all parked"); }
        else if (!strcmp(line, "status")) { for (int k = 0; k < g_n; k++) { J = g_sj[k]; status(); } if (!g_n) logf_("  not at one of our stands"); }
        else if (!strcmp(line, "doors")) { if (g_n) { J = g_sj[0]; Door d[16]; readDoors(g_ac, d, 16, true); } }
        else if (!strcmp(line, "jetways")) { g_verboseJw = true; requestJetways(); findObjects(); }
        else if (!strcmp(line, "cfg")) for (auto &c : CFG) logf_("  %s = %.5f", c.name, c.v);
        else logf_("  ? %s", line);
    }
    fclose(f);
}
// The sim's jetway list says which parking spot each jetway serves. A spot served by one of our jetways belongs to
// that jetway's stand, whatever the spot is called: an airport add-on may name the stands differently (zparking:
// sim-wings' B117 jetway serves its A117, and its own new jetway serves its B117). A spot served only by a jetway
// that is not ours is left to the sim. Spots without a jetway keep the match by name (onFacilityEnd).
static void spotFromJetway(const SIMCONNECT_JETWAY_DATA &j) {
    if (!g_parkOk || j.ParkingIndex < 0 || j.ParkingIndex >= g_nPark) return;
    ParkSpot &ps = g_park[j.ParkingIndex];
    double c = cos(j.Lla.Latitude * D2R);
    if (hypot((ps.lat - j.Lla.Latitude) * 111320.0, (ps.lon - j.Lla.Longitude) * 111320.0 * c) > 100) return;   // not that spot
    int k = -1;
    for (int q = 0; q < NJWS && k < 0; q++)
        if (hypot((j.Lla.Latitude - JWS[q].lat) * 111320.0, (j.Lla.Longitude - JWS[q].lon) * 111320.0 * c) < 3) k = q;
    int was = ps.jwStand;
    bool wasF = ps.foreign;
    if (k < 0) { if (ps.jwStand < 0) ps.foreign = true; }
    else {
        int st = -1;   // the stand containing jetway k: the one named like the spot (zparking 318 -> stand "318"), else its own
        for (int s2 = 0; s2 < NSTANDS; s2++) {
            if (k < STANDS[s2].first || k >= STANDS[s2].first + STANDS[s2].n) continue;
            const char *nm = STANDS[s2].name;
            bool exact = standNum(nm) == ps.num && ((nm[0] >= 'A' && nm[0] <= 'Z') ? ps.code == 12 + nm[0] - 'A' : ps.code == 10);
            if (st < 0 || exact) st = s2;
        }
        ps.jwStand = st; ps.foreign = false;
    }
    if (ps.jwStand != was || ps.foreign != wasF) {
        if (ps.jwStand >= 0 && ps.stand != ps.jwStand)
            logf_("parking spot %d (name code %d): served by our jetway %s - stand %s (by name: %s)", ps.num, ps.code, JWS[k].id,
                  STANDS[ps.jwStand].name, ps.stand >= 0 ? STANDS[ps.stand].name : "none");
        else if (ps.foreign && ps.stand >= 0)
            logf_("parking spot %d (name code %d): served by a sim jetway that is not ours - left to the sim (by name it was stand %s)",
                  ps.num, ps.code, STANDS[ps.stand].name);
    }
}
static void onJetways(const SIMCONNECT_RECV_JETWAY_DATA *r) {
    for (DWORD i = 0; i < r->dwArraySize; i++) {
        const SIMCONNECT_JETWAY_DATA &j = r->rgData[i];
        spotFromJetway(j);
        if (getA("AI") >= 1) aiJetwayRecord(j);
        if (!g_verboseJw && g_stand < 0) continue;
        double dn = 0, de = 0, best = 1e9;
        if (g_stand >= 0) {
            dn = (j.Lla.Latitude - STANDS[g_stand].lat) * 111320.0;
            de = (j.Lla.Longitude - STANDS[g_stand].lon) * 111320.0 * cos(j.Lla.Latitude * D2R);
            best = hypot(de, dn);
        }
        if (g_verboseJw && best < 60)
            logf_("  sim jetway parking %d at %.7f, %.7f hdg %.2f (%.1f m from the stand): status %d door %d", j.ParkingIndex,
                  j.Lla.Latitude, j.Lla.Longitude, j.Pbh.Heading, best, j.Status, j.Door);
        // a sim jetway record of the user's stand leaving its rest state = someone (GSX, the sim) requested it
        static int s_prev[4] = {0, 0, 0, 0};
        if (g_stand >= 0 && best < 60) {
            int slot = -1;
            for (int k = 0; k < g_n; k++)
                if (g_sj[k]->d->record && hypot((j.Lla.Latitude - g_sj[k]->d->lat) * 111320.0,
                                                (j.Lla.Longitude - g_sj[k]->d->lon) * 111320.0 * cos(j.Lla.Latitude * D2R)) < 3) slot = k;
            if (slot >= 0) {
                if (j.Status != 0 && s_prev[slot] == 0) handleToggle("sim jetway status");
                s_prev[slot] = j.Status;
            }
        }
    }
}

// ------------------------------------------------------------------- per second --
// The sim wipes L:vars when a flight loads: the app's switches are kept here and in work\settings.txt.
struct Setting { const char *name; double v; bool saved; };
static Setting SETTINGS[] = {{"AUTODOCK", 1, true}, {"UPPER", 0, true}, {"AI", 1, true}, {"LOG", 0, false},
                             {"DOOR_SEL_1", 0, false}, {"DOOR_SEL_2", 0, false}, {"DOOR_SEL_3", 0, false}};
static Setting *setting(const char *n) { for (auto &x : SETTINGS) if (!strcmp(x.name, n)) return &x; return nullptr; }
static void loadSaved() {
    FILE *f = fopen("\\work\\settings.txt", "r");
    if (!f) return;
    char name[32];
    double v;
    while (fscanf(f, "%31s %lf", name, &v) == 2) if (Setting *s = setting(name)) if (s->saved) s->v = v;
    fclose(f);
    setCfg("AUTO", setting("AUTODOCK")->v);
}
static void saveSettings() {
    static double last[8] = {-9, -9, -9, -9, -9, -9, -9, -9};
    bool changed = false;
    int i = 0;
    for (auto &x : SETTINGS) { if (x.saved && x.v != last[i]) changed = true; i++; }
    if (!changed) return;
    FILE *f = fopen("\\work\\settings.txt", "w");
    if (!f) return;
    i = 0;
    for (auto &x : SETTINGS) { if (x.saved) { fprintf(f, "%s %.0f\n", x.name, x.v); last[i] = x.v; } i++; }
    fclose(f);
}
static void onKey(ID32 event, UINT32, UINT32, UINT32, UINT32, UINT32, PVOID) { if (event == KEY_TOGGLE_JETWAY) g_toggleReq++; }
static void registerToggle() { unregister_key_event_handler_EX1(onKey, nullptr); register_key_event_handler_EX1(onKey, nullptr); }
static void keepSettings() {
    static double pLat = 0, pLon = 0;
    static bool havePos = false;
    if (getA("ALIVE") < 1) {   // flight loaded: L:vars are gone
        for (auto &x : SETTINGS) setA(x.name, x.v);
        setA("ALIVE", 1);
        g_hasMoved = false; g_toggleReq = 0;
        registerToggle();
        for (int i = 0; i < NJWS; i++) g_jw[i].found = false;
        if (g_tick >= 2) { parkAll("flight loaded"); g_reparkAt = g_tick + 5; aiReset(); }
        logf_("flight loaded - settings restored (auto %s)", cfg("AUTO") >= 1 ? "on" : "off");
    } else {
        for (auto &x : SETTINGS) if (strcmp(x.name, "AUTODOCK")) x.v = getA(x.name);
    }
    if (havePos && hypot((g_ac.lat - pLat) * 111320.0, (g_ac.lon - pLon) * 111320.0 * cos(g_ac.lat * D2R)) > 5000) g_hasMoved = false;
    pLat = g_ac.lat; pLon = g_ac.lon; havePos = true;
}
static void tick() {
    g_tick += 1;
    keepSettings();
    bool logWas = g_logOn;
    g_logOn = getA("LOG") >= 1 || cfg("DEV_LOG") >= 1;
    if (g_logOn && !logWas)
        logf_("debug log on - EDDM Jetways module, stand %s | auto %s, AI traffic %s | GSX boarding %.0f deboarding %.0f departure %.0f",
              g_stand >= 0 ? STANDS[g_stand].name : "none", cfg("AUTO") >= 1 ? "on" : "off", getA("AI") >= 1 ? "on" : "off",
              calc("(L:FSDT_GSX_BOARDING_STATE, number)"), calc("(L:FSDT_GSX_DEBOARDING_STATE, number)"),
              calc("(L:FSDT_GSX_DEPARTURE_STATE, number)"));
    if (g_logOn) readCommands();                        // developer command file only while logging (as EHAM)
    parkWhereNeeded();
    bool inRange = hypot((g_ac.lat - STANDS[0].lat) * 111320.0, (g_ac.lon - STANDS[0].lon) * 111320.0 * cos(g_ac.lat * D2R)) < 8000;
    if (inRange && !g_parkAsked) requestParking();
    if (inRange && g_tick - g_lastScan >= 60) { g_lastScan = g_tick; findObjects(); }
    aiTick(inRange);
    int best = standAt(g_ac.lat, g_ac.lon);
    if (best != g_stand) {
        if (g_stand >= 0) {
            logf_("aircraft left stand %s", STANDS[g_stand].name);
            for (int k = 0; k < g_n; k++) { J = g_sj[k]; if (J->docked || J->seq.active) undock(); }
            if (r1Busy()) { J = g_r1; undock(); }
        }
        g_stand = best; g_n = 0; g_gsxDockAt = -1; if (best < 0) g_r1 = nullptr;
        if (best >= 0) selectStand(best);
        setA("STAND", best >= 0 ? standCode(STANDS[best].name) : 0);
    }
    // EFB app: 4 dock all, 5 undock all, 10k+1 / 10k+2 dock / undock jetway k (1..3), 91 / 92 auto on / off
    int cmd = (int)getA("CMD");
    if (cmd) {
        setA("CMD", 0);
        logf_("EFB: command %d", cmd);
        if (cmd == 91 || cmd == 92) setCfg("AUTO", cmd == 91 ? 1 : 0);
        else if (g_n) {
            if (g_n) sortStandJw();
            int k = cmd / 10 - 1;
            if (cmd == 4) dockAll();
            else if (cmd == 5) undockAll();
            else if (cmd == 61) dockR1Only();
            else if (cmd == 62) { if (r1Busy()) { J = g_r1; undock(); } }
            else if (k >= 0 && k < g_n && cmd % 10 == 1) {
                // one jetway: plan as for all, then start only this one (the others keep their state)
                bool keep[MAXJW];
                for (int q = 0; q < g_n; q++) keep[q] = g_sj[q]->docked || g_sj[q]->seq.active;
                Jw save[MAXJW];
                for (int q = 0; q < g_n; q++) save[q] = *g_sj[q];
                Jw *r1 = g_r1;
                g_r1 = nullptr;   // one main-deck jetway: R1 stays as it is
                dockAll();
                g_r1 = r1;
                for (int q = 0; q < g_n; q++) if (q != k && !keep[q]) { J = g_sj[q]; *J = save[q]; }
            } else if (k >= 0 && k < g_n && cmd % 10 == 2) { J = g_sj[k]; undock(); }
        }
    }
    setting("AUTODOCK")->v = cfg("AUTO");
    saveSettings();
    setA("AUTODOCK", cfg("AUTO")); setA("AUTO_ON", cfg("AUTO"));
    setA("NJW", g_n);
    if (g_stand >= 0 && !r1Busy()) {
        Jw *r1 = r1For(g_stand);
        if (r1 != g_r1) { logf_("R1 jetway %s: %s", JWS[STANDS[g_stand].r1].id, r1 ? "now seen in the sim - available" : "no longer available"); g_r1 = r1; }
    }
    busTick(inRange);
    setA("R1", g_r1 ? 1 : 0);   // the app's R1 row: this stand has a right-side jetway for an A380
    setA("STATE_R1", g_r1 && g_r1->right ? jwState(*g_r1) : (g_r1 ? 1 : 0));
    if (g_stand < 0) {
        g_toggleReq = 0;
        for (int k = 1; k <= MAXJW; k++) { char nm[16]; snprintf(nm, sizeof nm, "STATE_%d", k); setA(nm, 0); }
        return;
    }
    for (int k = 0; k < g_n; k++) { J = g_sj[k]; serviceJw(); }
    if (g_r1) { J = g_r1; serviceJw(); }
    if (g_toggleReq) { g_toggleReq = 0; handleToggle("TOGGLE_JETWAY (GSX / sim)"); }
    autoDock();
    if (((long)g_tick % 2) == 0) requestJetways();
    for (int k = 0; k < MAXJW; k++) {
        char a[16], b[16];
        snprintf(a, sizeof a, "STATE_%d", k + 1); snprintf(b, sizeof b, "DOOR_NOW_%d", k + 1);
        setA(a, k < g_n ? jwState(*g_sj[k]) : 0); setA(b, k < g_n ? g_sj[k]->door : 0);
    }
    if (((long)g_tick % 5) == 0) {   // the door list for the app's door buttons
        J = g_sj[0];
        Door d[16];
        int n = readDoors(g_ac, d, 16, false);
        double upper = 0;
        int order[16];
        for (int i = 0; i < n; i++) order[i] = i;
        for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
        for (int i = 0; i < n; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) upper += pow(2.0, i);
        setA("NDOORS", n); setA("DOOR_UPPER", upper);
    }
    static double s_lastStatus = 0;
    if (g_tick - s_lastStatus >= 10) { s_lastStatus = g_tick; for (int k = 0; k < g_n; k++) { J = g_sj[k]; if (J->docked || J->seq.active) status(); } if (r1Busy()) { J = g_r1; status(); } }
}

static void CALLBACK dispatch(SIMCONNECT_RECV *data, DWORD, void *) {
    if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA *)data;
        if (obj->dwRequestID == REQ_AC) { g_ac = *(Ac *)&obj->dwData; g_ac.agl *= FT; tick(); }
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_SIMSTART) {
        logf_("flight (re)started");
        parkAll("flight (re)started"); g_reparkAt = g_tick + 5; aiReset(); g_paxUp = 0;
        registerToggle();
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_TOGGLE) {
        g_toggleReq++;
    } else if (data->dwID == SIMCONNECT_RECV_ID_JETWAY_DATA) {
        onJetways((SIMCONNECT_RECV_JETWAY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA_BYTYPE) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *)data;
        if (obj->dwRequestID == REQ_OBJ) onObject(obj);
        else if (obj->dwRequestID == REQ_AI) onAi(obj);
        else if (obj->dwRequestID == REQ_PAX) onPax(obj);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA) {
        onFacility((const SIMCONNECT_RECV_FACILITY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA_END) {
        if (((const SIMCONNECT_RECV_FACILITY_DATA_END *)data)->RequestId == REQ_FAC) onFacilityEnd();
    }
}

extern "C" MSFS_CALLBACK void module_init(void) {
    for (int i = 0; i < NJWS; i++) initJw(g_jw[i], &JWS[i]);
    register_key_event_handler_EX1(onKey, nullptr);
    if (FAILED(SimConnect_Open(&g_sim, "EDDM Jetways", nullptr, 0, 0, 0))) { logf_("SimConnect_Open failed"); return; }
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE HEADING DEGREES TRUE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE ALT ABOVE GROUND", "feet");
    SimConnect_AddToDataDefinition(g_sim, DEF_PAX, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING256);
    SimConnect_AddToDataDefinition(g_sim, DEF_PAX, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_PAX, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_PAX, "PLANE ALT ABOVE GROUND", "meters");
    SimConnect_RequestDataOnSimObject(g_sim, REQ_AC, DEF_AC, SIMCONNECT_OBJECT_ID_USER, SIMCONNECT_PERIOD_SECOND);
    SimConnect_SubscribeToSystemEvent(g_sim, EV_SIMSTART, "SimStart");
    SimConnect_MapClientEventToSimEvent(g_sim, EV_TOGGLE, "TOGGLE_JETWAY");   // listen only, not masked
    SimConnect_AddClientEventToNotificationGroup(g_sim, GROUP_KEYS, EV_TOGGLE, FALSE);
    SimConnect_SetNotificationGroupPriority(g_sim, GROUP_KEYS, SIMCONNECT_GROUP_PRIORITY_DEFAULT);
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING256);
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE HEADING DEGREES TRUE", "degrees");
    const char *fac[] = {"OPEN AIRPORT", "LATITUDE", "LONGITUDE", "OPEN TAXI_PARKING", "NAME", "NUMBER", "HEADING",
                         "RADIUS", "BIAS_X", "BIAS_Z", "CLOSE TAXI_PARKING", "CLOSE AIRPORT"};
    for (const char *fld : fac) SimConnect_AddToFacilityDefinition(g_sim, DEF_FAC, fld);
    // AI traffic: position, movement, beacon and the passenger doors (+ canopy fit) of each aircraft (as EHAM)
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "PLANE HEADING DEGREES TRUE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "PLANE ALT ABOVE GROUND", "feet");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "GROUND VELOCITY", "knots");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "SIM ON GROUND", "bool");
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "LIGHT BEACON", "bool");
    for (int i = 0; i < AI_PTS; i++) {
        const char *what[4] = {"TYPE", "POSX", "POSY", "POSZ"};
        for (int w = 0; w < 4; w++) {
            char v[64];
            snprintf(v, sizeof v, "INTERACTIVE POINT %s:%d", what[w], i);
            SimConnect_AddToDataDefinition(g_sim, DEF_AI, v, w ? "feet" : "number");
        }
    }
    for (int i = 0; i < AI_PTS; i++) {
        const char *fit[6] = {"LEFT BEND", "RIGHT BEND", "LEFT DEPLOYMENT", "RIGHT DEPLOYMENT", "TOP HORIZONTAL", "TOP VERTICAL"};
        for (int w = 0; w < 6; w++) {
            char v[64];
            snprintf(v, sizeof v, "INTERACTIVE POINT JETWAY %s:%d", fit[w], i);
            SimConnect_AddToDataDefinition(g_sim, DEF_AI, v, (w == 2 || w == 3) ? "degrees" : "percent");
        }
    }
    for (int i = 0; i < AI_PTS; i++) {   // the direction each door faces (the sim's own jetway turns its cab to it)
        char v[64];
        snprintf(v, sizeof v, "INTERACTIVE POINT HEADING:%d", i);
        SimConnect_AddToDataDefinition(g_sim, DEF_AI, v, "degrees");
    }
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "ATC MODEL", nullptr, SIMCONNECT_DATATYPE_STRING32);
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING128);
    FILE *f = fopen("\\work\\cmd.txt", "r");   // ignore commands left over from an earlier session
    if (f) { char l[64]; if (fgets(l, sizeof l, f)) sscanf(l, "seq %ld", &g_cmdSeq); fclose(f); }
    SimConnect_CallDispatch(g_sim, dispatch, nullptr);
    busInit();
    loadSaved();
    for (auto &x : SETTINGS) setA(x.name, x.v);
    setA("ALIVE", 1);
    logf_("module loaded - EDDM Jetways controller: %d jetways at %d stand(s)", NJWS, NSTANDS);
}

extern "C" MSFS_CALLBACK void module_deinit(void) {
    unregister_key_event_handler_EX1(onKey, nullptr);
    fsCommBusUnregisterAll();
    if (g_sim) SimConnect_Close(g_sim);
    if (g_log) fclose(g_log);
}
