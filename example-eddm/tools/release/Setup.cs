// EDDM Jetways - installer / uninstaller (Windows program, needs nothing installed).
// Port of the EDDF Jetways installer (eddf-jetways/tools/release/Setup.cs, itself a port of EHAM Double
// Jetways) for sim-wings Munich (EDDM) in MSFS 2024.
//
// Builds the add-on on this PC from YOUR OWN sim-wings Munich installation. Nothing from sim-wings is
// included in the download: the jetway models are made from the sim-wings jetways you own.
//
// Install:
//   1. copies the package "eddm-jetways" (module, scenery placements) to Community,
//      + the EFB app "Jetways" shared by all Jetways airports (package "jetways-efb", SharedEfb.cs), unless a newer one is there,
//   2. builds the jetways (every jetway of the multi-jetway stands; option: also the single stands) from
//      sim-wings' jetway models into that package,
//   3. points those stands' sim jetway records to the new jetways - in sim-wings' airport file and in any
//      other installed EDDM add-on that carries the same jetways (backups first),
//   4. sets those stands in your GSX EDDM profile(s) (backups first); without one, creates a small one.
// Run it again after a sim-wings update. Uninstall puts every backed-up file back.
//
// Without a window:  Setup.exe install|uninstall [--community <folder>] [--gsx <folder>]   (single stands: always)
// Everything it prints also goes to %LOCALAPPDATA%\EDDM-Jetways\setup.log
//
// Compiled with the C# compiler that comes with Windows (.NET Framework 4, C# 5).
using System;
using System.Collections.Generic;
using System.Linq;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("EDDM Jetways Setup")]
[assembly: AssemblyProduct("EDDM Jetways")]
[assembly: AssemblyDescription("Installer for EDDM Jetways (for sim-wings Munich, MSFS 2024)")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]
[assembly: AssemblyInformationalVersion("@VERSION@")]
[assembly: AssemblyCompany("EDDM Jetways")]
[assembly: AssemblyCopyright("EDDM Jetways - freeware add-on for MSFS 2024")]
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
    public static object Load(string path) { string s = File.ReadAllText(path, Encoding.UTF8); int i = 0; return Value(s, ref i); }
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
// Copies a sim-wings jetway model (all LODs), adds animations for the parts the sim normally moves by IK
// (turn, tilt, telescope, cab, wheel leg, wheels) plus retimed copies of the canopy animations, all driven
// by L:<prefix><NAME>. Same result as tools/build_jetways.py (build_model / build_jetway).
class JetwayBuilder {
    JObj g; List<byte> bin; Dictionary<string, int> nodes = new Dictionary<string, int>();
    double[] Lo = { 0, 0 };   // lower end of each telescope animation (model units), for the speeds
    const double T_END = 100 / 30.0;     // L:var value 0..100 maps onto 0..T_END s of key range (frame = value)
    public const double LEG_MIN = -6.0, LEG_MAX = 14.0;   // leg (Bone08 / Bone_Leg_02) translation X (model units); mujw.cpp uses the same
    // bone names per model family (as BONES in tools/build_jetways.py): tilt, telescope 1, telescope 2, cab pivot, leg top, leg
    static readonly string[][] BONES = { new[] { "Bone01", "Bone_bridge_A" }, new[] { "Bone02", "Bone_Bridge_B" }, new[] { "Bone03", "Bone_Bridge_C" },
        new[] { "Pivot", "Rotation_Head" }, new[] { "Bone07", "Bone_Leg_01" }, new[] { "Bone08", "Bone_Leg_02" } };
    const int PIVOT = 3, LEGTOP = 4, LEGBOTTOM = 5;
    static readonly string[][] HOOD = { new[] { "Link_Bend_L", "HOOD_BEND_L" }, new[] { "Link_Bend_R", "HOOD_BEND_R" },
        new[] { "Link_Deployment_L", "HOOD_DEP_L" }, new[] { "Link_Deployment_R", "HOOD_DEP_R" },
        new[] { "Link_Horizontal_Top", "HOOD_TOP_H" }, new[] { "Link_Vertical_Top", "HOOD_TOP_V" } };

    int AddView(byte[] data) {
        while (bin.Count % 4 != 0) bin.Add(0);
        int off = bin.Count;
        bin.AddRange(data);
        g.L("bufferViews").Add(new JObj().Set("buffer", new Num(0)).Set("byteOffset", new Num(off)).Set("byteLength", new Num(data.Length)));
        return g.L("bufferViews").Count - 1;
    }
    int AddAccessor(List<double[]> values, string kind) {
        List<byte> data = new List<byte>();
        foreach (double[] v in values) foreach (double x in v) data.AddRange(BitConverter.GetBytes((float)x));
        JObj acc = new JObj().Set("bufferView", new Num(AddView(data.ToArray()))).Set("componentType", new Num(5126))
            .Set("count", new Num(values.Count)).Set("type", kind);
        if (kind == "SCALAR") {
            double mn = double.MaxValue, mx = double.MinValue;
            foreach (double[] v in values) { mn = Math.Min(mn, (float)v[0]); mx = Math.Max(mx, (float)v[0]); }
            acc.Set("min", new List<object> { new Num(mn) }).Set("max", new List<object> { new Num(mx) });
        }
        g.L("accessors").Add(acc);
        return g.L("accessors").Count - 1;
    }
    static double[] Quat(double x, double y, double z, double deg) {
        double h = deg * Math.PI / 180.0 / 2, s = Math.Sin(h);
        return new[] { x * s, y * s, z * s, Math.Cos(h) };
    }
    static double[] Rot(double[] q, double[] v) {   // q applied to v
        double x = q[0], y = q[1], z = q[2], w = q[3];
        double tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
        return new[] { v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx) };
    }
    static double[] Mul(double[] a, double[] b) {
        double ax = a[0], ay = a[1], az = a[2], aw = a[3], bx = b[0], by = b[1], bz = b[2], bw = b[3];
        return new[] { aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                       aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz };
    }
    JObj Node(string n) { return (JObj)g.L("nodes")[NodeId(n)]; }
    int NodeId(string n) {
        int id;
        if (!nodes.TryGetValue(n, out id)) throw new SetupError("the sim-wings jetway model has no part called " + n);
        return id;
    }
    string Bone(int k) { foreach (string n in BONES[k]) if (nodes.ContainsKey(n)) return n; return null; }
    double[] Vec(string node, string what, double[] def) {
        JObj n = Node(node);
        if (!n.Has(what)) return def;
        List<object> l = n.L(what);
        double[] r = new double[l.Count];
        for (int i = 0; i < r.Length; i++) r[i] = ((Num)l[i]).D;
        return r;
    }
    double[] RestR(string n) { return Vec(n, "rotation", new double[] { 0, 0, 0, 1 }); }
    double[] RestT(string n) { return Vec(n, "translation", new double[] { 0, 0, 0 }); }
    static List<object> NumList(double[] v) { List<object> l = new List<object>(); foreach (double x in v) l.Add(new Num(x)); return l; }
    void AddAnim(string name, string node, string path, int[] steps, Func<int, double[]> f) {
        List<double[]> times = new List<double[]>(), outs = new List<double[]>();
        foreach (int v in steps) { times.Add(new[] { v / 100.0 * T_END }); outs.Add(f(v)); }
        int inp = AddAccessor(times, "SCALAR"), o = AddAccessor(outs, path == "rotation" ? "VEC4" : "VEC3");
        JObj smp = new JObj().Set("input", new Num(inp)).Set("output", new Num(o)).Set("interpolation", "LINEAR");
        JObj ch = new JObj().Set("sampler", new Num(0)).Set("target", new JObj().Set("node", new Num(NodeId(node))).Set("path", path));
        g.L("animations").Add(new JObj().Set("name", name).Set("samplers", new List<object> { smp }).Set("channels", new List<object> { ch }));
    }
    static int[] Range(int step) { List<int> r = new List<int>(); for (int v = 0; v <= 100; v += step) r.Add(v); return r.ToArray(); }
    // a new node between child and its parent, at child's translation (rest pose unchanged)
    void InsertParent(string child, string newName) {
        int ci = NodeId(child), par = -1;
        List<object> ns = g.L("nodes");
        for (int i = 0; i < ns.Count && par < 0; i++) {
            JObj n = (JObj)ns[i];
            if (n.Has("children")) foreach (object c in n.L("children")) if (((Num)c).I == ci) { par = i; break; }
        }
        if (par < 0) throw new SetupError("unexpected jetway model (" + child + " has no parent)");
        // no transform of its own: the child keeps its translation (Aerosoft's 002 / Terminal 3 skinned parts are
        // anchored to Pivot - moving Pivot's offset left the canopy floating, seen at A50 / A52)
        JObj nn = new JObj().Set("name", newName).Set("children", new List<object> { new Num(ci) })
            .Set("extensions", new JObj().Set("ASOBO_unique_id", new JObj().Set("id", newName)));
        ns.Add(nn);
        int ni = ns.Count - 1;
        List<object> kids = ((JObj)ns[par]).L("children");
        for (int i = 0; i < kids.Count; i++) if (((Num)kids[i]).I == ci) kids[i] = new Num(ni);
        nodes[newName] = ni;
    }

    // Telescope limits (X min / max of the sections' IK constraints, in file order) and canopy / wheel values.
    public static void ModelInfo(string jwDir, string src, out List<string[]> lods, out double[] ext, out string xmlName) {
        xmlName = null;
        foreach (string f in Directory.GetFiles(src, "*.xml")) { xmlName = f; break; }
        if (xmlName == null) throw new SetupError("no model XML in " + src);
        string xml = File.ReadAllText(xmlName);
        lods = new List<string[]>();
        foreach (Match m in Regex.Matches(xml, "<LOD\\s[^>]*?MinSize=\"([^\"]+)\"[^>]*?ModelFile=\"([^\"]+)\"", RegexOptions.IgnoreCase))
            lods.Add(new[] { m.Groups[1].Value, m.Groups[2].Value });
        // sim-wings keeps the IK constraints in the model's own XML (Aerosoft had a separate animations file)
        List<double> maxes = new List<double>();
        foreach (string blk in xml.Split(new[] { "<IKConstraint>" }, StringSplitOptions.None)) {
            Match node = Regex.Match(blk, "<Node>([^<]+)</Node>");
            Match x = Regex.Match(blk, "<X\\s+min=\"([^\"]+)\"\\s+max=\"([^\"]+)\"");
            if (!node.Success || !x.Success) continue;
            string nn = node.Groups[1].Value;
            if (Array.IndexOf(BONES[1], nn) < 0 && Array.IndexOf(BONES[2], nn) < 0) continue;   // telescope sections only
            maxes.Add(double.Parse(x.Groups[2].Value, CultureInfo.InvariantCulture));
        }
        if (maxes.Count == 0) throw new SetupError("no telescope limits in " + xmlName);
        ext = new[] { maxes[0], maxes.Count > 1 ? maxes[1] : 0.0 };
    }

    // Adds our animations to one LOD (as build_model in tools/build_jetways.py).
    void BuildModel(double[] extMax, double raise, double shorten) {
        double[] raisedT = null;
        nodes.Clear();
        List<object> ns = g.L("nodes");
        for (int i = 0; i < ns.Count; i++) { string n = ((JObj)ns[i]).S("name"); if (n != null) nodes[n] = i; }
        if (raise != 0) {   // upper-deck jetway (A113): sim-wings' static is this model raised. Lift Rotation_Base, not RIG
            // (EDDF: a change of a skin's first bone is not carried over), as an animation track on JW2_ROT (added below):
            // MSFS does not apply changed rest positions of skinned bones
            double[] t = Node("Rotation_Base").Has("translation") ? Vec("Rotation_Base", "translation", null) : new double[] { 0, 0, 0 };
            double rs = Node("RIG").Has("scale") ? ((Num)Node("RIG").L("scale")[1]).D : 1.0;
            raisedT = new[] { t[0], t[1] + raise / rs, t[2] };
        }
        string pv = Bone(PIVOT), lt = Bone(LEGTOP), lb0 = Bone(LEGBOTTOM);
        if (pv == null || lt == null || lb0 == null) throw new SetupError("unexpected sim-wings jetway model (cab or wheel leg not found)");
        InsertParent(pv, "JW2_CabLevel");
        double[] rb = RestR("Rotation_Base");
        AddAnim("JW2_ROT", "Rotation_Base", "rotation", Range(5), v => Mul(Quat(0, 1, 0, (v - 50) / 50.0 * 180.0), rb));
        if (raisedT != null) {   // upper-deck jetway: the raise as a constant translation track of Rotation_Base
            JObj an = (JObj)g.L("animations")[g.L("animations").Count - 1];
            JObj s0 = (JObj)an.L("samplers")[0];
            List<double[]> tr = new List<double[]>();
            foreach (int v in Range(5)) tr.Add(raisedT);
            an.L("samplers").Add(new JObj().Set("input", s0["input"]).Set("output", new Num(AddAccessor(tr, "VEC3"))).Set("interpolation", "LINEAR"));
            an.L("channels").Add(new JObj().Set("sampler", new Num(1)).Set("target", new JObj().Set("node", new Num(NodeId("Rotation_Base"))).Set("path", "translation")));
        }
        string b1 = Bone(0);
        double[] r1 = RestR(b1);
        AddAnim("JW2_TILT", b1, "rotation", Range(10), v => Mul(Quat(0, 0, 1, (v - 50) / 50.0 * 15.0), r1));
        // keep the cab level: JW2_CabLevel turns around the cab pivot (Pivot's position P): rotation R and shift P - R P
        AddAnim("JW2_CABLEVEL", "JW2_CabLevel", "rotation", Range(10), v => Quat(0, 0, 1, (v - 50) / 50.0 * 15.0));
        {
            double[] P = RestT(pv);
            List<double[]> tr = new List<double[]>();
            foreach (int v in Range(10)) {
                double[] q = Quat(0, 0, 1, (v - 50) / 50.0 * 15.0), r = Rot(q, P);
                tr.Add(new[] { P[0] - r[0], P[1] - r[1], P[2] - r[2] });
            }
            JObj an = (JObj)g.L("animations")[g.L("animations").Count - 1];
            JObj s0 = (JObj)an.L("samplers")[0];
            an.L("samplers").Add(new JObj().Set("input", s0["input"]).Set("output", new Num(AddAccessor(tr, "VEC3"))).Set("interpolation", "LINEAR"));
            an.L("channels").Add(new JObj().Set("sampler", new Num(1)).Set("target", new JObj().Set("node", new Num(NodeId("JW2_CabLevel"))).Set("path", "translation")));
        }
        double[] rl = RestR(lt);
        AddAnim("JW2_LEGLEVEL", lt, "rotation", Range(10), v => Mul(Quat(0, 0, 1, (v - 50) / 50.0 * 15.0), rl));
        double scale = 1;   // of the tunnel's frame (sim-wings: 1; Aerosoft's RIG root was 0.85)
        for (string n = Bone(0); n != null; ) {
            JObj nd = Node(n);
            if (nd.Has("scale")) scale *= ((Num)nd.L("scale")[0]).D;
            string parent = null;
            foreach (KeyValuePair<string, int> kv in nodes) {
                JObj pn = (JObj)g.L("nodes")[kv.Value];
                if (pn.Has("children")) foreach (object c in pn.L("children")) if (((Num)c).I == nodes[n]) parent = kv.Key;
            }
            n = parent;
        }
        for (int k = 1; k <= 2; k++) {
            string b = Bone(k);
            double max = extMax[k - 1];
            if (b == null || max <= 0) continue;   // one-section jetway (Terminal 3): nothing to telescope here
            double[] t = RestT(b);
            // a shortened jetway (Aerosoft's 002_short): the animation starts below the rest by its share
            double lo = shorten != 0 ? t[0] - shorten / scale * max / (extMax[0] + extMax[1]) : 0;
            AddAnim(k == 1 ? "JW2_EXT2" : "JW2_EXT3", b, "translation", new[] { 0, 100 }, v => new[] { lo + v / 100.0 * (max - lo), t[1], t[2] });
            Lo[k - 1] = lo;
        }
        double[] rp = RestR(pv);
        AddAnim("JW2_CAB", pv, "rotation", Range(5), v => Mul(Quat(0, 1, 0, (v - 50) / 50.0 * 180.0), rp));
        double[] lb = RestT(lb0);
        AddAnim("JW2_LEG", lb0, "translation", new[] { 0, 100 }, v => new[] { LEG_MIN + v / 100.0 * (LEG_MAX - LEG_MIN), lb[1], lb[2] });
        double[] ro = RestR("Wheel_Ctrl_Orient"), rr = RestR("Wheel_Ctrl_Rotate");
        AddAnim("JW2_WHEEL_STEER", "Wheel_Ctrl_Orient", "rotation", Range(5), v => Mul(Quat(1, 0, 0, (v - 50) / 50.0 * 90.0), ro));
        AddAnim("JW2_WHEEL_ROLL", "Wheel_Ctrl_Rotate", "rotation", Range(1), v => Mul(rr, Quat(0, 0, 1, (v - 50) * 36.0)));
        foreach (string[] h in HOOD) {   // the model's canopy animations, retimed to 0..100 (fraction of the motion)
            JObj a = null;
            foreach (object x in g.L("animations")) if (((JObj)x).S("name") == h[0]) { a = (JObj)x; break; }
            if (a == null) continue;     // (a LOD without that canopy part)
            double tMax = double.MinValue;
            foreach (object s in a.L("samplers")) tMax = Math.Max(tMax, ((Num)((JObj)g.L("accessors")[((JObj)s).I("input", 0)]).L("max")[0]).D);
            List<object> samplers = new List<object>();
            HashSet<int> rot = new HashSet<int>();
            foreach (object c in a.L("channels")) if (((JObj)((JObj)c).O("target")).S("path") == "rotation") rot.Add(((JObj)c).I("sampler", 0));
            int si = 0;
            foreach (object s in a.L("samplers")) {
                JObj smp = (JObj)s, acc = (JObj)g.L("accessors")[smp.I("input", 0)];
                JObj bv = (JObj)g.L("bufferViews")[acc.I("bufferView", 0)];
                int off = bv.I("byteOffset", 0) + acc.I("byteOffset", 0), count = acc.I("count", 0);
                byte[] raw = bin.GetRange(off, count * 4).ToArray();
                List<double[]> times = new List<double[]>();
                for (int i = 0; i < count; i++) times.Add(new[] { (double)BitConverter.ToSingle(raw, i * 4) / tMax * T_END });
                object output = smp["output"];
                if (rot.Contains(si)) {
                    // rotation keys made continuous: Aerosoft's 002 bellows bones flip a quaternion's sign between two
                    // keys (same rotation); interpolated in between it collapses and the bellows floats away (seen at A50)
                    JObj oa = (JObj)g.L("accessors")[((Num)output).I];
                    JObj obv = (JObj)g.L("bufferViews")[oa.I("bufferView", 0)];
                    int oo = obv.I("byteOffset", 0) + oa.I("byteOffset", 0), st = obv.I("byteStride", 16), n = oa.I("count", 0);
                    List<double[]> q = new List<double[]>();
                    for (int k = 0; k < n; k++) {
                        double[] v = new double[4];
                        for (int c = 0; c < 4; c++) v[c] = BitConverter.ToSingle(bin.GetRange(oo + k * st + c * 4, 4).ToArray(), 0);
                        q.Add(v);
                    }
                    bool flipped = false;
                    for (int k = 1; k < q.Count; k++) {
                        double dot = 0;
                        for (int c = 0; c < 4; c++) dot += q[k - 1][c] * q[k][c];
                        if (dot < 0) { for (int c = 0; c < 4; c++) q[k][c] = -q[k][c]; flipped = true; }
                    }
                    if (flipped) output = new Num(AddAccessor(q, "VEC4"));
                }
                samplers.Add(new JObj().Set("input", new Num(AddAccessor(times, "SCALAR"))).Set("output", output)
                             .Set("interpolation", smp.Has("interpolation") ? smp["interpolation"] : "LINEAR"));
                si++;
            }
            List<object> ch = new List<object>();
            foreach (object c in a.L("channels")) ch.Add(((JObj)c).Copy());
            g.L("animations").Add(new JObj().Set("name", "JW2_" + h[0].ToUpperInvariant()).Set("channels", ch).Set("samplers", samplers));
        }
        // sim-wings' warning lights are switched by the sim's jetway wheel speed, which these objects never have: hidden
        foreach (string n in new[] { "FlashLight", "FloodLight" })
            if (nodes.ContainsKey(n)) Node(n)["scale"] = NumList(new double[] { 0, 0, 0 });
        // raised jetway: the rotunda's column (root mesh STATIC, not skinned) stretched up to the raised rotunda
        if (raise != 0 && nodes.ContainsKey("STATIC")) {
            const double top = 5.166 - 0.25;   // the column's top in the model
            Node("STATIC")["scale"] = NumList(new double[] { 1, (top + raise) / top, 1 });
        }
    }

    static string Smooth(string lv, string anim, string var, string speed) {
        return "\t\t<UseTemplate Name=\"ASOBO_SimObject_Smooth_VarEvolution\">\n" +
            "\t\t\t<ANIM_NAME>" + anim + "</ANIM_NAME>\n" +
            "\t\t\t<VAR_TARGET>L:" + lv + var + ", number</VAR_TARGET>\n" +
            "\t\t\t<VAR_CURRENT>O:XMLVAR_" + anim + "_CUR</VAR_CURRENT>\n" +
            "\t\t\t<MIN_POSITION>0</MIN_POSITION>\n\t\t\t<MAX_POSITION>100</MAX_POSITION>\n" +
            "\t\t\t<SPEED>" + speed + "</SPEED>\n" +
            // while L:<lv>SNAP is 1 the part jumps straight to its target (start-up / flight load: no visible move)
            "\t\t\t<ANIMATION_BASE_CODE>(L:" + lv + "SNAP, number) 1 == if{ (L:" + lv + var + ", number) (&gt;O:XMLVAR_" + anim + "_CUR) }</ANIMATION_BASE_CODE>\n" +
            "\t\t</UseTemplate>";
    }
    public static void WriteText(string path, string s) { File.WriteAllText(path, s.Replace("\n", "\r\n"), new UTF8Encoding(false)); }
    static string F(double v) { return v.ToString("0.###", CultureInfo.InvariantCulture); }

    // One jetway SimObject (j: an entry of setup\jetways.json).
    public void Build(string vendor, string dstRoot, JObj j) {
        string id = j.S("id"), lv = j.S("lvar_prefix"), title = j.S("title"), model = j.S("model");
        double raise = j.Has("raise_m") ? j.D("raise_m") : 0, shorten = j.Has("shorten_m") ? j.D("shorten_m") : 0;
        string jwDir = Path.Combine(vendor, "SimObjects\\Landmarks\\" + j.S("model_dir")), src = Path.Combine(jwDir, "model." + model);
        if (!Directory.Exists(src)) throw new SetupError("sim-wings' jetway model " + model + " was not found (" + src + ")");
        List<string[]> lods; double[] ext; string xmlName;
        ModelInfo(jwDir, src, out lods, out ext, out xmlName);
        string obj = Path.Combine(dstRoot, "MUJW_" + id), md = Path.Combine(obj, "model"), tx = Path.Combine(obj, "texture");
        Directory.CreateDirectory(md); Directory.CreateDirectory(tx);
        // sim-wings' own textures from its package (nothing copied)
        WriteText(Path.Combine(tx, "texture.cfg"), "[fltsim]\nfallback.1=..\\..\\..\\Landmarks\\" + j.S("model_dir") + "\\texture\n");
        foreach (string[] lod in lods) {
            string gltf = Path.Combine(src, lod[1]);
            g = (JObj)Json.Load(gltf);
            bin = new List<byte>(File.ReadAllBytes(Path.ChangeExtension(gltf, ".bin")));
            BuildModel(ext, raise, shorten);
            JObj buf = (JObj)g.L("buffers")[0];
            buf["byteLength"] = new Num(bin.Count);
            buf["uri"] = Path.GetFileNameWithoutExtension(lod[1]) + ".bin";
            Json.Save(g, Path.Combine(md, lod[1]), false);
            File.WriteAllBytes(Path.Combine(md, Path.GetFileNameWithoutExtension(lod[1]) + ".bin"), bin.ToArray());
        }
        // (animation, L:var, speed in value units per second); the module mirrors these speeds
        List<string[]> driven = new List<string[]> {
            new[] { "JW2_ROT", "ROT", "1.2" }, new[] { "JW2_TILT", "TILT", "2.0" }, new[] { "JW2_CABLEVEL", "TILT_INV", "2.0" },
            new[] { "JW2_LEGLEVEL", "TILT_INV", "2.0" }, new[] { "JW2_EXT2", "EXT2", F(Math.Round(50 / (ext[0] - Lo[0]), 3)) },
            new[] { "JW2_EXT3", "EXT3", ext[1] > 0 ? F(Math.Round(50 / (ext[1] - Lo[1]), 3)) : "1.0" }, new[] { "JW2_CAB", "CAB", "3.0" },
            new[] { "JW2_LEG", "LEG", "5.0" }, new[] { "JW2_WHEEL_STEER", "WHEEL_STEER", "60.0" }, new[] { "JW2_WHEEL_ROLL", "WHEEL_ROLL", "4.0" } };
        foreach (string[] h in HOOD) driven.Add(new[] { "JW2_" + h[0].ToUpperInvariant(), h[1], "25.0" });
        List<string> decl = new List<string>(), comps = new List<string>(), lodXml = new List<string>();
        foreach (string[] d in driven) {
            decl.Add("\t<Animation name=\"" + d[0] + "\" guid=\"" + Guid.NewGuid() + "\" type=\"Standard\"/>");
            comps.Add(Smooth(lv, d[0], d[1], d[2]));
        }
        foreach (string[] l in lods) lodXml.Add("\t\t<LOD MinSize=\"" + l[0] + "\" ModelFile=\"" + l[1] + "\"/>");
        WriteText(Path.Combine(md, "model.xml"),
            "<?xml version=\"1.0\" encoding=\"utf-8\" ?>\n<!-- Code-driven copy of sim-wings " + model + " (" + id + "), built from the user's own install. Personal use only.\n" +
            "     Moved by the EDDM Jetways module through L:" + lv + "* -->\n" +
            "<ModelInfo version=\"1.1\" guid=\"{" + Guid.NewGuid() + "}\">\n\t<LODS>\n" + string.Join("\n", lodXml) + "\n\t</LODS>\n" +
            string.Join("\n", decl) + "\n</ModelInfo>\n\n<ModelBehaviors>\n\t<Include Path=\"Asobo\\Misc\\SimObjects.xml\"/>\n\t<Component ID=\"JW2_MOVE\">\n" +
            string.Join("\n", comps) + "\n\t</Component>\n</ModelBehaviors>\n");
        WriteText(Path.Combine(md, "model.CFG"), "[models]\nnormal=model.xml\n");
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
    // stand name of a jetway record: gate letter (none for GATE) + number + sub-spot suffix (none at EDDM)
    public static string Name(byte[] b, int p) {
        int pk = U16(b, p + 6), gate = U16(b, p + 8); long suf = U32(b, p + 10);
        string n = (gate >= 0x0C ? ((char)('A' + gate - 0x0C)).ToString() : gate == 10 ? "" : gate.ToString()) + pk;
        if (suf >= 12 && suf < 12 + 26) n += (char)('A' + suf - 12);
        return n;
    }

    // positions and headings (lat, lon, heading) of the sim jetway records in a BGL
    public static List<double[]> JetwayRecords(byte[] b) {
        List<double[]> r = new List<double[]>();
        for (int i = 0; i + 30 < b.Length; i++) {
            if (b[i] != 0xDE || b[i + 1] != 0) continue;
            uint sz = U32(b, i + 2), osz = U32(b, i + 14);
            int fix, gap, after;
            if (!(60 < sz && sz < 300 && 40 < osz && osz < sz) || !Layout(U16(b, i + 18), out fix, out gap, out after)) continue;
            int o = i + 18;
            if (o + 24 > b.Length) continue;
            r.Add(new[] { 90 - U32(b, o + 8) * 180.0 / (2.0 * 0x10000000), U32(b, o + 4) * 360.0 / (3.0 * 0x10000000) - 180,
                          U16(b, o + 22) * 360.0 / 65536 });
        }
        return r;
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

    // Terminal 3: Aerosoft places a second jetway at 19 stands as a SimObject (its animated P3 model, but no jetway
    // record points at it). Give each such placement our copy's title; ours has exactly the same length, so only
    // the title bytes change. want: (lat, lon, Aerosoft title, our title). Returns how many were changed.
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
                    if (id == 0x19) {
                        int len = (int)U32(b, p + 48);
                        string title = Encoding.ASCII.GetString(b, p + 52, Math.Min(len, b.Length - p - 52)).TrimEnd('\0');
                        double lon = U32(b, p + 4) * 360.0 / (3.0 * 0x10000000) - 180, lat = 90 - U32(b, p + 8) * 180.0 / (2.0 * 0x10000000);
                        foreach (object[] w in want) {
                            if ((string)w[2] != title) continue;
                            double dn = (lat - (double)w[0]) * 111320, de = (lon - (double)w[1]) * 111320 * Math.Cos(lat * Math.PI / 180);
                            if (Math.Sqrt(dn * dn + de * de) > 0.5) continue;
                            string mine = (string)w[3];
                            if (mine.Length != len) throw new SetupError("unexpected title length at a Terminal 3 jetway");
                            Encoding.ASCII.GetBytes(mine, 0, mine.Length, b, p + 52);
                            n++;
                        }
                    }
                    p += rs;
                }
            }
        }
        return n;
    }

    // Point the chosen jetway records (by stand + sub-spot, e.g. "D4A") to our jetways (titles). Only the
    // model title in those records changes (plus the sizes / offsets that follow from its length).
    public static byte[] Retarget(byte[] b, Dictionary<string, string> want, out int total, out int changed) {
        return Retarget(b, (bb, p) => { string t; return want.TryGetValue(Name(bb, p), out t) ? t : null; }, out total, out changed);
    }
    // lat / lon of a jetway record's object
    public static double[] RecPos(byte[] b, int p) {
        int obj = p + 18;
        return new[] { 90 - U32(b, obj + 8) * 180.0 / (2.0 * 0x10000000), U32(b, obj + 4) * 360.0 / (3.0 * 0x10000000) - 180 };
    }
    public static double Dist(double lat1, double lon1, double lat2, double lon2) {
        double dn = (lat1 - lat2) * 111320, de = (lon1 - lon2) * 111320 * Math.Cos(lat1 * Math.PI / 180);
        return Math.Sqrt(dn * dn + de * de);
    }
    // the airport record's sub-records (id, pos, size)
    static List<int[]> AirportRecs(byte[] b, out int A) {
        int nsec = (int)U32(b, 0x14); A = -1;
        for (int s = 0; s < nsec; s++) {
            int h = 0x38 + s * 20, t = (int)U32(b, h), nsub = (int)U32(b, h + 8), off = (int)U32(b, h + 12);
            if (t == 3 && nsub == 1) A = (int)U32(b, off + 8);
        }
        if (A < 0) throw new SetupError("expected one airport subsection");
        int rid = U16(b, A), end = A + (int)U32(b, A + 2);
        if (rid != 0x56 && rid != 0x113) throw new SetupError("not an airport record");
        for (int h = 0x20; h < 0x100; h += 2) { List<int[]> r = Walk(b, A + h, end); if (r != null) return r; }
        throw new SetupError("unknown airport record layout");
    }
    // the airport's gate parking spots: (stand name as ours - letter + number, e.g. "X113" / "108" -, lat, lon)
    public static List<object[]> Gates(byte[] b) {
        List<object[]> r = new List<object[]>();
        int A;
        foreach (int[] x in AirportRecs(b, out A)) {
            if (x[0] != 0xE7) continue;
            int n = U16(b, x[1] + 6), q = x[1] + 8;
            for (int i = 0; i < n && q + 56 <= x[1] + x[2]; i++) {
                long f = U32(b, q);
                int code = (int)(f & 0x3f), num = (int)((f >> 12) & 0xfff);
                double lon = U32(b, q + 28) * 360.0 / (3.0 * 0x10000000) - 180, lat = 90 - U32(b, q + 32) * 180.0 / (2.0 * 0x10000000);
                if (code == 10) r.Add(new object[] { num.ToString(), lat, lon });
                else if (code >= 0x0C && code < 0x0C + 26) r.Add(new object[] { ((char)('A' + code - 0x0C)).ToString() + num, lat, lon });
                q += 56 + 4 * (int)(f >> 24);
            }
        }
        return r;
    }
    // A BGL with only SimObject placements (0x19, as the SDK writes them): header and QMID cell from tpl (our own
    // scenery file). objs: (title, lat, lon, heading)
    // sim-wings' static jetway models (tools/make_stands.py STATIC_MODELS): the only library objects of an airport patch
    // we hide on our spots (zparking places sim-wings' A380 static again at A113; its other objects there stay)
    static readonly string[] STATIC_JETWAYS = { "99771a13-d654-467e-a74d-cd12cbb3a065", "b8218ce8-09fd-43d8-8795-e2952d97d4ec",
        "33acc857-936e-4f38-a4f2-4c0fc7244eee", "cc5940a1-28cc-4617-bf2e-a7058c1a3969", "488e74ad-2914-41e2-b880-43129006ff97",
        "a6080660-e6ef-477b-a893-4bb9e5a986f6",
        "aa51e407-2d23-4048-7a34-94b42f912740" };   // last: the parking mod's A380 static at A113
    // positions (lat, lon) of the static jetways (library objects, 0x0B) a BGL places
    public static List<double[]> LibraryObjects(byte[] b) {
        List<double[]> r = new List<double[]>();
        int nsec = (int)U32(b, 0x14);
        for (int s = 0; s < nsec; s++) {
            int h = 0x38 + s * 20, nsub = (int)U32(b, h + 8), off = (int)U32(b, h + 12);
            if (U32(b, h) != 0x25) continue;
            for (int k = 0; k < nsub; k++) {
                int o = (int)U32(b, off + k * 16 + 8), size = (int)U32(b, off + k * 16 + 12), p = o;
                while (p + 12 <= o + size) {
                    int id = U16(b, p), rs = U16(b, p + 2);
                    if (rs < 4) break;
                    if (id == 0x0B && p + 60 <= b.Length && Array.IndexOf(STATIC_JETWAYS, new Guid(b.Skip(p + 44).Take(16).ToArray()).ToString()) >= 0) r.Add(new[] { 90 - U32(b, p + 8) * 180.0 / (2.0 * 0x10000000), U32(b, p + 4) * 360.0 / (3.0 * 0x10000000) - 180 });
                    p += rs;
                }
            }
        }
        return r;
    }
    // excl: (lat, lon) of library objects to hide - an exclusion of library objects 10 cm around each, as ours of
    // sim-wings' statics (section and cell from tpl)
    public static byte[] Placements(byte[] tpl, List<object[]> objs, List<double[]> excl) {
        int nsec = (int)U32(tpl, 0x14); long q = -1, eq = -1, ef = 6;
        for (int s = 0; s < nsec; s++) {
            int h = 0x38 + s * 20;
            if (U32(tpl, h) == 0x25 && q < 0) q = U32(tpl, (int)U32(tpl, h + 12));
            if (U32(tpl, h) == 0x2E && eq < 0) { eq = U32(tpl, (int)U32(tpl, h + 12)); ef = U32(tpl, h + 4); }
        }
        if (q < 0 || (excl.Count > 0 && eq < 0)) throw new SetupError("no placements in our scenery file");
        List<byte> data = new List<byte>();
        foreach (object[] o in objs) {
            string t = (string)o[0];
            byte[] r = new byte[52 + t.Length + 2];
            r[0] = 0x19; r[2] = (byte)r.Length; r[3] = (byte)(r.Length >> 8);
            Put32(r, 4, (long)Math.Round(((double)o[2] + 180) * 3.0 * 0x10000000 / 360));
            Put32(r, 8, (long)Math.Round((90 - (double)o[1]) * 2.0 * 0x10000000 / 180));
            Put32(r, 16, 1);
            int hd = (int)Math.Round(((((double)o[3]) % 360 + 360) % 360) * 65536 / 360) & 0xffff;
            r[22] = (byte)hd; r[23] = (byte)(hd >> 8);
            Buffer.BlockCopy(BitConverter.GetBytes(1.0f), 0, r, 44, 4);
            Put32(r, 48, t.Length);
            Encoding.ASCII.GetBytes(t, 0, t.Length, r, 52);
            data.AddRange(r);
        }
        int ns = excl.Count > 0 ? 2 : 1;
        byte[] b = new byte[0x38 + 20 * ns + 16 * ns + data.Count + 20 * excl.Count];
        Buffer.BlockCopy(tpl, 0, b, 0, 0x38);
        Put32(b, 0x14, ns);
        int sec = 0x38, sub = sec + 20 * ns, d = sub + 16 * ns;
        Put32(b, sec, 0x25); Put32(b, sec + 4, 1); Put32(b, sec + 8, 1); Put32(b, sec + 12, sub); Put32(b, sec + 16, 16);
        Put32(b, sub, q); Put32(b, sub + 4, objs.Count); Put32(b, sub + 8, d); Put32(b, sub + 12, data.Count);
        data.CopyTo(b, d);
        if (ns == 2) {
            int e = d + data.Count;
            Put32(b, sec + 20, 0x2E); Put32(b, sec + 24, ef); Put32(b, sec + 28, 1); Put32(b, sec + 32, sub + 16); Put32(b, sec + 36, 16);
            Put32(b, sub + 16, eq); Put32(b, sub + 20, excl.Count); Put32(b, sub + 24, e); Put32(b, sub + 28, 20 * excl.Count);
            foreach (double[] x in excl) {
                double dLat = 0.05 / 111320, dLon = 0.05 / (111320 * Math.Cos(x[0] * Math.PI / 180));
                Put32(b, e, 0x80);
                Put32(b, e + 4, (long)Math.Round((x[1] - dLon + 180) * 3.0 * 0x10000000 / 360));
                Put32(b, e + 8, (long)Math.Round((90 - (x[0] + dLat)) * 2.0 * 0x10000000 / 180));
                Put32(b, e + 12, (long)Math.Round((x[1] + dLon + 180) * 3.0 * 0x10000000 / 360));
                Put32(b, e + 16, (long)Math.Round((90 - (x[0] - dLat)) * 2.0 * 0x10000000 / 180));
                e += 20;
            }
        }
        return b;
    }
    // a jetway record's SimObject title
    public static string RecTitle(byte[] b, int p) {
        int obj = p + 18, fix, gap, after;
        if (!Layout(U16(b, obj), out fix, out gap, out after)) return "";
        int len = (int)U32(b, obj + fix);
        return Encoding.ASCII.GetString(b, obj + fix + 4 + gap, len).TrimEnd('\0');
    }
    public static byte[] Retarget(byte[] b, Func<byte[], int, string> pick, out int total, out int changed) {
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
            string title = pick(b, p);
            if (title == null) continue;
            int osz = (int)U32(b, p + 14), obj = p + 18, fix, gap, after;
            if (!Layout(U16(b, obj), out fix, out gap, out after)) throw new SetupError("unexpected object layout");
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
    public const string PKG = "eddm-jetways";
    public static Action<string> Out = s => { };
    public static Action<int, int> Progress = (i, n) => { };
    // option: also take over the single-jetway stands (their jetways become ours, so AI traffic gets them)
    public static bool Singles = true;   // always (user 2026-12-10: no option any more - most of the add-on needs it)
    static readonly Encoding Bytes = Encoding.GetEncoding(28591);   // keeps every byte of a file we only partly edit
    static string Here { get { return Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location); } }
    public static string StateDir { get { return Path.Combine(Env("LOCALAPPDATA"), "EDDM-Jetways"); } }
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
    // sim-wings Munich: the package with its jetway SimObject and its airport file
    public static string FindVendor(string community) {
        if (!Directory.Exists(community)) return null;
        foreach (string root in SortedDirs(community)) {
            if (!Directory.Exists(Path.Combine(root, "SimObjects\\Landmarks\\EDDM_Jetway"))) continue;
            if (File.Exists(Path.Combine(root, "scenery\\simwings\\EDDM\\EDDMAirport.bgl"))) return root;
        }
        return null;
    }
    // Other EDDM airport patches that replace sim-wings' airport file (its jetway records and parking spots), such as
    // JustASimPilot's "zparking-airport-eddm-parking": a package that depends on sim-wings Munich and has its own
    // airport BGL. Shown in the window and the log; the install sets our jetways up in it too (see ZPARKING).
    public const string OTHER_PATCH_NOTE = "EDDM Jetways sets its jetways up in it too. After installing or updating it, run this installer again.";
    public static string FindOtherPatch(string community) {
        if (!Directory.Exists(community)) return null;
        foreach (string root in SortedDirs(community)) {
            string name = Path.GetFileName(root);
            if (name.Equals(PKG, StringComparison.OrdinalIgnoreCase) || name.StartsWith("zz-eddm-jetways", StringComparison.OrdinalIgnoreCase)) continue;
            try {
                string man = Path.Combine(root, "manifest.json");
                bool zparking = name.IndexOf("airport-eddm-parking", StringComparison.OrdinalIgnoreCase) >= 0;
                bool dep = File.Exists(man) && File.ReadAllText(man).IndexOf("simwings-airport-eddm-munich", StringComparison.OrdinalIgnoreCase) >= 0;
                if (!zparking && !dep) continue;
                if (Directory.Exists(Path.Combine(root, "SimObjects\\Landmarks\\EDDM_Jetway"))) continue;   // sim-wings itself
                foreach (string f in Directory.GetFiles(root, "*.bgl", SearchOption.AllDirectories))
                    if (Path.GetFileName(f).ToUpperInvariant().Contains("EDDM")) return root;
            } catch (Exception) { }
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
    // a change it still shows the old objects until the index is deleted (Aerosoft's refresh scripts do the same).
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
    // (and the zparking parking mod's own jetways when it is installed, with the option)
    static List<JObj> Chosen(bool zp) {
        List<JObj> r = new List<JObj>();
        foreach (object x in ((JObj)Json.Load(Path.Combine(Here, "setup\\jetways.json"))).L("jetways")) {
            JObj j = (JObj)x;
            if (j.S("kind") == "zparking" && !zp) continue;
            if (!(j["single"] is bool && (bool)j["single"]) || Singles) r.Add(j);
        }
        return r;
    }
    static void BuildJetways(string vendor, string pkg, List<JObj> jws) {
        string dstRoot = Path.Combine(pkg, "SimObjects\\Misc");
        if (Directory.Exists(dstRoot)) Directory.Delete(dstRoot, true);
        Directory.CreateDirectory(dstRoot);
        int done = 0;
        foreach (JObj j in jws) {
            try { new JetwayBuilder().Build(vendor, dstRoot, j); }
            catch (Exception e) { throw new SetupError("Building jetway " + j.S("id") + " failed: " + e.Message); }
            Progress(++done, jws.Count);
        }
        Say("  jetways built: " + done + (Singles ? " (multi-jetway and single stands)" : " (multi-jetway stands)"));
    }
    // the EDDM airport files with sim-wings' (or our) jetway records: (package root, path), sim-wings' own first
    static List<string[]> AirportFiles(string community) {
        List<string[]> r = new List<string[]>();
        foreach (string root in SortedDirs(community)) {
            if (Path.GetFileName(root).Equals(PKG, StringComparison.OrdinalIgnoreCase)) continue;
            foreach (string p in new List<string>(Files(root, true))) {
                if (!p.EndsWith(".bgl", StringComparison.OrdinalIgnoreCase)) continue;
                List<string> titles;
                try { if (new FileInfo(p).Length > 60000000) continue; titles = Airport.JetwayTitles(p); }
                catch (Exception) { continue; }
                if (Airport.Any(titles, "EDDM_Jetway") || Airport.Any(titles, "mujw_")) r.Add(new[] { root, p });
            }
        }
        return r;
    }
    // ZPARKING: another EDDM airport file (an add-on's airport patch, e.g. zparking-airport-eddm-parking) replaces
    // sim-wings' airport - its jetway records are the ones the sim uses. Such a file is the MSFS 2024 kind (0x113,
    // jetways as 0x1D objects) and a jetway the sim spawns from it ignores our animations (seen at Flightbeam KSFO).
    // So its records on the spots of our jetways (R and S) spawn an invisible object (mujw_none, made here) and our
    // record jetways stand on their spots as plain scenery placements (scenery\eddm_jetways_zparking.bgl); the static
    // spots already have ours as placements.
    const string NONE = "mujw_none", ZBGL = "scenery\\eddm_jetways_zparking.bgl";
    // others: the airport patch files. Their own library objects on our jetways' spots are hidden too (zparking
    // places sim-wings' A380 static again at A113, 0.9 m from sim-wings' spot - a 4th jetway there, seen live).
    static void WriteZparking(string pkg, List<JObj> jws, List<string> others) {
        string d = Path.Combine(pkg, "SimObjects\\Misc\\MUJW_NONE"), m = Path.Combine(d, "model");
        Directory.CreateDirectory(m);
        JetwayBuilder.WriteText(Path.Combine(d, "sim.cfg"), "[fltsim.0]\ntitle=" + NONE + "\nmodel=\ntexture=\n\n[General]\ncategory=StaticObject\n");
        JetwayBuilder.WriteText(Path.Combine(m, "model.CFG"), "[models]\nnormal=model.xml\n");
        JetwayBuilder.WriteText(Path.Combine(m, "model.xml"), "<?xml version=\"1.0\" encoding=\"utf-8\" ?>\n<ModelInfo version=\"1.1\" guid=\"{3d6c1e0a-5b7f-4c2e-9a14-0e8f6d2b7c31}\">\n" +
                  "\t<LODS>\n\t\t<LOD MinSize=\"0\" ModelFile=\"none.gltf\"/>\n\t</LODS>\n</ModelInfo>\n");
        JetwayBuilder.WriteText(Path.Combine(m, "none.gltf"), "{\"asset\": {\"version\": \"2.0\", \"generator\": \"EDDM Jetways\"}, \"scene\": 0, \"scenes\": [{\"nodes\": [0]}], \"nodes\": [{\"name\": \"MUJW_None\"}]}\n");
        // its jetway records: it turned many of sim-wings' jetways to another resting direction (117: 39 deg, clear of
        // its own new jetway there) - our copy stands in its direction (the module parks it relative to the object)
        List<double[]> recs = new List<double[]>();
        foreach (string f in others) recs.AddRange(Airport.JetwayRecords(File.ReadAllBytes(f)));
        List<object[]> objs = new List<object[]>();
        int turned = 0;
        foreach (JObj j in jws) {
            if (j.S("kind") != "record" && j.S("kind") != "zparking") continue;   // zparking: one of its own jetways, on its record
            if (!j.Has("heading")) throw new SetupError("setup\\jetways.json has no headings - unzip the whole download again");
            double h = j.D("heading");
            // only at single stands: at a multi stand it turned only the record jetway, not its partners (ours stay in
            // sim-wings' pose) - at A113 30 deg into the upper-deck bridge (seen live)
            if (j["single"] is bool && (bool)j["single"])
            foreach (double[] x in recs)
                if (Airport.Dist(x[0], x[1], j.D("lat"), j.D("lon")) < 2.0) {
                    if (Math.Abs(((x[2] - h) % 360 + 540) % 360 - 180) > 1) turned++;
                    h = x[2];
                    break;
                }
            objs.Add(new object[] { j.S("title"), j.D("lat"), j.D("lon"), h });
        }
        List<double[]> excl = new List<double[]>();
        foreach (string f in others)
            foreach (double[] x in Airport.LibraryObjects(File.ReadAllBytes(f)))
                foreach (JObj j in jws)
                    if (Airport.Dist(x[0], x[1], j.D("lat"), j.D("lon")) < 3.0) { excl.Add(x); break; }
        File.WriteAllBytes(Path.Combine(pkg, ZBGL), Airport.Placements(File.ReadAllBytes(Path.Combine(pkg, "scenery\\eddm_jetways.bgl")), objs, excl));
        Say("  airport patch found: " + objs.Count + " record jetways placed as scenery (" + turned + " in its resting direction), its records on our spots made invisible" +
            (excl.Count > 0 ? ", " + excl.Count + " of its own objects on our spots hidden" : ""));
    }
    // Our scenery placements (the jetways on the static / record spots, and the exclusions of sim-wings' statics) go
    // in a package of their own that loads after the airport and its patches: an exclusion area hides the placements
    // of packages loaded before it, and zparking's (around the statics it made into sim jetways, e.g. 31 x 50 m at
    // 108) hid ours when they were in eddm-jetways (CUSTOM_SIMOBJECTS) - seen live. "zz-" sorts after "zparking".
    public const string SCN = "zz-eddm-jetways-scenery";
    static void SplitScenery(string pkg, string scn) {
        if (Directory.Exists(scn)) Directory.Delete(scn, true);
        Directory.CreateDirectory(scn);
        Directory.Move(Path.Combine(pkg, "scenery"), Path.Combine(scn, "scenery"));
        JObj m = (JObj)Json.Load(Path.Combine(pkg, "manifest.json"));
        m["title"] = "EDDM Jetways - scenery (part of EDDM Jetways)";
        m["package_order_hint"] = "CUSTOM_AIRPORT_PATCH";
        Json.Save(m, Path.Combine(scn, "manifest.json"), true);
        WriteLayout(scn);
        DeleteSceneryIndex(SCN);
    }
    static int PatchAirports(string community, string vendor, List<JObj> jws, JObj state, List<string> gates) {
        Dictionary<string, string> want = new Dictionary<string, string>();
        foreach (JObj j in jws) if (j.Has("record") && j["record"] is string) want[j.S("record")] = j.S("title");
        List<object[]> place = new List<object[]>();   // Terminal 3 SimObject placements
        foreach (JObj j in jws) if (j.Has("simobject") && j["simobject"] is string) place.Add(new object[] { j.D("lat"), j.D("lon"), j.S("simobject"), j.S("title") });
        int patched = 0;
        foreach (string[] af in AirportFiles(community)) {
            string root = af[0], p = af[1], d = Path.GetFileName(root);
            bool other = !root.Equals(vendor, StringComparison.OrdinalIgnoreCase);
            {
                List<string> titles = Airport.JetwayTitles(p);
                string rel = p.Substring(root.Length + 1), key = Path.Combine(d, rel);
                string orig = Path.Combine(BackupDir, key + ".orig");
                bool setUp = Airport.Any(titles, "mujw_");
                if (setUp && !File.Exists(orig)) {
                    // set up by an earlier install whose backup is gone (another PC sharing / copying the Community folder,
                    // %LOCALAPPDATA% cleared - seen on the user's 2nd PC): rebuild the original from it - our titles back
                    // to the jetway models they replaced (sim-wings': by record name; the parking mod's: the model of our
                    // jetway on that spot) - and keep that as the backup
                    try {
                        List<JObj> all = new List<JObj>();
                        foreach (object x in ((JObj)Json.Load(Path.Combine(Here, "setup\\jetways.json"))).L("jetways")) all.Add((JObj)x);
                        int left = 0, tot, ch;
                        byte[] rebuilt = Airport.Retarget(File.ReadAllBytes(p), (bb, q) => {
                            if (!Airport.RecTitle(bb, q).StartsWith("mujw_", StringComparison.OrdinalIgnoreCase)) return null;
                            double[] x = Airport.RecPos(bb, q);
                            foreach (JObj j in all)
                                if (other ? Airport.Dist(x[0], x[1], j.D("lat"), j.D("lon")) < 2.0
                                          : j["record"] is string && j.S("record") == Airport.Name(bb, q)) return j.S("model");
                            left++;
                            return null;
                        }, out tot, out ch);
                        if (left > 0) throw new SetupError(left + " of its jetways could not be traced back");
                        Directory.CreateDirectory(Path.GetDirectoryName(orig));
                        File.WriteAllBytes(orig, rebuilt);
                        Say("  " + key + ": set up by an earlier install, original not in the backup - rebuilt from it (" + ch + " jetways back to their models) and backed up");
                    } catch (Exception e) {
                        Say("  " + key + ": set up already, but its original is not in the backup and could not be rebuilt (" + e.Message + ") - left as it is");
                        continue;
                    }
                }
                try {
                    int total, changed;
                    // set up from the original every time (the stand list depends on the installer option)
                    byte[] src = File.ReadAllBytes(setUp ? orig : p);
                    int placed = !other && place.Count > 0 ? Airport.RetitlePlacements(src, place) : 0;
                    byte[] n;
                    if (other) {   // ZPARKING: its records on our jetways' spots (R and S) -> invisible
                        // the gates its records serve: with one of our jetways / only with its own (e.g. its new B117 jetway)
                        HashSet<string> ourGates = new HashSet<string>(), ownGates = new HashSet<string>();
                        n = Airport.Retarget(src, (bb, q) => {
                            double[] x = Airport.RecPos(bb, q);
                            foreach (JObj j in jws) if (Airport.Dist(x[0], x[1], j.D("lat"), j.D("lon")) < 2.0) { ourGates.Add(Airport.Name(bb, q)); return NONE; }
                            ownGates.Add(Airport.Name(bb, q));
                            return null;
                        }, out total, out changed);
                        // its gate parking spots at our stands (GSX section names follow them): a gate one of our jetways
                        // serves; not a gate served only by its own jetway; a gate without a jetway by number within 80 m
                        foreach (string x in ownGates) if (!ourGates.Contains(x)) OwnJetwayGates.Add(x);
                        if (OwnJetwayGates.Count > 0) Say("  airport patch: its own jetways (left to the sim and GSX) at " + string.Join(", ", OwnJetwayGates));
                        foreach (object[] g in Airport.Gates(src)) {
                            if (ourGates.Contains((string)g[0])) { if (!gates.Contains((string)g[0])) gates.Add((string)g[0]); continue; }
                            if (ownGates.Contains((string)g[0])) continue;
                            string num = Regex.Match((string)g[0], "\\d+$").Value;
                            foreach (JObj j in jws)
                                if (Regex.Match(j.S("stand"), "\\d+$").Value == num && Airport.Dist((double)g[1], (double)g[2], j.D("lat"), j.D("lon")) < 80) {
                                    if (!gates.Contains((string)g[0])) gates.Add((string)g[0]);
                                    break;
                                }
                        }
                    } else n = Airport.Retarget(src, want, out total, out changed);
                    if (placed > 0) Say("  " + key + ": " + placed + " Terminal 3 jetways (scenery placements) pointed to the new ones");
                    if (!setUp) Backup(p, key + ".orig");                // new, or updated by that add-on since
                    File.WriteAllBytes(p, n);
                    UpdateLayout(root, rel);
                    DeleteSceneryIndex(d);
                    state.O("files")[key] = new JObj().Set("path", p).Set("package", root).Set("rel", rel);
                    Say("  " + key + ": " + changed + " of " + total + (other ? " jetways on our spots made invisible (airport patch)" : " jetways pointed to the new ones"));
                    patched++;
                } catch (Exception e) { Say("  " + key + ": could not be changed (" + e.Message + ") - left as it was"); }
            }
        }
        return patched;
    }
    // GSX: per stand hasjetway, externaljetways and nopassengerstairs = 1 (as at EHAM / EDDF), in every EDDM profile
    // (backups first); and a floor height for each of our jetway titles where the profile has one for the vendor's model.
    // Without an EDDM profile (GSX then makes its own from the airport file) a small one is created with only these
    // stands - it is removed again by Uninstall. Section names as GSX writes them: "gate 245", "gate a 204".
    const string CREATED = "EDDM-Jetways.ini";
    static Regex GateHead(string st) {
        Match m = Regex.Match(st, "^([A-Z]?)(\\d+)$");
        string letter = m.Groups[1].Value.ToLowerInvariant(), num = m.Groups[2].Value;
        return new Regex("(?m)^\\[gate " + (letter != "" ? letter + " " : "") + num + "([a-z]|_[^\\]\\r\\n]*)?\\][ \\t]*\\r?$");
    }
    static string GateName(string st) {
        Match m = Regex.Match(st, "^([A-Z]?)(\\d+)$");
        return "gate " + (m.Groups[1].Value != "" ? m.Groups[1].Value.ToLowerInvariant() + " " : "") + m.Groups[2].Value;
    }
    // ZPARKING: its gates served only by its own jetways (not ours) - GSX keeps its own jetway handling there
    static HashSet<string> OwnJetwayGates = new HashSet<string>();
    static void PatchGsx(string g, List<JObj> jws, JObj state, List<string> gates) {
        if (!Directory.Exists(g)) { Say("  GSX profile folder not found - skipped"); return; }
        List<string> stands = new List<string>();
        foreach (JObj j in jws) if (!stands.Contains(j.S("stand"))) stands.Add(j.S("stand"));
        foreach (string x in gates) if (!stands.Contains(x)) stands.Add(x);   // ZPARKING: its gate names at our stands
        stands.RemoveAll(x => OwnJetwayGates.Contains(x));   // ZPARKING: its gates with only its own jetway (its B117)
        string created = Path.Combine(g, CREATED), createdKey = Path.Combine("GSX", CREATED);
        bool ours = state.O("files").Has(createdKey) && state.O("files").O(createdKey).Has("created");
        bool any = false;
        foreach (string p in Directory.GetFiles(g, "*.ini")) {
            string f = Path.GetFileName(p);
            if (!f.StartsWith("eddm", StringComparison.OrdinalIgnoreCase)) continue;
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
            if (ours && File.Exists(created)) { File.Delete(created); Say("  " + CREATED + " (made by an earlier install) removed: your own EDDM profile has the stands now"); }
            if (ours) state.O("files").Remove(createdKey);
            return;
        }
        StringBuilder b = new StringBuilder();
        b.Append("; Made by the EDDM Jetways installer for the stands with more than one jetway (removed by Uninstall).\r\n");
        b.Append("; GSX takes everything not listed here from the airport file, as without a profile.\r\n");
        b.Append("[general]\r\ncreator = EDDM Jetways\r\ntag = EDDM Jetways\r\nversion = 2.0\r\n");
        foreach (string st in stands)
            b.Append("\r\n[" + GateName(st) + "]\r\nhasjetway = 1\r\nexternaljetways = 1\r\nnopassengerstairs = 1\r\n");
        File.WriteAllText(created, b.ToString(), new UTF8Encoding(false));
        state.O("files")[createdKey] = new JObj().Set("path", created).Set("created", true);
        Say("  no GSX profile for EDDM found - created " + CREATED + " with the " + stands.Count + " stands");
    }

    public static void Install(string community, string gsx) {
        if (!Directory.Exists(community))
            throw new SetupError("The MSFS 2024 Community folder was not found. Choose it with Browse.\nSee README.md, \"If the installer can't find something\".");
        string src = Path.Combine(Here, "package\\" + PKG);
        if (!Directory.Exists(src)) throw new SetupError("The folder \"package\" is missing next to this program. Unzip the whole download first.");
        string vendor = FindVendor(community);
        if (vendor == null)
            throw new SetupError("sim-wings Munich (EDDM) was not found in " + community + ".\n" +
                "Looked for a package with SimObjects\\Landmarks\\EDDM_Jetway and scenery\\simwings\\EDDM\\EDDMAirport.bgl.\n" +
                "- Is sim-wings Munich installed (or linked by Aerosoft One / your add-on manager) in THIS Community folder?\n" +
                "- The Marketplace version is not supported (its files are encrypted).\n" +
                "See README.md, \"If the installer can't find something\".");
        Say("Community folder:  " + community);
        Say("sim-wings EDDM:    " + vendor);
        bool zp = false;
        List<string> others = new List<string>();
        foreach (string[] af in AirportFiles(community))
            if (!af[0].Equals(vendor, StringComparison.OrdinalIgnoreCase)) { zp = true; others.Add(af[1]); Say("Airport patch:     " + Path.GetFileName(af[0]) + " - EDDM Jetways is set up in it too"); }
        JObj state = LoadState();
        string pkg = Path.Combine(community, PKG);
        List<JObj> jws = Chosen(zp);
        Say("1/4 Installing the package ...");
        if (Directory.Exists(pkg)) Directory.Delete(pkg, true);
        CopyTree(src, pkg);
        Say("  " + SharedEfb.Install(Path.Combine(Here, "package\\" + SharedEfb.PKG), community));
        DeleteSceneryIndex(PKG);
        Say("2/4 Building the jetways from your sim-wings jetway models (" + jws.Count + ") ...");
        BuildJetways(vendor, pkg, jws);
        if (zp) WriteZparking(pkg, jws, others);
        SplitScenery(pkg, Path.Combine(community, SCN));
        WriteLayout(pkg);
        state["package"] = pkg;
        state["scenery_package"] = Path.Combine(community, SCN);
        Directory.CreateDirectory(StateDir);
        state["singles"] = Singles;
        Say("3/4 Pointing the sim's jetways to the new jetways (" + (Singles ? "multi-jetway and single stands" : "multi-jetway stands") + ") ...");
        try {
            List<string> gates = new List<string>();
            int n = PatchAirports(community, vendor, jws, state, gates);
            bool had = state.O("files").Keys.Exists(k => !k.StartsWith("GSX"));
            if (n == 0 && !had) Say("  WARNING: no EDDM airport file with sim-wings' jetways was found or changed.");
            Say("4/4 GSX profile ...");
            PatchGsx(gsx, jws, state, gates);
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
            if (info.Has("created")) {   // the GSX profile we made: removed
                if (File.Exists(path)) { File.Delete(path); Say("removed " + key + " (made by the installer)"); }
                continue;
            }
            if (!File.Exists(src) || !File.Exists(path)) continue;
            if (info.Has("package") && !Airport.Any(Airport.JetwayTitles(path), "mujw_")) {
                Say(key + " was updated since - left as it is");   // e.g. a sim-wings update replaced it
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
        string scn = state.Has("scenery_package") ? state.S("scenery_package") : (community == "" ? null : Path.Combine(community, SCN));
        if (scn != null && Directory.Exists(scn)) { Directory.Delete(scn, true); Say("removed " + scn); }
        if (File.Exists(StateFile)) File.Delete(StateFile);
        Say("");
        Say("Done. (Backups are kept in " + BackupDir + ")");
    }
}

// -------------------------------------------------------------- window --
class MainForm : Form {
    TextBox community = new TextBox(), gsx = new TextBox(), log = new TextBox();
    Label asState = new Label();
    Button install = new Button(), uninstall = new Button();
    ProgressBar bar = new ProgressBar();

    public MainForm() {
        Text = "EDDM Jetways @VERSION@ - Setup";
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
        Label head = new Label { Text = "Working jetways at every jetway stand of sim-wings Munich (EDDM) in MSFS 2024. Close MSFS first.", AutoSize = true, Margin = new Padding(3, 3, 3, 10) };
        t.Controls.Add(head, 0, 0); t.SetColumnSpan(head, 3);
        Row(t, 1, "Community folder", community, "Choose the MSFS 2024 Community folder");
        Row(t, 3, "GSX profiles (optional)", gsx, "Choose the GSX profile folder (...\\Virtuali\\GSX\\MSFS)");
        asState.AutoSize = true; asState.MaximumSize = new Size(560, 0); asState.Margin = new Padding(3, 0, 3, 8);
        t.Controls.Add(asState, 1, 2); t.SetColumnSpan(asState, 2);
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
            if (MessageBox.Show(this, "Remove EDDM Jetways and put the original files back?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Run(false);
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
        else if (a == null) asState.Text = "sim-wings Munich (EDDM) was not found in this folder - see README.md.";
        else asState.Text = "sim-wings EDDM found: " + Path.GetFileName(a);
        string other = null;
        try { if (a != null) other = Setup.FindOtherPatch(c); } catch (Exception) { }
        if (other != null) asState.Text += "\r\nDetected" + Path.GetFileName(other) + ": " + Setup.OTHER_PATCH_NOTE;
        asState.ForeColor = a == null ? Color.Firebrick : other != null ? Color.DarkOrange : Color.DarkGreen;
    }
    void Run(bool doInstall) {
        if (Setup.SimRunning()) { MessageBox.Show(this, "MSFS 2024 is running. Close it first, then try again.", Text, MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        string c = community.Text.Trim().Trim('"'), g = gsx.Text.Trim().Trim('"');
        install.Enabled = uninstall.Enabled = false; log.Clear(); bar.Value = 0;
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
            Setup.Singles = true;   // --singles is still accepted (always on)
            return Do(a[0] == "install", Arg(a, "--community", Setup.FindCommunity()), Arg(a, "--gsx", Setup.DefaultGsx())) ? 0 : 1;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new MainForm());
        return 0;
    }
}
