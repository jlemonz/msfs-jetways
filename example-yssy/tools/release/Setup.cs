// YSSY Jetways - installer / uninstaller (Windows program, needs nothing installed).
// Port of the CYYZ / KLAS Jetways installers (themselves ports of KSFO / EDDM / EDDF / EHAM) for FlyTampa Sydney in MSFS 2024.
//
// Builds the add-on on this PC from YOUR OWN FlyTampa Sydney installation. Nothing from FlyTampa is included in
// the download: each jetway model is made from the FlyTampa jetway model you own plus our changes (a patch per LOD).
//
// Install:
//   1. copies the package "yssy-jetways" (module, scenery placements of our jetways) to Community, and the EFB app
//      "Jetways" shared by all Jetways airports (package "jetways-efb", SharedEfb.cs) unless a newer one is there,
//   2. builds the jetways (every jetway of the multi-jetway stands 8, 9, 10, 24, 57, 59, 61, D10; option: also the
//      single stands) from FlyTampa's jetway models into that package,
//   3. in FlyTampa's airport file (backup first): the chosen stands' sim jetway records spawn an invisible object
//      instead (our jetway stands on that spot); the same for any other YSSY airport file in Community with
//      FlyTampa's jetways (e.g. a BeyondATC taxi mod), matched by position,
//   4. hides FlyTampa's 13 static jetways at those stands (our moving copies stand in their place): their triangles
//      in FlyTampa's model library are made empty in place (the changed bytes are backed up first),
//   5. sets those stands in your GSX YSSY profile(s) (backups first); without one, creates a small one.
// Run it again after a FlyTampa update. Uninstall puts every backed-up file and byte back.
//
// Without a window:  Setup.exe install|uninstall [--community <folder>] [--gsx <folder>]   (single stands: always)
// Everything it prints also goes to %LOCALAPPDATA%\YSSY-Jetways\setup.log
//
// Compiled with the C# compiler that comes with Windows (.NET Framework 4, C# 5).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("YSSY Jetways Setup")]
[assembly: AssemblyProduct("YSSY Jetways")]
[assembly: AssemblyDescription("Installer for YSSY Jetways (for FlyTampa Sydney, MSFS 2024)")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]
[assembly: AssemblyInformationalVersion("@VERSION@")]
[assembly: AssemblyCompany("YSSY Jetways")]
[assembly: AssemblyCopyright("YSSY Jetways - freeware add-on for MSFS 2024")]
[assembly: AssemblyTrademark("")]
[assembly: AssemblyCulture("")]
[assembly: System.Runtime.InteropServices.ComVisible(false)]

class SetupError : Exception { public SetupError(string m) : base(m) { } }

// ------------------------------------------------------------------- JSON --
// Small reader/writer that keeps key order and the exact text of every number (from the EHAM installer).
class Num {
    public string Raw;
    public Num(string raw) { Raw = raw; }
    public Num(int v) { Raw = v.ToString(CultureInfo.InvariantCulture); }
    public Num(long v) { Raw = v.ToString(CultureInfo.InvariantCulture); }
    public Num(double v) { Raw = Json.Dbl(v); }
    public double D { get { return double.Parse(Raw, NumberStyles.Float, CultureInfo.InvariantCulture); } }
    public int I { get { return (int)D; } }
}
class JObj {
    public List<string> Keys = new List<string>();
    Dictionary<string, object> map = new Dictionary<string, object>();
    public object this[string k] {
        get { object v; return map.TryGetValue(k, out v) ? v : null; }
        set { if (!map.ContainsKey(k)) Keys.Add(k); map[k] = value; }
    }
    public bool Has(string k) { return map.ContainsKey(k); }
    public JObj Set(string k, object v) { this[k] = v; return this; }
    public string S(string k) { return (string)this[k]; }
    public double D(string k) { return ((Num)this[k]).D; }
    public int I(string k, int def) { return Has(k) ? ((Num)this[k]).I : def; }
    public JObj O(string k) { return (JObj)this[k]; }
    public List<object> L(string k) { return (List<object>)this[k]; }
    public JObj Copy() { JObj c = new JObj(); foreach (string k in Keys) c[k] = map[k]; return c; }
    public void Remove(string k) { if (map.Remove(k)) Keys.Remove(k); }
}
static class Json {
    public static string Dbl(double v) {
        string s = v.ToString("R", CultureInfo.InvariantCulture);
        if (double.Parse(s, CultureInfo.InvariantCulture) != v) s = v.ToString("G17", CultureInfo.InvariantCulture);
        if (s.IndexOfAny(new[] { '.', 'E', 'e' }) < 0) s += ".0";
        return s;
    }
    public static object Load(string path) { return Parse(File.ReadAllText(path, Encoding.UTF8)); }
    public static object Parse(string s) { int i = 0; return Value(s, ref i); }
    static void Ws(string s, ref int i) { while (i < s.Length && (char.IsWhiteSpace(s[i]) || s[i] == '\uFEFF')) i++; }
    static object Value(string s, ref int i) {
        Ws(s, ref i);
        if (i >= s.Length) throw new SetupError("unexpected end of a JSON file");
        char c = s[i];
        if (c == '{') {
            JObj o = new JObj(); i++; Ws(s, ref i);
            if (s[i] == '}') { i++; return o; }
            while (true) {
                Ws(s, ref i); string k = Str(s, ref i); Ws(s, ref i);
                if (s[i] != ':') throw new SetupError("bad JSON file"); i++;
                o[k] = Value(s, ref i); Ws(s, ref i);
                if (s[i] == ',') { i++; continue; }
                if (s[i] == '}') { i++; return o; }
                throw new SetupError("bad JSON file");
            }
        }
        if (c == '[') {
            List<object> l = new List<object>(); i++; Ws(s, ref i);
            if (s[i] == ']') { i++; return l; }
            while (true) {
                l.Add(Value(s, ref i)); Ws(s, ref i);
                if (s[i] == ',') { i++; continue; }
                if (s[i] == ']') { i++; return l; }
                throw new SetupError("bad JSON file");
            }
        }
        if (c == '"') return Str(s, ref i);
        if (string.CompareOrdinal(s, i, "true", 0, 4) == 0) { i += 4; return true; }
        if (string.CompareOrdinal(s, i, "false", 0, 5) == 0) { i += 5; return false; }
        if (string.CompareOrdinal(s, i, "null", 0, 4) == 0) { i += 4; return null; }
        int st = i;
        while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0) i++;
        if (i == st) throw new SetupError("bad JSON file");
        return new Num(s.Substring(st, i - st));
    }
    static string Str(string s, ref int i) {
        if (s[i] != '"') throw new SetupError("bad JSON file");
        i++;
        StringBuilder b = new StringBuilder();
        while (s[i] != '"') {
            if (s[i] != '\\') { b.Append(s[i++]); continue; }
            char e = s[i + 1]; i += 2;
            switch (e) {
                case 'n': b.Append('\n'); break;
                case 'r': b.Append('\r'); break;
                case 't': b.Append('\t'); break;
                case 'b': b.Append('\b'); break;
                case 'f': b.Append('\f'); break;
                case 'u': b.Append((char)Convert.ToInt32(s.Substring(i, 4), 16)); i += 4; break;
                default: b.Append(e); break;
            }
        }
        i++;
        return b.ToString();
    }
    public static void Save(object v, string path, bool indent) {
        StringBuilder b = new StringBuilder();
        Write(v, b, indent, 0);
        File.WriteAllText(path, b.ToString(), new UTF8Encoding(false));
    }
    static void Nl(StringBuilder b, bool indent, int depth) { if (indent) { b.Append('\n'); b.Append(' ', depth * 2); } }
    static void Write(object v, StringBuilder b, bool indent, int depth) {
        if (v == null) b.Append("null");
        else if (v is bool) b.Append((bool)v ? "true" : "false");
        else if (v is Num) b.Append(((Num)v).Raw);
        else if (v is string) {
            b.Append('"');
            foreach (char c in (string)v) {
                if (c == '"' || c == '\\') b.Append('\\').Append(c);
                else if (c < 32 || c > 126) b.Append("\\u").Append(((int)c).ToString("x4"));
                else b.Append(c);
            }
            b.Append('"');
        }
        else if (v is JObj) {
            JObj o = (JObj)v; b.Append('{'); bool first = true;
            foreach (string k in o.Keys) {
                if (!first) b.Append(indent ? "," : ", "); first = false;
                Nl(b, indent, depth + 1);
                Write(k, b, indent, 0); b.Append(": "); Write(o[k], b, indent, depth + 1);
            }
            if (!first) Nl(b, indent, depth);
            b.Append('}');
        }
        else {
            List<object> l = (List<object>)v; b.Append('['); bool first = true;
            foreach (object x in l) {
                if (!first) b.Append(indent ? "," : ", "); first = false;
                Nl(b, indent, depth + 1);
                Write(x, b, indent, depth + 1);
            }
            if (!first) Nl(b, indent, depth);
            b.Append(']');
        }
    }
}

// ---------------------------------------------------------- one jetway --
// A jetway SimObject = our own files (setup\objects\SYJW_<id>: sim.cfg, model.xml, model.CFG, texture.cfg) + the
// model: per LOD, FlyTampa's glTF of that jetway type with our edits (setup\patches\<key>.json: the animations and
// nodes we add, the renamed nodes, the re-skinned canopy frame, LOD1's cab mesh) and its .bin with our bytes appended
// (<key>.bin). Same result, byte for byte in the .bin and
// value for value in the glTF, as tools/build_jetways.py (make_release.py checks that when it makes the patch).
class JetwayBuilder {
    class Model { public JObj Patch; public byte[] Tail; public string GltfText; public byte[] Bin; }
    Dictionary<string, Model> cache = new Dictionary<string, Model>();
    string vendor, here;
    public JetwayBuilder(string vendor, string here) { this.vendor = vendor; this.here = here; }

    public static string Sha(byte[] b) {
        using (System.Security.Cryptography.SHA256 h = System.Security.Cryptography.SHA256.Create()) {
            StringBuilder s = new StringBuilder();
            foreach (byte x in h.ComputeHash(b)) s.Append(x.ToString("x2"));
            return s.ToString();
        }
    }
    Model Load(string key) {
        Model m;
        if (cache.TryGetValue(key, out m)) return m;
        m = new Model();
        m.Patch = (JObj)Json.Load(Path.Combine(here, "setup\\patches\\" + key + ".json"));
        m.Tail = File.ReadAllBytes(Path.Combine(here, "setup\\patches\\" + key + ".bin"));
        string src = Path.Combine(vendor, m.Patch.S("src")), bin = Path.ChangeExtension(src, ".bin");
        if (!File.Exists(src) || !File.Exists(bin)) throw new SetupError("FlyTampa's jetway model was not found (" + src + ")");
        byte[] g = File.ReadAllBytes(src);
        m.Bin = File.ReadAllBytes(bin);
        if (Sha(g) != m.Patch.S("gltf_sha256") || Sha(m.Bin) != m.Patch.S("bin_sha256"))
            throw new SetupError("FlyTampa's jetway model " + Path.GetFileName(src) + " is not the version this YSSY Jetways release was made for " +
                                 "(FlyTampa Sydney 2.6.0). Look for an update of YSSY Jetways.");
        if (m.Patch.Has("refs")) {   // bytes copied from FlyTampa's .bin files (LOD1's cab mesh from LOD0, the canopy frame
                                     // vertices from the LOD's own .bin): taken from the user's own files
            string rs = Path.Combine(vendor, m.Patch.S("ref_src"));
            if (!File.Exists(rs)) throw new SetupError("FlyTampa's jetway model was not found (" + rs + ")");
            byte[] r = File.ReadAllBytes(rs);
            if (Sha(r) != m.Patch.S("ref_sha256"))
                throw new SetupError("FlyTampa's jetway model " + Path.GetFileName(rs) + " is not the version this YSSY Jetways release was made for " +
                                     "(FlyTampa Sydney 2.6.0). Look for an update of YSSY Jetways.");
            byte[] t = new byte[((Num)m.Patch["tail_length"]).I];
            int li = 0, pos = 0;
            foreach (object x in m.Patch.L("refs")) {
                List<object> e = (List<object>)x;
                int to = ((Num)e[0]).I, at = ((Num)e[1]).I, n = ((Num)e[2]).I;
                byte[] sb = e.Count > 3 && ((Num)e[3]).I == 1 ? m.Bin : r;   // 0: LOD0's .bin, 1: this LOD's own .bin
                Buffer.BlockCopy(m.Tail, li, t, pos, to - pos); li += to - pos;
                Buffer.BlockCopy(sb, at, t, to, n); pos = to + n;
            }
            Buffer.BlockCopy(m.Tail, li, t, pos, m.Tail.Length - li);
            if (m.Patch.Has("fixes"))   // our changes inside a copied block (the canopy frame's new joints / weights)
                foreach (object x in m.Patch.L("fixes")) {
                    List<object> e = (List<object>)x;
                    int to = ((Num)e[0]).I;
                    string h = (string)e[1];
                    for (int i = 0; i < h.Length / 2; i++) t[to + i] = Convert.ToByte(h.Substring(2 * i, 2), 16);
                }
            m.Tail = t;
        }
        m.GltfText = Encoding.UTF8.GetString(g);
        cache[key] = m;
        return m;
    }
    // edits as make_release.py writes them: p = path (keys / indices), o = set | del | add (append to the list at p) | cut
    static object Step(object cur, object k) { return k is string ? ((JObj)cur)[(string)k] : ((List<object>)cur)[((Num)k).I]; }
    static void Apply(JObj doc, List<object> ops) {
        foreach (object x in ops) {
            JObj op = (JObj)x;
            List<object> p = op.L("p");
            string o = op.S("o");
            object cur = doc;
            int n = o == "set" || o == "del" ? p.Count - 1 : p.Count;
            for (int i = 0; i < n; i++) cur = Step(cur, p[i]);
            if (o == "add") { ((List<object>)cur).Add(op["v"]); continue; }
            if (o == "cut") { List<object> l = (List<object>)cur; int c = ((Num)op["v"]).I; l.RemoveRange(c, l.Count - c); continue; }
            object last = p[p.Count - 1];
            if (o == "set") {
                if (last is string) ((JObj)cur)[(string)last] = op["v"]; else ((List<object>)cur)[((Num)last).I] = op["v"];
            } else ((JObj)cur).Remove((string)last);
        }
    }
    static void CopyTree(string src, string dst) {
        Directory.CreateDirectory(dst);
        foreach (string f in Directory.GetFiles(src)) File.Copy(f, Path.Combine(dst, Path.GetFileName(f)), true);
        foreach (string d in Directory.GetDirectories(src)) CopyTree(d, Path.Combine(dst, Path.GetFileName(d)));
    }

    // One jetway SimObject (j: an entry of setup\jetways.json).
    public void Build(string dstRoot, JObj j) {
        string name = "SYJW_" + j.S("id"), obj = Path.Combine(dstRoot, name);
        CopyTree(Path.Combine(here, "setup\\objects\\" + name), obj);
        foreach (object key in j.L("patches")) {   // one per LOD (FlyTampa YSSY: LOD0, LOD1, LOD2)
            Model m = Load((string)key);
            JObj g = (JObj)Json.Parse(m.GltfText);   // a fresh copy: the edits change it
            Apply(g, m.Patch.L("ops"));
            string md = Path.Combine(obj, "model"), outName = m.Patch.S("out");
            Json.Save(g, Path.Combine(md, outName), false);
            using (FileStream f = File.Create(Path.Combine(md, Path.ChangeExtension(outName, ".bin")))) {
                f.Write(m.Bin, 0, m.Bin.Length);
                f.Write(m.Tail, 0, m.Tail.Length);
            }
        }
    }
}

// ------------------------------------------------------- airport files --
static class Airport {
    static uint U32(byte[] b, int o) { return BitConverter.ToUInt32(b, o); }
    static int U16(byte[] b, int o) { return BitConverter.ToUInt16(b, o); }
    static void Put32(byte[] b, int o, long v) { Buffer.BlockCopy(BitConverter.GetBytes((uint)v), 0, b, o, 4); }
    // embedded SimObject of a jetway record at o (osz bytes): fixed part, title length, [0x1D: 2 bytes], title,
    // 2 / 3 zero bytes. 0x1D comes in two lengths: FlyTampa (KLAS, YSSY) writes the short one (length at +48, title at +54),
    // Flightbeam the long one (+76 / +82): take the one whose sizes add up.
    static bool Layout(byte[] b, int o, long osz, out int fix, out int gap, out int after) {
        int oid = U16(b, o);
        fix = 48; gap = oid == 0x19 ? 0 : 2; after = oid == 0x19 ? 2 : 3;
        if (oid == 0x19) return true;
        if (oid != 0x1D) return false;
        foreach (int f in new[] { 48, 76 }) {
            if (o + f + 4 > b.Length) continue;
            long len = U32(b, o + f);
            if (len > 0 && len <= 128 && osz == f + 4 + gap + len + after) { fix = f; return true; }
        }
        return false;
    }
    static double Lon(byte[] b, int o) { return U32(b, o) * 360.0 / (3.0 * 0x10000000) - 180; }
    static double Lat(byte[] b, int o) { return 90 - U32(b, o) * 180.0 / (2.0 * 0x10000000); }
    static double Dist(double lat1, double lon1, double lat2, double lon2) {
        double dn = (lat1 - lat2) * 111320, de = (lon1 - lon2) * 111320 * Math.Cos(lat1 * Math.PI / 180);
        return Math.Sqrt(dn * dn + de * de);
    }
    // stand name of a jetway record: gate letter (none for GATE) + number + stand suffix (A1V, G13S)
    static string Name(byte[] b, int p) {
        int pk = U16(b, p + 6), gate = U16(b, p + 8); long suf = U32(b, p + 10);
        string n = (gate >= 0x0C ? ((char)('A' + gate - 0x0C)).ToString() : gate == 10 ? "" : gate.ToString()) + pk;
        if (suf >= 12 && suf < 12 + 26) n += (char)('A' + suf - 12);
        return n;
    }

    // titles of the sim jetway records in a BGL (empty if it has none)
    public static List<string> JetwayTitles(string path) {
        byte[] b = File.ReadAllBytes(path);
        List<string> r = new List<string>();
        for (int i = 0; i + 30 < b.Length; i++) {
            if (b[i] != 0xDE || b[i + 1] != 0) continue;
            uint sz = U32(b, i + 2), osz = U32(b, i + 14);
            int fix, gap, after;
            if (!(60 < sz && sz < 300 && 40 < osz && osz < sz) || i + 20 > b.Length || !Layout(b, i + 18, osz, out fix, out gap, out after)) continue;
            int o = i + 18;
            long len = U32(b, o + fix), start = o + fix + 4 + gap;
            if (start >= b.Length) { r.Add(""); continue; }
            r.Add(Encoding.ASCII.GetString(b, (int)start, (int)Math.Min(len, b.Length - start)));
        }
        return r;
    }
    public static bool Any(List<string> titles, string prefix) {
        foreach (string t in titles) if (t.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)) return true;
        return false;
    }
    static List<int[]> Walk(byte[] b, int p, int end) {   // (id, pos, size) of the airport's sub-records
        List<int[]> r = new List<int[]>(); bool jetway = false;
        while (p < end) {
            if (p + 6 > end) return null;
            int id = U16(b, p); long s = U32(b, p + 2);
            if (s < 6 || p + s > end) return null;
            r.Add(new[] { id, p, (int)s }); jetway |= id == 0xDE;
            p += (int)s;
        }
        return p == end && jetway ? r : null;
    }

    // FlyTampa CYYZ placed some second jetways as SimObjects (its animated jetway model; no jetway record points at
    // them), as Flightbeam at KSFO; YSSY has none (its second / third jetways are static: HideStatics). Kept for a
    // FlyTampa update that adds some. Give each such placement our copy's title; ours has exactly the same
    // length, so only the title bytes change. Also used for a FlyTampa jetway another YSSY add-on places on the spot of
    // one of our record jetways (a BeyondATC taxi mod, seen at CYYZ): it gets the invisible object's 16-letter title.
    // want: (lat, lon, FlyTampa title, our title).
    public static int RetitlePlacements(byte[] b, List<object[]> want) {
        int nsec = (int)U32(b, 0x14), n = 0;
        for (int s = 0; s < nsec; s++) {
            int h = 0x38 + s * 20, t = (int)U32(b, h), nsub = (int)U32(b, h + 8), off = (int)U32(b, h + 12);
            if (t != 0x25) continue;
            for (int k = 0; k < nsub; k++) {
                int o = (int)U32(b, off + k * 16 + 8), size = (int)U32(b, off + k * 16 + 12), p = o;
                while (p < o + size) {
                    int id = U16(b, p), rs = U16(b, p + 2);
                    if (rs < 4) break;
                    int fix, gap, after;
                    if ((id == 0x19 || id == 0x1D) && Layout(b, p, rs, out fix, out gap, out after)) {
                        // 0x19: title length at +48, title at +52; 0x1D: FlyTampa +48 / +54, Flightbeam +76 / +82
                        int len = (int)U32(b, p + fix), to = p + fix + 4 + gap;
                        string title = Encoding.ASCII.GetString(b, to, Math.Min(len, b.Length - to)).TrimEnd('\0');
                        double lon = Lon(b, p + 4), lat = Lat(b, p + 8);
                        foreach (object[] w in want) {
                            if (!((string)w[2]).Equals(title, StringComparison.OrdinalIgnoreCase)) continue;
                            if (Dist(lat, lon, (double)w[0], (double)w[1]) > 0.5) continue;
                            string mine = (string)w[3];
                            if (mine.Length != len) throw new SetupError("unexpected title length at a placed jetway");
                            Encoding.ASCII.GetBytes(mine, 0, mine.Length, b, to);
                            n++;
                            break;
                        }
                    }
                    p += rs;
                }
            }
        }
        return n;
    }

    // Point the jetway records standing on the chosen spots (lat, lon of our record jetways, within 1 m) to the
    // title. By position, not by stand name: another YSSY airport file (the BeyondATC taxi mod) names some stands
    // differently (seen at CYYZ: 143 / 143A, 191 / 193 swapped). Only the model title in those records changes (plus the sizes /
    // offsets that follow from its length).
    public static byte[] Retarget(byte[] b, List<double[]> spots, string newTitle, out int total, out int changed) {
        int nsec = (int)U32(b, 0x14);
        List<int[]> subs = new List<int[]>();     // table pos, type, data offset, size
        for (int s = 0; s < nsec; s++) {
            int h = 0x38 + s * 20, t = (int)U32(b, h), nsub = (int)U32(b, h + 8), off = (int)U32(b, h + 12);
            for (int k = 0; k < nsub; k++) subs.Add(new[] { off + k * 16, t, (int)U32(b, off + k * 16 + 8), (int)U32(b, off + k * 16 + 12) });
        }
        List<int[]> ap = subs.FindAll(x => x[1] == 3);
        if (ap.Count != 1) throw new SetupError("expected one airport subsection");
        int A = ap[0][2], rid = U16(b, A), rsz = (int)U32(b, A + 2), end = A + rsz;
        if (rid != 0x56 && rid != 0x113) throw new SetupError("not an airport record");
        List<int[]> recs = null;   // the header length differs per record version: take the one that walks exactly
        for (int h = 0x20; h < 0x100 && recs == null; h += 2) recs = Walk(b, A + h, end);
        if (recs == null) throw new SetupError("unknown airport record layout");
        List<byte> o = new List<byte>(b.Length + 64);
        int copied = 0, first = -1;
        total = 0; changed = 0;
        foreach (int[] r in recs) {
            if (r[0] != 0xDE) continue;
            total++;
            int p = r[1], s = r[2];
            string title = newTitle;
            double rlat = Lat(b, p + 18 + 8), rlon = Lon(b, p + 18 + 4);
            if (!spots.Exists(x => Dist(rlat, rlon, x[0], x[1]) < 1.0)) continue;
            int osz = (int)U32(b, p + 14), obj = p + 18, fix, gap, after;
            if (!Layout(b, obj, osz, out fix, out gap, out after)) throw new SetupError("unexpected object layout");
            int oldLen = (int)U32(b, obj + fix), toff = fix + 4 + gap;
            if (osz != toff + oldLen + after) throw new SetupError("unexpected object layout");
            int newObj = toff + title.Length + after, newRec = (18 + newObj + 3) / 4 * 4;
            byte[] n = new byte[newRec];
            Buffer.BlockCopy(b, p, n, 0, 18 + toff);
            Put32(n, 18 + fix, title.Length);
            Encoding.ASCII.GetBytes(title, 0, title.Length, n, 18 + toff);
            n[20] = (byte)newObj; n[21] = (byte)(newObj >> 8);     // object's own size field
            Put32(n, 2, newRec); Put32(n, 14, newObj);
            o.AddRange(new ArraySegment<byte>(b, copied, p - copied));
            o.AddRange(n);
            copied = p + s;
            if (first < 0) first = p;
            changed++;
        }
        if (changed == 0) throw new SetupError("nothing to change");
        o.AddRange(new ArraySegment<byte>(b, copied, b.Length - copied));
        byte[] res = o.ToArray();
        int delta = res.Length - b.Length;
        Put32(res, A + 2, rsz + delta);
        foreach (int[] x in subs) {
            if (x[1] == 3) Put32(res, x[0] + 12, x[3] + delta);
            else if (x[2] > first) Put32(res, x[0] + 8, x[2] + delta);
        }
        return res;
    }
}

// --------------------------------------------------------------- setup --
static class Setup {
    public const string PKG = "yssy-jetways";
    public static Action<string> Out = s => { };
    public static Action<int, int> Progress = (i, n) => { };
    // option: also take over the single-jetway stands (their jetways become ours, so AI traffic gets them)
    public static bool Singles = true;   // always (user 2026-12-11: no option any more, as EDDM since 1.2.0)
    public static bool LastSingles() { try { JObj st = LoadState(); return !(st.Has("singles") && st["singles"] is bool) || (bool)st["singles"]; } catch (Exception) { return true; } }
    static readonly Encoding Bytes = Encoding.GetEncoding(28591);   // keeps every byte of a file we only partly edit
    static string Here { get { return Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location); } }
    public static string StateDir { get { return Path.Combine(Env("LOCALAPPDATA"), "YSSY-Jetways"); } }
    static string BackupDir { get { return Path.Combine(StateDir, "backup"); } }
    static string StateFile { get { return Path.Combine(StateDir, "installed.json"); } }
    static string Env(string n) { return Environment.GetEnvironmentVariable(n) ?? ""; }
    static void Say(string s) { Out(s); }

    public static string FindCommunity() {
        string[] c = { Path.Combine(Env("LOCALAPPDATA"), "Packages\\Microsoft.Limitless_8wekyb3d8bbwe\\LocalCache\\UserCfg.opt"),
                       Path.Combine(Env("APPDATA"), "Microsoft Flight Simulator 2024\\UserCfg.opt") };
        foreach (string f in c) {
            if (!File.Exists(f)) continue;
            Match m = Regex.Match(File.ReadAllText(f), "InstalledPackagesPath\\s+\"([^\"]+)\"");
            if (m.Success && Directory.Exists(Path.Combine(m.Groups[1].Value, "Community"))) return Path.Combine(m.Groups[1].Value, "Community");
        }
        return "";
    }
    public static string DefaultGsx() { return Path.Combine(Env("APPDATA"), "Virtuali\\GSX\\MSFS"); }
    static string[] SortedDirs(string d) { string[] r = Directory.GetDirectories(d); Array.Sort(r, StringComparer.Ordinal); return r; }

    // every file under root (links inside a package are not followed). A folder that can't be read is skipped.
    static readonly string[] NoScenery = { "SimObjects", "html_ui", "ContentInfo", "CGL", "CGL-highres", "Panels", "Effects", "Sound", "Textures", "Texture", "MaterialLibs" };
    static IEnumerable<string> Files(string root) { return Files(root, false); }
    static IEnumerable<string> Files(string root, bool sceneryOnly) {
        Stack<string> todo = new Stack<string>(); todo.Push(root);
        while (todo.Count > 0) {
            string d = todo.Pop(); string[] fs, ds;
            try { fs = Directory.GetFiles(d); ds = Directory.GetDirectories(d); }
            catch (Exception) { continue; }
            foreach (string f in fs) yield return f;
            foreach (string s in ds) {
                if (sceneryOnly && Array.Exists(NoScenery, n => n.Equals(Path.GetFileName(s), StringComparison.OrdinalIgnoreCase))) continue;
                bool link;
                try { link = (File.GetAttributes(s) & FileAttributes.ReparsePoint) != 0; }
                catch (Exception) { continue; }
                if (!link) todo.Push(s);
            }
        }
    }
    // FlyTampa Sydney: the package with its jetway SimObjects and its airport file
    public const string AIRPORT_BGL = "scenery\\world\\scenery\\Syd_build.bgl";
    public static string FindVendor(string community) {
        if (!Directory.Exists(community)) return null;
        foreach (string root in SortedDirs(community)) {
            if (!Directory.Exists(Path.Combine(root, "SimObjects\\Landmarks\\ft_yssy_jetway_A"))) continue;
            if (File.Exists(Path.Combine(root, AIRPORT_BGL))) return root;
        }
        return null;
    }
    public static bool SimRunning() { return Process.GetProcessesByName("FlightSimulator2024").Length > 0; }

    static void CopyTree(string src, string dst) {
        Directory.CreateDirectory(dst);
        foreach (string f in Directory.GetFiles(src)) File.Copy(f, Path.Combine(dst, Path.GetFileName(f)), true);
        foreach (string d in Directory.GetDirectories(src)) CopyTree(d, Path.Combine(dst, Path.GetFileName(d)));
    }
    static void UpdateLayout(string pkgRoot, string rel) {   // the size of one file in a package's layout.json
        string lj = Path.Combine(pkgRoot, "layout.json");
        if (!File.Exists(lj)) return;
        long size = new FileInfo(Path.Combine(pkgRoot, rel)).Length;
        string s = Bytes.GetString(File.ReadAllBytes(lj));
        string s2 = Regex.Replace(s, "(\"path\":\\s*\"" + Regex.Escape(rel.Replace('\\', '/')) + "\",\\s*\"size\":\\s*)\\d+",
                                  m => m.Groups[1].Value + size, RegexOptions.IgnoreCase);
        if (s2 != s) File.WriteAllBytes(lj, Bytes.GetBytes(s2));
    }
    static void WriteLayout(string pkg) {
        List<string> rels = new List<string>();
        foreach (string f in Files(pkg)) {
            string rel = f.Substring(pkg.Length + 1).Replace('\\', '/');
            if (rel != "layout.json" && rel != "manifest.json") rels.Add(rel);
        }
        rels.Sort(StringComparer.Ordinal);
        List<object> content = new List<object>(); long total = 0;
        foreach (string rel in rels) {
            FileInfo fi = new FileInfo(Path.Combine(pkg, rel));
            content.Add(new JObj().Set("path", rel).Set("size", new Num(fi.Length)).Set("date", new Num(fi.LastWriteTimeUtc.ToFileTimeUtc())));
            total += fi.Length;
        }
        Json.Save(new JObj().Set("content", content), Path.Combine(pkg, "layout.json"), true);
        string mf = Path.Combine(pkg, "manifest.json");
        JObj m = (JObj)Json.Load(mf);
        m["total_package_size"] = total.ToString("D20");
        Json.Save(m, mf, true);
    }
    // MSFS keeps a scenery index per package (SceneryIndexes\<package>.dat) with the objects of its BGL files; after
    // a change it still shows the old objects until the index is deleted (as Aerosoft's refresh scripts).
    public static void DeleteSceneryIndex(string package) {
        foreach (string d in new[] { Path.Combine(Env("LOCALAPPDATA"), "Packages\\Microsoft.Limitless_8wekyb3d8bbwe\\LocalCache\\SceneryIndexes"),
                                     Path.Combine(Env("APPDATA"), "Microsoft Flight Simulator 2024\\SceneryIndexes") }) {
            string f = Path.Combine(d, package + ".dat");
            try { if (File.Exists(f)) { File.Delete(f); Say("  scenery index of " + package + " deleted (MSFS rebuilds it)"); } } catch (Exception) { }
        }
    }
    static void Backup(string path, string key) {
        string dst = Path.Combine(BackupDir, key);
        Directory.CreateDirectory(Path.GetDirectoryName(dst));
        File.Copy(path, dst, true);
    }
    static JObj LoadState() {
        JObj st = File.Exists(StateFile) ? (JObj)Json.Load(StateFile) : new JObj();
        if (!st.Has("files")) st["files"] = new JObj();
        return st;
    }

    public static int SingleStands() {
        try {
            HashSet<string> st = new HashSet<string>();
            foreach (object x in ((JObj)Json.Load(Path.Combine(Here, "setup\\jetways.json"))).L("jetways")) {
                JObj j = (JObj)x;
                if (j["single"] is bool && (bool)j["single"]) st.Add(j.S("stand"));
            }
            return st.Count;
        } catch (Exception) { return 0; }
    }
    // the jetways to build: every jetway of the multi-jetway stands; with the option also the single stands
    static List<JObj> Chosen() {
        List<JObj> r = new List<JObj>();
        foreach (object x in ((JObj)Json.Load(Path.Combine(Here, "setup\\jetways.json"))).L("jetways")) {
            JObj j = (JObj)x;
            if (!(j["single"] is bool && (bool)j["single"]) || Singles) r.Add(j);
        }
        return r;
    }
    static void BuildJetways(string vendor, string pkg, List<JObj> jws) {
        string dstRoot = Path.Combine(pkg, "SimObjects\\Misc");   // (holds SYJW_NONE from the package already)
        Directory.CreateDirectory(dstRoot);
        int done = 0;
        JetwayBuilder jb = new JetwayBuilder(vendor, Here);
        foreach (JObj j in jws) {
            try { jb.Build(dstRoot, j); }
            catch (SetupError) { throw; }
            catch (Exception e) { throw new SetupError("Building jetway " + j.S("id") + " failed: " + e.Message); }
            Progress(++done, jws.Count);
        }
        Say("  jetways built: " + done + (Singles ? " (multi-jetway and single stands)" : " (multi-jetway stands)"));
    }
    const string NONE = "syjw_none", NONE16 = "syjw_none_jetway";   // the invisible object (two titles, see build_jetways)
    static int PatchAirports(string community, List<JObj> jws, JObj state) {
        // A jetway the sim spawns from an airport's jetway record ignores our animations (seen at Flightbeam KSFO; YSSY's
        // older 0x56 record is done the same way). So the chosen stands' records spawn an invisible object (syjw_none,
        // in our package) and our jetway stands on that spot as a scenery placement (scenery\\syjw_yssy_jetways.bgl /
        // syjw_yssy_singles.bgl).
        List<double[]> spots = new List<double[]>();
        List<object[]> place = new List<object[]>();
        foreach (JObj j in jws) {
            if (j.Has("record") && j["record"] is string) {
                spots.Add(new[] { j.D("lat"), j.D("lon") });
                // a FlyTampa jetway placed on that spot by another add-on (BeyondATC taxi mod: 142, 144) - hidden too
                if (j.S("model").Length == NONE16.Length) place.Add(new object[] { j.D("lat"), j.D("lon"), j.S("model"), NONE16 });
            }
            if (j.Has("simobject") && j["simobject"] is string)   // FlyTampa's placed second jetways: our titles
                place.Add(new object[] { j.D("lat"), j.D("lon"), j.S("simobject"), j.S("title") });
        }
        int patched = 0;
        foreach (string root in SortedDirs(community)) {
            string d = Path.GetFileName(root);
            if (d.Equals(PKG, StringComparison.OrdinalIgnoreCase)) continue;
            foreach (string p in new List<string>(Files(root, true))) {
                if (!p.EndsWith(".bgl", StringComparison.OrdinalIgnoreCase)) continue;
                List<string> titles;
                try { if (new FileInfo(p).Length > 60000000) continue; titles = Airport.JetwayTitles(p); }
                catch (Exception) { continue; }
                // a YSSY airport file with FlyTampa's (or our) jetways
                if (!Airport.Any(titles, "ft_yssy_jetway") && !Airport.Any(titles, "syjw_")) continue;
                string rel = p.Substring(root.Length + 1), key = Path.Combine(d, rel);
                string orig = Path.Combine(BackupDir, key + ".orig");
                bool setUp = Airport.Any(titles, "syjw_");
                if (setUp && !File.Exists(orig)) { Say("  " + key + ": set up already, but its original is not in the backup - left as it is"); continue; }
                try {
                    int total, changed;
                    // set up from the original every time (the stand list depends on the installer option)
                    byte[] src = File.ReadAllBytes(setUp ? orig : p);
                    int placed = Airport.RetitlePlacements(src, place);   // (in src itself: same length)
                    byte[] n = Airport.Retarget(src, spots, NONE, out total, out changed);
                    if (!setUp) Backup(p, key + ".orig");                // new, or updated by that add-on since
                    File.WriteAllBytes(p, n);
                    UpdateLayout(root, rel);
                    DeleteSceneryIndex(d);
                    state.O("files")[key] = new JObj().Set("path", p).Set("package", root).Set("rel", rel);
                    Say("  " + key + ": " + changed + " of " + total + " jetway records handed over to the new jetways" +
                        (placed > 0 ? ", " + placed + " placed jetways pointed to the new ones" : ""));
                    patched++;
                } catch (Exception e) { Say("  " + key + ": could not be changed (" + e.Message + ") - left as it was"); }
            }
        }
        return patched;
    }
    // GSX: per stand hasjetway, externaljetways and nopassengerstairs = 1 (as at EHAM / EDDF), in every YSSY profile
    // (backups first); and a floor height for each of our jetway titles where the profile has one for the vendor's model.
    // Without a YSSY profile (GSX then makes its own from the airport file) a small one is created with only these
    // stands - it is removed again by Uninstall. Section names as GSX writes them: "gate g 3", "gate g 13s".
    const string CREATED = "YSSY-Jetways.ini";
    // section names as GSX writes them: [gate 61], [gate d 10] (and a stand suffix letter as part of the name, so a
    // stand 61A would never match a section of another stand)
    static Regex GateHead(string st) {
        return new Regex("(?m)^\\[" + Regex.Escape(GateName(st)) + "(_[^\\]\\r\\n]*)?\\][ \\t]*\\r?$");
    }
    static string GateName(string st) {
        Match m = Regex.Match(st, "^([A-Z]?)(\\d+)([A-Z]?)$");
        return "gate " + (m.Groups[1].Value != "" ? m.Groups[1].Value.ToLowerInvariant() + " " : "") + m.Groups[2].Value + m.Groups[3].Value.ToLowerInvariant();
    }
    static void PatchGsx(string g, List<JObj> jws, JObj state) {
        if (!Directory.Exists(g)) { Say("  GSX profile folder not found - skipped"); return; }
        List<string> stands = new List<string>();
        foreach (JObj j in jws) if (!stands.Contains(j.S("stand"))) stands.Add(j.S("stand"));
        string created = Path.Combine(g, CREATED), createdKey = Path.Combine("GSX", CREATED);
        bool ours = state.O("files").Has(createdKey) && state.O("files").O(createdKey).Has("created");
        bool any = false;
        foreach (string p in Directory.GetFiles(g, "*.ini")) {
            string f = Path.GetFileName(p);
            if (!f.StartsWith("yssy", StringComparison.OrdinalIgnoreCase)) continue;
            if (ours && f.Equals(CREATED, StringComparison.OrdinalIgnoreCase)) continue;   // the one we made: written below
            any = true;
            string key = Path.Combine("GSX", f), orig = Path.Combine(BackupDir, key + ".orig");
            bool known = state.O("files").Has(key) && File.Exists(orig);
            if (!known) Backup(p, key + ".orig");
            // from the original every time, so stands left out by the option go back to normal
            string s = Bytes.GetString(File.ReadAllBytes(known ? orig : p)), nl = s.Contains("\r\n") ? "\r\n" : "\n";
            int found = 0, sections = 0;
            List<string> missing = new List<string>();
            foreach (string st in stands) {
                Regex head = GateHead(st);
                bool hit = false;
                int pos = 0;
                while (true) {
                    Match m = head.Match(s, pos);
                    if (!m.Success) break;
                    int i = m.Index, j = s.IndexOf(nl + "[", i + 1, StringComparison.Ordinal);
                    if (j < 0) j = s.Length;
                    string sec = s.Substring(i, j - i);
                    foreach (string k in new[] { "hasjetway", "externaljetways", "nopassengerstairs" }) {
                        if (Regex.IsMatch(sec, "(?m)^" + k + " = ")) sec = Regex.Replace(sec, "(?m)^" + k + " = [^\\r\\n]*", k + " = 1");
                        else sec = sec.TrimEnd('\r', '\n') + nl + k + " = 1" + (j < s.Length ? nl : "");
                    }
                    s = s.Substring(0, i) + sec + s.Substring(j);
                    pos = i + sec.Length;
                    hit = true; sections++;
                }
                if (hit) found++; else missing.Add(st);
            }
            // stands the profile has no section for: add one (GSX takes the rest of that gate from the airport file)
            foreach (string st in missing) {
                s = s.TrimEnd('\r', '\n') + nl + nl + "[" + GateName(st) + "]" + nl + "hasjetway = 1" + nl + "externaljetways = 1" + nl + "nopassengerstairs = 1" + nl;
                sections++;
            }
            // floor heights of our jetways (only where the profile has the vendor model's height)
            int heights = 0;
            Match fh = Regex.Match(s, "(?m)^\\[jetway_rootfloor_heights\\][ \\t]*\\r?$");
            if (fh.Success) {
                int i = fh.Index, j = s.IndexOf(nl + "[", i + 1, StringComparison.Ordinal);
                if (j < 0) j = s.Length;
                string sec = s.Substring(i, j - i);
                foreach (JObj jw in jws) {
                    Match v = Regex.Match(sec, "(?m)^" + Regex.Escape(jw.S("model").ToLowerInvariant()) + " = ([0-9.]+)");
                    if (!v.Success) continue;
                    double h = double.Parse(v.Groups[1].Value, CultureInfo.InvariantCulture) + (jw.Has("raise_m") ? jw.D("raise_m") : 0);
                    string line = jw.S("title") + " = " + h.ToString("0.###", CultureInfo.InvariantCulture);
                    if (Regex.IsMatch(sec, "(?m)^" + Regex.Escape(jw.S("title")) + " = ")) sec = Regex.Replace(sec, "(?m)^" + Regex.Escape(jw.S("title")) + " = [^\\r\\n]*", line);
                    else sec = sec.TrimEnd('\r', '\n') + nl + line + (j < s.Length ? nl : "");
                    heights++;
                }
                s = s.Substring(0, i) + sec + s.Substring(j);
            }
            File.WriteAllBytes(p, Bytes.GetBytes(s));
            state.O("files")[key] = new JObj().Set("path", p);
            Say("  " + f + ": " + found + " of " + stands.Count + " stands set, " + missing.Count + " added, " + heights + " jetway floor heights");
        }
        if (any) {
            if (ours && File.Exists(created)) { File.Delete(created); Say("  " + CREATED + " (made by an earlier install) removed: your own YSSY profile has the stands now"); }
            if (ours) state.O("files").Remove(createdKey);
            return;
        }
        StringBuilder b = new StringBuilder();
        b.Append("; Made by the YSSY Jetways installer for the stands with more than one jetway (removed by Uninstall).\r\n");
        b.Append("; GSX takes everything not listed here from the airport file, as without a profile.\r\n");
        b.Append("[general]\r\ncreator = YSSY Jetways\r\ntag = YSSY Jetways\r\nversion = 2.0\r\n");
        foreach (string st in stands)
            b.Append("\r\n[" + GateName(st) + "]\r\nhasjetway = 1\r\nexternaljetways = 1\r\nnopassengerstairs = 1\r\n");
        File.WriteAllText(created, b.ToString(), new UTF8Encoding(false));
        state.O("files")[createdKey] = new JObj().Set("path", created).Set("created", true);
        Say("  no GSX profile for YSSY found - created " + CREATED + " with the " + stands.Count + " stands");
    }

    // FlyTampa's static jetways (setup\statics.json, from tools/analysis/static_jetways.py): parts of two merged
    // library models (IntlTerm_static_jetways / DomlTerm_static_jetways) in scenery\global\scenery\ft_yssy_modelLib.BGL
    // (535 MB). Hidden in place: in every triangle of their index runs the 2nd and 3rd vertex index are set to the 1st
    // (an empty triangle: the same number of bytes, nothing else in the file moves). Only those bytes (273 KB) are
    // backed up (backup\statics.orig.bin); FlyTampa's file is otherwise left as it is. Both states are checked by
    // their SHA-256: FlyTampa's original bytes, or already hidden by us.
    static string StaticsBackup { get { return Path.Combine(BackupDir, "statics.orig.bin"); } }
    static List<long[]> StaticRuns(JObj sj) {   // (file offset, triangles, index size) of every run
        List<long[]> r = new List<long[]>();
        foreach (object m in sj.L("models"))
            foreach (object lod in ((JObj)m).L("lods"))
                foreach (object x in ((JObj)lod).L("runs")) {
                    List<object> e = (List<object>)x;
                    r.Add(new[] { long.Parse(((Num)e[0]).Raw, CultureInfo.InvariantCulture), ((Num)e[1]).I, ((Num)e[2]).I });
                }
        return r;
    }
    static byte[] ReadRuns(string path, List<long[]> runs) {
        long total = 0;
        foreach (long[] r in runs) total += r[1] * 3 * r[2];
        byte[] d = new byte[total];
        int at = 0;
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read)) {
            foreach (long[] r in runs) {
                int n = (int)(r[1] * 3 * r[2]);
                if (r[0] + n > f.Length) throw new SetupError("FlyTampa's model library is shorter than expected");
                f.Seek(r[0], SeekOrigin.Begin);
                for (int got = 0; got < n; ) { int k = f.Read(d, at + got, n - got); if (k <= 0) throw new SetupError("read error"); got += k; }
                at += n;
            }
        }
        return d;
    }
    static void WriteRuns(string path, List<long[]> runs, byte[] d) {
        int at = 0;
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Write, FileShare.None)) {
            foreach (long[] r in runs) {
                int n = (int)(r[1] * 3 * r[2]);
                f.Seek(r[0], SeekOrigin.Begin);
                f.Write(d, at, n);
                at += n;
            }
        }
    }
    static byte[] Emptied(byte[] orig, List<long[]> runs) {   // every triangle (i0, i1, i2) -> (i0, i0, i0)
        byte[] d = (byte[])orig.Clone();
        int at = 0;
        foreach (long[] r in runs) {
            int isz = (int)r[2];
            for (long t = 0; t < r[1]; t++, at += 3 * isz) {
                Buffer.BlockCopy(d, at, d, at + isz, isz);
                Buffer.BlockCopy(d, at, d, at + 2 * isz, isz);
            }
        }
        return d;
    }
    static void HideStatics(string vendor, JObj state) {
        string sp = Path.Combine(Here, "setup\\statics.json");
        if (!File.Exists(sp)) throw new SetupError("The file setup\\statics.json is missing next to this program. Unzip the whole download first.");
        JObj sj = (JObj)Json.Load(sp);
        string path = Path.Combine(vendor, sj.S("library"));
        if (!File.Exists(path)) { Say("  FlyTampa's model library was not found (" + path + ") - its static jetways are left as they are"); return; }
        List<long[]> runs = StaticRuns(sj);
        byte[] cur = ReadRuns(path, runs);
        string sha = JetwayBuilder.Sha(cur);
        if (sha == sj.S("hidden_sha256")) {
            if (File.Exists(StaticsBackup) && JetwayBuilder.Sha(File.ReadAllBytes(StaticsBackup)) == sj.S("orig_sha256")) {
                state.O("files")["statics"] = new JObj().Set("path", path).Set("statics", true);
                Say("  hidden already (" + sj.L("jetways").Count + " static jetways)");
            } else Say("  hidden already, but the original bytes are not in the backup - left as they are");
            return;
        }
        if (sha != sj.S("orig_sha256") || new FileInfo(path).Length != long.Parse(((Num)sj["library_size"]).Raw, CultureInfo.InvariantCulture)) {
            Say("  WARNING: FlyTampa's model library is not the version this release was made for (FlyTampa Sydney 2.6.0):\n" +
                "  its static jetways are left as they are - they will show next to the new jetways. Look for an update of YSSY Jetways.");
            return;
        }
        Directory.CreateDirectory(BackupDir);
        File.WriteAllBytes(StaticsBackup, cur);
        state.O("files")["statics"] = new JObj().Set("path", path).Set("statics", true);   // before the change: Uninstall knows
        WriteRuns(path, runs, Emptied(cur, runs));
        if (JetwayBuilder.Sha(ReadRuns(path, runs)) != sj.S("hidden_sha256")) throw new SetupError("hiding FlyTampa's static jetways failed (check after writing)");
        DeleteSceneryIndex(Path.GetFileName(vendor));
        Say("  " + sj.L("jetways").Count + " static jetways hidden (" + cur.Length + " bytes of " + Path.GetFileName(path) + " changed, backed up first)");
    }
    static void RestoreStatics(string path) {
        string sp = Path.Combine(Here, "setup\\statics.json");
        if (!File.Exists(sp) || !File.Exists(path) || !File.Exists(StaticsBackup)) { Say("statics: nothing to restore (file or backup missing)"); return; }
        JObj sj = (JObj)Json.Load(sp);
        List<long[]> runs = StaticRuns(sj);
        byte[] orig = File.ReadAllBytes(StaticsBackup);
        if (JetwayBuilder.Sha(orig) != sj.S("orig_sha256")) { Say("statics: the backup does not match - left as they are"); return; }
        string sha = JetwayBuilder.Sha(ReadRuns(path, runs));
        if (sha == sj.S("orig_sha256")) { Say("statics: FlyTampa's static jetways are already back"); return; }
        if (sha != sj.S("hidden_sha256")) { Say("statics: " + Path.GetFileName(path) + " was updated since - left as it is"); return; }
        WriteRuns(path, runs, orig);
        if (JetwayBuilder.Sha(ReadRuns(path, runs)) != sj.S("orig_sha256")) throw new SetupError("restoring FlyTampa's static jetways failed");
        Say("restored FlyTampa's static jetways in " + Path.GetFileName(path));
    }

    public static void Install(string community, string gsx) {
        if (!Directory.Exists(community))
            throw new SetupError("The MSFS 2024 Community folder was not found. Choose it with Browse.\nSee README.md, \"If the installer can't find something\".");
        string src = Path.Combine(Here, "package\\" + PKG);
        if (!Directory.Exists(src)) throw new SetupError("The folder \"package\" is missing next to this program. Unzip the whole download first.");
        string vendor = FindVendor(community);
        if (vendor == null)
            throw new SetupError("FlyTampa Sydney was not found in " + community + ".\n" +
                "Looked for a package with SimObjects\\Landmarks\\ft_yssy_jetway_A and " + AIRPORT_BGL + ".\n" +
                "- Is FlyTampa Sydney installed (or linked by your add-on manager) in THIS Community folder?\n" +
                "- The Marketplace version is not supported (its files are encrypted).\n" +
                "See README.md, \"If the installer can't find something\".");
        Say("Community folder:  " + community);
        Say("FlyTampa Sydney: " + vendor);
        JObj state = LoadState();
        string pkg = Path.Combine(community, PKG);
        List<JObj> jws = Chosen();
        Say("1/5 Installing the package ...");
        if (Directory.Exists(pkg)) Directory.Delete(pkg, true);
        CopyTree(src, pkg);
        Say("  " + SharedEfb.Install(Path.Combine(Here, "package\\" + SharedEfb.PKG), community));
        // the single stands' jetway placements only with that option
        if (!Singles) File.Delete(Path.Combine(pkg, "scenery\\syjw_yssy_singles.bgl"));
        DeleteSceneryIndex(PKG);
        Say("2/5 Building the jetways from your FlyTampa jetway models (" + jws.Count + ") ...");
        BuildJetways(vendor, pkg, jws);
        WriteLayout(pkg);
        state["package"] = pkg;
        Directory.CreateDirectory(StateDir);
        state["singles"] = Singles;
        Say("3/5 Pointing the sim's jetways to the new jetways (" + (Singles ? "multi-jetway and single stands" : "multi-jetway stands") + ") ...");
        try {
            int n = PatchAirports(community, jws, state);
            bool had = state.O("files").Keys.Exists(k => !k.StartsWith("GSX"));
            if (n == 0 && !had) Say("  WARNING: no YSSY airport file with FlyTampa's jetways was found or changed.");
            Say("4/5 Hiding FlyTampa's static jetways at those stands ...");
            HideStatics(vendor, state);
            Say("5/5 GSX profile ...");
            PatchGsx(gsx, jws, state);
        } finally { Json.Save(state, StateFile, true); }   // also after an error, so Uninstall knows what changed
        Say("");
        Say("Done. Start MSFS 2024. In the sim, open the EFB app \"Jetways\" to choose doors.");
        Say("Important: disable Asobo's own Sydney (YSSY) in MSFS's Content Manager - with both airports active the jetways show doubled and out of line.");
        Say("Backups of every changed file: " + BackupDir);
    }

    public static void Uninstall(string community) {
        JObj state = LoadState(), files = state.O("files");
        foreach (string key in files.Keys) {
            JObj info = files.O(key);
            string src = Path.Combine(BackupDir, key + ".orig"), path = info.S("path");
            if (info.Has("statics")) { RestoreStatics(path); continue; }
            if (info.Has("created")) {   // the GSX profile we made: removed
                if (File.Exists(path)) { File.Delete(path); Say("removed " + key + " (made by the installer)"); }
                continue;
            }
            if (!File.Exists(src) || !File.Exists(path)) continue;
            if (info.Has("package") && !Airport.Any(Airport.JetwayTitles(path), "syjw_")) {
                Say(key + " was updated since - left as it is");   // e.g. a FlyTampa update replaced it
                continue;
            }
            File.Copy(src, path, true);
            if (info.Has("package")) { UpdateLayout(info.S("package"), info.S("rel")); DeleteSceneryIndex(Path.GetFileName(info.S("package"))); }
            Say("restored " + key);
        }
        string pkg = state.Has("package") ? state.S("package") : (community == "" ? null : Path.Combine(community, PKG));
        if (pkg != null && Directory.Exists(pkg)) { Directory.Delete(pkg, true); Say("removed " + pkg); }
        // the shared EFB app: only when no other Jetways airport is left in that Community folder
        string comm = pkg != null ? Path.GetDirectoryName(pkg) : community;
        if (!string.IsNullOrEmpty(comm)) { string sh = SharedEfb.Uninstall(comm, PKG); if (sh != null) Say(sh); }
        if (File.Exists(StateFile)) File.Delete(StateFile);
        Say("");
        Say("Done. (Backups are kept in " + BackupDir + ")");
    }
}

// -------------------------------------------------------------- window --
class MainForm : Form {
    TextBox community = new TextBox(), gsx = new TextBox(), log = new TextBox();
    Label asState = new Label();
    CheckBox singles = new CheckBox();
    Button install = new Button(), uninstall = new Button();
    ProgressBar bar = new ProgressBar();

    public MainForm() {
        Text = "YSSY Jetways @VERSION@ - Setup";
        Font = new Font("Segoe UI", 9f);
        AutoScaleMode = AutoScaleMode.Font;
        ClientSize = new Size(700, 560);
        MinimumSize = new Size(560, 400);
        StartPosition = FormStartPosition.CenterScreen;
        TableLayoutPanel t = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(12), ColumnCount = 3, RowCount = 8 };
        t.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        t.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        for (int i = 0; i < 8; i++) t.RowStyles.Add(i == 6 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.AutoSize));
        Label head = new Label { Text = "Working jetways at the multi-jetway stands of FlyTampa Sydney (YSSY) in MSFS 2024. Close MSFS first.", AutoSize = true, Margin = new Padding(3, 3, 3, 10) };
        t.Controls.Add(head, 0, 0); t.SetColumnSpan(head, 3);
        Row(t, 1, "Community folder", community, "Choose the MSFS 2024 Community folder");
        Row(t, 3, "GSX profiles (optional)", gsx, "Choose the GSX profile folder (...\\Virtuali\\GSX\\MSFS)");
        asState.AutoSize = true; asState.Margin = new Padding(3, 0, 3, 8);
        t.Controls.Add(asState, 1, 2); t.SetColumnSpan(asState, 2);
        FlowLayoutPanel opt = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false, Margin = new Padding(0, 10, 0, 0) };
        singles.Text = "Also take over the " + Setup.SingleStands() + " single-jetway stands";
        singles.AutoSize = true;
        singles.Checked = Setup.LastSingles();
        Label why = new Label { AutoSize = true, MaximumSize = new Size(640, 0), Margin = new Padding(20, 2, 3, 0), ForeColor = SystemColors.GrayText,
            Text = "The sim doesn't dock jetways for AI traffic; BeyondATC does. Without BeyondATC, this option gives AI " +
                   "aircraft a jetway at every stand at YSSY (\"Jetways for AI traffic\" in the EFB app, on by default), with " +
                   "the same movement, door choice and canopy fit as at the multi-jetway stands. Your own aircraft docks them " +
                   "with GSX's jetway button or the app.\r\n" +
                   "Note: GSX then boards through these jetways without showing walking passengers, as at the multi-jetway stands.\r\n" +
                   "With BeyondATC you can leave it off. To change your choice later, run Install again." };
        opt.Controls.Add(singles); opt.Controls.Add(why);
        // (no single-stands option in the window any more: always on)
        FlowLayoutPanel buttons = new FlowLayoutPanel { AutoSize = true, Margin = new Padding(0, 8, 0, 8) };
        foreach (Button b in new[] { install, uninstall }) { b.AutoSize = true; b.Padding = new Padding(14, 4, 14, 4); buttons.Controls.Add(b); }
        install.Text = "Install"; uninstall.Text = "Uninstall";
        t.Controls.Add(buttons, 0, 5); t.SetColumnSpan(buttons, 3);
        log.Multiline = true; log.ReadOnly = true; log.ScrollBars = ScrollBars.Vertical; log.Dock = DockStyle.Fill;
        log.BackColor = SystemColors.Window; log.TabStop = false;
        t.Controls.Add(log, 0, 6); t.SetColumnSpan(log, 3);
        bar.Dock = DockStyle.Fill; bar.Height = 14;
        t.Controls.Add(bar, 0, 7); t.SetColumnSpan(bar, 3);
        Controls.Add(t);
        community.TextChanged += delegate { CheckFolders(); };
        community.Text = Setup.FindCommunity();
        gsx.Text = Setup.DefaultGsx();
        CheckFolders();
        install.Click += delegate { Run(true); };
        uninstall.Click += delegate {
            if (MessageBox.Show(this, "Remove YSSY Jetways and put the original files back?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Run(false);
        };
        Setup.Out = s => { Program.LogLine(s); BeginInvoke((Action)(() => log.AppendText(s.Replace("\n", "\r\n") + "\r\n"))); };
        Setup.Progress = (i, n) => BeginInvoke((Action)(() => { bar.Maximum = n; bar.Value = i; }));
    }
    void Row(TableLayoutPanel t, int row, string label, TextBox box, string title) {
        t.Controls.Add(new Label { Text = label, AutoSize = true, Anchor = AnchorStyles.Left }, 0, row);
        box.Dock = DockStyle.Fill;
        t.Controls.Add(box, 1, row);
        Button b = new Button { Text = "Browse...", AutoSize = true };
        b.Click += delegate {
            using (FolderBrowserDialog d = new FolderBrowserDialog { Description = title, SelectedPath = box.Text, ShowNewFolderButton = false })
                if (d.ShowDialog(this) == DialogResult.OK) box.Text = d.SelectedPath;
        };
        t.Controls.Add(b, 2, row);
    }
    void CheckFolders() {
        string c = community.Text.Trim().Trim('"');
        string a = null;
        try { a = Setup.FindVendor(c); } catch (Exception) { }
        if (!Directory.Exists(c)) asState.Text = "Community folder not found - choose it with Browse.";
        else if (a == null) asState.Text = "FlyTampa Sydney was not found in this folder - see README.md.";
        else asState.Text = "FlyTampa Sydney found: " + Path.GetFileName(a);
        asState.ForeColor = a == null ? Color.Firebrick : Color.DarkGreen;
    }
    void Run(bool doInstall) {
        if (Setup.SimRunning()) { MessageBox.Show(this, "MSFS 2024 is running. Close it first, then try again.", Text, MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        string c = community.Text.Trim().Trim('"'), g = gsx.Text.Trim().Trim('"');
        install.Enabled = uninstall.Enabled = false; log.Clear(); bar.Value = 0;
        Setup.Singles = true;   // always on (no option any more)
        Thread th = new Thread(() => {
            Program.Do(doInstall, c, g);
            BeginInvoke((Action)(() => { install.Enabled = uninstall.Enabled = true; CheckFolders(); }));
        });
        th.IsBackground = true;
        th.Start();
    }
}

static class Program {
    public static void LogLine(string s) {
        try {
            Directory.CreateDirectory(Setup.StateDir);
            File.AppendAllText(Path.Combine(Setup.StateDir, "setup.log"), s.Replace("\n", "\r\n") + "\r\n");
        } catch (Exception) { }
    }
    public static bool Do(bool install, string community, string gsx) {
        try {
            LogLine("---- " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + (install ? "install" : "uninstall") + " @VERSION@" +
                    (install ? (Setup.Singles ? " (with the single stands)" : " (multi-jetway stands only)") : ""));
            if (install) Setup.Install(community, gsx); else Setup.Uninstall(community);
            return true;
        } catch (SetupError e) { Setup.Out("\nSTOPPED: " + e.Message); }
        catch (Exception e) { Setup.Out("\nSTOPPED: " + e.Message + "\n(" + e.GetType().Name + ")"); }
        return false;
    }
    static string Arg(string[] a, string name, string def) {
        int i = Array.IndexOf(a, name);
        return i >= 0 && i + 1 < a.Length ? a[i + 1] : def;
    }
    [STAThread]
    static int Main(string[] a) {
        try {
            AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
            AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
        } catch (Exception) { }
        if (a.Length > 0 && (a[0] == "install" || a[0] == "uninstall")) {
            Setup.Out = s => { LogLine(s); Console.WriteLine(s); };
            if (Setup.SimRunning() && Array.IndexOf(a, "--community") < 0) { LogLine("STOPPED: MSFS 2024 is running."); return 2; }
            Setup.Singles = true;   // --singles / --no-singles are still accepted (always on)
            return Do(a[0] == "install", Arg(a, "--community", Setup.FindCommunity()), Arg(a, "--gsx", Setup.DefaultGsx())) ? 0 : 1;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new MainForm());
        return 0;
    }
}
