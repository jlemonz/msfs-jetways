"""Model patches for the script installer (setup\\install.ps1): our changes to Aerosoft's jetway models, without
Aerosoft's data. As YSSY's patches, made general:

- the glTF (JSON): a list of edits of Aerosoft's own glTF (set / del / add / cut, see apply()),
- the .bin: a list of pieces, each either bytes copied from Aerosoft's own .bin ("v": source, offset, length) or our
  own bytes ("n": offset, length in the patch's .bin). Our own bytes are only what the build changed or added.

The installer checks every Aerosoft source by its SHA-256 first, then rebuilds the model; make() checks here that
this gives exactly the built model (JSON equal, .bin byte-identical).

A source is a model file of Aerosoft's jetway SimObjects ({"file": <path in the Aerosoft package>}) or a model in
Aerosoft's model library ({"lib": <GUID>}: the glTF JSON and binary chunk of that model's GLB).
"""
import copy
import hashlib
import json
import struct

MIN_COPY = 32          # shortest run of bytes taken from Aerosoft's .bin instead of shipped


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ JSON edits --
def diff(a, b, path, ops):
    """Edits that turn a into b (in place, in order)."""
    if type(a) is not type(b) or not isinstance(a, (dict, list)):
        if a != b or type(a) is not type(b):
            ops.append({'p': path, 'o': 'set', 'v': b})
        return
    if isinstance(a, dict):
        for k in a:
            if k not in b:
                ops.append({'p': path + [k], 'o': 'del'})
        for k in b:
            if k not in a:
                ops.append({'p': path + [k], 'o': 'set', 'v': b[k]})
            else:
                diff(a[k], b[k], path + [k], ops)
        return
    n = min(len(a), len(b))
    if len(b) < len(a):
        ops.append({'p': path, 'o': 'cut', 'v': len(b)})
    for i in range(n):
        diff(a[i], b[i], path + [i], ops)
    for i in range(n, len(b)):
        ops.append({'p': path, 'o': 'add', 'v': b[i]})


def apply(doc, ops):
    """As Invoke-JsonEdit in install.ps1."""
    for op in ops:
        p, o = op['p'], op['o']
        cur = doc
        for k in p[:-1] if o in ('set', 'del') else p:
            cur = cur[k]
        if o == 'add':
            cur.append(copy.deepcopy(op['v']))
        elif o == 'cut':
            del cur[op['v']:]
        elif o == 'set':
            if isinstance(cur, list):
                cur[p[-1]] = copy.deepcopy(op['v'])
            else:
                cur[p[-1]] = copy.deepcopy(op['v'])
        else:
            del cur[p[-1]]
    return doc


# --------------------------------------------------------------------------------------------- .bin pieces --
def pieces(out, srcs):
    """out as pieces: ("v", source index, offset, length) from srcs[i], or ("n", offset, length) of our own bytes.
    srcs[0] is the model's own Aerosoft .bin: where out keeps its layout (the build appends to it), compared in place;
    the rest of out is looked up in every source (runs of at least MIN_COPY bytes, 4-byte aligned)."""
    segs, own = [], bytearray()

    def put(kind, *v):
        if kind == 'n':
            at, n = v
            if segs and segs[-1][0] == 'n':
                segs[-1][2] += n
            else:
                segs.append(['n', len(own), n])
            own.extend(out[at:at + n])
        else:
            si, off, n = v
            if segs and segs[-1][0] == 'v' and segs[-1][1] == si and segs[-1][2] + segs[-1][3] == off:
                segs[-1][3] += n
            else:
                segs.append(['v', si, off, n])

    src0 = srcs[0]
    n0 = min(len(src0), len(out))
    B = 4096
    for at in range(0, n0, B):
        e = min(at + B, n0)
        if out[at:e] == src0[at:e]:
            put('v', 0, at, e - at)
            continue
        w = at
        while w < e:
            k = min(w + 4, e)
            if out[w:k] == src0[w:k]:
                put('v', 0, w, k - w)
            else:
                put('n', w, k - w)
            w = k
    # short copies back to our own bytes (each piece costs more than a few bytes)
    tail = out[n0:]
    if tail:
        K = 16
        index = {}
        for si, s in enumerate(srcs):
            for o in range(0, len(s) - K + 1, 4):
                index.setdefault(s[o:o + K], (si, o))
        p = n0
        lit = p
        while p + K <= len(out):
            hit = index.get(out[p:p + K])
            if hit:
                si, o = hit
                s = srcs[si]
                n = K
                while p + n < len(out) and o + n < len(s) and out[p + n] == s[o + n]:
                    n += 1
                if n >= MIN_COPY:
                    if p > lit:
                        put('n', lit, p - lit)
                    put('v', si, o, n)
                    p += n
                    lit = p
                    continue
            p += 4
        if len(out) > lit:
            put('n', lit, len(out) - lit)
    # tiny copies between own bytes cost more than they save: fold them into our own bytes
    merged, mown = [], bytearray()
    for s in segs:
        if s[0] == 'v' and s[3] < 8 and merged and merged[-1][0] == 'n':
            # keep: copying Aerosoft's bytes; shipping them would be shipping their data
            pass
        if s[0] == 'n':
            chunk = own[s[1]:s[1] + s[2]]
            if merged and merged[-1][0] == 'n':
                merged[-1][2] += len(chunk)
            else:
                merged.append(['n', len(mown), len(chunk)])
            mown.extend(chunk)
        else:
            merged.append(s)
    return merged, bytes(mown)


def assemble(segs, own, srcs):
    r = bytearray()
    for s in segs:
        if s[0] == 'v':
            r.extend(srcs[s[1]][s[2]:s[2] + s[3]])
        else:
            r.extend(own[s[1]:s[1] + s[2]])
    return bytes(r)


# ------------------------------------------------------------------------------------------------ sources --
def library_glb(lib_path, guid):
    """(glTF JSON bytes, binary chunk) of a model in Aerosoft's model library (as library_glb in build_jetways.py)."""
    import mmap
    with open(lib_path, 'rb') as fh:
        m = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        i = m.find(guid.upper().encode())
        assert i >= 0, 'model %s not in the model library' % guid
        k = m.find(b'glTF', i)
        clen = struct.unpack_from('<I', m, k + 12)[0]
        js = bytes(m[k + 20:k + 20 + clen])
        bo = k + 20 + clen
        b = bytes(m[bo + 8:bo + 8 + struct.unpack_from('<I', m, bo)[0]])
    return js, b


def load_json(raw):
    """Aerosoft's glTF JSON as the installer reads it (it ignores what follows the JSON, e.g. a GLB chunk's padding)."""
    t = raw.decode('utf-8', 'replace').lstrip('﻿')
    v, _ = json.JSONDecoder().raw_decode(t)
    return v


def make(built_gltf, built_bin, src_json_raw, srcs, src_names):
    """One patch: {"src": ..., "ops": [...], "pieces": [...], ...} and our own bytes. Checked against the build."""
    built = json.load(open(built_gltf, encoding='utf-8'))
    out = open(built_bin, 'rb').read()
    base = load_json(src_json_raw)
    # the build writes the .bin's name and length itself: leave those to the installer
    ops = []
    diff(copy.deepcopy(base), built, [], ops)
    assert apply(copy.deepcopy(base), ops) == built, built_gltf + ': JSON patch self-check failed'
    segs, own = pieces(out, srcs)
    assert assemble(segs, own, srcs) == out, built_bin + ': .bin patch self-check failed'
    return {'ops': ops, 'pieces': segs, 'sources': src_names, 'bin_length': len(out)}, own
