// YSSY Jetways - jetway controller (standalone WASM module) for FlyTampa Sydney Kingsford Smith (YSSY), MSFS 2024.
// Port of the CYYZ Jetways controller (cyyz-jetways/tools/wasm/tojw.cpp of 2026-12-09) with every CYYZ / KLAS fix.
// Not affiliated with FlyTampa. Port of the EHAM Double Jetways controller (ft-eham-jetway2/tools/wasm/jw2.cpp),
// generalised to up to 3 jetways per stand, each with its own geometry measured from its model.
//
// At a multi-jetway stand every jetway is a code-driven copy of FlyTampa's own jetway model:
//   - "R" jetways stand on the spot of a sim jetway record (the record spawns an invisible object, so the sim and
//     GSX still see a jetway there; our copy is placed as scenery on the same spot),
//   - "S" jetways replace FlyTampa's static (non-moving) jetways.
// The module docks them to the aircraft's doors (front-to-back without crossing: L1, L2, upper deck U1;
// a door chosen in the EFB app wins), in steps like a real jetway (swing, turn the head, extend, canopy),
// and retracts them again.
// Triggers: the sim's jetway command (GSX's jetway button), GSX boarding/deboarding, arrival at the stand,
// the EFB app; retract on beacon on, GSX departure, or when the aircraft moves.
//
// Log:      <LocalState>\WASM\MSFS2024\<package>\work\syjw.log
// Commands: <same folder>\cmd.txt  (first line "seq <n>", executed when n goes up; tools\cmd.ps1)
//   dock | undock | park | status | doors | jetways | cfg | cfg <NAME> <v>
//   prefix <P> then <NAME> <v>: set L:<P><NAME> (moving a jetway by hand)

#include <MSFS/MSFS.h>
#include <MSFS/Legacy/gauges.h>
#include <SimConnect.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "stands.h"

static const char *AV = "SYJW_APP_";         // EFB app channel
enum { MAXJW = 3 };

// ---------------------------------------------------------------- settings --
struct Cfg { const char *name; double v; };
static Cfg CFG[] = {
    {"ROT_OFFSET", -90},           // tunnel bearing at rest = heading + ROT_OFFSET (model file: +X = left, as at EHAM)
    {"ROT_SIGN", 1},               // +1: positive turn = counter-clockwise seen from above
    {"CAB_SIGN", 1},               // cab turns the same way as the tunnel
    {"ALONG_OFFSET", 0.4},         // shift the cab along the fuselage (m, + = towards the nose); 0.4 as at EHAM (door centred in the cab)
    {"STANDOFF", 0},
    {"CLOSE_TOL", 1.0},            // a door up to this much closer than the shortest tunnel (m) is met at an angle:
    {"MAX_CAB_SKEW", 15},          //   the cab turned up to this many degrees off square to the fuselage (A69: L1 0.5 m too close)               // stop this far from the door contact point (m)
    {"HEIGHT_OFFSET", 0},          // extra door-height correction (m)
    {"TILT_MAX", 12},              // largest tunnel tilt we use (deg; model range 15)
    {"DOOR_TYPE", 0},              // interactive point types used for passenger doors:
    {"DOOR_TYPE2", 2},             //   0 = main exit, 2 = other passenger door (1 = cargo)
    {"LAT_SIGN", 1},               // +1: POSX > 0 is the aircraft's right side
    {"LON_SIGN", 1},               // +1: POSZ > 0 is towards the nose
    {"MAX_DOOR_GAP", 20},
    {"B747_DOOR_DROP", 1.0},       // the 747 (Asobo 747-8i) lists its doors ~1 m above the sill (user test at A69)          // L2 must be this close behind L1 (m)
    {"UPPER_DECK_H", 6.5},         // door sill higher than this (m) = upper deck
    {"WIDEBODY_HALF_W", 2.2},      // fuselage half width (m) from which a second main-deck door is used
    {"SINGLE_WIDEBODY_L2", 1},     // 1: a wide-body served by one jetway gets L2, as at real single-bridge gates (user, CYYZ 124)
    {"NEAR_M", 45},                // without parking data: at a stand when this close to its first jetway
    {"ARRIVE_DELAY_S", 5},         // dock this long after parked, brake set and engines off
    {"AUTO", 1},                   // automatic docking (GSX boarding / arrival / beacon); the app switch, on by default
    {"WHEEL_STEER_SIGN", -1},      // wheel steering direction (+1 / -1)
    {"WHEEL_ROLL_SIGN", -1},       // wheel rolling direction (+1 / -1)
    {"HOOD_DEF", 15},              // canopy fit when the aircraft gives none (% of each part's motion; 20 pressed into the A380)
    {"HOOD_FIT_SCALE", 0.8},       // the aircraft's own canopy fit is scaled by this (1.0 went too far into the fuselage, A380 at A54)
    {"HOOD_777_REAR_BEND", 25},    // 777: canopy bend at doors behind the front one (HOOD_DEF 15 was a bit little, E2S)
    {"HOOD_PMDG777_BEND", 50},     // PMDG 777: least bend of the canopy's right side at the front door (its door 1L gives right bend 0,
                                   // which left that side up at KLAS E2R; user's choice 2026-12-08: 50%)
    {"HOOD_DEF_UPPER", 40},        // the same at an upper-deck door (narrower, more curved fuselage: 20 left a gap, A380 at B46)
    {"HOOD_TOP_SCALE", 0.5},       // top hood: our value = 50 + sim percent x this
    // Canopy gains (our bend / deployment values x these, up to the animation's end): 1.0. FlyTampa's YSSY canopy bends
    // 20 deg per joint over 4 joints (as CYYZ / KBOS) and deploys 30 deg at the template's MAX_ANGLE 45 (CYYZ / KBOS:
    // 50; KLAS: 10 / 15 bend / deploy). At KLAS 2.0 / 3.33 and 1.4 / 2.2 curled the canopy side far into the fuselage (user test at E2R, 777,
    // 2026-12-08); its canopy that "hardly moved" was the broken animation retargeting (build_jetways.py Gltf.save).
    {"HOOD_BEND_GAIN", 1.0},
    {"TILT_SPEED", 4},             // model speeds (L:var units per second) of the tilt and the wheel leg when not synced;
    {"LEG_SPEED", 5},              // during an extend / retract both are set so they end with the telescopes (see move())
    {"HOOD_DEP_GAIN", 1.0},
#ifdef SYJW_DEV
    {"DEV_LOG", 1},                // development build: log (and read the command file) even when the app's debug log is off
#else
    {"DEV_LOG", 0},                // release: the log and command file only when "Debug log" is on in the app (as EHAM)
#endif
    {"AI_DELAY_S", 20},            // AI traffic: dock this long after an AI aircraft stopped at one of our stands
    {"AI_RANGE_M", 6000},          // AI traffic: aircraft this close to the user's aircraft (and only near YSSY)
    {"AI_SCAN_S", 10},             // AI traffic: how often to look at the aircraft around the terminals (s)
};
static double cfg(const char *n) { for (auto &c : CFG) if (!strcmp(c.name, n)) return c.v; return 0; }
static bool setCfg(const char *n, double v) { for (auto &c : CFG) if (!strcmp(c.name, n)) { c.v = v; return true; } return false; }

static const double D2R = M_PI / 180.0, FT = 0.3048;
static const double LEG_MIN = -6.0, LEG_MAX = 14.0;   // JW2_LEG range in model units (tools/build_jetways.py)

// ------------------------------------------------------------------ helpers --
static HANDLE g_sim = 0;
static FILE *g_log = 0;
static bool g_logOn = false;
static double g_tick = 0;
static void logf_(const char *fmt, ...) {
    if (!g_logOn) return;
    char buf[700];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (!g_log) g_log = fopen("\\work\\syjw.log", "w");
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
struct AiData { double lat, lon, hdg, agl, gs, ground, beacon; double pt[AI_PTS][4]; double fit[AI_PTS][6]; char model[32]; char title[128]; };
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
    int door, hoodPoint;                // docked door (1 = front-most), interactive point of that door
    bool hoodUpper;                     // that door is on the upper deck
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
    double gb = cfg("HOOD_BEND_GAIN"), gd = cfg("HOOD_DEP_GAIN");
    bl = clamp(bl * gb, 0, 100); br = clamp(br * gb, 0, 100); dl = clamp(dl * gd, 0, 100); dr = clamp(dr * gd, 0, 100);
    setL("HOOD_BEND_L", bl); setL("HOOD_BEND_R", br); setL("HOOD_DEP_L", dl); setL("HOOD_DEP_R", dr);
    setL("HOOD_TOP_H", th); setL("HOOD_TOP_V", tv);
}
static void hoodUp() { setHood(0, 0, 0, 0, park("HOOD_TOP_H"), park("HOOD_TOP_V")); }

static void parkJw() {
    J->docked = false; J->seq.active = false; J->hoodAt = -1; J->door = 0; J->hoodPoint = -1; J->hoodUpper = false;
    for (int i = 0; i < J->d->nPark; i++) setL(J->d->park[i].name, J->d->park[i].v);
    setL("READY", 1);
    J->curRot = park("ROT"); J->curE2 = park("EXT2"); J->curE3 = park("EXT3"); J->curCab = park("CAB"); J->curTilt = park("TILT");
    J->steer = 50; J->rollDeg = 0; J->wheelInit = true;
    setL("TILT_SPEED", cfg("TILT_SPEED")); setL("LEG_SPEED", cfg("LEG_SPEED"));
}
// j's rotunda from its object's position / heading, for a model whose rotunda axis is off its origin (FlyTampa CYYZ:
// 0.15 m; Geom axX / axZ, model axes: +X = bearing heading + ROT_OFFSET, +Z = heading). FlyTampa YSSY: on the origin (0 / 0).
static void placeRotunda(Jw &j, double lat, double lon, double hdg) {
    double bx = (hdg + cfg("ROT_OFFSET")) * D2R, bz = hdg * D2R, ax = j.d->g.axX, az = j.d->g.axZ;
    double e = ax * sin(bx) + az * sin(bz), n = ax * cos(bx) + az * cos(bz);
    j.lat = lat + n / 111320.0; j.lon = lon + e / (111320.0 * cos(lat * D2R)); j.hdg = hdg;
}
static void initJw(Jw &j, const JwDef *d) {
    memset(&j, 0, sizeof j);
    j.d = d; j.hoodAt = -1; j.hoodPoint = -1; j.hoodUpper = false;
    placeRotunda(j, d->lat, d->lon, d->hdg);
}
// telescope: L:var value (0..100) <-> metres of each section (the animation runs from lo to max)
static double extM2(double v) { const Geom &g = J->d->g; return g.e2Lo + v / 100 * (g.e2Max - g.e2Lo); }
static double extM3(double v) { const Geom &g = J->d->g; return g.e3Max > 0 ? g.e3Lo + v / 100 * (g.e3Max - g.e3Lo) : 0; }
static double extV2(double m) { const Geom &g = J->d->g; return (m - g.e2Lo) / (g.e2Max - g.e2Lo) * 100; }
static double extV3(double m) { const Geom &g = J->d->g; return g.e3Max > 0 ? (m - g.e3Lo) / (g.e3Max - g.e3Lo) * 100 : 0; }
static void apply(const Pose &p) {
    setL("TILT_SPEED", cfg("TILT_SPEED")); setL("LEG_SPEED", cfg("LEG_SPEED"));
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

// Cab of jetway J on a left door at (e, n) m from its rotunda, sill height h, aircraft heading acHdg.
// Model geometry (stands.h, measured from the model's rig in metres, incl. the rig's 0.85 scale): tilt pivot Bone01 at p0 from the axis and
// h1 high; tunnel to the cab pivot = e2 + e3 + pivX, pivDy below the axis; door contact cabFwd from the
// cab pivot, cabDir0 (deg) off the tunnel direction at rest, cabDy above it.
static bool solve(double e, double n, double h, double acHdg, Pose &out, bool verbose = true, double skew = 0) {
    const Geom &g = J->d->g;
    double face = fmod(acHdg + 90.0 + skew + 360.0, 360.0);     // the cab looks at the fuselage (skew: off square)
    double reach = g.cabFwd + cfg("STANDOFF");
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
    // a door a little closer than the shortest tunnel: meet it at an angle, as a real jetway does - the cab
    // turned a few degrees brings the tunnel end nearer the rotunda (smallest angle that reaches)
    if (ext < eMin && skew == 0 && eMin - ext <= cfg("CLOSE_TOL") && fabs(tilt) <= cfg("TILT_MAX")) {
        for (int d = 1; d <= (int)cfg("MAX_CAB_SKEW"); d++)
            for (int sg = -1; sg <= 1; sg += 2)
                if (solve(e, n, h, acHdg, out, false, sg * d)) {
                    if (verbose) logf_("  door %.2f m closer than the shortest tunnel - cab turned %d deg off square", eMin - ext, sg * d);
                    return true;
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
struct Door { int idx; double lon_m, lat_m, h, e, n; };
static Ac g_ac;
static char g_userAc[170];                // the user aircraft's ATC model + title, upper case
// L1 -> L2 distance (m) for an estimated L2, by the aircraft's ATC model code / title (from EHAM).
static double l2Gap(const char *model, const char *title, double halfW) {
    char m[170];
    snprintf(m, sizeof m, "%.32s %.128s", model, title);
    for (char *c = m; *c; c++) { if (*c >= 'a' && *c <= 'z') *c -= 32; if (*c == '-') *c = '_'; }
    if (strstr(m, "B788")) return 9.0;
    if (strstr(m, "B789")) return 12.1;
    if (strstr(m, "B78X") || strstr(m, "B781")) return 15.1;
    if (strstr(m, "B77") || strstr(m, "B772") || strstr(m, "B773")) return 10.3;
    if (strstr(m, "B74") || strstr(m, "747")) return 13.3;   // FSLTL B748: L2 13.2 m, L1 26.5 m ahead of the reference
    if (strstr(m, "A333") || strstr(m, "A34")) return 12.0;
    if (strstr(m, "A35")) return 12.1;
    return halfW >= 3.0 && halfW < 3.25 ? 10.3 : 12.1;
}
// Left passenger doors of an AI aircraft, relative to J (EHAM's rules for simplified AI models: an A380
// listing only M2 gets M1 11.5 m in front and an estimated U1; a wide-body without a door within MAX_DOOR_GAP behind L1 gets an
// estimated L2; an A330 listing only L2 gets L1 in front; points 97 / 98 / 99 = estimated, no canopy fit).
static int aiDoors(const AiData &a, const Ac &ac, Door *out, int maxN, bool verbose) {
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R), ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    int k = 0;
    for (int i = 0; i < AI_PTS && k < maxN; i++) {
        int t = (int)a.pt[i][0];
        double x = a.pt[i][1], y = a.pt[i][2], z = a.pt[i][3];
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT;
        if (verbose) logf_("  AI point %d type %d: along %.1f m, side %.1f m, height %.1f m", i, t, lon_m, lat_m, h);
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0)
            out[k++] = {i, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
    }
    // A front door far ahead of the next one is bad data (FSLTL B748: L1 listed without the model's 83.5 ft
    // reference offset, 51.9 m ahead instead of 26.5 - in front of the nose; seen at B23). No airliner has
    // MAX_DOOR_GAP between its two front main-deck doors: put that door at the type's spacing ahead of the next.
    {
        int f = -1, s = -1;
        for (int x = 0; x < k; x++) {
            if (out[x].h >= cfg("UPPER_DECK_H")) continue;
            if (f < 0 || out[x].lon_m > out[f].lon_m) { s = f; f = x; }
            else if (s < 0 || out[x].lon_m > out[s].lon_m) s = x;
        }
        // wide-bodies only: a narrow-body's two left doors are front and rear, a whole cabin apart (user test: the
        // FSLTL A321neo's 31 m at A1 and E190's 23 m at C2 were taken for bad data; the FSLTL B748 also lists just two)
        double hw = 0;
        for (int x = 0; x < k; x++) hw = fmax(hw, -out[x].lat_m);
        if (f >= 0 && s >= 0 && hw >= cfg("WIDEBODY_HALF_W") && out[f].lon_m - out[s].lon_m > cfg("MAX_DOOR_GAP")) {
            double lon_m = out[s].lon_m + l2Gap(a.model, a.title, -out[s].lat_m), lat_m = out[s].lat_m;
            if (verbose) logf_("  AI front door %.1f m ahead of the next one - bad data; L1 estimated at %.1f m", out[f].lon_m - out[s].lon_m, lon_m);
            out[f] = {96, lon_m, lat_m, out[s].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
        }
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
            int m2 = l1;
            if (!ahead && !behind) {
                // M1 in front of the listed M2: 13 m (from EHAM) put the front jetway 1-2 m too far forward at
                // B46 (FSLTL A388); an iniBuilds A380 has M1 10.1 m ahead of M2 - 11.5 m
                double lon_m = out[l1].lon_m + 11.5, lat_m = out[l1].lat_m;
                if (verbose) logf_("  AI A380 with one main-deck door on the left: that is M2 - M1 estimated 11.5 m in front of it");
                out[k++] = {98, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
                l1 = k - 1;
            }
            // no upper-deck door listed (FSLTL A388): U1 estimated as on an iniBuilds A380 - 4.5 m behind M2,
            // 2.8 m higher, 0.2 m further out
            bool upper = false;
            for (int x = 0; x < k; x++) if (out[x].h >= cfg("UPPER_DECK_H")) upper = true;
            if (!upper && m2 != l1 && k < maxN) {
                double lon_m = out[m2].lon_m - 4.5, lat_m = out[m2].lat_m - 0.2, h = out[m2].h + 2.8;
                if (verbose) logf_("  AI A380 without an upper-deck door: U1 estimated 4.5 m behind M2, %.1f m high", h);
                out[k++] = {95, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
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
        // the A340 has the A330's fuselage and the same one-door AI models (user test): same rule
        // (A332 / A342: 8 m, tuned live at KBOS E15 - at 10 m the cab stood ~2 m too far forward)
        if (mains == 1 && (strstr(m, "A33") || strstr(m, "A34"))) {
            double gap = (strstr(m, "A332") || strstr(m, "A342")) ? 8.0 : 12.0, lon_m = out[l1].lon_m + gap, lat_m = out[l1].lat_m;
            if (verbose) logf_("  AI A330/A340 with one left door: that is L2 - L1 estimated %.1f m in front of it", gap);
            out[k++] = {97, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
            l1 = k - 1;
        }
    }
    if (l1 >= 0 && halfW >= cfg("WIDEBODY_HALF_W") && k < maxN) {
        bool l2 = false;
        for (int x = 0; x < k; x++) { double gap = out[l1].lon_m - out[x].lon_m; if (x != l1 && gap > 3 && gap <= cfg("MAX_DOOR_GAP")) l2 = true; }
        if (!l2) {
            double lon_m = out[l1].lon_m - l2Gap(a.model, a.title, halfW), lat_m = out[l1].lat_m;
            out[k++] = {99, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
        }
    }
    return k;
}
static int readDoors(const Ac &ac, Door *out, int maxN, bool verbose) {   // left passenger doors, relative to J
    if (g_ai) return aiDoors(*g_ai, ac, out, maxN, verbose);
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R), ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    int k = 0;
    double drop = (strstr(g_userAc, "747") || strstr(g_userAc, "B74")) ? cfg("B747_DOOR_DROP") : 0;
    if (verbose && drop) logf_("  747: doors %.1f m lower than listed", drop);
    // the door points are in the aircraft's own frame: a nose-down aircraft has its front doors lower than listed
    // (user test: the front jetway a little too high; SimConnect's pitch is positive nose down)
    double noseUp = -aVar("PLANE PITCH DEGREES", -1, "degrees");
    if (verbose) logf_("  aircraft pitch %.2f deg nose %s", fabs(noseUp), noseUp >= 0 ? "up" : "down");
    for (int i = 0; i < 16 && k < maxN; i++) {
        double type = aVar("INTERACTIVE POINT TYPE", i, "number");
        double x = aVar("INTERACTIVE POINT POSX", i, "feet"), y = aVar("INTERACTIVE POINT POSY", i, "feet");
        double z = aVar("INTERACTIVE POINT POSZ", i, "feet");
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT - drop + lon_m * sin(noseUp * D2R);
        if (verbose) logf_("  point %d type %.0f: along %.1f m, side %.1f m, height %.1f m", i, type, lon_m, lat_m, h);
        int t = (int)type;
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0)
            out[k++] = {i, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
    }
    // A front main-deck door far ahead of the next one, with the aircraft's real doors behind it, is bad data
    // (Asobo 747-8i: its "main exit" 71.2 m ahead of the reference, in front of the nose; its L1 is listed at
    // 20.9 m - seen at A69). Drop it, if at least two main-deck doors stay (an aircraft listing only L1 and a
    // rear door is left alone).
    {
        int f = -1, s = -1, mains = 0;
        for (int x = 0; x < k; x++) {
            if (out[x].h >= cfg("UPPER_DECK_H")) continue;
            mains++;
            if (f < 0 || out[x].lon_m > out[f].lon_m) { s = f; f = x; }
            else if (s < 0 || out[x].lon_m > out[s].lon_m) s = x;
        }
        if (f >= 0 && s >= 0 && mains >= 3 && out[f].lon_m - out[s].lon_m > cfg("MAX_DOOR_GAP")) {
            if (verbose) logf_("  point %d: front door %.1f m ahead of the next one - bad data, ignored", out[f].idx, out[f].lon_m - out[s].lon_m);
            for (int x = f; x < k - 1; x++) out[x] = out[x + 1];
            k--;
        }
    }
    return k;
}

// ------------------------------------------------------------------- stand --
static int g_stand = -1;                  // the user's stand (index in STANDS), -1 = none
static int g_n = 0;                       // its jetways
static Jw *g_sj[MAXJW];                   // its jetways, front to back along the aircraft (app: Jetway 1..3)
static void sortJw(Jw **sj, int n) {   // front to back along the aircraft g_ac
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    // by a point 13.4 m out along the parked tunnel (FlyTampa's rest length), not by the rotunda: at YSSY a stand's
    // rotundas stand together at the pier and the tunnels fan out (57: the static's rotunda is 1 m further forward
    // than the sim jetway's, its tunnel points to the rear; user test 2026-12-10, "jetway 1 and 3 reversed")
    auto along = [&](const Jw *j) {
        double tb = (j->d->hdg - 90.0) * D2R;
        double nn = (j->lat - g_ac.lat) * 111320.0 + 13.4 * cos(tb), e = (j->lon - g_ac.lon) * 111320.0 * cos(g_ac.lat * D2R) + 13.4 * sin(tb);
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
static bool anyDocked() { return busy(g_sj, g_n); }
static int jwState(const Jw &j) { return j.seq.active ? 2 : (j.docked ? (j.hoodAt < 0 ? 3 : 2) : 1); }

// ------------------------------------------------------------------- docking --
// Canopy fitted like the sim's own jetway would: the aircraft gives, per door, how far each canopy part
// has to move to meet its fuselage. Doors behind the front one sit on the straight part of the fuselage
// (aircraft often give the nose door's curved fit for every door - seen at EHAM): straight light fit there.
static void hoodDown(bool verbose) {
    const Geom &g = J->d->g;
    int i = J->hoodPoint;
    double lb = 0, rb = 0, ld = 0, rd = 0, th = 0, tv = 0;
    if (g_ai) {
        if (i >= 0 && i < AI_PTS) { const double *f = g_ai->fit[i]; lb = f[0]; rb = f[1]; ld = f[2]; rd = f[3]; th = f[4]; tv = f[5]; }
    } else if (i >= 0) {
        lb = aVar("INTERACTIVE POINT JETWAY LEFT BEND", i, "percent");
        rb = aVar("INTERACTIVE POINT JETWAY RIGHT BEND", i, "percent");
        ld = aVar("INTERACTIVE POINT JETWAY LEFT DEPLOYMENT", i, "degrees");
        rd = aVar("INTERACTIVE POINT JETWAY RIGHT DEPLOYMENT", i, "degrees");
        th = aVar("INTERACTIVE POINT JETWAY TOP HORIZONTAL", i, "percent");
        tv = aVar("INTERACTIVE POINT JETWAY TOP VERTICAL", i, "percent");
    }
    bool none = lb == 0 && rb == 0 && ld == 0 && rd == 0 && th == 0 && tv == 0;
    if (verbose) logf_("canopy %s (point %d): aircraft fit bend L %.0f%% R %.0f%%, deploy L %.1f R %.1f deg, top H %.0f%% V %.0f%%%s",
                       J->d->id, i, lb, rb, ld, rd, th, tv, none ? " - none given" : "");
    double def = cfg(J->hoodUpper ? "HOOD_DEF_UPPER" : "HOOD_DEF"), ts = cfg("HOOD_TOP_SCALE");
    char ac[170];
    if (g_ai) snprintf(ac, sizeof ac, "%.32s %.128s", g_ai->model, g_ai->title); else snprintf(ac, sizeof ac, "%s", g_userAc);
    for (char *c = ac; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
    bool is777 = strstr(ac, "777") || strstr(ac, "B77");
    if (none || J->door > 1) {
        if (verbose && !none) logf_("  door %d is behind the front door - straight canopy", J->door);
        // 777: its wider fuselage wants a little more bend there (user test at KLAS E2S, 2026-12-09)
        double bd = (is777 && !J->hoodUpper) ? cfg("HOOD_777_REAR_BEND") : def;
        if (verbose && bd != def) logf_("  777: canopy bend %.0f%%", bd);
        setHood(bd, bd, def, def, 50 + def * ts, 50 + def * ts);
        return;
    }
    double k = cfg("HOOD_FIT_SCALE");
    // PMDG 777: its door 1L gives bend L 85 R 0 (flight_model.cfg), so the right side stayed in the air - the right
    // side bends at least HOOD_PMDG777_BEND there (the left keeps its 85). Other aircraft: their own fit.
    // The sim gives no maker (PMDG's 777-300ER: "ATCCOM.AC_MODEL B77W.0.TEXT 777-300ER"): a 777 whose door gives
    // right bend 0 is taken as PMDG's.
    double mb = (is777 && rb == 0) ? cfg("HOOD_PMDG777_BEND") : 0;
    if (verbose) logf_("  canopy set: bend L %.0f R %.0f (right side min %.0f)", lb * k, fmax(rb * k, mb), mb);
    setHood(clamp(lb * k, 0, 100), clamp(fmax(rb * k, mb), 0, 100),
            clamp(ld * k / g.depMaxL * 100, 0, 100), clamp(rd * k / g.depMaxR * 100, 0, 100),
            clamp(50 + th * ts, 0, 100), clamp(50 + tv * ts, 0, 100));
}

static bool beginDock(const Door &t, int pos) {
    Pose p;
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    if (!solve(t.e + fe * cfg("ALONG_OFFSET"), t.n + fn * cfg("ALONG_OFFSET"), t.h, g_ac.hdg, p)) {
        logf_("dock: %s - point %d out of reach", J->d->id, t.idx); setA("MSG", 3); return false;
    }
    J->door = pos; J->hoodPoint = t.idx; J->hoodUpper = t.h >= cfg("UPPER_DECK_H");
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
// (an upper-deck bridge passes over the main-deck one). Best: most jetways docked, then L1 served (L2 when only one
// jetway docks a wide-body: SINGLE_WIDEBODY_L2), then the shortest total extension. A door chosen in the app is fixed for that jetway.
struct Plan { int door[MAXJW]; };   // index into the candidate list, -1 = stays parked
static bool segCross(double ax, double ay, double bx, double by, double cx, double cy, double dx, double dy) {
    auto side = [](double px, double py, double qx, double qy, double rx, double ry) { return (qx - px) * (ry - py) - (qy - py) * (rx - px); };
    return side(ax, ay, bx, by, cx, cy) * side(ax, ay, bx, by, dx, dy) < 0 && side(cx, cy, dx, dy, ax, ay) * side(cx, cy, dx, dy, bx, by) < 0;
}
static void dockJw(Jw **g_sj, int g_n) {   // parameters named like the user-stand globals: same code for AI stands
    if (!g_n) return;
    sortJw(g_sj, g_n);
    Door d[16];
    J = g_sj[0];
    int n = readDoors(g_ac, d, 16, true);
    if (!n) { logf_("dock: no left passenger doors found"); setA("MSG", 1); return; }
    int order[16];
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
    double halfW = 0, upperMask = 0;
    for (int i = 0; i < n; i++) halfW = fmax(halfW, -d[i].lat_m);
    // positions, for checking against what is seen in the sim
    logf_("  aircraft at %.7f, %.7f heading %.1f, %.1f m above ground (%s)", g_ac.lat, g_ac.lon, g_ac.hdg, g_ac.agl, g_ai ? "AI" : g_userAc);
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
    if (l1 && halfW >= cfg("WIDEBODY_HALF_W"))
        for (int p = l1 + 1; p <= n; p++) {
            const Door &x = d[order[p - 1]];
            if (x.h >= cfg("UPPER_DECK_H")) continue;
            if (d[order[l1 - 1]].lon_m - x.lon_m <= cfg("MAX_DOOR_GAP")) cand[nc++] = p;
            break;
        }
    int l2 = nc >= 2 ? cand[1] : 0;   // the wide-body's L2 candidate (0: none)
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
        fixedPos[k] = (sel >= 1 && sel <= n) ? sel : 0;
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
            ok[k][c] = solve(x.e + fe * cfg("ALONG_OFFSET"), x.n + fn * cfg("ALONG_OFFSET"), x.h, g_ac.hdg, pose[k][c], false);
            if (!ok[k][c]) {   // say why (out of reach / too steep): solve again with its log line
                logf_("  jetway %s cannot dock door %d:", J->d->id, pos);
                Pose dummy;
                solve(x.e + fe * cfg("ALONG_OFFSET"), x.n + fn * cfg("ALONG_OFFSET"), x.h, g_ac.hdg, dummy, true);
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
        for (int k = 0; k < g_n; k++) if (posOf[k]) { cnt++; sumExt += ext[k][pl[k]]; }
        // the door that must be served: L1; with one jetway at a wide-body, L2 (real single-bridge gates board
        // wide-bodies through L2; user at CYYZ 124: a 787 docked L1)
        int must = (cnt == 1 && l2 && cfg("SINGLE_WIDEBODY_L2") >= 1) ? l2 : l1;
        for (int k = 0; k < g_n; k++) if (posOf[k] == must) l1s = 1;
        // a docking tunnel across a jetway that stays parked (EHAM: seen at D49 with a narrow-body)
        for (int k = 0; k < g_n; k++) if (posOf[k])
            for (int m = 0; m < g_n; m++) if (!posOf[m] && m != k && fabs(g_sj[k]->d->g.h1 - g_sj[m]->d->g.h1) <= 2.0 &&
                segCross(offE[k], offN[k], doorE[k][pl[k]], doorN[k][pl[k]], offE[m], offN[m], parkE[m], parkN[m])) crosses++;
        int score = cnt * 10000 + l1s * 1000 - crosses * 5000 - (int)(sumExt * 10);
        if (score > bestScore) { bestScore = score; for (int k = 0; k < g_n; k++) best[k] = posOf[k]; }
    }
    if (bestScore <= -1000000) { logf_("dock: no jetway reaches a door"); setA("MSG", 3); return; }
    for (int k = 0; k < g_n; k++) {
        J = g_sj[k];
        if (J->docked || (J->seq.active && J->seq.out)) { logf_("dock: jetway %s is already docked or docking", J->d->id); continue; }
        if (!best[k]) { logf_("dock: jetway %d (%s) stays parked", k + 1, J->d->id); continue; }
        Door dk[16];
        readDoors(g_ac, dk, 16, false);
        logf_("dock: jetway %d (%s) -> door %d%s", k + 1, J->d->id, best[k], fixedPos[k] ? " (chosen in the app)" : "");
        beginDock(dk[order[best[k] - 1]], best[k]);
    }
    setA("MSG", 0);
}
static void undockJw(Jw **sj, int n) { for (int k = 0; k < n; k++) { J = sj[k]; undock(); } }
static void dockAll() { if (g_stand >= 0) dockJw(g_sj, g_n); }
static void undockAll() { undockJw(g_sj, g_n); }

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
    J->curCab = approach(J->curCab, tCab, 3.0 * dt);
    J->curTilt = approach(J->curTilt, getL("TILT"), getL("TILT_SPEED") * dt);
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
// as a real jetway's do (user request); the model turns them at 60 %/s, so give it up to 2 s.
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
static void nextPhase() { J->seq.phase++; J->seq.steered = false; }

// Extend / retract: telescopes, tilt and wheel leg together. The model moves each at its own speed; the leg (5 %/s,
// ~1 m/s) was much faster than the tilt (4 %/s, 1.2 deg/s): when the tunnel tilted down the wheels lifted off the
// ground long before it got there (user test at KLAS E1). Now the tilt takes as long as the telescopes (or its normal
// speed, if that takes longer), and every second (this runs once per second) the leg is sent to where the wheel must
// be one second later, at the speed that gets it there in that second: the wheels follow the tunnel on the ground.
static void move(const Pose &g) {
    auto changed = [](const char *n, double v) { return fabs(getL(n) - v) > 0.01; };   // (L:vars are written to 3 decimals)
    if (changed("EXT2", g.ext2) || changed("EXT3", g.ext3) || changed("TILT", g.tilt)) {   // the move starts
        double dT = fabs(g.tilt - J->curTilt);
        double T = fmax(fmax(fabs(g.ext2 - J->curE2) / J->d->spdExt2, fabs(g.ext3 - J->curE3) / J->d->spdExt3),
                        fmax(dT / cfg("TILT_SPEED"), 1.0));
        setL("TILT_SPEED", fmax(dT / T, 0.2));
        setL("EXT2", g.ext2); setL("EXT3", g.ext3); setL("TILT", g.tilt); setL("TILT_INV", 100 - g.tilt);
    }
    double tn = approach(J->curTilt, g.tilt, getL("TILT_SPEED")), e2n = approach(J->curE2, g.ext2, J->d->spdExt2),
           e3n = approach(J->curE3, g.ext3, J->d->spdExt3);
    bool last = fabs(tn - g.tilt) < 0.01 && fabs(e2n - g.ext2) < 0.01 && fabs(e3n - g.ext3) < 0.01;
    double leg = last ? g.leg : legValue((tn - 50) / 50 * 15.0, extM2(e2n), extM3(e3n));
    setL("LEG_SPEED", fmax(fabs(leg - getL("LEG")), 0.2)); setL("LEG", leg);
}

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
            move(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) {
                J->seq.active = false; J->hoodAt = g_tick + 2; logf_("dock: %s step 4 - canopy", J->d->id);
            }
            break;
        }
    } else {
        switch (J->seq.phase) {
        case 1: if (g_tick >= J->seq.until) { nextPhase(); logf_("undock: %s step 2 - retract", J->d->id); } break;
        case 2: if (!steerFirst(J->curRot, g.ext2, g.ext3)) break;
            move(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) { nextPhase(); logf_("undock: %s step 3 - head straight", J->d->id); }
            break;
        case 3: setL("CAB", g.cab);
            if (reached(J->curCab, g.cab)) { nextPhase(); logf_("undock: %s step 4 - swing to park", J->d->id); }
            break;
        case 4: if (!steerFirst(g.rot, J->curE2, J->curE3)) break;
            setL("ROT", g.rot);
            if (reached(J->curRot, g.rot)) { J->seq.active = false; J->door = 0; logf_("jetway %s parked (end of undock)", J->d->id); }
            break;
        }
    }
}
static void serviceJw() {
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
// YSSY's parking spots as the sim has them. The aircraft is at one of our stands when the parking spot nearest
// to it has that stand's number, lies within 80 m of the stand's first jetway and within 25 m of the stand's parking
// spot in FlyTampa's file - the nearest such stand (YSSY: the international and the domestic terminal share numbers,
// 10 / D10, 2 km apart). Without parking data: nearest stand within NEAR_M.
enum { DEF_AC = 1, REQ_AC = 1, DEF_OBJ = 2, REQ_OBJ = 2, DEF_AI = 3, REQ_AI = 3, DEF_FAC = 4, REQ_FAC = 4, DEF_UT = 5, REQ_UT = 5,
       EV_SIMSTART = 10, EV_TOGGLE = 11, GROUP_KEYS = 1 };
enum { MAX_PARK = 800 };
struct ParkSpot { double lat, lon; float r; int num, stand; };
static ParkSpot g_park[MAX_PARK];
static int g_nPark = 0;
static double g_apLat = 0, g_apLon = 0;
static bool g_parkAsked = false, g_parkOk = false;
// YSSY stand names are the sim's parking names: a number ("61", gate type GATE) or gate letter + number ("D10").
static int standNum(const char *name) { while (*name && (*name < '0' || *name > '9')) name++; return atoi(name); }
static int standCode(const char *name) {   // app: suffix * 100000 + letter * 1000 + number: 61 = 61, 68010 = D10
    const char *p = name; while (*p && (*p < '0' || *p > '9')) p++; while (*p >= '0' && *p <= '9') p++;
    return (*p >= 'A' && *p <= 'Z' ? *p * 100000 : 0) + (name[0] >= 'A' ? name[0] * 1000 : 0) + standNum(name);
}
static void onFacility(const SIMCONNECT_RECV_FACILITY_DATA *f) {
    if (f->UserRequestId != REQ_FAC) return;
    if (f->Type == SIMCONNECT_FACILITY_DATA_AIRPORT) {
        const double *v = (const double *)&f->Data;
        g_apLat = v[0]; g_apLon = v[1];
    } else if (f->Type == SIMCONNECT_FACILITY_DATA_TAXI_PARKING && g_nPark < MAX_PARK) {
        struct P { int name; unsigned number; float heading, radius, bx, bz; };
        const P *v = (const P *)&f->Data;
        g_park[g_nPark++] = {v->bz, v->bx, v->radius, (int)v->number, -1};
    }
}
static void onFacilityEnd() {
    if (g_apLat == 0 && g_apLon == 0) { logf_("parking spots: no airport data - using the jetway distance"); return; }
    int matched = 0;
    for (int k = 0; k < g_nPark; k++) {
        double n = g_park[k].lat, e = g_park[k].lon;
        g_park[k].lat = g_apLat + n / 111320.0;
        g_park[k].lon = g_apLon + e / (111320.0 * cos(g_apLat * D2R));
        double bestP = 25;
        for (int i = 0; i < NSTANDS; i++) {
            if (standNum(STANDS[i].name) != g_park[k].num) continue;
            double c = cos(g_apLat * D2R);
            double d = hypot((g_park[k].lat - STANDS[i].lat) * 111320.0, (g_park[k].lon - STANDS[i].lon) * 111320.0 * c);
            double dp = hypot((g_park[k].lat - STANDS[i].plat) * 111320.0, (g_park[k].lon - STANDS[i].plon) * 111320.0 * c);
            if (d < 80 && dp < bestP) { bestP = dp; g_park[k].stand = i; }
        }
        if (g_park[k].stand >= 0) matched++;
    }
    g_parkOk = matched >= 1;
    logf_("parking spots: %d at YSSY, %d belong to our %d stand(s)", g_nPark, matched, NSTANDS);
}
static void requestParking() {
    g_parkAsked = true; g_nPark = 0; g_apLat = g_apLon = 0;
    SimConnect_RequestFacilityData(g_sim, DEF_FAC, REQ_FAC, "YSSY", "");
}
// Single stands (installer option, as EHAM 1.2): only driven when their jetway object is really in the sim.
static bool standOn(int i) { return !STANDS[i].single || g_jw[STANDS[i].first].found; }
static int standAt(double lat, double lon) {
    if (g_parkOk) {
        int bestK = -1;
        double best = 1e9, c = cos(lat * D2R);
        for (int k = 0; k < g_nPark; k++) {
            double d = hypot((g_park[k].lat - lat) * 111320.0, (g_park[k].lon - lon) * 111320.0 * c);
            if (d < best) { best = d; bestK = k; }
        }
        static int s_lastK = -2;
        if (bestK != s_lastK && lat == g_ac.lat) {
            s_lastK = bestK;
            if (bestK >= 0) logf_("nearest parking spot: number %d, %.1f m away (radius %.1f), %s", g_park[bestK].num, best, g_park[bestK].r,
                                  g_park[bestK].stand >= 0 ? STANDS[g_park[bestK].stand].name : "not one of our stands");
        }
        if (bestK < 0 || best > fmax(25.0, g_park[bestK].r)) return -1;
        return g_park[bestK].stand >= 0 && standOn(g_park[bestK].stand) ? g_park[bestK].stand : -1;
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
    if (g_verboseJw && g_stand >= 0 && (strstr(t, "jetway") || !strncmp(t, "syjw_", 5))) {
        double dn = (o->lat - STANDS[g_stand].lat) * 111320.0, de = (o->lon - STANDS[g_stand].lon) * 111320.0 * cos(o->lat * D2R);
        if (hypot(de, dn) < 80) logf_("  object %s at %.7f, %.7f hdg %.2f (%.1f m from the stand's first jetway)", o->title, o->lat, o->lon, o->hdg, hypot(de, dn));
    }
    if (!strncmp(t, "syjw_", 5))
        for (int i = 0; i < NJWS; i++) {
            Jw &j = g_jw[i];
            if (strcmp(t, j.d->title)) continue;
            double dn = (o->lat - j.d->lat) * 111320.0, de = (o->lon - j.d->lon) * 111320.0 * cos(o->lat * D2R);
            if (!j.found) logf_("found jetway %s: %.2f m E, %.2f m N of its record/placement; heading %.2f (configured %.2f)",
                                j.d->id, de, dn, o->hdg, j.d->hdg);
            placeRotunda(j, o->lat, o->lon, o->hdg); j.found = true;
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
        for (int s2 = 0; s2 < NSTANDS; s2++) if (k >= STANDS[s2].first && k < STANDS[s2].first + STANDS[s2].n) i = s2;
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
static void aiTick(bool nearYssy) {
    bool on = getA("AI") >= 1;
    long scan = (long)fmax(2, cfg("AI_SCAN_S"));
    if (on != g_aiOnPrev) logf_("AI traffic jetways: %s (EFB)", on ? "on" : "off");
    g_aiOnPrev = on;
    for (int i = 0; i < NSTANDS; i++) {
        AiStand &a = g_aiSt[i];
        if (!a.init) continue;
        if (i == g_stand) { a.init = false; a.obj = 0; continue; }   // the user's stand: the normal code owns it now
        if (a.obj && (!on || !nearYssy || g_tick - a.lastSeen > 3 * scan)) { aiUndock(i, !on ? "option switched off" : "no longer listed"); a.obj = 0; }
        aiWith(i, [&](Jw **sj, int n) { for (int k = 0; k < n; k++) { J = sj[k]; serviceJw(); } });
    }
    if (on && nearYssy && ((long)g_tick % scan) == 0) {
        for (int i = 0; i < NSTANDS; i++) { g_aiSeenObj[i] = 0; g_aiSeenDist[i] = 1e9; }
        SimConnect_RequestDataOnSimObjectType(g_sim, REQ_AI, DEF_AI, (DWORD)cfg("AI_RANGE_M"), SIMCONNECT_SIMOBJECT_TYPE_AIRCRAFT);
    }
    if (on && nearYssy && ((long)g_tick % scan) == scan / 2 && g_stand < 0) requestJetways();   // jetway requests (BeyondATC / sim)
}

static void selectStand(int i) {
    const StandDef &st = STANDS[i];
    g_n = st.n > MAXJW ? MAXJW : st.n;
    for (int k = 0; k < g_n; k++) g_sj[k] = &g_jw[st.first + k];
    sortStandJw();
    logf_("aircraft at stand %s: %d jetways (front to back:%s%s %s%s %s)", st.name, g_n, "", g_sj[0]->d->id,
          g_n > 1 ? g_sj[1]->d->id : "", g_n > 2 ? " " : "", g_n > 2 ? g_sj[2]->d->id : "");
    findObjects();
}

// ------------------------------------------------------------------- triggers --
static double g_arriveSince = -1;
static bool g_arrived = false, g_hasMoved = false;
static int g_gsxPrevB = 0, g_gsxPrevD = 0, g_gsxPrevDep = 0, g_prevBeacon = -1;
static volatile int g_toggleReq = 0;   // TOGGLE_JETWAY seen (key handler and SimConnect event)
static double g_lastToggle = -100;
// GSX's jetway button and the sim's jetway key send TOGGLE_JETWAY. GSX always sees the sim jetway at rest
// (the model is ours), so its command nearly always means "connect" - it sends it again when boarding starts.
// Only retract when jetways are docked and no GSX boarding / deboarding is going on.
static void handleToggle(const char *src) {
    if (g_tick - g_lastToggle < 5) return;
    g_lastToggle = g_tick;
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
        if ((b == 4 || b == 5) && !(g_gsxPrevB == 4 || g_gsxPrevB == 5)) why = "GSX boarding";
        if ((d == 4 || d == 5) && !(g_gsxPrevD == 4 || g_gsxPrevD == 5)) why = "GSX deboarding";
        if (why && gs < 0.5 && !anyDocked()) { logf_("auto: %s - docking", why); dockAll(); }
    }
    const char *out = nullptr;
    if (beacon && g_prevBeacon == 0) out = "beacon on";
    if (dep >= 4 && g_gsxPrevDep < 4) out = "GSX departure requested";
    if (gs > 2) out = "aircraft moving";
    if (out && anyDocked()) { logf_("%s - retracting", out); undockAll(); }
    g_gsxPrevB = b; g_gsxPrevD = d; g_gsxPrevDep = dep; g_prevBeacon = beacon;
}

// ------------------------------------------------------------------- commands --
static long g_cmdSeq = 0;
static void requestJetways() { SimConnect_RequestJetwayData(g_sim, "YSSY", 0, nullptr); }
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
            else logf_("  no prefix set - use 'prefix SYJW_<id>_' first");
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
static void onJetways(const SIMCONNECT_RECV_JETWAY_DATA *r) {
    for (DWORD i = 0; i < r->dwArraySize; i++) {
        const SIMCONNECT_JETWAY_DATA &j = r->rgData[i];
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
        logf_("debug log on - YSSY Jetways module, stand %s | auto %s, AI traffic %s | GSX boarding %.0f deboarding %.0f departure %.0f",
              g_stand >= 0 ? STANDS[g_stand].name : "none", cfg("AUTO") >= 1 ? "on" : "off", getA("AI") >= 1 ? "on" : "off",
              calc("(L:FSDT_GSX_BOARDING_STATE, number)"), calc("(L:FSDT_GSX_DEBOARDING_STATE, number)"),
              calc("(L:FSDT_GSX_DEPARTURE_STATE, number)"));
    if (g_logOn) readCommands();                        // developer command file only while logging (as EHAM)
    parkWhereNeeded();
    bool inRange = hypot((g_ac.lat - STANDS[0].lat) * 111320.0, (g_ac.lon - STANDS[0].lon) * 111320.0 * cos(g_ac.lat * D2R)) < 8000;
    if (inRange && !g_parkAsked) requestParking();
    static double s_lastScan = -1e9;
    if (inRange && g_tick - s_lastScan >= 60) { s_lastScan = g_tick; findObjects(); }
    aiTick(inRange);
    int best = standAt(g_ac.lat, g_ac.lon);
    if (best != g_stand) {
        if (g_stand >= 0) {
            logf_("aircraft left stand %s", STANDS[g_stand].name);
            for (int k = 0; k < g_n; k++) { J = g_sj[k]; if (J->docked || J->seq.active) undock(); }
        }
        g_stand = best; g_n = 0;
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
            else if (k >= 0 && k < g_n && cmd % 10 == 1) {
                // one jetway: plan as for all, then start only this one (the others keep their state)
                bool keep[MAXJW];
                for (int q = 0; q < g_n; q++) keep[q] = g_sj[q]->docked || g_sj[q]->seq.active;
                Jw save[MAXJW];
                for (int q = 0; q < g_n; q++) save[q] = *g_sj[q];
                dockAll();
                for (int q = 0; q < g_n; q++) if (q != k && !keep[q]) { J = g_sj[q]; *J = save[q]; }
            } else if (k >= 0 && k < g_n && cmd % 10 == 2) { J = g_sj[k]; undock(); }
        }
    }
    setting("AUTODOCK")->v = cfg("AUTO");
    saveSettings();
    setA("AUTODOCK", cfg("AUTO")); setA("AUTO_ON", cfg("AUTO"));
    setA("NJW", g_n);
    if (g_stand < 0) {
        g_toggleReq = 0;
        for (int k = 1; k <= MAXJW; k++) { char nm[16]; snprintf(nm, sizeof nm, "STATE_%d", k); setA(nm, 0); }
        return;
    }
    for (int k = 0; k < g_n; k++) { J = g_sj[k]; serviceJw(); }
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
    if (g_tick - s_lastStatus >= 10) { s_lastStatus = g_tick; for (int k = 0; k < g_n; k++) { J = g_sj[k]; if (J->docked || J->seq.active) status(); } }
}

static void CALLBACK dispatch(SIMCONNECT_RECV *data, DWORD, void *) {
    if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA *)data;
        if (obj->dwRequestID == REQ_AC) { g_ac = *(Ac *)&obj->dwData; g_ac.agl *= FT; tick(); }
        else if (obj->dwRequestID == REQ_UT) {
            const char *d = (const char *)&obj->dwData;
            snprintf(g_userAc, sizeof g_userAc, "%.32s %.128s", d, d + 32);
            for (char *c = g_userAc; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        }
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_SIMSTART) {
        logf_("flight (re)started");
        parkAll("flight (re)started"); g_reparkAt = g_tick + 5; aiReset();
        registerToggle();
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_TOGGLE) {
        g_toggleReq++;
    } else if (data->dwID == SIMCONNECT_RECV_ID_JETWAY_DATA) {
        onJetways((SIMCONNECT_RECV_JETWAY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA_BYTYPE) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *)data;
        if (obj->dwRequestID == REQ_OBJ) onObject(obj);
        else if (obj->dwRequestID == REQ_AI) onAi(obj);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA) {
        onFacility((const SIMCONNECT_RECV_FACILITY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA_END) {
        if (((const SIMCONNECT_RECV_FACILITY_DATA_END *)data)->RequestId == REQ_FAC) onFacilityEnd();
    }
}

extern "C" MSFS_CALLBACK void module_init(void) {
    for (int i = 0; i < NJWS; i++) initJw(g_jw[i], &JWS[i]);
    register_key_event_handler_EX1(onKey, nullptr);
    if (FAILED(SimConnect_Open(&g_sim, "YSSY Jetways", nullptr, 0, 0, 0))) { logf_("SimConnect_Open failed"); return; }
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE HEADING DEGREES TRUE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_AC, "PLANE ALT ABOVE GROUND", "feet");
    SimConnect_RequestDataOnSimObject(g_sim, REQ_AC, DEF_AC, SIMCONNECT_OBJECT_ID_USER, SIMCONNECT_PERIOD_SECOND);
    SimConnect_AddToDataDefinition(g_sim, DEF_UT, "ATC MODEL", nullptr, SIMCONNECT_DATATYPE_STRING32);
    SimConnect_AddToDataDefinition(g_sim, DEF_UT, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING128);
    SimConnect_RequestDataOnSimObject(g_sim, REQ_UT, DEF_UT, SIMCONNECT_OBJECT_ID_USER, SIMCONNECT_PERIOD_SECOND,
                                      SIMCONNECT_DATA_REQUEST_FLAG_CHANGED);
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
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "ATC MODEL", nullptr, SIMCONNECT_DATATYPE_STRING32);
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING128);
    FILE *f = fopen("\\work\\cmd.txt", "r");   // ignore commands left over from an earlier session
    if (f) { char l[64]; if (fgets(l, sizeof l, f)) sscanf(l, "seq %ld", &g_cmdSeq); fclose(f); }
    SimConnect_CallDispatch(g_sim, dispatch, nullptr);
    loadSaved();
    for (auto &x : SETTINGS) setA(x.name, x.v);
    setA("ALIVE", 1);
    logf_("module loaded - YSSY Jetways controller: %d jetways at %d stand(s)", NJWS, NSTANDS);
}

extern "C" MSFS_CALLBACK void module_deinit(void) {
    unregister_key_event_handler_EX1(onKey, nullptr);
    if (g_sim) SimConnect_Close(g_sim);
    if (g_log) fclose(g_log);
}
