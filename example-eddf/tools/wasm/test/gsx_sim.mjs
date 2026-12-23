// Runs asjw.wasm outside the sim: a made-up aircraft at a stand, the models' L:vars, and a pretend "GSX" on the CommBus
// (the same messages GSX 4.1 sends; idea taken from the EHAM project's test).
// node gsx_sim.mjs <asjw.wasm> <stand> <aircraft> <scenario>
//   scenario: gsx (GSX summons, docks, then sends them back) | race (boarding already on when GSX summons)
//             | fallback (GSX talks but never summons: the module docks after 20 s) | nogsx (no GSX on the bus)
//   env: LEN (m, rotunda of the first jetway to L1 along its parked tunnel), HDG (aircraft heading), ALONG (m, move the
//        aircraft forward), EXITS=0,1 (GSX sends jetways only to these points), UPPER=1 (app: upper deck on), SHOWLOG=<regex>
import fs from 'fs'; import os from 'os'; import path from 'path'; import { WASI } from 'wasi'; import { fileURLToPath } from 'url';
const [, , WASM, STAND = 'A54', TYPE = 'A388', SCEN = 'gsx'] = process.argv;
const here = path.dirname(fileURLToPath(import.meta.url)), FT = .3048, R = Math.PI / 180;
const H = fs.readFileSync(path.join(here, '..', 'stands.h'), 'utf8');
const jws = [...H.matchAll(/^\s*\{"(\w+)", "(\w+)", "(\w+)", (\d), ([-\d.]+), ([-\d.]+), ([-\d.]+), "(\w+)",\s*\{([^}]*)\}/gm)]
  .map(m => ({ id: m[1], lv: m[2], title: m[3], lat: +m[5], lon: +m[6], hdg: +m[7], model: m[8], g: m[9].split(',').map(Number) }));
const stands = [...H.matchAll(/^\s*\{"([A-Z]\d+)", (\d+), (\d+), ([-\d.]+), ([-\d.]+), (\d)\}/gm)].map(m => ({ name: m[1], first: +m[2], n: +m[3] }));
const st = stands.find(x => x.name === STAND), mine = jws.slice(st.first, st.first + st.n), j0 = mine[0];
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'asjwtest-'));
fs.writeFileSync(path.join(work, 'settings.txt'), `AUTODOCK 1\nUPPER ${process.env.UPPER ? 1 : 0}\nAI 0\n`);
const wasi = new WASI({ version: 'preview1', preopens: { '\\work': work } });
// doors: [type, x, y, z] in feet (x right, y up, z forward)
const AC = { B77W: { agl: 4.085, model: 'ATCCOM.AC_MODEL B77W.0.TEXT', pts: { 0: [2, -10.028, 2.919, 35.612], 2: [2, -9.21, 2.919, 67.141], 3: [1, 10, -1, 40], 4: [2, -10.028, 2.919, -29.945], 6: [2, -8.976, 2.919, -72.791] } },
  A388: { agl: 0.114, model: 'ATCCOM.AC_MODEL A388.0.TEXT', pts: { 0: [2, -10.3836, 16.269, 60.319], 1: [2, -10.9465, 16.269, 27.2486], 4: [2, -11.0, 16.269, -94.0], 10: [0, -11.3244, 25.7523, 12.5507] } },   // as logged at EHAM G6
  MD11: { agl: 4.85, model: 'ATCCOM.AC_MODEL MD11.0.TEXT', pts: { 0: [2, -7.92, -1.7, 75.65], 3: [1, 6.2, -6.3, -51.8], 5: [2, -3.8821, 4.4127, 85.0621], 6: [2, 3.8821, 4.4127, 85.0621], 7: [0, -10.05, -1.4, 44.15], 8: [0, 10.05, -1.4, 44.15], 9: [0, -10.05, -1.0, -2.87], 11: [0, -8.52, -0.3, -63.0] } },   // TFDi, as logged at EHAM E20
  A380U: { agl: 0.1, model: 'ATCCOM.AC_MODEL A388.0.TEXT', pts: Object.fromEntries(Object.entries({ 0: [2, -3.2, 4.9, 18.4], 1: [0, -3.3, 5.0, 8.3], 3: [0, -3.4, 6.2, -19.8], 4: [0, -3.4, 6.2, -28.7], 10: [0, -3.5, 7.8, 3.8] })
    .map(([k, v]) => [k, [v[0], v[1] / FT, v[2] / FT, v[3] / FT]])) },   // an A380 at A54, as logged ( metres -> feet)
  A320: { agl: 2.6, model: 'ATCCOM.AC_MODEL A320.0.TEXT', pts: { 0: [0, -6.3, 2.6, 33], 1: [2, -6.2, 2.6, -46], 2: [1, 6, -1, 20] } } }[TYPE];
// the aircraft: its front left door LEN m from the first jetway's rotunda, along that jetway's parked tunnel
const front = Object.values(AC.pts).filter(p => p[0] !== 1 && p[1] < 0 && p[2] < 20).sort((a, b) => b[3] - a[3])[0];
const tb = (j0.hdg - 90) * R, want = +(process.env.LEN || 16), ahdg = +(process.env.HDG ?? ((j0.hdg - 180 + 360) % 360)), h = ahdg * R;
const mE = 111320 * Math.cos(j0.lat * R), doorE = Math.sin(tb) * want, doorN = Math.cos(tb) * want, dx = front[1] * FT, dz = front[3] * FT - +(process.env.ALONG || 0);
const acE = doorE - (Math.sin(h) * dz + Math.cos(h) * dx), acN = doorN - (Math.cos(h) * dz - Math.sin(h) * dx);
const ac = process.env.AT ? (([la, lo, hd]) => ({ lat: la, lon: lo, hdg: hd, agl: AC.agl }))(process.env.AT.split(',').map(Number))   // AT=lat,lon,heading
  : { lat: j0.lat + acN / 111320, lon: j0.lon + acE / mE, hdg: ahdg, agl: AC.agl };
let ex; const u8 = () => new Uint8Array(ex.memory.buffer), dv = () => new DataView(ex.memory.buffer);
const S = p => { const b = u8(); let e = p; while (b[e]) e++; return Buffer.from(b.slice(p, e)).toString(); };
const L = { ASJW_APP_LOG: 1 }, bus = {}, sent = []; let disp;
const A = n => { let m; if ((m = /^INTERACTIVE POINT (TYPE|POSX|POSY|POSZ):(\d+)/.exec(n))) { const p = AC.pts[m[2]]; return p ? p[['TYPE', 'POSX', 'POSY', 'POSZ'].indexOf(m[1])] : 0; }
  if (n.startsWith('INTERACTIVE POINT HEADING')) return -90; if (n === 'GROUND VELOCITY') return 0; if (n === 'BRAKE PARKING POSITION') return 1; return 0; };
let scan = false, gsxOn = SCEN !== 'nogsx', out = [];
const queue = [];
const env = new Proxy({
  SimConnect_Open: p => { dv().setUint32(p, 1, true); return 0; }, SimConnect_CallDispatch: (a, cb) => { disp = cb; return 0; },
  execute_calculator_code: (c, f) => { const t = S(c); let m, v = 0;
    if ((m = /^\(L:(\w+), number\)$/.exec(t))) v = L[m[1]] || 0; else if ((m = /^(-?[\d.]+) \(>L:(\w+), number\)$/.exec(t))) L[m[2]] = +m[1];
    else if ((m = /^\(A:([^,]+), [^)]*\)$/.exec(t))) v = A(m[1]); else console.log('?? calc', t);
    if (f) dv().setFloat64(f, v, true); return 1; },
  SimConnect_RequestDataOnSimObjectType: (h, req) => { if (req === 2) scan = true; return 0; },   // 2: the list of jetway objects
  fsCommBusRegister: (n, cb, c) => { bus[S(n)] = [cb, c]; return 1; }, fsCommBusUnregisterAll: () => 1,
  fsCommBusCall: (n, b, sz, fl) => { const e = { ev: S(n), txt: Buffer.from(u8().slice(b, b + sz)).toString(), fl, t: T }; sent.push(e); if (gsxOn) queue.push(e); return 1; },
}, { get: (t, k) => t[k] || (() => 0) });
const mod = new WebAssembly.Module(fs.readFileSync(WASM)), imp = { env: {}, wasi_snapshot_preview1: { ...wasi.wasiImport, commit_pages: () => 0 } };
for (const i of WebAssembly.Module.imports(mod)) if (i.module === 'env') imp.env[i.name] = env[i.name] || (() => 0);
ex = new WebAssembly.Instance(mod, imp).exports; wasi.initialize({ exports: { memory: ex.memory } });
let T = 0; ex.__wasm_call_ctors(); ex.module_init(); const tab = ex.__indirect_function_table; L.ASJW_APP_LOG = 1;
const raw = (id, req, bytes, entry = 1, outof = 1) => { const p = ex.malloc(40 + bytes.length); u8().set(bytes, p + 40);
  [40 + bytes.length, 0, id, req, 1, 1, 0, entry, outof, 1].forEach((x, i) => dv().setUint32(p + i * 4, x, true)); tab.get(disp)(p, 40 + bytes.length, 0); ex.free(p); };
raw(8, 5, Buffer.concat([Buffer.from(AC.model.padEnd(32, '\0')), Buffer.from(TYPE.padEnd(128, '\0'))]));
const objects = () => { scan = false; mine.forEach((j, i) =>
  raw(9, 2, Buffer.concat([Buffer.from(j.title.padEnd(256, '\0')), Buffer.from(new Float64Array([j.lat, j.lon, j.hdg]).buffer)]), i + 1, mine.length)); };
const tick = () => { if (scan) objects(); T++; raw(8, 1, Buffer.from(new Float64Array([ac.lat, ac.lon, ac.hdg, ac.agl / FT]).buffer)); drain(); };
const ask = (n, t = '{}') => { const b = Buffer.from(t), p = ex.malloc(b.length + 1); u8().set(b, p); u8()[p + b.length] = 0; tab.get(bus[n][0])(p, b.length, bus[n][1]); ex.free(p); };
// ---- the pretend GSX
const stage = {}; let jets = [], paths = {};
function drain() { while (queue.length) { const e = queue.shift();
  if (e.ev === 'JetwayAnimUpdate') { const j = JSON.parse(e.txt); stage[j.jetway_index] = j.anim_stage; out.push(`t=${T} jetway #${j.jetway_index} -> stage ${j.anim_stage}`); if (j.anim_stage === 6) ask('JetwayDataRequest'); }
  if (e.ev === 'JetwayDataResponse') { jets = JSON.parse(e.txt).jetway_data; for (const j of jets) if (j.path.length) paths[j.index] = j; } } }
const get = () => { ask('JetwayVersionNumberRequest', ''); ask('AircraftDoorCountRequest', ''); ask('JetwayDataRequest', ''); drain(); };
const exits = process.env.EXITS ? process.env.EXITS.split(',').map(Number) : null;
const summon = () => { for (const j of jets) { const d = stage[j.index] === 6 ? j.nearest_door_idx : j.reachable_door_idxs.find(x => !exits || exits.includes(x)); if (d !== undefined) ask('JetwaySummonRequest', `{"jetway_index": ${j.index}, "target_index": ${d}, "handle_doors": false}`); } drain(); };
for (let i = 0; i < 10; i++) tick();
out.push('L-vars: ' + JSON.stringify(Object.fromEntries(Object.entries(L).filter(([k]) => k.startsWith('INI_')))));
if (SCEN === 'nogsx') { L.FSDT_GSX_BOARDING_STATE = 4; for (let i = 0; i < 90; i++) tick(); }
else {
  get(); out.push('version ' + JSON.stringify(sent.find(e => e.ev === 'JetwayVersionNumber')?.txt), 'doors ' + sent.find(e => e.ev === 'DoorDataResponse').txt, 'jetways ' + JSON.stringify(jets));
  if (SCEN === 'fallback') { L.FSDT_GSX_BOARDING_STATE = 4; for (let i = 0; i < 110; i++) tick(); }
  else {
    L.FSDT_GSX_BOARDING_STATE = SCEN === 'race' ? 4 : 0;
    summon(); for (let i = 0; i < 4; i++) tick(); summon();        // the second one must be ignored (they are moving)
    for (let i = 0; i < 120; i++) tick();
    out.push('--- back'); summon(); for (let i = 0; i < 120; i++) tick();
  }
}
console.log(out.join('\n')); let bad = 0;
for (const j of Object.values(paths)) { const p = AC.pts[j.connected_door_interactive_point], e = j.path.at(-1), m = j.path.map(q => [q.x * FT, q.y * FT + ac.agl, q.z * FT].map(v => +v.toFixed(2)));
  const seg = m.slice(1).map((q, i) => Math.hypot(q[0] - m[i][0], q[2] - m[i][2]).toFixed(2)); const ok = Math.hypot(e.x - p[1], e.y - p[2], e.z - p[3]) < .01; if (!ok) bad++;
  // the rotunda (first point) must be where the jetway stands
  const jw = mine.find(x => true && Math.hypot(...[(x.lon - ac.lon) * mE, (x.lat - ac.lat) * 111320].map((v, i) => v - [Math.cos(ac.hdg * R) * m[0][0] + Math.sin(ac.hdg * R) * m[0][2], -Math.sin(ac.hdg * R) * m[0][0] + Math.cos(ac.hdg * R) * m[0][2]][i])) < 0.05);
  if (!jw) bad++;
  console.log(`path #${j.index} (${jw ? jw.id + ' ' + jw.model : 'NOT AT A ROTUNDA'}) door ${j.connected_door_interactive_point} (right, height above ground, forward; m):`, JSON.stringify(m), 'legs', seg.join(' '), ok ? 'ends at the door' : 'WRONG END'); }
const badJson = sent.filter(e => { if (!e.txt.startsWith('{')) return false; try { JSON.parse(e.txt); return false; } catch { return true; } });
console.log('messages', sent.length, '| bad JSON', badJson.length, '| stages at the end', JSON.stringify(stage), '| states', L.ASJW_APP_STATE_1, L.ASJW_APP_STATE_2, L.ASJW_APP_STATE_3, '| paths', Object.keys(paths).length, bad ? '| PROBLEMS ' + bad : '');
if (process.env.SHOWLOG) console.log(fs.readFileSync(path.join(work, 'asjw.log'), 'utf8').split('\n').filter(l => new RegExp(process.env.SHOWLOG).test(l)).slice(0, 80).join('\n'));
if (bad || badJson.length) process.exitCode = 1;
