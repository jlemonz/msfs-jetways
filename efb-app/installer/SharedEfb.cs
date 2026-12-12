// Shared "Jetways" EFB app (Community package "jetways-efb") - the part every Jetways airport installer has in common.
// Compile it into the airport installer (csc ... Setup.cs SharedEfb.cs).
// See docs/5-release.md for the calls to add. Needs .NET Framework 4 only (as the installers).
using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public static class SharedEfb {
    public const string PKG = "jetways-efb";
    const string APP_JS = "html_ui\\efb_ui\\efb_apps\\JetwaysApp\\JetwaysApp.js";
    // The Community package folder of every Jetways airport add-on: while one of them is installed the shared app stays.
    // Keep in step with AIRPORTS in JetwaysApp.js (a new airport: add it to both, in the next release of each).
    public static readonly string[] AIRPORT_PKGS = {
        "eham-double-jetways", "eddf-jetways", "eddm-jetways", "engm-jetways", "kbos-jetways",
        "ksfo-jetways", "klas-jetways", "cyyz-jetways", "yssy-jetways",
    };

    // package_version from a package's manifest.json; null when there is no (readable) package.
    public static Version VersionOf(string pkgDir) {
        try {
            string mf = Path.Combine(pkgDir, "manifest.json");
            if (!File.Exists(mf)) return null;
            Match m = Regex.Match(File.ReadAllText(mf, Encoding.UTF8), "\"package_version\"\\s*:\\s*\"(\\d+(?:\\.\\d+){1,3})\"");
            return m.Success ? new Version(m.Groups[1].Value) : null;
        } catch (Exception) { return null; }
    }

    // Install or update: copies the bundled package (next to Setup.exe: package\jetways-efb) unless the Community
    // folder already has the same or a newer version (installed by another airport's installer). Returns a log line.
    public static string Install(string bundled, string community) {
        string dst = Path.Combine(community, PKG);
        Version mine = VersionOf(bundled), have = VersionOf(dst);
        if (mine == null) throw new IOException("The folder \"package\\" + PKG + "\" is missing next to this program. Unzip the whole download first.");
        if (have != null && have >= mine && File.Exists(Path.Combine(dst, APP_JS)))
            return "EFB app \"Jetways\": version " + have + " is already installed - kept";
        if (Directory.Exists(dst)) Directory.Delete(dst, true);
        CopyTree(bundled, dst);
        return "EFB app \"Jetways\": " + (have == null ? "installed " : have == mine ? "repaired " : "updated " + have + " -> ") + mine;
    }

    // Uninstall: removes the shared package only when no other Jetways airport is left in this Community folder.
    // ownPkg: this installer's own package folder name (it may still be there when this is called).
    public static string Uninstall(string community, string ownPkg) {
        string dst = Path.Combine(community, PKG);
        if (!Directory.Exists(dst)) return null;
        foreach (string p in AIRPORT_PKGS)
            if (!string.Equals(p, ownPkg, StringComparison.OrdinalIgnoreCase) && Directory.Exists(Path.Combine(community, p)))
                return "EFB app \"Jetways\": kept (still used by " + p + ")";
        Directory.Delete(dst, true);
        return "removed " + dst;
    }

    static void CopyTree(string src, string dst) {
        Directory.CreateDirectory(dst);
        foreach (string f in Directory.GetFiles(src)) File.Copy(f, Path.Combine(dst, Path.GetFileName(f)), true);
        foreach (string d in Directory.GetDirectories(src)) CopyTree(d, Path.Combine(dst, Path.GetFileName(d)));
    }
}
