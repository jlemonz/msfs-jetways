// EFB app "Jetways": one app for every Jetways airport add-on (EHAM, EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY).
// It replaces the per-airport apps (FtEhamJetwayApp, EddfJetwayApp, ...). Each airport's WASM module is unchanged:
// the app talks to it through that module's own L:vars, L:<prefix>APP_*, and only the prefix differs per airport.
//
// Two channels (see docs/4-module-channel.md):
//   "multi" (EDDF, EDDM, ENGM, KBOS, KSFO, KLAS, CYYZ, YSSY):
//     app -> module: CMD 4 dock all, 5 undock all, 11/12 21/22 31/32 dock/undock jetway 1..3, 91/92 auto on/off;
//                    DOOR_SEL_1..3 (0 auto, 1..n door from the front), UPPER, AI, LOG; EDDM: CMD 61/62 R1; KBOS: WIDE2
//     module -> app: NJW (jetways at the user's stand, 0 = not at one), STATE_1..3 (1 parked, 2 moving, 3 docked),
//                    DOOR_NOW_1..3, NDOORS, DOOR_UPPER, MSG, STAND, AUTO_ON / AUTODOCK; EDDM: R1, STATE_R1
//   "eham" (EHAM Double Jetways, the original channel):
//     app -> module: CMD 1/2 dock/undock our jetway, 3 the sim's normal jetway, 4/5 both, 31/32 auto on/off,
//                    full stands 11/12 21/22; DOOR_SEL, DOOR_SEL_1/2, UPPER, AI, LOG
//     module -> app: STATE (0 = not at a double stand), DOOR_NOW, NATIVE, NATIVE_DOOR, NDOORS, DOOR_UPPER, MSG, STAND,
//                    FULL, SINGLE, STATE_1/2, DOOR_NOW_1/2, AUTO_ON / AUTODOCK
//   both: ALIVE = 1 while the module runs (it rewrites it after every flight load) - used to list installed airports.
// Every setting (auto, upper deck, AI, log, doors) is owned and saved by the airport's module (its work\settings.txt),
// so each airport keeps its own settings and the app stores nothing.
// Plain JavaScript on the sim's own msfssdk (no bundler).
!function (sdk) {
    'use strict';
    const FS = sdk.FSComponent;
    const VERSION = '1.0.0';
    const PATH = 'coui://html_ui/efb_ui/efb_apps/JetwaysApp/';

    // stand: how the module codes L:..STAND - 'l100' letter * 100 + number (B45 = 6645),
    //        'sfx' suffix * 100000 + letter * 1000 + number (C37 = 67037, 173A = 6500173, 203 = 203)
    const AIRPORTS = [
        { icao: 'EHAM', city: 'Schiphol', scenery: 'FlyTampa Amsterdam', p: 'FTJW2_', kind: 'eham', stand: 'l100', word: 'stand' },
        { icao: 'EDDF', city: 'Frankfurt', scenery: 'Aerosoft Frankfurt', p: 'ASJW_', kind: 'multi', stand: 'l100', word: 'stand' },
        { icao: 'EDDM', city: 'Munich', scenery: 'sim-wings Munich', p: 'MUJW_', kind: 'multi', stand: 'sfx', word: 'stand', r1: true },
        { icao: 'ENGM', city: 'Oslo', scenery: 'Aerosoft Oslo Gardermoen', p: 'OSJW_', kind: 'multi', stand: 'sfx', word: 'stand' },
        { icao: 'KBOS', city: 'Boston Logan', scenery: 'FlyTampa Boston', p: 'BOJW_', kind: 'multi', stand: 'sfx', word: 'stand', wide2: true },
        { icao: 'KSFO', city: 'San Francisco', scenery: 'Flightbeam San Francisco', p: 'SFJW_', kind: 'multi', stand: 'sfx', word: 'gate' },
        { icao: 'KLAS', city: 'Las Vegas', scenery: 'FlyTampa Las Vegas', p: 'LVJW_', kind: 'multi', stand: 'sfx', word: 'gate' },
        { icao: 'CYYZ', city: 'Toronto', scenery: 'FlyTampa Toronto', p: 'TOJW_', kind: 'multi', stand: 'sfx', word: 'gate' },
        { icao: 'YSSY', city: 'Sydney', scenery: 'FlyTampa Sydney', p: 'SYJW_', kind: 'multi', stand: 'sfx', word: 'gate' },
    ];
    const byIcao = (s) => AIRPORTS.find((a) => a.icao === s) || null;
    const getL = (ap, n) => { try { return SimVar.GetSimVarValue('L:' + ap.p + 'APP_' + n, 'number') || 0; } catch (e) { return 0; } };
    const setL = (ap, n, v) => { try { SimVar.SetSimVarValue('L:' + ap.p + 'APP_' + n, 'number', v); } catch (e) { } };
    const installed = (ap) => getL(ap, 'ALIVE') >= 1;
    const atStand = (ap) => ap.kind === 'eham'
        ? getL(ap, 'STAND') > 0 || getL(ap, 'STATE') > 0 || getL(ap, 'FULL') >= 1
        : getL(ap, 'NJW') > 0 || getL(ap, 'STAND') > 0;
    const standName = (ap) => {
        const code = Math.round(getL(ap, 'STAND'));
        if (code <= 0) return '';
        if (ap.stand === 'l100') return String.fromCharCode(Math.floor(code / 100)) + (code % 100);
        const suf = Math.floor(code / 100000), letter = Math.floor((code % 100000) / 1000);
        return (letter ? String.fromCharCode(letter) : '') + (code % 1000) + (suf ? String.fromCharCode(suf) : '');
    };

    const STATE = ['–', 'Parked', 'Moving…', 'Docked'];
    const MSG = ['', 'The aircraft reports no passenger doors on the left', 'That door is used by another jetway', 'Out of reach for the jetways', ''];
    const POS = ['front', 'middle', 'rear'];
    const EHAM_STATE = ['Not at a double-jetway stand', 'Parked', 'Moving…', 'Docked'];
    const EHAM_MSG = ['', 'No free door on this side (only the upper deck would fit)', 'That door is used by the normal jetway', 'That door is out of reach', 'Narrow-body: jetway 1 only (choose a door for jetway 2 to use both)'];

    class JetwayView extends sdk.DisplayComponent {
        constructor(props) {
            super(props);
            this.rootRef = FS.createRef();
            this.timer = null;
            this.view = null;        // the airport shown, null = the airport list
            this.built = undefined;  // the page now in the DOM
            this.lastAt = null;      // the airport the aircraft was at a stand of, last update
            this.autoChosen = {};    // per airport: the auto switch as clicked in this session
        }
        render() { return FS.buildComponent('div', { class: 'jw-app', ref: this.rootRef }); }
        onAfterRender(node) {
            super.onAfterRender(node);
            const r = this.rootRef.instance;
            r.addEventListener('click', (ev) => {
                const b = ev.target.closest ? ev.target.closest('button') : null;
                if (!b) return;
                this.onClick(b.getAttribute('data-a') || '');
                this.update();
            });
            this.update();
        }
        onClick(a) {
            if (a === 'back') { this.view = null; return; }
            if (a.indexOf('open:') === 0) { this.view = byIcao(a.slice(5)); return; }
            const ap = this.view;
            if (!ap) return;
            if (a === 'auto') {
                const on = this.autoOn(ap);
                setL(ap, 'CMD', ap.kind === 'eham' ? (on ? 32 : 31) : (on ? 92 : 91));   // the module owns this switch
                this.autoChosen[ap.icao] = !on;
            }
            else if (a === 'upper' || a === 'ai' || a === 'log' || a === 'wide2') { const n = a.toUpperCase(); setL(ap, n, getL(ap, n) >= 1 ? 0 : 1); }
            else if (a === 'dockall') setL(ap, 'CMD', 4);
            else if (a === 'undockall') setL(ap, 'CMD', 5);
            else if (/^dock[123]$/.test(a)) setL(ap, 'CMD', parseInt(a.slice(4), 10) * 10 + 1);
            else if (/^undock[123]$/.test(a)) setL(ap, 'CMD', parseInt(a.slice(6), 10) * 10 + 2);
            else if (/^d[123]_\d+$/.test(a)) setL(ap, 'DOOR_SEL_' + a.charAt(1), parseInt(a.slice(3), 10) || 0);
            else if (ap.r1 && a === 'dockR1') setL(ap, 'CMD', 61);
            else if (ap.r1 && a === 'undockR1') setL(ap, 'CMD', 62);
            else if (ap.kind === 'eham') {
                if (a === 'dock') setL(ap, 'CMD', 1);
                else if (a === 'undock') setL(ap, 'CMD', 2);
                else if (a === 'native') setL(ap, 'CMD', 3);
                else if (/^door\d+$/.test(a)) setL(ap, 'DOOR_SEL', parseInt(a.slice(4), 10) || 0);
            }
        }
        // Automatic docking as shown: what was clicked in this session, else what the module publishes.
        // (Some aircraft - seen: Just Flight F100 - overwrite the module's AUTODOCK value every frame.)
        autoOn(ap) {
            const c = this.autoChosen[ap.icao];
            if (c === true || c === false) return c;
            return getL(ap, 'AUTO_ON') >= 1 || getL(ap, 'AUTODOCK') >= 1;
        }

        // ------------------------------------------------------------------ pages --
        head(title, sub, back) {
            return `<div class="jw-head"><img src="${PATH}icon.svg"/><div><h1>${title}</h1><h2 data-k="stand">${sub}</h2></div>` +
                (back ? '<button class="jw-back" data-a="back">All airports</button>' : '') + '</div>';
        }
        toggles(ap) {
            const row = (a, label, k) => `<div class="jw-row"><span${k ? ` data-k="${k}"` : ''}>${label}</span><button class="jw-toggle" data-a="${a}">–</button></div>`;
            if (ap.kind === 'eham')
                return '<div class="jw-card">' + row('auto', 'Dock automatically with GSX', 'autolabel') +
                    row('upper', 'Upper deck (A380, 747) when on Auto', 'upperlabel') + row('ai', 'Jetways for AI traffic (double stands)') +
                    row('log', 'Debug log (for troubleshooting)') + '</div>';
            return '<div class="jw-card">' + row('auto', 'Dock automatically (arrival, GSX boarding)') +
                row('upper', 'Upper deck (A380, 747): a jetway to U1') +
                (ap.wide2 ? row('wide2', 'E10–E12: both jetways for other wide-bodies (L1 + L2)') : '') +
                row('ai', 'Jetways for AI traffic') + row('log', 'Debug log (for troubleshooting)') + '</div>';
        }
        jwRow(j, extra) {
            return `<div class="jw-row" data-k="row${j}"><span data-k="label${j}">${extra || 'Jetway ' + j}</span><b data-k="state${j}">–</b>` +
                `<span class="jw-pair"><button class="jw-small" data-a="dock${j}">Dock</button><button class="jw-small" data-a="undock${j}">Undock</button></span></div>`;
        }
        buildHome() {
            return this.head('Jetways', 'Version ' + VERSION, false) +
                '<div class="jw-card jw-list" data-k="list"></div>' +
                '<div class="jw-card jw-note" data-k="note"></div>';
        }
        buildMulti(ap) {
            let rows = '', doors = '';
            for (const j of [1, 2, 3]) {
                rows += this.jwRow(j);
                doors += `<div data-k="doorblock${j}"><div class="jw-label" data-k="doorlabel${j}">Door for jetway ${j}</div><div class="jw-doors" data-k="doors${j}"></div></div>`;
            }
            if (ap.r1) rows += this.jwRow('R1', 'Right side R1 (A380)');
            return this.head(ap.icao + ' Jetways', ap.city, true) + `
                <div class="jw-card">
                    <div data-k="away" class="jw-label">Park at a multi-jetway stand to use the jetways here.</div>
                    ${rows}
                    <div class="jw-msg" data-k="msg"></div>
                </div>
                <div class="jw-card jw-buttons" data-k="allbuttons">
                    <button data-a="dockall" data-k="dockall">Dock all</button>
                    <button data-a="undockall" data-k="undockall">Undock all</button>
                </div>` + this.toggles(ap) + `<div class="jw-card" data-k="doorcard">${doors}</div>`;
        }
        buildEham(ap) {
            return this.head(ap.icao + ' Jetways', ap.city, true) + `
                <div class="jw-card">
                    <div data-k="fullrows">${this.jwRow(1, 'Jetway 1 (front)')}${this.jwRow(2, 'Jetway 2 (rear)')}</div>
                    <div data-k="normalrows">
                    <div class="jw-row"><span>Normal jetway</span><b data-k="native">–</b><button class="jw-small" data-a="native">–</button></div>
                    <div class="jw-row"><span>Second jetway</span><b data-k="state">–</b><span class="jw-pair"><button class="jw-small" data-a="dock">Dock</button><button class="jw-small" data-a="undock">Undock</button></span></div>
                    </div>
                    <div class="jw-msg" data-k="msg"></div>
                </div>
                <div class="jw-card jw-buttons">
                    <button data-a="dockall" data-k="dockall">Dock both</button>
                    <button data-a="undockall" data-k="undockall">Undock both</button>
                </div>` + this.toggles(ap) + `
                <div class="jw-card" data-k="doorcard">
                    <div class="jw-label">Door</div>
                    <div class="jw-doors" data-k="doors"></div>
                </div>
                <div class="jw-card" data-k="doorcard12">
                    <div class="jw-label" data-k="doorlabel1">Door for jetway 1 (front)</div>
                    <div class="jw-doors" data-k="doors1"></div>
                    <div data-k="doorblock2"><div class="jw-label">Door for jetway 2 (rear)</div>
                    <div class="jw-doors" data-k="doors2"></div></div>
                </div>`;
        }

        // ----------------------------------------------------------------- update --
        update() {
            const r = this.rootRef.getOrDefault();
            if (!r) return;
            // arriving at a stand of one of the airports opens that airport's page
            const at = AIRPORTS.find(atStand) || null;
            if (at && at !== this.lastAt) this.view = at;
            this.lastAt = at;
            const ap = this.view;
            if (this.built !== ap) {
                this.built = ap;
                r.innerHTML = !ap ? this.buildHome() : ap.kind === 'eham' ? this.buildEham(ap) : this.buildMulti(ap);
                r.scrollTop = 0;
            }
            const q = (k) => r.querySelector(`[data-k="${k}"]`);
            const h = {
                q,
                show: (k, on) => { const el = q(k); if (el) el.style.display = on ? '' : 'none'; },
                txt: (k, s) => { const el = q(k); if (el && el.textContent !== s) el.textContent = s; },
                put: (k, html) => { const el = q(k); if (el && el.innerHTML !== html) el.innerHTML = html; },
                cls: (k, c) => { const el = q(k); if (el && el.className !== c) el.className = c; },
                toggle: (a, on) => {
                    const t = r.querySelector(`[data-a="${a}"]`);
                    if (!t) return;
                    const s = on ? 'ON' : 'OFF', c = 'jw-toggle' + (on ? ' on' : '');
                    if (t.textContent !== s) t.textContent = s;
                    if (t.className !== c) t.className = c;
                },
            };
            if (!ap) this.updateHome(h, at);
            else {
                if (ap.kind === 'eham') this.updateEham(ap, h); else this.updateMulti(ap, h);
                h.toggle('auto', this.autoOn(ap));
                h.toggle('upper', getL(ap, 'UPPER') >= 1);
                h.toggle('ai', getL(ap, 'AI') >= 1);
                h.toggle('log', getL(ap, 'LOG') >= 1);
                if (ap.wide2) h.toggle('wide2', getL(ap, 'WIDE2') >= 1);
            }
        }
        updateHome(h, at) {
            const have = AIRPORTS.filter((a) => installed(a) || a === at);
            let html = '';
            for (const a of have) {
                const st = a === at ? `at ${a.word} ${standName(a)}`.trim() : 'auto docking ' + (this.autoOn(a) ? 'on' : 'off');
                html += `<button class="jw-ap" data-a="open:${a.icao}"><b>${a.icao} · ${a.city}</b><span class="${a === at ? 'ok' : ''}">${st}</span></button>`;
            }
            if (!have.length) html = '<div class="jw-label">No Jetways airport is running yet.</div>';
            h.put('list', html);
            const others = AIRPORTS.filter((a) => have.indexOf(a) < 0).map((a) => a.icao).join(', ');
            h.put('note', (have.length
                ? '<p>Park at a stand with more than one jetway at one of these airports: its jetways show here. Tap an airport for its settings.</p>'
                : '<p>The airports show here once their Jetways add-on is installed and a flight is loaded.</p>') +
                (others ? `<p>Jetways add-ons also exist for: ${others}.</p>` : ''));
        }
        doorFns(ap) {
            const mask = Math.round(getL(ap, 'DOOR_UPPER'));
            const isUpper = (i) => Math.floor(mask / Math.pow(2, i - 1)) % 2 === 1;
            const label = (i) => {   // door i (1 = front-most) -> L1/L2... or U1/U2...
                let m = 0, u = 0;
                for (let k = 1; k <= i; k++) { if (isUpper(k)) u++; else m++; }
                return isUpper(i) ? `U${u}` : `L${m}`;
            };
            const n = Math.max(2, Math.min(10, Math.round(getL(ap, 'NDOORS')) || 4));
            const buttons = (prefix, sel) => {
                let html = `<button data-a="${prefix}0" class="${sel === 0 ? 'sel' : ''}">Auto</button>`;
                for (let i = 1; i <= n; i++) html += `<button data-a="${prefix}${i}" class="${sel === i ? 'sel' : ''}">${label(i)}</button>`;
                return html;
            };
            return { label, buttons };
        }
        standLine(ap, h) {
            const s = standName(ap);
            h.txt('stand', s ? `${ap.city} · ${ap.word} ${s}` : ap.city);
        }
        updateMulti(ap, h) {
            const { label, buttons } = this.doorFns(ap);
            this.standLine(ap, h);
            const nj = Math.max(0, Math.min(3, Math.round(getL(ap, 'NJW'))));
            h.show('away', nj === 0); h.show('allbuttons', nj > 0); h.show('doorcard', nj > 0);
            for (const j of [1, 2, 3]) {
                h.show('row' + j, j <= nj); h.show('doorblock' + j, j <= nj);
                const pos = nj === 1 ? '' : nj === 2 ? (j === 1 ? ' (front)' : ' (rear)') : ` (${POS[j - 1]})`;
                h.txt('label' + j, `Jetway ${j}${pos}`);
                h.txt('doorlabel' + j, `Door for jetway ${j}${pos}`);
                const st = Math.round(getL(ap, 'STATE_' + j)), dn = Math.round(getL(ap, 'DOOR_NOW_' + j));
                let t = STATE[st] || '–';
                if (st >= 2 && dn > 0) t += ` · door ${label(dn)}`;
                h.txt('state' + j, t);
                h.cls('state' + j, st === 3 ? 'ok' : '');
                if (j <= nj) h.put('doors' + j, buttons(`d${j}_`, Math.round(getL(ap, 'DOOR_SEL_' + j))));
            }
            if (ap.r1) {
                const r1 = nj > 0 && getL(ap, 'R1') >= 1, s = Math.round(getL(ap, 'STATE_R1'));
                h.show('rowR1', r1);
                h.txt('stateR1', s >= 2 ? (STATE[s] || '–') + ' · door R1' : (STATE[s] || '–'));
                h.cls('stateR1', s === 3 ? 'ok' : '');
            }
            h.txt('dockall', nj === 1 ? 'Dock' : 'Dock all');
            h.txt('undockall', nj === 1 ? 'Undock' : 'Undock all');
            h.txt('msg', MSG[Math.round(getL(ap, 'MSG'))] || '');
        }
        updateEham(ap, h) {
            const { label, buttons } = this.doorFns(ap);
            this.standLine(ap, h);
            const state = Math.round(getL(ap, 'STATE')), door = Math.round(getL(ap, 'DOOR_NOW'));
            let text = EHAM_STATE[state] || '–';
            if (state >= 2 && door > 0) text += ` · door ${label(door)}`;
            h.txt('state', text);
            h.cls('state', state === 3 ? 'ok' : '');
            const nd = Math.round(getL(ap, 'NATIVE_DOOR')), natOn = getL(ap, 'NATIVE') >= 1;
            h.txt('native', natOn ? (nd > 0 ? `docked · door ${label(nd)}` : 'docked') : 'not docked');
            const nb = h.q('normalrows') && h.q('normalrows').querySelector('[data-a="native"]');
            if (nb && nb.textContent !== (natOn ? 'Undock' : 'Dock')) nb.textContent = natOn ? 'Undock' : 'Dock';
            h.txt('msg', EHAM_MSG[Math.round(getL(ap, 'MSG'))] || '');
            // full stand: both jetways are ours (the sim's own jetway was removed there)
            const full = getL(ap, 'FULL') >= 1;
            const single = full && getL(ap, 'SINGLE') >= 1;   // single stand (installer option): one jetway, ours
            h.show('fullrows', full); h.show('normalrows', !full); h.show('doorcard12', full); h.show('doorcard', !full);
            h.show('row2', !single); h.show('doorblock2', !single);
            h.txt('label1', single ? 'Jetway' : 'Jetway 1 (front)');
            h.txt('doorlabel1', single ? 'Door' : 'Door for jetway 1 (front)');
            h.txt('dockall', single ? 'Dock' : 'Dock both');
            h.txt('undockall', single ? 'Undock' : 'Undock both');
            h.txt('autolabel', full ? 'Dock automatically (arrival, GSX boarding)' : 'Dock automatically with GSX');
            h.txt('upperlabel', full ? 'Jetway 2 to the upper deck (U1)' : 'Upper deck (A380, 747) when on Auto');
            if (full) {
                for (const j of [1, 2]) {
                    const st = Math.round(getL(ap, 'STATE_' + j)), dn = Math.round(getL(ap, 'DOOR_NOW_' + j));
                    let t = EHAM_STATE[st] || '–';
                    if (st >= 2 && dn > 0) t += ` · door ${label(dn)}`;
                    h.txt('state' + j, t);
                    h.cls('state' + j, st === 3 ? 'ok' : '');
                }
                h.put('doors1', buttons('d1_', Math.round(getL(ap, 'DOOR_SEL_1'))));
                h.put('doors2', buttons('d2_', Math.round(getL(ap, 'DOOR_SEL_2'))));
            } else h.put('doors', buttons('door', Math.round(getL(ap, 'DOOR_SEL'))));
        }
        start() { if (!this.timer) this.timer = setInterval(() => this.update(), 500); this.update(); }
        stop() { if (this.timer) { clearInterval(this.timer); this.timer = null; } }
        onOpen() { this.start(); }
        onResume() { this.start(); }
        onClose() { this.stop(); }
        onPause() { this.stop(); }
        onUpdate() { }
        destroy() { this.stop(); super.destroy(); }
    }

    // Minimal app base with the interface the EFB container expects (as in the per-airport apps).
    class BaseApp {
        constructor() {
            this._isInstalled = false; this._isReady = false; this._favoriteIndex = -1;
            this.available = sdk.Subject.create(true);
            this.BootMode = 1;      // WARM: build the view when the EFB loads, so it opens instantly
            this.SuspendMode = 0;   // SLEEP
            this.options = {};
        }
        async _install(p) {
            if (this._isInstalled) return Promise.reject('App already installed.');
            this._isInstalled = true;
            this.bus = p.bus; this._unitsSettingsManager = p.unitsSettingManager; this._efbSettingsManager = p.efbSettingsManager;
            this._notificationManager = p.notificationManager; this._onboardingManager = p.onboardingManager;
            this._favoriteIndex = p.favoriteIndex != null ? p.favoriteIndex : -1;
            this.options = p.options || {};
            await this.install(p);
            this._isReady = true;
            Coherent.trigger('EFB_APP_INSTALLED', this.name, this.internalName, '1.0.3', this.getVersion());
        }
        async install() { }
        get isReady() { return this._isReady; }
        get internalName() { return this.constructor.name; }
        get unitsSettingsManager() { return this._unitsSettingsManager; }
        get efbSettingsManager() { return this._efbSettingsManager; }
        get notificationManager() { return this._notificationManager; }
        get onboardingManager() { return this._onboardingManager; }
        get compatibleAircraftModels() { return undefined; }
        get favoriteIndex() { return this._favoriteIndex; }
        set favoriteIndex(v) { this._favoriteIndex = v; }
        getIsSearchable() { return this.options.isSearchable == null ? true : this.options.isSearchable; }
        getIsFavoritable() { return this.options.isFavoritable == null ? true : this.options.isFavoritable; }
        getVersion() { return ''; }
    }

    class JetwaysApp extends BaseApp {
        get name() { return 'Jetways'; }
        get icon() { return PATH + 'icon.svg'; }
        getVersion() { return VERSION; }
        async install() {
            const efb = window.EFB_API;
            if (efb && efb.loadCss) await efb.loadCss(PATH + 'JetwaysApp.css').catch(() => { });
        }
        render() { return FS.buildComponent(JetwayView, {}); }
    }

    // The EFB container is created by the EFB itself; wait until it is ready.
    let tries = 0;
    (function register() {
        const efb = window.EFB_API;
        if (!efb || !efb.bus || typeof efb.use !== 'function') {
            if (tries++ < 120) setTimeout(register, 500);
            return;
        }
        try { efb.use(JetwaysApp); } catch (e) { console.error('[JetwaysApp] install failed', e); }
    })();
}(msfssdk);
