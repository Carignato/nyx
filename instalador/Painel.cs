// Nyx control panel: the "Concluir" steps of the installer, available any time.
// Installed next to the project as Nyx-Painel.exe, with a Start menu shortcut.
// Build with instalador\build.ps1 (.NET Framework 4.x, C# 5).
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

[assembly: AssemblyTitle("Painel do Nyx")]
[assembly: AssemblyProduct("Nyx")]
[assembly: AssemblyVersion("1.0.0.0")]

static class PanelProgram
{
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        // --root <folder>: use another installation (tests); default is this exe's folder.
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        for (int i = 0; i + 1 < args.Length; i++)
            if (args[i] == "--root") root = Path.GetFullPath(args[i + 1]).TrimEnd('\\');
        var window = new ControlPanel(root);
        int capture = Array.IndexOf(args, "--capturar");
        if (capture >= 0 && capture + 1 < args.Length)
        {
            window.CaptureTo(args[capture + 1]);    // only draws the window; runs nothing
            return 0;
        }
        Application.Run(window);
        return 0;
    }
}

class ControlPanel : Form
{
    // A numbered step: button, what it does and its current state.
    class Step
    {
        public Button Button;
        public Label Status;
    }

    static readonly Dictionary<string, string> MessagingNames = new Dictionary<string, string>
    {
        { "whatsapp", "WhatsApp" }, { "teams", "Teams" }, { "facebook", "Facebook" },
    };

    readonly string root;
    readonly string assistantDir;
    readonly string dataDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Nyx");
    Step account, password, messaging, start;
    Label hint;
    bool refreshing;
    DateTime lastRefresh = DateTime.MinValue;

    public ControlPanel(string root)
    {
        this.root = root;
        assistantDir = Path.Combine(root, "assistente");
        SuspendLayout();
        Theme.ApplyWindow(this, "Painel do Nyx");

        var sidebar = Theme.Sidebar();
        var name = AssistantName();
        var title = Theme.Label(name, 20, 215, 180, 34, Theme.Text);
        title.Font = new Font("Segoe UI", 15f, FontStyle.Bold);
        title.TextAlign = ContentAlignment.MiddleCenter;
        hint = Theme.Label("", 20, 255, 180, 60, Theme.Muted);
        hint.TextAlign = ContentAlignment.TopCenter;
        var folder = Theme.Label(root, 14, 500, 192, 44, Theme.Muted);
        folder.Font = new Font("Segoe UI", 7.5f);
        sidebar.Controls.AddRange(new Control[] { title, hint, folder });
        Controls.Add(sidebar);

        var page = new Panel { Bounds = new Rectangle(248, 20, 590, 475) };
        page.Controls.Add(Theme.Title("Painel do " + name, 0, 0, 590));
        page.Controls.Add(Theme.Label("Faça os passos na ordem. Cada botão abre uma janela "
                                      + "própria, e o estado se atualiza quando você volta "
                                      + "para cá.", 0, 44, 580, 44, Theme.Muted));

        account = AddStep(page, 100, "1. Entrar na conta", "Conecte o Claude Code à sua conta.",
            delegate { Launch("cmd.exe", "/k claude", root); });
        password = AddStep(page, 164, "2. Criar senha",
            "Senha falada para ações sensíveis. Digite só na janela.",
            delegate { Launch("cmd.exe", "/c definir-senha.cmd", assistantDir); });
        messaging = AddStep(page, 228, "3. Conectar mensagens",
            "WhatsApp, Teams, Facebook e Gmail. Você faz o login.",
            delegate { Launch(Pythonw(), "configurar_mensagens.pyw", assistantDir); });
        start = AddStep(page, 292, "4. Iniciar agora", "Liga o assistente e fica esperando o "
            + "chamado.", delegate { StartAssistant(); });

        page.Controls.Add(new Label { Bounds = new Rectangle(0, 350, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        AddExtra(page, 366, "Adicionar conectores", "Opcional: ligue qualquer conector MCP.",
            delegate { Launch("cmd.exe", "/c conectores.cmd", assistantDir); });
        AddExtra(page, 420, "Abrir a pasta", "Guia, documentação e scripts.",
            delegate { Launch("explorer.exe", "\"" + root + "\"", null); });
        Controls.Add(page);

        var close = Theme.PrimaryButton("Fechar", 736, 508, 100);
        close.Click += delegate { Close(); };
        Controls.Add(close);

        AutoScaleDimensions = new SizeF(96f, 96f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(false);

        // The user finishes each step in another window; refresh when they come back.
        Activated += delegate { RefreshSoon(); };
        Shown += delegate { RefreshSoon(); };
    }

    Step AddStep(Panel page, int y, string title, string description, EventHandler onClick)
    {
        var button = Theme.Button(title, 0, y, 190);
        button.Click += onClick;
        var text = Theme.Label(description, 205, y - 2, 370, 22, Theme.Text);
        var status = Theme.Label("conferindo...", 205, y + 20, 370, 22, Theme.Muted);
        page.Controls.AddRange(new Control[] { button, text, status });
        return new Step { Button = button, Status = status };
    }

    void AddExtra(Panel page, int y, string title, string description, EventHandler onClick)
    {
        var button = Theme.Button(title, 0, y, 190);
        button.Click += onClick;
        page.Controls.Add(button);
        page.Controls.Add(Theme.Label(description, 205, y + 8, 370, 22, Theme.Muted));
    }

    // ---------- state ----------

    struct State
    {
        public bool LoggedIn, HasPassword, Running;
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
        state.HasPassword = File.Exists(Path.Combine(dataDir, "senha.json"));
        var profiles = Path.Combine(dataDir, @"mensageiros\perfis");
        foreach (var service in MessagingNames)
            if (File.Exists(Path.Combine(profiles, service.Key + ".conectado")))
                state.Accounts.Add(service.Value);
        if (File.Exists(Path.Combine(dataDir, "gmail.json"))) state.Accounts.Add("Gmail");
        state.Running = IsRunning();
        return state;
    }

    // True when a Python process is running this installation's nyx.py.
    bool IsRunning()
    {
        try
        {
            using (var search = new ManagementObjectSearcher(
                "SELECT CommandLine FROM Win32_Process WHERE Name = 'pythonw.exe' "
                + "OR Name = 'python.exe'"))
                foreach (ManagementObject process in search.Get())
                {
                    var line = process["CommandLine"] as string;
                    if (line != null && line.IndexOf("nyx.py", StringComparison.OrdinalIgnoreCase) >= 0)
                        return true;
                }
        }
        catch (Exception) { }
        return false;
    }

    void ShowState(State state)
    {
        Mark(account, state.LoggedIn, "conta conectada", "ainda não entrou");
        Mark(password, state.HasPassword, "senha criada", "ainda sem senha");
        Mark(messaging, state.Accounts.Count > 0, string.Join(", ", state.Accounts),
             "nenhuma conta conectada (opcional)");
        Mark(start, state.Running, "rodando", "parado");
        start.Button.Text = state.Running ? "4. Já está rodando" : "4. Iniciar agora";
        hint.Text = state.Running ? "Diga \"Olá " + AssistantName() + "\"."
                                  : "Clique em Iniciar agora para usar.";
    }

    static void Mark(Step step, bool done, string yes, string no)
    {
        step.Status.Text = (done ? "✓ " : "•  ") + (done ? yes : no);
        step.Status.ForeColor = done ? Theme.Success : Theme.Accent;
    }

    string AssistantName()
    {
        try
        {
            var file = Path.Combine(dataDir, "config.json");
            if (File.Exists(file))
            {
                var data = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(
                    File.ReadAllText(file));
                object name;
                if (data.TryGetValue("nome", out name) && name is string
                    && ((string)name).Trim().Length > 0)
                    return ((string)name).Trim();
            }
        }
        catch (Exception) { }
        return "Nyx";
    }

    // ---------- actions ----------

    string Pythonw() { return Path.Combine(assistantDir, @"venv\Scripts\pythonw.exe"); }

    void StartAssistant()
    {
        if (IsRunning())
        {
            MessageBox.Show(this, "O assistente já está rodando. Diga \"Olá " + AssistantName()
                            + "\".", Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        Launch(Pythonw(), "nyx.py", assistantDir);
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
        Show();
        ShowState(ReadState());
        var until = DateTime.Now.AddSeconds(1);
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
