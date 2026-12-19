// The face of Nyx: one leopard eye made of light. A molten iris of glowing filaments, machined with
// engraved rings and a data band, a blade-thin slit, one sharp lid line and the leopard's tear mark
// drawn as a circuit. A living aura surrounds it: while she talks the eye stays still and the aura
// moves with the voice. `pulse` heats the iris itself (waking up, listening, the logo).
// The iris is computed pixel by pixel for the size it is shown at, so it is sharp at any size.
// Coordinates are logical units around the centre of the iris (the eye is about 150 x 70).
// Compiled with the C# 5 compiler that ships with Windows: no newer syntax here.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

class LeopardEye : IDisposable
{
    public const float R = 32f;                                 // iris radius
    static readonly Color Ink = Color.FromArgb(7, 8, 14);       // lids and pupil
    static readonly Color Amber = Color.FromArgb(255, 160, 40);
    static readonly Color Orange = Color.FromArgb(242, 140, 40);
    static readonly Color Cream = Color.FromArgb(240, 243, 250);

    Bitmap calm, hot;                                           // the iris at rest and at the peak of a pulse
    float builtAt;

    public void Dispose()
    {
        if (calm != null) calm.Dispose();
        if (hot != null) hot.Dispose();
        calm = hot = null;
    }

    // ---- geometry -------------------------------------------------------------------------------

    static readonly PointF Inner = new PointF(-55, 9);
    static readonly PointF Outer = new PointF(57, -10);

    static float Lerp(float a, float b, float t) { return a + (b - a) * t; }
    static PointF Lerp(PointF a, PointF b, float t) { return new PointF(Lerp(a.X, b.X, t), Lerp(a.Y, b.Y, t)); }

    // Upper and lower lid as cubic curves from the inner to the outer corner; open 0..1.
    // Closed, both lids meet on the same low curve, like a sleeping cat.
    static PointF[] TopCurve(float open)
    {
        return new[] { Inner, Lerp(new PointF(-28, 17), new PointF(-30, -27), open),
                       Lerp(new PointF(22, 12), new PointF(16, -39), open), Outer };
    }
    static PointF[] BottomCurve(float open)
    {
        return new[] { Inner, Lerp(new PointF(-28, 17), new PointF(-22, 39), open),
                       Lerp(new PointF(22, 12), new PointF(32, 28), open), Outer };
    }

    static PointF Bezier(PointF[] c, float t)
    {
        float u = 1 - t;
        return new PointF(u * u * u * c[0].X + 3 * u * u * t * c[1].X + 3 * u * t * t * c[2].X + t * t * t * c[3].X,
                          u * u * u * c[0].Y + 3 * u * u * t * c[1].Y + 3 * u * t * t * c[2].Y + t * t * t * c[3].Y);
    }

    static GraphicsPath Almond(float open)
    {
        var top = TopCurve(open);
        var bottom = BottomCurve(open);
        var p = new GraphicsPath();
        p.AddBezier(top[0], top[1], top[2], top[3]);
        p.AddBezier(bottom[3], bottom[2], bottom[1], bottom[0]);
        p.CloseFigure();
        return p;
    }

    // A tapered stroke along a curve: zero at both ends, `width` at its thickest, grown to one side.
    static PointF[] Blade(PointF[] c, float width, float side, float peak)
    {
        const int n = 48;
        var outer = new PointF[n + 1];
        var inner = new PointF[n + 1];
        for (int i = 0; i <= n; i++)
        {
            float t = i / (float)n;
            var a = Bezier(c, Math.Max(0, t - 0.01f));
            var b = Bezier(c, Math.Min(1, t + 0.01f));
            float dx = b.X - a.X, dy = b.Y - a.Y, len = (float)Math.Sqrt(dx * dx + dy * dy);
            float nx = dy / len, ny = -dx / len;                         // left of the direction of travel
            float k = t < peak ? t / peak : (1 - t) / (1 - peak);
            float w = width * (float)Math.Pow(Math.Sin(k * Math.PI / 2), 0.8);
            var p = Bezier(c, t);
            outer[i] = new PointF(p.X + nx * w * side, p.Y + ny * w * side);
            inner[i] = new PointF(p.X - nx * w * 0.18f * side, p.Y - ny * w * 0.18f * side);
        }
        var all = new PointF[2 * n + 2];
        for (int i = 0; i <= n; i++) { all[i] = outer[i]; all[2 * n + 1 - i] = inner[i]; }
        return all;
    }

    // The flick past the outer corner: it grows out of the top edge of the lid blade.
    static PointF[] Flick(PointF[] top, float open)
    {
        var edge = Blade(top, 3.2f, 1, 0.6f)[43];                        // a point on the blade's top edge
        var tip = new PointF(Outer.X + 17, Outer.Y - 8 + 6 * (1 - open));
        return new[] { edge, tip, new PointF(Outer.X - 1, Outer.Y + 0.8f) };
    }

    // The slit: two arcs meeting in sharp points, `width` across at the middle.
    static GraphicsPath Slit(float width, float half)
    {
        var p = new GraphicsPath();
        const int n = 24;
        var pts = new PointF[2 * n];
        for (int i = 0; i < n; i++)
        {
            float y = -half + 2 * half * i / (n - 1f);
            float x = width / 2 * (float)Math.Pow(1 - (y / half) * (y / half), 0.75);
            pts[i] = new PointF(x, y);
            pts[2 * n - 1 - i] = new PointF(-x, y);
        }
        p.AddPolygon(pts);
        return p;
    }

    // ---- the iris, pixel by pixel ---------------------------------------------------------------

    static float Hash(int i, int seed)
    {
        unchecked
        {
            uint h = (uint)i * 374761393u + (uint)seed * 668265263u;
            h = (h ^ (h >> 13)) * 1274126177u;
            h ^= h >> 16;
            return (h & 0xFFFFFF) / 16777215f;
        }
    }

    // Smooth 1-D value noise that wraps every `period` units.
    static float Noise(float x, int period, int seed)
    {
        int i = (int)Math.Floor(x);
        float f = x - i;
        f = f * f * (3 - 2 * f);
        int a = ((i % period) + period) % period, b = (a + 1) % period;
        return Lerp(Hash(a, seed), Hash(b, seed), f);
    }

    static float Smooth(float e0, float e1, float x)
    {
        float t = Math.Max(0, Math.Min(1, (x - e0) / (e1 - e0)));
        return t * t * (3 - 2 * t);
    }

    // Heat ramp: every colour of the iris comes from one ember-to-white scale.
    static readonly float[] HeatAt = { 0f, 0.18f, 0.4f, 0.62f, 0.84f, 1.05f, 1.35f };
    static readonly int[,] HeatRgb =
    {
        { 14, 6, 6 }, { 74, 22, 6 }, { 168, 62, 8 }, { 238, 120, 22 }, { 255, 172, 52 }, { 255, 218, 128 }, { 255, 248, 222 },
    };
    static void Heat(float v, out float r, out float g, out float b)
    {
        if (v <= HeatAt[0]) { r = HeatRgb[0, 0]; g = HeatRgb[0, 1]; b = HeatRgb[0, 2]; return; }
        for (int i = 1; i < HeatAt.Length; i++)
            if (v <= HeatAt[i])
            {
                float t = (v - HeatAt[i - 1]) / (HeatAt[i] - HeatAt[i - 1]);
                r = Lerp(HeatRgb[i - 1, 0], HeatRgb[i, 0], t);
                g = Lerp(HeatRgb[i - 1, 1], HeatRgb[i, 1], t);
                b = Lerp(HeatRgb[i - 1, 2], HeatRgb[i, 2], t);
                return;
            }
        int last = HeatAt.Length - 1;
        r = HeatRgb[last, 0]; g = HeatRgb[last, 1]; b = HeatRgb[last, 2];
    }

    // Brightness of the iris at radius rho (0 centre, 1 rim) and turn u (0..1).
    static float Field(float rho, float u, float heat)
    {
        if (rho > 1) return -1;
        float warp = 1.6f * Noise(rho * 5f, 1000, 3) + 0.5f * Noise(rho * 13f, 1000, 4);
        float fine = Noise(u * 260 + warp * 2.2f, 260, 1);
        float coarse = Noise(u * 96 + warp, 96, 2);
        float crypt = Noise(u * 34 + rho * 1.5f, 34, 5);
        float fibers = 0.55f * (float)Math.Pow(fine, 2.4) + 0.45f * (float)Math.Pow(coarse, 1.6);
        fibers *= 0.55f + 0.6f * crypt;

        // The collarette: a jagged hot ring around the pupil.
        float collar = 0.34f + 0.05f * Noise(u * 22, 22, 6) + 0.02f * Noise(u * 70, 70, 7);
        float v;
        if (rho < collar)
            v = 0.62f + 0.5f * fibers + 0.18f * Smooth(0.12f, collar, rho);
        else
        {
            float mid = 1 - Smooth(collar, 0.92f, rho);
            v = 0.42f + 0.62f * fibers * (0.5f + 0.5f * mid) + 0.22f * mid;
            v += 0.3f * (1 - Smooth(0, 0.03f, rho - collar));          // the bright edge of the collarette
        }
        v *= 1 - 0.85f * Smooth(0.82f, 0.96f, rho);                       // dark limbal ring

        // Machined details: hairline rings, a segmented data band and the rim.
        v += 0.16f * (1 - Smooth(0, 0.006f, Math.Abs(rho - 0.61f)));
        float band = Math.Abs(rho - 0.885f);
        if (band < 0.018f)
        {
            float s = u * 90;
            int seg = (int)Math.Floor(s);
            if (Hash(seg, 9) > 0.3f && s - seg < 0.72f) v += 0.32f * (1 - Smooth(0.012f, 0.018f, band));
        }
        v += 0.75f * (1 - Smooth(0, 0.012f, Math.Abs(rho - 0.972f)));
        v = v * (1 + 0.32f * heat) + 0.12f * heat * (1 - Smooth(0.2f, 0.7f, rho));
        return v;
    }

    static Bitmap BuildIris(float scale, float heat)
    {
        int size = (int)Math.Ceiling(2 * R * scale) + 2;
        var bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb);
        var data = bmp.LockBits(new Rectangle(0, 0, size, size), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
        var row = new int[size];
        float c = size / 2f, inv = 1f / (R * scale);
        const int ss = 3;                                                 // 3 x 3 samples per pixel
        for (int y = 0; y < size; y++)
        {
            for (int x = 0; x < size; x++)
            {
                float sr = 0, sg = 0, sb = 0, sa = 0;
                for (int j = 0; j < ss; j++)
                    for (int i = 0; i < ss; i++)
                    {
                        float px = (x + (i + 0.5f) / ss - c) * inv, py = (y + (j + 0.5f) / ss - c) * inv;
                        float rho = (float)Math.Sqrt(px * px + py * py);
                        float v = Field(rho, (float)(Math.Atan2(py, px) / (2 * Math.PI) + 0.5), heat);
                        if (v < 0) continue;
                        float r, g, b;
                        Heat(v, out r, out g, out b);
                        sr += r; sg += g; sb += b; sa += 1;
                    }
                if (sa == 0) { row[x] = 0; continue; }
                int a = (int)(255 * sa / (ss * ss));
                row[x] = (a << 24) | ((int)(sr / sa) << 16) | ((int)(sg / sa) << 8) | (int)(sb / sa);
            }
            System.Runtime.InteropServices.Marshal.Copy(row, 0, data.Scan0 + y * data.Stride, size);
        }
        bmp.UnlockBits(data);

        // Circuit filaments: a few fibers end in a straight trace and a node, like etched wiring.
        using (var g = Graphics.FromImage(bmp))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TranslateTransform(c, c);
            g.ScaleTransform(scale, scale);
            int[] at = { 18, 61, 104, 148, 197, 236, 282, 326 };
            for (int i = 0; i < at.Length; i++)
            {
                double a = at[i] * Math.PI / 180, b = a + (i % 2 == 0 ? 0.09 : -0.09);
                float r0 = R * 0.47f, r1 = R * 0.62f, r2 = R * (0.74f + 0.04f * (i % 3));
                var p0 = new PointF((float)Math.Cos(a) * r0, (float)Math.Sin(a) * r0);
                var p1 = new PointF((float)Math.Cos(a) * r1, (float)Math.Sin(a) * r1);
                var p2 = new PointF((float)Math.Cos(b) * r2, (float)Math.Sin(b) * r2);
                using (var pen = new Pen(Color.FromArgb(110 + (int)(90 * heat), 255, 236, 180), 0.35f))
                    g.DrawLines(pen, new[] { p0, p1, p2 });
                using (var dot = new SolidBrush(Color.FromArgb(230, 255, 240, 200)))
                    g.FillEllipse(dot, p2.X - 0.6f, p2.Y - 0.6f, 1.2f, 1.2f);
            }
        }
        return bmp;
    }

    void Build(float scale)
    {
        Dispose();
        builtAt = scale;
        calm = BuildIris(scale, 0f);
        hot = BuildIris(scale, 1f);
    }

    // ---- drawing --------------------------------------------------------------------------------

    static void Glow(Graphics g, float x, float y, float rx, float ry, Color c, int alpha)
    {
        if (alpha <= 0 || rx <= 0 || ry <= 0) return;
        using (var p = new GraphicsPath())
        {
            p.AddEllipse(x - rx, y - ry, rx * 2, ry * 2);
            using (var b = new PathGradientBrush(p))
            {
                b.CenterColor = Color.FromArgb(Math.Min(255, alpha), c);
                b.SurroundColors = new[] { Color.FromArgb(0, c) };
                g.FillPath(b, p);
            }
        }
    }

    static Color Mix(Color a, Color b, float t)
    {
        return Color.FromArgb((int)Lerp(a.R, b.R, t), (int)Lerp(a.G, b.G, t), (int)Lerp(a.B, b.B, t));
    }

    // Draws an iris bitmap (built at builtAt pixels per unit) centred on the origin, faded by alpha.
    void Image(Graphics g, Bitmap bmp, float alpha)
    {
        if (alpha >= 0.995f) { g.DrawImage(bmp, Rect(bmp)); return; }
        if (alpha <= 0.005f) return;
        var m = new ColorMatrix { Matrix33 = alpha };
        using (var ia = new ImageAttributes())
        {
            ia.SetColorMatrix(m);
            var r = Rect(bmp);
            g.DrawImage(bmp, new[] { new PointF(r.Left, r.Top), new PointF(r.Right, r.Top), new PointF(r.Left, r.Bottom) },
                        new RectangleF(0, 0, bmp.Width, bmp.Height), GraphicsUnit.Pixel, ia);
        }
    }

    RectangleF Rect(Bitmap bmp)
    {
        float half = bmp.Width / builtAt / 2;
        return new RectangleF(-half, -half, half * 2, half * 2);
    }

    // The aura: a holographic instrument around the eye. A ring of fine bars, like a circular spectrum,
    // flows with the voice between segmented arcs that turn slowly in opposite directions.
    // `speech` 0..1 raises the bars; `strength` fades the whole thing. Nothing here blinks or jumps.
    static void Aura(Graphics g, Color tint, float speech, float strength, double flow)
    {
        var inner = Mix(Amber, tint, 0.25f);
        var outer = Mix(Amber, tint, 0.8f);
        Glow(g, 0, 0, 66 + 5 * speech, 62 + 5 * speech, inner, (int)(strength * (45 + 45 * speech)));

        const int bars = 80;
        const float foot = 52f;
        using (var low = new Pen(Color.FromArgb((int)(strength * 120), inner), 1.3f))
        using (var high = new Pen(Color.FromArgb((int)(strength * (60 + 150 * speech)), outer), 1.3f))
            for (int i = 0; i < bars; i++)
            {
                double a = (i + 0.5) * 2 * Math.PI / bars - Math.PI / 2;
                double m = Math.Abs(Math.Atan2(Math.Cos(a), -Math.Sin(a)));       // 0 top .. pi bottom: mirrored
                double w = 0.5 + 0.28 * Math.Sin(4 * m - 1.6 * flow) + 0.22 * Math.Sin(9 * m + 1.1 * flow);
                float tall = 1.6f + (1.2f + 10.5f * speech) * (float)(w * w);
                float c = (float)Math.Cos(a), n = (float)Math.Sin(a), mid = foot + Math.Min(tall, 3.2f);
                g.DrawLine(low, c * foot, n * foot, c * mid, n * mid);
                if (tall > 3.2f) g.DrawLine(high, c * (mid + 0.7f), n * (mid + 0.7f), c * (foot + tall + 0.7f), n * (foot + tall + 0.7f));
            }

        using (var hair = new Pen(Color.FromArgb((int)(strength * 90), inner), 0.6f))
            g.DrawEllipse(hair, -50, -50, 100, 100);
        Arcs(g, 48f, 3, 62, (float)(flow * 14 % 360), 1.8f, Color.FromArgb((int)(strength * (110 + 60 * speech)), inner), 0);
        Arcs(g, 67.5f, 2, 104, (float)(-flow * 9 % 360), 0.9f, Color.FromArgb((int)(strength * (90 + 90 * speech)), outer), 1.7f);
    }

    // `count` equal arcs of `sweep` degrees; node > 0 ends each one in a small dot, like a circuit trace.
    static void Arcs(Graphics g, float r, int count, float sweep, float turn, float width, Color color, float node)
    {
        using (var pen = new Pen(color, width))
        using (var dot = new SolidBrush(color))
            for (int i = 0; i < count; i++)
            {
                float start = turn + i * 360f / count;
                g.DrawArc(pen, -r, -r, 2 * r, 2 * r, start, sweep);
                if (node <= 0) continue;
                double a = (start + sweep) * Math.PI / 180;
                g.FillEllipse(dot, (float)Math.Cos(a) * r - node, (float)Math.Sin(a) * r - node, 2 * node, 2 * node);
            }
    }

    // scale = pixels per unit; open 0..1; pulse 0..1 heats the eye; look -1..1; tint = colour of the state;
    // speech 0..1, aura 0..1 (0: no aura) and flow (its own clock) belong to the aura alone.
    public void Draw(Graphics g, float scale, float cx, float cy, float open, float pulse, float lookX, float lookY,
                     Color tint, double t, float speech = 0, float aura = 0, double flow = 0)
    {
        float sharp = scale * 1.12f;                                     // room for the pulse to grow
        if (calm == null || Math.Abs(sharp - builtAt) > 0.01f) Build(sharp);
        pulse = Math.Max(0, Math.Min(1, pulse));
        open = Math.Max(0, Math.Min(1, open));
        var saved = g.Save();
        g.TranslateTransform(cx, cy);
        g.InterpolationMode = InterpolationMode.HighQualityBilinear;
        var edge = Mix(Amber, tint, 0.55f);                              // lit edges take the state's colour

        // Light spilling from the eye and the state's aura.
        Glow(g, 0, 0, 86, 58, tint, (int)(40 + 60 * pulse));
        Glow(g, 0, 0, 70 + 12 * pulse, 34 + 10 * pulse, Amber, (int)((30 + 150 * pulse) * (0.25f + 0.75f * open)));
        if (open < 0.3f)                                                 // asleep: embers breathe under the lid
            Glow(g, 0, 10, 46, 12, Amber, (int)((1 - open / 0.3f) * (34 + 26 * Math.Sin(t * 1.4))));

        if (aura > 0.01f) Aura(g, tint, Math.Max(0, Math.Min(1, speech)), Math.Min(1, aura), flow);

        // The instrument ring: four hairline arcs and ticks turning slowly, faster with the pulse.
        float turn = (float)(t * (8 + 50 * pulse) % 360);
        using (var pen = new Pen(Color.FromArgb((int)(70 + 110 * pulse), edge), 0.6f))
        {
            for (int i = 0; i < 4; i++) g.DrawArc(pen, -44, -44, 88, 88, turn + i * 90 + 12, 48);
            for (int i = 0; i < 4; i++)
            {
                double a = (turn + i * 90) * Math.PI / 180;
                g.DrawLine(pen, (float)Math.Cos(a) * 41, (float)Math.Sin(a) * 41, (float)Math.Cos(a) * 47, (float)Math.Sin(a) * 47);
            }
        }

        // Pulse: rings of light leave the iris with each syllable.
        if (pulse > 0.02f)
            for (int i = 0; i < 3; i++)
            {
                double q = (t * 1.4 + i / 3.0) % 1.0;
                float r = R + 4 + (float)q * 34;
                using (var pen = new Pen(Color.FromArgb((int)(245 * (1 - q) * pulse), edge), 2f - 1.4f * (float)q))
                    g.DrawEllipse(pen, -r, -r, 2 * r, 2 * r);
            }

        var top = TopCurve(open);
        var bottom = BottomCurve(open);
        using (var almond = Almond(open))
        {
            if (open > 0.02f)
            {
                var inside = g.Save();
                g.SetClip(almond, CombineMode.Intersect);
                using (var b = new SolidBrush(Color.FromArgb(10, 9, 14))) g.FillPath(b, almond);
                g.TranslateTransform(lookX * 6, lookY * 3);
                float grow = 1 + 0.06f * pulse;
                g.ScaleTransform(grow, grow);
                Glow(g, 0, 0, R * 1.5f, R * 1.5f, Amber, (int)(70 + 90 * pulse));
                Image(g, calm, 1f);
                Image(g, hot, pulse);

                // A scanning arc rides the data band.
                using (var pen = new Pen(Color.FromArgb((int)(150 + 100 * pulse), 255, 246, 222), 0.9f))
                    g.DrawArc(pen, -R * 0.885f, -R * 0.885f, R * 1.77f, R * 1.77f, (float)(t * 40 % 360), 28 + 40 * pulse);

                // The slit opens with each syllable; its rim is the hottest light in the eye.
                float width = 3.4f + 6f * pulse + 0.5f * (float)Math.Sin(t * 1.1);
                using (var p = Slit(width + 3.2f, R * 0.98f))
                using (var b = new SolidBrush(Color.FromArgb((int)(130 + 120 * pulse), 255, 236, 170)))
                    g.FillPath(b, p);
                using (var p = Slit(width, R * 0.95f))
                using (var b = new SolidBrush(Ink))
                    g.FillPath(b, p);
                g.Restore(inside);

                // The upper lid shades the top of the iris.
                var shade = g.Save();
                g.SetClip(almond, CombineMode.Intersect);
                using (var p = new GraphicsPath())
                {
                    p.AddBezier(top[0], top[1], top[2], top[3]);
                    for (int i = 0; i < 10; i++)
                        using (var pen = new Pen(Color.FromArgb(22, 0, 0, 0), 2 + i * 2.2f)) g.DrawPath(pen, p);
                }
                // A hard catchlight, like a window in a lens.
                if (open > 0.4f)
                    using (var b = new SolidBrush(Color.FromArgb(225, Cream)))
                    {
                        float x = -14 + lookX * 4, y = -15 + lookY * 2;
                        g.FillPolygon(b, new[] { new PointF(x, y), new PointF(x + 7, y - 1.4f), new PointF(x + 6.4f, y + 1.4f), new PointF(x - 0.6f, y + 2.8f) });
                        g.FillEllipse(b, x + 8.6f, y - 2.2f, 1.6f, 1.6f);
                    }
                g.Restore(shade);
            }

            // Lit seams along both lids: the cutting edge of the eye.
            using (var pen = new Pen(Color.FromArgb((int)(120 + 120 * Math.Max(pulse, 0.3f)), edge), 0.8f))
            {
                g.DrawBezier(pen, top[0], top[1], top[2], top[3]);
                if (open > 0.05f) g.DrawBezier(pen, bottom[0], bottom[1], bottom[2], bottom[3]);
            }
        }

        // The upper lid: a blade that runs past the outer corner into a sharp flick.
        using (var b = new SolidBrush(Ink))
        {
            g.FillPolygon(b, Blade(top, 3.2f, 1, 0.6f));
            if (open > 0.05f) g.FillPolygon(b, Blade(new[] { bottom[0], bottom[1], bottom[2], bottom[3] }, 1.8f, -1, 0.4f));
            g.FillPolygon(b, Flick(top, open));
            // inner corner: the notch that dips toward the nose
            g.FillPolygon(b, new[] { new PointF(Inner.X + 9, Inner.Y - 1), new PointF(Inner.X - 5, Inner.Y + 9), new PointF(Inner.X + 6, Inner.Y + 4) });
        }
        using (var pen = new Pen(Color.FromArgb((int)(110 + 120 * pulse), edge), 0.6f))
        {
            var blade = Blade(top, 3.2f, 1, 0.6f);
            var line = new PointF[16];
            for (int i = 0; i < 15; i++) line[i] = blade[29 + i];
            line[15] = Flick(top, open)[1];
            g.DrawLines(pen, line);
        }

        // The leopard's tear mark, drawn as a circuit trace with a spark running down it.
        var tear = new[] { new PointF(Inner.X - 5, Inner.Y + 9), new PointF(Inner.X - 8, Inner.Y + 14),
                           new PointF(Inner.X - 8, Inner.Y + 27), new PointF(Inner.X - 3, Inner.Y + 32) };
        using (var pen = new Pen(Color.FromArgb((int)(150 + 90 * pulse), edge), 1.1f) { LineJoin = LineJoin.Miter })
            g.DrawLines(pen, tear);
        var end = tear[tear.Length - 1];
        using (var pen = new Pen(Color.FromArgb(220, edge), 0.9f))
            g.DrawEllipse(pen, end.X - 2, end.Y - 2, 4, 4);
        double run = (t * (0.5 + 1.5 * pulse)) % 1.0;
        var spark = Along(tear, (float)run);
        Glow(g, spark.X, spark.Y, 4.5f, 4.5f, edge, (int)(200 * Math.Sin(run * Math.PI)));
        using (var b = new SolidBrush(Color.FromArgb((int)(255 * Math.Sin(run * Math.PI)), Cream)))
            g.FillEllipse(b, spark.X - 0.9f, spark.Y - 0.9f, 1.8f, 1.8f);

        g.Restore(saved);
    }

    static PointF Along(PointF[] pts, float p)
    {
        float total = 0;
        for (int i = 1; i < pts.Length; i++) total += Dist(pts[i - 1], pts[i]);
        float left = p * total;
        for (int i = 1; i < pts.Length; i++)
        {
            float d = Dist(pts[i - 1], pts[i]);
            if (left <= d) return Lerp(pts[i - 1], pts[i], d == 0 ? 0 : left / d);
            left -= d;
        }
        return pts[pts.Length - 1];
    }
    static float Dist(PointF a, PointF b)
    {
        return (float)Math.Sqrt((b.X - a.X) * (b.X - a.X) + (b.Y - a.Y) * (b.Y - a.Y));
    }
}

// The logo: the same eye on the navy card with the orange rim.
static class LogoArt
{
    static readonly Color Navy = Color.FromArgb(16, 22, 36);
    static readonly Color Orange = Color.FromArgb(242, 140, 40);

    static GraphicsPath Card(float x, float y, float side, float radius)
    {
        var p = new GraphicsPath();
        float d = radius * 2;
        p.AddArc(x, y, d, d, 180, 90);
        p.AddArc(x + side - d, y, d, d, 270, 90);
        p.AddArc(x + side - d, y + side - d, d, d, 0, 90);
        p.AddArc(x, y + side - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    public static void Draw(Graphics g, LeopardEye eye, float size, bool name, float open, float pulse,
                            float look, double t)
    {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        float rim = Math.Max(1f, size * 0.022f);
        using (var card = Card(rim / 2, rim / 2, size - rim, size * 0.16f))
        {
            using (var b = new LinearGradientBrush(new RectangleF(0, 0, size, size), Navy, Color.FromArgb(28, 38, 60), 90f))
                g.FillPath(b, card);
            var saved = g.Save();
            g.SetClip(card);
            // Small icons crop in on the iris so it still reads at 16 px.
            float span = name ? 176f : (size <= 32 ? 92f : (size <= 64 ? 124f : 150f));
            float scale = size / span;
            g.ScaleTransform(scale, scale);
            float cx = span / 2 + (size <= 32 ? 3 : 0), cy = span * (name ? 0.4f : 0.5f);
            eye.Draw(g, scale, cx, cy, open, pulse, look, 0, Orange, t);
            g.Restore(saved);
            if (name)
                using (var font = new Font("Segoe UI", size * 0.14f, FontStyle.Bold, GraphicsUnit.Pixel))
                using (var orange = new SolidBrush(Orange))
                using (var cream = new SolidBrush(Color.FromArgb(240, 243, 250)))
                {
                    var f = StringFormat.GenericTypographic;
                    float ny = g.MeasureString("NY", font, 9999, f).Width, x = g.MeasureString("X", font, 9999, f).Width;
                    float left = (size - ny - x) / 2, top = size * 0.74f;
                    g.DrawString("NY", font, orange, left, top, f);
                    g.DrawString("X", font, cream, left + ny, top, f);
                }
            using (var pen = new Pen(Orange, rim)) g.DrawPath(pen, card);
        }
    }

    public static void Export(string folder)
    {
        System.IO.Directory.CreateDirectory(folder);
        foreach (int size in new[] { 1024, 256, 128, 64, 48, 32, 24, 16 })
            using (var eye = new LeopardEye())
            using (var bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb))
            using (var g = Graphics.FromImage(bmp))
            {
                Draw(g, eye, size, size >= 128, 1f, 0.35f, 0f, 0.4);
                bmp.Save(System.IO.Path.Combine(folder, size == 1024 ? "logo.png" : size + ".png"), ImageFormat.Png);
            }
    }
}
