// EHAM Double Jetways - installer / uninstaller (Windows program, needs nothing installed).
//
// Builds the add-on on this PC from YOUR OWN FlyTampa Amsterdam installation. Nothing from FlyTampa
// is included in the download: the jetway models are made from the FlyTampa jetways you own.
//
// Install:
//   1. copies the package "eham-double-jetways" (module, scenery placements) to Community,
//      + the EFB app "Jetways" shared by all Jetways airports (package "jetways-efb", SharedEfb.cs), unless a newer one is there,
//   2. builds 68 jetways (2 per double stand) from FlyTampa's jetway models into that package,
//   3. points the 34 double stands' sim jetway records to the new jetways - in FlyTampa's airport
//      file and in any other installed EHAM add-on that carries the same jetways (backups first),
//   4. sets the 34 stands in your GSX EHAM profile(s), if present (backups first).
// Run it again after a FlyTampa update. Uninstall puts every backed-up file back.
//
// Without a window:  Setup.exe install|uninstall [--community <folder>] [--gsx <folder>]   (single stands: always)
// Everything it prints also goes to %LOCALAPPDATA%\EHAM-Double-Jetways\setup.log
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

[assembly: AssemblyTitle("EHAM Double Jetways Setup")]
[assembly: AssemblyProduct("EHAM Double Jetways")]
[assembly: AssemblyDescription("Installer for EHAM Double Jetways (for FlyTampa Amsterdam, MSFS 2024)")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]

class SetupError : Exception { public SetupError(string m) : base(m) { } }

// ------------------------------------------------------------------- JSON --
// Small reader/writer that keeps key order and the exact text of every number.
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
}
static class Json {
    public static string Dbl(double v) {
        string s = v.ToString("R", CultureInfo.InvariantCulture);
        if (double.Parse(s, CultureInfo.InvariantCulture) != v) s = v.ToString("G17", CultureInfo.InvariantCulture);
        if (s.IndexOfAny(new[] { '.', 'E', 'e' }) < 0) s += ".0";
        return s;
    }
    public static object Load(string path) {
        string s = File.ReadAllText(path, Encoding.UTF8);
        int i = 0;
        object v = Value(s, ref i);
        return v;
    }
    static void Ws(string s, ref int i) { while (i < s.Length && (char.IsWhiteSpace(s[i]) || s[i] == '﻿')) i++; }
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
// Copies a FlyTampa jetway model, adds animations for the parts the sim normally steers itself
// (turn, tilt, telescope, cab, wheel leg) and drives them - and the canopy - from L:vars.
class JetwayBuilder {
    JObj g; List<byte> bin; Dictionary<string, int> nodes = new Dictionary<string, int>();
    const double T_END = 100 / 30.0;     // value 0..100 maps onto the whole key range (30 fps keys)

    int AddAccessor(List<double[]> values, string kind) {
        while (bin.Count % 4 != 0) bin.Add(0);
        int off = bin.Count, width = values[0].Length;
        double[] mn = (double[])values[0].Clone(), mx = (double[])values[0].Clone();
        foreach (double[] v in values)
            for (int k = 0; k < width; k++) {
                bin.AddRange(BitConverter.GetBytes((float)v[k]));
                if (v[k] < mn[k]) mn[k] = v[k];
                if (v[k] > mx[k]) mx[k] = v[k];
            }
        List<object> views = g.L("bufferViews"), accs = g.L("accessors");
        views.Add(new JObj().Set("buffer", new Num(0)).Set("byteOffset", new Num(off)).Set("byteLength", new Num(bin.Count - off)));
        List<object> lmn = new List<object>(), lmx = new List<object>();
        for (int k = 0; k < width; k++) { lmn.Add(new Num(mn[k])); lmx.Add(new Num(mx[k])); }
        accs.Add(new JObj().Set("bufferView", new Num(views.Count - 1)).Set("componentType", new Num(5126))
                 .Set("count", new Num(values.Count)).Set("type", kind).Set("min", lmn).Set("max", lmx));
        return accs.Count - 1;
    }
    static double[] Quat(double x, double y, double z, double deg) {
        double h = deg * Math.PI / 180.0 / 2, s = Math.Sin(h);
        return new[] { x * s, y * s, z * s, Math.Cos(h) };
    }
    static double[] Mul(double[] a, double[] b) {
        double ax = a[0], ay = a[1], az = a[2], aw = a[3], bx = b[0], by = b[1], bz = b[2], bw = b[3];
        return new[] { aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                       aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz };
    }
    double[] Rest(string node, string what, double[] def) {
        JObj n = (JObj)g.L("nodes")[NodeId(node)];
        if (!n.Has(what)) return def;
        List<object> l = n.L(what);
        double[] r = new double[l.Count];
        for (int i = 0; i < r.Length; i++) r[i] = ((Num)l[i]).D;
        return r;
    }
    int NodeId(string node) {
        int id;
        if (!nodes.TryGetValue(node, out id)) throw new SetupError("the FlyTampa jetway model has no part called " + node);
        return id;
    }
    double[] RestRot(string node) { return Rest(node, "rotation", new double[] { 0, 0, 0, 1 }); }
    double[] RestT(string node) { return Rest(node, "translation", new double[] { 0, 0, 0 }); }
    void AddAnim(string name, string node, string path, int step, Func<int, double[]> f) {
        List<double[]> times = new List<double[]>(), outs = new List<double[]>();
        for (int v = 0; v <= 100; v += step) { times.Add(new[] { v / 100.0 * T_END }); outs.Add(f(v)); }
        int inp = AddAccessor(times, "SCALAR"), o = AddAccessor(outs, path == "rotation" ? "VEC4" : "VEC3");
        JObj target = new JObj().Set("node", new Num(NodeId(node))).Set("path", path)
            .Set("extensions", new JObj().Set("ASOBO_animation_retargeting", new JObj().Set("id", node)));
        g.L("animations").Add(new JObj().Set("name", name)
            .Set("channels", new List<object> { new JObj().Set("sampler", new Num(0)).Set("target", target) })
            .Set("samplers", new List<object> { new JObj().Set("input", new Num(inp)).Set("output", new Num(o)).Set("interpolation", "LINEAR") }));
    }

    static readonly string[][] DRIVEN = {   // animation, L:var suffix, speed (value units per second)
        new[] {"JW2_ROT", "ROT", "1.2"}, new[] {"JW2_TILT", "TILT", "@TILT_SPEED"}, new[] {"JW2_CABLEVEL", "TILT_INV", "@TILT_SPEED"},
        new[] {"JW2_EXT2", "EXT2", "4.0"}, new[] {"JW2_EXT3", "EXT3", "4.0"}, new[] {"JW2_CAB", "CAB", "3.0"},
        new[] {"JW2_LEG", "LEG", "@LEG_SPEED"}, new[] {"JW2_WHEEL_STEER", "WHEEL_STEER", "60.0"}, new[] {"JW2_WHEEL_ROLL", "WHEEL_ROLL", "4.0"} };
    static readonly string[] HOOD_SRC = { "Link_Bend_L", "Link_Bend_R", "Link_Deployment_L", "Link_Deployment_R",
                                          "Link_Horizontal_Top", "Link_Vertical_Top" };

    static string Smooth(string lv, string anim, string target, string speed, string extra) {
        string cur = "O:XMLVAR_" + anim + "_CUR";
        return "\t\t<UseTemplate Name=\"ASOBO_SimObject_Smooth_VarEvolution\">\n" +
            "\t\t\t<ANIM_NAME>" + anim + "</ANIM_NAME>\n" +
            "\t\t\t<VAR_TARGET>" + target + "</VAR_TARGET>\n" +
            "\t\t\t<VAR_CURRENT>" + cur + "</VAR_CURRENT>\n" +
            "\t\t\t<MIN_POSITION>0</MIN_POSITION>\n\t\t\t<MAX_POSITION>100</MAX_POSITION>\n" +
            "\t\t\t<SPEED>" + speed + "</SPEED>\n" +
            "\t\t\t<!-- start in place: once the model has set its values, jump straight to the target -->\n" +
            "\t\t\t<ANIMATION_BASE_CODE>" + extra + " (L:" + lv + "READY, number) 1 == (O:XMLVAR_" + anim + "_INIT) ! and if{ (" +
            target + ") (&gt;" + cur + ") 1 (&gt;O:XMLVAR_" + anim + "_INIT) }</ANIMATION_BASE_CODE>\n" +
            "\t\t</UseTemplate>";
    }
    static void WriteText(string path, string s) { File.WriteAllText(path, s.Replace("\n", "\r\n"), new UTF8Encoding(false)); }

    // FlyTampa's canopy: the white side frame (mesh Door) is skinned to the bend joints differently from the rubber
    // bellows next to it (Capote): around the second joint the frame still follows the first, so a bent canopy shows a
    // kink and a gap of up to 0.1-0.2 m (seen at KLAS with the PMDG 777, 2026-12-09; the same rig here). Each frame
    // vertex on the bend joints gets the joints and weights of the nearest rubber vertex (bind pose). The frame's
    // attributes are interleaved in one vertex view: the whole block is copied (a mesh with its joints / weights in
    // views of their own was not drawn at all), the copy gets the new values, and every attribute points at it.
    static readonly string[] HOOD_CHAIN = { "Door_CTRL2", "Door_CTRL3", "Door_CTRL4", "Door_CTRL5",
                                            "Door_CTRL006", "Door_CTRL007", "Door_CTRL008", "Door_CTRL009" };
    int HoodFrameSkin() {
        int dId, cId;
        if (!nodes.TryGetValue("Door", out dId) || !nodes.TryGetValue("Capote", out cId)) return 0;
        JObj dn = (JObj)g.L("nodes")[dId], cn = (JObj)g.L("nodes")[cId];
        if (!dn.Has("skin") || !cn.Has("skin")) return 0;
        List<object> accs = g.L("accessors"), views = g.L("bufferViews"), ns = g.L("nodes");
        Func<int, List<string>> jointNames = s => {
            List<string> r = new List<string>();
            foreach (object j in ((JObj)g.L("skins")[s]).L("joints")) r.Add(((JObj)ns[((Num)j).I]).S("name"));
            return r;
        };
        List<string> dj = jointNames(dn.I("skin", 0)), cj = jointNames(cn.I("skin", 0));
        byte[] b = bin.ToArray();
        Func<int, int, int> elemOff = (acc, k) => {
            JObj a = (JObj)accs[acc], v = (JObj)views[a.I("bufferView", 0)];
            int st = v.I("byteStride", 0);
            if (st == 0) throw new SetupError("canopy frame: vertex data not interleaved");
            return v.I("byteOffset", 0) + a.I("byteOffset", 0) + k * st;
        };
        JObj cat = (JObj)((JObj)((JObj)g.L("meshes")[cn.I("mesh", 0)]).L("primitives")[0])["attributes"];
        int cPos = cat.I("POSITION", 0), cJ = cat.I("JOINTS_0", 0), cW = cat.I("WEIGHTS_0", 0), cN = ((JObj)accs[cPos]).I("count", 0);
        float[][] cp = new float[cN][];
        for (int k = 0; k < cN; k++) { int o = elemOff(cPos, k); cp[k] = new[] { BitConverter.ToSingle(b, o), BitConverter.ToSingle(b, o + 4), BitConverter.ToSingle(b, o + 8) }; }
        int changed = 0;
        foreach (object po in ((JObj)g.L("meshes")[dn.I("mesh", 0)]).L("primitives")) {
            JObj at = (JObj)((JObj)po)["attributes"];
            if (!at.Has("JOINTS_0")) continue;
            int dPos = at.I("POSITION", 0), dJ = at.I("JOINTS_0", 0), dW = at.I("WEIGHTS_0", 0), dN = ((JObj)accs[dPos]).I("count", 0);
            if (((JObj)accs[dJ]).I("componentType", 0) != 5123 || ((JObj)accs[dW]).I("componentType", 0) != 5123 ||
                ((JObj)accs[cJ]).I("componentType", 0) != 5123 || ((JObj)accs[cW]).I("componentType", 0) != 5123)
                throw new SetupError("canopy frame: unexpected joint / weight format");
            // the frame's vertex block
            int view = -1, lo = int.MaxValue;
            List<string> keys = new List<string>(at.Keys);
            foreach (string key in keys) {
                JObj a = (JObj)accs[at.I(key, 0)];
                if (view >= 0 && a.I("bufferView", 0) != view) throw new SetupError("canopy frame: attributes not in one vertex view");
                view = a.I("bufferView", 0); lo = Math.Min(lo, a.I("byteOffset", 0));
            }
            JObj vw = (JObj)views[view];
            int stride = vw.I("byteStride", 0), bas = vw.I("byteOffset", 0) + lo;
            byte[] block = new byte[stride * dN];
            Array.Copy(b, bas, block, 0, block.Length);
            int jo = ((JObj)accs[dJ]).I("byteOffset", 0) - lo, wo = ((JObj)accs[dW]).I("byteOffset", 0) - lo;
            for (int k = 0; k < dN; k++) {
                int oj = elemOff(dJ, k), ow = elemOff(dW, k);
                bool onChain = false;
                for (int q = 0; q < 4; q++)
                    if (BitConverter.ToUInt16(b, ow + 2 * q) != 0 && Array.IndexOf(HOOD_CHAIN, dj[BitConverter.ToUInt16(b, oj + 2 * q)]) >= 0) onChain = true;
                if (!onChain) continue;
                int op = elemOff(dPos, k);
                float x = BitConverter.ToSingle(b, op), y = BitConverter.ToSingle(b, op + 4), z = BitConverter.ToSingle(b, op + 8);
                int best = 0; double bd = double.MaxValue;
                for (int c = 0; c < cN; c++) {
                    double d = (cp[c][0] - x) * (cp[c][0] - x) + (cp[c][1] - y) * (cp[c][1] - y) + (cp[c][2] - z) * (cp[c][2] - z);
                    if (d < bd) { bd = d; best = c; }
                }
                int cjo = elemOff(cJ, best), cwo = elemOff(cW, best);
                bool diff = false;
                for (int q = 0; q < 4; q++) {
                    ushort w = BitConverter.ToUInt16(b, cwo + 2 * q);
                    ushort jn = 0;
                    if (w != 0) {
                        int ix = dj.IndexOf(cj[BitConverter.ToUInt16(b, cjo + 2 * q)]);
                        if (ix < 0) throw new SetupError("canopy frame: joint not in the frame's skin");
                        jn = (ushort)ix;
                    }
                    if (jn != BitConverter.ToUInt16(b, oj + 2 * q) || w != BitConverter.ToUInt16(b, ow + 2 * q)) diff = true;
                    Array.Copy(BitConverter.GetBytes(jn), 0, block, k * stride + jo + 2 * q, 2);
                    Array.Copy(BitConverter.GetBytes(w), 0, block, k * stride + wo + 2 * q, 2);
                }
                if (diff) changed++;
            }
            while (bin.Count % 4 != 0) bin.Add(0);
            int off = bin.Count;
            bin.AddRange(block);
            JObj nv = new JObj().Set("buffer", new Num(0)).Set("byteOffset", new Num(off)).Set("byteLength", new Num(block.Length))
                .Set("byteStride", new Num(stride)).Set("target", new Num(vw.I("target", 34962)));
            views.Add(nv);
            int vi = views.Count - 1;
            foreach (string key in keys) {
                JObj na = ((JObj)accs[at.I(key, 0)]).Copy();
                na["bufferView"] = new Num(vi);
                na["byteOffset"] = new Num(na.I("byteOffset", 0) - lo);
                accs.Add(na);
                at[key] = new Num(accs.Count - 1);
            }
        }
        return changed;
    }

    public void Build(string ft, string dstRoot, string stand, string lv, string model, JObj rest) {
        string title = "ft_eham_jw2_" + stand.ToLowerInvariant();   // SimObject title, even length
        if (title.Length % 2 != 0) title += "_";
        string srcModel = Path.Combine(ft, "SimObjects\\Landmarks\\FT_eham_jetways\\model." + model);
        string[] gltfs = Directory.GetFiles(srcModel, "*.gltf");
        if (gltfs.Length == 0) throw new SetupError("no jetway model in " + srcModel);
        Array.Sort(gltfs, StringComparer.OrdinalIgnoreCase);
        string bas = Path.GetFileNameWithoutExtension(gltfs[0]);
        string obj = Path.Combine(dstRoot, "FT_EHAM_JW2_" + stand), md = Path.Combine(obj, "model"), tx = Path.Combine(obj, "texture");
        Directory.CreateDirectory(md); Directory.CreateDirectory(tx);
        // use FlyTampa's own jetway textures from its package (nothing copied)
        WriteText(Path.Combine(tx, "texture.cfg"), "[fltsim]\nfallback.1=..\\..\\FT_eham_jetways\\texture\n");

        g = (JObj)Json.Load(Path.Combine(srcModel, bas + ".gltf"));
        bin = new List<byte>(File.ReadAllBytes(Path.Combine(srcModel, bas + ".bin")));
        List<object> ns = g.L("nodes");
        for (int i = 0; i < ns.Count; i++) { string n = ((JObj)ns[i]).S("name"); if (n != null) nodes[n] = i; }

        // turn the tunnel around the rotunda: 50 = rest, 0..100 = -180..+180 deg
        AddAnim("JW2_ROT", "Rotation_Base", "rotation", 5, v => Mul(Quat(0, 1, 0, (v - 50) * 3.6), RestRot("Rotation_Base")));
        // tilt the tunnel: 50 = level, 0..100 = -15..+15 deg; and the cab level again
        AddAnim("JW2_TILT", "bone01", "rotation", 10, v => Mul(Quat(0, 0, 1, (v - 50) / 50.0 * 15.0), RestRot("bone01")));
        AddAnim("JW2_CABLEVEL", "pivot", "rotation", 10, v => Mul(Quat(0, 0, 1, (v - 50) / 50.0 * 15.0), RestRot("pivot")));
        // telescoping sections: 0..100 = 0..12 m
        double[] t2 = RestT("bone02"), t3 = RestT("bone03");
        AddAnim("JW2_EXT2", "bone02", "translation", 100, v => new[] { v / 100.0 * 12.0, t2[1], t2[2] });
        AddAnim("JW2_EXT3", "bone03", "translation", 100, v => new[] { v / 100.0 * 12.0, t3[1], t3[2] });
        // cab heading relative to the tunnel: 50 = straight
        AddAnim("JW2_CAB", "Bone05", "rotation", 5, v => Mul(Quat(0, 1, 0, (v - 50) / 50.0 * 180.0), RestRot("Bone05")));
        // canopy: copies of FlyTampa's own canopy animations, retimed to the same 0..100 convention
        foreach (string src in HOOD_SRC) {
            JObj a = null;
            foreach (object x in g.L("animations")) if (((JObj)x).S("name") == src) { a = (JObj)x; break; }
            if (a == null) throw new SetupError("the FlyTampa jetway model has no animation called " + src);
            double tMax = double.MinValue;
            foreach (object s in a.L("samplers")) {
                JObj acc = (JObj)g.L("accessors")[((JObj)s).I("input", 0)];
                tMax = Math.Max(tMax, ((Num)acc.L("max")[0]).D);
            }
            List<object> samplers = new List<object>();
            foreach (object s in a.L("samplers")) {
                JObj smp = (JObj)s, acc = (JObj)g.L("accessors")[smp.I("input", 0)];
                JObj bv = (JObj)g.L("bufferViews")[acc.I("bufferView", 0)];
                int off = bv.I("byteOffset", 0) + acc.I("byteOffset", 0), count = acc.I("count", 0);
                byte[] raw = bin.GetRange(off, count * 4).ToArray();
                List<double[]> times = new List<double[]>();
                for (int i = 0; i < count; i++) times.Add(new[] { (double)BitConverter.ToSingle(raw, i * 4) / tMax * T_END });
                samplers.Add(new JObj().Set("input", new Num(AddAccessor(times, "SCALAR"))).Set("output", smp["output"])
                             .Set("interpolation", smp.Has("interpolation") ? smp["interpolation"] : "LINEAR"));
            }
            List<object> ch = new List<object>();
            foreach (object c in a.L("channels")) ch.Add(((JObj)c).Copy());
            g.L("animations").Add(new JObj().Set("name", "JW2_" + src.ToUpperInvariant()).Set("channels", ch).Set("samplers", samplers));
        }
        // wheels: steering 0..100 = -90..+90 deg; rolling 0..100 = -5..+5 turns
        AddAnim("JW2_WHEEL_STEER", "wheel_orientation", "rotation", 5, v => Mul(Quat(1, 0, 0, (v - 50) / 50.0 * 90.0), RestRot("wheel_orientation")));
        AddAnim("JW2_WHEEL_ROLL", "wheel_rotation", "rotation", 1, v => Mul(RestRot("wheel_rotation"), Quat(1, 0, 0, -(v - 50) * 36.0)));
        // wheel leg length: 0..100 = 0.6..8 m
        double[] t8 = RestT("bone08");
        AddAnim("JW2_LEG", "bone08", "translation", 100, v => new[] { 0.6 + v / 100.0 * (8.0 - 0.6), t8[1], t8[2] });

        if (HoodFrameSkin() == 0) throw new SetupError("the FlyTampa jetway model's canopy frame was not found");
        JObj buf = (JObj)g.L("buffers")[0];
        buf["byteLength"] = new Num(bin.Count);
        buf["uri"] = bas + ".bin";
        Json.Save(g, Path.Combine(md, bas + ".gltf"), false);
        File.WriteAllBytes(Path.Combine(md, bas + ".bin"), bin.ToArray());

        List<string> decl = new List<string>(), hoodCode = new List<string>(), init = new List<string>(), comps = new List<string>();
        foreach (string[] d in DRIVEN) decl.Add("\t<Animation name=\"" + d[0] + "\" guid=\"" + Guid.NewGuid() + "\" type=\"Standard\"/>");
        foreach (string h in HOOD_SRC) {
            string a = h.ToUpperInvariant();
            decl.Add("\t<Animation name=\"JW2_" + a + "\" guid=\"" + Guid.NewGuid() + "\" type=\"Standard\"/>");
        }
        // run inside the first moving part: set the parked values once and derive the canopy targets
        foreach (string[] d in DRIVEN) if (rest.Has(d[1])) init.Add(((Num)rest[d[1]]).Raw + " (&gt;L:" + lv + d[1] + ", number)");
        init.Add("4 (&gt;L:" + lv + "TILT_SPEED, number) 8 (&gt;L:" + lv + "LEG_SPEED, number)");
        string house = "(L:" + lv + "READY, number) 0 == if{ " + string.Join(" ", init) + " 0 (&gt;L:" + lv + "HOOD, number) 1 (&gt;L:" + lv +
                       "READY, number) }";
        // (no canopy line here any more: it copied L:HOOD onto all six canopy parts every frame and so overwrote the
        // per-side fit the module sends; the module now sets every part itself)
        for (int i = 0; i < DRIVEN.Length; i++)
            // tilt and wheel leg: speed from an L:var the module sets per move, so they end together with the
            // telescopes and the wheels stay on the ground (from KLAS; default 4 / 8 set at the first frame)
            comps.Add(Smooth(lv, DRIVEN[i][0], "L:" + lv + DRIVEN[i][1] + ", number",
                             DRIVEN[i][2].StartsWith("@") ? "(L:" + lv + DRIVEN[i][2].Substring(1) + ", number)" : DRIVEN[i][2], i == 0 ? house : ""));
        foreach (string h in HOOD_SRC) {
            string a = h.ToUpperInvariant(), one = "L:" + lv + "HOOD, number";
            comps.Add(Smooth(lv, "JW2_" + a, one, "25", "").Replace("<VAR_TARGET>" + one + "</VAR_TARGET>",
                      "<VAR_TARGET>L:" + lv + "HOOD_" + a + ", number</VAR_TARGET>"));
        }
        WriteText(Path.Combine(md, bas + ".xml"),
            "<?xml version=\"1.0\" encoding=\"utf-8\" ?>\n<!-- Code-driven copy of FlyTampa " + bas + " for stand " + stand + ". Personal use only. -->\n" +
            "<ModelInfo version=\"1.1\" guid=\"{" + Guid.NewGuid() + "}\">\n\t<LODS>\n\t\t<LOD MinSize=\"100\" ModelFile=\"" + bas + ".gltf\"/>\n\t</LODS>\n" +
            string.Join("\n", decl) + "\n</ModelInfo>\n\n<ModelBehaviors>\n\t<Include Path=\"Asobo\\Misc\\SimObjects.xml\"/>\n\t<Component ID=\"JW2_MOVE\">\n" +
            string.Join("\n", comps) + "\n\t</Component>\n</ModelBehaviors>\n");
        WriteText(Path.Combine(md, "model.CFG"), "[models]\nnormal=" + bas + ".xml\n");
        WriteText(Path.Combine(obj, "sim.cfg"), "[fltsim.0]\ntitle=" + title + "\nmodel=\ntexture=\n\n[General]\ncategory=StaticObject\n" +
            "DistanceToNotAnimate=2000\n\n[Surface]\nIgnoreObjectsCollision=1\n");
    }
}

// ------------------------------------------------------- airport files --
static class Airport {
    static uint U32(byte[] b, int o) { return BitConverter.ToUInt32(b, o); }
    static int U16(byte[] b, int o) { return BitConverter.ToUInt16(b, o); }
    static void Put32(byte[] b, int o, long v) { Buffer.BlockCopy(BitConverter.GetBytes((uint)v), 0, b, o, 4); }
    // embedded SimObject of a jetway record: fixed part, title length, [0x1D: 2 bytes], title, 2 / 3 zero bytes
    static bool Layout(int oid, out int fix, out int gap, out int after) {
        fix = oid == 0x19 ? 48 : 76; gap = oid == 0x19 ? 0 : 2; after = oid == 0x19 ? 2 : 3;
        return oid == 0x19 || oid == 0x1D;
    }

    // titles of the sim jetway records in a BGL (empty if it has none)
    public static List<string> JetwayTitles(string path) {
        byte[] b = File.ReadAllBytes(path);
        List<string> r = new List<string>();
        for (int i = 0; i + 30 < b.Length; i++) {
            if (b[i] != 0xDE || b[i + 1] != 0) continue;
            uint sz = U32(b, i + 2), osz = U32(b, i + 14);
            int fix, gap, after;
            if (!(60 < sz && sz < 300 && 40 < osz && osz < sz) || !Layout(U16(b, i + 18), out fix, out gap, out after)) continue;
            int o = i + 18;
            if (o + fix + 4 > b.Length) continue;
            long len = U32(b, o + fix), start = o + fix + 4 + gap;
            if (start >= b.Length) { r.Add(""); continue; }
            r.Add(Encoding.ASCII.GetString(b, (int)start, (int)Math.Min(len, b.Length - start)));
        }
        return r;
    }
    public static bool Any(List<string> titles, string prefix) {
        foreach (string t in titles) if (t.StartsWith(prefix, StringComparison.Ordinal)) return true;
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

    // Point the chosen stands' jetway records to our own jetway "A". Only the model title in those
    // records changes (plus the sizes / offsets that follow from its length).
    public static byte[] Retarget(byte[] b, HashSet<string> want, out int total, out int changed) {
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
            int p = r[1], s = r[2], pk = U16(b, p + 6), gate = U16(b, p + 8);
            string name = (gate >= 0x0C ? ((char)('A' + gate - 0x0C)).ToString() : gate.ToString()) + pk;
            if (!want.Contains(name)) continue;
            int osz = (int)U32(b, p + 14), obj = p + 18, fix, gap, after;
            if (!Layout(U16(b, obj), out fix, out gap, out after)) throw new SetupError("unexpected object layout");
            int oldLen = (int)U32(b, obj + fix), toff = fix + 4 + gap;
            if (osz != toff + oldLen + after) throw new SetupError("unexpected object layout");
            string title = "ft_eham_jw2_" + name.ToLowerInvariant() + "a";
            if (title.Length % 2 != 0) title += "_";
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
    public const string PKG = "eham-double-jetways";
    public static Action<string> Out = s => { };
    public static Action<int, int> Progress = (i, n) => { };
    // option: also take over the single-jetway stands (their jetways become ours, so AI traffic gets them)
    public static bool Singles = true;   // always (user 2026-12-11: no option any more, as EDDM since 1.2.0)
    public static bool LastSingles() { try { JObj st = LoadState(); return st.Has("singles") && st["singles"] is bool && (bool)st["singles"]; } catch (Exception) { return false; } }
    static readonly Encoding Bytes = Encoding.GetEncoding(28591);   // keeps every byte of a file we only partly edit
    static string Here { get { return Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location); } }
    public static string StateDir { get { return Path.Combine(Env("LOCALAPPDATA"), "EHAM-Double-Jetways"); } }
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

    // every file under root (links inside a package are not followed). A folder that can't be read -
    // no access, or a path longer than Windows allows (some aircraft add-ons have those) - is skipped.
    static readonly string[] NoScenery = { "SimObjects", "html_ui", "ContentInfo", "CGL", "Panels", "Effects", "Sound", "Textures", "Texture" };
    static IEnumerable<string> Files(string root) { return Files(root, false); }
    static IEnumerable<string> Files(string root, bool sceneryOnly) {
        Stack<string> todo = new Stack<string>(); todo.Push(root);
        while (todo.Count > 0) {
            string d = todo.Pop(); string[] fs, ds;
            try { fs = Directory.GetFiles(d); ds = Directory.GetDirectories(d); }
            catch (Exception) { continue; }
            foreach (string f in fs) yield return f;
            foreach (string s in ds) {
                // airport files never sit in aircraft, panel or texture folders: skip those when looking for them
                if (sceneryOnly && Array.Exists(NoScenery, n => n.Equals(Path.GetFileName(s), StringComparison.OrdinalIgnoreCase))) continue;
                bool link;
                try { link = (File.GetAttributes(s) & FileAttributes.ReparsePoint) != 0; }
                catch (Exception) { continue; }
                if (!link) todo.Push(s);
            }
        }
    }
    public static string FindFlyTampa(string community) {
        if (!Directory.Exists(community)) return null;
        foreach (string root in SortedDirs(community)) {
            if (!Directory.Exists(Path.Combine(root, "SimObjects\\Landmarks\\FT_eham_jetways"))) continue;
            foreach (string f in Files(Path.Combine(root, "scenery")))
                if (Path.GetFileName(f).Equals("ft_eham_airport.bgl", StringComparison.OrdinalIgnoreCase)) return root;
        }
        return null;
    }
    public static bool SimRunning() {
        return Process.GetProcessesByName("FlightSimulator2024").Length > 0;
    }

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

    // start pose of a jetway model = where the module parks it, so nothing jumps at load
    static JObj ParkedRest(JObj baseRest, double heading, double park) { return ParkedRest(baseRest, heading, park, 0); }
    static JObj ParkedRest(JObj baseRest, double heading, double park, double legAdd) {
        double a = (heading - 90 - park + 180) % 360;
        if (a < 0) a += 360;
        a -= 180;
        JObj r = baseRest.Copy();
        r["ROT"] = new Num(Math.Round(50 + a / 3.6, 3)); r["EXT2"] = new Num(0); r["EXT3"] = new Num(0);
        if (legAdd != 0) r["LEG"] = new Num(Math.Round(r.D("LEG") + legAdd / 7.4 * 100, 3));   // Type B: wheel pivot higher
        return r;
    }
    static List<string> BuildJetways(string ft, string pkg) {
        List<object> stands = (List<object>)Json.Load(Path.Combine(Here, "setup\\stands.json"));
        JObj rest = ((JObj)Json.Load(Path.Combine(Here, "setup\\jetway_base.json"))).O("rest");
        string models = Path.Combine(ft, "SimObjects\\Landmarks\\FT_eham_jetways");
        string dstRoot = Path.Combine(pkg, "SimObjects\\Landmarks");
        if (Directory.Exists(dstRoot)) Directory.Delete(dstRoot, true);
        Directory.CreateDirectory(dstRoot);
        List<object> singles = Singles ? (List<object>)Json.Load(Path.Combine(Here, "setup\\singles.json")) : new List<object>();
        int all = stands.Count * 2 + singles.Count;
        List<string> names = new List<string>(); int done = 0;
        foreach (object x in stands) {
            JObj st = (JObj)x;
            names.Add(st.S("stand"));
            foreach (JObj j in new[] { st, st.O("full") }) {
                string model = Directory.Exists(Path.Combine(models, "model." + j.S("model"))) ? j.S("model") : "TypeA_granny";
                try { new JetwayBuilder().Build(ft, dstRoot, j.S("stand"), j.S("lvar_prefix"), model, ParkedRest(rest, j.D("heading"), j.D("park_bearing"))); }
                catch (Exception e) { throw new SetupError("Building jetway " + j.S("stand") + " failed: " + e.Message); }
                Progress(++done, all);
            }
        }
        foreach (object x in singles) {   // option: the single stands' own jetway, as "<stand>A"
            JObj j = (JObj)x;
            names.Add(j.S("base"));
            string model = Directory.Exists(Path.Combine(models, "model." + j.S("model"))) ? j.S("model") : "TypeA_granny";
            try { new JetwayBuilder().Build(ft, dstRoot, j.S("stand"), j.S("lvar_prefix"), model, ParkedRest(rest, j.D("heading"), j.D("park_bearing"), j.D("leg_add"))); }
            catch (Exception e) { throw new SetupError("Building jetway " + j.S("stand") + " failed: " + e.Message); }
            Progress(++done, all);
        }
        Say("  jetways built: " + done + (Singles ? " (double stands + " + singles.Count + " single stands)" : " (double stands)"));
        return names;
    }
    static int PatchAirports(string community, List<string> stands, JObj state) {
        HashSet<string> want = new HashSet<string>(stands);
        int patched = 0;
        foreach (string root in SortedDirs(community)) {
            string d = Path.GetFileName(root);
            if (d.Equals(PKG, StringComparison.OrdinalIgnoreCase)) continue;
            foreach (string p in new List<string>(Files(root, true))) {
                if (!p.EndsWith(".bgl", StringComparison.OrdinalIgnoreCase)) continue;
                List<string> titles;
                try { if (new FileInfo(p).Length > 50000000) continue; titles = Airport.JetwayTitles(p); }
                catch (Exception) { continue; }
                if (!Airport.Any(titles, "ft_eham_jetway") && !Airport.Any(titles, "ft_eham_jw2_")) continue;   // not an EHAM airport file with FlyTampa's (or our) jetways
                string rel = p.Substring(root.Length + 1), key = Path.Combine(d, rel);
                string orig = Path.Combine(BackupDir, key + ".orig");
                bool setUp = Airport.Any(titles, "ft_eham_jw2_");
                if (setUp && !File.Exists(orig)) { Say("  " + key + ": set up already, but its original is not in the backup - left as it is"); continue; }
                try {
                    int total, changed;
                    // set up from the original every time (the stand list depends on the installer option)
                    byte[] n = Airport.Retarget(File.ReadAllBytes(setUp ? orig : p), want, out total, out changed);
                    if (!setUp) Backup(p, key + ".orig");                // new, or updated by that add-on since
                    File.WriteAllBytes(p, n);
                    UpdateLayout(root, rel);
                    state.O("files")[key] = new JObj().Set("path", p).Set("package", root).Set("rel", rel);
                    Say("  " + key + ": " + changed + " of " + total + " jetways pointed to the new ones");
                    patched++;
                } catch (Exception e) { Say("  " + key + ": could not be changed (" + e.Message + ") - left as it was"); }
            }
        }
        return patched;
    }
    static void PatchGsx(string g, List<string> stands, JObj state) {
        if (!Directory.Exists(g)) { Say("  GSX profile folder not found - skipped"); return; }
        bool any = false;
        foreach (string p in Directory.GetFiles(g, "*.ini")) {
            string f = Path.GetFileName(p);
            if (!f.StartsWith("eham", StringComparison.OrdinalIgnoreCase) || !f.EndsWith(".ini", StringComparison.OrdinalIgnoreCase)) continue;
            any = true;
            string key = Path.Combine("GSX", f), orig = Path.Combine(BackupDir, key + ".orig");
            bool known = state.O("files").Has(key) && File.Exists(orig);
            if (!known) Backup(p, key + ".orig");
            // from the original every time, so stands left out by the option go back to normal
            string s = Bytes.GetString(File.ReadAllBytes(known ? orig : p)), nl = s.Contains("\r\n") ? "\r\n" : "\n";
            int found = 0;
            foreach (string st in stands) {
                int i = s.IndexOf("[gate " + char.ToLowerInvariant(st[0]) + " " + st.Substring(1) + "]", StringComparison.Ordinal);
                if (i < 0) continue;
                int j = s.IndexOf(nl + "[", i + 1, StringComparison.Ordinal);
                if (j < 0) j = s.Length;
                string sec = s.Substring(i, j - i);
                foreach (string k in new[] { "hasjetway", "externaljetways", "nopassengerstairs" }) {
                    if (Regex.IsMatch(sec, "(?m)^" + k + " = ")) sec = Regex.Replace(sec, "(?m)^" + k + " = [^\\r\\n]*", k + " = 1");
                    else sec = sec.TrimEnd('\r', '\n') + nl + k + " = 1" + (j < s.Length ? nl : "");
                }
                s = s.Substring(0, i) + sec + s.Substring(j);
                found++;
            }
            File.WriteAllBytes(p, Bytes.GetBytes(s));
            state.O("files")[key] = new JObj().Set("path", p);
            Say("  " + f + ": " + found + " of " + stands.Count + " stands set");
        }
        if (!any) Say("  no GSX profile for EHAM found - see README (\"GSX\")");
    }

    public static void Install(string community, string gsx) {
        if (!Directory.Exists(community))
            throw new SetupError("The MSFS 2024 Community folder was not found. Choose it with Browse.\nSee README.md, \"If the installer can't find something\".");
        string src = Path.Combine(Here, "package\\" + PKG);
        if (!Directory.Exists(src)) throw new SetupError("The folder \"package\" is missing next to this program. Unzip the whole download first.");
        string ft = FindFlyTampa(community);
        if (ft == null)
            throw new SetupError("FlyTampa Amsterdam (EHAM) was not found in " + community + ".\n" +
                "Looked for a package with SimObjects\\Landmarks\\FT_eham_jetways and scenery\\...\\ft_eham_airport.bgl.\n" +
                "- Is FlyTampa EHAM installed (or linked/activated by your add-on manager) in THIS Community folder?\n" +
                "- The Marketplace version is not supported (its files are encrypted).\n" +
                "See README.md, \"If the installer can't find something\".");
        Say("Community folder: " + community);
        Say("FlyTampa EHAM:    " + ft);
        JObj state = LoadState();
        string pkg = Path.Combine(community, PKG);
        Say("1/4 Installing the package ...");
        if (Directory.Exists(pkg)) Directory.Delete(pkg, true);
        CopyTree(src, pkg);
        Say("  " + SharedEfb.Install(Path.Combine(Here, "package\\" + SharedEfb.PKG), community));
        Say("2/4 Building the jetways from your FlyTampa jetway models ...");
        List<string> stands = BuildJetways(ft, pkg);
        WriteLayout(pkg);
        state["package"] = pkg;
        Directory.CreateDirectory(StateDir);
        state["singles"] = Singles;
        Say("3/4 Pointing the sim's jetways to the new jetways (" + (Singles ? "double and single stands" : "double stands") + ") ...");
        try {
            int n = PatchAirports(community, stands, state);
            bool had = state.O("files").Keys.Exists(k => !k.StartsWith("GSX"));
            if (n == 0 && !had) Say("  WARNING: no EHAM airport file with FlyTampa's jetways was found or changed.");
            Say("4/4 GSX profile ...");
            PatchGsx(gsx, stands, state);
        } finally { Json.Save(state, StateFile, true); }   // also after an error, so Uninstall knows what changed
        Say("");
        Say("Done. Start MSFS 2024. In the sim, open the EFB app \"Jetways\" to choose doors.");
        Say("Backups of every changed file: " + BackupDir);
    }

    public static void Uninstall(string community) {
        JObj state = LoadState(), files = state.O("files");
        foreach (string key in files.Keys) {
            JObj info = files.O(key);
            string src = Path.Combine(BackupDir, key + ".orig"), path = info.S("path");
            if (!File.Exists(src) || !File.Exists(path)) continue;
            if (info.Has("package") && !Airport.Any(Airport.JetwayTitles(path), "ft_eham_jw2_")) {
                Say(key + " was updated since - left as it is");   // e.g. a FlyTampa update replaced it
                continue;
            }
            File.Copy(src, path, true);
            if (info.Has("package")) UpdateLayout(info.S("package"), info.S("rel"));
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
    Label ftState = new Label();
    CheckBox singles = new CheckBox();
    Button install = new Button(), uninstall = new Button();
    ProgressBar bar = new ProgressBar();

    public MainForm() {
        Text = "EHAM Double Jetways @VERSION@ - Setup";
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
        Label head = new Label { Text = "Working double jetways for FlyTampa Amsterdam (EHAM) in MSFS 2024. Close MSFS first.", AutoSize = true, Margin = new Padding(3, 3, 3, 10) };
        t.Controls.Add(head, 0, 0); t.SetColumnSpan(head, 3);
        Row(t, 1, "Community folder", community, "Choose the MSFS 2024 Community folder");
        Row(t, 3, "GSX profiles (optional)", gsx, "Choose the GSX profile folder (...\\Virtuali\\GSX\\MSFS)");
        ftState.AutoSize = true; ftState.Margin = new Padding(3, 0, 3, 8);
        t.Controls.Add(ftState, 1, 2); t.SetColumnSpan(ftState, 2);
        // option: single-jetway stands
        FlowLayoutPanel opt = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false, Margin = new Padding(0, 10, 0, 0) };
        singles.Text = "Also take over the 46 single-jetway stands (B, C and D piers, E4, G2)";
        singles.AutoSize = true;
        singles.Checked = Setup.LastSingles();
        Label why = new Label { AutoSize = true, MaximumSize = new Size(640, 0), Margin = new Padding(20, 2, 3, 0), ForeColor = SystemColors.GrayText,
            Text = "The sim doesn't dock jetways for AI traffic; BeyondATC does. Without BeyondATC, this option gives AI " +
                   "aircraft a jetway at every stand at EHAM (\"Jetways for AI traffic\" in the EFB app, on by default), with " +
                   "the same movement, door choice and canopy fit as at the double stands. Your own aircraft docks them " +
                   "with GSX's jetway button or the app.\r\n" +
                   "Note: GSX then boards through these jetways without showing walking passengers, as at the double " +
                   "stands. The jetways have no windows, so you wouldn't see them anyway.\r\n" +
                   "With BeyondATC you can leave it off: BeyondATC can't move jetways the add-on drives (the add-on then " +
                   "docks them for AI instead). To change your choice later, run Install again." };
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
            if (MessageBox.Show(this, "Remove EHAM Double Jetways and put the original files back?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Run(false);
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
        string ft = null;
        try { ft = Setup.FindFlyTampa(c); } catch (Exception) { }
        if (!Directory.Exists(c)) ftState.Text = "Community folder not found - choose it with Browse.";
        else if (ft == null) ftState.Text = "FlyTampa Amsterdam (EHAM) was not found in this folder - see README.md.";
        else ftState.Text = "FlyTampa EHAM found: " + Path.GetFileName(ft);
        ftState.ForeColor = ft == null ? Color.Firebrick : Color.DarkGreen;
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
                    (install ? (Setup.Singles ? " (with the single stands)" : " (double stands only)") : ""));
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
        // allow paths over 260 characters where Windows allows them (.NET 4.6.2+, LongPathsEnabled)
        try {
            AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
            AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
        } catch (Exception) { }
        if (a.Length > 0 && (a[0] == "install" || a[0] == "uninstall")) {
            Setup.Out = LogLine;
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
