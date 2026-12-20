<#
  Build assets/portrait.svg: a SLAM run that maps the GitHub avatar.

  The avatar is a black silhouette on red, so it doubles as an occupancy grid:
  black = occupied, red = free. A robot drives a lap around the head; its LiDAR
  rays are ray-cast against the silhouette and points appear only where they hit.
  Odometry drift bends the early scans; returning to the start triggers a loop
  closure that snaps them into place, then the map resolves into the avatar.

  Usage:  powershell -File slam_portrait.ps1 -Avatar avatar.png -Out portrait.svg
#>
param(
  [Parameter(Mandatory)] [string]$Avatar,
  [Parameter(Mandatory)] [string]$Out,
  [string]$Handle = "@iam-shanmukha"
)

Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Text;

public static class SlamPortrait {
    const int S = 280;          // avatar size in the card
    const int MT = 26, MB = 24; // free margins above (robot lane) and below (HUD)
    const int W = S, H = S + MT + MB;
    const double C = 32.0;      // cycle seconds
    const double T0 = 0.5, TOUT = 12.5, TRET = 7.0;
    const double TCLOSE = T0 + TOUT + TRET;      // 20.0
    const double TREVEAL = TCLOSE + 1.2;         // 21.2
    const double THOLD_END = 30.0;
    const double RANGE = 135, POSE_STEP = 7.0;
    const int RAYS = 180;       // 2 deg
    static readonly CultureInfo IC = CultureInfo.InvariantCulture;
    static string F(double v) { return Math.Round(v, 1).ToString(IC); }
    static string K(double t) { return Math.Max(0, Math.Min(1, t / C)).ToString("0.####", IC); }

    static bool[,] occ;
    static bool Occ(double x, double y) {
        int xi = (int)Math.Floor(x), yi = (int)Math.Floor(y) - MT;
        if (xi < 0 || xi >= S || yi < 0 || yi >= S) return false;
        return occ[xi, yi];
    }

    public static string Generate(string avatarPath, string handle, out string report) {
        // 1. occupancy grid at 1px
        occ = new bool[S, S];
        Color red = Color.FromArgb(203, 50, 70);
        using (var src = new Bitmap(avatarPath))
        using (var bmp = new Bitmap(S, S)) {
            using (var g = Graphics.FromImage(bmp)) {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(src, 0, 0, S, S);
            }
            red = src.GetPixel(8, 8);
            for (int y = 0; y < S; y++) for (int x = 0; x < S; x++) {
                var c = bmp.GetPixel(x, y);
                occ[x, y] = (0.299 * c.R + 0.587 * c.G + 0.114 * c.B) < 45;
            }
        }
        string redHex = string.Format("#{0:x2}{1:x2}{2:x2}", red.R, red.G, red.B);

        // 2. robot lap: up the left, over the head, down the right
        var wp = new List<PointF> {
            new PointF(22, MT + 175), new PointF(22, 46), new PointF(44, 13),
            new PointF(236, 13), new PointF(258, 46), new PointF(258, MT + 140) };
        var poses = new List<double[]>(); // x, y, s
        double L = 0;
        for (int i = 1; i < wp.Count; i++) L += Dist(wp[i - 1], wp[i]);
        double minClear = 1e9;
        for (double s = 0; s <= L + 1e-6; s += POSE_STEP) {
            var p = At(wp, s);
            poses.Add(new double[] { p.X, p.Y, s });
        }
        for (double s = 0; s <= L; s += 1) { var p = At(wp, s); minClear = Math.Min(minClear, Clearance(p.X, p.Y)); }

        // 3. ray-cast every outbound pose
        var firstSeen = new Dictionary<long, int>();       // 2px cell -> pose index
        var polys = new List<string>();
        for (int i = 0; i < poses.Count; i++) {
            double px = poses[i][0], py = poses[i][1];
            var sb = new StringBuilder();
            for (int r = 0; r < RAYS; r++) {
                double a = 2 * Math.PI * r / RAYS, dx = Math.Cos(a), dy = Math.Sin(a);
                double d = 0, hx = px, hy = py; bool hit = false;
                while (d < RANGE) {
                    d += 0.7; hx = px + dx * d; hy = py + dy * d;
                    if (hx < 0 || hx >= W || hy < 0 || hy >= H) break;
                    if (Occ(hx, hy)) { hit = true; break; }
                }
                if (hit) {
                    long key = ((long)(hx / 2)) * 100000 + (long)(hy / 2);
                    if (!firstSeen.ContainsKey(key)) firstSeen[key] = i;
                }
                if (r % 4 == 0) sb.Append(sb.Length == 0 ? "M" : "L").Append(F(hx)).Append(' ').Append(F(hy));
            }
            polys.Add(sb.Append('Z').ToString());
        }

        // 4. drift groups: heading error grows with distance travelled, pivoting on the start
        const int G = 8;
        double[] drift = new double[G];
        for (int g = 0; g < G; g++) { double f = (g + 0.5) / G; drift[g] = 7.5 * Math.Pow(f, 1.4); } // degrees
        Func<int, int> groupOf = i => Math.Min(G - 1, (int)(poses[i][2] / L * G));
        Func<int, double> timeOf = i => T0 + TOUT * poses[i][2] / L;

        var o = new StringBuilder();
        o.AppendFormat(IC, "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{0}\" height=\"{1}\" viewBox=\"0 0 {0} {1}\" role=\"img\" aria-label=\"A robot maps the avatar of {2} with LiDAR SLAM\">\n", W, H, handle);
        o.Append("<style>text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:10.5px}</style>\n");
        o.Append("<defs>");
        o.AppendFormat(IC, "<clipPath id=\"card\"><rect width=\"{0}\" height=\"{1}\" rx=\"12\"/></clipPath>", W, H);
        o.Append("<pattern id=\"grid\" width=\"14\" height=\"14\" patternUnits=\"userSpaceOnUse\"><path d=\"M14 0H0V14\" fill=\"none\" stroke=\"#ffffff\" stroke-opacity=\".05\" stroke-width=\"1\"/></pattern>");
        o.Append("</defs>\n");
        o.Append("<g clip-path=\"url(#card)\">\n");
        o.AppendFormat(IC, "<rect width=\"{0}\" height=\"{1}\" fill=\"#0d1117\"/><rect width=\"{0}\" height=\"{1}\" fill=\"url(#grid)\"/>\n", W, H);

        // the map (free space + hits), drifting until loop closure, fading at reveal
        string mapFade = Anim("opacity", new[] { 0, T0, TREVEAL, TREVEAL + 1.0, C }, new[] { "1", "1", "1", "0", "0" });
        o.Append("<g>").Append(mapFade).Append('\n');
        // layer 0: free space, composited as one union at fixed opacity (no build-up)
        // layer 1: LiDAR hits
        for (int layer = 0; layer < 2; layer++) {
            o.Append(layer == 0 ? "<g opacity=\".13\">\n" : "<g>\n");
            for (int g = 0; g < G; g++) {
                var members = Enumerable.Range(0, poses.Count).Where(i => groupOf(i) == g).ToList();
                if (members.Count == 0) continue;
                string rot = string.Format(IC, "<animateTransform attributeName=\"transform\" type=\"rotate\" dur=\"{0}s\" repeatCount=\"indefinite\" keyTimes=\"0;{1};{2};{3};1\" values=\"{4} {5} {6};{4} {5} {6};0 {5} {6};0 {5} {6};{4} {5} {6}\" calcMode=\"spline\" keySplines=\"0 0 1 1;.2 0 .2 1;0 0 1 1;0 0 1 1\"/>",
                    C, K(TCLOSE), K(TCLOSE + 0.9), K(THOLD_END + 1.5), drift[g].ToString("0.##", IC), F(wp[0].X), F(wp[0].Y));
                o.Append("<g>").Append(rot).Append('\n');
                foreach (int i in members) {
                    double t = timeOf(i);
                    string show = Anim("opacity", new[] { 0, t, t + 0.2, C }, new[] { "0", "0", "1", "1" });
                    if (layer == 0) {
                        o.AppendFormat("<path d=\"{0}\" fill=\"#e6edf3\" opacity=\"0\">{1}</path>\n", polys[i], show);
                        continue;
                    }
                    var pts = firstSeen.Where(kv => kv.Value == i).Select(kv => kv.Key).ToList();
                    if (pts.Count == 0) continue;
                    var d = new StringBuilder();
                    foreach (var key in pts) d.AppendFormat(IC, "M{0} {1}h1.7v1.7h-1.7z", (key / 100000) * 2, (key % 100000) * 2);
                    string flash = Anim("fill", new[] { 0, t, t + 0.12, t + 0.9, C }, new[] { "#3fb950", "#3fb950", "#e6ffe9", "#3fb950", "#3fb950" });
                    o.AppendFormat("<path d=\"{0}\" fill=\"#3fb950\" opacity=\"0\">{1}{2}</path>\n", d, show, flash);
                }
                o.Append("</g>\n");
            }
            o.Append("</g>\n");
        }
        o.Append("</g>\n");

        // the avatar: occupied cells become the silhouette, free space turns red
        var sil = new StringBuilder();
        for (int y = 0; y < S; y++) {
            int x = 0;
            while (x < S) {
                if (!occ[x, y]) { x++; continue; }
                int x0 = x; while (x < S && occ[x, y]) x++;
                sil.AppendFormat(IC, "M{0} {1}h{2}v1.02h-{2}z", x0, y + MT, x - x0);
            }
        }
        string avFade = Anim("opacity", new[] { 0, TREVEAL - 0.2, TREVEAL + 1.4, THOLD_END, THOLD_END + 1.2, C }, new[] { "0", "0", "1", "1", "0", "0" });
        o.Append("<g opacity=\"0\">").Append(avFade);
        o.AppendFormat(IC, "<rect y=\"{0}\" width=\"{1}\" height=\"{1}\" fill=\"{2}\"/>", MT, S, redHex);
        o.AppendFormat("<path d=\"{0}\" fill=\"#000\"/>", sil);
        o.Append("</g>\n");

        // robot: drives out, comes home, parks during the reveal
        var path = new StringBuilder("M");
        var lap = wp.Concat(Enumerable.Reverse(wp).Skip(1)).ToList();
        for (int i = 0; i < lap.Count; i++) path.Append(i == 0 ? "" : " L").Append(F(lap[i].X)).Append(' ').Append(F(lap[i].Y));
        o.Append("<g opacity=\"0\">");
        o.Append(Anim("opacity", new[] { 0, T0, T0 + 0.3, TCLOSE + 0.8, TREVEAL + 0.4, C }, new[] { "0", "0", "1", "1", "0", "0" }));
        o.AppendFormat(IC, "<animateMotion path=\"{0}\" rotate=\"auto\" dur=\"{1}s\" repeatCount=\"indefinite\" calcMode=\"linear\" keyPoints=\"0;0;0.5;1;1\" keyTimes=\"0;{2};{3};{4};1\"/>",
            path, C, K(T0), K(T0 + TOUT), K(TCLOSE));
        o.Append("<circle r=\"34\" fill=\"#3fb950\" opacity=\".05\"/><circle r=\"34\" fill=\"none\" stroke=\"#3fb950\" stroke-opacity=\".35\" stroke-width=\".6\" stroke-dasharray=\"1.5 2.5\"/>");
        o.Append("<g><path d=\"M0 0L34 -5A34 34 0 0 1 34 5Z\" fill=\"#3fb950\" opacity=\".3\"/><line x2=\"34\" stroke=\"#3fb950\" stroke-width=\"1\"/><animateTransform attributeName=\"transform\" type=\"rotate\" from=\"0\" to=\"360\" dur=\"0.9s\" repeatCount=\"indefinite\"/></g>");
        // 4-wheel autonomous truck, top-down, facing +x, LiDAR on the cab roof at the origin
        o.Append("<g transform=\"scale(1.15)\" stroke-linejoin=\"round\">");
        o.Append("<g fill=\"#656c76\"><rect x=\"-15.5\" y=\"-7.4\" width=\"4.6\" height=\"2.4\" rx=\".8\"/><rect x=\"-15.5\" y=\"5\" width=\"4.6\" height=\"2.4\" rx=\".8\"/>");
        o.Append("<rect x=\"-0.5\" y=\"-7.4\" width=\"4.6\" height=\"2.4\" rx=\".8\"/><rect x=\"-0.5\" y=\"5\" width=\"4.6\" height=\"2.4\" rx=\".8\"/></g>");
        o.Append("<rect x=\"-18\" y=\"-5.6\" width=\"12.6\" height=\"11.2\" rx=\"1.2\" fill=\"#d1d9e0\" stroke=\"#0d1117\" stroke-opacity=\".5\" stroke-width=\".6\"/>");
        o.Append("<path d=\"M-15.5 -4v8M-12.5 -4v8M-9.5 -4v8\" stroke=\"#656c76\" stroke-width=\".6\"/>");
        o.Append("<rect x=\"-6.5\" y=\"-2.6\" width=\"3\" height=\"5.2\" fill=\"#656c76\"/><rect x=\"4.2\" y=\"-7.2\" width=\"1.3\" height=\"1.9\" rx=\".4\" fill=\"#d1d9e0\"/><rect x=\"4.2\" y=\"5.3\" width=\"1.3\" height=\"1.9\" rx=\".4\" fill=\"#d1d9e0\"/>");
        o.Append("<rect x=\"-4.6\" y=\"-5.4\" width=\"10\" height=\"10.8\" rx=\"2.4\" fill=\"#d1d9e0\" stroke=\"#0d1117\" stroke-opacity=\".5\" stroke-width=\".6\"/>");
        o.Append("<rect x=\"2.6\" y=\"-4.1\" width=\"1.7\" height=\"8.2\" rx=\".7\" fill=\"#656c76\"/>");
        o.Append("<rect x=\"4.7\" y=\"-4.8\" width=\".9\" height=\"1.8\" rx=\".3\" fill=\"#e3b341\"/><rect x=\"4.7\" y=\"3\" width=\".9\" height=\"1.8\" rx=\".3\" fill=\"#e3b341\"/>");
        o.Append("<circle r=\"2.3\" fill=\"#3fb950\"/><circle r=\".9\" fill=\"#0d1117\"/></g>");
        o.Append("</g>\n");

        // loop-closure flash: the moment the drifted map snaps back
        o.AppendFormat(IC, "<circle cx=\"{0}\" cy=\"{1}\" r=\"10\" fill=\"none\" stroke=\"#58a6ff\" stroke-width=\"2\" opacity=\"0\">{2}{3}</circle>\n",
            F(wp[0].X), F(wp[0].Y),
            Anim("opacity", new[] { 0, TCLOSE, TCLOSE + 0.05, TCLOSE + 0.9, C }, new[] { "0", "0", "1", "0", "0" }),
            Anim("r", new[] { 0, TCLOSE, TCLOSE + 0.9, C }, new[] { "6", "6", "60", "60" }));

        // HUD
        double hudY = H - 8;
        o.AppendFormat(IC, "<text x=\"10\" y=\"{0}\" fill=\"#58a6ff\">/map</text>", F(hudY));
        o.AppendFormat(IC, "<text x=\"{0}\" y=\"{1}\" fill=\"#8b949e\" text-anchor=\"end\" opacity=\"0\">{2}<tspan fill=\"#3fb950\">●</tspan> mapping {3:N0} pts</text>",
            W - 10, F(hudY), Anim("opacity", new[] { 0, T0, T0 + 0.01, TCLOSE, TCLOSE + 0.01, C }, new[] { "0", "0", "1", "1", "0", "0" }, true), firstSeen.Count);
        o.AppendFormat(IC, "<text x=\"{0}\" y=\"{1}\" fill=\"#58a6ff\" text-anchor=\"end\" opacity=\"0\">{2}loop closure ✓</text>",
            W - 10, F(hudY), Anim("opacity", new[] { 0, TCLOSE, TCLOSE + 0.01, TREVEAL + 0.6, TREVEAL + 0.61, C }, new[] { "0", "0", "1", "1", "0", "0" }, true));
        o.AppendFormat(IC, "<text x=\"{0}\" y=\"{1}\" fill=\"#c9d1d9\" text-anchor=\"end\" opacity=\"0\">{2}{3}</text>",
            W - 10, F(hudY), Anim("opacity", new[] { 0, TREVEAL + 0.6, TREVEAL + 0.61, THOLD_END, THOLD_END + 0.01, C }, new[] { "0", "0", "1", "1", "0", "0" }, true), handle);
        o.Append("</g>\n");
        o.AppendFormat(IC, "<rect x=\".5\" y=\".5\" width=\"{0}\" height=\"{1}\" rx=\"11.5\" fill=\"none\" stroke=\"#30363d\"/>\n", W - 1, H - 1);
        o.Append("</svg>\n");

        report = string.Format(IC, "poses={0} lapLen={1:0} minClearance={2:0.0}px hits={3} silhouettePct={4:0.0}",
            poses.Count, L, minClear, firstSeen.Count, 100.0 * occ.Cast<bool>().Count(b => b) / (S * S));
        return o.ToString();
    }

    static string Anim(string attr, double[] times, string[] values, bool discrete = false) {
        return string.Format(IC, "<animate attributeName=\"{0}\" dur=\"{1}s\" repeatCount=\"indefinite\"{2} keyTimes=\"{3}\" values=\"{4}\"/>",
            attr, C, discrete ? " calcMode=\"discrete\"" : "", string.Join(";", times.Select(t => K(t))), string.Join(";", values));
    }
    static double Dist(PointF a, PointF b) { return Math.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Y - b.Y) * (a.Y - b.Y)); }
    static PointF At(List<PointF> wp, double s) {
        for (int i = 1; i < wp.Count; i++) {
            double d = Dist(wp[i - 1], wp[i]);
            if (s <= d || i == wp.Count - 1) {
                double f = Math.Min(1, s / d);
                return new PointF((float)(wp[i - 1].X + (wp[i].X - wp[i - 1].X) * f), (float)(wp[i - 1].Y + (wp[i].Y - wp[i - 1].Y) * f));
            }
            s -= d;
        }
        return wp[wp.Count - 1];
    }
    static double Clearance(double x, double y) {
        double best = 99;
        for (int dy = -20; dy <= 20; dy++) for (int dx = -20; dx <= 20; dx++)
            if (Occ(x + dx, y + dy)) best = Math.Min(best, Math.Sqrt(dx * dx + dy * dy));
        return best;
    }
}
'@

$report = $null
$svg = [SlamPortrait]::Generate((Resolve-Path $Avatar).Path, $Handle, [ref]$report)
[xml]$null = $svg
[IO.File]::WriteAllText($Out, $svg, (New-Object Text.UTF8Encoding $false))
"$report  size=$([math]::Round($svg.Length/1kb,1))KB -> $Out"
