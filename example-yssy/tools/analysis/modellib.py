"""Read the models in a MSFS 2024 model library BGL (RIFF 'GLTF' entries: GXML ModelInfo + GLBD with one GLB per LOD,
each either plain 'GLB' or zstd-compressed 'GLBZ': 4 bytes uncompressed size + one zstd frame + padding).

    for name, guid, xml, glbs in models(path): ...     glbs = [bytes of each GLB]
    gltf_json(glb) -> (dict, bin_bytes)
"""
import json
import re
import struct
from compression import zstd

NUL = bytes(1)


def models(path):
    m = open(path, 'rb').read()
    i = m.find(b'RIFF')
    while i >= 0:
        size = struct.unpack_from('<I', m, i + 4)[0]
        if m[i + 8:i + 12] == b'GLTF':
            p, end = i + 12, i + 8 + size
            xml, glbs = '', []
            while p + 8 <= end:
                tag, ln = m[p:p + 4], struct.unpack_from('<I', m, p + 4)[0]
                body = m[p + 8:p + 8 + ln]
                if tag == b'GXML':
                    xml = body.rstrip(NUL).decode('latin1')
                elif tag == b'GLBD':
                    q = 0
                    while q + 8 <= len(body):
                        t2, l2 = body[q:q + 4], struct.unpack_from('<I', body, q + 4)[0]
                        b2 = body[q + 8:q + 8 + l2]
                        if t2 == b'GLBZ':
                            glbs.append(zstd.ZstdDecompressor().decompress(b2[4:]))
                        elif t2[:3] == b'GLB':
                            glbs.append(b2)
                        q += 8 + l2
                p += 8 + ln
            g = re.search(r'guid="\{([0-9A-Fa-f-]{36})\}"', xml)
            n = re.search(r'name="([^"]*)"', xml)
            yield (n.group(1) if n else '?'), (g.group(1).lower() if g else '?'), xml, glbs
            i = m.find(b'RIFF', i + 8 + size)
        else:
            i = m.find(b'RIFF', i + 4)


def gltf_json(glb):
    """(glTF JSON, BIN chunk). The JSON chunk may be padded after the closing brace."""
    j = glb.find(b'glTF')
    cl = struct.unpack_from('<I', glb, j + 12)[0]
    js = json.JSONDecoder().raw_decode(glb[j + 20:j + 20 + cl].decode('utf-8', 'replace'))[0]
    k = j + 20 + cl
    bl = struct.unpack_from('<I', glb, k)[0] if k + 8 <= len(glb) else 0
    return js, glb[k + 8:k + 8 + bl]
