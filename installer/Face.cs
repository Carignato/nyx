// Nyx-Face.exe: a small animated face that stays on top of the desktop and shows
// what Nyx is doing (sleeping, listening, thinking, working, talking).
// It reads one word from %LOCALAPPDATA%\Nyx\state.txt, written by state.py.
// Compiled with the C# 5 compiler that ships with Windows: no newer syntax here.
//
//   Nyx-Face.exe [--pai PID] [--pos X,Y] [--demo] [--capturar PASTA]
//     --pai PID       exit when that process (nyx.py) exits
//     --pos X,Y       open at this screen position (tests)
//     --demo          cycle through every state, ignoring the state file
//     --capturar DIR  save one PNG per state and exit (no window)
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Programa
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        string pasta = null, pos = null;
        int pai = 0;
        bool demo = false;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--capturar" && i + 1 < args.Length) pasta = args[++i];
            else if (args[i] == "--olhos" && i + 1 < args.Length) { Cena.CapturarOlhos(args[++i]); return 0; }
            else if (args[i] == "--pai" && i + 1 < args.Length) int.TryParse(args[++i], out pai);
            else if (args[i] == "--pos" && i + 1 < args.Length) pos = args[++i];
            else if (args[i] == "--demo") demo = true;
        }
        if (pasta != null) { Cena.Capturar(pasta); return 0; }

        // One face at a time (a second run from the Start menu just does nothing).
        bool novo;
        // The name depends on the data folder, so a test run (own LOCALAPPDATA) never meets the real face.
        var dono = (Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "").ToLowerInvariant().GetHashCode();
        using (var trava = new Mutex(true, "Local\\NyxCarinha" + (demo ? "Demo" : "") + Math.Abs(dono).ToString("x"), out novo))
        {
            if (!novo) return 0;
            SetProcessDPIAware();
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object o, ThreadExceptionEventArgs e)
            {
                try
                {
                    var dados = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? ".", "Nyx");
                    Directory.CreateDirectory(dados);
                    File.AppendAllText(Path.Combine(dados, "face.log"), DateTime.Now + " " + e.Exception + Environment.NewLine);
                }
                catch (IOException) { }
                Environment.Exit(1);                          // a face that cannot draw must not hang around
            };
            Application.EnableVisualStyles();
            Application.Run(new Janela(pai, pos, demo));
        }
        return 0;
    }
}

// The drawing and the animation. Knows nothing about windows, so --capturar can use it too.
// The widget is a small window in the Nyx brand: deep navy, orange circuit traces, the leopard.
// The face is always the orange leopard; the state shows in the tint of the circuits, the glow,
// the weather around the face and the dot on the label.
class Cena
{
    public const int L = 160, A = 192;                        // logical size of the canvas
    static readonly RectangleF Painel = new RectangleF(8, 8, 144, 176);
    const float RaioPainel = 30f;
    public static readonly string[] Estados =
        { "dormindo", "acordando", "ouvindo", "pensando", "trabalhando", "falando", "erro", "pausada" };
    static readonly string[] Nomes =
        { "Dormindo", "Acordando", "Ouvindo", "Pensando", "Trabalhando", "Falando", "Sem microfone", "Pausada" };

    // Nyx palette (same values as Theme.cs and the logo).
    static readonly Color Marinho = Color.FromArgb(16, 22, 36);
    static readonly Color Painel2 = Color.FromArgb(24, 32, 51);
    static readonly Color Laranja = Color.FromArgb(242, 140, 40);
    static readonly Color Creme = Color.FromArgb(240, 243, 250);
    // Tint of each state: circuits, glow, label dot.
    static readonly Color[] Tons =
    {
        Color.FromArgb(104, 120, 176),    // dormindo: dim steel blue
        Color.FromArgb(255, 200, 80),     // acordando: amber
        Color.FromArgb(110, 214, 140),    // ouvindo: green (Theme.Success)
        Color.FromArgb(120, 180, 255),    // pensando: blue (Theme.Link)
        Color.FromArgb(242, 140, 40),     // trabalhando: Nyx orange
        Color.FromArgb(255, 238, 214),    // falando: warm white
        Color.FromArgb(235, 105, 105),    // erro: Theme.Error
        Color.FromArgb(150, 160, 182),    // pausada: Theme.Muted
    };
    // How alive the circuits look in each state.
    // How strongly the tint colors the navy background (the cream of "falando" would turn it grey).
    static readonly float[] Mistura = { 0.18f, 0.30f, 0.26f, 0.26f, 0.26f, 0.10f, 0.26f, 0.08f };
    static readonly float[] Vida = { 0.25f, 1f, 0.7f, 0.85f, 1f, 0.9f, 0.6f, 0.12f };
    static readonly PointF[][] Trilhas =
    {
        new[] { new PointF(8, 40), new PointF(30, 40), new PointF(44, 54), new PointF(44, 72) },
        new[] { new PointF(152, 34), new PointF(130, 34), new PointF(116, 48), new PointF(116, 62) },
        new[] { new PointF(8, 108), new PointF(26, 108), new PointF(38, 120), new PointF(38, 136) },
        new[] { new PointF(152, 98), new PointF(136, 98), new PointF(124, 110), new PointF(124, 128) },
        new[] { new PointF(152, 146), new PointF(134, 146), new PointF(122, 158), new PointF(122, 172) },
        new[] { new PointF(8, 158), new PointF(24, 158), new PointF(36, 170), new PointF(36, 184) },
    };

    public static int EstiloOlho = 1;        // 1..6, see Olho()
    public static readonly string[] NomesOlho =
        { "", "Redondo", "Ambar", "Pontinhos", "Humano", "Brilhante", "LED" };
    public int Estado;                       // index in Estados
    // Mouse interaction, fed by the window.
    public bool Passando;                    // the pointer is over her
    public bool Carregada;                   // being dragged
    public bool Mirando;                     // the pointer moved lately: the eyes follow it
    public float MiraX, MiraY;               // -1..1 direction of the pointer
    float animo, inclina, alvoInclina;
    double carinhoDesde = -10;
    public string Nome { get { return Estados[Estado]; } }
    // What she is doing while working ("trabalhando navegador"): see Icone().
    public static readonly string[] Atividades =
        { "navegador", "web", "whatsapp", "teams", "facebook", "email", "celular", "steam", "jogo",
          "terminal", "arquivos", "busca", "engrenagem" };
    public string Atividade = "";
    string mostrada = "";                   // icon being drawn (kept while it fades out)
    float icone;                             // 0..1 how much of the icon is showing (smoothed)
    bool queria;
    double seguraAte;                        // the icon stays at least until then
    bool Dorme { get { return Estado == 0 || Estado == 7; } }
    public void Carinho() { carinhoDesde = t; }
    public void Inclinar(float graus) { alvoInclina = graus; }
    double t, tEstado;                       // total time and time in this state (s)
    float[] tom = new float[3];              // current tint (smoothed)
    float[] peso = new float[8];             // how much each state's weather shows (cross-fade)
    float vida = 0.25f;                      // how alive the circuits look (smoothed)
    float voz;                               // 0..1 how open the mouth is while talking
    float abertura = 0f;                     // eyelids: 0 closed, 1 open
    float olhaX, olhaY, alvoX, alvoY;
    double proximoPiscar = 2.5, proximoOlhar = 1.5, piscadaDesde = -1;
    readonly Random acaso = new Random();
    Bitmap camada;                           // the scene is drawn here, then clipped to the rounded panel

    public Cena()
    {
        tom[0] = Tons[0].R; tom[1] = Tons[0].G; tom[2] = Tons[0].B;
        peso[0] = 1f;
    }

    public void Definir(string nome)
    {
        var partes = nome.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
        int i = partes.Length == 0 ? -1 : Array.IndexOf(Estados, partes[0]);
        if (i < 0) return;
        Atividade = partes.Length > 1 ? partes[1] : "";
        if (Atividade != "" && Atividade != mostrada) mostrada = Atividade;
        if (i == Estado) return;
        Estado = i;
        tEstado = 0;
    }

    public void Avancar(double dt)
    {
        t += dt; tEstado += dt;
        float k = (float)(1 - Math.Exp(-dt * 7));
        var alvoTom = Tons[Estado];
        tom[0] += (alvoTom.R - tom[0]) * k;
        tom[1] += (alvoTom.G - tom[1]) * k;
        tom[2] += (alvoTom.B - tom[2]) * k;
        for (int i = 0; i < peso.Length; i++)
            peso[i] += ((i == Estado ? 1f : 0f) - peso[i]) * k;
        vida += (Vida[Estado] - vida) * k;
        bool quer = Atividade != "" && (Estado == 3 || Estado == 4 || Estado == 5);
        if (quer && !queria) seguraAte = t + 1.6;                        // quick tools still get seen
        queria = quer;
        float alvoIcone = quer || t < seguraAte ? 1f : 0f;
        icone += (alvoIcone - icone) * (float)(1 - Math.Exp(-dt * (alvoIcone > icone ? 11 : 5)));
        animo += ((Passando ? 1f : 0f) - animo) * k;
        inclina += (alvoInclina - inclina) * (float)(1 - Math.Exp(-dt * 10));
        float abre = Dorme ? 0f : (Estado == 4 ? 0.6f : 1f);
        abertura += (abre - abertura) * (float)(1 - Math.Exp(-dt * (abre > abertura ? 14 : 7)));

        float falar = Estado == 5 ? (float)Math.Abs(Math.Sin(t * 11) * Math.Sin(t * 4.7 + 1)) : 0f;
        voz += (falar - voz) * (float)(1 - Math.Exp(-dt * 20));

        // Where the eyes look.
        if (Carregada) { alvoX = 0f; alvoY = 0f; }
        else if (Mirando && (Estado == 1 || Estado == 2 || Estado == 5)) { alvoX = MiraX; alvoY = MiraY; }
        else if (Estado == 3) { alvoX = 0.9f; alvoY = -0.9f; }
        else if (Estado == 4) { alvoX = 0f; alvoY = 0.9f; }
        else if (Dorme || Estado == 6) { alvoX = 0f; alvoY = 0f; }
        else if (t > proximoOlhar)
        {
            alvoX = (float)(acaso.NextDouble() * 2 - 1) * 0.8f;
            alvoY = (float)(acaso.NextDouble() * 2 - 1) * 0.4f;
            proximoOlhar = t + 1.2 + acaso.NextDouble() * 2.5;
        }
        float m = (float)(1 - Math.Exp(-dt * 10));
        olhaX += (alvoX - olhaX) * m;
        olhaY += (alvoY - olhaY) * m;

        if (!Dorme && piscadaDesde < 0 && t > proximoPiscar) piscadaDesde = t;
        if (piscadaDesde >= 0 && t - piscadaDesde > 0.18)
        {
            piscadaDesde = -1;
            proximoPiscar = t + 2 + acaso.NextDouble() * 3.5;
        }
    }

    Color Tom(int alfa)
    {
        return Color.FromArgb(Math.Max(0, Math.Min(255, alfa)), Lim(tom[0]), Lim(tom[1]), Lim(tom[2]));
    }
    static int Lim(float v) { return v < 0 ? 0 : (v > 255 ? 255 : (int)v); }
    static int Alfa(double a, float peso) { return (int)Math.Max(0, Math.Min(255, a * peso)); }

    static GraphicsPath Retangulo(RectangleF r, float raio)
    {
        var p = new GraphicsPath();
        float d = raio * 2;
        p.AddArc(r.X, r.Y, d, d, 180, 90);
        p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    static void Qualidade(Graphics g)
    {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
    }

    static PointF Polar(float cx, float cy, float raio, double ang)
    {
        return new PointF(cx + (float)Math.Cos(ang) * raio, cy + (float)Math.Sin(ang) * raio);
    }

    // f = pixels per logical unit. The scene is drawn at that resolution on its own layer and
    // painted through the rounded outline, which keeps the panel's edge smooth.
    public void Desenhar(Graphics g, float f)
    {
        Qualidade(g);
        for (int i = 0; i < 5; i++)                                       // soft shadow
        {
            var s = Painel; s.Inflate(i * 1.4f, i * 1.4f); s.Offset(0, 3 + i * 0.6f);
            using (var caminho = Retangulo(s, RaioPainel + i * 1.4f))
            using (var pincel = new SolidBrush(Color.FromArgb(17, 0, 0, 0)))
                g.FillPath(pincel, caminho);
        }

        int w = (int)Math.Ceiling(L * f), h = (int)Math.Ceiling(A * f);
        if (camada == null || camada.Width != w || camada.Height != h)
        {
            if (camada != null) camada.Dispose();
            camada = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
        }
        using (var gc = Graphics.FromImage(camada))
        {
            gc.CompositingMode = CompositingMode.SourceCopy;
            gc.Clear(Color.Transparent);
            gc.CompositingMode = CompositingMode.SourceOver;
            gc.ScaleTransform(f, f);
            Qualidade(gc);
            Cenario(gc);
            Onca(gc);
            Extras(gc);
            Etiqueta(gc);
        }
        using (var caminho = Retangulo(Painel, RaioPainel))
        {
            using (var textura = new TextureBrush(camada, WrapMode.Clamp))
            {
                textura.ScaleTransform(1f / f, 1f / f);
                g.FillPath(textura, caminho);
            }
            // The logo's orange outline; it dims while she sleeps.
            using (var lapis = new Pen(Color.FromArgb(Alfa(235 - 110 * (peso[0] + peso[7]), 1f), Laranja), 2.2f))
                g.DrawPath(lapis, caminho);
        }
    }

    // Walks `p` (0..1) along a polyline.
    static PointF NaTrilha(PointF[] pts, float p)
    {
        float total = 0;
        for (int i = 1; i < pts.Length; i++) total += Dist(pts[i - 1], pts[i]);
        float alvo = p * total;
        for (int i = 1; i < pts.Length; i++)
        {
            float d = Dist(pts[i - 1], pts[i]);
            if (alvo <= d)
            {
                float q = d == 0 ? 0 : alvo / d;
                return new PointF(pts[i - 1].X + (pts[i].X - pts[i - 1].X) * q, pts[i - 1].Y + (pts[i].Y - pts[i - 1].Y) * q);
            }
            alvo -= d;
        }
        return pts[pts.Length - 1];
    }
    static float Dist(PointF a, PointF b)
    {
        return (float)Math.Sqrt((b.X - a.X) * (b.X - a.X) + (b.Y - a.Y) * (b.Y - a.Y));
    }

    // Navy sky tinted by the state, the circuit traces with pulses running along them,
    // and the weather of the current state.
    void Cenario(Graphics g)
    {
        float mistura = 0;
        for (int i = 0; i < peso.Length; i++) mistura += peso[i] * Mistura[i];
        var base2 = Color.FromArgb(Lim(Painel2.R + (tom[0] - Painel2.R) * mistura),
                                   Lim(Painel2.G + (tom[1] - Painel2.G) * mistura),
                                   Lim(Painel2.B + (tom[2] - Painel2.B) * mistura));
        using (var degrade = new LinearGradientBrush(Painel, Marinho, base2, 90f))
            g.FillRectangle(degrade, 0, 0, L, A);
        float cx = 80, cy = 84;

        // Dawn: the burst of rays behind the face, strongest right after waking.
        if (peso[1] > 0.01f)
        {
            float p = peso[1];
            double giro = t * 0.3;
            using (var raio = new SolidBrush(Color.FromArgb(Alfa(58, p), Tons[1])))
                for (int i = 0; i < 16; i++)
                {
                    double a = giro + i * Math.PI * 2 / 16;
                    g.FillPolygon(raio, new[] { Polar(cx, cy, 40, a - 0.07), Polar(cx, cy, 120, a - 0.025),
                                                Polar(cx, cy, 120, a + 0.025), Polar(cx, cy, 40, a + 0.07) });
                }
        }

        // Listening: ripples.
        if (peso[2] > 0.01f)
            for (int k = 0; k < 3; k++)
            {
                double q = (t * 0.55 + k / 3.0) % 1.0;
                float r = 48 + (float)q * 66;
                using (var lapis = new Pen(Color.FromArgb(Alfa((1 - q) * 130, peso[2]), Tons[2]), 2.4f))
                    g.DrawEllipse(lapis, cx - r, cy - r, r * 2, r * 2);
            }

        // Talking: a wave in the Nyx cream, following the voice.
        if (peso[5] > 0.01f)
            for (int j = 0; j < 2; j++)
            {
                float amp = (3 + 9 * voz) * (1 - 0.4f * j), baseY = 122 + j * 7;
                var pts = new PointF[38];
                for (int i = 0; i < 36; i++)
                {
                    float x = 8 + i * 4.2f;
                    pts[i] = new PointF(x, baseY + (float)Math.Sin(x * 0.07 + t * (3 + 2 * j) + j * 2) * amp);
                }
                pts[36] = new PointF(152, 184); pts[37] = new PointF(8, 184);
                using (var pincel = new SolidBrush(Color.FromArgb(Alfa(24 - j * 8, peso[5]), Tons[5])))
                    g.FillPolygon(pincel, pts);
                using (var lapis = new Pen(Color.FromArgb(Alfa(150 - j * 60, peso[5]), Tons[5]), 1.6f))
                {
                    var linha = new PointF[36];
                    Array.Copy(pts, linha, 36);
                    g.DrawLines(lapis, linha);
                }
            }

        // Working: embers rising.
        if (peso[4] > 0.01f)
            for (int i = 0; i < 9; i++)
            {
                double q = (t * 0.4 + i * 0.111) % 1.0;
                float x = 18 + (i * 41) % 124 + (float)Math.Sin(t * 2 + i) * 4;
                using (var pincel = new SolidBrush(Color.FromArgb(Alfa(Math.Sin(q * Math.PI) * 230, peso[4]), Tons[4])))
                    g.FillEllipse(pincel, x, 150 - (float)q * 130, 2.6f, 2.6f);
            }

        // Thinking: sparks that blink.
        if (peso[3] > 0.01f)
            for (int i = 0; i < 10; i++)
            {
                float v = (float)Math.Sin(t * 2.6 + i * 1.9) * 0.5f + 0.5f;
                using (var pincel = new SolidBrush(Color.FromArgb(Alfa(220 * v, peso[3]), Tons[3])))
                    g.FillEllipse(pincel, 18 + (i * 37) % 124, 18 + (i * 53) % 110, 2.2f, 2.2f);
            }

        // The circuit traces.
        float ritmo = 0.12f + 0.9f * vida + voz * 0.8f;
        float brilho = 0.35f + 0.65f * vida;
        for (int i = 0; i < Trilhas.Length; i++)
        {
            var trilha = Trilhas[i];
            using (var lapis = new Pen(Tom(Alfa(110 * brilho, 1f)), 1.5f) { LineJoin = LineJoin.Round, StartCap = LineCap.Round })
                g.DrawLines(lapis, trilha);
            var fim = trilha[trilha.Length - 1];
            using (var lapis = new Pen(Tom(Alfa(150 * brilho, 1f)), 1.5f))
                g.DrawEllipse(lapis, fim.X - 3.2f, fim.Y - 3.2f, 6.4f, 6.4f);
            double q = (t * ritmo + i * 0.37) % 1.0;
            if (Estado == 6 && ((int)(t * 9 + i)) % 3 == 0) continue;     // flicker on error
            var ponto = NaTrilha(trilha, (float)q);
            using (var halo = new SolidBrush(Tom(Alfa(46 * brilho, 1f))))
                g.FillEllipse(halo, ponto.X - 5, ponto.Y - 5, 10, 10);
            using (var miolo = new SolidBrush(Tom(Alfa(255 * brilho, 1f))))
                g.FillEllipse(miolo, ponto.X - 2, ponto.Y - 2, 4, 4);
        }

        // Error: scanlines and glitch bars.
        if (peso[6] > 0.01f)
        {
            using (var lapis = new Pen(Color.FromArgb(Alfa(40, peso[6]), 0, 0, 0), 1f))
                for (float y = 9; y < 184; y += 4) g.DrawLine(lapis, 8, y, 152, y);
            int semente = (int)(t * 7);
            var sorteio = new Random(semente);
            if (semente % 3 != 0)
                for (int i = 0; i < 3; i++)
                    using (var pincel = new SolidBrush(Color.FromArgb(Alfa(sorteio.Next(30, 70), peso[6]), Tons[6])))
                        g.FillRectangle(pincel, 8, 14 + sorteio.Next(150), 144, 2 + sorteio.Next(7));
        }
    }

    // The leopard, floating, with a glow behind it and a shadow on the ground.
    void Onca(Graphics g)
    {
        double cq = t - carinhoDesde;                                     // seconds since the last pat
        bool carinho = cq < 1.8;
        float flutua = (float)Math.Sin(t * (Dorme ? 0.9 : 1.5)) * (Dorme ? 1.6f : 2.6f);
        float pulo = 0;
        if (Estado == 1) pulo = (float)(Math.Abs(Math.Sin(tEstado * 9)) * 12 * Math.Exp(-tEstado * 2.2));
        if (carinho && !Dorme) pulo += (float)(Math.Abs(Math.Sin(cq * 10)) * 7 * Math.Exp(-cq * 1.6));
        if (Carregada) pulo += 3;
        float tremor = Estado == 6 ? (float)Math.Sin(t * 40) * 2f : 0;
        if (carinho && Dorme) tremor += (float)(Math.Sin(cq * 55) * 2.2 * Math.Exp(-cq * 3));
        float respira = (float)Math.Sin(t * (Dorme ? 1.8 : 3.2)) * (Dorme ? 0.035f : 0.018f);
        float cx = 80 + tremor, cy = 86 + flutua - pulo;
        var tinta = Painel2;                                              // eyes, nose, mouth: Nyx navy

        using (var caminho = new GraphicsPath())                          // glow in the state's tint
        {
            caminho.AddEllipse(cx - 78, cy - 78, 156, 156);
            using (var luz = new PathGradientBrush(caminho))
            {
                luz.CenterColor = Tom(96);
                luz.SurroundColors = new[] { Tom(0) };
                g.FillEllipse(luz, cx - 78, cy - 78, 156, 156);
            }
        }
        float chao = 1f - (flutua + 4) / 14f;                             // the shadow shrinks as it floats up
        using (var sombra = new SolidBrush(Color.FromArgb(80, 0, 0, 0)))
            g.FillEllipse(sombra, 80 - 28 * chao, 138, 56 * chao, 7);

        var guardado = g.Save();
        float e = 0.8f * (1 + respira) * (1 + 0.045f * animo);
        float giro = inclina + (carinho && !Dorme ? (float)(Math.Sin(cq * 9) * 5 * Math.Exp(-cq * 2)) : 0f);
        g.TranslateTransform(cx, cy); g.RotateTransform(giro); g.ScaleTransform(e, e); g.TranslateTransform(-cx, -cy);

        // Leopard head in low-poly style: flat triangular facets, lit from the top left.
        var pontos = new System.Collections.Generic.Dictionary<string, PointF>();
        string[] nomes = { "T", "TL", "TR", "L1", "R1", "L2", "R2", "L3", "R3", "L4", "R4", "B",
                           "C", "EL", "ER", "M", "ML", "MR", "MB" };
        float[] xy = { 0, -56, -24, -52, 24, -52, -50, -34, 50, -34, -60, -4, 60, -4, -52, 22, 52, 22,
                       -30, 44, 30, 44, 0, 54, 0, -28, -26, -6, 26, -6, 0, 4, -20, 22, 20, 22, 0, 42 };
        for (int i = 0; i < nomes.Length; i++) pontos[nomes[i]] = new PointF(cx + xy[2 * i], cy + xy[2 * i + 1]);
        // Ears: sharp triangles with a navy inside.
        for (int lado = -1; lado <= 1; lado += 2)
        {
            using (var pincel = new SolidBrush(lado < 0 ? Color.FromArgb(250, 160, 56) : Color.FromArgb(214, 106, 26)))
                g.FillPolygon(pincel, Pts(cx, cy, lado, 52, -30, 50, -64, 20, -50));
            using (var pincel = new SolidBrush(Color.FromArgb(44, 58, 94)))
                g.FillPolygon(pincel, Pts(cx, cy, lado, 45, -40, 45, -56, 28, -49));
        }
        // Facets: three corners and the fill color.
        object[] facetas =
        {
            "T TL C", Color.FromArgb(255, 180, 82), "T TR C", Color.FromArgb(240, 144, 42),
            "TL L1 C", Color.FromArgb(248, 160, 56), "TR R1 C", Color.FromArgb(222, 114, 28),
            "L1 EL C", Color.FromArgb(238, 140, 40), "R1 ER C", Color.FromArgb(208, 102, 24),
            "C EL M", Color.FromArgb(252, 170, 66), "C ER M", Color.FromArgb(230, 128, 36),
            "L1 L2 EL", Color.FromArgb(228, 126, 34), "R1 R2 ER", Color.FromArgb(198, 94, 22),
            "L2 L3 EL", Color.FromArgb(240, 148, 48), "R2 R3 ER", Color.FromArgb(212, 106, 26),
            "L3 ML EL", Color.FromArgb(216, 112, 30), "R3 MR ER", Color.FromArgb(190, 90, 22),
            "L3 L4 ML", Color.FromArgb(202, 100, 26), "R3 R4 MR", Color.FromArgb(178, 82, 20),
            "EL M ML", Color.FromArgb(250, 238, 218), "ER M MR", Color.FromArgb(226, 212, 192),
            "M ML MR", Color.FromArgb(244, 232, 212), "ML MR MB", Color.FromArgb(236, 222, 200),
            "L4 ML MB", Color.FromArgb(230, 214, 192), "L4 B MB", Color.FromArgb(214, 198, 178),
            "R4 MR MB", Color.FromArgb(208, 192, 170), "R4 B MB", Color.FromArgb(196, 180, 160),
        };
        using (var aresta = new Pen(Color.FromArgb(55, 16, 22, 36), 0.9f) { LineJoin = LineJoin.Round })
            for (int i = 0; i < facetas.Length; i += 2)
            {
                var cantos = ((string)facetas[i]).Split(' ');
                var tri = new[] { pontos[cantos[0]], pontos[cantos[1]], pontos[cantos[2]] };
                using (var pincel = new SolidBrush((Color)facetas[i + 1])) g.FillPolygon(pincel, tri);
                g.DrawPolygon(aresta, tri);
            }
        var contorno = new[] { pontos["T"], pontos["TR"], pontos["R1"], pontos["R2"], pontos["R3"], pontos["R4"],
                               pontos["B"], pontos["L4"], pontos["L3"], pontos["L2"], pontos["L1"], pontos["TL"] };
        using (var lapis = new Pen(Color.FromArgb(150, 255, 214, 150), 1.6f) { LineJoin = LineJoin.Round })
            g.DrawPolygon(lapis, contorno);
        // Rosettes: small angular rings.
        using (var lapis = new Pen(Color.FromArgb(215, 60, 28, 12), 2f) { LineJoin = LineJoin.Miter })
        {
            float[][] manchas =
            {
                new[] { -16f, -40f }, new[] { 0f, -46f }, new[] { 16f, -40f },
                new[] { -48f, 4f }, new[] { -42f, 20f }, new[] { 48f, 4f }, new[] { 42f, 20f },
            };
            foreach (var m in manchas)
                g.DrawPolygon(lapis, Pts(cx + m[0], cy + m[1], 1, 0, -4.6f, 4.2f, 0, 0, 4.6f, -4.2f, 0));
        }
        // Circuit traces on the forehead, in the state's tint.
        using (var lapis = new Pen(Tom(190), 1.3f) { LineJoin = LineJoin.Round })
        using (var no = new SolidBrush(Tom(230)))
            for (int lado = -1; lado <= 1; lado += 2)
            {
                g.DrawLines(lapis, Pts(cx, cy, lado, 7, -55, 7, -48, 12, -43));
                g.FillEllipse(no, cx + lado * 12 - 1.8f, cy - 43 - 1.8f, 3.6f, 3.6f);
            }

        // Eyes: amber iris and a slit pupil.
        float piscar = 1f;
        if (piscadaDesde >= 0) piscar = 1f - (float)Math.Sin((t - piscadaDesde) / 0.18 * Math.PI);
        float aberto = Carregada ? Math.Max(abertura, 0.95f) : abertura * piscar;
        for (int lado = -1; lado <= 1; lado += 2)
        {
            float ex = cx + lado * 23, ey = cy - 10;
            float ox = olhaX * 4, oy = olhaY * 3;
            float altura = 23 * aberto + (Estado == 1 ? 4 * (float)Math.Exp(-tEstado * 3) : 0) + (Carregada ? 4 : 0);
            bool feliz = (carinho && !Dorme && Estado != 6) || Gole() > 0.6f;   // also while sipping coffee                // happy ^ ^ eyes while being petted
            bool espia = carinho && Dorme && lado < 0 && cq < 1.3;        // asleep: one eye peeks open
            if (Estado == 6)                                              // X eyes
            {
                using (var lapis = new Pen(tinta, 4.4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                {
                    g.DrawLine(lapis, ex - 7, ey - 7, ex + 7, ey + 7);
                    g.DrawLine(lapis, ex - 7, ey + 7, ex + 7, ey - 7);
                }
            }
            else if (feliz)
            {
                using (var lapis = new Pen(tinta, 4.4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawArc(lapis, ex - 9, ey - 3, 18, 13, 200, 140);
            }
            else if (espia)
            {
                Olho(g, ex, ey, 11, tinta);
            }
            else if (aberto < 0.18f)                                      // closed: a little curve
            {
                using (var lapis = new Pen(tinta, 4.4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawArc(lapis, ex - 10, ey - 6, 20, 12, 15, 150);
            }
            else
            {
                Olho(g, ex + ox, ey + oy, altura, tinta);
            }
            // Brow: a short navy stripe that changes the attitude.
            float by = ey - Math.Max(altura, 8) / 2 - 7 - (Estado == 1 ? 4 : 0);
            float interna = Estado == 4 ? 3f : (Estado == 6 ? -3f : 0f);
            float externa = Estado == 4 ? -1.5f : (Estado == 6 ? 1.5f : -1f);
            if (Estado == 3 && lado > 0) { by -= 3; }
            if (!Dorme || espia)
                using (var lapis = new Pen(Color.FromArgb(150, 70, 34, 16), 3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawLine(lapis, ex - lado * 9, by + interna, ex + lado * 8, by + externa);
        }

        // Nose and mouth.
        using (var pincel = new SolidBrush(tinta))
        using (var lapis = new Pen(tinta, 3f) { LineJoin = LineJoin.Round, StartCap = LineCap.Round, EndCap = LineCap.Round })
        {
            var nariz = new[] { new PointF(cx - 8, cy + 9), new PointF(cx + 8, cy + 9), new PointF(cx, cy + 18) };
            g.FillPolygon(pincel, nariz);
            g.DrawPolygon(lapis, nariz);
        }
        Boca(g, cx, cy, tinta);
        g.Restore(guardado);
    }

    // Polygon from x,y pairs relative to a center; lado = -1 mirrors it.
    static PointF[] Pts(float cx, float cy, int lado, params float[] v)
    {
        var pontos = new PointF[v.Length / 2];
        for (int i = 0; i < pontos.Length; i++) pontos[i] = new PointF(cx + lado * v[2 * i], cy + v[2 * i + 1]);
        return pontos;
    }

    // Waking up: how far the coffee cup is lifted to the mouth (0 resting, 1 sipping).
    float Gole()
    {
        if (Estado != 1 || tEstado < 0.5) return 0f;
        double c = (tEstado - 0.5) % 3.2;
        Func<double, float> suave = v => (float)(v * v * (3 - 2 * v));
        if (c < 0.45) return suave(c / 0.45);
        if (c < 1.4) return 1f;
        if (c < 1.85) return 1f - suave((c - 1.4) / 0.45);
        return 0f;
    }

    static void Coracao(Graphics g, float x, float y, float s, Color c)
    {
        using (var pincel = new SolidBrush(c))
        {
            g.FillEllipse(pincel, x - s, y - s * 0.9f, s, s);
            g.FillEllipse(pincel, x, y - s * 0.9f, s, s);
            g.FillPolygon(pincel, new[] { new PointF(x - s * 0.96f, y - s * 0.25f), new PointF(x + s * 0.96f, y - s * 0.25f), new PointF(x, y + s * 1.05f) });
        }
    }

    static SolidBrush Branco(int a) { return new SolidBrush(Color.FromArgb(a, 255, 255, 255)); }

    // Six eye styles to choose from (face.ini: olho=1..6). x, y = center, h = how open.
    void Olho(Graphics g, float x, float y, float h, Color tinta)
    {
        switch (EstiloOlho)
        {
            case 2:   // amber iris, round pupil
                using (var p = new SolidBrush(tinta)) g.FillEllipse(p, x - 9, y - h / 2, 18, h);
                using (var p = new SolidBrush(Color.FromArgb(255, 196, 72))) g.FillEllipse(p, x - 6.6f, y - h * 0.33f, 13.2f, h * 0.66f);
                using (var p = new SolidBrush(Marinho)) g.FillEllipse(p, x - 3.6f, y - h * 0.2f, 7.2f, h * 0.4f);
                if (h > 12) using (var p = Branco(240)) g.FillEllipse(p, x + 1f, y - h * 0.3f, 4.2f, 4.2f);
                break;
            case 3:   // small dots
                using (var p = new SolidBrush(tinta)) g.FillEllipse(p, x - 5.2f, y - Math.Min(h, 13) / 2, 10.4f, Math.Min(h, 13));
                if (h > 9) using (var p = Branco(230)) g.FillEllipse(p, x - 0.5f, y - 4f, 3f, 3f);
                break;
            case 4:   // human: white, brown iris, pupil
                using (var p = new SolidBrush(Creme)) g.FillEllipse(p, x - 10, y - h / 2, 20, h);
                using (var lapis = new Pen(Color.FromArgb(150, 70, 34, 16), 1.6f)) g.DrawEllipse(lapis, x - 10, y - h / 2, 20, h);
                using (var p = new SolidBrush(Color.FromArgb(120, 62, 30))) g.FillEllipse(p, x - 6, y - Math.Min(h, 17) / 2, 12, Math.Min(h, 17));
                using (var p = new SolidBrush(Marinho)) g.FillEllipse(p, x - 3.2f, y - Math.Min(h, 8.5f) / 2, 6.4f, Math.Min(h, 8.5f));
                if (h > 12) using (var p = Branco(240)) g.FillEllipse(p, x + 0.5f, y - h * 0.22f, 3.2f, 3.2f);
                break;
            case 5:   // big shiny, anime-like
                using (var p = new SolidBrush(tinta)) g.FillEllipse(p, x - 10, y - h / 2 - 1, 20, h + 3);
                using (var p = new SolidBrush(Color.FromArgb(70, 94, 150))) g.FillEllipse(p, x - 7.5f, y + h * 0.05f, 15, h * 0.42f);
                if (h > 12)
                {
                    using (var p = Branco(250)) g.FillEllipse(p, x - 6.4f, y - h * 0.42f, 8.6f, 8.6f);
                    using (var p = Branco(220)) g.FillEllipse(p, x + 3.4f, y + h * 0.12f, 3.6f, 3.6f);
                }
                break;
            case 6:   // LED: glowing pill in the state's tint
                using (var halo = new SolidBrush(Tom(50)))
                using (var caminho = Retangulo(new RectangleF(x - 11, y - h / 2 - 3, 22, h + 6), 10))
                    g.FillPath(halo, caminho);
                using (var led = new SolidBrush(Tom(255)))
                using (var caminho = Retangulo(new RectangleF(x - 7, y - Math.Max(h, 6) / 2, 14, Math.Max(h, 6)), 6.5f))
                    g.FillPath(led, caminho);
                using (var p = Branco(120)) g.FillEllipse(p, x - 3.5f, y - h * 0.38f, 5f, 4f);
                break;
            default:  // 1: round navy with two highlights
                using (var p = new SolidBrush(tinta)) g.FillEllipse(p, x - 8.5f, y - h / 2, 17, h);
                if (h > 12)
                    using (var p = Branco(245))
                    {
                        g.FillEllipse(p, x + 0.5f, y - h * 0.38f, 6f, 6f);
                        g.FillEllipse(p, x - 5.5f, y + h * 0.12f, 2.8f, 2.8f);
                    }
                break;
        }
    }

    void Boca(Graphics g, float cx, float cy, Color tinta)
    {
        using (var lapis = new Pen(tinta, 2.8f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
        using (var pincel = new SolidBrush(tinta))
        {
            bool carinho = t - carinhoDesde < 1.8;
            if (Carregada || (carinho && Dorme))                        // "oh!"
            {
                g.FillEllipse(pincel, cx - 5, cy + 22, 10, 13);
                return;
            }
            if (carinho && Estado != 5 && Estado != 6)                  // big happy smile
            {
                g.DrawLine(lapis, cx, cy + 18, cx, cy + 22);
                g.DrawArc(lapis, cx - 14, cy + 17, 28, 18, 10, 160);
                return;
            }
            switch (Estado)
            {
                case 1:   // surprised: a little "o"
                    float s = 1 + 0.25f * (float)Math.Exp(-tEstado * 4);
                    g.FillEllipse(pincel, cx - 5 * s, cy + 22, 10 * s, 12 * s);
                    break;
                case 3:   // wavy, unsure
                    var pts = new PointF[13];
                    for (int i = 0; i < pts.Length; i++)
                        pts[i] = new PointF(cx - 11 + i * 1.84f, cy + 29 + (float)Math.Sin(i * 0.9 + t * 4) * 2f);
                    g.DrawLines(lapis, pts);
                    break;
                case 4:   // flat, focused
                    g.DrawLine(lapis, cx - 9, cy + 28, cx + 9, cy + 28);
                    break;
                case 5:   // talking
                    float aberta = 3 + 16 * voz;
                    g.FillEllipse(pincel, cx - 11, cy + 21, 22, aberta);
                    if (aberta > 11)
                        using (var lingua = new SolidBrush(Color.FromArgb(240, 242, 112, 120)))
                            g.FillEllipse(lingua, cx - 6, cy + 21 + aberta * 0.5f, 12, aberta * 0.42f);
                    break;
                case 6:   // frown
                    g.DrawArc(lapis, cx - 12, cy + 25, 24, 14, 200, 140);
                    break;
                default:  // the cat smile: two small arcs under the nose
                    g.DrawLine(lapis, cx, cy + 18, cx, cy + 23);
                    g.DrawArc(lapis, cx - 13, cy + 18, 13, 11, 0, 140);
                    g.DrawArc(lapis, cx, cy + 18, 13, 11, 40, 140);
                    break;
            }
        }
    }

    // Small signs around the face: z z z, "!", jumping dots, spinner, sound bars.
    void Extras(Graphics g)
    {
        float cx = 80, cy = 86;
        double cq = t - carinhoDesde;
        if (cq < 1.8 && !Dorme)                                           // hearts rise after a pat
            for (int i = 0; i < 4; i++)
            {
                double p = (cq - i * 0.12) / 1.3;
                if (p < 0 || p > 1) continue;
                float x = cx + (i - 1.5f) * 15 + (float)Math.Sin(p * 6 + i) * 4, y = cy - 36 - (float)p * 34;
                Coracao(g, x, y, 4.2f + (i % 2) * 1.4f, Color.FromArgb((int)(255 * (1 - p * p)), 255, 126, 130));
            }
        if (cq < 1.5 && Dorme)                                            // grumpy: "?"
            using (var fonte = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Point))
            using (var pincel = new SolidBrush(Color.FromArgb((int)(255 * (1 - cq / 1.5)), Creme)))
                g.DrawString("?", fonte, pincel, cx + 18, cy - 62 - (float)cq * 6);
        switch (Estado)
        {
            case 7:   // paused: a microphone crossed out
                using (var pincel = new SolidBrush(Color.FromArgb(225, Creme)))
                using (var corpo = Retangulo(new RectangleF(cx - 4.5f, 12, 9, 15), 4.5f))
                    g.FillPath(pincel, corpo);
                using (var lapis = new Pen(Color.FromArgb(225, Creme), 2.4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                {
                    g.DrawArc(lapis, cx - 8, 15, 16, 15, 10, 160);
                    g.DrawLine(lapis, cx, 30, cx, 34);
                }
                using (var lapis = new Pen(Color.FromArgb(245, Laranja), 3.2f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawLine(lapis, cx - 11, 11, cx + 11, 36);
                break;
            case 0:
                using (var fonte = new Font("Segoe UI", 11f, FontStyle.Bold, GraphicsUnit.Point))
                    for (int i = 0; i < 3; i++)
                    {
                        double p = (t * 0.35 + i / 3.0) % 1.0;
                        float x = cx + 30 + (float)p * 24, y = cy - 30 - (float)p * 36;
                        using (var pincel = new SolidBrush(Color.FromArgb((int)(Math.Sin(p * Math.PI) * 240), Creme)))
                            g.DrawString(i == 0 ? "z" : "Z", fonte, pincel, x, y);
                    }
                break;
            case 1:   // waking up: sips from a cup of coffee
            {
                float gole = Gole();
                float x = 118 + (93 - 118) * gole, y = 132 + (113 - 132) * gole;
                var guardado = g.Save();
                g.TranslateTransform(x, y);
                g.RotateTransform(-30 * gole);
                using (var alca = new Pen(Color.FromArgb(214, 220, 234), 3.2f))
                    g.DrawArc(alca, 7, -6, 10, 11, -90, 180);
                var corpo = new[] { new PointF(-12, -11), new PointF(12, -11), new PointF(9, 11), new PointF(-9, 11) };
                using (var claro = new SolidBrush(Creme))
                    g.FillPolygon(claro, new[] { new PointF(-12, -11), new PointF(0, -11), new PointF(0, 11), new PointF(-9, 11) });
                using (var sombra = new SolidBrush(Color.FromArgb(190, 198, 218)))
                    g.FillPolygon(sombra, new[] { new PointF(0, -11), new PointF(12, -11), new PointF(9, 11), new PointF(0, 11) });
                using (var faixa = new SolidBrush(Laranja))
                    g.FillPolygon(faixa, new[] { new PointF(-11.3f, -3), new PointF(11.3f, -3), new PointF(10.7f, 2), new PointF(-10.7f, 2) });
                using (var faixa = new SolidBrush(Color.FromArgb(70, 0, 0, 0)))
                    g.FillPolygon(faixa, new[] { new PointF(0, -3), new PointF(11.3f, -3), new PointF(10.7f, 2), new PointF(0, 2) });
                using (var cafe = new SolidBrush(Color.FromArgb(96, 56, 30)))
                    g.FillEllipse(cafe, -12, -13.5f, 24, 5);
                using (var borda = new Pen(Color.FromArgb(150, 16, 22, 36), 1.1f) { LineJoin = LineJoin.Round })
                {
                    g.DrawPolygon(borda, corpo);
                    g.DrawEllipse(borda, -12, -13.5f, 24, 5);
                }
                g.Restore(guardado);
                if (gole < 0.5f)                                          // steam rises while the cup rests
                    using (var vapor = new Pen(Color.White, 1.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        for (int i = 0; i < 3; i++)
                        {
                            double p = (t * 0.55 + i / 3.0) % 1.0;
                            vapor.Color = Color.FromArgb((int)(Math.Sin(p * Math.PI) * 190 * (1 - gole * 2)), Creme);
                            var fio = new PointF[7];
                            for (int k = 0; k < fio.Length; k++)
                                fio[k] = new PointF(x - 6 + i * 6 + (float)Math.Sin(k * 0.9 + t * 3 + i) * 1.8f,
                                                    y - 16 - (float)p * 14 - k * 1.6f);
                            g.DrawLines(vapor, fio);
                        }
                break;
            }
            case 3:
                for (int i = 0; i < 3; i++)
                {
                    float y = 17 - (float)Math.Abs(Math.Sin(t * 5 - i * 0.8)) * 5;
                    using (var pincel = new SolidBrush(Color.FromArgb(235, Creme)))
                        g.FillEllipse(pincel, cx - 19 + i * 14, y, 8, 8);
                }
                break;
            case 4:
                if (Atividade == "")
                using (var lapis = new Pen(Color.FromArgb(240, Creme), 3.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                {
                    g.DrawArc(lapis, cx - 9, 14, 18, 18, (float)(t * 330 % 360), 110);
                    g.DrawArc(lapis, cx - 9, 14, 18, 18, (float)(t * 330 % 360) + 180, 50);
                }
                break;
            case 5:
                for (int lado = -1; lado <= 1; lado += 2)
                    for (int i = 0; i < 3; i++)
                    {
                        float h = 6 + 12 * (float)Math.Abs(Math.Sin(t * 9 + i * 1.7 + lado));
                        float x = lado < 0 ? 24 - i * 8 : 131 + i * 8;
                        using (var pincel = new SolidBrush(Tom(235 - i * 60)))
                        using (var caminho = Retangulo(new RectangleF(x, cy - h / 2, 5, h), 2.5f))
                            g.FillPath(pincel, caminho);
                    }
                break;
        }
        if (icone > 0.02f) Icone(g);
    }

    // ---- What she is doing: a small animated icon above the face while she works ----
    float alIcone = 1f;                      // global opacity of the icon being drawn

    Color Cor(Color c, int alfa)
    {
        return Color.FromArgb(Math.Max(0, Math.Min(255, (int)(alfa * alIcone))), c.R, c.G, c.B);
    }

    static Pen Traco(Color c, float w)
    {
        return new Pen(c, w) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round };
    }

    static void Disco(Graphics g, Color c, float x, float y, float r)
    {
        using (var p = new SolidBrush(c)) g.FillEllipse(p, x - r, y - r, r * 2, r * 2);
    }

    static void Bloco(Graphics g, Color c, float x, float y, float w, float h, float raio)
    {
        using (var p = new SolidBrush(c))
        using (var caminho = Retangulo(new RectangleF(x, y, w, h), raio))
            g.FillPath(p, caminho);
    }

    void Icone(Graphics g)
    {
        float e = icone;
        float s = e >= 1f ? 1f : (float)(0.45 + 0.55 * e + 0.2 * Math.Sin(e * Math.PI));      // pops in
        alIcone = Math.Min(1f, e * 1.6f);
        var antes = g.Save();
        g.TranslateTransform(80, 31);
        g.ScaleTransform(s * 1.15f, s * 1.15f);
        using (var caminho = Retangulo(new RectangleF(-21, -17, 42, 34), 9))
        {
            using (var fundo = new SolidBrush(Cor(Marinho, 240))) g.FillPath(fundo, caminho);
            using (var lapis = new Pen(Cor(Tom(255), 210), 1.4f)) g.DrawPath(lapis, caminho);
        }
        using (var bico = new SolidBrush(Cor(Marinho, 240)))               // speech-bubble tail toward the face
            g.FillPolygon(bico, new[] { new PointF(-4, 16), new PointF(4, 16), new PointF(0, 21.5f) });
        switch (mostrada)
        {
            case "navegador": IcNavegador(g); break;
            case "web": IcWeb(g); break;
            case "whatsapp": IcWhatsapp(g); break;
            case "teams": IcTeams(g); break;
            case "facebook": IcMessenger(g); break;
            case "email": IcEmail(g); break;
            case "celular": IcCelular(g); break;
            case "steam": case "jogo": IcJogo(g); break;
            case "terminal": IcTerminal(g); break;
            case "arquivos": IcArquivo(g, false); break;
            case "busca": IcArquivo(g, true); break;
            default: IcEngrenagem(g); break;
        }
        g.Restore(antes);
    }

    // Browser window: loading bar, a cursor wandering and clicking.
    void IcNavegador(Graphics g)
    {
        Bloco(g, Cor(Creme, 245), -14, -11, 28, 22, 3.5f);
        Bloco(g, Cor(Laranja, 255), -14, -11, 28, 6, 3f);
        using (var p = new SolidBrush(Cor(Laranja, 255))) g.FillRectangle(p, -14, -8, 28, 3);
        for (int i = 0; i < 3; i++) Disco(g, Cor(Creme, 235), -10.5f + i * 2.6f, -8, 0.9f);
        Bloco(g, Cor(Creme, 235), -2, -9.3f, 13, 2.6f, 1.3f);
        Bloco(g, Cor(Marinho, 50), -11, -2.6f, 22, 1.8f, 0.9f);
        Bloco(g, Cor(Laranja, 255), -11, -2.6f, 22 * (float)((t * 0.7) % 1.0), 1.8f, 0.9f);
        Bloco(g, Cor(Marinho, 70), -11, 1, 9, 7, 1.5f);
        Bloco(g, Cor(Marinho, 55), 0, 1, 11, 2.2f, 1.1f);
        Bloco(g, Cor(Marinho, 55), 0, 4.6f, 8, 2.2f, 1.1f);
        float cx = (float)(Math.Sin(t * 1.7) * 7), cy = (float)(3 + Math.Cos(t * 2.3) * 3);
        double c = (t * 0.85) % 1.0;
        if (c < 0.4)
            using (var anel = Traco(Cor(Laranja, (int)(230 * (1 - c / 0.4))), 1.2f))
                g.DrawEllipse(anel, cx - (float)c * 18, cy - (float)c * 18, (float)c * 36, (float)c * 36);
        var seta = new[] { new PointF(cx, cy), new PointF(cx, cy + 8), new PointF(cx + 2, cy + 6.2f),
                           new PointF(cx + 3.6f, cy + 9.4f), new PointF(cx + 5, cy + 8.6f),
                           new PointF(cx + 3.4f, cy + 5.4f), new PointF(cx + 6, cy + 5.2f) };
        using (var p = new SolidBrush(Cor(Marinho, 255))) g.FillPolygon(p, seta);
        using (var l = Traco(Cor(Creme, 255), 0.8f)) g.DrawPolygon(l, seta);
    }

    // Spinning globe with a magnifier.
    void IcWeb(Graphics g)
    {
        float r = 10;
        var antes = g.Save();
        g.TranslateTransform(-3, -1);
        Disco(g, Cor(Color.FromArgb(52, 104, 190), 255), 0, 0, r);
        using (var l = Traco(Cor(Creme, 215), 1.1f))
        {
            g.DrawEllipse(l, -r, -r, r * 2, r * 2);
            g.DrawLine(l, -r, 0, r, 0);
            g.DrawLine(l, -8.4f, -5.4f, 8.4f, -5.4f);
            g.DrawLine(l, -8.4f, 5.4f, 8.4f, 5.4f);
            for (int k = 0; k < 2; k++)
            {
                float w = r * (float)Math.Abs(Math.Cos(t * 1.2 + k * Math.PI / 2));
                g.DrawEllipse(l, -w, -r, w * 2, r * 2);
            }
        }
        g.Restore(antes);
        float mx = 9 + (float)Math.Sin(t * 2) * 1.6f, my = 6 + (float)Math.Cos(t * 2) * 1.6f;
        using (var cabo = Traco(Cor(Laranja, 255), 2.6f)) g.DrawLine(cabo, mx + 3.4f, my + 3.4f, mx + 7.2f, my + 7.2f);
        Disco(g, Cor(Creme, 70), mx, my, 4.8f);
        using (var aro = Traco(Cor(Laranja, 255), 2f)) g.DrawEllipse(aro, mx - 4.8f, my - 4.8f, 9.6f, 9.6f);
    }

    // Incoming/outgoing message bars next to a messenger logo.
    void Barras(Graphics g, Color cor)
    {
        for (int i = 0; i < 3; i++)
        {
            float v = (float)Math.Max(0, Math.Sin(t * 3 - i * 1.15));
            Bloco(g, Cor(cor, (int)(60 + 195 * v)), 9, -8 + i * 6.2f, i == 1 ? 7 : 10, 3.6f, 1.8f);
        }
    }

    void IcWhatsapp(Graphics g)
    {
        var verde = Color.FromArgb(37, 211, 102);
        double p = (t * 0.9) % 1.0;
        using (var anel = Traco(Cor(verde, (int)(150 * (1 - p))), 1.4f))
            g.DrawEllipse(anel, -5 - 11 - (float)p * 5, -11 - (float)p * 5, 22 + (float)p * 10, 22 + (float)p * 10);
        var antes = g.Save();
        g.TranslateTransform(-5, 0);
        Disco(g, Cor(verde, 255), 0, 0, 11.3f);
        using (var cauda = new SolidBrush(Cor(verde, 255)))
            g.FillPolygon(cauda, new[] { new PointF(-9, 5), new PointF(-12.5f, 13), new PointF(-3, 10) });
        using (var fone = Traco(Cor(Color.White, 255), 3f))
            g.DrawBezier(fone, -4.6f, -5.4f, -5.6f, 0.8f, 0.6f, 5.8f, 5.6f, 4.8f);
        Disco(g, Cor(Color.White, 255), -4.8f, -5.8f, 1.7f);
        Disco(g, Cor(Color.White, 255), 5.8f, 5f, 1.7f);
        g.Restore(antes);
        Barras(g, verde);
    }

    void IcTeams(Graphics g)
    {
        var roxo = Color.FromArgb(98, 100, 167);
        var antes = g.Save();
        g.TranslateTransform(-5, 0);
        Disco(g, Cor(Color.FromArgb(124, 131, 235), 255), 6, -8, 3.6f);
        Bloco(g, Cor(roxo, 255), -11, -9, 22, 22, 5);
        using (var fonte = new Font("Segoe UI", 12f, FontStyle.Bold, GraphicsUnit.Point))
        using (var formato = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
        using (var pincel = new SolidBrush(Cor(Color.White, 255)))
            g.DrawString("T", fonte, pincel, new RectangleF(-11, -9, 22, 22), formato);
        g.Restore(antes);
        Barras(g, Color.FromArgb(150, 156, 255));
    }

    void IcMessenger(Graphics g)
    {
        var azul = Color.FromArgb(0, 132, 255);
        double p = (t * 0.9) % 1.0;
        using (var anel = Traco(Cor(azul, (int)(150 * (1 - p))), 1.4f))
            g.DrawEllipse(anel, -16 - (float)p * 5, -11 - (float)p * 5, 22 + (float)p * 10, 22 + (float)p * 10);
        var antes = g.Save();
        g.TranslateTransform(-5, 0);
        Disco(g, Cor(azul, 255), 0, 0, 11.3f);
        using (var cauda = new SolidBrush(Cor(azul, 255)))
            g.FillPolygon(cauda, new[] { new PointF(-9, 5), new PointF(-12.5f, 13), new PointF(-3, 10) });
        using (var raio = new SolidBrush(Cor(Color.White, 255)))
            g.FillPolygon(raio, new[] { new PointF(-6.5f, 3.4f), new PointF(-1, -3.2f), new PointF(1.4f, -0.4f),
                                        new PointF(6.5f, -3.4f), new PointF(1, 3.2f), new PointF(-1.4f, 0.4f) });
        g.Restore(antes);
        Barras(g, azul);
    }

    // Envelope that opens and lets the letter out.
    void IcEmail(Graphics g)
    {
        float k = (float)(0.5 + 0.5 * Math.Sin(t * 3));
        float ponta = 3.5f - 16f * k;
        var claro = Color.FromArgb(214, 221, 240);
        var corpo = new[] { new PointF(-13, -5), new PointF(13, -5), new PointF(13, 11), new PointF(-13, 11) };
        var aba = new[] { new PointF(-13, -5), new PointF(13, -5), new PointF(0, ponta) };
        if (k > 0.5f)
            using (var p = new SolidBrush(Cor(claro, 255))) g.FillPolygon(p, aba);
        float ly = 5 - 15 * k;
        Bloco(g, Cor(Color.White, 255), -8, ly, 16, 12, 1.5f);
        Bloco(g, Cor(Laranja, 255), -5.5f, ly + 3, 11, 1.7f, 0.8f);
        Bloco(g, Cor(Laranja, 200), -5.5f, ly + 6.4f, 7, 1.7f, 0.8f);
        using (var p = new SolidBrush(Cor(Creme, 255))) g.FillPolygon(p, corpo);
        using (var l = Traco(Cor(Laranja, 255), 1.3f))
        {
            g.DrawLine(l, -13, 11, -2.5f, 3);
            g.DrawLine(l, 13, 11, 2.5f, 3);
            g.DrawPolygon(l, corpo);
        }
        if (k <= 0.5f)
        {
            using (var p = new SolidBrush(Cor(claro, 255))) g.FillPolygon(p, aba);
            using (var l = Traco(Cor(Laranja, 255), 1.3f)) g.DrawPolygon(l, aba);
        }
    }

    // Phone with a tapping ripple and radio waves.
    void IcCelular(Graphics g)
    {
        var antes = g.Save();
        g.TranslateTransform(-5, 0);
        Bloco(g, Cor(Creme, 255), -7.5f, -13, 15, 26, 3.5f);
        Bloco(g, Cor(Marinho, 255), -6, -10.5f, 12, 19, 1.8f);
        Bloco(g, Cor(Tom(255), (int)(110 + 40 * Math.Sin(t * 4))), -6, -10.5f, 12, 19, 1.8f);
        Disco(g, Cor(Creme, 255), 0, 11, 1);
        double p = (t * 1.2) % 1.0;
        using (var anel = Traco(Cor(Creme, (int)(230 * (1 - p))), 1.4f))
            g.DrawEllipse(anel, -(float)p * 7, 0 - (float)p * 7, (float)p * 14, (float)p * 14);
        Disco(g, Cor(Creme, 255), 0, 0, 1.6f);
        g.Restore(antes);
        for (int i = 0; i < 3; i++)
        {
            float v = (float)Math.Max(0, Math.Sin(t * 4 - i * 0.9));
            float r = 6 + i * 4.2f;
            using (var arco = Traco(Cor(Laranja, (int)(70 + 185 * v)), 1.6f))
                g.DrawArc(arco, 2 - r, -r, r * 2, r * 2, -38, 76);
        }
    }

    // Gamepad that wiggles while the buttons blink.
    void IcJogo(Graphics g)
    {
        var antes = g.Save();
        g.TranslateTransform(0, (float)Math.Sin(t * 6) * 0.8f);
        g.RotateTransform((float)Math.Sin(t * 3.2) * 4f);
        var corpo = Cor(Creme, 255);
        Bloco(g, corpo, -14, -7.5f, 28, 15, 7);
        Disco(g, corpo, -9.5f, 5.5f, 6);
        Disco(g, corpo, 9.5f, 5.5f, 6);
        var escuro = Cor(Marinho, 235);
        Bloco(g, escuro, -12.6f, -1.2f, 7.2f, 2.4f, 1.1f);
        Bloco(g, escuro, -10.2f, -3.6f, 2.4f, 7.2f, 1.1f);
        int vez = (int)(t * 5) % 4;
        float[,] pos = { { 8, -3.4f }, { 11.4f, 0 }, { 8, 3.4f }, { 4.6f, 0 } };
        Color[] cores = { Color.FromArgb(120, 214, 140), Color.FromArgb(235, 105, 105),
                          Color.FromArgb(120, 180, 255), Laranja };
        for (int i = 0; i < 4; i++)
            Disco(g, i == vez ? Cor(cores[i], 255) : Cor(Marinho, 150), pos[i, 0], pos[i, 1], 1.7f);
        Disco(g, Cor(Marinho, 120), -3, 3.4f, 1.9f);
        Disco(g, Cor(Marinho, 120), 3, 3.4f, 1.9f);
        g.Restore(antes);
    }

    // Terminal that types line after line.
    void IcTerminal(Graphics g)
    {
        Bloco(g, Cor(Color.FromArgb(10, 14, 24), 255), -15, -11, 30, 22, 3.5f);
        using (var l = Traco(Cor(Creme, 210), 1.2f))
        using (var caminho = Retangulo(new RectangleF(-15, -11, 30, 22), 3.5f)) g.DrawPath(l, caminho);
        Disco(g, Cor(Color.FromArgb(235, 105, 105), 255), -12, -8, 0.95f);
        Disco(g, Cor(Color.FromArgb(255, 200, 80), 255), -9.4f, -8, 0.95f);
        Disco(g, Cor(Color.FromArgb(110, 214, 140), 255), -6.8f, -8, 0.95f);
        double ciclo = (t * 1.5) % 4.6;
        int atual = (int)ciclo;
        float parte = (float)(ciclo - atual);
        float[] largura = { 12, 8, 14, 9 };
        for (int i = 0; i < 4; i++)
        {
            if (i > atual) break;
            float y = -3.2f + i * 5.2f;
            using (var seta = Traco(Cor(Laranja, 255), 1.2f))
                g.DrawLines(seta, new[] { new PointF(-12, y - 1.7f), new PointF(-10, y), new PointF(-12, y - 1.7f + 3.4f) });
            float w = largura[i] * (i < atual ? 1f : Math.Min(1f, parte * 1.25f));
            Bloco(g, Cor(Creme, 230), -8, y - 0.9f, w, 1.8f, 0.9f);
            if (i == atual && ((int)(t * 4) % 2 == 0)) Bloco(g, Cor(Laranja, 255), -8 + w + 1, y - 2, 2.2f, 4, 0.6f);
        }
    }

    // A page being written by a pencil (or searched by a magnifier).
    void IcArquivo(Graphics g, bool busca)
    {
        var pagina = new[] { new PointF(-9, -12), new PointF(3, -12), new PointF(9, -6), new PointF(9, 12), new PointF(-9, 12) };
        using (var p = new SolidBrush(Cor(Creme, 255))) g.FillPolygon(p, pagina);
        using (var p = new SolidBrush(Cor(Color.FromArgb(188, 198, 224), 255)))
            g.FillPolygon(p, new[] { new PointF(3, -12), new PointF(3, -6), new PointF(9, -6) });
        float[] largura = { 11, 11, 11, 7 };
        double total = busca ? 4 : (t * 0.6) % 1.0 * 4.4;
        for (int i = 0; i < 4; i++)
        {
            float f = (float)Math.Max(0, Math.Min(1, total - i));
            if (f > 0) Bloco(g, Cor(Marinho, 150), -5.5f, -3.4f + i * 4.6f, Math.Max(1.8f, largura[i] * f), 1.8f, 0.9f);
        }
        if (busca)
        {
            float mx = 3 + (float)Math.Sin(t * 1.8) * 5, my = 2 + (float)Math.Cos(t * 1.3) * 5;
            using (var cabo = Traco(Cor(Laranja, 255), 2.6f)) g.DrawLine(cabo, mx + 3.4f, my + 3.4f, mx + 7, my + 7);
            Disco(g, Cor(Color.White, 90), mx, my, 4.8f);
            using (var aro = Traco(Cor(Laranja, 255), 2f)) g.DrawEllipse(aro, mx - 4.8f, my - 4.8f, 9.6f, 9.6f);
        }
        else
        {
            int i = Math.Min(3, (int)total);
            float f = (float)Math.Min(1, total - i);
            float px = -5.5f + largura[i] * f, py = -2.5f + i * 4.6f;
            using (var corpo = Traco(Cor(Laranja, 255), 3.4f)) g.DrawLine(corpo, px + 2.4f, py - 2.4f, px + 8.4f, py - 8.4f);
            using (var ponta = Traco(Cor(Marinho, 255), 1.6f)) g.DrawLine(ponta, px, py, px + 2.2f, py - 2.2f);
        }
    }

    // Anything else: a gear.
    void IcEngrenagem(Graphics g)
    {
        var antes = g.Save();
        g.RotateTransform((float)(t * 70 % 360));
        var corpo = Cor(Creme, 255);
        Disco(g, corpo, 0, 0, 8.2f);
        for (int i = 0; i < 8; i++)
        {
            g.RotateTransform(45);
            using (var p = new SolidBrush(corpo)) g.FillRectangle(p, -2.1f, -11.6f, 4.2f, 5);
        }
        Disco(g, Cor(Marinho, 255), 0, 0, 3.3f);
        g.Restore(antes);
    }

    // The wordmark of the logo (N Y in orange, X in cream) and the name of the state.
    void Etiqueta(Graphics g)
    {
        using (var marca = new Font("Segoe UI", 8.5f, FontStyle.Bold, GraphicsUnit.Point))
        {
            using (var pincel = new SolidBrush(Color.FromArgb(235, Laranja)))
                g.DrawString("NY", marca, pincel, 21, 15);
            using (var pincel = new SolidBrush(Color.FromArgb(235, Creme)))
                g.DrawString("X", marca, pincel, 21 + g.MeasureString("NY", marca).Width - 5, 15);
        }
        var texto = Nomes[Estado];
        using (var fonte = new Font("Segoe UI Semibold", 9.5f, FontStyle.Regular, GraphicsUnit.Point))
        {
            var tam = g.MeasureString(texto, fonte);
            var etiqueta = new RectangleF(80 - tam.Width / 2 - 14, 152, tam.Width + 28, 22);
            using (var caminho = Retangulo(etiqueta, 11))
            {
                using (var fundo = new SolidBrush(Color.FromArgb(214, 12, 17, 28)))
                    g.FillPath(fundo, caminho);
                using (var lapis = new Pen(Color.FromArgb(70, Laranja), 1f))
                    g.DrawPath(lapis, caminho);
            }
            float pulso = 3.4f + 0.9f * (float)Math.Sin(t * 4);
            using (var ponto = new SolidBrush(Tom(255)))
                g.FillEllipse(ponto, etiqueta.X + 11 - pulso, etiqueta.Y + 11 - pulso, pulso * 2, pulso * 2);
            using (var pincel = new SolidBrush(Creme))
            using (var formato = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(texto, fonte, pincel,
                    new RectangleF(etiqueta.X + 14, etiqueta.Y, etiqueta.Width - 14, etiqueta.Height), formato);
        }
    }

    // The six eye styles on the same face (listening), with their numbers.
    public static void CapturarOlhos(string pasta)
    {
        Directory.CreateDirectory(pasta);
        float f = 2.5f;
        int w = (int)(L * f), h = (int)(A * f), rodape = 44;
        using (var folha = new Bitmap(w * 3, (h + rodape) * 2))
        using (var gf = Graphics.FromImage(folha))
        {
            gf.Clear(Color.FromArgb(52, 54, 64));
            gf.SmoothingMode = SmoothingMode.AntiAlias;
            gf.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            for (int i = 1; i <= 6; i++)
            {
                EstiloOlho = i;
                var cena = new Cena();
                cena.Definir("ouvindo");
                for (int q = 0; q < 75; q++) cena.Avancar(1 / 30.0);
                using (var quadro = new Bitmap(w, h, PixelFormat.Format32bppPArgb))
                using (var g = Graphics.FromImage(quadro))
                {
                    g.Clear(Color.Transparent);
                    g.ScaleTransform(f, f);
                    cena.Desenhar(g, f);
                    quadro.Save(Path.Combine(pasta, "olho" + i + ".png"), ImageFormat.Png);
                    int cx = ((i - 1) % 3) * w, cy = ((i - 1) / 3) * (h + rodape);
                    gf.DrawImage(quadro, cx, cy);
                    using (var fonte = new Font("Segoe UI", 20f, FontStyle.Bold, GraphicsUnit.Point))
                    using (var formato = new StringFormat { Alignment = StringAlignment.Center })
                        gf.DrawString(i + " - " + NomesOlho[i], fonte, Brushes.White, new RectangleF(cx, cy + h + 2, w, rodape), formato);
                }
            }
            folha.Save(Path.Combine(pasta, "eyes.png"), ImageFormat.Png);
        }
        EstiloOlho = 1;
    }

    // One PNG per state plus a contact sheet, drawn on a neutral background.
    public static void Capturar(string pasta)
    {
        Directory.CreateDirectory(pasta);
        float f = 2f;
        int n = Estados.Length;
        using (var folha = new Bitmap((int)(L * f) * 4, (int)(A * f) * 2))
        using (var gf = Graphics.FromImage(folha))
        {
            gf.Clear(Color.FromArgb(52, 54, 64));
            for (int i = 0; i < n; i++)
            {
                var cena = new Cena();
                cena.Definir(Estados[i]);
                for (int q = 0; q < 70; q++) cena.Avancar(1 / 30.0);        // 2.3 s into the state
                using (var quadro = new Bitmap((int)(L * f), (int)(A * f), PixelFormat.Format32bppPArgb))
                using (var g = Graphics.FromImage(quadro))
                {
                    g.Clear(Color.Transparent);
                    g.ScaleTransform(f, f);
                    cena.Desenhar(g, f);
                    quadro.Save(Path.Combine(pasta, Estados[i] + ".png"), ImageFormat.Png);
                    gf.DrawImage(quadro, (i % 4) * (int)(L * f), (i / 4) * (int)(A * f));
                }
            }
            folha.Save(Path.Combine(pasta, "sheet.png"), ImageFormat.Png);
        }
        // Activity icons while working.
        int na = Atividades.Length, cols = 5, linhas = (na + cols - 1) / cols;
        using (var folha = new Bitmap((int)(L * f) * cols, (int)(A * f) * linhas))
        using (var gf = Graphics.FromImage(folha))
        {
            gf.Clear(Color.FromArgb(52, 54, 64));
            for (int i = 0; i < na; i++)
            {
                var cena = new Cena();
                cena.Definir("trabalhando " + Atividades[i]);
                for (int q = 0; q < 52; q++) cena.Avancar(1 / 30.0);
                using (var quadro = new Bitmap((int)(L * f), (int)(A * f), PixelFormat.Format32bppPArgb))
                using (var g = Graphics.FromImage(quadro))
                {
                    g.Clear(Color.Transparent);
                    g.ScaleTransform(f, f);
                    cena.Desenhar(g, f);
                    gf.DrawImage(quadro, (i % cols) * (int)(L * f), (i / cols) * (int)(A * f));
                }
            }
            folha.Save(Path.Combine(pasta, "activities.png"), ImageFormat.Png);
        }
        // Mouse reactions: pat while listening, pat while asleep, being dragged, hover.
        using (var folha = new Bitmap((int)(L * f) * 4, (int)(A * f)))
        using (var gf = Graphics.FromImage(folha))
        {
            gf.Clear(Color.FromArgb(52, 54, 64));
            for (int i = 0; i < 4; i++)
            {
                var cena = new Cena();
                cena.Definir(i == 1 ? "dormindo" : "ouvindo");
                for (int q = 0; q < 70; q++) cena.Avancar(1 / 30.0);
                if (i == 0 || i == 1) { cena.Carinho(); for (int q = 0; q < 14; q++) cena.Avancar(1 / 30.0); }
                if (i == 2) { cena.Carregada = true; cena.Inclinar(8); for (int q = 0; q < 20; q++) cena.Avancar(1 / 30.0); }
                if (i == 3) { cena.Passando = true; cena.Mirando = true; cena.MiraX = 1; cena.MiraY = -0.6f; for (int q = 0; q < 20; q++) cena.Avancar(1 / 30.0); }
                using (var quadro = new Bitmap((int)(L * f), (int)(A * f), PixelFormat.Format32bppPArgb))
                using (var g = Graphics.FromImage(quadro))
                {
                    g.Clear(Color.Transparent);
                    g.ScaleTransform(f, f);
                    cena.Desenhar(g, f);
                    gf.DrawImage(quadro, i * (int)(L * f), 0);
                }
            }
            folha.Save(Path.Combine(pasta, "reactions.png"), ImageFormat.Png);
        }
    }
}

class Janela : Form
{
    [StructLayout(LayoutKind.Sequential)] struct Ponto { public int x, y; }
    [StructLayout(LayoutKind.Sequential)] struct Tamanho { public int cx, cy; }
    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    struct Mistura { public byte Op, Flags, Alfa, Formato; }
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool UpdateLayeredWindow(IntPtr hwnd, IntPtr dst, IntPtr pptDst, ref Tamanho tam,
        IntPtr src, ref Ponto pptSrc, int chave, ref Mistura mistura, int flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr objeto);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr objeto);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr w, IntPtr l);

    const int WS_EX_LAYERED = 0x80000, WS_EX_TOOLWINDOW = 0x80, WS_EX_NOACTIVATE = 0x08000000;
    const int WM_NCHITTEST = 0x84, WM_NCLBUTTONDBLCLK = 0xA3, WM_NCRBUTTONUP = 0xA5, WM_EXITSIZEMOVE = 0x232;
    const int HTCAPTION = 2;

    static readonly string Dados = Path.Combine(
        Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? ".", "Nyx");
    readonly string arquivoEstado = Path.Combine(Dados, "state.txt");
    readonly string arquivoConfig = Path.Combine(Dados, "face.ini");
    readonly string arquivoComando = Path.Combine(Dados, "command.txt");

    readonly Cena cena = new Cena();
    readonly System.Windows.Forms.Timer relogio = new System.Windows.Forms.Timer();
    readonly Stopwatch cronometro = Stopwatch.StartNew();
    readonly int pai;
    readonly bool demo;
    float escala = 1f;                     // user size: 0.75, 1, 1.4
    float dpi = 1f;
    double ultimo;
    long ultimaLeitura;
    DateTime ultimaMudanca = DateTime.MinValue;
    int verificacoes;
    Bitmap quadro;
    Point cliqueEm;                        // where the left button went down (screen)
    bool apertado;
    Point cursorAntes;
    double cursorMexeuEm = -100;
    int esquerdaAntes;

    public Janela(int pai, string pos, bool demo)
    {
        this.pai = pai;
        this.demo = demo;
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        TopMost = true;
        StartPosition = FormStartPosition.Manual;
        Text = "Nyx";

        using (var g = CreateGraphics()) dpi = g.DpiX / 96f;
        LerConfig(pos);
        AplicarTamanho();

        var menu = new ContextMenuStrip();
        var acordar = new ToolStripMenuItem("Acordar agora (como dizer Olá Nyx)");
        acordar.Click += delegate { Comando("acordar"); };
        var pausar = new ToolStripMenuItem("Pausar a escuta");
        pausar.Click += delegate { Comando(cena.Nome == "pausada" ? "retomar" : "pausar"); };
        menu.Items.Add(acordar);
        menu.Items.Add(pausar);
        menu.Items.Add(new ToolStripSeparator());
        var olhos = new ToolStripMenuItem("Olhos");
        for (int i = 1; i <= 6; i++)
        {
            int modelo = i;
            olhos.DropDownItems.Add(i + " - " + Cena.NomesOlho[i], null, delegate { Cena.EstiloOlho = modelo; SalvarConfig(); });
        }
        menu.Items.Add(olhos);
        var tamanhos = new ToolStripMenuItem("Tamanho");
        string[] nomes = { "Pequeno", "Médio", "Grande" };
        float[] valores = { 0.75f, 1f, 1.4f };
        for (int i = 0; i < 3; i++)
        {
            float v = valores[i];
            tamanhos.DropDownItems.Add(nomes[i], null, delegate { Redimensionar(v); });
        }
        menu.Items.Add(tamanhos);
        menu.Items.Add("Fechar a carinha", null, delegate { Close(); });
        menu.Opening += delegate
        {
            acordar.Enabled = !demo && cena.Nome == "dormindo";
            bool pausada = cena.Nome == "pausada";
            pausar.Text = pausada ? "Retomar a escuta" : "Pausar a escuta";
            pausar.Enabled = !demo && (pausada || cena.Nome == "dormindo");
            for (int i = 0; i < olhos.DropDownItems.Count; i++)
                ((ToolStripMenuItem)olhos.DropDownItems[i]).Checked = Cena.EstiloOlho == i + 1;
        };
        ContextMenuStrip = menu;

        relogio.Interval = 33;
        relogio.Tick += delegate { Passo(); };
        relogio.Start();
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    protected override CreateParams CreateParams
    {
        get
        {
            var cp = base.CreateParams;
            cp.ExStyle |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
            return cp;
        }
    }

    void AplicarTamanho()
    {
        float f = escala * dpi;
        Size = new Size((int)(Cena.L * f), (int)(Cena.A * f));
        if (quadro != null) quadro.Dispose();
        quadro = new Bitmap(Width, Height, PixelFormat.Format32bppPArgb);
    }

    void LerConfig(string pos)
    {
        int x = int.MinValue, y = int.MinValue;
        try
        {
            if (File.Exists(arquivoConfig))
                foreach (var linha in File.ReadAllLines(arquivoConfig))
                {
                    var p = linha.Split('=');
                    if (p.Length != 2) continue;
                    float v;
                    if (!float.TryParse(p[1], NumberStyles.Float, CultureInfo.InvariantCulture, out v)) continue;
                    if (p[0] == "x") x = (int)v; else if (p[0] == "y") y = (int)v; else if (p[0] == "escala" && v > 0.3f && v < 4f) escala = v; else if (p[0] == "olho" && v >= 1 && v <= 6) Cena.EstiloOlho = (int)v;
                }
        }
        catch (IOException) { }
        if (pos != null)
        {
            var p = pos.Split(',');
            int px, py;
            if (p.Length == 2 && int.TryParse(p[0], out px) && int.TryParse(p[1], out py)) { x = px; y = py; }
        }
        var ponto = new Point(x, y);
        bool visivel = false;
        foreach (var tela in Screen.AllScreens) if (tela.WorkingArea.Contains(ponto)) visivel = true;
        if (!visivel)                                         // first run, or the monitor is gone
        {
            var area = Screen.PrimaryScreen.WorkingArea;
            x = area.Right - (int)(Cena.L * escala * dpi) - 24;
            y = area.Bottom - (int)(Cena.A * escala * dpi) - 24;
        }
        Location = new Point(x, y);
    }

    void SalvarConfig()
    {
        try
        {
            Directory.CreateDirectory(Dados);
            File.WriteAllText(arquivoConfig, string.Format(CultureInfo.InvariantCulture,
                "x={0}\ny={1}\nescala={2}\nolho={3}\n", Left, Top, escala, Cena.EstiloOlho));
        }
        catch (IOException) { }
    }

    void LerEstado()
    {
        if (demo)
        {
            double seg = cronometro.Elapsed.TotalSeconds;
            string demoEstado = Cena.Estados[(int)(seg / 3.5) % Cena.Estados.Length];
            if (demoEstado == "trabalhando")
                demoEstado += " " + Cena.Atividades[(int)(seg / 1.2) % Cena.Atividades.Length];
            cena.Definir(demoEstado);
            return;
        }
        try
        {
            var info = new FileInfo(arquivoEstado);
            if (!info.Exists) { cena.Definir("dormindo"); return; }
            if (info.LastWriteTimeUtc.Ticks == ultimaLeitura) return;
            ultimaLeitura = info.LastWriteTimeUtc.Ticks;
            using (var f = new FileStream(arquivoEstado, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var r = new StreamReader(f))
                cena.Definir(r.ReadToEnd().Trim().ToLowerInvariant());
        }
        catch (IOException) { ultimaLeitura = 0; }         // being replaced right now: try again next tick
        catch (UnauthorizedAccessException) { ultimaLeitura = 0; }
    }

    void Passo()
    {
        double agora = cronometro.Elapsed.TotalSeconds;
        double dt = Math.Min(0.1, agora - ultimo);
        ultimo = agora;
        LerEstado();
        Interagir(dt);
        cena.Avancar(dt);
        Pintar();
        if (++verificacoes % 30 == 0 && pai != 0)
        {
            try { if (Process.GetProcessById(pai).HasExited) Close(); }
            catch (ArgumentException) { Close(); }             // no such process any more
        }
    }

    void Pintar()
    {
        if (quadro == null || !IsHandleCreated) return;
        using (var g = Graphics.FromImage(quadro))
        {
            g.CompositingMode = CompositingMode.SourceCopy;
            g.Clear(Color.Transparent);
            g.CompositingMode = CompositingMode.SourceOver;
            g.ScaleTransform(escala * dpi, escala * dpi);
            cena.Desenhar(g, escala * dpi);
        }
        IntPtr tela = GetDC(IntPtr.Zero), memoria = CreateCompatibleDC(tela);
        IntPtr bmp = quadro.GetHbitmap(Color.FromArgb(0)), antigo = SelectObject(memoria, bmp);
        try
        {
            var tam = new Tamanho { cx = quadro.Width, cy = quadro.Height };
            var origem = new Ponto();
            var mistura = new Mistura { Op = 0, Flags = 0, Alfa = 255, Formato = 1 };   // AC_SRC_OVER, AC_SRC_ALPHA
            UpdateLayeredWindow(Handle, tela, IntPtr.Zero, ref tam, memoria, ref origem, 0, ref mistura, 2);
        }
        finally
        {
            SelectObject(memoria, antigo);
            DeleteObject(bmp);
            DeleteDC(memoria);
            ReleaseDC(IntPtr.Zero, tela);
        }
    }

    // Tells nyx.py (or the conversation) what to do: acordar, pausar, retomar, parar.
    void Comando(string ordem)
    {
        if (demo) return;
        try
        {
            Directory.CreateDirectory(Dados);
            var temporario = arquivoComando + ".tmp";
            File.WriteAllText(temporario, ordem);
            if (File.Exists(arquivoComando)) File.Delete(arquivoComando);
            File.Move(temporario, arquivoComando);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    void Redimensionar(float nova)
    {
        var centro = new Point(Left + Width / 2, Top + Height / 2);
        escala = Math.Max(0.5f, Math.Min(2.4f, nova));
        AplicarTamanho();
        Location = new Point(centro.X - Width / 2, centro.Y - Height / 2);
        SalvarConfig();
    }

    // Eyes follow the pointer while it moves; she leans with the window while it is dragged.
    void Interagir(double dt)
    {
        var c = Cursor.Position;
        if (c != cursorAntes) { cursorAntes = c; cursorMexeuEm = cronometro.Elapsed.TotalSeconds; }
        float f = escala * dpi;
        float dx = c.X - (Left + Width / 2f), dy = c.Y - (Top + Height * 0.45f);
        double longe = Math.Sqrt(dx * dx + dy * dy);
        cena.Mirando = longe < 1000 * f && cronometro.Elapsed.TotalSeconds - cursorMexeuEm < 4;
        cena.MiraX = Math.Max(-1f, Math.Min(1f, dx / (150 * f)));
        cena.MiraY = Math.Max(-1f, Math.Min(1f, dy / (150 * f)));
        float vx = dt > 0 ? (float)((Left - esquerdaAntes) / dt) : 0;
        esquerdaAntes = Left;
        cena.Inclinar(Math.Max(-9f, Math.Min(9f, vx / (45 * f))));
    }

    protected override void OnMouseEnter(EventArgs e) { cena.Passando = true; base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { cena.Passando = false; base.OnMouseLeave(e); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Left) { apertado = true; cliqueEm = Cursor.Position; }
        base.OnMouseDown(e);
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        // Drag only after a few pixels, so that a click stays a click.
        if (apertado && (MouseButtons & MouseButtons.Left) != 0)
        {
            var c = Cursor.Position;
            if (Math.Abs(c.X - cliqueEm.X) + Math.Abs(c.Y - cliqueEm.Y) > 5)
            {
                apertado = false;
                ReleaseCapture();
                cena.Carregada = true;
                SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero);        // WM_NCLBUTTONDOWN, HTCAPTION: the system moves the window
                cena.Carregada = false;
                SalvarConfig();
            }
        }
        base.OnMouseMove(e);
    }

    protected override void OnMouseUp(MouseEventArgs e) { apertado = false; base.OnMouseUp(e); }

    // Click: a pat (or, while she talks, "stop"). Double click while asleep: wake her up.
    protected override void OnMouseClick(MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Left)
        {
            if (cena.Nome == "falando") Comando("parar");
            cena.Carinho();
        }
        base.OnMouseClick(e);
    }

    protected override void OnMouseDoubleClick(MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Left && cena.Nome == "dormindo") Comando("acordar");
        base.OnMouseDoubleClick(e);
    }

    protected override void OnMouseWheel(MouseEventArgs e)
    {
        Redimensionar(escala * (e.Delta > 0 ? 1.08f : 0.926f));
        base.OnMouseWheel(e);
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        relogio.Stop();
        base.OnFormClosed(e);
    }
}
