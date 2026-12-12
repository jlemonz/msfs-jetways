"""Build a code-driven jetway for FlyTampa EHAM from the user's own FlyTampa installation.

Copies a FlyTampa jetway model, adds animations for the parts the sim normally
steers itself (turn, tilt, telescope, cab, wheel leg), drives them - and the
canopy - from L:vars, and places the object at a stand with a small scenery BGL.

usage: python build_jw2.py <flytampa-amsterdam folder> <output package folder> <config.json>
"""
import json
import math
import os
import shutil
import struct
import sys
import uuid

ft_pkg, out_pkg, cfg_path = sys.argv[1], sys.argv[2], sys.argv[3]
cfg = json.load(open(cfg_path))
STAND = cfg['stand']                      # e.g. "F4"
LV = cfg['lvar_prefix']                   # e.g. "FTJW2_F4_"
MODEL = cfg.get('source_model', 'TypeA_granny')
TITLE = 'ft_eham_jw2_' + STAND.lower()    # SimObject title (keep even length, see BGL)
if len(TITLE) % 2:
    TITLE += '_'

src_dir = os.path.join(ft_pkg, 'SimObjects', 'Landmarks', 'FT_eham_jetways')
src_model = os.path.join(src_dir, 'model.' + MODEL)
base = next(f[:-5] for f in os.listdir(src_model) if f.endswith('.gltf'))

obj_dir = os.path.join(out_pkg, 'SimObjects', 'Landmarks', 'FT_EHAM_JW2_' + STAND)
model_dir = os.path.join(obj_dir, 'model')
tex_dir = os.path.join(obj_dir, 'texture')
if os.path.isdir(out_pkg):
    shutil.rmtree(out_pkg)
os.makedirs(model_dir)
if cfg.get('texture_fallback'):
    # use FlyTampa's own jetway textures from its package (nothing copied)
    os.makedirs(tex_dir)
    open(os.path.join(tex_dir, 'texture.cfg'), 'w').write('[fltsim]\nfallback.1=..\\..\\FT_eham_jetways\\texture\n')
else:
    shutil.copytree(os.path.join(src_dir, 'texture'), tex_dir)

# ---------------------------------------------------------------- glTF ----
g = json.load(open(os.path.join(src_model, base + '.gltf')))
binp = bytearray(open(os.path.join(src_model, base + '.bin'), 'rb').read())
nodes = {n.get('name'): i for i, n in enumerate(g['nodes'])}
FPS = 30.0                     # FlyTampa animations are keyed at 30 fps
T_END = 100 / FPS              # value 0..100 maps onto the whole key range


def add_view(data):
    while len(binp) % 4:
        binp.append(0)
    off = len(binp)
    binp.extend(data)
    g['bufferViews'].append({'buffer': 0, 'byteOffset': off, 'byteLength': len(data)})
    return len(g['bufferViews']) - 1


def add_accessor(values, kind):
    flat = [v for item in values for v in (item if isinstance(item, (list, tuple)) else [item])]
    view = add_view(struct.pack('<%df' % len(flat), *flat))
    width = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4}[kind]
    acc = {'bufferView': view, 'componentType': 5126, 'count': len(values), 'type': kind}
    cols = list(zip(*[flat[i:i + width] for i in range(0, len(flat), width)]))
    acc['min'] = [min(c) for c in cols]
    acc['max'] = [max(c) for c in cols]
    g['accessors'].append(acc)
    return len(g['accessors']) - 1


def quat(axis, deg):
    h = math.radians(deg) / 2
    s = math.sin(h)
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h)]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz]


def add_anim(name, node, path, frames):
    """frames: list of (value 0..100, output) pairs."""
    times = [v / 100.0 * T_END for v, _ in frames]
    outs = [o for _, o in frames]
    inp = add_accessor(times, 'SCALAR')
    out = add_accessor(outs, 'VEC4' if path == 'rotation' else 'VEC3')
    nid = nodes[node]
    g['animations'].append({
        'name': name,
        'channels': [{'sampler': 0, 'target': {'node': nid, 'path': path,
                      'extensions': {'ASOBO_animation_retargeting': {'id': node}}}}],
        'samplers': [{'input': inp, 'output': out, 'interpolation': 'LINEAR'}]})


def rest_rot(node):
    return g['nodes'][nodes[node]].get('rotation', [0, 0, 0, 1])


def rest_t(node):
    return g['nodes'][nodes[node]].get('translation', [0, 0, 0])


Y, Z = (0, 1, 0), (0, 0, 1)
ROT_RANGE, TILT_RANGE, EXT_MAX = 180.0, 15.0, 12.0
LEG_MIN, LEG_MAX = 0.6, 8.0

# turn the whole tunnel around the rotunda: 50 = rest, 0..100 = -180..+180 deg.
# The model's rest direction points at the aircraft side, so docking moves stay
# around 50 and never cross the seam (0 = 100 = pointing away from the aircraft).
add_anim('JW2_ROT', 'Rotation_Base', 'rotation',
         [(v, qmul(quat(Y, (v - 50) * 3.6), rest_rot('Rotation_Base'))) for v in range(0, 101, 5)])
# tilt the tunnel up/down: 50 = level, 0..100 = -15..+15 deg
add_anim('JW2_TILT', 'bone01', 'rotation',
         [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), rest_rot('bone01'))) for v in range(0, 101, 10)])
# keep the cab level again: inverse of the tilt
add_anim('JW2_CABLEVEL', 'pivot', 'rotation',
         [(v, qmul(quat(Z, (v - 50) / 50 * TILT_RANGE), rest_rot('pivot'))) for v in range(0, 101, 10)])
# telescoping sections: 0..100 = 0..12 m
for nm, node in (('JW2_EXT2', 'bone02'), ('JW2_EXT3', 'bone03')):
    t = rest_t(node)
    add_anim(nm, node, 'translation', [(v, [v / 100 * EXT_MAX, t[1], t[2]]) for v in (0, 100)])
# cab heading relative to the tunnel: 50 = straight, 0..100 = -180..+180 deg
add_anim('JW2_CAB', 'Bone05', 'rotation',
         [(v, qmul(quat(Y, (v - 50) / 50 * ROT_RANGE), rest_rot('Bone05'))) for v in range(0, 101, 5)])
# Canopy: FlyTampa's own canopy animations do not respond on this object (seen live),
# so make our own copies with exactly their motion, retimed to the same 0..100 = 0..T_END
# convention as all our other (working) animations. The canopy skeleton is left untouched.
HOOD_SRC = ['Link_Bend_L', 'Link_Bend_R', 'Link_Deployment_L', 'Link_Deployment_R',
            'Link_Horizontal_Top', 'Link_Vertical_Top']
for src in HOOD_SRC:
    a = next(x for x in g['animations'] if x['name'] == src)
    t_max = max(g['accessors'][smp['input']]['max'][0] for smp in a['samplers'])
    samplers = []
    for smp in a['samplers']:
        acc = g['accessors'][smp['input']]
        bv = g['bufferViews'][acc['bufferView']]
        off = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
        times = struct.unpack_from('<%df' % acc['count'], binp, off)
        samplers.append({'input': add_accessor([t / t_max * T_END for t in times], 'SCALAR'),
                         'output': smp['output'], 'interpolation': smp.get('interpolation', 'LINEAR')})
    g['animations'].append({'name': 'JW2_' + src.upper(),
                            'channels': [dict(ch) for ch in a['channels']], 'samplers': samplers})
    print('  canopy copy JW2_%s (%d channels, was %.2f s)' % (src.upper(), len(a['channels']), t_max))
# wheels (FlyTampa's own wheel animations do not play on this object either):
# steering of the bogie around the parent's X axis, 0..100 = -90..+90 deg, 50 = straight
X = (1, 0, 0)
add_anim('JW2_WHEEL_STEER', 'wheel_orientation', 'rotation',
         [(v, qmul(quat(X, (v - 50) / 50 * 90.0), rest_rot('wheel_orientation'))) for v in range(0, 101, 5)])
# rolling around the axle (local -X, like FlyTampa's), 0..100 = -5..+5 turns, 50 = start
add_anim('JW2_WHEEL_ROLL', 'wheel_rotation', 'rotation',
         [(v, qmul(rest_rot('wheel_rotation'), quat(X, -(v - 50) * 36.0))) for v in range(0, 101, 1)])
# wheel leg length: 0..100 = 0.6..8 m
t = rest_t('bone08')
add_anim('JW2_LEG', 'bone08', 'translation',
         [(v, [LEG_MIN + v / 100 * (LEG_MAX - LEG_MIN), t[1], t[2]]) for v in (0, 100)])

g['buffers'][0]['byteLength'] = len(binp)
g['buffers'][0]['uri'] = base + '.bin'
json.dump(g, open(os.path.join(model_dir, base + '.gltf'), 'w'))
open(os.path.join(model_dir, base + '.bin'), 'wb').write(binp)

# ---------------------------------------------------------------- XML -----
# speeds in value units per second (see value ranges above)
DRIVEN = [  # (anim, L:var suffix, speed)
    ('JW2_ROT', 'ROT', 1.2),          # ~4.3 deg/s
    ('JW2_TILT', 'TILT', '@TILT_SPEED'),     # speed from an L:var the module sets per move (default 4)
    ('JW2_CABLEVEL', 'TILT_INV', '@TILT_SPEED'),
    ('JW2_EXT2', 'EXT2', 4.0),        # ~0.5 m/s
    ('JW2_EXT3', 'EXT3', 4.0),
    ('JW2_CAB', 'CAB', 3.0),          # ~11 deg/s
    ('JW2_LEG', 'LEG', '@LEG_SPEED'),       # (default 8)
    ('JW2_WHEEL_STEER', 'WHEEL_STEER', 60.0),  # fast: follows the direction of travel
    ('JW2_WHEEL_ROLL', 'WHEEL_ROLL', 4.0),     # 4 units/s = 144 deg/s
]
HOOD = [  # our retimed copies of FlyTampa's canopy animations, each 0..100 (fraction of the full motion)
    ('JW2_LINK_BEND_L', 100), ('JW2_LINK_BEND_R', 100),
    ('JW2_LINK_DEPLOYMENT_L', 100), ('JW2_LINK_DEPLOYMENT_R', 100),
    ('JW2_LINK_HORIZONTAL_TOP', 100), ('JW2_LINK_VERTICAL_TOP', 100),
]

anim_decl = '\n'.join(
    '\t<Animation name="%s" guid="%s" type="Standard"/>' % (a, uuid.uuid4()) for a, _, _ in DRIVEN)
for a, _ in HOOD:
    anim_decl += '\n\t<Animation name="%s" guid="%s" type="Standard"/>' % (a, uuid.uuid4())


def smooth(anim, target, current, speed, extra=''):
    return f'''		<UseTemplate Name="ASOBO_SimObject_Smooth_VarEvolution">
			<ANIM_NAME>{anim}</ANIM_NAME>
			<VAR_TARGET>{target}</VAR_TARGET>
			<VAR_CURRENT>{current}</VAR_CURRENT>
			<MIN_POSITION>0</MIN_POSITION>
			<MAX_POSITION>100</MAX_POSITION>
			<SPEED>{speed}</SPEED>
			<!-- start in place: once the model has set its values, jump straight to the target -->
			<ANIMATION_BASE_CODE>{extra} (L:{LV}READY, number) 1 == (O:XMLVAR_{anim}_INIT) ! and if{{ ({target}) (&gt;{current}) 1 (&gt;O:XMLVAR_{anim}_INIT) }}</ANIMATION_BASE_CODE>
		</UseTemplate>'''


REST = cfg['rest']  # L:var values for the parked jetway (computed below by the controller defaults)
# per-hood-anim targets derived from the single HOOD L:var
hood_code = ' '.join('(L:%sHOOD, number) %s * 100 / (&gt;L:%sHOOD_%s, number)' % (LV, s, LV, a[4:])
                     for a, s in HOOD)
# Housekeeping, run inside the first moving part (ASOBO_GT_Update does not run on
# this object, seen in test): set the parked values once and derive the canopy targets.
init = ' '.join('%s (&gt;L:%s%s, number)' % (REST[s], LV, s) for _, s, _ in DRIVEN if s in REST)
init += ' 4 (&gt;L:%sTILT_SPEED, number) 8 (&gt;L:%sLEG_SPEED, number)' % (LV, LV)
# (no canopy derivation: copying L:HOOD onto all six parts every frame overwrote the module's per-side fit)
house = f"(L:{LV}READY, number) 0 == if{{ {init} 0 (&gt;L:{LV}HOOD, number) 1 (&gt;L:{LV}READY, number) }}"
comps = []
for i, (anim, suffix, speed) in enumerate(DRIVEN):
    sp = '(L:%s%s, number)' % (LV, speed[1:]) if isinstance(speed, str) else speed
    comps.append(smooth(anim, 'L:%s%s, number' % (LV, suffix), 'O:XMLVAR_%s_CUR' % anim, sp, house if i == 0 else ''))
for anim, scale in HOOD:
    comps.append(smooth(anim, 'L:%sHOOD, number' % LV, 'O:XMLVAR_%s_CUR' % anim, 25)
                 .replace('<MAX_POSITION>100</MAX_POSITION>', '<MAX_POSITION>%d</MAX_POSITION>' % scale)
                 .replace('<VAR_TARGET>L:%sHOOD, number</VAR_TARGET>' % LV,
                          '<VAR_TARGET>L:%sHOOD_%s, number</VAR_TARGET>' % (LV, anim[4:])))

xml = f'''<?xml version="1.0" encoding="utf-8" ?>
<!-- Code-driven copy of FlyTampa {base} for stand {STAND}. Personal use only. -->
<ModelInfo version="1.1" guid="{{{uuid.uuid4()}}}">
	<LODS>
		<LOD MinSize="100" ModelFile="{base}.gltf"/>
	</LODS>
{anim_decl}
</ModelInfo>

<ModelBehaviors>
	<Include Path="Asobo\\Misc\\SimObjects.xml"/>
	<Component ID="JW2_MOVE">
{chr(10).join(comps)}
	</Component>
</ModelBehaviors>
'''
open(os.path.join(model_dir, base + '.xml'), 'w', encoding='utf-8').write(xml)
open(os.path.join(model_dir, 'model.CFG'), 'w').write('[models]\nnormal=%s.xml\n' % base)
open(os.path.join(obj_dir, 'sim.cfg'), 'w').write(
    '[fltsim.0]\ntitle=%s\nmodel=\ntexture=\n\n[General]\ncategory=StaticObject\nDistanceToNotAnimate=2000\n\n'
    '[Surface]\nIgnoreObjectsCollision=1\n' % TITLE)

# ---------------------------------------------------------------- BGL -----
# One SceneryObject section with a single SimObject placement record (0x19),
# laid out like FlyTampa's own ft_eham_scene_objects.bgl.
lonr = lambda d: round((d + 180) * (3 * 0x10000000) / 360)
latr = lambda d: round((90 - d) * (2 * 0x10000000) / 180)
name = TITLE.encode() + b'\0\0'
rec = struct.pack('<HHIIiHHHHHH16sfI', 0x19, 52 + len(name), lonr(cfg['lon']), latr(cfg['lat']), 0,
                  1, 0, 0, round(cfg['heading'] * 65536 / 360) & 0xFFFF, 0, 0, b'\0' * 16, 1.0,
                  len(TITLE)) + name
QMID = 0x85A338                      # same cell FlyTampa uses for its EHAM objects
hdr = bytearray(0x38)
struct.pack_into('<II', hdr, 0, 0x19920201, 0x38)
hdr[0x10:0x14] = bytes.fromhex('03180508')
# Optional exclusion: a tiny square around the placement point of a FlyTampa
# static jetway, laid out like the exclusion records in FlyTampa's own files
# (flags, west lon, north lat, east lon, south lat). Classic object bits only.
excl = b''
if cfg.get('exclude'):
    ex = cfg['exclude']
    half = ex.get('half_size_m', 0.3)
    dlat = half / 111320.0
    dlon = half / (111320.0 * math.cos(math.radians(ex['lat'])))
    excl = struct.pack('<5I', ex.get('flags', 0xFF), lonr(ex['lon'] - dlon), latr(ex['lat'] + dlat),
                       lonr(ex['lon'] + dlon), latr(ex['lat'] - dlat))
nsec = 2 if excl else 1
struct.pack_into('<II', hdr, 0x14, nsec, 0x085A33)
sec_off = 0x38
sub_off = sec_off + 20 * nsec
data_off = sub_off + 16 * nsec
sections = struct.pack('<5I', 0x25, 1, 1, sub_off, 16)
subs = struct.pack('<4I', QMID, 1, data_off, len(rec))
if excl:
    sections += struct.pack('<5I', 0x2E, 6, 1, sub_off + 16, 16)
    subs += struct.pack('<4I', 2, 1, data_off + len(rec), len(excl))
bgl = bytes(hdr) + sections + subs + rec + excl
os.makedirs(os.path.join(out_pkg, 'scenery'))
open(os.path.join(out_pkg, 'scenery', 'ft_eham_jw2_%s.bgl' % STAND.lower()), 'wb').write(bgl)

json.dump({
    'dependencies': [], 'content_type': 'SCENERY',
    'title': 'FlyTampa EHAM - code-driven second jetway (%s)' % STAND,
    'manufacturer': '', 'creator': 'local (personal use)', 'package_version': '0.1.0',
    'minimum_game_version': '1.39.12',
    'release_notes': {'neutral': {'LastUpdate': '', 'OlderHistory': ''}},
}, open(os.path.join(out_pkg, 'manifest.json'), 'w'), indent=2)
print('built', out_pkg, 'title', TITLE, 'bgl', len(bgl), 'bytes, gltf anims', len(g['animations']))
