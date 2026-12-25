// Nyx control panel: the "Concluir" steps of the installer, available any time.
// Installed next to the project as Nyx-Panel.exe, with a Start menu shortcut.
// Build with installer\build.ps1 (.NET Framework 4.x, C# 5).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("Nyx Panel")]
[assembly: AssemblyProduct("Nyx")]
[assembly: AssemblyVersion("1.14.0.0")]

static class PanelProgram
{
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        var legacyMigration = Telas.DataDir;          // moves files saved under the old Portuguese names
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        // --root <folder>: use another installation (tests); default is this exe's folder.
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        for (int i = 0; i + 1 < args.Length; i++)
            if (args[i] == "--root") root = Path.GetFullPath(args[i + 1]).TrimEnd('\\');
        // --tela <name>: opens one window straight away (Start menu shortcuts).
        int screen = Array.IndexOf(args, "--tela");
        if (screen >= 0 && screen + 1 < args.Length)
        {
            var wanted = args[screen + 1];
            if (wanted == "iniciar")
            {
                var already = Telas.IsRunning();
                var message = Telas.StartAssistant(root);
                MessageBox.Show(message, "Nyx", MessageBoxButtons.OK,
                                already ? MessageBoxIcon.Information : MessageBoxIcon.None);
                return 0;
            }
            int shot = Array.IndexOf(args, "--capturar");
            if (shot >= 0 && shot + 1 < args.Length)
            {
                var form = Telas.Create(wanted, root);
                if (form != null) { Telas.Capture(form, args[shot + 1], 4); return 0; }
            }
            if (Telas.Open(null, wanted, root)) return 0;
        }
        var window = new ControlPanel(root);
        // --secao <name>: opens on that section (inicio, conectores, conversa, seguranca, sistema).
        int section = Array.IndexOf(args, "--secao");
        if (section >= 0 && section + 1 < args.Length)
            window.Select(ControlPanel.SectionIndex(args[section + 1]));
        int capture = Array.IndexOf(args, "--capturar");
        if (capture >= 0 && capture + 1 < args.Length)
        {
            window.CaptureTo(args[capture + 1]);    // draws the window; only reads state
            return 0;
        }
        Application.Run(window);
        return 0;
    }
}

class ControlPanel : Form
{
    // A line of a section: icon, name, one short state line and one button.
    class Row
    {
        public Label State;
        public Button Button;
    }

    // A connector card on the Conectores page.
    class Tile
    {
        public Panel Card;
        public Label State;
    }

    static readonly string[][] MessagingNames =
    {
        new[] { "whatsapp", "WhatsApp", "whatsapp" },
        new[] { "teams", "Teams", "" },
        new[] { "facebook", "Messenger", "messenger" },
    };

    static readonly string[] SectionNames = {
        Lang.T("Início", "Home"), Lang.T("Conectores", "Connectors"),
        Lang.T("Conversa", "Chat"), Lang.T("Segurança", "Security"), Lang.T("Sistema", "System") };
    static readonly char[] SectionGlyphs = { '\uE80F', '\uE71B', '\uE8BD', '\uE72E', '\uE713' };

    readonly string root;
    readonly string assistantDir;
    readonly string dataDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Nyx");
    readonly List<Panel> pages = new List<Panel>();
    readonly List<Button> navButtons = new List<Button>();
    readonly Dictionary<string, Tile> tiles = new Dictionary<string, Tile>();
    readonly ToolTip tips = new ToolTip { AutoPopDelay = 15000 };
    Row assistant, account, password, engine;
    Label wakeHint;
    CheckBox autostart;
    bool loadingAutostart;
    bool refreshing;
    DateTime lastRefresh = DateTime.MinValue;

    public ControlPanel(string root)
    {
        this.root = root;
        assistantDir = Path.Combine(root, "assistente");
        SuspendLayout();
        Theme.ApplyWindow(this, Lang.T("Painel do Nyx", "Nyx Panel"));
        var name = Telas.AssistantName();

        // Left: small logo, the name and the menu. Each item shows one page on the right.
        var sidebar = new Panel { Bounds = new Rectangle(0, 0, 220, 560), BackColor = Theme.Panel };
        var logo = new AnimatedLogo { Bounds = new Rectangle(50, 18, 120, 120), BackColor = Theme.Panel };
        var title = Theme.Label(name, 20, 142, 180, 32, Theme.Text);
        title.Font = new Font("Segoe UI", 15f, FontStyle.Bold);
        title.TextAlign = ContentAlignment.MiddleCenter;
        sidebar.Controls.AddRange(new Control[] { logo, title });
        for (int i = 0; i < SectionNames.Length; i++)
        {
            int index = i;
            var item = new Button
            {
                Text = "   " + SectionNames[i], Bounds = new Rectangle(0, 190 + i * 46, 220, 44),
                FlatStyle = FlatStyle.Flat, BackColor = Theme.Panel, ForeColor = Theme.Text,
                TextAlign = ContentAlignment.MiddleLeft, ImageAlign = ContentAlignment.MiddleLeft,
                TextImageRelation = TextImageRelation.ImageBeforeText,
                Padding = new Padding(18, 0, 0, 0), Font = new Font("Segoe UI", 11f),
                Image = Icons.Glyph(SectionGlyphs[i], 22, Color.Transparent, Theme.Muted),
                UseVisualStyleBackColor = false, Cursor = Cursors.Hand,
            };
            item.FlatAppearance.BorderSize = 0;
            item.FlatAppearance.MouseOverBackColor = Color.FromArgb(34, 44, 68);
            item.Click += delegate { Select(index); };
            navButtons.Add(item);
            sidebar.Controls.Add(item);
        }
        Controls.Add(sidebar);

        BuildHome(name);
        BuildConnectors();
        BuildConversation();
        BuildSecurity();
        BuildSystem();
        foreach (var page in pages) Controls.Add(page);

        var close = Theme.PrimaryButton(Lang.T("Fechar", "Close"), 736, 508, 100);
        close.Click += delegate { Close(); };
        Controls.Add(close);

        AutoScaleDimensions = new SizeF(96f, 96f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(false);
        Select(0);

        // The user finishes each step in another window; refresh when they come back.
        Activated += delegate { RefreshSoon(); RefreshPhone(); };
        Shown += delegate { RefreshSoon(); RefreshPhone(); RefreshStremio(); RefreshHome(); };
        var phoneTimer = new Timer { Interval = 15000 };
        phoneTimer.Tick += delegate { if (ActiveForm == this) RefreshPhone(); };
        phoneTimer.Start();
        FormClosed += delegate { phoneTimer.Dispose(); };
    }

    // Shows one section (also used by --secao in tests).
    public void Select(int index)
    {
        if (index < 0 || index >= pages.Count) return;
        for (int i = 0; i < pages.Count; i++)
        {
            bool on = i == index;
            pages[i].Visible = on;
            navButtons[i].BackColor = on ? Theme.Background : Theme.Panel;
            navButtons[i].ForeColor = on ? Theme.Accent : Theme.Text;
            var old = navButtons[i].Image;
            navButtons[i].Image = Icons.Glyph(SectionGlyphs[i], 22, Color.Transparent,
                                              on ? Theme.Accent : Theme.Muted);
            if (old != null) old.Dispose();
        }
    }

    public static int SectionIndex(string name)
    {
        var wanted = name.ToLowerInvariant();
        string[] keys = { "inicio", "conectores", "conversa", "seguranca", "sistema" };
        return Array.IndexOf(keys, wanted);
    }

    Panel NewPage(string title, string subtitle)
    {
        var page = new Panel { Bounds = new Rectangle(248, 20, 590, 480), Visible = false };
        page.Controls.Add(Theme.Title(title, 0, 0, 590));
        if (subtitle != null)
            page.Controls.Add(Theme.Label(subtitle, 0, 42, 580, 22, Theme.Muted));
        pages.Add(page);
        return page;
    }

    Row AddRow(Panel page, int y, Image icon, string title, string state, string buttonText,
               EventHandler onClick, string tip)
    {
        var picture = new PictureBox { Bounds = new Rectangle(0, y + 8, 40, 40), Image = icon,
                                       SizeMode = PictureBoxSizeMode.Zoom };
        var name = Theme.Label(title, 54, y + 6, 360, 22, Theme.Text);
        name.Font = new Font("Segoe UI", 10.5f, FontStyle.Bold);
        var stateLabel = Theme.Label(state, 54, y + 30, 360, 22, Theme.Muted);
        stateLabel.AutoEllipsis = true;
        page.Controls.AddRange(new Control[] { picture, name, stateLabel });
        Button button = null;
        if (buttonText != null)
        {
            button = Theme.Button(buttonText, 425, y + 11, 150);
            button.Click += onClick;
            page.Controls.Add(button);
        }
        page.Controls.Add(new Label { Bounds = new Rectangle(0, y + 60, 575, 1),
                                      BackColor = Color.FromArgb(40, 50, 74) });
        if (tip != null)
            foreach (Control control in new Control[] { picture, name, stateLabel })
                tips.SetToolTip(control, tip);
        return new Row { State = stateLabel, Button = button };
    }

    void AddTile(Panel page, string key, int column, int row, Image icon, string title,
                 string state, string screen, string tip)
    {
        var card = new Panel { Bounds = new Rectangle(column * 293, 60 + row * 86, 282, 74),
                               BackColor = Theme.Panel };
        var picture = new PictureBox { Bounds = new Rectangle(14, 15, 44, 44), Image = icon,
                                       SizeMode = PictureBoxSizeMode.Zoom };
        var name = Theme.Label(title, 70, 13, 200, 24, Theme.Text);
        name.Font = new Font("Segoe UI", 10.5f, FontStyle.Bold);
        var stateLabel = Theme.Label(state, 70, 39, 205, 22, Theme.Muted);
        stateLabel.AutoEllipsis = true;
        card.Controls.AddRange(new Control[] { picture, name, stateLabel });
        foreach (Control control in new Control[] { card, picture, name, stateLabel })
        {
            if (tip != null) tips.SetToolTip(control, tip);
            if (screen == null) continue;
            control.Cursor = Cursors.Hand;
            control.Click += delegate { Telas.Open(this, screen, root); };
            control.MouseEnter += delegate { card.BackColor = Color.FromArgb(34, 44, 68); };
            control.MouseLeave += delegate { card.BackColor = Theme.Panel; };
        }
        page.Controls.Add(card);
        tiles[key] = new Tile { Card = card, State = stateLabel };
    }

    // ---------- pages ----------

    void BuildHome(string name)
    {
        var page = NewPage(Lang.T("Início", "Home"), null);
        wakeHint = Theme.Label("", 0, 46, 575, 34, Theme.Text);
        wakeHint.Font = new Font("Segoe UI", 13f);
        page.Controls.Add(wakeHint);
        assistant = AddRow(page, 92, Icons.Glyph('\uE720', 40, Icons.Tint, Theme.Accent),
            Lang.T("Assistente", "Assistant"), Lang.T("conferindo...", "checking..."),
            Lang.T("Iniciar agora", "Start now"), delegate { StartAssistant(); },
            Lang.T("Liga o assistente, que fica esperando o chamado.",
                   "Starts the assistant, which then waits for its wake call."));
        account = AddRow(page, 156, Icons.Brand("claude", 40), Lang.T("Conta do Claude", "Claude account"),
            Lang.T("conferindo...", "checking..."),
            Lang.T("Entrar", "Sign in"), delegate { Launch("cmd.exe", "/k claude", root); },
            Lang.T("Conecta o Claude Code à sua conta. Abre um terminal com o comando claude.",
                   "Connects Claude Code to your account. Opens a terminal running claude."));
        engine = AddRow(page, 220, Icons.Glyph('\uE99A', 40, Icons.Tint, Theme.Accent),
            Lang.T("Modelo de IA", "AI model"), Lang.T("conferindo...", "checking..."),
            Lang.T("Alterar", "Change"), delegate { lastRefresh = DateTime.MinValue; Telas.Open(this, "engine", root); },
            Lang.T("Claude (padrão) ou NVIDIA Nemotron 3.5 Super, com a sua chave.",
                   "Claude (default) or NVIDIA Nemotron 3.5 Super, with your own key."));
        page.Controls.Add(Theme.Label(Lang.T("Primeira vez? Entre na conta, crie a senha em Segurança e "
            + "ligue o que quiser em Conectores.", "First time? Sign in, create the password under "
            + "Security and turn on what you want under Connectors."), 0, 300, 575, 44, Theme.Muted));
    }

    void BuildConnectors()
    {
        var page = NewPage(Lang.T("Conectores", "Connectors"), Lang.T("Clique num serviço para conectar ou ver os detalhes.", "Click a service to connect it or see the details."));
        string messages = Lang.T("O login é feito por você, na janela do navegador. Senhas, QR code e "
            + "códigos nunca passam pelo Claude.", "You sign in yourself, in the browser window. "
            + "Passwords, QR codes and codes never go through Claude.");
        string checking = Lang.T("conferindo...", "checking...");
        AddTile(page, "whatsapp", 0, 0, Icons.Brand("whatsapp", 44), "WhatsApp", checking,
                "mensagens", messages);
        AddTile(page, "teams", 1, 0, Icons.Glyph('\uE8BD', 44, Color.FromArgb(80, 89, 201), Color.White),
                "Teams", checking, "mensagens", messages);
        AddTile(page, "facebook", 0, 1, Icons.Brand("messenger", 44), "Messenger", checking,
                "mensagens", messages);
        AddTile(page, "gmail", 1, 1, Icons.Brand("gmail", 44), "Gmail", checking,
                "mensagens", messages);
        AddTile(page, "phone", 0, 2, Icons.Brand("android", 44), Lang.T("Celular Android", "Android phone"),
                checking, "celular", Lang.T("A Nyx controla um Android pela rede (scrcpy). "
                + "No celular: Opções do desenvolvedor > Depuração por Wi-Fi.", "Nyx controls an Android over the network (scrcpy). "
                + "On the phone: Developer options > Wireless debugging."));
        AddTile(page, "stremio", 1, 2, Icons.Brand("stremio", 44), "Stremio", checking,
                "stremio", Lang.T("Filmes e séries por voz, e transmitir para a TV ou o celular.", "Movies and shows by voice, and casting to the TV or a phone."));
        AddTile(page, "steam", 0, 3, Icons.Brand("steam", 44), "Steam", Lang.T("pronta, nada a configurar", "ready, nothing to set up"),
                null, Lang.T("A Nyx abre jogos e telas da Steam por voz.", "Nyx opens Steam games and screens by voice."));
        AddTile(page, "home", 1, 3, Icons.Glyph('\uE80F', 44, Color.FromArgb(3, 169, 244), Color.White),
                Lang.T("Casa inteligente", "Smart home"), checking, "home",
                Lang.T("Home Assistant: luzes, TV, tomadas e portões por voz.", "Home Assistant: lights, TV, outlets and gates by voice."));
        AddTile(page, "extras", 0, 4, Icons.Brand("modelcontextprotocol", 44), Lang.T("Outros conectores", "Other connectors"),
                Lang.T("servidores MCP extras", "extra MCP servers"), "conectores",
                Lang.T("Ligue qualquer servidor MCP. Vale na próxima vez que você chamar a Nyx.", "Turn on any MCP server. It applies the next time you call Nyx."));
    }

    void BuildConversation()
    {
        var page = NewPage("Conversa", null);
        AddRow(page, 50, Icons.Glyph('\uE77B', 40, Icons.Tint, Theme.Accent), "Tratamento",
            "Como a Nyx chama você", "Alterar", delegate { Telas.Open(this, "nome", root); }, null);
        AddRow(page, 114, Icons.Glyph('\uE716', 40, Icons.Tint, Theme.Accent),
            "Faça a Nyx te conhecer", "Opcional: ela pergunta sobre você por voz", "Começar",
            delegate
            {
                bool ok;
                var message = Telas.StartInterview(root, out ok);
                MessageBox.Show(this, message, Text, MessageBoxButtons.OK,
                                ok ? MessageBoxIcon.Information : MessageBoxIcon.Warning);
            }, null);
        AddRow(page, 178, Icons.Glyph('\uE8EA', 40, Icons.Tint, Theme.Accent), "Outro ponto de entrada",
            "Converse pelo navegador de outro aparelho", "Abrir",
            delegate { Telas.Open(this, "call", root); },
            "Celular, tablet ou outro computador.");
        AddRow(page, 242, Icons.Glyph('\uE8F2', 40, Icons.Tint, Theme.Accent), "Chat por texto",
            "Escreva para a Nyx, no PC ou no celular", "Abrir",
            delegate { Launch(Pythonw(), "chat_server.py open", assistantDir); },
            "Mesmas ferramentas, regras e permissões da voz. Pede a senha, se houver uma.");
    }

    void BuildSecurity()
    {
        var page = NewPage("Segurança", null);
        password = AddRow(page, 50, Icons.Glyph('\uE72E', 40, Icons.Tint, Theme.Accent),
            "Senha falada", "conferindo...", "Criar senha",
            delegate { Telas.Open(this, "senha", root); }, "Senha para ações sensíveis.");
        AddRow(page, 114, Icons.Glyph('\uEA18', 40, Icons.Tint, Theme.Accent),
            "Permissões e Minhas regras", "O que ela faz sozinha, confirma ou nunca faz", "Abrir",
            delegate { Telas.Open(this, "permissoes", root); }, null);
    }

    void BuildSystem()
    {
        var page = NewPage("Sistema", null);
        AddRow(page, 50, Icons.Glyph('\uE7E8', 40, Icons.Tint, Theme.Accent), "Iniciar com o Windows",
            "Liga o Nyx sozinho quando você entra no Windows", null, null, null);
        autostart = Theme.Check("Ligado", 425, 66, 150);
        autostart.CheckedChanged += delegate
        {
            if (loadingAutostart) return;
            try { Telas.SetStartsWithWindows(root, autostart.Checked); }
            catch (Exception error) { MessageBox.Show(this, error.Message, Text); }
        };
        page.Controls.Add(autostart);
        AddRow(page, 114, Icons.Glyph('\uE838', 40, Icons.Tint, Theme.Accent), "Pasta da instalação",
            root, "Abrir a pasta", delegate { Launch("explorer.exe", "\"" + root + "\"", null); },
            root);
        var version = Assembly.GetExecutingAssembly().GetName().Version;
        page.Controls.Add(Theme.Label("Versão " + version.ToString(3) + ". Dica: digite \"nyx\" no "
            + "menu Iniciar para abrir este painel.", 0, 196, 575, 44, Theme.Muted));
    }

    // ---------- state ----------

    struct State
    {
        public bool LoggedIn, HasPassword, Running, Autostart, Gmail, Nvidia;
        public List<string> Accounts;
    }

    async void RefreshSoon()
    {
        if (refreshing || (DateTime.Now - lastRefresh).TotalSeconds < 2) return;
        refreshing = true;
        try
        {
            var state = await Task.Run(() => ReadState());
            ShowState(state);
        }
        finally
        {
            refreshing = false;
            lastRefresh = DateTime.Now;
        }
    }

    State ReadState()
    {
        var state = new State { Accounts = new List<string>() };
        // Only checks that the files exist: their contents are never read.
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        state.LoggedIn = File.Exists(Path.Combine(home, @".claude\.credentials.json"))
            || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("ANTHROPIC_API_KEY",
                                         EnvironmentVariableTarget.User))
            || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("ANTHROPIC_API_KEY"));
        state.Nvidia = Telas.UsesNvidia();
        state.HasPassword = File.Exists(Path.Combine(dataDir, "password.json"));
        var profiles = Path.Combine(dataDir, @"messengers\profiles");
        foreach (var service in MessagingNames)
            if (File.Exists(Path.Combine(profiles, service[0] + ".connected")))
                state.Accounts.Add(service[0]);
        state.Gmail = File.Exists(Path.Combine(dataDir, "gmail.json"));
        state.Running = Telas.IsRunning();
        state.Autostart = Telas.StartsWithWindows();
        return state;
    }

    void ShowState(State state)
    {
        Mark(account.State, state.LoggedIn, Lang.T("conectada", "connected"), Lang.T("ainda não entrou", "not signed in yet"));
        if (state.Nvidia && !state.LoggedIn)
            Say(account.State, Lang.T("•  não é necessária com a NVIDIA", "•  not needed with NVIDIA"), Theme.Muted);
        Say(engine.State, state.Nvidia ? Lang.T("NVIDIA (uso gratuito: só protótipo, 40 pedidos/min)",
                                                "NVIDIA (free use: prototyping only, 40 requests/min)")
                                       : Lang.T("Claude (padrão)", "Claude (default)"),
            state.Nvidia ? Theme.Accent : Theme.Success);
        Mark(password.State, state.HasPassword, Lang.T("criada", "created"), Lang.T("ainda sem senha", "no password yet"));
        password.Button.Text = state.HasPassword ? Lang.T("Trocar senha", "Change password") : Lang.T("Criar senha", "Create password");
        Mark(assistant.State, state.Running, Lang.T("rodando", "running"), Lang.T("parado", "stopped"));
        assistant.Button.Text = state.Running ? Lang.T("Já está rodando", "Already running") : Lang.T("Iniciar agora", "Start now");
        wakeHint.Text = state.Running ? Lang.T("Diga \"Olá ", "Say \"Hi ") + Telas.AssistantName() + "\"."
                                      : Lang.T("O assistente está parado.", "The assistant is stopped.");
        wakeHint.ForeColor = state.Running ? Theme.Text : Theme.Accent;
        foreach (var service in MessagingNames)
            Optional(tiles[service[0]].State, state.Accounts.Contains(service[0]));
        Optional(tiles["gmail"].State, state.Gmail);
        loadingAutostart = true;
        autostart.Checked = state.Autostart;
        loadingAutostart = false;
    }

    bool checkingPhone;

    // Asks adb (through Python) apart from the other states: it can take a few seconds.
    async void RefreshPhone()
    {
        if (checkingPhone) return;
        checkingPhone = true;
        var answer = await Api.Call(root, new[] { "phone-status" }, null);
        checkingPhone = false;
        if (IsDisposed) return;
        Color color;
        var headline = PhoneForm.Headline(answer, out color);
        var state = Api.Text(answer, "state");
        if (state == "connected")
        {
            var model = Api.Text(answer, "model");
            int code = model.IndexOf(" (");           // the marketing name is enough here
            if (code > 0) model = model.Substring(0, code);
            headline = "✓ " + model;
        }
        else if (state == "paired") headline = Lang.T("!  pareado, não conectado", "!  paired, not connected");
        else if (state == "disconnected" || state == "missing") headline = Lang.T("•  desconectado", "•  disconnected");
        else headline = "✗ " + (Api.Failed(answer) ? Api.Text(answer, "erro")
                                                   : Api.Text(answer, "message"));
        var label = tiles["phone"].State;
        label.Text = headline;
        label.ForeColor = color;
        tips.SetToolTip(label, headline + (state == "connected" ? " — " + Api.Text(answer, "address")
                                                                 : ""));
    }

    async void RefreshStremio()
    {
        var answer = await Api.Call(root, new[] { "stremio-status", "brief" }, null);
        if (IsDisposed) return;
        var label = tiles["stremio"].State;
        if (Api.Failed(answer) || !Api.Flag(answer, "installed"))
        {
            Say(label, Lang.T("•  não instalado", "•  not installed"), Theme.Muted);
            return;
        }
        bool open = Api.Flag(answer, "app") || Api.Flag(answer, "web");
        Say(label, open ? Lang.T("✓ aberto", "✓ open") : Lang.T("•  fechado", "•  closed"), open ? Theme.Success : Theme.Muted);
    }

    async void RefreshHome()
    {
        var answer = await Api.Call(root, new[] { "ha-status" }, null);
        if (IsDisposed) return;
        var label = tiles["home"].State;
        if (Api.Failed(answer) || !Api.Flag(answer, "conectado"))
        {
            Say(label, Lang.T("•  não conectado", "•  not connected"), Theme.Muted);
            return;
        }
        if (!Api.Flag(answer, "online")) { Say(label, Lang.T("✗  HA não responde", "✗  HA not responding"), Theme.Error); return; }
        Say(label, "✓ " + Api.Text(answer, "liberados") + Lang.T(" dispositivos liberados", " devices allowed"), Theme.Success);
    }

    static void Mark(Label label, bool done, string yes, string no)
    {
        Say(label, (done ? "✓ " : "•  ") + (done ? yes : no), done ? Theme.Success : Theme.Accent);
    }

    // Connectors are optional: "not connected" is grey, not a warning.
    static void Optional(Label label, bool connected)
    {
        Say(label, connected ? Lang.T("✓ conectado", "✓ connected") : Lang.T("•  não conectado", "•  not connected"),
            connected ? Theme.Success : Theme.Muted);
    }

    static void Say(Label label, string text, Color color)
    {
        label.Text = text;
        label.ForeColor = color;
    }

    // ---------- actions ----------

    string Pythonw() { return Path.Combine(assistantDir, @"venv\Scripts\pythonw.exe"); }

    void StartAssistant()
    {
        var already = Telas.IsRunning();
        var message = Telas.StartAssistant(root);
        if (already)
            MessageBox.Show(this, message, Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
        var timer = new Timer { Interval = 4000 };
        timer.Tick += delegate { timer.Dispose(); lastRefresh = DateTime.MinValue; RefreshSoon(); };
        timer.Start();
    }

    void Launch(string program, string arguments, string workingDir)
    {
        if (workingDir != null && !Directory.Exists(workingDir))
        {
            MessageBox.Show(this, "Não achei a instalação do Nyx em " + root + ".", Text,
                            MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        try
        {
            RefreshPath();
            var info = new ProcessStartInfo(program, arguments) { UseShellExecute = false };
            if (workingDir != null) info.WorkingDirectory = workingDir;
            Process.Start(info);
        }
        catch (Exception error) { MessageBox.Show(this, error.Message, Text); }
    }

    // Programs installed after this window opened (Claude Code, Python) join the PATH.
    static void RefreshPath()
    {
        var machine = Environment.GetEnvironmentVariable("Path", EnvironmentVariableTarget.Machine);
        var user = Environment.GetEnvironmentVariable("Path", EnvironmentVariableTarget.User);
        Environment.SetEnvironmentVariable("Path", machine + ";" + user);
    }

    // ---------- tests ----------

    public void CaptureTo(string file)
    {
        Telas.PlaceForTest(this);
        Show();                                     // "Shown" also checks the phone
        ShowState(ReadState());
        var until = DateTime.Now.AddSeconds(6);
        while (DateTime.Now < until)
        {
            Application.DoEvents();
            System.Threading.Thread.Sleep(30);
        }
        using (var image = new Bitmap(Width, Height))
        {
            DrawToBitmap(image, new Rectangle(0, 0, Width, Height));
            image.Save(file, ImageFormat.Png);
        }
        Close();
    }
}

// The eye in the sidebar: blinks, looks around and pulses while Nyx talks.
class AnimatedLogo : Control
{
    readonly LeopardEye eye = new LeopardEye();
    readonly Timer timer = new Timer { Interval = 40 };
    readonly DateTime start = DateTime.Now;
    readonly string state = System.IO.Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Nyx\state.txt");
    bool talking;
    int ticks;
    float voice;

    public AnimatedLogo()
    {
        DoubleBuffered = true;
        timer.Tick += delegate
        {
            if (ticks++ % 8 == 0)
                try { talking = System.IO.File.ReadAllText(state).StartsWith("falando"); }
                catch (System.IO.IOException) { talking = false; }
                catch (UnauthorizedAccessException) { talking = false; }
            Invalidate();
        };
        timer.Start();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        double t = (DateTime.Now - start).TotalSeconds;
        float target = talking ? (float)Math.Abs(Math.Sin(t * 11) * Math.Sin(t * 4.7 + 1))
                               : 0.1f + 0.1f * (float)Math.Sin(t * 1.6);
        voice += (target - voice) * 0.5f;
        double blink = t % 4.3;
        float open = blink < 0.18 ? 1f - (float)Math.Sin(blink / 0.18 * Math.PI) : 1f;
        LogoArt.Draw(e.Graphics, eye, Width, false, open, voice, (float)Math.Sin(t * 0.7) * 0.6f, t);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { timer.Dispose(); eye.Dispose(); }
        base.Dispose(disposing);
    }
}
