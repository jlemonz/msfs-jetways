// EHAM Double Jetways - jetway controller (standalone WASM module).
// For FlyTampa Amsterdam (EHAM) in MSFS 2024. Not affiliated with FlyTampa.
//
// At each of the 34 double-jetway stands both jetways are code-driven copies of FlyTampa's jetway:
//   - jetway "A" stands where the stand's sim jetway stood; the airport's jetway record spawns it,
//     so the sim and GSX still see a normal jetway there,
//   - the second jetway replaces FlyTampa's static (non-moving) jetway.
// The module docks them to the doors chosen in the EFB app "EHAM Jetways" (default: the jetway
// nearer the nose to the front door, the other to the next door or the upper deck), in steps like
// a real jetway (swing, turn the head, extend, canopy), and retracts them again.
// Triggers: the sim's jetway command (GSX's jetway button), GSX boarding/deboarding, arrival at the
// stand, the EFB app; retract on beacon on, GSX departure, or when the aircraft moves.
//
// Log:      <LocalState>\WASM\MSFS2024\<package>\work\jw2.log
// Commands: <same folder>\jw2_cmd.txt  (first line "seq <n>", executed when n goes up)
//   cfg <NAME> <v>   change a setting live (see CFG below)
//   dock | undock | park | doors | status | cfg

#include <MSFS/MSFS.h>
#include <MSFS/Legacy/gauges.h>
#include <SimConnect.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "stands.h"
static int g_stand = -1;                    // active stand (index in STANDS), -1 = none
static const char *AV = "FTJW2_APP_";        // EFB app channel (same for every stand)

// ---------------------------------------------------------------- settings --
struct Cfg { const char *name; double v; };
static Cfg CFG[] = {
    {"ROOT_LAT", 52.3120709},      // second jetway rotunda (placement in the scenery BGL;
    {"ROOT_LON", 4.7626354},       //  replaced by the real position when the sim lists the object)
    {"HEADING", 94.9},             // placement heading of the object (must match the scenery BGL)
    {"NATIVE_DOOR_LAT", 52.3122609},  // where the normal F4 jetway meets the aircraft door
    {"NATIVE_DOOR_LON", 4.7629163},
    {"ROT_OFFSET", -90},           // tunnel bearing at rest = HEADING + ROT_OFFSET (model file: +X = left; confirmed live)
    {"OBJ_ROT_OFFSET", -90},       // same, from the model file (+X = left), used with the real heading read from the sim
    {"ROT_SIGN", 1},               // +1: positive turn = counter-clockwise
    {"CAB_SIGN", 1},               // cab turns the same way as the tunnel (model file)
    {"ALONG_OFFSET", 0.4},         // shift the cab along the fuselage (m, + = towards the nose); 0.4 centres L1 in the cab (checked live)
    {"JW_FRAME", 0},               // axes of the jetway's ExitDoorRelativePos: 0 x=right z=fwd, 1 x=left z=fwd, 2 x=fwd z=right, 3 x=fwd z=left
    {"JW_SCALE", 1},               // its unit: 1 = metres, 0.3048 = feet
    {"USE_JETWAY_DATA", 1},
    {"HOOD_POINT", 2},
    {"MAX_DOOR_GAP", 20},
    {"UPPER_DECK_H", 6.5},         // door sill higher than this (m) = upper deck          // a door behind the normal jetway's door must be this close (m), never past the wing
    {"CABROLL_SIGN", 1},           // cab roll from the door's slope: +1 / -1 (direction), 0 = off
    {"CABROLL_FROM", 0},           // 0: door PITCH, 1: door BANK (which one leans the sill as seen from the jetway)
    {"CABROLL_MAX", 10},           // the model's roll range (deg)
    {"CABROLL_FIXED", 0},          // cab lean when the aircraft reports no door slope (deg); 0 = level like the normal jetway (checked live)
    {"CAB_YAW_ADD", 0},            // extra head turn (deg, + = counter-clockwise seen from above), to follow the fuselage at L1
    {"CAB_PITCH_ADD", 0},          // extra head tilt (deg), to fit the canopy's top/bottom corners
    {"WHEEL_STEER_SIGN", -1},      // wheel steering direction (+1 / -1); -1 checked live
    {"WHEEL_ROLL_SIGN", 1},        // wheel rolling direction (+1 / -1)
    {"HOOD_PMDG777_BEND", 50},     // PMDG 777 front door: least right-side canopy bend (%; it gives 0 - user's choice 2026-12-08)
    {"HOOD_BEND_ADD", 0},          // added to the normal jetway's canopy bend (%), to follow the fuselage at L1
    {"HOOD_DEPLOY_ADD", 0},        // added to its side deployment (deg)
    {"HOOD_TOP_ADD", 0},           // added to its top horizontal/vertical (%)          // lean used when the aircraft reports no door slope (deg, + = like the normal jetway)             // door to copy the canopy fit from for the "hood" command before a dock        // anchor on the normal jetway's real door position (SimConnect_RequestJetwayData)           // shift the cab along the fuselage (m, + = towards the nose)
    {"PARK_BEARING", 350},         // tunnel direction when parked (fully retracted)
    {"STANDOFF", 0},               // stop this far from the door contact point (m)
    {"TILT_SPEED", 4},             // model speeds (L:var units per second) of the tilt and the wheel leg when not synced;
    {"LEG_SPEED", 8},              //   during an extend / retract both are set so they end with the telescopes (move())
    {"CLOSE_TOL", 1.0},            // a door up to this much closer than the shortest tunnel (m) is met at an angle:
    {"MAX_CAB_SKEW", 15},          //   the cab turned up to this many degrees off square to the fuselage (from EDDF, A69)
    {"B747_DOOR_DROP", 1.0},       // the Asobo 747-8i lists its doors ~1 m above the sill (user test at EDDF A69)
    {"HEIGHT_OFFSET", 0},          // extra door-height correction (m)
    {"DOOR_TYPE", 0},              // interactive point types used for passenger doors:
    {"DOOR_TYPE2", 2},             //   0 = main exit, 2 = other passenger door (1 = cargo)
    {"LAT_SIGN", 1},               // +1: POSX > 0 is the aircraft's right side
    {"LON_SIGN", 1},               // +1: POSZ > 0 is towards the nose
    {"NEAR_M", 60},                // a stand is active when the aircraft is this close to its normal jetway
    {"HOOD_DELAY_S", 15},          // lower the canopy this long after starting to dock
    {"AUTO", 1},                   // 1: follow the normal jetway automatically (full stands: GSX / arrival / beacon)
    {"HOOD_DEF_BEND_L", 20},       // canopy fit when the aircraft gives none for the door: every part
    {"HOOD_DEF_BEND_R", 20},       //   at 20% - a light fit that suits any fuselage (most aircraft give
    {"HOOD_DEF_DEPLOY_L", 6},      //   their own fit; deployment in degrees, 6 of 30 = 20%)
    {"HOOD_DEF_DEPLOY_R", 6},
    {"HOOD_DEF_TOP_H", 20},
    {"HOOD_DEF_TOP_V", 20},
    {"ARRIVE_DELAY_S", 5},         // full stands: dock this long after parked, brake set and engines off
    {"WIDEBODY_HALF_W", 2.2},
    {"AI_DELAY_S", 20},            // AI traffic: dock this long after an AI aircraft stopped at a double stand
    {"AI_RANGE_M", 6000},
    {"AI_SCAN_S", 10},             // AI traffic: how often to look at the aircraft around the terminal (s)          // AI traffic: only while the user's aircraft is this close to the terminal      // full stands: the rear jetway only docks by itself when the fuselage is wider than
                                   //  2x this (m): 737 / A320 / 757 ~3.8-4 m use one jetway; 767 5 m, 777 6.2 m use two
};
static double cfg(const char *n) {
    for (auto &c : CFG) if (!strcmp(c.name, n)) return c.v;
    return 0;
}
static bool setCfg(const char *n, double v) {
    for (auto &c : CFG) if (!strcmp(c.name, n)) { c.v = v; return true; }
    return false;
}

// jetway model geometry (FlyTampa TypeA, metres)
static const double BASE_H = 4.952, PITCH_OFF = 1.463, PIVOT_LEN = 11.64, EXT_MAX = 12.0;
static const double CAB_FWD = 2.838, CAB_BACK = 0.159, CAB_DROP = 0.101, TILT_MAX = 15.0;
static const double REST_EXT2 = 11.08, REST_EXT3 = 9.75, REST_LEG = 56.81;
static const double D2R = M_PI / 180.0, FT = 0.3048;

// ------------------------------------------------------------------ helpers --
static HANDLE g_sim = 0;
static bool g_attached = false;
static bool g_natDoorKnown = false;
static int g_natDoor = -1;
// Movement in steps like a real jetway. Docking: swing, extend, turn the head, canopy.
// Undocking: canopy up, head straight, retract, swing to park.
struct SeqPose { double rot, tilt, tiltInv, ext2, ext3, cab, leg; };
struct Seq { bool active, out; int phase; SeqPose goal; double until; bool steered; };   // steered: wheels turned for this phase

// One of our jetways. Normal stands have one (the second jetway, next to the sim's own);
// full stands have two: "A" on the spot of the removed sim jetway, and the second one.
struct Jw {
    const char *name, *lv;              // e.g. "F6A", "FTJW2_F6A_"
    double lat, lon, hdg, park, rotOff; // rotunda, placement heading, parked tunnel bearing
    bool parked, docked, hoodFitted, wheelInit, objFound;
    double hoodAt, parkAt;
    Seq seq;
    double curRot, curE2, curE3, curCab, curTilt, steer, rollDeg;
    int door;                           // docked door, numbered from the front (1 = L1), 0 = none
    int hoodPoint;                      // interactive point the canopy fit is read from
    double legAdd;                      // Type B jetway: wheel pivot this much higher (m)
};
static Jw g_jw[2];
static int g_njw = 0;                   // 2 = the aircraft is at one of our stands (0 = none)
static int g_nOurs = 2;                 // our jetways there: 2 at a double stand, 1 at a single stand
// Single stands (installer option): only driven when their jetway object is really in the sim.
static bool g_present[NSTANDS];
static bool standOn(int i) { return i < NDOUBLE || g_present[i]; }
static double g_reparkAt = -1;   // tick at which to park the other stands' jetways again
static Jw *J = &g_jw[0];                // the jetway being worked on
static void initJw(Jw &j, const char *name, const char *lv, double lat, double lon, double hdg, double park) {
    memset(&j, 0, sizeof j);
    j.name = name; j.lv = lv; j.lat = lat; j.lon = lon; j.hdg = hdg; j.park = park;
    j.rotOff = -90;                     // model file: tunnel at rest = heading - 90 (confirmed live)
    j.hoodAt = -1; j.parkAt = -1; j.curRot = 50; j.curCab = 50; j.steer = 50; j.hoodPoint = -1;
}
static bool g_shiftValid = false;
static double g_shiftAlong = 0, g_shiftSide = 0, g_shiftUp = 0;
static FILE *g_log = 0;
static char g_userAc[170];                // the user aircraft's ATC model + title, upper case
static bool g_aiCtx = false;   // working on a jetway for AI traffic: no app L:vars, no user-aircraft door data
static const double (*g_aiFit)[6] = nullptr;   // AI traffic: that aircraft's canopy fit per point

// Log only when switched on in the EFB app ("Debug log", L:FTJW2_APP_LOG). Off by default: then the
// module writes no file at all. Each session that turns it on starts a fresh jw2.log.
static bool g_logOn = false;
static void logf_(const char *fmt, ...) {
    if (!g_logOn) return;
    char buf[600];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (!g_log) g_log = fopen("\\work\\jw2.log", "w");
    if (g_log) { fprintf(g_log, "%s\n", buf); fflush(g_log); }
}
static double calc(const char *code) {
    FLOAT64 v = 0;
    execute_calculator_code(code, &v, nullptr, nullptr);
    return v;
}
static double getL(const char *n) {
    char c[128];
    snprintf(c, sizeof c, "(L:%s%s, number)", J->lv, n);
    return calc(c);
}
static double getA(const char *n) {
    char c[128];
    snprintf(c, sizeof c, "(L:%s%s, number)", AV, n);
    FLOAT64 v = 0;
    execute_calculator_code(c, &v, nullptr, nullptr);
    return v;
}
static void setA(const char *n, double v) {
    if (g_aiCtx) return;
    char c[128];
    snprintf(c, sizeof c, "%.3f (>L:%s%s, number)", v, AV, n);
    execute_calculator_code(c, nullptr, nullptr, nullptr);
}
static void setLP(const char *prefix, const char *n, double v) {
    char c[128];
    snprintf(c, sizeof c, "%.3f (>L:%s%s, number)", v, prefix, n);
    execute_calculator_code(c, nullptr, nullptr, nullptr);
}
static void setL(const char *n, double v) {
    char c[128];
    snprintf(c, sizeof c, "%.3f (>L:%s%s, number)", v, J->lv, n);
    execute_calculator_code(c, nullptr, nullptr, nullptr);
}
static double aVar(const char *name, int idx, const char *unit) {
    char c[128];
    if (idx >= 0) snprintf(c, sizeof c, "(A:%s:%d, %s)", name, idx, unit);
    else snprintf(c, sizeof c, "(A:%s, %s)", name, unit);
    return calc(c);
}
static double wrap180(double a) { a = fmod(a + 180.0, 360.0); if (a < 0) a += 360.0; return a - 180.0; }
static double bearing(double e, double n) { double b = atan2(e, n) / D2R; return b < 0 ? b + 360 : b; }
// metres east/north of the jetway rotunda
static void toEN(double lat, double lon, double &e, double &n) {
    n = (lat - J->lat) * 111320.0;
    e = (lon - J->lon) * 111320.0 * cos(J->lat * D2R);
}

// --------------------------------------------------------------- the jetway --
struct Pose { double rot, tilt, ext2, ext3, cab, leg; };

// The model's own housekeeping code does not run on this object (seen in tests:
// READY and heartbeat stay 0), so drive the canopy parts directly from here.
static void setHood(double pct) {
    setL("HOOD", pct);
    setL("HOOD_LINK_BEND_L", pct);
    setL("HOOD_LINK_BEND_R", pct);
    setL("HOOD_LINK_DEPLOYMENT_L", pct);
    setL("HOOD_LINK_DEPLOYMENT_R", pct);
    setL("HOOD_LINK_HORIZONTAL_TOP", pct);
    setL("HOOD_LINK_VERTICAL_TOP", pct);
}

// Canopy fitted like the normal jetway's: the sim computes, per door, how far each canopy
// part has to move to meet that fuselage. Copy the values from the door the normal jetway
// is attached to (L1 and L2 sit on the same part of the fuselage).
static bool hoodFromNative(bool verbose) {
    // full stand: the door this jetway docks; otherwise the normal jetway's door
    int i = g_njw == 2 ? J->hoodPoint : (g_natDoorKnown ? g_natDoor : -1);
    if (i < 0) return false;
    double lb = 0, rb = 0, ld = 0, rd = 0, th = 0, tv = 0;
    if (g_aiCtx) {   // AI traffic: the fit the aircraft gives for that door (most AI models do)
        if (g_aiFit && i < 10) { lb = g_aiFit[i][0]; rb = g_aiFit[i][1]; ld = g_aiFit[i][2]; rd = g_aiFit[i][3]; th = g_aiFit[i][4]; tv = g_aiFit[i][5]; }
    } else {
        lb = aVar("INTERACTIVE POINT JETWAY LEFT BEND", i, "percent");
        rb = aVar("INTERACTIVE POINT JETWAY RIGHT BEND", i, "percent");
        ld = aVar("INTERACTIVE POINT JETWAY LEFT DEPLOYMENT", i, "degrees");
        rd = aVar("INTERACTIVE POINT JETWAY RIGHT DEPLOYMENT", i, "degrees");
        th = aVar("INTERACTIVE POINT JETWAY TOP HORIZONTAL", i, "percent");
        tv = aVar("INTERACTIVE POINT JETWAY TOP VERTICAL", i, "percent");
    }
    if (verbose)
        logf_("canopy from the normal jetway (point %d): bend L %.0f%% R %.0f%%, deploy L %.1f R %.1f deg, top H %.0f%% V %.0f%%",
              i, lb, rb, ld, rd, th, tv);
    // Doors behind the front one sit on the straight part of the fuselage: no curve there. Aircraft
    // often give the nose door's curved fit for every door (seen: all FSLTL models, 787), which bent
    // the rear jetway's canopy as if it stood at the nose. Those doors get the straight light fit.
    if (J->door > 1 && (lb != 0 || rb != 0 || ld != 0 || rd != 0 || th != 0 || tv != 0)) {
        if (verbose) logf_("  door %d is behind the front door - straight canopy instead of the aircraft's fit", J->door);
        lb = rb = ld = rd = th = tv = 0;
    }
    if (lb == 0 && rb == 0 && ld == 0 && rd == 0 && th == 0 && tv == 0) {
        if (g_njw < 2) return false;
        // no fit from the aircraft (or a door behind the front one): the light default fit (20% everywhere)
        lb = cfg("HOOD_DEF_BEND_L"); rb = cfg("HOOD_DEF_BEND_R"); ld = cfg("HOOD_DEF_DEPLOY_L"); rd = cfg("HOOD_DEF_DEPLOY_R");
        th = cfg("HOOD_DEF_TOP_H"); tv = cfg("HOOD_DEF_TOP_V");
        if (verbose) logf_("  no canopy values from the sim for point %d - using the default fit", i);
    }
    // PMDG 777: its door 1L gives bend L 85 R 0 (flight_model.cfg), which left the canopy's right side in the air
    // (user test at KLAS, 2026-12-08). The sim gives no maker ("ATCCOM.AC_MODEL B77W.0.TEXT 777-300ER"): a 777
    // front door with right bend 0 is taken as PMDG's, and its right side bends at least HOOD_PMDG777_BEND.
    if (!g_aiCtx && J->door <= 1 && lb > 0 && rb == 0 && (strstr(g_userAc, "777") || strstr(g_userAc, "B77"))) {
        rb = cfg("HOOD_PMDG777_BEND");
        if (verbose) logf_("  777 front door with right bend 0 (PMDG): right bend %.0f%%", rb);
    }
    double ba = cfg("HOOD_BEND_ADD"), da = cfg("HOOD_DEPLOY_ADD"), ta = cfg("HOOD_TOP_ADD");
    setL("HOOD", 100);
    setL("HOOD_LINK_BEND_L", lb + ba);
    setL("HOOD_LINK_BEND_R", rb + ba);
    // our canopy copies run 0..100 = the full motion; the side deployment swings 0..30 deg
    // (FlyTampa's ASOBO_Jetway_Hood_*_Deployment: MIN_ANGLE 0, MAX_ANGLE 30 - not 15 as assumed before)
    setL("HOOD_LINK_DEPLOYMENT_L", fmax(0.0, fmin(100.0, (ld + da) / 30.0 * 100.0)));
    setL("HOOD_LINK_DEPLOYMENT_R", fmax(0.0, fmin(100.0, (rd + da) / 30.0 * 100.0)));
    setL("HOOD_LINK_HORIZONTAL_TOP", th + ta);
    setL("HOOD_LINK_VERTICAL_TOP", tv + ta);
    return true;
}

static void speedsDefault() { setL("TILT_SPEED", cfg("TILT_SPEED")); setL("LEG_SPEED", cfg("LEG_SPEED")); }
static void apply(const Pose &p) {
    setL("ROT", p.rot); setL("TILT", p.tilt); setL("TILT_INV", 100 - p.tilt);
    setL("EXT2", p.ext2); setL("EXT3", p.ext3); setL("CAB", p.cab); setL("LEG", p.leg);
}
static double restLeg(double legAdd) { return REST_LEG + legAdd / 7.4 * 100; }
static double rotValue(double tunnelBearing) {
    double a = wrap180((J->hdg + J->rotOff - tunnelBearing) * cfg("ROT_SIGN"));
    return 50 + a / 3.6;
}
static void park() {
    // a park is always a full reset: not docked, no pending canopy, no canopy refresh
    J->docked = false; J->hoodFitted = false; J->hoodAt = -1; J->parkAt = -1;
    J->seq.active = false;
    J->door = 0;
    if (g_njw < 2) setA("DOOR_NOW", 0);
    Pose p = {rotValue(J->park), 50, 0, 0, 50, restLeg(J->legAdd)};
    setHood(0);
    speedsDefault();
    apply(p);
    setL("CABROLL", 50);
    setL("READY", 1);
    logf_("parked: tunnel to %.0f deg (ROT %.1f)", J->park, p.rot);
}

// Wheel leg value for a tunnel tilt (deg) and total telescope extension (m): the leg reaches the ground.
static double legValue(double tDeg, double extM) {
    double t = tDeg * D2R;
    double h7 = BASE_H + (extM + 8.688) * sin(t) + (2.526 + J->legAdd) * cos(t), leg = h7 / cos(t) - 2.674;
    return fmax(0.0, fmin(100.0, (leg - 0.6) / 7.4 * 100));
}

// Cab on a left door at (e, n) metres from the rotunda, sill height h, aircraft heading acHdg.
static bool solve(double e, double n, double h, double acHdg, Pose &out, bool verbose = true, double skew = 0) {
    double cabBrg = fmod(acHdg + 90.0 + skew + 360.0, 360.0);   // the cab looks at the fuselage (skew: off square)
    double cs = sin(cabBrg * D2R), cc = cos(cabBrg * D2R);
    double ce = e - cs * (CAB_FWD + cfg("STANDOFF")), cn = n - cc * (CAB_FWD + cfg("STANDOFF"));
    double ph = h + CAB_DROP + cfg("HEIGHT_OFFSET");
    double pe = ce, pn = cn;
    for (int i = 0; i < 6; i++) {
        double tb = bearing(pe, pn) * D2R;
        pe = ce + sin(tb) * CAB_BACK;
        pn = cn + cos(tb) * CAB_BACK;
    }
    double tun = bearing(pe, pn);
    double horiz = sqrt(pe * pe + pn * pn) - PITCH_OFF, rise = ph - BASE_H;
    double len = sqrt(horiz * horiz + rise * rise), tilt = atan2(rise, horiz) / D2R, ext = len - PIVOT_LEN;
    if (verbose) logf_("  solve: tunnel %.1f deg, length %.1f m (extend %.1f), tilt %.1f, cab %.1f", tun, len, ext, tilt, cabBrg);
    // a door just beyond full reach (up to 0.5 m; seen: a 787-10's L2 at F6, 3 cm too far) is docked at
    // full extension - the canopy ends a few centimetres short, which can't be seen
    if (ext > 2 * EXT_MAX && ext <= 2 * EXT_MAX + 0.5) { if (verbose) logf_("  door %.2f m beyond full reach - docking at full extension", ext - 2 * EXT_MAX); ext = 2 * EXT_MAX; }
    // a door a little closer than the shortest tunnel: meet it at an angle, as a real jetway does - the cab
    // turned a few degrees brings the tunnel end nearer the rotunda (smallest angle that reaches; from EDDF)
    if (ext < 0 && skew == 0 && -ext <= cfg("CLOSE_TOL") && fabs(tilt) <= TILT_MAX) {
        for (int d = 1; d <= (int)cfg("MAX_CAB_SKEW"); d++)
            for (int sg = -1; sg <= 1; sg += 2)
                if (solve(e, n, h, acHdg, out, false, sg * d)) {
                    if (verbose) logf_("  door %.2f m closer than the shortest tunnel - cab turned %d deg off square", -ext, sg * d);
                    return true;
                }
    }
    if (ext < 0 || ext > 2 * EXT_MAX || fabs(tilt) > TILT_MAX) return false;
    double cab = wrap180((tun - cabBrg) * cfg("CAB_SIGN"));
    double e2 = ext / 2;
    double tv = 50 + tilt / TILT_MAX * 50;
    out = {rotValue(tun), tv, e2 / EXT_MAX * 100, e2 / EXT_MAX * 100, 50 + cab / 3.6, legValue(tilt, ext)};
    return true;
}

// ------------------------------------------------------------------- aircraft --
struct Ac { double lat, lon, hdg, agl; };
struct Door { int idx; double lon_m, lat_m, h, e, n; };

static int readDoors(const Ac &ac, Door *out, int maxN, bool verbose) {
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R);
    double ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    int k = 0;
    double drop = (strstr(g_userAc, "747") || strstr(g_userAc, "B74")) ? cfg("B747_DOOR_DROP") : 0;
    if (verbose && drop) logf_("  747: doors %.1f m lower than listed", drop);
    // the door points are in the aircraft's own frame: a nose-down aircraft has its front doors lower than listed
    // (from EDDF: the front jetway a little too high; SimConnect's pitch is positive nose down)
    double noseUp = -aVar("PLANE PITCH DEGREES", -1, "degrees");
    if (verbose) logf_("  aircraft pitch %.2f deg nose %s", fabs(noseUp), noseUp >= 0 ? "up" : "down");
    for (int i = 0; i < 16 && k < maxN; i++) {
        double type = aVar("INTERACTIVE POINT TYPE", i, "number");
        double x = aVar("INTERACTIVE POINT POSX", i, "feet"), y = aVar("INTERACTIVE POINT POSY", i, "feet");
        double z = aVar("INTERACTIVE POINT POSZ", i, "feet");
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT - drop + lon_m * sin(noseUp * D2R);
        double e = ae + fe * lon_m + re * lat_m, n = an + fn * lon_m + rn * lat_m;
        if (verbose)
            logf_("  point %d type %.0f: along %.1f m, side %.1f m, height %.1f m -> %.1f E %.1f N of rotunda",
                  i, type, lon_m, lat_m, h, e, n);
        // passenger doors: main exits (type 0) and the other passenger doors (type 2, e.g. PMDG 777 L1)
        int t = (int)type;
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0) out[k++] = {i, lon_m, lat_m, h, e, n};
    }
    // A front main-deck door far ahead of the next one, with the aircraft's real doors behind it, is bad data
    // (Asobo 747-8i: its "main exit" 71.2 m ahead of the reference, in front of the nose; its L1 is listed at
    // 20.9 m - seen at EDDF A69). Drop it, if at least two main-deck doors stay (an aircraft listing only L1 and
    // a rear door is left alone).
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

// ------------------------------------------------------------------- control --
static Ac g_ac;
static double g_tick = 0, g_lastStatus = 0;
static bool g_near = false;
static int g_attachCount = 0, g_detachCount = 0;
static double g_dockDeadline = 0;

// Normal jetway as reported by the sim (exact positions and status).
struct NativeJw { bool valid; double lat, lon, hdg; int status, door; double hx, hy, hz; };
static NativeJw g_nat = {false};
static bool g_verboseJw = false;
static bool g_dockPending = false;
// full stands: automatic docking state
static double g_arriveSince = -1;
static bool g_arrived = false;
static bool g_hasMoved = false;   // the aircraft has moved since the flight loaded (so "parked" means it arrived)
static int g_gsxPrevB = 0, g_gsxPrevD = 0, g_gsxPrevDep = 0, g_prevBeacon = -1;

// World position (E/N of our rotunda) of the door the normal jetway is attached to.
static bool nativeAnchor(double &e, double &n, double &h) {
    if (!g_nat.valid || cfg("USE_JETWAY_DATA") < 1) return false;
    // SecondaryHandle = where the normal jetway's head touches the door, relative to that
    // jetway (x right, y up, z forward) - confirmed live: puts our cab exactly on L1.
    double sc = cfg("JW_SCALE"), x = g_nat.hx * sc, z = g_nat.hz * sc, fwd, right;
    switch ((int)cfg("JW_FRAME")) {
        case 1: right = -x; fwd = z; break;
        case 2: right = z; fwd = x; break;
        case 3: right = -z; fwd = x; break;
        default: right = x; fwd = z; break;
    }
    double hd = g_nat.hdg * D2R, je, jn;
    toEN(g_nat.lat, g_nat.lon, je, jn);
    e = je + fwd * sin(hd) + right * cos(hd);
    n = jn + fwd * cos(hd) - right * sin(hd);
    h = g_nat.hy * sc;
    return true;
}

static bool beginDock(Door t, int pos);
static void dock() {
    Door d[16];
    int n = readDoors(g_ac, d, 16, true);
    if (!n) { logf_("dock: no left passenger doors found (DOOR_TYPE %.0f)", cfg("DOOR_TYPE")); return; }
    double ne, nn;
    toEN(cfg("NATIVE_DOOR_LAT"), cfg("NATIVE_DOOR_LON"), ne, nn);
    int nat = 0;
    for (int i = 1; i < n; i++)
        if (hypot(d[i].e - ne, d[i].n - nn) < hypot(d[nat].e - ne, d[nat].n - nn)) nat = i;
    if (g_nat.valid && cfg("USE_JETWAY_DATA") >= 1)
        for (int i = 0; i < n; i++) if (d[i].idx == g_nat.door) nat = i;   // the sim tells us the exact door
    double ae, an, ah;
    bool anchored = nativeAnchor(ae, an, ah);
    logf_("dock: normal jetway serves point %d%s", d[nat].idx, anchored ? " (from the sim's jetway data)" : "");
    g_natDoor = d[nat].idx; g_natDoorKnown = true; J->hoodFitted = false;
    if (anchored) {
        // Move every door by the same amount so the normal jetway's door sits exactly on its
        // real contact point: door spacing comes from the aircraft itself, so the aircraft's
        // reference point drops out (no per-aircraft offsets needed).
        double de = ae - d[nat].e, dn = an - d[nat].n, dh = ah - d[nat].h;
        logf_("  anchor: real door is %.2f m E, %.2f m N, %.2f m up from the computed one", de, dn, dh);
        // remember it in the aircraft's own frame, for docking later without the normal jetway
        double fe0 = sin(g_ac.hdg * D2R), fn0 = cos(g_ac.hdg * D2R);
        g_shiftAlong = de * fe0 + dn * fn0; g_shiftSide = de * fn0 - dn * fe0; g_shiftUp = dh; g_shiftValid = true;
        for (int i = 0; i < n; i++) { d[i].e += de; d[i].n += dn; d[i].h += dh; }
    } else if (g_shiftValid) {
        double fe0 = sin(g_ac.hdg * D2R), fn0 = cos(g_ac.hdg * D2R);
        double de = g_shiftAlong * fe0 + g_shiftSide * fn0, dn = g_shiftAlong * fn0 - g_shiftSide * fe0;
        logf_("  no normal jetway attached - using the last measured door correction (%.2f m along, %.2f m side)", g_shiftAlong, g_shiftSide);
        for (int i = 0; i < n; i++) { d[i].e += de; d[i].n += dn; d[i].h += g_shiftUp; }
    }
    // doors numbered from the front (1 = L1) for the EFB app
    int order[16];
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
    setA("NDOORS", n);
    double upperMask = 0;
    for (int i = 0; i < n; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) upperMask += pow(2.0, i);
    setA("DOOR_UPPER", upperMask);   // bit i set = door i+1 (from the front) is on the upper deck
    for (int i = 0; i < n; i++) if (order[i] == nat) setA("NATIVE_DOOR", g_nat.valid ? i + 1 : 0);   // normal jetway's door for the app
    int sel = (int)getA("DOOR_SEL"), tgt = -1;
    if (sel >= 1 && sel <= n) {
        tgt = order[sel - 1];
        if (tgt == nat && g_nat.valid) { logf_("dock: door %d is in use by the normal jetway", sel); setA("MSG", 2); return; }
    } else if (getA("UPPER") >= 1 && upperMask > 0) {
        // upper deck (A380, 747): the front-most upper-deck door (U1)
        for (int i = 0; i < n && tgt < 0; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) tgt = order[i];
        logf_("  upper deck chosen in the app -> point %d", d[tgt].idx);
    } else {
        // auto: the neighbouring main-deck door on the side where our rotunda stands, so the
        // two tunnels never cross. Our rotunda towards the nose -> the door in front of the
        // normal jetway's (e.g. F4); towards the tail -> the door behind it (e.g. F6).
        double ne2, nn2;
        toEN(STANDS[g_stand].nativeLat, STANDS[g_stand].nativeLon, ne2, nn2);
        double fe1 = sin(g_ac.hdg * D2R), fn1 = cos(g_ac.hdg * D2R);
        bool front = -(ne2 * fe1 + nn2 * fn1) > 0;
        logf_("  our rotunda is on the %s side of the normal one -> door %s", front ? "nose" : "tail", front ? "in front" : "behind");
        for (int i = 0; i < n; i++) {
            if (d[i].h >= cfg("UPPER_DECK_H")) continue;
            double gap = d[i].lon_m - d[nat].lon_m;
            if (front ? gap > 1 : (gap < -1 && gap > -cfg("MAX_DOOR_GAP")))
                if (tgt < 0 || fabs(gap) < fabs(d[tgt].lon_m - d[nat].lon_m)) tgt = i;
        }
        // tail side and no usable door behind (GSX parks with door 2 at the normal jetway):
        // the upper deck is above the normal jetway, so U1 is the one door ours can still take
        if (tgt < 0 && !front && upperMask > 0) {
            for (int i = 0; i < n && tgt < 0; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) tgt = order[i];
            logf_("  no main-deck door behind - taking the upper deck instead (point %d)", d[tgt].idx);
        }
    }
    if (tgt < 0) { logf_("dock: no free door on our side of the normal jetway's door - staying parked"); setA("MSG", 1); return; }
    int pos = 0;
    for (int i = 0; i < n; i++) if (order[i] == tgt) pos = i + 1;
    if (beginDock(d[tgt], pos)) setA("DOOR_NOW", pos);
}

// Start the docking sequence of jetway J to door t (pos = its number from the front).
static bool beginDock(Door t, int pos) {
    Pose p;
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    t.e += fe * cfg("ALONG_OFFSET");
    t.n += fn * cfg("ALONG_OFFSET");
    if (!solve(t.e, t.n, t.h, g_ac.hdg, p)) { logf_("dock: %s - point %d out of reach", J->name, t.idx); setA("MSG", 3); return false; }
    setA("MSG", 0);
    J->door = pos; J->hoodPoint = t.idx;
    logf_("dock: jetway %s to point %d (door %d from the front)  (ROT %.1f TILT %.1f EXT %.1f CAB %.1f LEG %.1f)",
          J->name, t.idx, pos, p.rot, p.tilt, p.ext2, p.cab, p.leg);
    setHood(0);
    p.cab += cfg("CAB_YAW_ADD") / 3.6;
    J->seq.goal = {p.rot, p.tilt, 100 - p.tilt + cfg("CAB_PITCH_ADD") / TILT_MAX * 50, p.ext2, p.ext3, p.cab, p.leg};
    J->seq.active = true; J->seq.out = true; J->seq.phase = 1; J->seq.until = 0; J->seq.steered = false;
    logf_("dock: step 1 - swing");
    // lean the cab like the sim's own jetway does on a sloping sill (door orientation from the sim)
    double dp = g_aiCtx ? 0 : aVar("INTERACTIVE POINT PITCH", t.idx, "degrees");
    double db = g_aiCtx ? 0 : aVar("INTERACTIVE POINT BANK", t.idx, "degrees");
    double slope = cfg("CABROLL_FROM") >= 1 ? db : dp;
    double roll = slope * cfg("CABROLL_SIGN");
    if (dp == 0 && db == 0) roll = cfg("CABROLL_FIXED");   // e.g. PMDG 777: no door slope from the sim
    roll = fmax(-cfg("CABROLL_MAX"), fmin(cfg("CABROLL_MAX"), roll));
    setL("CABROLL", 50 + roll / cfg("CABROLL_MAX") * 50);
    logf_("  door orientation: pitch %.2f bank %.2f -> cab roll %.2f deg", dp, db, roll);
    J->docked = true;
    J->hoodAt = -1;   // the canopy follows when the head has turned (end of the sequence)
    J->parkAt = -1;
    return true;
}

// Full stand: both jetways are ours. The one nearer the nose takes the front door, the
// other the next door behind it - or the upper deck (U1) when chosen in the app - so the
// tunnels never cross. A door picked in the app overrides that per jetway.
static bool isFrontJw(int k) {
    if (g_nOurs < 2) return true;   // single stand: its one jetway takes the front door
    double fe = sin(g_ac.hdg * D2R), fn = cos(g_ac.hdg * D2R);
    auto along = [&](const Jw &j) {
        double n = (j.lat - g_ac.lat) * 111320.0, e = (j.lon - g_ac.lon) * 111320.0 * cos(g_ac.lat * D2R);
        return e * fe + n * fn;
    };
    return along(g_jw[k]) > along(g_jw[1 - k]);
}
static int sortDoors(Door *d, int n, int *order) {   // front to back; publishes the list for the app
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (d[order[j]].lon_m > d[order[i]].lon_m) { int t = order[i]; order[i] = order[j]; order[j] = t; }
    double upperMask = 0;
    for (int i = 0; i < n; i++) if (d[order[i]].h >= cfg("UPPER_DECK_H")) upperMask += pow(2.0, i);
    setA("NDOORS", n);
    setA("DOOR_UPPER", upperMask);   // bit i set = door i+1 (from the front) is on the upper deck
    return (int)upperMask;
}
// One door, two jetways: which one should take it? The rotundas sit differently at every stand, so
// "the one nearer the nose" can send a tunnel straight past (or through) the other, parked jetway
// (seen: D49, narrow-body). Score each: 0 = can't reach the door, 1 = reaches but crosses the other
// jetway's parked tunnel, 2 = reaches cleanly; between equals the shorter extension wins.
static bool segCross(double ax, double ay, double bx, double by, double cx, double cy, double dx, double dy) {
    auto side = [](double px, double py, double qx, double qy, double rx, double ry) { return (qx - px) * (ry - py) - (qy - py) * (rx - px); };
    return side(ax, ay, bx, by, cx, cy) * side(ax, ay, bx, by, dx, dy) < 0 && side(cx, cy, dx, dy, ax, ay) * side(cx, cy, dx, dy, bx, by) < 0;
}
static int jwFit(Jw &j, const Jw &other, double e, double n, double h, double hdg, double &ext) {
    Jw *keep = J;
    J = &j;
    Pose p;
    double fe = sin(hdg * D2R), fn = cos(hdg * D2R);
    bool ok = solve(e + fe * cfg("ALONG_OFFSET"), n + fn * cfg("ALONG_OFFSET"), h, hdg, p);
    J = keep;
    if (!ok) return 0;
    ext = p.ext2;
    double on = (other.lat - j.lat) * 111320.0, oe = (other.lon - j.lon) * 111320.0 * cos(j.lat * D2R);
    double L = PITCH_OFF + PIVOT_LEN + CAB_FWD;   // the other jetway, parked (retracted), pointing to its park bearing
    double pe = oe + sin(other.park * D2R) * L, pn = on + cos(other.park * D2R) * L;
    return segCross(0, 0, e, n, oe, on, pe, pn) ? 1 : 2;
}
static int pickJw(const int sc[2], const double ext[2]) {
    if (sc[0] != sc[1]) return sc[0] > sc[1] ? 0 : 1;
    return ext[0] <= ext[1] ? 0 : 1;
}

static void dockFull(int k) {
    J = &g_jw[k];
    if (J->docked || (J->seq.active && J->seq.out)) { logf_("dock: jetway %s is already docked or docking", J->name); return; }
    bool front = isFrontJw(k);
    Door d[16];
    int n = readDoors(g_ac, d, 16, true);
    if (!n) { logf_("dock: no left passenger doors found"); return; }
    if (g_shiftValid) {   // correction measured earlier against a sim jetway, if any
        double fe0 = sin(g_ac.hdg * D2R), fn0 = cos(g_ac.hdg * D2R);
        double de = g_shiftAlong * fe0 + g_shiftSide * fn0, dn = g_shiftAlong * fn0 - g_shiftSide * fe0;
        for (int i = 0; i < n; i++) { d[i].e += de; d[i].n += dn; d[i].h += g_shiftUp; }
    }
    int order[16];
    int upper = sortDoors(d, n, order);
    auto isUp = [&](int pos) { return (upper >> (pos - 1)) & 1; };
    int sel = (int)getA(front ? "DOOR_SEL_1" : "DOOR_SEL_2"), pos = 0;
    double halfW = 0;   // fuselage half width at the doors (m)
    for (int i = 0; i < n; i++) halfW = fmax(halfW, -d[i].lat_m);
    // narrow-body, no door chosen for either jetway: the jetway that suits L1 best takes it
    int narrowPick = -1, firstPos = 0;
    if (g_nOurs == 2 && halfW < cfg("WIDEBODY_HALF_W") && getA("DOOR_SEL_1") < 1 && getA("DOOR_SEL_2") < 1) {
        for (int q = 1; q <= n && !firstPos; q++) if (!isUp(q)) firstPos = q;
        if (firstPos) {
            int sc[2] = {0, 0}, idx = d[order[firstPos - 1]].idx;
            double ext[2] = {1e9, 1e9};
            for (int kk = 0; kk < 2; kk++) {
                J = &g_jw[kk];
                Door dk[16];
                int nk = readDoors(g_ac, dk, 16, false);
                for (int q = 0; q < nk; q++) {
                    if (dk[q].idx != idx) continue;
                    double e = dk[q].e, nn = dk[q].n, hh = dk[q].h;
                    if (g_shiftValid) {
                        double fe0 = sin(g_ac.hdg * D2R), fn0 = cos(g_ac.hdg * D2R);
                        e += g_shiftAlong * fe0 + g_shiftSide * fn0; nn += g_shiftAlong * fn0 - g_shiftSide * fe0; hh += g_shiftUp;
                    }
                    sc[kk] = jwFit(g_jw[kk], g_jw[1 - kk], e, nn, hh, g_ac.hdg, ext[kk]);
                }
            }
            J = &g_jw[k];
            narrowPick = pickJw(sc, ext);
            logf_("dock: narrow-body (fuselage %.1f m wide) - one jetway: %s takes door %d (fit %d/%d, extension %.0f/%.0f)",
                  2 * halfW, g_jw[narrowPick].name, firstPos, sc[0], sc[1], ext[0] < 1e8 ? ext[0] : -1, ext[1] < 1e8 ? ext[1] : -1);
            if (sc[narrowPick] == 0) narrowPick = -1;   // neither reaches: the old rule below
        }
    }
    if (sel >= 1 && sel <= n) pos = sel;
    else if (narrowPick >= 0) {
        if (k != narrowPick) { logf_("dock: jetway %s stays parked", J->name); setA("MSG", 4); return; }
        pos = firstPos;
    }
    else if (!front && halfW < cfg("WIDEBODY_HALF_W")) {
        // narrow-body: one jetway at the front door is enough (its rear door is far behind, and the
        // overwing exits are no boarding doors). A door chosen in the app for jetway 2 still works.
        logf_("dock: narrow-body (fuselage %.1f m wide) - jetway %s stays parked", 2 * halfW, J->name);
        setA("MSG", 4);
        return;
    } else {
        int mainSeen = 0;
        for (int p = 1; p <= n && !pos; p++) {
            if (isUp(p)) continue;
            mainSeen++;
            if (mainSeen == (front ? 1 : 2)) pos = p;      // front: L1, rear: L2
        }
        // rear: only the door right behind L1 (wide-bodies have L2 about 10-15 m behind it)
        if (!front && pos && fabs(d[order[pos - 1]].lon_m - d[order[0]].lon_m) > cfg("MAX_DOOR_GAP")) pos = 0;
        if (!front && getA("UPPER") >= 1)                 // rear jetway to the upper deck (U1)
            for (int p = 1; p <= n; p++) if (isUp(p)) { pos = p; break; }
    }
    logf_("dock: jetway %s is the %s one -> door %d from the front%s", J->name, front ? "front" : "rear", pos, sel ? " (chosen in the app)" : "");
    if (!pos) { logf_("dock: no door for jetway %s - staying parked", J->name); setA("MSG", 1); return; }
    if (g_jw[1 - k].door == pos && (g_jw[1 - k].docked || g_jw[1 - k].seq.active)) {
        logf_("dock: door %d is in use by the other jetway", pos); setA("MSG", 2); return;
    }
    beginDock(d[order[pos - 1]], pos);
}
static void undock() {
    logf_("undock: step 1 - canopy up");
    J->hoodFitted = false;
    setHood(0);
    J->docked = false;
    J->hoodAt = -1;
    J->parkAt = -1;
    J->seq.goal = {rotValue(J->park), 50, 50, 0, 0, 50, restLeg(J->legAdd)};
    J->seq.active = true; J->seq.out = false; J->seq.phase = 1; J->seq.until = g_tick + 3; J->seq.steered = false;
}
static bool nativeAttached() {
    for (int i = 0; i < 16; i++)
        if (aVar("INTERACTIVE POINT JETWAY LEFT BEND", i, "percent") > 5 ||
            aVar("INTERACTIVE POINT JETWAY TOP HORIZONTAL", i, "percent") > 5) return true;
    return false;
}
static void status() {
    logf_("status %s: docked=%d moving=%d | ROT %.1f EXT %.1f CAB %.1f HOOD %.0f", J->name, J->docked, J->seq.active,
          getL("ROT"), getL("EXT2"), getL("CAB"), getL("HOOD"));
}

static void findObject();
static void dockBoth();
static void undockBoth();
static void handleToggle(const char *src);
static volatile int g_toggleReq = 0;   // TOGGLE_JETWAY key events seen (set by onKey)
static void requestJetways();
static void onKey(ID32 event, UINT32, UINT32, UINT32, UINT32, UINT32, PVOID);
static long g_cmdSeq = 0;
static void readCommands() {
    FILE *f = fopen("\\work\\jw2_cmd.txt", "r");
    if (!f) return;
    char line[160];
    long seq = -1;
    if (fgets(line, sizeof line, f)) sscanf(line, "seq %ld", &seq);
    if (seq <= g_cmdSeq) { fclose(f); return; }
    g_cmdSeq = seq;
    logf_("command file #%ld:", seq);
    while (fgets(line, sizeof line, f)) {
        char a[64], b[64];
        double v;
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0]) continue;
        if (sscanf(line, "cfg %63s %lf", a, &v) == 2) {
            logf_(setCfg(a, v) ? "  cfg %s = %.4f" : "  unknown setting %s (%.4f)", a, v);
        } else if (sscanf(line, "%63s %lf", a, &v) == 2) {
            setL(a, v);
            logf_("  set %s%s = %.2f", J->lv, a, v);
        } else if (sscanf(line, "%63s", b) == 1) {
            if (!strcmp(b, "dock")) { if (g_njw == 2) dockBoth(); else dock(); }
            else if (!strcmp(b, "undock")) { if (g_njw == 2) undockBoth(); else undock(); }
            else if (!strcmp(b, "park") || !strcmp(b, "reset")) park();
            else if (!strcmp(b, "status")) status();
            else if (!strcmp(b, "find")) findObject();
            else if (!strcmp(b, "jetways")) { g_verboseJw = true; requestJetways(); }
            else if (!strcmp(b, "hood")) { if (!g_natDoorKnown) { g_natDoor = (int)cfg("HOOD_POINT"); g_natDoorKnown = true; } J->hoodFitted = hoodFromNative(true); }
            else if (!strcmp(b, "jwdock")) { g_dockPending = true; g_dockDeadline = g_tick + 60; g_nat.valid = false; requestJetways(); }
            else if (!strcmp(b, "doors")) { Door d[16]; readDoors(g_ac, d, 16, true); }
            else if (!strcmp(b, "cfg")) for (auto &c : CFG) logf_("  %s = %.5f", c.name, c.v);
            else logf_("  ? %s", line);
        }
    }
    fclose(f);
}

// Wheels: the model's own wheel animations do not run on this object, so steer and roll
// them from here. Mirror the model's smoothing (same speeds as in the model XML) to know
// how the wheel bogie moves, then point the wheels along that movement and roll them.
static double approach(double cur, double tgt, double maxStep) {
    double d = tgt - cur;
    return cur + (d > maxStep ? maxStep : (d < -maxStep ? -maxStep : d));
}
static void updateWheels(double dt) {
    double tRot = getL("ROT"), tE2 = getL("EXT2"), tE3 = getL("EXT3"), tCab = getL("CAB");
    if (!J->wheelInit) { J->curRot = tRot; J->curE2 = tE2; J->curE3 = tE3; J->curCab = tCab; J->curTilt = getL("TILT"); J->wheelInit = true; setL("WHEEL_ROLL", 50); return; }
    J->curCab = approach(J->curCab, tCab, 3.0 * dt);   // JW2_CAB speed
    J->curTilt = approach(J->curTilt, getL("TILT"), getL("TILT_SPEED") * dt);
    double oRot = J->curRot, oE = J->curE2 + J->curE3;
    J->curRot = approach(J->curRot, tRot, 1.2 * dt);   // JW2_ROT speed
    J->curE2 = approach(J->curE2, tE2, 4.0 * dt);      // JW2_EXT2 speed
    J->curE3 = approach(J->curE3, tE3, 4.0 * dt);
    double s = PITCH_OFF + (J->curE2 + J->curE3) / 100 * EXT_MAX + 8.688;   // wheels: distance from the rotunda
    double along = (J->curE2 + J->curE3 - oE) / 100 * EXT_MAX;
    double perp = s * (J->curRot - oRot) * 3.6 * D2R;
    double dist = hypot(along, perp);
    if (dist < 0.005) return;   // standing still: keep steering and roll
    double a = atan2(perp, along) / D2R, dir = 1;
    if (a > 90) { a -= 180; dir = -1; } else if (a < -90) { a += 180; dir = -1; }
    J->steer = 50 + cfg("WHEEL_STEER_SIGN") * a / 90 * 50;
    J->rollDeg += cfg("WHEEL_ROLL_SIGN") * dir * dist / (2 * M_PI * 0.685) * 360;
    setL("WHEEL_STEER", J->steer);
    setL("WHEEL_ROLL", fmax(0, fmin(100, 50 + J->rollDeg / 36)));
}

// Before the jetway drives (swing or extend / retract), its wheels first turn to the direction it will go,
// as a real jetway's do (from EDDF / KLAS); the model turns them at 60 %/s, so give it up to 2 s.
static bool steerFirst(double tRot, double tE2, double tE3) {
    if (J->seq.steered) return g_tick >= J->seq.until;
    J->seq.steered = true;
    double along = (tE2 + tE3 - J->curE2 - J->curE3) / 100 * EXT_MAX;
    double perp = (PITCH_OFF + (J->curE2 + J->curE3) / 100 * EXT_MAX + 8.688) * (tRot - J->curRot) * 3.6 * D2R;
    if (hypot(along, perp) < 0.05) return true;
    double a = atan2(perp, along) / D2R;
    if (a > 90) a -= 180; else if (a < -90) a += 180;
    double st = 50 + cfg("WHEEL_STEER_SIGN") * a / 90 * 50;
    if (fabs(st - J->steer) < 3) return true;
    J->seq.until = g_tick + (fabs(st - J->steer) > 60 ? 2 : 1);
    J->steer = st; setL("WHEEL_STEER", st);
    return false;
}
static void nextPhase(int ph) { J->seq.phase = ph; J->seq.steered = false; }

// Extend / retract: telescopes, tilt and wheel leg together (from KLAS). The model moves each at its own speed;
// the leg (8 %/s) was much faster than the tilt (4 %/s, 1.2 deg/s): when the tunnel tilted down the wheels
// lifted off the ground long before it got there. Now the tilt takes as long as the telescopes (or its normal
// speed, if that takes longer), and every second (this runs once per second) the leg is sent to where the wheel
// must be one second later, at the speed that gets it there in that second: the wheels follow on the ground.
static void move(const SeqPose &g) {
    auto changed = [](const char *n, double v) { return fabs(getL(n) - v) > 0.01; };
    if (changed("EXT2", g.ext2) || changed("EXT3", g.ext3) || changed("TILT", g.tilt)) {   // the move starts
        double dT = fabs(g.tilt - J->curTilt);
        double T = fmax(fmax(fabs(g.ext2 - J->curE2) / 4.0, fabs(g.ext3 - J->curE3) / 4.0), fmax(dT / cfg("TILT_SPEED"), 1.0));
        setL("TILT_SPEED", fmax(dT / T, 0.2));
        setL("EXT2", g.ext2); setL("EXT3", g.ext3); setL("TILT", g.tilt); setL("TILT_INV", g.tiltInv);
    }
    double tn = approach(J->curTilt, g.tilt, getL("TILT_SPEED")), e2n = approach(J->curE2, g.ext2, 4.0),
           e3n = approach(J->curE3, g.ext3, 4.0);
    bool last = fabs(tn - g.tilt) < 0.01 && fabs(e2n - g.ext2) < 0.01 && fabs(e3n - g.ext3) < 0.01;
    double leg = last ? g.leg : legValue((tn - 50) / 50 * TILT_MAX, (e2n + e3n) / 100 * EXT_MAX);
    setL("LEG_SPEED", fmax(fabs(leg - getL("LEG")), 0.2)); setL("LEG", leg);
}

// One step of the docking / undocking sequence (called once per second, after the
// simulation of the model's movement, so "reached" means the jetway is really there).
static void runSequence() {
    if (!J->seq.active) return;
    const SeqPose &g = J->seq.goal;
    auto reached = [](double cur, double tgt) { return fabs(cur - tgt) < 0.15; };
    if (J->seq.out) {
        switch (J->seq.phase) {
        case 1: if (!steerFirst(g.rot, J->curE2, J->curE3)) break;
            setL("ROT", g.rot);
            if (reached(J->curRot, g.rot)) { nextPhase(2); logf_("dock: step 2 - turn the head"); }
            break;
        case 2: setL("CAB", g.cab);
            if (reached(J->curCab, g.cab)) { nextPhase(3); logf_("dock: step 3 - extend"); }
            break;
        case 3: if (!steerFirst(J->curRot, g.ext2, g.ext3)) break;
            move(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) { J->seq.active = false; J->hoodAt = g_tick + 2; logf_("dock: step 4 - canopy"); }
            break;
        }
    } else {
        switch (J->seq.phase) {
        case 1: if (g_tick >= J->seq.until) { nextPhase(2); logf_("undock: step 2 - retract"); } break;
        case 2: if (!steerFirst(J->curRot, g.ext2, g.ext3)) break;
            move(g);
            if (reached(J->curE2, g.ext2) && reached(J->curE3, g.ext3) && reached(J->curTilt, g.tilt)) { nextPhase(3); logf_("undock: step 3 - head straight"); }
            break;
        case 3: setL("CAB", g.cab);
            if (reached(J->curCab, g.cab)) { nextPhase(4); logf_("undock: step 4 - swing to park"); }
            break;
        case 4: if (!steerFirst(g.rot, J->curE2, J->curE3)) break;
            setL("ROT", g.rot);
            if (reached(J->curRot, g.rot)) { J->seq.active = false; J->door = 0; if (g_njw < 2) setA("DOOR_NOW", 0); logf_("jetway %s parked (end of undock)", J->name); }
            break;
        }
    }
}

static void selectStand(int i) {
    const Stand &st = STANDS[i];
    setCfg("NATIVE_DOOR_LAT", st.nativeLat); setCfg("NATIVE_DOOR_LON", st.nativeLon);   // rough fallback only
    if (st.lvA) {   // jetway A on the sim jetway's spot (+ the second jetway at a double stand)
        static char nameA[8];
        snprintf(nameA, sizeof nameA, "%sA", st.name);
        initJw(g_jw[0], nameA, st.lvA, st.nativeLat, st.nativeLon, st.aHeading, st.aPark);
        g_jw[0].legAdd = st.legAdd;
        if (st.lv) { initJw(g_jw[1], st.name, st.lv, st.lat, st.lon, st.heading, st.parkBearing); g_nOurs = 2; }
        else g_nOurs = 1;
        g_njw = 2;
    } else {
        initJw(g_jw[0], st.name, st.lv, st.lat, st.lon, st.heading, st.parkBearing);
        g_njw = 1;
    }
    J = &g_jw[0];
    g_attached = false; g_nat.valid = false; g_dockPending = false;
    g_arriveSince = -1; g_arrived = false; g_gsxPrevB = g_gsxPrevD = g_gsxPrevDep = 0; g_prevBeacon = -1;
    logf_("aircraft at stand %s%s", st.name, !st.lv ? " (single stand: its jetway is ours)" : " (double stand: both jetways are ours)");
    findObject();
}

// At load, put every stand's jetway in its parked position (the model cannot do it itself).
static void parkOne(const char *lv, double heading, double parkBearing, double legAdd) {
    double a = wrap180((heading + cfg("OBJ_ROT_OFFSET") - parkBearing) * cfg("ROT_SIGN"));
    setLP(lv, "ROT", 50 + a / 3.6); setLP(lv, "TILT", 50); setLP(lv, "TILT_INV", 50);
    setLP(lv, "EXT2", 0); setLP(lv, "EXT3", 0); setLP(lv, "CAB", 50); setLP(lv, "LEG", restLeg(legAdd));
    setLP(lv, "WHEEL_STEER", 50); setLP(lv, "WHEEL_ROLL", 50);
    setLP(lv, "TILT_SPEED", cfg("TILT_SPEED")); setLP(lv, "LEG_SPEED", cfg("LEG_SPEED"));
    const char *hood[] = {"HOOD", "HOOD_LINK_BEND_L", "HOOD_LINK_BEND_R", "HOOD_LINK_DEPLOYMENT_L",
                          "HOOD_LINK_DEPLOYMENT_R", "HOOD_LINK_HORIZONTAL_TOP", "HOOD_LINK_VERTICAL_TOP"};
    for (const char *h : hood) setLP(lv, h, 0);
    setLP(lv, "READY", 1);
}
static void parkAll() {
    int n = 0;
    for (int i = 0; i < NSTANDS; i++) {
        const Stand &st = STANDS[i];
        if (!standOn(i)) continue;
        if (st.lv) { parkOne(st.lv, st.heading, st.parkBearing, 0); n++; }
        if (st.lvA) { parkOne(st.lvA, st.aHeading, st.aPark, st.legAdd); n++; }
    }
    logf_("parked all %d jetways", n);
}

// Per-second work for jetway J: wheels, docking steps, canopy, delayed park.
static void serviceJw() {
    if (!J->parked) { J->parked = true; park(); }
    updateWheels(1.0);
    runSequence();
    if (J->hoodAt > 0 && g_tick >= J->hoodAt) {
        J->hoodAt = -1; J->hoodFitted = hoodFromNative(true);
        if (!J->hoodFitted) setHood(100);
        logf_(J->hoodFitted ? "canopy down on %s (fitted)" : "canopy down on %s (fully closed - no fit values)", J->name);
    }
    else if (J->docked && J->hoodAt < 0 && J->hoodFitted) hoodFromNative(false);
    if (J->parkAt > 0 && g_tick >= J->parkAt) { J->parkAt = -1; park(); }
}
static int jwState(const Jw &j) { return j.seq.active ? 2 : (j.docked ? (j.hoodAt < 0 ? 3 : 2) : 1); }
static void dockBoth() { for (int k = 0; k < g_nOurs; k++) dockFull(k); }
static void undockBoth() { for (int k = 0; k < g_nOurs; k++) { J = &g_jw[k]; if (J->docked || (J->seq.active && J->seq.out)) undock(); } }
static bool anyDocked() {
    for (int k = 0; k < g_nOurs; k++) if (g_jw[k].docked || (g_jw[k].seq.active && g_jw[k].seq.out)) return true;
    return false;
}

// Full stands have no sim jetway, so GSX cannot operate one. Dock like a real ground crew does:
// on arrival (parked after taxiing in, brake set, engines off - not at flight start) and when GSX boarding / deboarding is requested;
// retract when the beacon comes on, GSX departure is requested, or the aircraft moves.
static void autoFull() {
    double gs = aVar("GROUND VELOCITY", -1, "knots");
    bool brake = aVar("BRAKE PARKING POSITION", -1, "bool") >= 1;
    bool engines = false;
    for (int e = 1; e <= 4; e++) if (aVar("GENERAL ENG COMBUSTION", e, "bool") >= 1) engines = true;
    int beacon = aVar("LIGHT BEACON", -1, "bool") >= 1 ? 1 : 0;
    int b = (int)calc("(L:FSDT_GSX_BOARDING_STATE, number)"), d = (int)calc("(L:FSDT_GSX_DEBOARDING_STATE, number)");
    int dep = (int)calc("(L:FSDT_GSX_DEPARTURE_STATE, number)");
    if (gs > 3) g_hasMoved = true;
    if (b != g_gsxPrevB || d != g_gsxPrevD || dep != g_gsxPrevDep || beacon != g_prevBeacon)
        logf_("state: GSX boarding %d deboarding %d departure %d | beacon %d brake %d engines %d moved %d", b, d, dep, beacon, brake, engines, g_hasMoved);
    // only a real arrival: not when a flight starts parked at the stand
    bool settled = g_hasMoved && gs < 0.5 && brake && !engines && !beacon;
    if (!settled) { g_arriveSince = -1; g_arrived = false; }
    else if (g_arriveSince < 0) g_arriveSince = g_tick;
    const char *why = nullptr;
    if (settled && !g_arrived && g_tick - g_arriveSince >= cfg("ARRIVE_DELAY_S")) { g_arrived = true; why = "parked with engines off"; }
    if ((b == 4 || b == 5) && !(g_gsxPrevB == 4 || g_gsxPrevB == 5)) why = "GSX boarding";
    if ((d == 4 || d == 5) && !(g_gsxPrevD == 4 || g_gsxPrevD == 5)) why = "GSX deboarding";
    if (why && gs < 0.5 && !anyDocked()) { logf_("auto: %s - docking both jetways", why); dockBoth(); }
    const char *out = nullptr;
    if (beacon && g_prevBeacon == 0) out = "beacon on";
    if (dep >= 4 && g_gsxPrevDep < 4) out = "GSX departure requested";
    if (gs > 2) out = "aircraft moving";
    if (out && anyDocked()) { logf_("auto: %s - retracting both jetways", out); undockBoth(); }
    g_gsxPrevB = b; g_gsxPrevD = d; g_gsxPrevDep = dep; g_prevBeacon = beacon;
}

static void tickFull() {
    int cmd = (int)getA("CMD");
    if (cmd) {
        setA("CMD", 0);
        int k1 = isFrontJw(0) ? 0 : 1, k2 = 1 - k1;   // app: jetway 1 = front, jetway 2 = rear
        if (g_nOurs < 2 && (cmd == 21 || cmd == 1 || cmd == 22 || cmd == 2)) cmd = 0;   // single stand: no jetway 2
        logf_("EFB: command %d", cmd);
        if (cmd == 4) dockBoth();
        else if (cmd == 5) undockBoth();
        else if (cmd == 11) dockFull(k1);
        else if (cmd == 12) { J = &g_jw[k1]; undock(); }
        else if (cmd == 21 || cmd == 1) dockFull(k2);
        else if (cmd == 22 || cmd == 2) { J = &g_jw[k2]; undock(); }
    }
    for (int k = 0; k < g_nOurs; k++) { J = &g_jw[k]; serviceJw(); }
    if (g_toggleReq) { g_toggleReq = 0; handleToggle("TOGGLE_JETWAY (GSX / sim)"); }
    if (cfg("AUTO") >= 1) autoFull();
    if (((long)g_tick % 2) == 0) requestJetways();   // a retargeted stand has a sim jetway for GSX
    int k1 = isFrontJw(0) ? 0 : 1;
    setA("STATE_1", jwState(g_jw[k1])); setA("DOOR_NOW_1", g_jw[k1].door);
    setA("STATE_2", g_nOurs > 1 ? jwState(g_jw[1 - k1]) : 0); setA("DOOR_NOW_2", g_nOurs > 1 ? g_jw[1 - k1].door : 0);
    if (((long)g_tick % 5) == 0) {   // door list for the app's door buttons
        Door d[16];
        int order[16];
        J = &g_jw[0];
        int n = readDoors(g_ac, d, 16, false);
        if (n) sortDoors(d, n, order);
    }
    if (g_tick - g_lastStatus >= 10) {
        g_lastStatus = g_tick;
        for (int k = 0; k < g_nOurs; k++) { J = &g_jw[k]; if (J->docked || J->hoodAt > 0) status(); }
    }
}

// ---------------------------------------------------------------- AI traffic --
// Option "Jetways for AI traffic": the sim cannot move our jetway A (it is a code-driven model), so
// neither the sim nor BeyondATC can dock it for AI aircraft. Do it here instead: an AI aircraft that
// has stopped at a double stand gets the front jetway on its L1 door (and the other one on L2 when it
// is a wide-body); both retract when its beacon comes on, it moves, or it disappears.
enum { DEF_AI = 3, REQ_AI = 3, AI_PTS = 10 };
struct AiData { double lat, lon, hdg, agl, gs, ground, beacon; double pt[AI_PTS][4]; double fit[AI_PTS][6]; char model[32]; char title[128]; };
// pt: type, x, y, z (feet); fit: the aircraft's own canopy fit per point (bend L/R %, deploy L/R deg, top H/V %)
struct AiStand { bool init; DWORD obj; double stillSince, lastSeen; bool done, req; Ac ac; AiData d; Jw jw[2]; int n; };
static AiStand g_ai[NSTANDS];
static DWORD g_aiSeenObj[NSTANDS];
static double g_aiSeenDist[NSTANDS];
static AiData g_aiSeen[NSTANDS];
static bool g_aiOnPrev = false;

// L1 -> L2 distance (m) for an estimated L2, by the aircraft's ATC model code (e.g. "ATCCOM.AC_MODEL B788.0.text").
// 787: Boeing ACAP D6-58333 Rev Q (door 1 at 6.30 m from the nose; door 2 at 15.32 / 18.36 / 21.41 m).
// 777, A330-300, A350: AI models that do list L2. Other types: 12.1 m (A350/787-9 spacing).
static double l2Gap(const char *model, const char *title, double halfW) {
    char m[170];   // ATC model + title, upper case (FSLTL models give "787" as ATC model; the variant is in the title)
    snprintf(m, sizeof m, "%.32s %.128s", model, title);
    for (char *c = m; *c; c++) { if (*c >= 'a' && *c <= 'z') *c -= 32; if (*c == '-') *c = '_'; }
    if (strstr(m, "B788")) return 9.0;
    if (strstr(m, "B789")) return 12.1;
    if (strstr(m, "B78X") || strstr(m, "B781")) return 15.1;
    if (strstr(m, "B77") || strstr(m, "B772") || strstr(m, "B773")) return 10.3;
    if (strstr(m, "B74") || strstr(m, "747")) return 13.3;   // FSLTL B748: L2 13.2 m behind L1 (from EDDF)
    if (strstr(m, "A333") || strstr(m, "A34")) return 12.0;  // the A340 has the A330's fuselage
    if (strstr(m, "A35")) return 12.1;
    return halfW >= 3.0 && halfW < 3.25 ? 10.3 : 12.1;   // unknown code: a 777-size fuselage, or the common spacing
}
static int aiDoors(const AiStand &a, Door *out) {   // left passenger doors, relative to jetway J
    const Ac &ac = a.ac;
    double fe = sin(ac.hdg * D2R), fn = cos(ac.hdg * D2R), re = cos(ac.hdg * D2R), rn = -sin(ac.hdg * D2R), ae, an;
    toEN(ac.lat, ac.lon, ae, an);
    int k = 0;
    for (int i = 0; i < AI_PTS; i++) {
        int t = (int)a.d.pt[i][0];
        double x = a.d.pt[i][1], y = a.d.pt[i][2], z = a.d.pt[i][3];
        if (x == 0 && y == 0 && z == 0) continue;
        double lat_m = x * FT * cfg("LAT_SIGN"), lon_m = z * FT * cfg("LON_SIGN"), h = ac.agl + y * FT;
        if ((t == (int)cfg("DOOR_TYPE") || t == (int)cfg("DOOR_TYPE2")) && lat_m < 0)
            out[k++] = {i, lon_m, lat_m, h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
    }
    // A front door far ahead of the next one is bad data (FSLTL B748: L1 listed ~25 m in front of the nose; seen
    // at EDDF B23). No airliner has MAX_DOOR_GAP between its two front main-deck doors: put that door at the type's
    // spacing ahead of the next. Wide-bodies only: a narrow-body's two left doors are front and rear, a whole
    // cabin apart (FSLTL A321neo 31 m, E190 23 m - seen at EDDF). Point 96 = estimated.
    {
        int f = -1, s2 = -1;
        double hw = 0;
        for (int x = 0; x < k; x++) {
            hw = fmax(hw, -out[x].lat_m);
            if (out[x].h >= cfg("UPPER_DECK_H")) continue;
            if (f < 0 || out[x].lon_m > out[f].lon_m) { s2 = f; f = x; }
            else if (s2 < 0 || out[x].lon_m > out[s2].lon_m) s2 = x;
        }
        if (f >= 0 && s2 >= 0 && hw >= cfg("WIDEBODY_HALF_W") && out[f].lon_m - out[s2].lon_m > cfg("MAX_DOOR_GAP")) {
            double lon_m = out[s2].lon_m + l2Gap(a.d.model, a.d.title, -out[s2].lat_m), lat_m = out[s2].lat_m;
            logf_("AI at %s: front door %.1f m ahead of the next one - bad data; L1 estimated %.1f m ahead of it",
                  STANDS[&a - g_ai].name, out[f].lon_m - out[s2].lon_m, lon_m - out[s2].lon_m);
            out[f] = {96, lon_m, lat_m, out[s2].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
        }
    }
    // Simplified AI wide-body models often list only L1 and a door near the tail (seen: FSLTL A380,
    // 787-10, A340-600). Without a door within MAX_DOOR_GAP behind L1, add an estimated L2 at the
    // distance AI models that do list it use: 777 10.3 m (6.2 m fuselage), A330 12.0, A350 12.1,
    // 787-9 12.3 - so 10.3 for a 777-wide fuselage, 12.1 for the others. Point 99 = estimated.
    int l1 = -1;
    double halfW = 0;
    for (int x = 0; x < k; x++) {
        halfW = fmax(halfW, -out[x].lat_m);
        if (out[x].h < cfg("UPPER_DECK_H") && (l1 < 0 || out[x].lon_m > out[l1].lon_m)) l1 = x;   // front-most main-deck door
    }
    // FSLTL A380: its only door point ("front main (left)", 65 ft ahead of the reference) sits on M2, not
    // M1 (seen at E24: M1 behind the cockpit stayed free, the estimated L2 landed on M3). For an A380,
    // a missing M1 is added 11.5 m in front of the front-most door (13 m put the front jetway 1-2 m too far
    // forward, seen at EDDF B46; an iniBuilds A380 has M1 10.1 m ahead of M2); the check below then finds M2
    // as the second door.
    if (l1 >= 0 && k < AI_PTS) {
        char m[170];
        snprintf(m, sizeof m, "%.32s %.128s", a.d.model, a.d.title);
        for (char *c = m; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        if (strstr(m, "A388") || strstr(m, "A380")) {
            bool ahead = false;
            for (int x = 0; x < k; x++) if (x != l1 && out[x].h < cfg("UPPER_DECK_H") && out[x].lon_m - out[l1].lon_m > 3) ahead = true;
            bool behind = false;
            for (int x = 0; x < k; x++) { double g = out[l1].lon_m - out[x].lon_m; if (x != l1 && g > 3 && g <= cfg("MAX_DOOR_GAP")) behind = true; }
            if (!ahead && !behind) {
                double lon_m = out[l1].lon_m + 11.5, lat_m = out[l1].lat_m;
                out[k++] = {98, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
                l1 = k - 1;
            }
        }
    }
    // AI A330 / A340 that lists one main-deck door on the left: that door is L2 (FSLTL A332 lists only 14.0 m
    // ahead of its reference point; the FSLTL A333 models list L1 at 25.9 and L2 at 13.9; the A340 models do the
    // same). Add L1 in front of it - 12.0 m on the -300 / -500 / -600, 8 m on the shorter -200 (tuned live at
    // KBOS E15) - so both jetways dock, instead of only the rear one. Point 97 = estimated.
    if (l1 >= 0 && halfW >= cfg("WIDEBODY_HALF_W") && k < AI_PTS) {
        char m[170];
        snprintf(m, sizeof m, "%.32s %.128s", a.d.model, a.d.title);
        for (char *c = m; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        int mains = 0;
        for (int x = 0; x < k; x++) if (out[x].h < cfg("UPPER_DECK_H")) mains++;
        if (mains == 1 && (strstr(m, "A33") || strstr(m, "A34"))) {
            double gap = (strstr(m, "A332") || strstr(m, "A342")) ? 8.0 : 12.0, lon_m = out[l1].lon_m + gap, lat_m = out[l1].lat_m;
            logf_("AI at %s: A330/A340 with one left door - that is L2; L1 estimated %.1f m in front of it", STANDS[&a - g_ai].name, gap);
            out[k++] = {97, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
            l1 = k - 1;
        }
    }
    if (l1 >= 0 && halfW >= cfg("WIDEBODY_HALF_W") && k < AI_PTS) {
        bool l2 = false;
        for (int x = 0; x < k; x++) {
            double gap = out[l1].lon_m - out[x].lon_m;
            if (x != l1 && gap > 3 && gap <= cfg("MAX_DOOR_GAP")) l2 = true;
        }
        if (!l2) {
            double gap = l2Gap(a.d.model, a.d.title, halfW);
            double lon_m = out[l1].lon_m - gap, lat_m = out[l1].lat_m;
            out[k++] = {99, lon_m, lat_m, out[l1].h, ae + fe * lon_m + re * lat_m, an + fn * lon_m + rn * lat_m};
        }
    }
    return k;
}
static bool aiBusy(const AiStand &a) {
    for (int k = 0; k < a.n; k++) if (a.jw[k].docked || (a.jw[k].seq.active && a.jw[k].seq.out)) return true;
    return false;
}
// Run f for both jetways of AI stand i, with the shared jetway code pointed at them.
template <class F> static void aiWith(int i, F f) {
    AiStand &a = g_ai[i];
    Jw *keepJ = J; Ac keepAc = g_ac; int keepN = g_njw;
    g_aiCtx = true; g_njw = 2; g_ac = a.ac; g_aiFit = a.d.fit;
    for (int k = 0; k < a.n; k++) { J = &a.jw[k]; f(k); }
    g_aiCtx = false; g_aiFit = nullptr; J = keepJ; g_ac = keepAc; g_njw = keepN;
}
static void aiDock(int i) {
    AiStand &a = g_ai[i];
    auto along = [&](const Jw &j) {
        double n = (j.lat - a.ac.lat) * 111320.0, e = (j.lon - a.ac.lon) * 111320.0 * cos(a.ac.lat * D2R);
        return e * sin(a.ac.hdg * D2R) + n * cos(a.ac.hdg * D2R);
    };
    int front = a.n < 2 || along(a.jw[0]) > along(a.jw[1]) ? 0 : 1;
    // every point the aircraft reports (for the log: some AI models leave out L1, or give it another type)
    for (int x = 0; x < AI_PTS; x++) {
        const double *pt = a.d.pt[x];
        if (pt[1] == 0 && pt[2] == 0 && pt[3] == 0) continue;
        logf_("AI at %s:   point %d type %.0f: along %.1f m, side %.1f m, height %.1f m", STANDS[i].name, x, pt[0],
              pt[3] * FT * cfg("LON_SIGN"), pt[1] * FT * cfg("LAT_SIGN"), a.ac.agl + pt[2] * FT);
    }
    // which door each jetway takes: point index for the front and the rear jetway (-1 = stays parked)
    int ptFront = -1, ptRear = -1, ptAlone = -1;
    double halfW = 0;
    {
        Jw *keepJ = J;
        J = &a.jw[0];   // doors relative to some jetway; only their order and size matter here
        Door d[AI_PTS];
        int n = aiDoors(a, d), order[AI_PTS], mainD[AI_PTS], m = 0;
        J = keepJ;
        if (!n) { logf_("AI at %s: the aircraft reports no passenger doors - no jetways", STANDS[i].name); return; }
        for (int x = 0; x < n; x++) order[x] = x;
        for (int x = 0; x < n; x++) for (int y = x + 1; y < n; y++) if (d[order[y]].lon_m > d[order[x]].lon_m) { int t = order[x]; order[x] = order[y]; order[y] = t; }
        for (int x = 0; x < n; x++) halfW = fmax(halfW, -d[x].lat_m);
        for (int x = 0; x < n; x++) if (d[order[x]].h < cfg("UPPER_DECK_H")) mainD[m++] = order[x];
        if (m >= 1) ptFront = d[mainD[0]].idx;
        if (m >= 2 && halfW >= cfg("WIDEBODY_HALF_W") && fabs(d[mainD[1]].lon_m - d[mainD[0]].lon_m) <= cfg("MAX_DOOR_GAP"))
            ptRear = d[mainD[1]].idx;
        // wide-body with one usable door (seen: AI A330 models without L1, so that door is really L2):
        // the rear jetway takes it, the front one stays parked; the front one only if the rear cannot reach
    }
    // two doors, two jetways: the usual pairing (front jetway -> L1, rear -> L2) or the other way round,
    // whichever docks more jetways; then the one that serves L1; then the shorter extensions. The other
    // way round is only allowed when the two tunnels don't cross. (Seen: an A350 at E19 stops so far
    // back that L2 is out of reach for both - L1 then went to the farther jetway at 91% instead of the
    // other at 85%.)
    if (a.n == 2 && ptFront >= 0 && ptRear >= 0) {
        bool ok[2][2] = {{false, false}, {false, false}};   // [jetway][0 = L1, 1 = L2]
        double ext[2][2] = {{0, 0}, {0, 0}}, de[2][2] = {{0, 0}, {0, 0}}, dn[2][2] = {{0, 0}, {0, 0}};
        double fe = sin(a.ac.hdg * D2R), fn = cos(a.ac.hdg * D2R);
        Jw *keepJ = J;
        for (int kk = 0; kk < 2; kk++) {
            J = &a.jw[kk];
            Door d[AI_PTS];
            int n = aiDoors(a, d);
            for (int x = 0; x < n; x++)
                for (int dd = 0; dd < 2; dd++) {
                    if (d[x].idx != (dd ? ptRear : ptFront)) continue;
                    Pose pz;
                    de[kk][dd] = d[x].e + fe * cfg("ALONG_OFFSET"); dn[kk][dd] = d[x].n + fn * cfg("ALONG_OFFSET");
                    ok[kk][dd] = solve(de[kk][dd], dn[kk][dd], d[x].h, a.ac.hdg, pz);
                    ext[kk][dd] = pz.ext2;
                }
        }
        J = keepJ;
        int fr = front, rr = 1 - front;
        int cx = ok[fr][0] + ok[rr][1], cy = ok[rr][0] + ok[fr][1];
        if (ok[rr][0] && ok[fr][1]) {   // swapped and both docked: the tunnels must not cross
            double oe = (a.jw[rr].lon - a.jw[fr].lon) * 111320.0 * cos(a.jw[fr].lat * D2R), on = (a.jw[rr].lat - a.jw[fr].lat) * 111320.0;
            if (segCross(0, 0, de[fr][1], dn[fr][1], oe, on, oe + de[rr][0], on + dn[rr][0])) cy = -1;
        }
        double sx = (ok[fr][0] ? ext[fr][0] : 0) + (ok[rr][1] ? ext[rr][1] : 0), sy = (ok[rr][0] ? ext[rr][0] : 0) + (ok[fr][1] ? ext[fr][1] : 0);
        bool swap = cy > cx || (cy == cx && cy > 0 && ok[rr][0] && !ok[fr][0]) ||
                    (cy == cx && cy == 1 && ok[rr][0] == ok[fr][0] && sy < sx);   // shortest only when one jetway docks
        int l1 = ptFront, l2 = ptRear;
        if (swap) { ptFront = ok[fr][1] ? l2 : -1; ptRear = ok[rr][0] ? l1 : -1; }
        else { ptFront = ok[fr][0] ? l1 : -1; ptRear = ok[rr][1] ? l2 : -1; }
        logf_("AI at %s: two doors - %s pairing (%s->%s, %s->%s)", STANDS[i].name, swap ? "swapped" : "usual",
              a.jw[fr].name, ptFront < 0 ? "-" : (ptFront == l1 ? "L1" : "L2"), a.jw[rr].name, ptRear < 0 ? "-" : (ptRear == l1 ? "L1" : "L2"));
        if (ptFront >= 0 && ptRear < 0 && ptFront == l1) { /* only L1: the one-door choice below picks the jetway */ }
        else if (ptFront < 0 && ptRear < 0 && (ok[0][0] || ok[1][0])) ptFront = l1;   // safety: let the one-door choice try L1
    }
    // one door for two jetways (narrow-body, or a wide-body model without L1, e.g. some AI A330s):
    // the jetway that suits it best takes it
    if (a.n == 2 && ptFront >= 0 && ptRear < 0) {
        int sc[2] = {0, 0};
        double ext[2] = {1e9, 1e9};
        Jw *keepJ = J;
        for (int kk = 0; kk < 2; kk++) {
            J = &a.jw[kk];
            Door d[AI_PTS];
            int n = aiDoors(a, d);
            for (int x = 0; x < n; x++)
                if (d[x].idx == ptFront) sc[kk] = jwFit(a.jw[kk], a.jw[1 - kk], d[x].e, d[x].n, d[x].h, a.ac.hdg, ext[kk]);
        }
        J = keepJ;
        int best = pickJw(sc, ext), pt = ptFront;
        logf_("AI at %s: one usable door (fuselage %.1f m wide) - jetway %s takes it (fit %d/%d)", STANDS[i].name, 2 * halfW,
              a.jw[best].name, sc[0], sc[1]);
        if (sc[best] == 0) { ptFront = -1; logf_("AI at %s: neither jetway reaches that door", STANDS[i].name); }
        else if (best == front) ptFront = pt;
        else { ptRear = pt; ptFront = -1; }
    }
    auto dockTo = [&](int pt) {
        Door d[AI_PTS];
        int n = aiDoors(a, d), pos = 1;
        for (int x = 0; x < n; x++) if (d[x].idx == pt) {
            for (int y = 0; y < n; y++) if (d[y].lon_m > d[x].lon_m) pos++;
            logf_("AI at %s: jetway %s to door %d (fuselage %.1f m wide)", STANDS[i].name, J->name, pos, 2 * halfW);
            beginDock(d[x], pos);
        }
    };
    bool rearDocked = false;
    aiWith(i, [&](int k) {
        int pt = k == front ? ptFront : ptRear;
        if (pt < 0) return;
        dockTo(pt);
        if (k != front) rearDocked = J->docked;
    });
    if (false && ptAlone >= 0 && !rearDocked) {
        logf_("AI at %s: the rear jetway cannot reach it - the front jetway takes it", STANDS[i].name);
        aiWith(i, [&](int k) { if (k == front) dockTo(ptAlone); });
    }
}
static void aiUndock(int i, const char *why) {
    if (!aiBusy(g_ai[i])) return;
    logf_("AI at %s: %s - retracting", STANDS[i].name, why);
    aiWith(i, [&](int) { if (J->docked || (J->seq.active && J->seq.out)) undock(); });
}
static void aiReset() {   // flight load / re-park: everything is parked again, start over
    for (int i = 0; i < NSTANDS; i++) { g_ai[i].init = false; g_ai[i].obj = 0; }
}
static void aiInit(int i) {
    AiStand &a = g_ai[i];
    const Stand &st = STANDS[i];
    static char names[NSTANDS][8];
    snprintf(names[i], sizeof names[i], "%sA", st.name);
    initJw(a.jw[0], names[i], st.lvA, st.nativeLat, st.nativeLon, st.aHeading, st.aPark);
    a.jw[0].legAdd = st.legAdd;
    a.n = st.lv ? 2 : 1;
    if (st.lv) initJw(a.jw[1], st.name, st.lv, st.lat, st.lon, st.heading, st.parkBearing);
    for (int k = 0; k < a.n; k++) { a.jw[k].parked = true; a.jw[k].rotOff = cfg("OBJ_ROT_OFFSET"); }   // parkOthers parked them
    a.init = true; a.obj = 0; a.stillSince = -1; a.lastSeen = 0; a.done = false; a.req = false;
}
// The sim's jetway record of a double stand (it spawns our jetway A) left its rest state: someone -
// BeyondATC or the sim's own AI handling - asked for that jetway. The sim cannot move our model,
// so dock ours now instead of waiting for the aircraft to settle.
static int g_aiJwStatus[NSTANDS];
static void aiDock(int i);
static void aiJetwayRecord(const SIMCONNECT_JETWAY_DATA &j) {
    for (int i = 0; i < NSTANDS; i++) {
        if (!standOn(i)) continue;
        double dn = (j.Lla.Latitude - STANDS[i].nativeLat) * 111320.0;
        double de = (j.Lla.Longitude - STANDS[i].nativeLon) * 111320.0 * cos(j.Lla.Latitude * D2R);
        if (hypot(de, dn) > 10) continue;
        int prev = g_aiJwStatus[i];
        g_aiJwStatus[i] = j.Status;
        if (i == g_stand || j.Status == prev) return;
        logf_("AI at %s: sim jetway status %d -> %d (attached object %lu)", STANDS[i].name, prev, j.Status, j.AttachedObjectId);
        if (prev == 0 && j.Status != 0) {
            AiStand &a = g_ai[i];
            if (!a.init) aiInit(i);
            a.req = true;
            if (a.obj && !a.done) { a.done = true; logf_("AI at %s: jetway requested - docking now", STANDS[i].name); aiDock(i); }
        }
        return;
    }
}
// EHAM's parking spots as the sim has them (the airport files that are really loaded). An AI aircraft
// belongs to a double stand only when that stand's own spot is the parking spot nearest to it - the
// distance to a jetway alone also caught aircraft on the stand next door (seen: G4's jetway on a 737
// parked beside G4).
enum { DEF_FAC = 4, REQ_FAC = 4, MAX_PARK = 800 };
struct ParkSpot { double lat, lon; float r; int num; };
static ParkSpot g_park[MAX_PARK];
static int g_nPark = 0, g_standPark[NSTANDS];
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
        // BIAS_X / BIAS_Z: metres east / north of the airport reference point (filled in at the end)
        g_park[g_nPark++] = {v->bz, v->bx, v->radius, (int)v->number};
    }
}
static void onFacilityEnd() {
    if (g_apLat == 0 && g_apLon == 0) { logf_("parking spots: no airport data from the sim - using the jetway distance"); return; }
    for (int k = 0; k < g_nPark; k++) {   // stored metres north / east until now
        double n = g_park[k].lat, e = g_park[k].lon;
        g_park[k].lat = g_apLat + n / 111320.0;
        g_park[k].lon = g_apLon + e / (111320.0 * cos(g_apLat * D2R));
    }
    int matched = 0;
    for (int i = 0; i < NSTANDS; i++) {
        g_standPark[i] = -1;
        int num = atoi(STANDS[i].name + 1);
        double best = 80;
        for (int k = 0; k < g_nPark; k++) {
            if (g_park[k].num != num) continue;
            double dn = (g_park[k].lat - STANDS[i].nativeLat) * 111320.0;
            double de = (g_park[k].lon - STANDS[i].nativeLon) * 111320.0 * cos(g_apLat * D2R);
            double d = hypot(de, dn);
            if (d < best) { best = d; g_standPark[i] = k; }
        }
        if (g_standPark[i] >= 0) matched++;
        else logf_("parking spots: no spot found for stand %s", STANDS[i].name);
    }
    g_parkOk = matched >= NSTANDS / 2;
    logf_("parking spots: %d at EHAM, %d of %d double stands matched%s", g_nPark, matched, NSTANDS,
          g_parkOk ? "" : " - too few, using the jetway distance");
}
static void requestParking() {
    g_parkAsked = true; g_nPark = 0; g_apLat = g_apLon = 0;
    SimConnect_RequestFacilityData(g_sim, DEF_FAC, REQ_FAC, "EHAM", "");
}
// The double stand an aircraft at (lat, lon) is parked on, or -1.
static int aiStandAt(double lat, double lon) {
    if (g_parkOk) {
        int bestK = -1;
        double best = 1e9, c = cos(lat * D2R);
        for (int k = 0; k < g_nPark; k++) {
            double d = hypot((g_park[k].lat - lat) * 111320.0, (g_park[k].lon - lon) * 111320.0 * c);
            if (d < best) { best = d; bestK = k; }
        }
        if (bestK < 0 || best > fmax(25.0, g_park[bestK].r)) return -1;   // not on a parking spot
        for (int i = 0; i < NSTANDS; i++) if (standOn(i) && g_standPark[i] == bestK) return i;
        return -1;                                                       // on some other stand
    }
    int best = -1;
    double bestD = cfg("NEAR_M");
    for (int i = 0; i < NSTANDS; i++) {
        if (!standOn(i)) continue;
        double dn = (lat - STANDS[i].nativeLat) * 111320.0, de = (lon - STANDS[i].nativeLon) * 111320.0 * cos(lat * D2R);
        double dd = hypot(de, dn);
        if (dd < bestD) { bestD = dd; best = i; }
    }
    return best;
}

// One aircraft from the list the sim sends: remember it for the double stand it is parked on.
static void onAi(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *r) {
    const AiData *o = (const AiData *)&r->dwData;
    if (fabs(o->lat - g_ac.lat) * 111320.0 < 1 && fabs(o->lon - g_ac.lon) * 68000.0 < 1) o = nullptr;   // the user's aircraft
    if (o) {
        int best = aiStandAt(o->lat, o->lon);
        if (best >= 0) {
            double bestD = hypot((o->lat - STANDS[best].nativeLat) * 111320.0, (o->lon - STANDS[best].nativeLon) * 111320.0 * cos(o->lat * D2R));
            if (bestD < g_aiSeenDist[best]) { g_aiSeenDist[best] = bestD; g_aiSeenObj[best] = r->dwObjectID; g_aiSeen[best] = *o; }
        }
    }
    if (r->dwentrynumber < r->dwoutof) return;
    // last one of the list: update every double stand
    for (int i = 0; i < NSTANDS; i++) {
        if (!standOn(i) || i == g_stand) continue;
        AiStand &a = g_ai[i];
        if (!g_aiSeenObj[i]) {
            if (a.obj) { aiUndock(i, "aircraft gone"); a.obj = 0; }
            continue;
        }
        if (!a.init) aiInit(i);
        if (a.obj != g_aiSeenObj[i]) {
            if (a.obj) aiUndock(i, "another aircraft");
            a.obj = g_aiSeenObj[i]; a.stillSince = -1; a.done = false;
            if (g_aiJwStatus[i] == 0) a.req = false;
            logf_("AI at %s: aircraft %lu", STANDS[i].name, a.obj);
        }
        a.d = g_aiSeen[i]; a.lastSeen = g_tick;
        a.ac = {a.d.lat, a.d.lon, a.d.hdg, a.d.agl * FT};
        bool still = a.d.gs < 0.5 && a.d.ground >= 1, beacon = a.d.beacon >= 1;
        if (!still) a.stillSince = -1; else if (a.stillSince < 0) a.stillSince = g_tick;
        if (aiBusy(a) && (beacon || a.d.gs > 1)) aiUndock(i, beacon ? "beacon on" : "aircraft moving");
        else if (!a.done && a.req && still) { a.done = true; logf_("AI at %s: jetway requested - docking now", STANDS[i].name); aiDock(i); }
        else if (!a.done && still && !beacon && g_tick - a.stillSince >= cfg("AI_DELAY_S")) { a.done = true; aiDock(i); }
    }
}
enum { REQ_SCAN = 5 };
static int g_nPresent = -1;
static void scanJetways() {
    SimConnect_RequestDataOnSimObjectType(g_sim, REQ_SCAN, 2 /* DEF_OBJ: title, position */, 4000, SIMCONNECT_SIMOBJECT_TYPE_ALL);
}
static void onScan(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *d) {
    static bool seen[NSTANDS];
    const char *title = (const char *)&d->dwData;   // TITLE is the first field of DEF_OBJ
    char t[64];
    strncpy(t, title, 63); t[63] = 0;
    for (char *c = t; *c; c++) if (*c >= 'A' && *c <= 'Z') *c += 32;
    if (!strncmp(t, "ft_eham_jw2_", 12)) {
        char name[16];
        strncpy(name, t + 12, 15); name[15] = 0;
        size_t L = strlen(name);
        while (L && name[L - 1] == '_') name[--L] = 0;          // titles are padded to an even length
        if (L && name[L - 1] == 'a') {
            name[--L] = 0;
            for (int i = NDOUBLE; i < NSTANDS; i++) {
                char want[8];
                snprintf(want, sizeof want, "%s", STANDS[i].name);
                for (char *c = want; *c; c++) if (*c >= 'A' && *c <= 'Z') *c += 32;
                if (!strcmp(want, name)) seen[i] = true;
            }
        }
    }
    if (d->dwentrynumber < d->dwoutof) return;
    int n = 0;
    for (int i = NDOUBLE; i < NSTANDS; i++) { g_present[i] = seen[i]; if (seen[i]) n++; seen[i] = false; }
    if (n != g_nPresent) {
        logf_("single stands with our jetway: %d of %d%s", n, NSTANDS - NDOUBLE, n ? "" : " (installer option not used)");
        if (g_nPresent < 0 && n > 0) { g_reparkAt = g_tick + 1; }   // park them once they are known
        g_nPresent = n;
    }
}

// Every second: move the AI jetways; every AI_SCAN_S: ask the sim for the aircraft around the terminal.
static void aiTick() {
    bool on = getA("AI") >= 1;
    double dn = (g_ac.lat - 52.3105) * 111320.0, de = (g_ac.lon - 4.7660) * 111320.0 * cos(g_ac.lat * D2R);
    bool inRange = hypot(de, dn) < cfg("AI_RANGE_M");
    long scan = (long)fmax(2, cfg("AI_SCAN_S"));
    if (on != g_aiOnPrev) logf_("AI traffic jetways: %s (EFB)", on ? "on" : "off");
    g_aiOnPrev = on;
    for (int i = 0; i < NSTANDS; i++) {
        AiStand &a = g_ai[i];
        if (!a.init) continue;
        if (i == g_stand) { a.init = false; a.obj = 0; continue; }   // the user's stand: the normal code owns it now
        if (a.obj && (!on || !inRange || g_tick - a.lastSeen > 3 * scan)) { aiUndock(i, !on ? "option switched off" : "no longer listed"); a.obj = 0; }
        aiWith(i, [&](int) { serviceJw(); });
    }
    if (inRange && !g_parkAsked) requestParking();
    // which single-stand jetways the installer built (their objects, by title); again every 2 minutes
    static double s_lastScan = -1e9;
    if (inRange && g_tick - s_lastScan >= 120) { s_lastScan = g_tick; scanJetways(); }
    if (on && inRange && ((long)g_tick % scan) == 0) {
        for (int i = 0; i < NSTANDS; i++) { g_aiSeenObj[i] = 0; g_aiSeenDist[i] = 1e9; }
        SimConnect_RequestDataOnSimObjectType(g_sim, REQ_AI, DEF_AI, (DWORD)cfg("AI_RANGE_M"), SIMCONNECT_SIMOBJECT_TYPE_AIRCRAFT);
    }
    if (on && inRange && ((long)g_tick % scan) == scan / 2) requestJetways();   // jetway requests (BeyondATC / sim)
}

// Put every jetway at the stands we are NOT at in its parked pose. The values set at module start
// do not survive loading a flight, and those jetways are otherwise never touched again (seen: tunnel
// and head hanging in their "nothing set" pose at unused stands). Done on the first tick and when a
// flight (re)starts (SimStart), plus once more a few seconds later for objects that load late.
static void parkOthers() {
    int n = 0;
    aiReset();
    for (int i = 0; i < NSTANDS; i++) {
        if (i == g_stand) continue;
        const Stand &st = STANDS[i];
        if (!standOn(i)) continue;
        if (st.lv) { parkOne(st.lv, st.heading, st.parkBearing, 0); n++; }
        if (st.lvA) { parkOne(st.lvA, st.aHeading, st.aPark, st.legAdd); n++; }
    }
    logf_("parked %d jetways at the other stands", n);
}

// The sim wipes our L:vars when a flight loads. The app's settings live in them, so without this every
// flight load silently switched the automatic mode off. Keep a copy; when the marker is gone, a flight
// was loaded: put the settings back, park everything again, and forget "the aircraft has moved" (an
// aircraft that starts a flight parked at a stand has not arrived there).
struct Setting { const char *name; double v; };
static Setting SETTINGS[] = {{"AUTODOCK", 1}, {"UPPER", 0}, {"LOG", 0}, {"DOOR_SEL", 0}, {"DOOR_SEL_1", 0}, {"DOOR_SEL_2", 0}, {"AI", 1}};
static void registerToggle() {   // also again after a flight load, in case the sim dropped the handler
    unregister_key_event_handler_EX1(onKey, nullptr);
    register_key_event_handler_EX1(onKey, nullptr);
}
// L:FTJW2_APP_AUTO is reset to 0 many times a second by something outside this add-on (seen
// 2026-11-29: written 1, read 0 after 0.1 s; other names keep their value), so the switch is AUTODOCK.
// The app's switches (automatic docking, upper deck, AI traffic) are kept in the module's own
// folder, so they survive a sim restart. Door choices and the debug log are per flight and not saved.
static const char *SAVED[] = {"AUTODOCK", "UPPER", "AI"};
static double g_savedV[3] = {-1, -1, -1};
static Setting *setting(const char *n) { for (auto &x : SETTINGS) if (!strcmp(x.name, n)) return &x; return nullptr; }
static void loadSaved() {
    FILE *f = fopen("\\work\\settings.txt", "r");
    if (!f) return;
    char name[32];
    double v;
    while (fscanf(f, "%31s %lf", name, &v) == 2)
        for (int k = 0; k < 3; k++) if (!strcmp(name, SAVED[k])) { setting(name)->v = v; g_savedV[k] = v; }
    fclose(f);
    setCfg("AUTO", setting("AUTODOCK")->v);
}
static void saveIfChanged() {
    bool changed = false;
    for (int k = 0; k < 3; k++) if (setting(SAVED[k])->v != g_savedV[k]) changed = true;
    if (!changed) return;
    FILE *f = fopen("\\work\\settings.txt", "w");
    if (!f) return;
    for (int k = 0; k < 3; k++) { g_savedV[k] = setting(SAVED[k])->v; fprintf(f, "%s %.0f\n", SAVED[k], g_savedV[k]); }
    fclose(f);
}
static void keepSettings() {
    static double pLat = 0, pLon = 0;
    static bool havePos = false;
    if (getA("ALIVE") < 1) {
        for (auto &x : SETTINGS) setA(x.name, x.v);
        setA("ALIVE", 1);
        g_hasMoved = false;
        g_toggleReq = 0;
        registerToggle();
        if (g_tick >= 2) { parkOthers(); g_reparkAt = g_tick + 5; for (int k = 0; k < g_nOurs; k++) g_jw[k].parked = false; }
        logf_("flight loaded - settings restored (auto %s)", SETTINGS[0].v >= 1 ? "on" : "off");
    } else {
        for (auto &x : SETTINGS) if (strcmp(x.name, "AUTODOCK")) x.v = getA(x.name);
        saveIfChanged();
    }
    // moved to another place in one second (world map, slew, teleport): not an arrival either
    if (havePos && hypot((g_ac.lat - pLat) * 111320.0, (g_ac.lon - pLon) * 111320.0 * cos(g_ac.lat * D2R)) > 5000) g_hasMoved = false;
    pLat = g_ac.lat; pLon = g_ac.lon; havePos = true;
}

static void tick() {
    g_tick += 1;
    keepSettings();
    bool logWas = g_logOn;
    g_logOn = getA("LOG") >= 1;
    if (g_logOn && !logWas)
        logf_("debug log on - EHAM Double Jetways module, stand %s | auto %s, AI traffic %s | GSX boarding %.0f deboarding %.0f departure %.0f",
              g_stand >= 0 ? STANDS[g_stand].name : "none", getA("AUTODOCK") >= 1 ? "on" : "off", getA("AI") >= 1 ? "on" : "off",
              calc("(L:FSDT_GSX_BOARDING_STATE, number)"), calc("(L:FSDT_GSX_DEBOARDING_STATE, number)"),
              calc("(L:FSDT_GSX_DEPARTURE_STATE, number)"));
    if (g_logOn) readCommands();                        // developer command file only while logging
    if (g_tick < 2) { parkOthers(); g_reparkAt = g_tick + 5; }
    else if (g_reparkAt > 0 && g_tick >= g_reparkAt) { g_reparkAt = -1; parkOthers(); }
    aiTick();
    // which of our stands is the aircraft at? (its parking spot; without the sim's parking data: the
    // nearest jetway A spot within NEAR_M)
    int best = aiStandAt(g_ac.lat, g_ac.lon);
    if (best != g_stand) {
        if (g_stand >= 0) {
            logf_("aircraft left stand %s", STANDS[g_stand].name);
            for (int k = 0; k < g_nOurs; k++) { J = &g_jw[k]; if (J->docked || J->seq.active) park(); }
        }
        g_stand = best;
        g_njw = 0;
        if (best >= 0) selectStand(best);
        setA("STAND", best >= 0 ? (STANDS[best].name[0] * 100 + atoi(STANDS[best].name + 1)) : 0);
    }
    bool near = g_stand >= 0;
    g_near = near;
    // EFB app: auto on/off. The app sends a command (31 on, 32 off); the module owns the setting and
    // publishes it. (An app-written L:var for it was reset to 0 every frame by something outside this
    // add-on - first L:FTJW2_APP_AUTO, then the renamed AUTODOCK - so it is never read back from there.)
    int acmd = (int)getA("CMD");
    if (acmd == 31 || acmd == 32) {
        setA("CMD", 0);
        setCfg("AUTO", acmd == 31 ? 1 : 0);
        logf_("auto: %s (EFB)", acmd == 31 ? "on" : "off");
    }
    setting("AUTODOCK")->v = cfg("AUTO");
    saveIfChanged();
    setA("AUTODOCK", cfg("AUTO"));
    setA("AUTO_ON", cfg("AUTO"));   // second copy for the app: some aircraft (seen: Just Flight F100) overwrite AUTODOCK every frame
    setA("FULL", near && g_njw == 2 ? 1 : 0);
    setA("SINGLE", near && g_njw == 2 && g_nOurs == 1 ? 1 : 0);
    if (g_njw != 2) g_toggleReq = 0;   // a jetway request somewhere else is not for us
    if (!near) { setA("STATE", 0); setA("STATE_1", 0); setA("STATE_2", 0); return; }
    if (g_njw == 2) { tickFull(); return; }
    J = &g_jw[0];
    setA("STATE", jwState(*J));
    setA("NATIVE", g_nat.valid ? 1 : 0);
    if (!g_nat.valid) setA("NATIVE_DOOR", 0);
    int cmd = (int)getA("CMD");
    if (cmd) {
        setA("CMD", 0);
        if (cmd == 1) { logf_("EFB: dock"); g_dockPending = true; g_dockDeadline = g_tick + 1; g_nat.valid = false; requestJetways(); }
        else if (cmd == 2) { logf_("EFB: undock"); undock(); }
        // normal jetway: the sim's own jetway command (it docks to the aircraft's main exit)
        else if (cmd == 3) { logf_("EFB: normal jetway %s", g_nat.valid ? "undock" : "dock"); execute_calculator_code("(>K:TOGGLE_JETWAY)", nullptr, nullptr, nullptr); }
        else if (cmd == 4) {   // dock both: normal jetway first, ours follows as soon as it is attached
            logf_("EFB: dock both");
            if (!g_nat.valid) execute_calculator_code("(>K:TOGGLE_JETWAY)", nullptr, nullptr, nullptr);
            g_dockPending = true; g_dockDeadline = g_tick + 90; g_nat.valid = false; requestJetways();
        }
        else if (cmd == 5) {   // undock both
            logf_("EFB: undock both");
            if (J->docked || J->seq.active) undock();
            if (g_nat.valid) execute_calculator_code("(>K:TOGGLE_JETWAY)", nullptr, nullptr, nullptr);
        }
    }
    serviceJw();
    if (g_tick - g_lastStatus >= 10) { g_lastStatus = g_tick; if (J->docked || J->hoodAt > 0) status(); }
    if (cfg("AUTO") < 1 && !g_dockPending) return;
    if (((long)g_tick % 2) == 0) requestJetways();
    if (g_dockPending && g_tick >= g_dockDeadline) { g_dockPending = false; logf_("normal jetway not attached - docking with the computed door position"); dock(); }
}

enum { DEF_AC = 1, REQ_AC = 1, DEF_OBJ = 2, REQ_OBJ = 2, DEF_UT = 6, REQ_UT = 6, EV_SIMSTART = 10, EV_TOGGLE = 11, GROUP_KEYS = 1 };
struct ObjData { char title[256]; double lat, lon, hdg; };

// Use where the jetway really is, not where we think we put it.
static void requestJetways() {
    SimConnect_RequestJetwayData(g_sim, "EHAM", 0, nullptr);
}
static void onJetways(const SIMCONNECT_RECV_JETWAY_DATA *r) {
    if (g_njw == 2) J = &g_jw[0];   // full stand: the sim's jetway (if any) is our jetway A's record
    double best = 1e9;
    for (DWORD i = 0; i < r->dwArraySize; i++) {
        const SIMCONNECT_JETWAY_DATA &j = r->rgData[i];
        if (getA("AI") >= 1) aiJetwayRecord(j);
        double e, n;
        toEN(j.Lla.Latitude, j.Lla.Longitude, e, n);
        double dist = hypot(e, n);
        if ((dist < 20 || j.AttachedObjectId) && (g_verboseJw || (dist < 10 && j.Status != g_nat.status)))
            logf_("  jetway parking %d at %.7f, %.7f hdg %.2f (%.1f m away): status %d door %d attached-object %lu"
                  " | door rel %.2f %.2f %.2f | main %.2f %.2f %.2f | secondary %.2f %.2f %.2f",
                  j.ParkingIndex, j.Lla.Latitude, j.Lla.Longitude, j.Pbh.Heading, dist, j.Status, j.Door,
                  j.AttachedObjectId, j.ExitDoorRelativePos.x, j.ExitDoorRelativePos.y, j.ExitDoorRelativePos.z,
                  j.MainHandlePos.x, j.MainHandlePos.y, j.MainHandlePos.z,
                  j.SecondaryHandle.x, j.SecondaryHandle.y, j.SecondaryHandle.z);
        // jetway status: 0 rest, 1-2 approach, 3 hood connect, 4 hood disconnect, 5-6 retract, 7 fully attached.
        // While undocking the sim keeps reporting the last door, so only status 7 counts as attached.
        bool attached = j.Status == 7 && j.Door >= 0 && (j.SecondaryHandle.x != 0 || j.SecondaryHandle.z != 0);
        if (dist < 10 && dist < best) {
            best = dist;
            g_nat = {attached, j.Lla.Latitude, j.Lla.Longitude, j.Pbh.Heading, j.Status, j.Door,
                     j.SecondaryHandle.x, j.SecondaryHandle.y, j.SecondaryHandle.z};
        }
    }
    if (r->dwEntryNumber + 1 < r->dwOutOf) return;
    if (g_verboseJw) logf_("sim jetways at EHAM: %lu", r->dwArraySize);
    g_verboseJw = false;
    if (g_njw == 2) {
        // Retargeted full stand: the sim's jetway record spawns our jetway A, so GSX's jetway menu
        // works. When GSX (or the sim) attaches that jetway, dock both of ours to our own doors.
        // the sim jetway leaving its rest state = someone requested it (another path than the key event)
        static int s_prev = 0;
        if (g_nat.status != 0 && s_prev == 0) handleToggle("sim jetway status");
        s_prev = g_nat.status;
        return;
    }
    if (g_dockPending && g_nat.valid) { g_dockPending = false; dock(); return; }
    // Automatic mode: the sim's own jetway status is the trigger.
    if (cfg("AUTO") >= 1 && !g_dockPending) {
        if (g_nat.valid && !g_attached) { g_attached = true; logf_("normal jetway attached to point %d (sim jetway data)", g_nat.door); dock(); }
        else if (!g_nat.valid && g_attached) { g_attached = false; logf_("normal jetway detached (sim jetway data)"); if (J->docked) undock(); }
    }
}

static void findObject() {
    J->objFound = false;
    SimConnect_RequestDataOnSimObjectType(g_sim, REQ_OBJ, DEF_OBJ, 300, SIMCONNECT_SIMOBJECT_TYPE_ALL);
}
static void onObject(const SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *d) {
    const ObjData *o = (const ObjData *)&d->dwData;
    char t[256];
    strncpy(t, o->title, 255); t[255] = 0;
    for (char *c = t; *c; c++) if (*c >= 'A' && *c <= 'Z') *c += 32;
    if (strstr(t, "jw2") || strstr(t, "jetway"))
        logf_("  object %lu/%lu: %s at %.7f, %.7f heading %.2f", d->dwentrynumber, d->dwoutof, o->title, o->lat, o->lon, o->hdg);
    for (int k = 0; k < g_nOurs; k++) {
        Jw &j = g_jw[k];
        char want[32];   // SimObject title as built (tools/build_jw2.py: padded to an even length)
        snprintf(want, sizeof want, "ft_eham_jw2_%s", j.name);
        if (strlen(want) % 2) strcat(want, "_");
        for (char *c = want; *c; c++) if (*c >= 'A' && *c <= 'Z') *c += 32;
        if (strcmp(t, want)) continue;
        Jw *keep = J;
        J = &j;
        double e, n;
        toEN(o->lat, o->lon, e, n);
        logf_("found jetway %s: %.2f m E, %.2f m N of the configured spot; heading %.2f (configured %.2f)",
              j.name, e, n, o->hdg, j.hdg);
        j.lat = o->lat; j.lon = o->lon; j.hdg = o->hdg; j.rotOff = cfg("OBJ_ROT_OFFSET");
        j.objFound = true;
        j.parked = false;   // park again with the real geometry
        J = keep;
    }
    if (d->dwentrynumber >= d->dwoutof)
        for (int k = 0; k < g_nOurs; k++)
            if (!g_jw[k].objFound) logf_("jetway %s is not in the sim's object list (%lu objects) - using the configured spot", g_jw[k].name, d->dwoutof);
}
static void CALLBACK dispatch(SIMCONNECT_RECV *data, DWORD, void *) {
    if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA *)data;
        if (obj->dwRequestID == REQ_AC) {
            g_ac = *(Ac *)&obj->dwData;
            g_ac.agl *= FT;
            tick();
        } else if (obj->dwRequestID == REQ_UT) {   // the user aircraft's type (747 door fixes)
            const char *d = (const char *)&obj->dwData;
            snprintf(g_userAc, sizeof g_userAc, "%.32s %.128s", d, d + 32);
            for (char *c = g_userAc; *c; c++) if (*c >= 'a' && *c <= 'z') *c -= 32;
        }
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_SIMSTART) {
        logf_("flight (re)started - parking the jetways at the other stands");
        parkOthers();
        g_reparkAt = g_tick + 5;
        registerToggle();
    } else if (data->dwID == SIMCONNECT_RECV_ID_EVENT && ((SIMCONNECT_RECV_EVENT *)data)->uEventID == EV_TOGGLE) {
        g_toggleReq++;   // the same request may also arrive through onKey; handleToggle takes it once
    } else if (data->dwID == SIMCONNECT_RECV_ID_JETWAY_DATA) {
        onJetways((SIMCONNECT_RECV_JETWAY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_SIMOBJECT_DATA_BYTYPE) {
        auto *obj = (SIMCONNECT_RECV_SIMOBJECT_DATA_BYTYPE *)data;
        if (obj->dwRequestID == REQ_OBJ) onObject(obj);
        else if (obj->dwRequestID == REQ_AI) onAi(obj);
        else if (obj->dwRequestID == REQ_SCAN) onScan(obj);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA) {
        onFacility((const SIMCONNECT_RECV_FACILITY_DATA *)data);
    } else if (data->dwID == SIMCONNECT_RECV_ID_FACILITY_DATA_END) {
        if (((const SIMCONNECT_RECV_FACILITY_DATA_END *)data)->RequestId == REQ_FAC) onFacilityEnd();
    }
}

// GSX's jetway menu (and the sim's own jetway key) send TOGGLE_JETWAY. At a full stand the sim
// jetway is our jetway A, so our jetways follow the request,
// each to the door chosen in the EFB app (front L1, rear L2 / U1 by default).
static void onKey(ID32 event, UINT32, UINT32, UINT32, UINT32, UINT32, PVOID) {
    if (event == KEY_TOGGLE_JETWAY) g_toggleReq++;
}
static double g_lastToggle = -100;
static void handleToggle(const char *src) {
    if (g_tick - g_lastToggle < 5) return;   // one request can arrive by more than one path
    g_lastToggle = g_tick;
    // GSX always sees the sim jetway at rest (the model is ours), so its jetway command nearly always
    // means "connect" - GSX sends it again when boarding starts. Only retract when both are docked
    // and no GSX boarding / deboarding is going on (pressing GSX's jetway button again to undock).
    int b = (int)calc("(L:FSDT_GSX_BOARDING_STATE, number)"), d = (int)calc("(L:FSDT_GSX_DEBOARDING_STATE, number)");
    bool paxBusy = b == 4 || b == 5 || d == 4 || d == 5;
    // (a narrow-body has only one jetway docked, so "docked" = any of them)
    if (anyDocked() && !paxBusy) { logf_("%s: jetway request with jetways docked - retracting them", src); undockBoth(); }
    else { logf_("%s: jetway request - docking both jetways%s", src, paxBusy ? " (GSX boarding/deboarding)" : ""); dockBoth(); }
}
extern "C" MSFS_CALLBACK void module_init(void) {
    register_key_event_handler_EX1(onKey, nullptr);
    if (FAILED(SimConnect_Open(&g_sim, "EHAM Double Jetways", nullptr, 0, 0, 0))) { logf_("SimConnect_Open failed"); return; }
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
    // second way to hear the jetway command (listen only, the event is not masked)
    SimConnect_MapClientEventToSimEvent(g_sim, EV_TOGGLE, "TOGGLE_JETWAY");
    SimConnect_AddClientEventToNotificationGroup(g_sim, GROUP_KEYS, EV_TOGGLE, FALSE);
    SimConnect_SetNotificationGroupPriority(g_sim, GROUP_KEYS, SIMCONNECT_GROUP_PRIORITY_DEFAULT);
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING256);
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE LONGITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, DEF_OBJ, "PLANE HEADING DEGREES TRUE", "degrees");
    // AI traffic (option): EHAM's parking spots
    const char *fac[] = {"OPEN AIRPORT", "LATITUDE", "LONGITUDE", "OPEN TAXI_PARKING", "NAME", "NUMBER", "HEADING",
                         "RADIUS", "BIAS_X", "BIAS_Z", "CLOSE TAXI_PARKING", "CLOSE AIRPORT"};
    for (const char *fld : fac) SimConnect_AddToFacilityDefinition(g_sim, DEF_FAC, fld);
    // AI traffic (option): position, movement, beacon and the passenger doors of each aircraft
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
    for (int i = 0; i < AI_PTS; i++) {   // the aircraft's own canopy fit per point (after all door points: struct order)
        const char *fit[6] = {"LEFT BEND", "RIGHT BEND", "LEFT DEPLOYMENT", "RIGHT DEPLOYMENT", "TOP HORIZONTAL", "TOP VERTICAL"};
        for (int w = 0; w < 6; w++) {
            char v[64];
            snprintf(v, sizeof v, "INTERACTIVE POINT JETWAY %s:%d", fit[w], i);
            SimConnect_AddToDataDefinition(g_sim, DEF_AI, v, (w == 2 || w == 3) ? "degrees" : "percent");
        }
    }
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "ATC MODEL", nullptr, SIMCONNECT_DATATYPE_STRING32);   // type code, for door spacing
    SimConnect_AddToDataDefinition(g_sim, DEF_AI, "TITLE", nullptr, SIMCONNECT_DATATYPE_STRING128);       // FSLTL: variant only here (B788...)
    FILE *f = fopen("\\work\\jw2_cmd.txt", "r");   // ignore commands left over from an earlier session
    if (f) { char l[64]; if (fgets(l, sizeof l, f)) sscanf(l, "seq %ld", &g_cmdSeq); fclose(f); }
    SimConnect_CallDispatch(g_sim, dispatch, nullptr);
    loadSaved();   // the app's switches as left last time
    setA("AUTODOCK", setting("AUTODOCK")->v);
    setA("DOOR_SEL", 0);
    setA("DOOR_SEL_1", 0);
    setA("DOOR_SEL_2", 0);
    setA("STAND", 0);
    setA("UPPER", setting("UPPER")->v);
    setA("LOG", 0);   // debug log off at every sim start
    setA("AI", setting("AI")->v);
    setA("ALIVE", 1);
    parkAll();
    logf_("module loaded - EHAM jetway controller (second jetways + full stands)");
}

extern "C" MSFS_CALLBACK void module_deinit(void) {
    unregister_key_event_handler_EX1(onKey, nullptr);
    if (g_sim) SimConnect_Close(g_sim);
    if (g_log) fclose(g_log);
}
