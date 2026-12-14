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

    // face.log says why the face left the screen.
    public static void Registrar(string texto)
    {
        try
        {
            var dados = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? ".", "Nyx");
            Directory.CreateDirectory(dados);
            File.AppendAllText(Path.Combine(dados, "face.log"), DateTime.Now + " " + texto + Environment.NewLine);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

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
                Registrar(e.Exception.ToString());
                Environment.Exit(1);                          // a face that cannot draw must not hang around
            };
            Application.EnableVisualStyles();
            Registrar("opened, pid " + System.Diagnostics.Process.GetCurrentProcess().Id + ", --pai " + pai);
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
        { "dormindo", "acordando", "ouvindo", "pensando", "trabalhando", "falando", "erro", "pausada", "mudo" };
    static readonly string[] Nomes =
        { "Dormindo", "Acordando", "Ouvindo", "Pensando", "Trabalhando", "Falando", "Sem microfone", "Pausada", "Microfone cortado" };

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
        Color.FromArgb(186, 150, 230),    // mudo: soft violet (awake, microphone cut)
    };
    // How alive the circuits look in each state.
    // How strongly the tint colors the navy background (the cream of "falando" would turn it grey).
    static readonly float[] Mistura = { 0.18f, 0.30f, 0.26f, 0.26f, 0.26f, 0.10f, 0.26f, 0.08f, 0.12f };
    static readonly float[] Vida = { 0.25f, 1f, 0.7f, 0.85f, 1f, 0.9f, 0.6f, 0.12f, 0.3f };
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
    float[] peso = new float[9];             // how much each state's weather shows (cross-fade)
    float vida = 0.25f;                      // how alive the circuits look (smoothed)
    float voz;                               // 0..1 how open the mouth is while talking
    float abertura = 0f;                     // eyelids: 0 closed, 1 open
    float olhaX, olhaY, alvoX, alvoY;
    double proximoPiscar = 2.5, proximoOlhar = 1.5, piscadaDesde = -1;
    readonly Random acaso = new Random();
    Bitmap camada;                           // the scene is drawn here, then clipped to the rounded panel
    readonly Selva selva = new Selva();      // "mudo": the full-body jaguar scenes
    float naSelva;                           // 0 face .. 1 jungle (smoothed; the switch fades through dark)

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
        if (Estado == 8 && naSelva < 0.5f) selva.Comecar();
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
        naSelva += ((Estado == 8 ? 1f : 0f) - naSelva) * (float)(1 - Math.Exp(-dt * 4));
        if (Estado == 8) selva.Avancar(dt);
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
            if (naSelva > 0.5f) selva.Desenhar(gc, t, Tom(255)); else Onca(gc);
            float troca = 1 - Math.Abs(2 * naSelva - 1);          // face <-> jungle: fade through dark
            if (troca > 0.01f)
                using (var noite = new SolidBrush(Color.FromArgb((int)(255 * Math.Min(1f, troca * 1.15f)), Marinho)))
                    gc.FillRectangle(noite, 0, 0, L, A);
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

    public static void CoracaoPublico(Graphics g, float x, float y, float s, Color c) { Coracao(g, x, y, s, c); }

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
            case 8:   // microphone cut inside a conversation: same icon, over the jungle scenes
                if (Estado == 8)                                          // a dark badge keeps it readable over any scene
                    using (var fundo = new SolidBrush(Color.FromArgb(215, 12, 17, 28)))
                    using (var borda = new Pen(Color.FromArgb(200, Laranja), 1.4f))
                    {
                        g.FillEllipse(fundo, cx - 16, 7, 32, 32);
                        g.DrawEllipse(borda, cx - 16, 7, 32, 32);
                    }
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
        if (c > 0.05 && c < 0.4)       // GDI+ throws OutOfMemory on a pen drawing a near-zero ellipse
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
        if (p > 0.05)                  // same GDI+ failure as in the browser icon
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
        CapturarSelva(pasta);
    }

    // Microphone cut: six frames of each jungle scene, one scene per row (jungle.png).
    public static void CapturarSelva(string pasta)
    {
        float f = 2f;
        int w = (int)(L * f), h = (int)(A * f), n = Selva.Cenas.Length, cols = 6;
        using (var folha = new Bitmap(w * cols, h * n))
        using (var gf = Graphics.FromImage(folha))
        {
            gf.Clear(Color.FromArgb(52, 54, 64));
            for (int i = 0; i < n; i++)
                for (int k = 0; k < cols; k++)
                {
                    var cena = new Cena();
                    cena.Definir("mudo");
                    for (int q = 0; q < 60; q++) cena.Avancar(1 / 30.0);
                    double d = Selva.Duracao[i];
                    cena.selva.Forcar(i, 0.6 + (d - 1.2) * k / (cols - 1));
                    using (var quadro = new Bitmap(w, h, PixelFormat.Format32bppPArgb))
                    using (var g = Graphics.FromImage(quadro))
                    {
                        g.Clear(Color.Transparent);
                        g.ScaleTransform(f, f);
                        cena.Desenhar(g, f);
                        gf.DrawImage(quadro, k * w, i * h);
                    }
                }
            folha.Save(Path.Combine(pasta, "jungle.png"), ImageFormat.Png);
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
        pausar.Click += delegate
        {
            // "mudo": the conversation cut the microphone; "microfone" turns it back on.
            Comando(cena.Nome == "mudo" ? "microfone" : cena.Nome == "pausada" ? "retomar" : "pausar");
        };
        menu.Items.Add(acordar);
        menu.Items.Add(pausar);
        var escrever = new ToolStripMenuItem("Escrever para a Nyx (chat)");
        escrever.Click += delegate { AbrirChat(); };
        menu.Items.Add(escrever);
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
        menu.Items.Add("Fechar a carinha", null, delegate { Encerrar("closed from its menu"); });
        menu.Opening += delegate
        {
            acordar.Enabled = !demo && cena.Nome == "dormindo";
            bool pausada = cena.Nome == "pausada";
            bool mudo = cena.Nome == "mudo";
            pausar.Text = mudo ? "Ligar o microfone" : pausada ? "Retomar a escuta" : "Pausar a escuta";
            pausar.Enabled = !demo && (pausada || mudo || cena.Nome == "dormindo");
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
        // A frame that GDI+ refuses to draw is skipped: it must not take the face off the screen.
        try { Pintar(); }
        catch (OutOfMemoryException e) { FalhaDeDesenho(e); }
        catch (ArgumentException e) { FalhaDeDesenho(e); }
        catch (ExternalException e) { FalhaDeDesenho(e); }
        if (++verificacoes % 30 == 0 && pai != 0)
        {
            try { if (Process.GetProcessById(pai).HasExited) Encerrar("nyx.py (--pai) ended"); }
            catch (ArgumentException) { Encerrar("nyx.py (--pai) ended"); }   // no such process any more
        }
    }

    int falhas;
    string motivo;

    void FalhaDeDesenho(Exception e)
    {
        if (++falhas <= 3) Programa.Registrar("frame skipped (" + cena.Nome + "): " + e);
    }

    void Encerrar(string porque)
    {
        motivo = porque;
        Close();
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
    // The chat window (assistente\chat_server.py open), from the install folder next to this exe.
    void AbrirChat()
    {
        if (demo) return;
        var pasta = Path.Combine(Application.StartupPath, "assistente");
        var python = Path.Combine(pasta, @"venv\Scripts\pythonw.exe");
        if (!File.Exists(python)) return;
        try
        {
            var inicio = new ProcessStartInfo(python, "chat_server.py open");
            inicio.WorkingDirectory = pasta;
            inicio.UseShellExecute = false;
            inicio.CreateNoWindow = true;
            Process.Start(inicio);
        }
        catch (Exception) { }
    }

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
        if (e.Button == MouseButtons.Left && cena.Nome == "mudo") Comando("microfone");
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
        Programa.Registrar("closed: " + (motivo ?? e.CloseReason.ToString()));
        base.OnFormClosed(e);
    }
}

// ---- Microphone cut ("mudo"): the jaguar in the jungle ----
// While the microphone is cut the face gives way to a full-body jaguar in the same low-poly
// style as the logo (flat orange facets, navy edges, circuit traces in the state's tint),
// living little scenes in a random rotation. Pure vector drawing in the 160x192 logical canvas.

// Where every part of the jaguar is. Coordinates in the body frame: facing right, y down,
// body center at 0,0, standing paws at y = 24.
class Pose
{
    public float X, Y, Ang, Esc = 1f, Lado = 1f;    // Ang in degrees, + = nose down; Lado -1 faces left
    public float CabX, CabY, CabAng, CabEsc = 1f;     // head offset and tilt (+ = nose down)
    public PointF[] Pata = new PointF[4];             // paw targets: front near, front far, hind near, hind far
    public PointF Punho = new PointF(0, -3.5f);       // wrist relative to the front paw
    public PointF Jarrete = new PointF(-4, -9.5f);    // hock relative to the hind paw
    // CaudaVel must stay constant within a scene (the wave phase is t * CaudaVel); Agita adds a quick tip twitch.
    public float CaudaAng = 125, CaudaCurva = 7, CaudaOnda = 9, CaudaVel = 2.2f, Agita;
    public float Olho = 1f, Boca, Orelha, Respira;
    public bool Filhote;

    public Pose()
    {
        Pata[0] = new PointF(18, 24); Pata[1] = new PointF(22, 24);
        Pata[2] = new PointF(-21, 24); Pata[3] = new PointF(-17, 24);
    }

    public Pose Copia()
    {
        var c = (Pose)MemberwiseClone();
        c.Pata = (PointF[])Pata.Clone();
        return c;
    }

    static float L(float a, float b, float u) { return a + (b - a) * u; }
    static PointF L(PointF a, PointF b, float u) { return new PointF(L(a.X, b.X, u), L(a.Y, b.Y, u)); }

    public static Pose Mistura(Pose a, Pose b, float u)
    {
        if (u <= 0) return a.Copia();
        if (u >= 1) return b.Copia();
        var p = a.Copia();
        p.X = L(a.X, b.X, u); p.Y = L(a.Y, b.Y, u); p.Ang = L(a.Ang, b.Ang, u); p.Esc = L(a.Esc, b.Esc, u);
        p.CabX = L(a.CabX, b.CabX, u); p.CabY = L(a.CabY, b.CabY, u); p.CabAng = L(a.CabAng, b.CabAng, u);
        p.CabEsc = L(a.CabEsc, b.CabEsc, u);
        for (int i = 0; i < 4; i++) p.Pata[i] = L(a.Pata[i], b.Pata[i], u);
        p.Punho = L(a.Punho, b.Punho, u); p.Jarrete = L(a.Jarrete, b.Jarrete, u);
        p.CaudaAng = L(a.CaudaAng, b.CaudaAng, u); p.CaudaCurva = L(a.CaudaCurva, b.CaudaCurva, u);
        p.CaudaOnda = L(a.CaudaOnda, b.CaudaOnda, u); p.Agita = L(a.Agita, b.Agita, u);
        p.Olho = L(a.Olho, b.Olho, u); p.Boca = L(a.Boca, b.Boca, u); p.Orelha = L(a.Orelha, b.Orelha, u);
        p.Respira = L(a.Respira, b.Respira, u);
        return p;
    }

    // Body frame -> canvas (same order as the drawing transform).
    public PointF Mundo(float lx, float ly)
    {
        float x = lx * Esc, y = ly * Esc;
        double a = Ang * Math.PI / 180;
        float rx = (float)(x * Math.Cos(a) - y * Math.Sin(a)), ry = (float)(x * Math.Sin(a) + y * Math.Cos(a));
        return new PointF(X + Lado * rx, Y + ry);
    }

    // Canvas -> body frame.
    public PointF Local(float wx, float wy)
    {
        float dx = (wx - X) * Lado, dy = wy - Y;
        double a = -Ang * Math.PI / 180;
        float rx = (float)(dx * Math.Cos(a) - dy * Math.Sin(a)), ry = (float)(dx * Math.Sin(a) + dy * Math.Cos(a));
        return new PointF(rx / Esc, ry / Esc);
    }

    // A point of the head (head frame: pivot at the neck, nose toward +x) in the body frame.
    public PointF Cabeca(float hx, float hy)
    {
        double a = CabAng * Math.PI / 180;
        float x = hx * CabEsc, y = hy * CabEsc;
        return new PointF(26 + CabX + (float)(x * Math.Cos(a) - y * Math.Sin(a)),
                          -10 + CabY + (float)(x * Math.Sin(a) + y * Math.Cos(a)));
    }

    // Puts a paw on a canvas point; `plano` lays the foot flat on the ground (sitting, lying).
    public void Apoiar(int i, float wx, float wy)
    {
        Pata[i] = Local(wx, wy);
    }

    // A vector given in canvas directions, turned into the body frame (no translation).
    public PointF Direcao(float wx, float wy)
    {
        double a = -Ang * Math.PI / 180;
        wx *= Lado;
        return new PointF((float)(wx * Math.Cos(a) - wy * Math.Sin(a)), (float)(wx * Math.Sin(a) + wy * Math.Cos(a)));
    }
}

class Selva
{
    public static readonly string[] Cenas = { "filhotes", "arvore", "andando", "galho", "espreguica", "borboleta" };
    public static readonly double[] Duracao = { 14, 14.5, 13, 13, 12.5, 13 };
    const float G = 146;                                  // ground line
    public int Atual = -1;
    public double Tc;                                     // seconds into the current scene
    readonly Random acaso = new Random();

    public void Comecar()
    {
        Atual = acaso.Next(Cenas.Length);
        Tc = 0;
    }

    public void Forcar(int cena, double tc) { Atual = cena; Tc = tc; }

    public void Avancar(double dt)
    {
        if (Atual < 0) Comecar();
        Tc += dt;
        if (Tc < Duracao[Atual]) return;
        int nova;
        do nova = acaso.Next(Cenas.Length); while (nova == Atual);
        Atual = nova;
        Tc = 0;
    }

    // ---- palette ----
    static readonly Color C1 = Color.FromArgb(255, 186, 92), C2 = Color.FromArgb(249, 164, 60),
        C3 = Color.FromArgb(238, 142, 42), C4 = Color.FromArgb(222, 122, 34), C5 = Color.FromArgb(200, 100, 28),
        C6 = Color.FromArgb(176, 84, 24),
        Cr1 = Color.FromArgb(252, 242, 224), Cr2 = Color.FromArgb(236, 222, 200), Cr3 = Color.FromArgb(212, 196, 174),
        Longe1 = Color.FromArgb(166, 88, 44), Longe2 = Color.FromArgb(118, 66, 54),    // far legs sink into the navy
        Mancha = Color.FromArgb(232, 52, 28, 16), Miolo = Color.FromArgb(214, 150, 64, 20),
        Tinta = Color.FromArgb(24, 32, 51),
        F1 = Color.FromArgb(38, 70, 82), F2 = Color.FromArgb(28, 54, 68), F3 = Color.FromArgb(50, 88, 96), F4 = Color.FromArgb(22, 40, 56),
        T1 = Color.FromArgb(104, 90, 104), T2 = Color.FromArgb(80, 68, 84), T3 = Color.FromArgb(58, 50, 66),
        Chao1 = Color.FromArgb(34, 50, 66), Chao2 = Color.FromArgb(44, 62, 78);

    static float Suave(double v)
    {
        v = Math.Max(0, Math.Min(1, v));
        return (float)(v * v * (3 - 2 * v));
    }
    // 0 before a, rises over r, 1 until b, falls over r.
    static float Janela(double x, double a, double b, double r)
    {
        return Math.Min(Suave((x - a) / r), 1 - Suave((x - b) / r));
    }
    static float Lerp(float a, float b, float u) { return a + (b - a) * u; }

    // ---- the scene ----
    public void Desenhar(Graphics g, double t, Color tinta)
    {
        if (Atual < 0) Comecar();
        double T = Tc;
        switch (Atual)
        {
            case 0: Filhotes(g, T, tinta); break;
            case 1: Arvore(g, T, tinta); break;
            case 2: Andando(g, T, tinta); break;
            case 3: Galho(g, T, tinta); break;
            case 4: Espreguica(g, T, tinta); break;
            default: Borboleta(g, T, tinta); break;
        }
        Vagalumes(g, t, tinta);
        // Between scenes: a short fade through the night.
        double d = Duracao[Atual];
        float escuro = (float)Math.Max(0, Math.Max(1 - T / 0.45, 1 - (d - T) / 0.45));
        if (escuro > 0.01f)
            using (var noite = new SolidBrush(Color.FromArgb((int)(255 * Math.Min(1f, escuro)), 16, 22, 36)))
                g.FillRectangle(noite, 0, 0, Cena.L, Cena.A);
    }

    // ---- gait ----
    // Offset of one paw at gait phase f: on the ground for 62% of the cycle, then a lifted swing.
    static PointF Passo(double f, float passada, float alto)
    {
        f -= Math.Floor(f);
        if (f < 0.62) return new PointF(passada / 2 - passada * (float)(f / 0.62), 0);
        double q = (f - 0.62) / 0.38;
        return new PointF(-passada / 2 + passada * Suave(q), -alto * (float)Math.Sin(q * Math.PI));
    }
    static readonly double[] Atraso = { 0.25, 0.75, 0, 0.5 };    // lateral-sequence walk

    // Standing/walking on a surface 24 units under the body; amp 0 = standing still.
    static Pose Andar(float x, float y, double fase, float amp, float passada, float alto)
    {
        var p = new Pose();
        p.X = x; p.Y = y - 0.9f * amp * (float)Math.Abs(Math.Sin(fase * Math.PI * 2));
        for (int i = 0; i < 4; i++)
        {
            var o = Passo(fase + Atraso[i], passada, alto);
            p.Pata[i] = new PointF(p.Pata[i].X + o.X * amp, p.Pata[i].Y + o.Y * amp);
        }
        p.CabY = 0.8f * amp * (float)Math.Sin(fase * Math.PI * 4 + 1);
        return p;
    }

    // Distance covered by time T under speed v(t).
    static float Distancia(Func<double, double> v, double T)
    {
        double s = 0, h = 1 / 60.0;
        for (double x = 0; x < T; x += h) s += v(x) * Math.Min(h, T - x);
        return (float)s;
    }

    const float Altura = 25.6f;                          // body center above the ground when standing

    static Pose Esfinge(float x, float chao, float lado)  // lying like a sphinx, front paws forward
    {
        var p = new Pose();
        p.X = x; p.Y = chao - 11; p.Lado = lado;
        p.Pata[0] = new PointF(33, 9.4f); p.Pata[1] = new PointF(37, 9.4f);
        p.Pata[2] = new PointF(-6, 9.4f); p.Pata[3] = new PointF(-2, 9.4f);
        p.Punho = new PointF(-4, -1); p.Jarrete = new PointF(-11, -1.5f);
        p.CaudaAng = 172; p.CaudaCurva = 4; p.CaudaOnda = 10;
        return p;
    }

    static Pose Sentada(float x, float chao, float lado)
    {
        var p = new Pose();
        p.X = x; p.Y = chao - 19; p.Ang = -38; p.Lado = lado;
        float px = x + lado * 12;
        p.Apoiar(0, px - lado * 1, chao - 1.6f);
        p.Apoiar(1, px + lado * 3, chao - 1.6f);
        p.Apoiar(2, x - lado * 4, chao - 1.6f);
        p.Apoiar(3, x - lado * 0, chao - 1.6f);
        p.Jarrete = p.Direcao(-lado * 11, -1.5f);
        p.Punho = p.Direcao(0, -3.5f);
        p.CabAng = 34;
        p.CaudaAng = 212; p.CaudaCurva = 3; p.CaudaOnda = 5;
        return p;
    }

    // ---- scenes ----

    // Walks across, stops in the middle to look around and yawn, walks out.
    void Andando(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Moita(g, 22, G + 2, 1.1f, 0);
        Moita(g, 136, G + 2, 0.9f, 1);
        Chao(g, G);
        Func<double, double> v = x => 22 * (1 - Janela(x, 4.4, 8.6, 0.9));
        float d = Distancia(v, T), amp = (float)v(T) / 22f;
        var p = Andar(-46 + d, G - Altura, d / (12 / 0.62), amp, 12, 4.5f);
        float parado = 1 - amp;
        p.CabAng = parado * (float)(-10 * Math.Sin((T - 4.4) * 1.3));
        float bocejo = Janela(T, 6.2, 7.2, 0.35);
        p.Boca = bocejo; p.CabAng -= 18 * bocejo;
        p.Olho = Piscar(T, 1.7) * (1 - bocejo);
        p.CaudaOnda = 9 + 10 * parado;
        p.Orelha = Janela(T, 5.2, 5.4, 0.08);
        Onca(g, p, T, tinta, true, true);
    }

    // Walks to a tree, climbs it, steps onto a branch and lies down there.
    void Arvore(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Chao(g, G);
        Tronco(g, 26, 52, -10, G + 4);
        Ramo(g, 46, 88, 156, 80, 11);
        Copa(g, 30, 14, 34, 0);
        Copa(g, 150, 64, 24, 1);
        float galho = 87.5f;                                    // top of the branch near the trunk
        Pose p;
        if (T < 2.2)
        {
            float d = Distancia(Chegada, T);
            p = Andar(-38 + d, G - Altura, d / (12 / 0.62), (float)Chegada(T) / 24f, 12, 4.5f);
        }
        else if (T < 3.1)
        {
            float u = Suave((T - 2.2) / 0.9);
            var a = Andar(-38 + Distancia(Chegada, 2.2), G - Altura, 0, 0, 12, 4);
            var b = Escalar(24, G - 34, 0, 0);
            p = Pose.Mistura(a, b, u);
        }
        else if (T < 7.6)
        {
            Func<double, double> v = x => 6.2 * Janela(x, 3.1, 7.3, 0.3);
            float d = Distancia(v, T);
            p = Escalar(24, G - 34 - d, d / (10 / 0.62), Math.Min(1f, (float)v(T) / 6.2f));
        }
        else if (T < 8.7)
        {
            float u = Suave((T - 7.6) / 1.1);
            Func<double, double> v = x => 6.2 * Janela(x, 3.1, 7.3, 0.3);
            float topo = G - 34 - Distancia(v, 7.6);
            var a = Escalar(24, topo, 0, 0);
            var b = Andar(58, galho - 12 * (8f / 110) - Altura, 0, 0, 12, 4);
            p = Pose.Mistura(a, b, u);
            p.Y -= 8 * (float)Math.Sin(u * Math.PI);
        }
        else if (T < 10.4)
        {
            Func<double, double> v = s => 26 * Janela(s, 8.7, 10.1, 0.3);
            float d = Distancia(v, T);
            float x = 58 + d, chao = galho - (x - 46) * (8f / 110);
            p = Andar(x, chao - Altura, (d) / (12 / 0.62), (float)v(T) / 26f, 12, 4.5f);
        }
        else
        {
            Func<double, double> v = s => 26 * Janela(s, 8.7, 10.1, 0.3);
            float x = 58 + Distancia(v, 10.4), chao = galho - (x - 46) * (8f / 110);
            var a = Andar(x, chao - Altura, 0, 0, 12, 4);
            var b = Esfinge(x, chao, 1);
            b.CaudaAng = 100; b.CaudaCurva = -2; b.CaudaOnda = 7;
            p = Pose.Mistura(a, b, Suave((T - 10.4) / 0.9));
            p.CabAng = -8 * (float)Math.Sin((T - 10.4) * 1.1) * Suave((T - 11.2) / 0.5);
            p.Respira = 0.8f * (float)Math.Sin(T * 2.4);
        }
        p.Olho = Math.Min(p.Olho, Piscar(T, 0.6));
        Onca(g, p, T, tinta, true, true);
    }

    static double Chegada(double x) { return 24 * Janela(x, -1, 1.85, 0.35); }   // walks in, stops at the trunk

    // Climbing pose: body nose-up against the trunk, paws gripping it.
    static Pose Escalar(float x, float y, double fase, float amp)
    {
        var p = new Pose();
        p.X = x; p.Y = y; p.Ang = -80;
        float[] base_ = { 17, 21, -19, -15 };
        for (int i = 0; i < 4; i++)
        {
            var o = Passo(fase + Atraso[i], 10, 5);
            p.Pata[i] = new PointF(base_[i] + o.X * amp, 15 + o.Y * amp);
        }
        p.CabAng = 40;                                          // looks ahead (up the tree)
        p.CaudaAng = 105; p.CaudaCurva = 3; p.CaudaOnda = 12;
        return p;
    }

    // Napping on a branch: legs and tail dangling, z's.
    void Galho(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Copa(g, 24, 30, 30, 2);
        Copa(g, 118, 18, 28, 0);
        Tronco(g, 132, 156, -10, 200);
        var p = new Pose();
        p.X = 70; p.Y = 99 - 9.5f;
        p.Ang = -2;
        float r = (float)Math.Sin(T * 1.6);
        p.Respira = 1.1f * r;
        for (int i = 0; i < 4; i++)
        {
            float balanco = 1.6f * (float)Math.Sin(T * 1.1 + i * 1.3);
            float[] bx = { 22, 15, -14, -21 };
            float[] by = { 31, 24, 31, 24 };
            p.Pata[i] = new PointF(bx[i] + balanco, by[i]);
        }
        p.Punho = new PointF(1, -3.5f);
        p.CabAng = 26; p.CabY = 5; p.CabX = -1;
        float espia = Janela(T, 7.4, 9.0, 0.25);
        p.Olho = 0.5f * espia * Piscar(T, 0.3);
        p.CabAng -= 8 * espia;
        p.Orelha = Math.Max(Janela(T, 4.3, 4.55, 0.06), Janela(T, 10.2, 10.45, 0.06));
        p.CaudaAng = 98; p.CaudaCurva = -3; p.CaudaOnda = 14; p.CaudaVel = 1.1f;
        Onca(g, p, T, tinta, true, false);
        Ramo(g, -4, 101, 140, 96, 12);
        Onca(g, p, T, tinta, false, true);
        var nariz = p.Mundo(p.Cabeca(18, -8).X, p.Cabeca(18, -8).Y);
        Zs(g, T, nariz.X + 4, nariz.Y - 6, 1 - espia);
    }

    // Stretch: play bow with a yawn, back-leg stretch, then sits down.
    void Espreguica(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Moita(g, 140, G + 2, 1f, 2);
        Moita(g, 14, G + 2, 0.8f, 0);
        Chao(g, G);
        float x0 = 74;
        var pe = Andar(x0, G - Altura, 0, 0, 12, 4);
        var arco = new Pose();
        arco.X = x0 + 2; arco.Y = G - 21; arco.Ang = 16;
        arco.Apoiar(0, x0 + 33, G - 1.6f); arco.Apoiar(1, x0 + 37, G - 1.6f);
        arco.Apoiar(2, x0 - 20, G - 1.6f); arco.Apoiar(3, x0 - 16, G - 1.6f);
        arco.Punho = arco.Direcao(-4, -1);
        arco.CabAng = -30; arco.CaudaAng = 200; arco.CaudaCurva = 6; arco.CaudaOnda = 12;
        var estica = Andar(x0, G - Altura, 0, 0, 12, 4);
        estica.Ang = -5; estica.Y -= 1;
        estica.Pata[2] = new PointF(-44, 21);
        estica.Jarrete = new PointF(-8, -6);
        estica.CabAng = -6;
        var senta = Sentada(x0 - 4, G, 1);

        Pose p;
        if (T < 1.4) p = pe;
        else if (T < 2.6) p = Pose.Mistura(pe, arco, Suave((T - 1.4) / 1.2));
        else if (T < 5.2) p = arco.Copia();
        else if (T < 6.3) p = Pose.Mistura(arco, pe, Suave((T - 5.2) / 1.1));
        else if (T < 7.1) p = Pose.Mistura(pe, estica, Suave((T - 6.3) / 0.8));
        else if (T < 8.6) p = estica.Copia();
        else if (T < 9.4) p = Pose.Mistura(estica, pe, Suave((T - 8.6) / 0.8));
        else p = Pose.Mistura(pe, senta, Suave((T - 9.6) / 1.1));
        float bocejo = Janela(T, 3.0, 4.6, 0.45);
        p.Boca = bocejo;
        p.CabAng -= 14 * bocejo;
        p.Olho = Math.Min(1 - bocejo, Piscar(T, 0.9));
        if (T > 7.1 && T < 8.6)                                     // the stretched leg trembles a little
            p.Pata[2] = new PointF(p.Pata[2].X + 0.6f * (float)Math.Sin(T * 30), p.Pata[2].Y);
        if (T > 10.8) p.Olho = Math.Min(p.Olho, 1 - 0.6f * Janela(T, 11.2, 12.4, 0.4));   // content, eyes half closed
        Onca(g, p, T, tinta, true, true);
    }

    // Stalks a butterfly, wiggles, pounces and misses; the butterfly then lands on her nose.
    void Borboleta(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Moita(g, 140, G + 2, 1.1f, 1);
        Chao(g, G);
        var agacha = new Pose();
        agacha.X = 46; agacha.Y = G - 17;
        agacha.Pata[0] = new PointF(24, 15.4f); agacha.Pata[1] = new PointF(28, 15.4f);
        agacha.Pata[2] = new PointF(-17, 15.4f); agacha.Pata[3] = new PointF(-13, 15.4f);
        agacha.Punho = new PointF(-3, -2.5f); agacha.Jarrete = new PointF(-9, -4.5f);
        agacha.CaudaAng = 168; agacha.CaudaCurva = 2; agacha.CaudaOnda = 7;
        var salto = new Pose();
        salto.Pata[0] = new PointF(36, -4); salto.Pata[1] = new PointF(38, 0);
        salto.Pata[2] = new PointF(-40, 14); salto.Pata[3] = new PointF(-36, 17);
        salto.Punho = new PointF(-3, 1); salto.Jarrete = new PointF(-6, -2);
        salto.CaudaAng = 170; salto.CaudaCurva = -3; salto.CaudaOnda = 4;

        // The butterfly.
        PointF b;
        if (T < 7.3) b = new PointF(102 + 20 * (float)Math.Sin(T * 0.9), 82 + 14 * (float)Math.Sin(T * 1.7 + 0.5) - 6 * (float)Math.Sin(T * 3.1));
        else if (T < 9.6)
        {
            var a = new PointF(102 + 20 * (float)Math.Sin(7.3 * 0.9), 82 + 14 * (float)Math.Sin(7.3 * 1.7 + 0.5) - 6 * (float)Math.Sin(7.3 * 3.1));
            float u = Suave((T - 7.3) / 1.0);
            b = new PointF(Lerp(a.X, 128, u) + 4 * (float)Math.Sin(T * 5), Lerp(a.Y, 48, u) + 3 * (float)Math.Sin(T * 7));
        }
        else b = PointF.Empty;                                      // set after the pose (lands on the nose)

        Pose p;
        float xSalto = 92;
        if (T < 7.3)
        {
            p = agacha.Copia();
            float rebola = Janela(T, 5.6, 7.2, 0.2);
            p.Ang = -4 * rebola;
            p.X += 1.6f * rebola * (float)Math.Sin(T * 24);
            p.Agita = 16 * rebola;
        }
        else if (T < 8.4)
        {
            float u = (float)((T - 7.3) / 1.1);
            var ar = salto.Copia();
            ar.X = Lerp(46, xSalto, u); ar.Y = Lerp(G - 17, G - Altura, u) - 40 * (float)Math.Sin(u * Math.PI);
            ar.Ang = u < 0.75f ? Lerp(-26, 16, u / 0.75f) : Lerp(16, 0, Suave((u - 0.75) / 0.25));
            float dobra = Suave((u - 0.72) / 0.28);
            var pousa = Andar(xSalto, G - Altura, 0, 0, 12, 4);
            pousa.X = ar.X; pousa.Y = ar.Y; pousa.Ang = ar.Ang;
            p = Pose.Mistura(ar, pousa, dobra);
            p.CabAng = -10;
            if (u < 0.15f)                                          // launch: unfold from the crouch
            {
                p = Pose.Mistura(agacha, p, Suave(u / 0.15));
            }
        }
        else if (T < 9.4)
        {
            p = Andar(xSalto, G - Altura, 0, 0, 12, 4);
            p.Y += 3 * (float)Math.Exp(-(T - 8.4) * 6) * (float)Math.Sin((T - 8.4) * 20);
            p.CabAng = -10 - 10 * Suave((T - 8.4) / 0.5);
        }
        else
        {
            var a = Andar(xSalto, G - Altura, 0, 0, 12, 4);
            a.CabAng = -20;
            var s = Sentada(xSalto - 4, G, 1);
            p = Pose.Mistura(a, s, Suave((T - 9.4) / 0.9));
        }

        // Where the head looks: at the butterfly.
        if (T >= 9.6)
        {
            var nariz = p.Mundo(p.Cabeca(20, -4).X, p.Cabeca(20, -4).Y);
            var alto = new PointF(128, 48);
            float u = Suave((T - 9.6) / 1.6);
            b = new PointF(Lerp(alto.X, nariz.X, u) + 6 * (1 - u) * (float)Math.Sin(T * 5), Lerp(alto.Y, nariz.Y - 3, u) + 4 * (1 - u) * (float)Math.Sin(T * 7));
        }
        float olhar = T < 7.3 ? 1f : T < 8.4 ? 1 - Suave((T - 7.3) / 0.3) : Suave((T - 8.8) / 0.6);
        if (olhar > 0)
        {
            var piv = p.Mundo(p.Cabeca(0, 0).X, p.Cabeca(0, 0).Y);
            double ang = Math.Atan2(b.Y - piv.Y, (b.X - piv.X) * p.Lado) * 180 / Math.PI - p.Ang;
            float alvo = (float)Math.Max(-45, Math.Min(30, ang));
            p.CabAng = Lerp(p.CabAng, alvo, olhar);
        }
        float pousada = T > 11.2 ? 1f : 0f;
        p.Olho = Math.Min(Piscar(T, 1.3), 1f);
        Onca(g, p, T, tinta, true, true);
        Borboleta(g, b, T, tinta, pousada);
    }

    // A mother lying down with two cubs: one plays with her tail on her back, the other pounces
    // at her face and gets a lick.
    void Filhotes(Graphics g, double T, Color tinta)
    {
        Ceu(g, tinta);
        Moita(g, 144, G + 2, 0.9f, 2);
        Chao(g, G);
        var mae = Esfinge(108, G, -1);
        mae.CaudaAng = 205; mae.CaudaCurva = 9; mae.CaudaOnda = 12; mae.CaudaVel = 2.0f;
        mae.Respira = 0.6f * (float)Math.Sin(T * 2);

        // Cub A: a hop forward, a swat at her nose, a lick, a hop back.
        double c = T % 4.6;
        float xa = 18, ya = G - 12.8f;
        var filA = new Pose();
        filA.Filhote = true; filA.Esc = 0.5f; filA.CabEsc = 1.5f; filA.CaudaAng = 200; filA.CaudaOnda = 14; filA.CaudaVel = 4;
        float pulo = 0, frente = 0;
        if (c < 1.0) { frente = 0; filA.Ang = 0; filA.Y = 3 * Janela(c, 0.2, 0.9, 0.2); }    // crouch, wiggle
        else if (c < 1.5) { float u = (float)((c - 1.0) / 0.5); frente = Suave(u); pulo = (float)Math.Sin(u * Math.PI) * 14; }
        else if (c < 3.4) frente = 1;
        else if (c < 3.9) { float u = (float)((c - 3.4) / 0.5); frente = 1 - Suave(u); pulo = (float)Math.Sin(u * Math.PI) * 8; }
        filA.X = xa + 10 * frente;
        filA.Y += ya - pulo;
        if (c > 0.2 && c < 0.9) filA.X += 0.8f * (float)Math.Sin(c * 40);
        if (pulo > 0.05f)                                           // legs stretch out in the air
        {
            var ar = new Pose();
            ar.Pata[0] = new PointF(26, 14); ar.Pata[1] = new PointF(28, 16);
            ar.Pata[2] = new PointF(-26, 16); ar.Pata[3] = new PointF(-22, 18);
            float u = Math.Min(1f, pulo / 5);
            for (int i = 0; i < 4; i++)
                filA.Pata[i] = new PointF(Lerp(filA.Pata[i].X, ar.Pata[i].X, u), Lerp(filA.Pata[i].Y, ar.Pata[i].Y, u));
        }
        float tapa = c > 1.7 && c < 3.2 ? Janela(c % 0.75, 0.05, 0.45, 0.12) : 0;
        if (tapa > 0) { filA.Pata[0] = new PointF(26 + 6 * tapa, 24 - 22 * tapa); filA.CabAng = -14 * tapa; }
        filA.Olho = c > 2.6 && c < 3.3 ? 0 : Piscar(T + 0.4, 0.2);   // eyes shut while licked

        // Mother: watches cub A, licks it.
        float lambe = c > 2.5 && c < 3.4 ? Janela(c, 2.5, 3.3, 0.2) : 0;
        mae.CabAng = 6 + 16 * lambe - 6 * Janela(c, 1.0, 2.3, 0.3);
        mae.CabX = -3 * lambe;
        mae.Boca = 0.25f * lambe;
        mae.Olho = Math.Min(Piscar(T, 0.8), 1 - 0.7f * lambe);
        mae.Orelha = Janela(T % 5.0, 4.2, 4.4, 0.06);

        // Cub B on her back, swatting at the tip of her tail.
        var ponta = mae.Mundo(LinhaCauda(mae, T)[9].X, LinhaCauda(mae, T)[9].Y);
        var filB = new Pose();
        filB.Filhote = true; filB.Esc = 0.5f; filB.CabEsc = 1.5f;
        float costas = mae.Mundo(-8, -12 - mae.Respira).Y;
        filB.X = 118; filB.Y = costas - 12.6f;
        filB.Ang = -10;
        filB.CaudaAng = 190; filB.CaudaOnda = 18; filB.CaudaVel = 5;
        double cb = (T + 0.9) % 1.9;
        float golpe = Janela(cb, 0.3, 0.9, 0.2);
        if (golpe > 0)
        {
            var alvo = filB.Local(ponta.X, ponta.Y);
            filB.Pata[0] = new PointF(Lerp(18, alvo.X, golpe * 0.8f), Lerp(24, alvo.Y, golpe * 0.8f));
        }
        var cabB = filB.Mundo(filB.Cabeca(0, 0).X, filB.Cabeca(0, 0).Y);
        filB.CabAng = (float)Math.Max(-50, Math.Min(10, Math.Atan2(ponta.Y - cabB.Y, ponta.X - cabB.X) * 180 / Math.PI - filB.Ang));
        filB.Olho = Piscar(T + 1.1, 0.2);

        Onca(g, mae, T, tinta, true, true);
        Onca(g, filB, T, tinta, true, true);
        Onca(g, filA, T, tinta, true, true);
        if (lambe > 0.3f)                                           // a little heart for the lick
            Cena.CoracaoPublico(g, filA.X + 4, filA.Y - 22 - 6 * lambe, 3.4f, Color.FromArgb((int)(220 * lambe), 255, 126, 130));
    }

    // Blinks: 1 open, dips to 0 for a moment every few seconds.
    static float Piscar(double T, double fase)
    {
        double c = (T + fase) % 3.7;
        return c < 0.16 ? (float)Math.Abs(Math.Cos(c / 0.16 * Math.PI)) : 1f;
    }

    // ---- the jaguar ----
    static float Comp(PointF a, PointF b) { return (float)Math.Sqrt((b.X - a.X) * (b.X - a.X) + (b.Y - a.Y) * (b.Y - a.Y)); }
    static PointF Mais(PointF a, PointF b) { return new PointF(a.X + b.X, a.Y + b.Y); }
    static PointF Menos(PointF a, PointF b) { return new PointF(a.X - b.X, a.Y - b.Y); }
    static PointF Ate(PointF de, PointF para, float l)
    {
        float d = Comp(de, para);
        if (d < 0.001f) return new PointF(de.X, de.Y + l);
        return new PointF(de.X + (para.X - de.X) / d * l, de.Y + (para.Y - de.Y) / d * l);
    }

    // Two-bone inverse kinematics: where the middle joint goes. lado picks the bending side.
    static PointF IK(PointF a, PointF alvo, float l1, float l2, int lado)
    {
        float dx = alvo.X - a.X, dy = alvo.Y - a.Y;
        float d = (float)Math.Sqrt(dx * dx + dy * dy);
        float dc = Math.Max(Math.Abs(l1 - l2) + 0.5f, Math.Min(l1 + l2 - 0.3f, d));
        double base_ = Math.Atan2(dy, dx);
        double c = (l1 * l1 + dc * dc - l2 * l2) / (2 * l1 * dc);
        double ang = base_ + lado * Math.Acos(Math.Max(-1, Math.Min(1, c)));
        return new PointF(a.X + l1 * (float)Math.Cos(ang), a.Y + l1 * (float)Math.Sin(ang));
    }

    static void Tri(Graphics g, Color c, Pen aresta, PointF a, PointF b, PointF d)
    {
        var pts = new[] { a, b, d };
        using (var pincel = new SolidBrush(c)) g.FillPolygon(pincel, pts);
        g.DrawPolygon(aresta, pts);
    }

    // A limb bone as a tapered quad split along its length: lit half up, shaded half down.
    static void Osso(Graphics g, PointF a, PointF b, float wa, float wb, Color claro, Color escuro, Pen aresta)
    {
        float dx = b.X - a.X, dy = b.Y - a.Y, d = (float)Math.Sqrt(dx * dx + dy * dy);
        if (d < 0.05f) return;
        float nx = -dy / d, ny = dx / d;
        if (ny > 0 || (ny == 0 && nx > 0)) { nx = -nx; ny = -ny; }
        var a1 = new PointF(a.X + nx * wa / 2, a.Y + ny * wa / 2);
        var b1 = new PointF(b.X + nx * wb / 2, b.Y + ny * wb / 2);
        var a2 = new PointF(a.X - nx * wa / 2, a.Y - ny * wa / 2);
        var b2 = new PointF(b.X - nx * wb / 2, b.Y - ny * wb / 2);
        using (var pincel = new SolidBrush(claro)) g.FillPolygon(pincel, new[] { a1, b1, b, a });
        using (var pincel = new SolidBrush(escuro)) g.FillPolygon(pincel, new[] { a, b, b2, a2 });
        g.DrawPolygon(aresta, new[] { a1, b1, b2, a2 });
        using (var pincel = new SolidBrush(escuro))                // round the joint so bones join cleanly
            g.FillEllipse(pincel, b.X - wb / 2, b.Y - wb / 2, wb, wb);
    }

    static void Pata(Graphics g, PointF p, Color claro, Color escuro, Pen aresta)
    {
        var pts = new[] { new PointF(p.X - 3.2f, p.Y - 2.6f), new PointF(p.X + 2.6f, p.Y - 3.2f), new PointF(p.X + 5.6f, p.Y - 0.4f),
                          new PointF(p.X + 5.2f, p.Y + 1.6f), new PointF(p.X - 3.2f, p.Y + 1.6f) };
        using (var pincel = new SolidBrush(claro)) g.FillPolygon(pincel, pts);
        using (var pincel = new SolidBrush(escuro))
            g.FillPolygon(pincel, new[] { pts[0], pts[2], pts[3], pts[4] });
        g.DrawPolygon(aresta, pts);
        using (var dedo = new Pen(Color.FromArgb(120, 16, 22, 36), 0.6f))
        {
            g.DrawLine(dedo, p.X + 1.6f, p.Y + 1.5f, p.X + 2.2f, p.Y - 0.6f);
            g.DrawLine(dedo, p.X + 3.6f, p.Y + 1.5f, p.X + 4.0f, p.Y - 0.2f);
        }
    }

    // An angular ring with a dark dot inside: a jaguar rosette, low-poly.
    static void Roseta(Graphics g, float x, float y, float r)
    {
        using (var pincel = new SolidBrush(Miolo)) g.FillEllipse(pincel, x - r * 0.55f, y - r * 0.55f, r * 1.1f, r * 1.1f);
        using (var lapis = new Pen(Mancha, Math.Max(0.8f, r * 0.42f)) { LineJoin = LineJoin.Miter })
            g.DrawPolygon(lapis, new[] { new PointF(x - r * 0.1f, y - r), new PointF(x + r * 1.1f, y - r * 0.3f),
                                         new PointF(x + r * 0.6f, y + r * 0.9f), new PointF(x - r * 0.7f, y + r * 0.8f),
                                         new PointF(x - r * 1.1f, y - r * 0.2f) });
        using (var pincel = new SolidBrush(Mancha)) g.FillEllipse(pincel, x - r * 0.22f, y - r * 0.22f, r * 0.44f, r * 0.44f);
    }

    static void Pinta(Graphics g, float x, float y, float r)
    {
        using (var pincel = new SolidBrush(Mancha)) g.FillEllipse(pincel, x - r, y - r, r * 2, r * 2);
    }

    void Perna(Graphics g, Pose p, int i, bool longe, Pen aresta)
    {
        Color claro = longe ? Longe1 : C3, escuro = longe ? Longe2 : C5;
        PointF alvo = p.Pata[i];
        if (i < 2)
        {
            var J = i == 0 ? new PointF(13, -3) : new PointF(17, -4);
            var W = Mais(alvo, p.Punho);
            var E = IK(J, W, 12.5f, 12f, 1);
            var W2 = Ate(E, W, 12f);
            var P = Menos(W2, p.Punho);
            Osso(g, J, E, 9f, 5.4f, longe ? Longe1 : C2, escuro, aresta);
            Osso(g, E, W2, 5f, 3.8f, claro, escuro, aresta);
            Osso(g, W2, P, 3.8f, 3.6f, claro, escuro, aresta);
            Pata(g, P, longe ? Longe1 : C2, escuro, aresta);
            if (!longe) { Roseta(g, (J.X + E.X) / 2, (J.Y + E.Y) / 2, 1.8f); Pinta(g, (E.X + W2.X) / 2, (E.Y + W2.Y) / 2, 0.8f); }
        }
        else
        {
            var H = i == 2 ? new PointF(-19, -4) : new PointF(-15, -5);
            var K0 = Mais(alvo, p.Jarrete);
            var K = IK(H, K0, 13f, 11.5f, -1);
            var Hk = Ate(K, K0, 11.5f);
            var P = Menos(Hk, p.Jarrete);
            Osso(g, H, K, 13f, 6f, longe ? Longe1 : C2, escuro, aresta);
            Osso(g, K, Hk, 5f, 3.4f, claro, escuro, aresta);
            Osso(g, Hk, P, 3.4f, 3.4f, claro, escuro, aresta);
            Pata(g, P, longe ? Longe1 : C2, escuro, aresta);
            if (!longe) { Roseta(g, (H.X * 0.6f + K.X * 0.4f), (H.Y * 0.6f + K.Y * 0.4f), 2.2f); Pinta(g, (K.X + Hk.X) / 2, (K.Y + Hk.Y) / 2, 0.8f); }
        }
    }

    static PointF[] LinhaCauda(Pose p, double t)
    {
        int n = 9;
        float seg = p.Filhote ? 3.4f : 4.5f;
        var pts = new PointF[n + 1];
        pts[0] = new PointF(-26, -7);
        for (int i = 0; i < n; i++)
        {
            double a = (p.CaudaAng + p.CaudaCurva * i
                        + p.CaudaOnda * Math.Sin(t * p.CaudaVel - i * 0.6) * (0.3 + 0.7 * i / n)
                        + p.Agita * Math.Sin(t * 11 - i * 0.9) * i * i / (double)(n * n)) * Math.PI / 180;
            pts[i + 1] = new PointF(pts[i].X + seg * (float)Math.Cos(a), pts[i].Y + seg * (float)Math.Sin(a));
        }
        return pts;
    }

    void Cauda(Graphics g, Pose p, double t, Pen aresta)
    {
        var pts = LinhaCauda(p, t);
        int n = pts.Length - 1;
        for (int i = 0; i < n; i++)
        {
            float wa = 4.2f - 2.0f * i / n, wb = 4.2f - 2.0f * (i + 1) / n;
            bool preto = i >= n - 2, anel = i == n - 4;
            Osso(g, pts[i], pts[i + 1], wa, wb, preto ? Color.FromArgb(52, 32, 24) : anel ? Color.FromArgb(120, 62, 26) : C3,
                 preto ? Color.FromArgb(36, 24, 20) : anel ? Color.FromArgb(92, 48, 22) : C5, aresta);
            if (!preto && !anel && i % 2 == 1)
                Pinta(g, (pts[i].X + pts[i + 1].X) / 2, (pts[i].Y + pts[i + 1].Y) / 2, 0.9f);
        }
    }

    void Corpo(Graphics g, Pose p, Color tinta, Pen aresta)
    {
        float r = p.Respira;
        var nk = new PointF(21, -12); var sh = new PointF(12, -13 - r); var bk = new PointF(-4, -12 - r);
        var hp = new PointF(-20, -13 - r * 0.6f); var rp = new PointF(-29, -6); var hb = new PointF(-27, 5);
        var hk = new PointF(-16, 9); var bl = new PointF(-2, 9 + r * 0.3f); var ch = new PointF(16, 10);
        var cf = new PointF(26, 0); var c1 = new PointF(-17, -3); var c2 = new PointF(-2, -2); var c3 = new PointF(14, -2);
        // Belly fur under everything.
        using (var pincel = new SolidBrush(Cr2))
            g.FillPolygon(pincel, new[] { hk, bl, ch, new PointF(12, 12.4f), new PointF(-2, 11.8f + r * 0.3f), new PointF(-13, 11.2f) });
        Tri(g, C2, aresta, hp, rp, c1); Tri(g, C4, aresta, rp, hb, c1); Tri(g, C5, aresta, hb, hk, c1);
        Tri(g, C1, aresta, hp, bk, c1); Tri(g, C3, aresta, bk, c2, c1); Tri(g, C5, aresta, c1, hk, bl);
        Tri(g, C4, aresta, c1, bl, c2); Tri(g, C2, aresta, bk, sh, c2); Tri(g, C3, aresta, sh, c3, c2);
        Tri(g, C4, aresta, c2, c3, ch); Tri(g, C5, aresta, c2, ch, bl); Tri(g, C1, aresta, sh, nk, c3);
        Tri(g, C3, aresta, nk, cf, c3); Tri(g, Cr1, aresta, c3, cf, ch);
        if (p.Filhote)
        {
            Pinta(g, -18, -6, 1.6f); Pinta(g, -6, -7, 1.6f); Pinta(g, 4, -6, 1.5f); Pinta(g, -12, 2, 1.4f); Pinta(g, 2, 3, 1.4f);
        }
        else
        {
            float[] rs = { -22, -5, 2.8f, -10, -8, 2.6f, 2, -7, 2.4f, -16, 3, 2.4f, -4, 1.5f, 2.5f, 7, 1, 2f };
            for (int i = 0; i < rs.Length; i += 3) Roseta(g, rs[i], rs[i + 1] - (rs[i + 1] < 0 ? r * 0.6f : 0), rs[i + 2]);
        }
        // Circuit traces, as on the logo, in the state's tint.
        using (var lapis = new Pen(Color.FromArgb(200, tinta), 0.8f) { LineJoin = LineJoin.Round })
        using (var no = new SolidBrush(Color.FromArgb(235, tinta)))
        {
            g.DrawLines(lapis, new[] { new PointF(18, -11), new PointF(14, -7), new PointF(14, -2.5f) });
            g.FillEllipse(no, 12.9f, -3.6f, 2.2f, 2.2f);
            g.DrawLines(lapis, new[] { new PointF(-27, -3), new PointF(-24, 0), new PointF(-16, 0) });
            g.FillEllipse(no, -17.1f, -1.1f, 2.2f, 2.2f);
        }
        using (var contorno = new Pen(Color.FromArgb(90, 16, 22, 36), 0.9f) { LineJoin = LineJoin.Round })
            g.DrawPolygon(contorno, new[] { nk, sh, bk, hp, rp, hb, hk, new PointF(-13, 11.2f), new PointF(-2, 11.8f), new PointF(12, 12.4f), ch, cf });
    }

    void Cabeca(Graphics g, Pose p, Pen aresta)
    {
        Func<float, float, PointF> H = (x, y) => p.Cabeca(x, y);
        float ab = p.Boca * 30 * (float)Math.PI / 180;
        Func<float, float, PointF> M = (x, y) =>                     // the lower jaw, opened around the cheek
        {
            float dx = x + 1, dy = y - 3;
            return p.Cabeca(-1 + dx * (float)Math.Cos(ab) - dy * (float)Math.Sin(ab), 3 + dx * (float)Math.Sin(ab) + dy * (float)Math.Cos(ab));
        };
        // Neck.
        using (var pincel = new SolidBrush(C4))
            g.FillPolygon(pincel, new[] { new PointF(20, -12), H(-3, -6), H(-1, 3), H(4, 7), new PointF(26, 0), new PointF(16, 6) });
        Tri(g, C3, aresta, new PointF(20, -12), H(-3, -6), H(-1, 3));
        // Ear (rounded, as jaguars have), twitching now and then.
        float o = -p.Orelha * 25 * (float)Math.PI / 180;
        Func<float, float, PointF> E = (x, y) =>
        {
            float dx = x - 2, dy = y + 8;
            return H(2 + dx * (float)Math.Cos(o) - dy * (float)Math.Sin(o), -8 + dx * (float)Math.Sin(o) + dy * (float)Math.Cos(o));
        };
        var orelha = new[] { E(-2.5f, -6), E(-1.5f, -12.5f), E(2.5f, -15.5f), E(6.5f, -13), E(6, -8) };
        using (var pincel = new SolidBrush(C4)) g.FillPolygon(pincel, orelha);
        g.DrawPolygon(aresta, orelha);
        using (var pincel = new SolidBrush(Color.FromArgb(44, 58, 94)))
            g.FillPolygon(pincel, new[] { E(0, -8.5f), E(0.6f, -12), E(2.8f, -13.6f), E(4.8f, -11.6f), E(4, -8.8f) });
        // Mouth inside, then the jaw, then the upper head over them.
        if (p.Boca > 0.03f)
        {
            using (var pincel = new SolidBrush(Color.FromArgb(110, 30, 40)))
                g.FillPolygon(pincel, new[] { H(20, 1.5f), H(10, 2.5f), M(10, 2.5f), M(19, 2) });
            using (var pincel = new SolidBrush(Color.FromArgb(214, 96, 110)))
                g.FillPolygon(pincel, new[] { M(11, 3), M(18, 2.6f), M(16, 1.2f) });
            if (p.Boca > 0.3f)
                using (var pincel = new SolidBrush(Color.White))
                {
                    g.FillPolygon(pincel, new[] { H(19.2f, 1.2f), H(17.6f, 1.2f), H(18.4f, 4.2f) });
                    g.FillPolygon(pincel, new[] { M(17.4f, 2.4f), M(15.8f, 2.6f), M(16.8f, 0) });
                }
        }
        Tri(g, C5, aresta, M(-1, 3), M(10, 2.5f), M(4, 7));
        Tri(g, Cr2, aresta, M(10, 2.5f), M(19, 2), M(15, 6.5f));
        Tri(g, Cr3, aresta, M(10, 2.5f), M(15, 6.5f), M(4, 7));
        PointF n0 = H(-3, -6), n1 = H(3, -11), n2 = H(11, -10), n3 = H(18, -6), n4 = H(21.5f, -2), n5 = H(20, 1.5f),
               n8 = H(-1, 3), c = H(7, -3), m = H(15, -1), q = H(10, 2.5f);
        Tri(g, C2, aresta, n0, n1, c); Tri(g, C1, aresta, n1, n2, c); Tri(g, C3, aresta, n2, m, c);
        Tri(g, C2, aresta, n2, n3, m); Tri(g, C3, aresta, n3, n4, m); Tri(g, Cr1, aresta, n4, n5, m);
        Tri(g, Cr2, aresta, m, n5, q); Tri(g, C4, aresta, c, m, q); Tri(g, C5, aresta, c, q, n8);
        Tri(g, C4, aresta, n8, n0, c);
        // Spots on the forehead and cheek.
        float s = p.CabEsc;
        foreach (var v in new[] { new PointF(1, -7.5f), new PointF(4.5f, -9.4f), new PointF(-0.5f, -2.5f), new PointF(6.5f, -6.6f),
                                  new PointF(8.6f, -8.8f), new PointF(2.5f, 0.5f) })
        {
            var pt = H(v.X, v.Y);
            Pinta(g, pt.X, pt.Y, 0.85f * s);
        }
        // Eye: amber almond with a slit pupil, or a closed line.
        float olho = Math.Max(0, Math.Min(1, p.Olho)), oe = p.Filhote ? 1.25f : 1f;
        Func<float, float, PointF> O = (x, y) => H(12 + (x - 12) * oe, -4.6f + (y + 4.6f) * oe);
        if (olho > 0.15f)
        {
            var amendoa = new[] { O(8.6f, -4.5f), O(12, -4.6f - 2.4f * olho), O(15.4f, -4.9f), O(12, -4.6f + 1.6f * olho) };
            using (var pincel = new SolidBrush(Color.FromArgb(255, 200, 74))) g.FillPolygon(pincel, amendoa);
            using (var pincel = new SolidBrush(Tinta))
                g.FillPolygon(pincel, new[] { O(12.6f, -4.6f - 2.2f * olho), O(13.5f, -4.7f), O(12.6f, -4.6f + 1.4f * olho), O(11.8f, -4.7f) });
            using (var lapis = new Pen(Tinta, 0.7f) { LineJoin = LineJoin.Round }) g.DrawPolygon(lapis, amendoa);
            using (var pincel = new SolidBrush(Color.FromArgb(230, 255, 255, 255)))
            {
                var brilho = O(11.2f, -5.4f);
                g.FillEllipse(pincel, brilho.X - 0.55f * s, brilho.Y - 0.55f * s, 1.1f * s, 1.1f * s);
            }
        }
        else
            using (var lapis = new Pen(Tinta, 0.9f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(lapis, new[] { O(8.6f, -4.8f), O(12, -3.4f), O(15.4f, -4.6f) });
        using (var lapis = new Pen(Color.FromArgb(150, 70, 34, 16), 0.9f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            g.DrawLine(lapis, O(9, -8), O(14.5f, -8.4f));
        // Nose, mouth line, whiskers.
        using (var pincel = new SolidBrush(Color.FromArgb(40, 34, 44)))
            g.FillPolygon(pincel, new[] { H(21.8f, -2.6f), H(18.4f, -3.4f), H(19.8f, -0.4f) });
        if (p.Boca < 0.1f)
            using (var lapis = new Pen(Color.FromArgb(170, 40, 34, 44), 0.7f) { LineJoin = LineJoin.Round })
                g.DrawLines(lapis, new[] { H(19.8f, -0.4f), H(19.4f, 2), H(16.5f, 3.4f), H(13.5f, 3.1f) });
        using (var lapis = new Pen(Color.FromArgb(150, 252, 242, 224), 0.45f))
        {
            g.DrawLine(lapis, H(17, 0.6f), H(28, -1.6f));
            g.DrawLine(lapis, H(17, 1.2f), H(28, 2));
            g.DrawLine(lapis, H(16.5f, 1.8f), H(26, 5));
        }
        using (var contorno = new Pen(Color.FromArgb(90, 16, 22, 36), 0.9f) { LineJoin = LineJoin.Round })
            g.DrawPolygon(contorno, new[] { n0, n1, n2, n3, n4, n5, M(19, 2), M(15, 6.5f), M(4, 7), n8 });
    }

    public void Onca(Graphics g, Pose p, double t, Color tinta, bool fundo, bool frente)
    {
        var guardado = g.Save();
        g.TranslateTransform(p.X, p.Y);
        g.ScaleTransform(p.Lado, 1);
        g.RotateTransform(p.Ang);
        g.ScaleTransform(p.Esc, p.Esc);
        using (var aresta = new Pen(Color.FromArgb(80, 16, 22, 36), 0.6f) { LineJoin = LineJoin.Round })
        {
            if (fundo)
            {
                Perna(g, p, 3, true, aresta);
                Perna(g, p, 1, true, aresta);
                Cauda(g, p, t, aresta);
            }
            if (frente)
            {
                Corpo(g, p, tinta, aresta);
                Perna(g, p, 2, false, aresta);
                Perna(g, p, 0, false, aresta);
                Cabeca(g, p, aresta);
            }
        }
        g.Restore(guardado);
    }

    // ---- the jungle ----
    void Ceu(Graphics g, Color tinta)
    {
        // Far jungle: two layers of low-poly hills of foliage.
        using (var pincel = new SolidBrush(Color.FromArgb(120, F4)))
            g.FillPolygon(pincel, new[] { new PointF(0, 120), new PointF(22, 96), new PointF(44, 110), new PointF(70, 88),
                new PointF(96, 104), new PointF(122, 86), new PointF(146, 100), new PointF(160, 92), new PointF(160, 192), new PointF(0, 192) });
        using (var pincel = new SolidBrush(Color.FromArgb(150, F2)))
            g.FillPolygon(pincel, new[] { new PointF(0, 132), new PointF(30, 116), new PointF(56, 128), new PointF(84, 112),
                new PointF(112, 126), new PointF(138, 114), new PointF(160, 122), new PointF(160, 192), new PointF(0, 192) });
    }

    static void Chao(Graphics g, float y)
    {
        using (var pincel = new SolidBrush(Chao1))
            g.FillRectangle(pincel, 0, y, 160, 192 - y);
        using (var pincel = new SolidBrush(Chao2))
            for (int i = 0; i < 8; i++)
            {
                float x = i * 21 - 4;
                g.FillPolygon(pincel, new[] { new PointF(x, y), new PointF(x + 14, y), new PointF(x + 7, y + 6) });
            }
        using (var pincel = new SolidBrush(F3))
            for (int i = 0; i < 9; i++)                             // grass tufts
            {
                float x = 6 + (i * 37) % 150;
                g.FillPolygon(pincel, new[] { new PointF(x - 2.5f, y + 0.5f), new PointF(x - 1, y - 5), new PointF(x + 0.5f, y + 0.5f) });
                g.FillPolygon(pincel, new[] { new PointF(x, y + 0.5f), new PointF(x + 2.5f, y - 3.5f), new PointF(x + 3, y + 0.5f) });
            }
    }

    static void Moita(Graphics g, float x, float y, float s, int tipo)
    {
        Color[] cores = { F1, F3, F2, F1, F3 };
        for (int i = 0; i < 5; i++)
        {
            double a = Math.PI * (1.05 + i * 0.22);
            float l = s * (16 + (i * 7 + tipo * 5) % 9);
            var ponta = new PointF(x + (float)Math.Cos(a) * l, y + (float)Math.Sin(a) * l);
            using (var pincel = new SolidBrush(cores[(i + tipo) % cores.Length]))
                g.FillPolygon(pincel, new[] { new PointF(x - 6 * s, y), ponta, new PointF(x + 6 * s, y) });
        }
    }

    static void Tronco(Graphics g, float x0, float x1, float y0, float y1)
    {
        float w = x1 - x0;
        using (var a = new SolidBrush(T1)) g.FillRectangle(a, x0, y0, w * 0.35f, y1 - y0);
        using (var b = new SolidBrush(T2)) g.FillRectangle(b, x0 + w * 0.35f, y0, w * 0.35f, y1 - y0);
        using (var c = new SolidBrush(T3)) g.FillRectangle(c, x0 + w * 0.7f, y0, w * 0.3f, y1 - y0);
        using (var casca = new SolidBrush(Color.FromArgb(70, 16, 22, 36)))
            for (float y = y0 + 6; y < y1; y += 17)
            {
                g.FillPolygon(casca, new[] { new PointF(x0 + w * 0.2f, y), new PointF(x0 + w * 0.45f, y + 9), new PointF(x0 + w * 0.3f, y + 9) });
                g.FillPolygon(casca, new[] { new PointF(x0 + w * 0.6f, y + 8), new PointF(x0 + w * 0.85f, y + 15), new PointF(x0 + w * 0.7f, y + 16) });
            }
    }

    static void Ramo(Graphics g, float x0, float y0, float x1, float y1, float esp)
    {
        var topo = new[] { new PointF(x0, y0), new PointF(x1, y1), new PointF(x1, y1 + esp * 0.45f), new PointF(x0, y0 + esp * 0.45f) };
        var baixo = new[] { new PointF(x0, y0 + esp * 0.45f), new PointF(x1, y1 + esp * 0.45f), new PointF(x1, y1 + esp * 0.8f), new PointF(x0, y0 + esp) };
        using (var a = new SolidBrush(T1)) g.FillPolygon(a, topo);
        using (var b = new SolidBrush(T3)) g.FillPolygon(b, baixo);
        using (var c = new SolidBrush(Color.FromArgb(70, 16, 22, 36)))
            for (float x = x0 + 14; x < x1 - 6; x += 26)
            {
                float y = y0 + (y1 - y0) * (x - x0) / (x1 - x0);
                g.FillPolygon(c, new[] { new PointF(x, y + esp * 0.3f), new PointF(x + 9, y + esp * 0.5f), new PointF(x + 2, y + esp * 0.7f) });
            }
    }

    static void Copa(Graphics g, float cx, float cy, float r, int tipo)
    {
        Color[] cores = { F1, F3, F2, F1, F4, F3, F2 };
        for (int i = 0; i < 7; i++)
        {
            double a = i * Math.PI * 2 / 7 + tipo;
            double b = a + Math.PI * 2 / 7 + 0.25;
            float ra = r * (0.75f + 0.25f * ((i * 3 + tipo) % 4) / 3f);
            using (var pincel = new SolidBrush(cores[(i + tipo) % cores.Length]))
                g.FillPolygon(pincel, new[] { new PointF(cx, cy),
                    new PointF(cx + (float)Math.Cos(a) * ra, cy + (float)Math.Sin(a) * ra),
                    new PointF(cx + (float)Math.Cos(b) * ra * 0.9f, cy + (float)Math.Sin(b) * ra * 0.9f) });
        }
    }

    static void Vagalumes(Graphics g, double t, Color tinta)
    {
        for (int i = 0; i < 6; i++)
        {
            float v = (float)Math.Max(0, Math.Sin(t * 1.3 + i * 2.1));
            if (v < 0.05f) continue;
            float x = 16 + (i * 47) % 128 + 5 * (float)Math.Sin(t * 0.7 + i);
            float y = 48 + (i * 29) % 70 + 4 * (float)Math.Cos(t * 0.9 + i * 1.7);
            using (var halo = new SolidBrush(Color.FromArgb((int)(60 * v), tinta))) g.FillEllipse(halo, x - 3, y - 3, 6, 6);
            using (var miolo = new SolidBrush(Color.FromArgb((int)(230 * v), 255, 244, 200))) g.FillEllipse(miolo, x - 1, y - 1, 2, 2);
        }
    }

    static void Zs(Graphics g, double T, float x, float y, float forca)
    {
        if (forca < 0.05f) return;
        using (var fonte = new Font("Segoe UI", 8f, FontStyle.Bold, GraphicsUnit.Point))
            for (int i = 0; i < 3; i++)
            {
                double p = (T * 0.35 + i / 3.0) % 1.0;
                using (var pincel = new SolidBrush(Color.FromArgb((int)(Math.Sin(p * Math.PI) * 230 * forca), 240, 243, 250)))
                    g.DrawString(i == 0 ? "z" : "Z", fonte, pincel, x + (float)p * 16, y - (float)p * 24);
            }
    }

    static void Borboleta(Graphics g, PointF b, double T, Color tinta, float pousada)
    {
        float bate = (float)Math.Abs(Math.Cos(T * (pousada > 0 ? 3 : 15)));
        float a = 0.25f + 0.75f * bate;
        var claro = Color.FromArgb(245, Math.Min(255, tinta.R + 40), Math.Min(255, tinta.G + 40), Math.Min(255, tinta.B + 20));
        var escuro = Color.FromArgb(245, tinta);
        for (int lado = -1; lado <= 1; lado += 2)
        {
            using (var pincel = new SolidBrush(claro))
                g.FillPolygon(pincel, new[] { b, new PointF(b.X + lado * 7 * a, b.Y - 7), new PointF(b.X + lado * 8 * a, b.Y - 0.5f) });
            using (var pincel = new SolidBrush(escuro))
                g.FillPolygon(pincel, new[] { b, new PointF(b.X + lado * 6 * a, b.Y + 1), new PointF(b.X + lado * 3.5f * a, b.Y + 5.5f) });
        }
        using (var lapis = new Pen(Color.FromArgb(240, 40, 34, 44), 1.2f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            g.DrawLine(lapis, b.X, b.Y - 3, b.X, b.Y + 3.5f);
    }
}
