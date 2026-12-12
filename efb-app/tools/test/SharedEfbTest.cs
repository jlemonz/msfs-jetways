// Offline test of installer\SharedEfb.cs against a scratch Community folder (never the real one).
// build + run: python -I tools/test/run_installer_test.py
using System;
using System.IO;

static class SharedEfbTest {
    static int fails = 0;
    static void Ok(string name, bool c, string info = "") { Console.WriteLine((c ? "PASS " : "FAIL ") + name + (info != "" ? "  [" + info + "]" : "")); if (!c) fails++; }
    static void SetVersion(string pkg, string v) {
        string mf = Path.Combine(pkg, "manifest.json");
        File.WriteAllText(mf, System.Text.RegularExpressions.Regex.Replace(File.ReadAllText(mf), "\"package_version\": \"[^\"]*\"", "\"package_version\": \"" + v + "\""));
    }
    static int Main(string[] a) {
        string bundled = a[0], work = a[1];
        if (Directory.Exists(work)) Directory.Delete(work, true);
        string community = Path.Combine(work, "Community"), shared = Path.Combine(community, SharedEfb.PKG);
        Directory.CreateDirectory(community);
        string b2 = Path.Combine(work, "bundle-new", SharedEfb.PKG), b0 = Path.Combine(work, "bundle-old", SharedEfb.PKG);
        Copy(bundled, b2); SetVersion(b2, "1.1.0");
        Copy(bundled, b0); SetVersion(b0, "0.9.0");
        Version v = SharedEfb.VersionOf(bundled);

        // CYYZ installs: shared app installed
        Directory.CreateDirectory(Path.Combine(community, "cyyz-jetways"));
        string m = SharedEfb.Install(bundled, community);
        Ok("first install", SharedEfb.VersionOf(shared) == v && m.Contains("installed"), m);
        // KLAS (same version) installs: kept
        Directory.CreateDirectory(Path.Combine(community, "klas-jetways"));
        m = SharedEfb.Install(bundled, community);
        Ok("same version kept", m.Contains("kept"), m);
        // an older installer (bundles 0.9.0) does not downgrade
        m = SharedEfb.Install(b0, community);
        Ok("older not installed over newer", SharedEfb.VersionOf(shared) == v && m.Contains("kept"), m);
        // a newer one updates
        m = SharedEfb.Install(b2, community);
        Ok("newer updates", SharedEfb.VersionOf(shared) == new Version("1.1.0") && m.Contains("updated"), m);
        // a broken shared package (app file missing) is repaired even at the same version
        File.Delete(Path.Combine(shared, "html_ui\\efb_ui\\efb_apps\\JetwaysApp\\JetwaysApp.js"));
        m = SharedEfb.Install(b2, community);
        Ok("broken package repaired", File.Exists(Path.Combine(shared, "html_ui\\efb_ui\\efb_apps\\JetwaysApp\\JetwaysApp.js")), m);
        // CYYZ uninstalls (its own package already deleted): KLAS still there -> kept
        Directory.Delete(Path.Combine(community, "cyyz-jetways"), true);
        m = SharedEfb.Uninstall(community, "cyyz-jetways");
        Ok("kept while another airport is installed", Directory.Exists(shared) && m.Contains("klas-jetways"), m);
        // KLAS uninstalls, its own package still present at the time of the call -> removed
        m = SharedEfb.Uninstall(community, "klas-jetways");
        Ok("removed with the last airport", !Directory.Exists(shared), m);
        // uninstall with nothing there
        m = SharedEfb.Uninstall(community, "klas-jetways");
        Ok("nothing to remove", m == null);
        // a missing bundle is an error
        try { SharedEfb.Install(Path.Combine(work, "nope"), community); Ok("missing bundle throws", false); }
        catch (IOException) { Ok("missing bundle throws", true); }
        Console.WriteLine(fails == 0 ? "ALL PASS" : fails + " FAILED");
        return fails == 0 ? 0 : 1;
    }
    static void Copy(string s, string d) {
        Directory.CreateDirectory(d);
        foreach (string f in Directory.GetFiles(s)) File.Copy(f, Path.Combine(d, Path.GetFileName(f)), true);
        foreach (string x in Directory.GetDirectories(s)) Copy(x, Path.Combine(d, Path.GetFileName(x)));
    }
}
