// Nyx-Draw.exe: points things out on the screen for Nyx. Coordinates are physical pixels of
// the virtual desktop.
//   --overlay <file.json>   click-through drawing on top of every window
//   --clear                 removes the drawings
//   --find "name|other"     on-screen controls with that name (UI Automation), as JSON
//   --shot <file.png>       screenshot of the monitor in use, with its origin and scale
//   --window "title"        for --find/--shot: that window instead of the foreground one
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using System.Windows.Forms;

static class NyxDraw
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetWindowText(IntPtr window, StringBuilder text, int max);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetClassName(IntPtr window, StringBuilder text, int max);
    delegate bool EnumProc(IntPtr window, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc callback, IntPtr data);
    [DllImport("dwmapi.dll")]
    static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out int value, int size);

    const string ClosePrefix = @"Local\Nyx-Draw-";

    [STAThread]
    static int Main(string[] args)
    {
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }          // per monitor v2
        catch (EntryPointNotFoundException) { SetProcessDPIAware(); }
        var options = new Dictionary<string, string>();
        for (int i = 0; i < args.Length; i++)
            if (args[i].StartsWith("--"))
                options[args[i].Substring(2)] =
                    i + 1 < args.Length && !args[i + 1].StartsWith("--") ? args[++i] : "";
        try
        {
            string value;
            var window = options.TryGetValue("window", out value) ? ByTitle(value) : IntPtr.Zero;
            if (options.ContainsKey("clear")) Clear();
            else if (options.TryGetValue("overlay", out value)) Overlay.Run(value);
            else if (options.TryGetValue("find", out value)) Print(Find(value, window));
            else if (options.TryGetValue("shot", out value)) Print(Shot(value, window));
            else return 2;
            return 0;
        }
        catch (Exception error)
        {
            var result = new Dictionary<string, object>();
            result["error"] = error.Message;
            Print(result);
            return 1;
        }
    }

    // ASCII only, so the caller does not depend on the console code page.
    static void Print(object value)
    {
        var json = new JavaScriptSerializer().Serialize(value);
        var ascii = new StringBuilder();
        foreach (var c in json)
            if (c < 128) ascii.Append(c);
            else ascii.Append("\\u").Append(((int)c).ToString("x4"));
        using (var output = Console.OpenStandardOutput())
        {
            var bytes = Encoding.ASCII.GetBytes(ascii.ToString());
            output.Write(bytes, 0, bytes.Length);
        }
    }

    static void Clear()
    {
        var mine = Process.GetCurrentProcess();
        var waiting = new List<Process>();
        foreach (var process in Process.GetProcessesByName(mine.ProcessName))
        {
            if (process.Id == mine.Id) continue;
            EventWaitHandle close;
            if (!EventWaitHandle.TryOpenExisting(ClosePrefix + process.Id, out close)) continue;
            close.Set();
            close.Dispose();
            waiting.Add(process);
        }
        foreach (var process in waiting) process.WaitForExit(2000);
    }

    public static string CloseEventName()
    {
        return ClosePrefix + Process.GetCurrentProcess().Id;
    }

    // ---- windows ----------------------------------------------------------------------

    static string Title(IntPtr window)
    {
        var text = new StringBuilder(300);
        GetWindowText(window, text, text.Capacity);
        return text.ToString();
    }

    static string ClassName(IntPtr window)
    {
        var text = new StringBuilder(200);
        GetClassName(window, text, text.Capacity);
        return text.ToString();
    }

    // Visible top-level windows, front to back, without the ones Nyx itself put there.
    static List<IntPtr> Windows()
    {
        var ours = new List<uint>();
        foreach (var name in new[] { "Nyx-Draw", "Nyx-Face" })
            foreach (var process in Process.GetProcessesByName(name)) ours.Add((uint)process.Id);
        var list = new List<IntPtr>();
        EnumWindows(delegate(IntPtr window, IntPtr data)
        {
            uint pid;
            GetWindowThreadProcessId(window, out pid);
            int cloaked = 0;
            DwmGetWindowAttribute(window, 14, out cloaked, 4);
            if (IsWindowVisible(window) && !IsIconic(window) && cloaked == 0 && !ours.Contains(pid))
                list.Add(window);
            return true;
        }, IntPtr.Zero);
        return list;
    }

    static IntPtr ByTitle(string part)
    {
        foreach (var window in Windows())
            if (Title(window).IndexOf(part, StringComparison.OrdinalIgnoreCase) >= 0) return window;
        throw new InvalidOperationException("window not found: " + part);
    }

    // ---- screenshot -------------------------------------------------------------------

    static object Shot(string file, IntPtr window)
    {
        if (window == IntPtr.Zero) window = GetForegroundWindow();
        var screen = window == IntPtr.Zero ? Screen.PrimaryScreen : Screen.FromHandle(window);
        var area = screen.Bounds;
        double scale = Math.Max(1.0, Math.Max(area.Width, area.Height) / 1568.0);
        int width = (int)Math.Round(area.Width / scale);
        int height = (int)Math.Round(area.Height / scale);
        using (var full = new Bitmap(area.Width, area.Height, PixelFormat.Format24bppRgb))
        {
            using (var g = Graphics.FromImage(full))
                g.CopyFromScreen(area.Location, Point.Empty, area.Size);
            using (var small = new Bitmap(width, height, PixelFormat.Format24bppRgb))
            {
                using (var g = Graphics.FromImage(small))
                {
                    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                    g.DrawImage(full, 0, 0, width, height);
                }
                small.Save(file, ImageFormat.Png);
            }
        }
        var result = new Dictionary<string, object>();
        result["x"] = area.X;
        result["y"] = area.Y;
        result["width"] = width;
        result["height"] = height;
        result["scale"] = (double)area.Width / width;
        result["monitors"] = Screen.AllScreens.Length;
        result["window"] = Title(window);
        return result;
    }

    // ---- find -------------------------------------------------------------------------

    class Match
    {
        public int Score;
        public Dictionary<string, object> Data;
        public double Size;
    }

    static string Plain(string text)
    {
        var plain = new StringBuilder();
        foreach (var c in (text ?? "").Normalize(NormalizationForm.FormD))
        {
            if (CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark) continue;
            if (char.IsLetterOrDigit(c)) plain.Append(char.ToLowerInvariant(c));
            else if (plain.Length > 0 && plain[plain.Length - 1] != ' ') plain.Append(' ');
        }
        return plain.ToString().Trim();
    }

    static int Score(string name, string wanted)
    {
        if (name.Length == 0 || wanted.Length == 0) return 0;
        if (name == wanted) return 100;
        if (name.StartsWith(wanted + " ")) return 80;
        var padded = " " + name + " ";
        if (padded.Contains(" " + wanted + " ")) return 70;
        if (wanted.Length >= 4 && name.Contains(wanted)) return 50;
        foreach (var word in wanted.Split(' '))
            if (!padded.Contains(" " + word + " ")) return 0;
        return 40;
    }

    static object Find(string query, IntPtr window)
    {
        var wanted = new List<string>();
        foreach (var part in query.Split('|'))
            if (Plain(part).Length > 0) wanted.Add(Plain(part));
        var all = Windows();
        var front = window != IntPtr.Zero ? window : GetForegroundWindow();
        uint frontPid;
        GetWindowThreadProcessId(front, out frontPid);
        // First the window in use with its menus and popups, then the taskbar, then the rest.
        var groups = new[] { new List<IntPtr>(), new List<IntPtr>(), new List<IntPtr>() };
        foreach (var item in all)
        {
            uint pid;
            GetWindowThreadProcessId(item, out pid);
            var kind = ClassName(item);
            if (item == front || (window == IntPtr.Zero && pid == frontPid)) groups[0].Add(item);
            else if (kind.EndsWith("TrayWnd")) groups[1].Add(item);
            else groups[2].Add(item);
        }
        var matches = new List<Match>();
        var clock = Stopwatch.StartNew();
        for (int group = 0; group < groups.Length && matches.Count == 0; group++)
        {
            if (window != IntPtr.Zero && group > 0) break;
            // Browsers only build their accessibility tree after the first query: try twice.
            for (int attempt = 0; attempt < 2 && matches.Count == 0; attempt++)
            {
                if (attempt > 0) Thread.Sleep(600);
                foreach (var item in groups[group])
                {
                    if (clock.ElapsedMilliseconds > 12000) break;
                    Search(item, wanted, matches);
                }
                if (group > 0) break;
            }
        }
        matches.Sort(delegate(Match a, Match b)
        {
            return a.Score != b.Score ? b.Score - a.Score : a.Size.CompareTo(b.Size);
        });
        var list = new List<object>();
        for (int i = 0; i < matches.Count && i < 8; i++) list.Add(matches[i].Data);
        var result = new Dictionary<string, object>();
        result["window"] = Title(front);
        result["matches"] = list;
        return result;
    }

    static void Search(IntPtr window, List<string> wanted, List<Match> matches)
    {
        try
        {
            var cache = new CacheRequest();
            cache.Add(AutomationElement.NameProperty);
            cache.Add(AutomationElement.LocalizedControlTypeProperty);
            cache.Add(AutomationElement.BoundingRectangleProperty);
            cache.Add(AutomationElement.IsOffscreenProperty);
            AutomationElementCollection found;
            using (cache.Activate())
                found = AutomationElement.FromHandle(window).FindAll(
                    TreeScope.Subtree, System.Windows.Automation.Condition.TrueCondition);
            var seen = new Dictionary<string, bool>();
            var title = Title(window);
            foreach (AutomationElement element in found)
            {
                var info = element.Cached;
                if (info.IsOffscreen) continue;
                var box = info.BoundingRectangle;
                if (box.IsEmpty || box.Width < 3 || box.Height < 3) continue;
                var name = Plain(info.Name);
                int score = 0;
                foreach (var text in wanted) score = Math.Max(score, Score(name, text));
                if (score == 0) continue;
                var key = name + box;
                if (seen.ContainsKey(key)) continue;
                seen[key] = true;
                var data = new Dictionary<string, object>();
                var label = info.Name.Length > 80 ? info.Name.Substring(0, 80) : info.Name;
                data["name"] = label;
                data["type"] = info.LocalizedControlType;
                data["x"] = (int)box.X;
                data["y"] = (int)box.Y;
                data["w"] = (int)box.Width;
                data["h"] = (int)box.Height;
                data["window"] = title;
                matches.Add(new Match { Score = score, Data = data, Size = box.Width * box.Height });
            }
        }
        catch (ElementNotAvailableException) { }
        catch (COMException) { }
        catch (InvalidOperationException) { }
        catch (ArgumentException) { }
    }
}

// The drawing itself: one layered window, transparent to the mouse, that never takes focus.
class Overlay : Form
{
    [StructLayout(LayoutKind.Sequential)] struct Size32 { public int W, H; }
    [StructLayout(LayoutKind.Sequential)] struct Point32 { public int X, Y; }
    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    struct Blend { public byte Op, Flags, Alpha, Format; }
    [DllImport("user32.dll")]
    static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screen, ref Point32 position,
        ref Size32 size, IntPtr source, ref Point32 origin, int key, ref Blend blend, int flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr handle);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr handle);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);

    readonly List<IDictionary> shapes = new List<IDictionary>();
    readonly List<Rectangle> targets = new List<Rectangle>();
    Rectangle area;

    public static void Run(string file)
    {
        // A bad shape must end in silence, never in an error window on top of the user's work.
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
        var request = (IDictionary)new JavaScriptSerializer().DeserializeObject(
            File.ReadAllText(file, Encoding.UTF8));
        // screen.py leaves a temporary file behind for each drawing.
        if (Path.GetFileName(file).StartsWith("nyx-draw-")) File.Delete(file);
        var close = new EventWaitHandle(false, EventResetMode.ManualReset,
                                        NyxDraw.CloseEventName());
        var overlay = new Overlay();
        foreach (IDictionary shape in (IEnumerable)request["shapes"]) overlay.shapes.Add(shape);
        if (overlay.shapes.Count == 0) return;
        double seconds = Number(request, "seconds", 20);
        seconds = seconds <= 0 ? 600 : Math.Min(seconds, 600);
        var clock = Stopwatch.StartNew();
        var timer = new System.Windows.Forms.Timer();
        timer.Interval = 60;
        bool wasDown = true;
        double clickedAt = -1;
        timer.Tick += delegate
        {
            bool down = (GetAsyncKeyState(1) & 0x8000) != 0;
            // A click on the thing pointed at means it was found: the drawing has done its job.
            if (down && !wasDown && clickedAt < 0)
                foreach (var target in overlay.targets)
                    if (target.Contains(Cursor.Position)) clickedAt = clock.Elapsed.TotalSeconds;
            wasDown = down;
            if (close.WaitOne(0) || clock.Elapsed.TotalSeconds > seconds
                || (clickedAt >= 0 && clock.Elapsed.TotalSeconds > clickedAt + 0.4))
                Application.Exit();
        };
        timer.Start();
        overlay.Show();
        Application.Run();
        GC.KeepAlive(close);
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    protected override CreateParams CreateParams
    {
        get
        {
            var p = base.CreateParams;
            // layered, click-through, no taskbar button, topmost, never activated
            p.ExStyle |= 0x80000 | 0x20 | 0x80 | 0x8 | 0x08000000;
            return p;
        }
    }

    Overlay()
    {
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        ShowInTaskbar = false;
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        area = SystemInformation.VirtualScreen;
        using (var picture = new Bitmap(area.Width, area.Height, PixelFormat.Format32bppPArgb))
        {
            using (var g = Graphics.FromImage(picture))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = TextRenderingHint.AntiAlias;
                g.TranslateTransform(-area.X, -area.Y);
                foreach (var shape in shapes) Draw(g, shape);
            }
            Present(picture);
        }
    }

    void Present(Bitmap picture)
    {
        var screen = GetDC(IntPtr.Zero);
        var memory = CreateCompatibleDC(screen);
        var bitmap = picture.GetHbitmap(Color.FromArgb(0));
        var previous = SelectObject(memory, bitmap);
        var position = new Point32 { X = area.X, Y = area.Y };
        var size = new Size32 { W = area.Width, H = area.Height };
        var origin = new Point32();
        var blend = new Blend { Alpha = 255, Format = 1 };
        UpdateLayeredWindow(Handle, screen, ref position, ref size, memory, ref origin, 0,
                            ref blend, 2);
        SelectObject(memory, previous);
        DeleteObject(bitmap);
        DeleteDC(memory);
        ReleaseDC(IntPtr.Zero, screen);
    }

    static double Number(IDictionary shape, string key, double fallback)
    {
        return shape.Contains(key) && shape[key] != null
            ? Convert.ToDouble(shape[key], CultureInfo.InvariantCulture) : fallback;
    }

    static string Str(IDictionary shape, string key)
    {
        return shape.Contains(key) && shape[key] != null ? shape[key].ToString() : "";
    }

    static Color ColorOf(IDictionary shape)
    {
        var name = Str(shape, "color");
        if (name.Length == 0) return Color.FromArgb(255, 122, 0);       // Nyx orange
        try { return ColorTranslator.FromHtml(name); }
        catch (Exception) { return Color.FromArgb(255, 122, 0); }
    }

    static RectangleF Box(IDictionary shape)
    {
        return new RectangleF((float)Number(shape, "x", 0), (float)Number(shape, "y", 0),
                              (float)Number(shape, "w", 0), (float)Number(shape, "h", 0));
    }

    // Every stroke goes twice: a dark halo and then the colour, readable on any background.
    static void Stroke(Graphics g, GraphicsPath path, Color color, float width, bool arrow)
    {
        foreach (var layer in new[] { 0, 1 })
        {
            float extra = layer == 0 ? 4 : 0;
            using (var pen = new Pen(layer == 0 ? Color.FromArgb(190, 20, 20, 20) : color,
                                     width + extra))
            {
                pen.LineJoin = LineJoin.Round;
                pen.StartCap = pen.EndCap = LineCap.Round;
                g.DrawPath(pen, path);
            }
        }
        if (!arrow || path.PointCount < 2) return;
        var points = path.PathPoints;
        var tip = points[points.Length - 1];
        var from = points[points.Length - 2];
        double angle = Math.Atan2(tip.Y - from.Y, tip.X - from.X);
        float length = width * 4.5f;
        var head = new[]
        {
            new PointF(tip.X + (float)Math.Cos(angle) * width, tip.Y + (float)Math.Sin(angle) * width),
            new PointF(tip.X - (float)Math.Cos(angle - 0.5) * length,
                       tip.Y - (float)Math.Sin(angle - 0.5) * length),
            new PointF(tip.X - (float)Math.Cos(angle + 0.5) * length,
                       tip.Y - (float)Math.Sin(angle + 0.5) * length),
        };
        using (var halo = new Pen(Color.FromArgb(190, 20, 20, 20), 4))
        using (var fill = new SolidBrush(color))
        {
            halo.LineJoin = LineJoin.Round;
            g.DrawPolygon(halo, head);
            g.FillPolygon(fill, head);
        }
    }

    static void Label(Graphics g, string text, PointF at, float size, Color color, bool centered)
    {
        if (text.Length == 0) return;
        using (var font = new Font("Segoe UI", size, FontStyle.Bold, GraphicsUnit.Pixel))
        {
            var measure = g.MeasureString(text, font, 900);
            var place = centered
                ? new PointF(at.X - measure.Width / 2, at.Y - measure.Height / 2) : at;
            var screen = Screen.FromPoint(Point.Round(at)).Bounds;
            place.X = Math.Max(screen.Left + 8, Math.Min(place.X, screen.Right - measure.Width - 8));
            place.Y = Math.Max(screen.Top + 8, Math.Min(place.Y, screen.Bottom - measure.Height - 8));
            using (var back = new SolidBrush(Color.FromArgb(225, 24, 24, 28)))
                g.FillRectangle(back, place.X - 8, place.Y - 4, measure.Width + 16,
                                measure.Height + 8);
            using (var brush = new SolidBrush(color))
                g.DrawString(text, font, brush, new RectangleF(place, measure));
        }
    }

    void Draw(Graphics g, IDictionary shape)
    {
        var type = Str(shape, "type");
        var color = ColorOf(shape);
        float width = (float)Math.Max(2, Math.Min(40, Number(shape, "width", 6)));
        if (type == "text")
        {
            Label(g, Str(shape, "text"),
                  new PointF((float)Number(shape, "x", 0), (float)Number(shape, "y", 0)),
                  (float)Math.Max(12, Math.Min(200, Number(shape, "size", 30))), color, false);
            return;
        }
        if (type == "highlight") { Highlight(g, shape, color, width); return; }
        using (var path = new GraphicsPath())
        {
            if (type == "rect") path.AddRectangle(Box(shape));
            else if (type == "ellipse") path.AddEllipse(Box(shape));
            else if (type == "line" || type == "arrow")
                path.AddLine((float)Number(shape, "x1", 0), (float)Number(shape, "y1", 0),
                             (float)Number(shape, "x2", 0), (float)Number(shape, "y2", 0));
            else if (type == "path")
            {
                var points = new List<PointF>();
                foreach (IList pair in (IEnumerable)shape["points"])
                    points.Add(new PointF(Convert.ToSingle(pair[0]), Convert.ToSingle(pair[1])));
                if (points.Count < 2) return;
                path.AddLines(points.ToArray());
            }
            else return;
            Stroke(g, path, color, width, type == "arrow");
        }
    }

    // Circles one control and points an arrow at it, coming from the side with more room.
    void Highlight(Graphics g, IDictionary shape, Color color, float width)
    {
        var box = Box(shape);
        targets.Add(Rectangle.Round(box));
        var center = new PointF(box.X + box.Width / 2, box.Y + box.Height / 2);
        bool round = box.Width < box.Height * 3;
        var ring = box;
        ring.Inflate(round ? box.Width * 0.22f + 12 : 18, round ? box.Height * 0.22f + 12 : 14);
        using (var path = new GraphicsPath())
        {
            if (round) path.AddEllipse(ring);
            else
            {
                float d = Math.Min(36, ring.Height);
                path.AddArc(ring.X, ring.Y, d, d, 180, 90);
                path.AddArc(ring.Right - d, ring.Y, d, d, 270, 90);
                path.AddArc(ring.Right - d, ring.Bottom - d, d, d, 0, 90);
                path.AddArc(ring.X, ring.Bottom - d, d, d, 90, 90);
                path.CloseFigure();
            }
            Stroke(g, path, color, width, false);
        }
        var screen = Screen.FromPoint(Point.Round(center)).Bounds;
        double dx = screen.Left + screen.Width / 2.0 - center.X;
        double dy = screen.Top + screen.Height / 2.0 - center.Y;
        double far = Math.Sqrt(dx * dx + dy * dy);
        if (far < 40) { dx = -0.6; dy = 0.8; } else { dx /= far; dy /= far; }
        // Never too flat nor too steep, so the arrow reads as an arrow.
        dx = (dx < 0 ? -1 : 1) * Math.Max(0.5, Math.Abs(dx));
        dy = (dy < 0 ? -1 : 1) * Math.Max(0.5, Math.Abs(dy));
        far = Math.Sqrt(dx * dx + dy * dy);
        dx /= far;
        dy /= far;
        double edge = 1 / Math.Sqrt(Math.Pow(dx / (ring.Width / 2), 2)
                                    + Math.Pow(dy / (ring.Height / 2), 2));
        var tip = new PointF((float)(center.X + dx * (edge + 14)),
                             (float)(center.Y + dy * (edge + 14)));
        var tail = new PointF((float)(tip.X + dx * 170), (float)(tip.Y + dy * 170));
        using (var path = new GraphicsPath())
        {
            path.AddLine(tail, tip);
            Stroke(g, path, color, width + 3, true);
        }
        var text = Str(shape, "label");
        Label(g, text, new PointF((float)(tail.X + dx * 20), (float)(tail.Y + dy * 34)), 28,
              color, true);
    }
}
