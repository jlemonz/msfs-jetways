// Starter module: the smallest WASM module that the "Jetways" EFB app can talk to (MSFS 2024, standalone module).
// It speaks the whole "multi" channel (docs/4-module-channel.md): stand detection, dock / undock per jetway, state,
// settings. The jetway itself is a stand-in: "docking" moves one L:var (EXT2) from its parked to its docked value.
// Replace moveTo() with real door planning and movement; example-yssy/tools/wasm/syjw.cpp shows how.
//
// To make it yours: change PREFIX, AIRPORT_NAME and STANDS, then add a line for it to AIRPORTS in the app.
#include <MSFS/MSFS.h>
#include <MSFS/Legacy/gauges.h>
#include <SimConnect.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static const char *PREFIX = "XXJW_";               // your own, unique: 2 letters + JW_
static const char *AIRPORT_NAME = "XXXX Jetways";  // shown in SimConnect's client list
enum { MAXJW = 3 };

// Parking position of each stand and its jetways, front to back. id: jetway L:vars are L:<PREFIX><id>_<NAME>.
struct Stand { const char *name; double lat, lon; int n; const char *id[MAXJW]; };
static const Stand STANDS[] = {
    {"A1", 0.0, 0.0, 2, {"A1R", "A1S"}},           // example values: use your airport's parking spots
};
enum { NSTANDS = sizeof STANDS / sizeof STANDS[0] };
static const double STAND_RADIUS_M = 20;

enum State { PARKED = 1, MOVING = 2, DOCKED = 3 };
struct Jetway { int state; bool wantDocked; double pos; };   // pos: 0 parked .. 100 docked
static Jetway g_jw[MAXJW];
static int g_stand = -1;
static bool g_auto = true;
static HANDLE g_sim = 0;

// ---------------------------------------------------------------- L:vars --
static double calc(const char *code) { FLOAT64 v = 0; execute_calculator_code(code, &v, nullptr, nullptr); return v; }
static double getL(const char *a, const char *b) {
    char c[128]; snprintf(c, sizeof c, "(L:%s%s%s, number)", PREFIX, a, b); return calc(c);
}
static void setL(const char *a, const char *b, double v) {
    char c[128]; snprintf(c, sizeof c, "%.3f (>L:%s%s%s, number)", v, PREFIX, a, b);
    execute_calculator_code(c, nullptr, nullptr, nullptr);
}
static double getApp(const char *n) { return getL("APP_", n); }
static void setApp(const char *n, double v) { setL("APP_", n, v); }
static void setAppK(const char *n, int k, double v) { char b[24]; snprintf(b, sizeof b, "%s_%d", n, k); setApp(b, v); }

// Stand name as a number for the app ('sfx' code): suffix * 100000 + letter * 1000 + number. A1 = 65001, 173A = 6500173
static int standCode(const char *s) {
    int letter = 0, num = 0;
    if (*s >= 'A' && *s <= 'Z') letter = *s++;
    while (*s >= '0' && *s <= '9') num = num * 10 + (*s++ - '0');
    return (*s >= 'A' && *s <= 'Z' ? *s : 0) * 100000 + letter * 1000 + num;
}

// ------------------------------------------------------------ the jetways --
static void moveTo(const Stand &st, int k) {   // once a second: TODO doors, geometry, real movement
    Jetway &j = g_jw[k];
    double goal = j.wantDocked ? 100 : 0;
    if (j.pos < goal) j.pos = fmin(goal, j.pos + 10);
    else if (j.pos > goal) j.pos = fmax(goal, j.pos - 10);
    j.state = j.pos == goal ? (j.wantDocked ? DOCKED : PARKED) : MOVING;
    char a[24]; snprintf(a, sizeof a, "%s_", st.id[k]);
    setL(a, "EXT2", j.pos);                    // the model's animation follows this L:var
}
static int standAt(double lat, double lon) {
    for (int i = 0; i < NSTANDS; i++)
        if (hypot((lat - STANDS[i].lat) * 111320.0, (lon - STANDS[i].lon) * 111320.0 * cos(lat * M_PI / 180)) < STAND_RADIUS_M) return i;
    return -1;
}
static void parkStand(int s) {                 // the aircraft left: this stand's jetways back to parked, at once
    for (int k = 0; k < STANDS[s].n; k++) {
        g_jw[k] = {PARKED, false, 0};
        char a[24]; snprintf(a, sizeof a, "%s_", STANDS[s].id[k]);
        setL(a, "EXT2", 0);
    }
}

// ------------------------------------------------------------- per second --
static void tick(double lat, double lon) {
    if (getApp("ALIVE") < 1) {                 // first tick, or a flight load wiped the L:vars
        setApp("ALIVE", 1);
        setApp("UPPER", 0); setApp("AI", 0); setApp("LOG", 0);   // a real module saves and restores these
    }
    int s = standAt(lat, lon);
    if (s != g_stand) {
        if (g_stand >= 0) parkStand(g_stand);
        g_stand = s;
        for (auto &j : g_jw) j = {PARKED, false, 0};
    }
    int n = s >= 0 ? STANDS[s].n : 0;

    int cmd = (int)getApp("CMD");
    if (cmd) {
        setApp("CMD", 0);                      // always clear it, also when it does not apply
        int k = cmd / 10 - 1, what = cmd % 10; // 11 / 12 = dock / undock jetway 1, 21 / 22 jetway 2 ...
        if (cmd == 91 || cmd == 92) g_auto = cmd == 91;
        else if (cmd == 4 || cmd == 5) { for (int i = 0; i < n; i++) g_jw[i].wantDocked = cmd == 4; }
        else if (k >= 0 && k < n && (what == 1 || what == 2)) g_jw[k].wantDocked = what == 1;
    }
    for (int k = 0; k < n; k++) moveTo(STANDS[s], k);

    setApp("AUTO_ON", g_auto); setApp("AUTODOCK", g_auto);
    setApp("NJW", n);
    setApp("STAND", s >= 0 ? standCode(STANDS[s].name) : 0);
    for (int k = 0; k < MAXJW; k++) {
        setAppK("STATE", k + 1, k < n ? g_jw[k].state : 0);
        setAppK("DOOR_NOW", k + 1, k < n && g_jw[k].state == DOCKED ? k + 1 : 0);
    }
    setApp("NDOORS", n);                       // TODO: the aircraft's left passenger doors (INTERACTIVE POINT ...)
    setApp("DOOR_UPPER", 0); setApp("MSG", 0);
}

// --------------------------------------------------------------- SimConnect --
struct Pos { double lat, lon; };
static void CALLBACK dispatch(SIMCONNECT_RECV *d, DWORD, void *) {
    if (d->dwID != SIMCONNECT_RECV_ID_SIMOBJECT_DATA) return;
    auto *o = (SIMCONNECT_RECV_SIMOBJECT_DATA *)d;
    if (o->dwRequestID == 1) { Pos p = *(Pos *)&o->dwData; tick(p.lat, p.lon); }
}
extern "C" MSFS_CALLBACK void module_init(void) {
    if (FAILED(SimConnect_Open(&g_sim, AIRPORT_NAME, nullptr, 0, 0, 0))) return;
    SimConnect_AddToDataDefinition(g_sim, 1, "PLANE LATITUDE", "degrees");
    SimConnect_AddToDataDefinition(g_sim, 1, "PLANE LONGITUDE", "degrees");
    SimConnect_RequestDataOnSimObject(g_sim, 1, 1, SIMCONNECT_OBJECT_ID_USER, SIMCONNECT_PERIOD_SECOND);
    SimConnect_CallDispatch(g_sim, dispatch, nullptr);
}
extern "C" MSFS_CALLBACK void module_deinit(void) { if (g_sim) SimConnect_Close(g_sim); }
