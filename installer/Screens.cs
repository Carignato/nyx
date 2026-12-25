// Nyx windows shared by the installer and the control panel (.NET Framework 4.x, C# 5).
// Every screen has the same look as the installer (Theme.cs) and talks to the Python side
// through assistente\panel_api.py: one JSON line in, one JSON line out.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Management;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// ---------- bridge to Python ----------

static class Api
{
    static readonly List<Process> running = new List<Process>();

    public static string Quote(string arg)
    {
        if (arg.Length > 0 && arg.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return arg;
        var text = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in arg)
        {
            if (c == '\\') { slashes++; continue; }
            if (c == '"') { text.Append('\\', slashes * 2 + 1); text.Append('"'); }
            else { text.Append('\\', slashes); text.Append(c); }
            slashes = 0;
        }
        text.Append('\\', slashes * 2);
        text.Append('"');
        return text.ToString();
    }

    static Dictionary<string, object> Fail(string message)
    {
        return new Dictionary<string, object> { { "erro", message } };
    }

    public static bool Failed(Dictionary<string, object> answer) { return answer.ContainsKey("erro"); }

    public static string Text(Dictionary<string, object> answer, string key)
    {
        object value;
        return answer.TryGetValue(key, out value) && value != null ? value.ToString() : "";
    }

    public static bool Flag(Dictionary<string, object> answer, string key)
    {
        object value;
        return answer.TryGetValue(key, out value) && value is bool && (bool)value;
    }

    // Runs panel_api.py <args>. `input` (if any) goes to stdin as JSON: secrets never touch
    // the command line.
    public static Task<Dictionary<string, object>> Call(string root, string[] args, object input)
    {
        return Call(root, args, input, null);
    }

    // `onEvent` receives each stdout line that starts with "@" (without the "@"), while the
    // command is still running; the window uses it to say "speak now".
    public static Task<Dictionary<string, object>> Call(string root, string[] args, object input,
                                                        Action<string> onEvent)
    {
        return Task.Run(delegate
        {
            var python = Path.Combine(root, @"assistente\venv\Scripts\python.exe");
            var script = Path.Combine(root, @"assistente\panel_api.py");
            if (!File.Exists(python) || !File.Exists(script))
                return Fail("Não achei o assistente instalado em " + root
                            + ". Rode o instalador de novo.");
            var line = new StringBuilder("-X utf8 " + Quote(script));
            foreach (var arg in args) line.Append(' ').Append(Quote(arg));
            var start = new ProcessStartInfo(python, line.ToString())
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
                WorkingDirectory = Path.Combine(root, "assistente"),
            };
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            try
            {
                using (var process = new Process { StartInfo = start })
                {
                    process.Start();
                    lock (running) running.Add(process);
                    var errors = new StringBuilder();
                    process.ErrorDataReceived += (s, e) => { if (e.Data != null) errors.AppendLine(e.Data); };
                    process.BeginErrorReadLine();
                    if (input != null)
                        process.StandardInput.Write(new JavaScriptSerializer().Serialize(input));
                    process.StandardInput.Close();
                    var all = new StringBuilder();
                    string text;
                    while ((text = process.StandardOutput.ReadLine()) != null)
                    {
                        if (text.StartsWith("@"))
                        {
                            if (onEvent != null) onEvent(text.Substring(1).Trim());
                        }
                        else all.AppendLine(text);
                    }
                    string output = all.ToString();
                    process.WaitForExit();
                    lock (running) running.Remove(process);
                    string last = "";
                    foreach (var piece in output.Split('\n'))
                        if (piece.TrimStart().StartsWith("{")) last = piece.Trim();
                    if (last.Length == 0)
                    {
                        var detail = errors.ToString().Trim();
                        if (detail.Length > 300) detail = detail.Substring(detail.Length - 300);
                        return Fail("O Nyx não respondeu. " + detail);
                    }
                    return new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(last);
                }
            }
            catch (Exception error) { return Fail(error.Message); }
        });
    }

    // Closing a window that waits for a login must not leave Chrome or Python behind.
    public static void KillAll()
    {
        Process[] copy;
        lock (running) copy = running.ToArray();
        foreach (var process in copy)
            try
            {
                Process.Start(new ProcessStartInfo("taskkill.exe", "/T /F /PID " + process.Id)
                              { UseShellExecute = false, CreateNoWindow = true });
            }
            catch (Exception) { }
    }
}

// ---------- shared helpers ----------

static class Telas
{
    static bool migrated;

    public static string DataDir
    {
        get
        {
            var dir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Nyx");
            if (!migrated) { migrated = true; MigrateLegacyNames(dir); }
            return dir;
        }
    }

    // Files saved under the old Portuguese names move to the English names (never overwrites).
    static void MigrateLegacyNames(string dir)
    {
        if (!Directory.Exists(dir)) return;
        string[] names =
        {
            "senha.json", "password.json", "conectores.json", "connectors.json",
            "permissoes.json", "permissions.json", "pedidos_para_o_claude.md", "requests_for_claude.md",
            "sobre_mim.md", "about_me.md", "sobre_mim.md.bak", "about_me.md.bak", "carinha.ini", "face.ini",
            "estado.txt", "state.txt", "comando.txt", "command.txt", "perfil-chrome", "chrome-profile",
            "mensageiros", "messengers", "messengers" + Path.DirectorySeparatorChar + "perfis",
            "messengers" + Path.DirectorySeparatorChar + "profiles"
        };
        for (int i = 0; i + 1 < names.Length; i += 2)
        {
            try
            {
                var from = Path.Combine(dir, names[i]);
                var to = Path.Combine(dir, names[i + 1]);
                if (File.Exists(to) || Directory.Exists(to)) continue;
                if (File.Exists(from)) File.Move(from, to);
                else if (Directory.Exists(from)) Directory.Move(from, to);
            }
            catch (Exception) { }
        }
        var profiles = Path.Combine(dir, "messengers", "profiles");
        if (Directory.Exists(profiles))
            foreach (var mark in Directory.GetFiles(profiles, "*.conectado"))
                try { File.Move(mark, Path.ChangeExtension(mark, ".connected")); } catch (Exception) { }
    }

    // Only the choice is read here; the key in that file stays encrypted.
    public static bool UsesNvidia()
    {
        try
        {
            var file = Path.Combine(DataDir, "ai_engine.json");
            return File.Exists(file)
                && Regex.IsMatch(File.ReadAllText(file), "\"engine\"\\s*:\\s*\"nvidia\"");
        }
        catch (Exception) { return false; }
    }

    public static string AssistantName()
    {
        try
        {
            var file = Path.Combine(DataDir, "config.json");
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

    public static string Pythonw(string root)
    {
        return Path.Combine(root, @"assistente\venv\Scripts\pythonw.exe");
    }

    // True when a Python process is running this installation's nyx.py (or, with `marker`,
    // any Python process whose command line contains it, e.g. "--conhecer").
    public static bool IsRunning(string marker = "nyx.py")
    {
        try
        {
            using (var search = new ManagementObjectSearcher(
                "SELECT CommandLine FROM Win32_Process WHERE Name = 'pythonw.exe' "
                + "OR Name = 'python.exe'"))
                foreach (ManagementObject process in search.Get())
                {
                    var line = process["CommandLine"] as string;
                    if (line != null && line.IndexOf(marker, StringComparison.OrdinalIgnoreCase) >= 0)
                        return true;
                }
        }
        catch (Exception) { }
        return false;
    }

    // Starts the assistant. Returns a sentence to show the user.
    public static string StartAssistant(string root)
    {
        if (IsRunning()) return "O assistente já está rodando. Diga \"Olá " + AssistantName() + "\".";
        var python = Pythonw(root);
        if (!File.Exists(python))
            return "Não achei o assistente instalado em " + root + ". Rode o instalador de novo.";
        try
        {
            Process.Start(new ProcessStartInfo(python, "nyx.py")
                          { UseShellExecute = false,
                            WorkingDirectory = Path.Combine(root, "assistente") });
        }
        catch (Exception error) { return error.Message; }
        return "Nyx iniciado. Em alguns segundos, diga \"Olá " + AssistantName() + "\".";
    }

    // "Faça a Nyx te conhecer": opens the voice interview (conversation.py --conhecer). Returns a
    // sentence to show the user; `ok` tells whether it started.
    public static string StartInterview(string root, out bool ok)
    {
        ok = false;
        if (IsRunning("--conhecer"))
            return AssistantName() + " já está conversando com você. Responda em voz alta.";
        var python = Pythonw(root);
        if (!File.Exists(python))
            return "Não achei o assistente instalado em " + root + ". Rode o instalador de novo.";
        try
        {
            Process.Start(new ProcessStartInfo(python, "conversation.py --conhecer")
                          { UseShellExecute = false,
                            WorkingDirectory = Path.Combine(root, "assistente") });
        }
        catch (Exception error) { return error.Message; }
        ok = true;
        return AssistantName() + " vai começar a falar em alguns segundos. Responda em voz "
               + "alta; para parar, diga \"pare\".";
    }

    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";

    public static bool StartsWithWindows()
    {
        using (var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(RunKey))
            return key != null && key.GetValue("Nyx") != null;
    }

    public static void SetStartsWithWindows(string root, bool on)
    {
        using (var key = Microsoft.Win32.Registry.CurrentUser.CreateSubKey(RunKey))
        {
            if (on)
                key.SetValue("Nyx", "\"" + Pythonw(root) + "\" \""
                             + Path.Combine(root, @"assistente\nyx.py") + "\"");
            else if (key.GetValue("Nyx") != null) key.DeleteValue("Nyx");
        }
    }

    // The phone call server (call_server.py) has its own logon entry, off by default.
    public static bool CallStartsWithWindows()
    {
        using (var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(RunKey))
            return key != null && key.GetValue("NyxCall") != null;
    }

    public static void SetCallStartsWithWindows(string root, bool on)
    {
        using (var key = Microsoft.Win32.Registry.CurrentUser.CreateSubKey(RunKey))
        {
            if (on)
                key.SetValue("NyxCall", "\"" + Pythonw(root) + "\" \""
                             + Path.Combine(root, @"assistente\call_server.py") + "\" autostart");
            else if (key.GetValue("NyxCall") != null) key.DeleteValue("NyxCall");
        }
    }

    public static Form Create(string screen, string root)
    {
        switch (screen)
        {
            case "mensagens": return new MessagesForm(root);
            case "senha": return new PasswordForm(root);
            case "conectores": return new ConnectorsForm(root);
            case "nome": return new NameForm(root);
            case "engine": return new EngineForm(root);
            case "permissoes": return new PermissionsForm(root);
            case "regras": return new RulesForm(root);
            case "celular": return new PhoneForm(root);
            case "phone-qr": return new QrForm(root);
            case "call": return new CallForm(root);
            case "call-qr": return new CallQrForm(root);
            case "stremio": return new StremioForm(root);
            case "torbox": return new TorBoxForm(root);
            case "stremio-phone": return new DevicesForm(root, true);
            case "home": return new HomeForm(root);
            case "devices": return new DevicesForm(root, false);
            case "devices-pair": return new DevicesForm(root, true);
            case "devices-help": return new DevicesForm(root, "help");
            default: return null;
        }
    }

    // Opens a screen by name. Returns false for an unknown name.
    public static bool Open(IWin32Window owner, string screen, string root)
    {
        var form = Create(screen, root);
        if (form == null) return false;
        using (form) form.ShowDialog(owner);
        return true;
    }

    public static bool Testing;

    // Tests only: the secondary monitor, or off screen when there is just one.
    public static void PlaceForTest(Form form)
    {
        Testing = true;                     // the window shows without taking the focus
        var at = new Point(-4000, 0);
        foreach (var screen in Screen.AllScreens)
            if (!screen.Primary)
                at = new Point(screen.WorkingArea.X + 40, screen.WorkingArea.Y + 40);
        form.StartPosition = FormStartPosition.Manual;
        form.Location = at;
    }

    // Tests only: draws the window to a PNG after a few seconds, then closes it.
    public static void Capture(Form form, string file, int seconds)
    {
        PlaceForTest(form);
        form.Show();
        var until = DateTime.Now.AddSeconds(seconds);
        while (DateTime.Now < until)
        {
            Application.DoEvents();
            System.Threading.Thread.Sleep(30);
        }
        using (var image = new Bitmap(form.Width, form.Height))
        {
            form.DrawToBitmap(image, new Rectangle(0, 0, form.Width, form.Height));
            image.Save(file, System.Drawing.Imaging.ImageFormat.Png);
        }
        form.Close();
    }

    public static void OpenUrl(string url)
    {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch (Exception) { }
    }
}

// ---------- base window ----------

abstract class NyxDialog : Form
{
    protected readonly string Root;
    protected readonly Panel Page;
    readonly List<Control> lockable = new List<Control>();

    protected NyxDialog(string root, string caption, string title, string subtitle)
    {
        Root = root;
        SuspendLayout();
        Theme.ApplyWindow(this, caption);
        var sidebar = Theme.Sidebar();
        var name = Theme.Label(Telas.AssistantName(), 20, 215, 180, 34, Theme.Text);
        name.Font = new Font("Segoe UI", 15f, FontStyle.Bold);
        name.TextAlign = ContentAlignment.MiddleCenter;
        sidebar.Controls.Add(name);
        Controls.Add(sidebar);
        Page = new Panel { Bounds = new Rectangle(248, 20, 590, 480) };
        Page.Controls.Add(Theme.Title(title, 0, 0, 590));
        Page.Controls.Add(Theme.Label(subtitle, 0, 44, 580, 44, Theme.Muted));
        Controls.Add(Page);
        var close = Theme.PrimaryButton("Fechar", 736, 508, 100);
        close.Click += delegate { Close(); };
        Controls.Add(close);
        FormClosed += delegate { Api.KillAll(); };
    }

    protected override bool ShowWithoutActivation { get { return Telas.Testing; } }

    protected override CreateParams CreateParams
    {
        get
        {
            var p = base.CreateParams;
            if (Telas.Testing) p.ExStyle |= 0x08000000;       // WS_EX_NOACTIVATE
            return p;
        }
    }

    protected void Finish()
    {
        AutoScaleDimensions = new SizeF(96f, 96f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(false);
    }

    // Buttons that must not be clicked while something runs.
    protected T Lockable<T>(T control) where T : Control
    {
        lockable.Add(control);
        return control;
    }

    protected void SetBusy(bool busy)
    {
        foreach (var control in lockable) control.Enabled = !busy;
    }

    protected static void Say(Label label, string text, Color color)
    {
        label.Text = text;
        label.ForeColor = color;
    }

    protected void Alert(string text, bool error)
    {
        MessageBox.Show(this, text, Text, MessageBoxButtons.OK,
                        error ? MessageBoxIcon.Warning : MessageBoxIcon.Information);
    }
}

// ---------- messages and e-mail ----------

class MessagesForm : NyxDialog
{
    class Row
    {
        public string Key, Name;
        public Label Dot, State;
        public Button Connect, Disconnect;
    }

    static readonly string[][] Services =
    {
        new[] { "whatsapp", "WhatsApp" }, new[] { "teams", "Teams" },
        new[] { "facebook", "Facebook Messenger" }, new[] { "gmail", "Gmail" },
    };

    static readonly Dictionary<string, string> How = new Dictionary<string, string>
    {
        { "whatsapp", "Vai abrir uma janela com um QR code. No celular: WhatsApp > "
            + "Configurações (ou ⋮) > Dispositivos conectados > Conectar dispositivo, e aponte "
            + "a câmera para o QR code." },
        { "teams", "Vai abrir a página de login da Microsoft. Entre com sua conta e confirme o "
            + "código, se pedir." },
        { "facebook", "Vai abrir o login do Facebook. Entre com sua conta. Se pedir o PIN das "
            + "conversas protegidas, digite também." },
    };

    readonly List<Row> rows = new List<Row>();
    ComboBox service;
    TextBox contact;
    Label result;

    public MessagesForm(string root)
        : base(root, "Mensagens e e-mail do Nyx", "Mensagens e e-mail",
               "O login é feito por você, na janela do navegador. Senhas, QR code e códigos "
               + "nunca passam pelo Claude.")
    {
        int y = 96;
        foreach (var info in Services)
        {
            var row = new Row { Key = info[0], Name = info[1] };
            row.Dot = Theme.Label("●", 0, y + 5, 22, 24, Theme.Muted);
            row.Dot.Visible = false;                  // the logo takes its place; State says it
            var logo = new PictureBox { Bounds = new Rectangle(0, y + 3, 28, 28),
                                        SizeMode = PictureBoxSizeMode.Zoom,
                                        Image = info[0] == "teams"
                                            ? Icons.Glyph('\uE8BD', 28, Color.FromArgb(80, 89, 201), Color.White)
                                            : Icons.Brand(info[0] == "facebook" ? "messenger" : info[0], 28) };
            Page.Controls.Add(logo);
            var name = Theme.Label(row.Name, 36, y + 6, 140, 24, Theme.Text);
            row.State = Theme.Label("verificando...", 178, y + 6, 170, 24, Theme.Muted);
            row.Connect = Lockable(Theme.Button("Conectar", 355, y, 100));
            row.Disconnect = Lockable(Theme.Button("Desconectar", 462, y, 110));
            var captured = row;
            row.Connect.Click += delegate { Connect(captured); };
            row.Disconnect.Click += delegate { Disconnect(captured); };
            Page.Controls.AddRange(new Control[] { row.Dot, name, row.State, row.Connect,
                                                   row.Disconnect });
            rows.Add(row);
            y += 48;
        }
        Page.Controls.Add(new Label { Bounds = new Rectangle(0, 298, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        Page.Controls.Add(Theme.Label("Testar o envio", 0, 310, 300, 24, Theme.Accent));
        var names = new List<string>();
        foreach (var info in Services) names.Add(info[1]);
        service = Theme.Combo(0, 340, 190, names.ToArray());
        Page.Controls.Add(Theme.Label("Contato, grupo ou e-mail:", 205, 344, 160, 22, Theme.Muted));
        contact = Theme.Input(368, 341, 204);
        Page.Controls.Add(service);
        Page.Controls.Add(contact);
        var send = Lockable(Theme.PrimaryButton("Enviar mensagem de teste", 0, 384, 230));
        send.Click += delegate { SendTest(); };
        var refresh = Lockable(Theme.Button("Atualizar", 240, 384, 110));
        refresh.Click += delegate { RefreshAll(); };
        result = Theme.Label("No Gmail, deixe o contato vazio para mandar para você mesmo.",
                             0, 428, 575, 44, Theme.Muted);
        Page.Controls.AddRange(new Control[] { send, refresh, result });
        Finish();
        Shown += delegate { RefreshAll(); };
    }

    static void ShowState(Row row, string state)
    {
        switch (state)
        {
            case "logado": row.State.Text = "✓ conectado"; row.State.ForeColor = Theme.Success;
                           row.Dot.ForeColor = Theme.Success; break;
            case "precisa_pin": row.State.Text = "pede o PIN"; row.State.ForeColor = Theme.Accent;
                                row.Dot.ForeColor = Theme.Accent; break;
            case "recusado": row.State.Text = "senha recusada"; row.State.ForeColor = Theme.Error;
                             row.Dot.ForeColor = Theme.Error; break;
            case "deslogado": row.State.Text = "não conectado"; row.State.ForeColor = Theme.Muted;
                              row.Dot.ForeColor = Theme.Muted; break;
            default: row.State.Text = state; row.State.ForeColor = Theme.Muted;
                     row.Dot.ForeColor = Theme.Muted; break;
        }
    }

    async void RefreshAll()
    {
        var jobs = new List<Task>();
        foreach (var row in rows) jobs.Add(RefreshOne(row));
        await Task.WhenAll(jobs.ToArray());
    }

    async Task RefreshOne(Row row)
    {
        Say(row.State, "verificando...", Theme.Muted);
        var answer = await Api.Call(Root, new[] { "status", row.Key }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer)) Say(row.State, "não verificado", Theme.Muted);
        else ShowState(row, Api.Text(answer, "estado"));
    }

    async void Connect(Row row)
    {
        if (row.Key == "gmail")
        {
            using (var form = new GmailForm(Root)) form.ShowDialog(this);
            await RefreshOne(row);
            return;
        }
        if (MessageBox.Show(this, How[row.Key], Text, MessageBoxButtons.OKCancel,
                            MessageBoxIcon.Information) != DialogResult.OK) return;
        SetBusy(true);
        Say(row.State, "aguardando você...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "conectar", row.Key }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer))
        {
            Say(row.State, "não verificado", Theme.Muted);
            Alert(Api.Text(answer, "erro"), true);
            return;
        }
        ShowState(row, Api.Text(answer, "estado"));
        if (Api.Text(answer, "estado") == "logado") Alert(row.Name + " conectado.", false);
        else Alert("Não terminou a tempo. Clique em Conectar de novo.", true);
    }

    async void Disconnect(Row row)
    {
        if (MessageBox.Show(this, "Desconectar o " + row.Name + " deste computador?\n"
                            + "O assistente não vai mais ler nem enviar mensagens nele.", Text,
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "desconectar", row.Key }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Alert(Api.Text(answer, "erro"), true); return; }
        ShowState(row, "deslogado");
        Alert(Api.Text(answer, "aviso"), false);
    }

    async void SendTest()
    {
        var info = Services[service.SelectedIndex];
        var target = contact.Text.Trim();
        if (target.Length == 0 && info[0] != "gmail")
        {
            Say(result, "Digite o nome do contato ou grupo.", Theme.Accent);
            return;
        }
        var where = target.Length > 0 ? target : "você mesmo";
        if (MessageBox.Show(this, "Enviar uma mensagem de teste para \"" + where + "\" no "
                            + info[1] + "?", Text, MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question) != DialogResult.Yes) return;
        SetBusy(true);
        Say(result, "Enviando e conferindo se saiu... (pode levar até 30 segundos)", Theme.Accent);
        var args = target.Length > 0 ? new[] { "testar", info[0], target }
                                     : new[] { "testar", info[0] };
        var answer = await Api.Call(Root, args, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer))
            Say(result, "✗ Não enviou: " + Api.Text(answer, "erro"), Theme.Error);
        else if (Api.Flag(answer, "confirmado"))
            Say(result, "✓ Enviada e confirmada em \"" + Api.Text(answer, "enviado_para") + "\".",
                 Theme.Success);
        else
            Say(result, "✗ NÃO consegui confirmar o envio para \""
                 + Api.Text(answer, "enviado_para") + "\". Confira no aplicativo.", Theme.Error);
    }
}

class GmailForm : NyxDialog
{
    readonly TextBox address, password;
    readonly Label status;
    readonly Button save;

    public GmailForm(string root)
        : base(root, "Conectar o Gmail", "Conectar o Gmail",
               "O Nyx usa uma senha de app, não a senha normal da conta.")
    {
        Page.Controls.Add(Theme.Label(
            "1. Sua conta Google precisa da verificação em duas etapas ligada.\r\n"
            + "2. Abra a página de senhas de app, crie uma com o nome Nyx e copie as 16 letras.\r\n"
            + "3. Cole abaixo. A senha fica criptografada só neste computador; o Nyx nunca a "
            + "envia para o Claude.", 0, 96, 575, 100, Theme.Text));
        var open = Theme.Button("Abrir a página de senhas de app", 0, 206, 280);
        open.Click += delegate { Telas.OpenUrl("https://myaccount.google.com/apppasswords"); };
        Page.Controls.Add(open);
        Page.Controls.Add(Theme.Label("E-mail do Gmail:", 0, 268, 150, 24, Theme.Text));
        address = Theme.Input(160, 265, 400);
        Page.Controls.Add(Theme.Label("Senha de app:", 0, 308, 150, 24, Theme.Text));
        password = Theme.Input(160, 305, 400, true);
        save = Theme.PrimaryButton("Testar e salvar", 0, 356, 200);
        save.Click += delegate { Save(); };
        status = Theme.Label("", 0, 404, 575, 60, Theme.Muted);
        Page.Controls.AddRange(new Control[] { address, password, save, status });
        Finish();
    }

    async void Save()
    {
        var email = address.Text.Trim();
        var secret = password.Text;
        password.Clear();                     // off the screen right away
        if (email.Length == 0 || secret.Trim().Length == 0)
        {
            Say(status, "Preencha o e-mail e a senha de app.", Theme.Accent);
            return;
        }
        save.Enabled = false;
        Say(status, "Testando o login...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "gmail-salvar" },
            new Dictionary<string, object> { { "endereco", email }, { "senha", secret } });
        if (IsDisposed) return;
        save.Enabled = true;
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        Alert("Gmail conectado.", false);
        Close();
    }
}

// ---------- spoken password ----------

class PasswordForm : NyxDialog
{
    TextBox current, fresh, again;
    Label currentLabel, status;
    Button save, test;

    public PasswordForm(string root)
        : base(root, "Senha falada do Nyx", "Senha falada",
               "O Nyx pede esta senha, falada, antes de ações sensíveis. Escolha duas ou três "
               + "palavras comuns, sem números (mínimo de 8 letras). Só o resumo criptográfico "
               + "fica neste PC.")
    {
        currentLabel = Theme.Label("Senha atual:", 0, 112, 150, 24, Theme.Text);
        current = Theme.Input(160, 109, 300, true);
        Page.Controls.Add(Theme.Label("Nova senha:", 0, 152, 150, 24, Theme.Text));
        fresh = Theme.Input(160, 149, 300, true);
        Page.Controls.Add(Theme.Label("Repita:", 0, 192, 150, 24, Theme.Text));
        again = Theme.Input(160, 189, 300, true);
        save = Lockable(Theme.PrimaryButton("Salvar senha", 0, 240, 170));
        save.Click += delegate { Save(); };
        test = Lockable(Theme.Button("Testar pela voz", 180, 240, 170));
        test.Click += delegate { TestByVoice(); };
        status = Theme.Label("", 0, 292, 575, 120, Theme.Muted);
        Page.Controls.AddRange(new Control[] { currentLabel, current, fresh, again, save, test,
                                               status });
        currentLabel.Visible = current.Visible = false;
        Finish();
        Shown += async delegate
        {
            var answer = await Api.Call(Root, new[] { "senha-estado" }, null);
            if (IsDisposed || Api.Failed(answer)) return;
            bool exists = Api.Flag(answer, "configurada");
            currentLabel.Visible = current.Visible = exists;
            test.Enabled = exists;
            Say(status, exists ? "Já existe uma senha. Para trocar, digite a atual e a nova."
                                : "Ainda sem senha.", Theme.Muted);
        };
    }

    async void Save()
    {
        var input = new Dictionary<string, object> {
            { "atual", current.Text }, { "nova", fresh.Text }, { "repita", again.Text } };
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "senha-definir" }, input);
        if (IsDisposed) return;
        SetBusy(false);
        current.Clear(); fresh.Clear(); again.Clear();
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        currentLabel.Visible = current.Visible = true;
        Say(status, "✓ Senha cadastrada. O assistente vai pedi-la na próxima chamada. "
                     + "Clique em \"Testar pela voz\" para conferir se ele entende você.",
             Theme.Success);
    }

    async void TestByVoice()
    {
        SetBusy(true);
        var normalFont = status.Font;
        Say(status, "⏳ Carregando o reconhecimento de voz... AINDA NÃO FALE. Espere o aviso "
                     + "verde \"FALE AGORA\" (e um bipe).", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "senha-testar" }, null, delegate(string ev)
        {
            if (ev != "gravando" || IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                status.Font = new Font(normalFont.FontFamily, 13f, FontStyle.Bold);
                Say(status, "🎤 FALE AGORA!\r\nDiga a senha em voz alta. Você tem 8 segundos.",
                    Theme.Success);
            }));
        });
        if (IsDisposed) return;
        status.Font = normalFont;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        var heard = Api.Text(answer, "ouvido");
        if (heard.Length == 0) Say(status, "Não ouvi nada. Tente de novo.", Theme.Accent);
        else if (Api.Flag(answer, "confere"))
            Say(status, "✓ Entendi: \"" + heard + "\" — a senha confere.", Theme.Success);
        else Say(status, "Entendi: \"" + heard + "\" — não confere. Tente de novo ou troque a senha.",
                  Theme.Accent);
    }
}

// ---------- extra connectors ----------

class ConnectorsForm : NyxDialog
{
    ListBox list;
    TextBox name, value;
    ComboBox kind;
    CheckBox confirm;
    Label status;
    string file = "";
    readonly List<string> names = new List<string>();

    public ConnectorsForm(string root)
        : base(root, "Conectores do Nyx", "Conectores extras",
               "Ligue qualquer servidor MCP ao assistente. As mudanças valem na próxima vez "
               + "que você chamar o Nyx.")
    {
        list = new ListBox { Bounds = new Rectangle(0, 96, 575, 110), BackColor = Theme.Panel,
                             ForeColor = Theme.Text, BorderStyle = BorderStyle.FixedSingle };
        var remove = Lockable(Theme.Button("Remover o selecionado", 0, 212, 210));
        remove.Click += delegate { Remove(); };
        var open = Lockable(Theme.Button("Abrir o arquivo (avançado)", 220, 212, 230));
        open.Click += delegate { OpenFile(); };
        Page.Controls.Add(new Label { Bounds = new Rectangle(0, 262, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        Page.Controls.Add(Theme.Label("Adicionar um conector", 0, 272, 300, 24, Theme.Accent));
        Page.Controls.Add(Theme.Label("Nome:", 0, 306, 60, 24, Theme.Text));
        name = Theme.Input(60, 303, 160);
        kind = Theme.Combo(235, 302, 337, "Programa (comando)", "Endereço (URL)");
        Page.Controls.Add(Theme.Label("Comando ou URL:", 0, 342, 130, 24, Theme.Text));
        value = Theme.Input(130, 339, 442);
        confirm = Theme.Check("Pedir confirmação por voz antes de usar", 0, 376, 400);
        confirm.Checked = true;
        var add = Lockable(Theme.PrimaryButton("Adicionar", 0, 410, 140));
        add.Click += delegate { Add(); };
        status = Theme.Label("", 150, 410, 425, 60, Theme.Muted);
        Page.Controls.AddRange(new Control[] { list, remove, open, name, kind, value, confirm, add,
                                               status });
        Finish();
        Shown += delegate { Reload(Api.Call(Root, new[] { "conectores-listar" }, null)); };
    }

    async void Reload(Task<Dictionary<string, object>> job)
    {
        SetBusy(true);
        var answer = await job;
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        file = Api.Text(answer, "arquivo");
        list.Items.Clear();
        names.Clear();
        var items = answer.ContainsKey("itens") ? answer["itens"] as IEnumerable : null;
        if (items != null)
            foreach (Dictionary<string, object> item in items)
            {
                names.Add(Api.Text(item, "nome"));
                list.Items.Add(Api.Text(item, "nome") + "  —  " + Api.Text(item, "alvo")
                               + (Api.Flag(item, "confirmar") ? "  (pede confirmação)" : ""));
            }
        if (list.Items.Count == 0) list.Items.Add("(nenhum conector extra)");
        var problems = answer.ContainsKey("problemas") ? answer["problemas"] as IEnumerable : null;
        var text = new StringBuilder();
        if (problems != null) foreach (var problem in problems) text.AppendLine("• " + problem);
        if (text.Length > 0) Say(status, text.ToString(), Theme.Accent);
    }

    void Add()
    {
        var input = new Dictionary<string, object> {
            { "nome", name.Text.Trim() }, { "tipo", kind.SelectedIndex == 1 ? "endereco" : "programa" },
            { "valor", value.Text.Trim() }, { "confirmar", confirm.Checked } };
        var job = Api.Call(Root, new[] { "conectores-adicionar" }, input);
        AddThen(job);
    }

    async void AddThen(Task<Dictionary<string, object>> job)
    {
        SetBusy(true);
        var answer = await job;
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        name.Clear(); value.Clear();
        Say(status, "✓ Adicionado.", Theme.Success);
        Reload(Task.FromResult(answer));
    }

    void Remove()
    {
        int index = list.SelectedIndex;
        if (index < 0 || index >= names.Count) return;
        if (MessageBox.Show(this, "Remover o conector \"" + names[index] + "\"?", Text,
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        Reload(Api.Call(Root, new[] { "conectores-remover", names[index] }, null));
    }

    void OpenFile()
    {
        if (file.Length == 0) file = Path.Combine(Telas.DataDir, "connectors.json");
        try
        {
            if (!File.Exists(file))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                File.WriteAllText(file, "{\r\n  \"mcpServers\": {}\r\n}\r\n");
            }
            Process.Start(new ProcessStartInfo("notepad.exe", Api.Quote(file))
                          { UseShellExecute = false });
        }
        catch (Exception error) { Alert(error.Message, true); }
    }
}

// ---------- name and form of address ----------

class NameForm : NyxDialog
{
    TextBox name, address;
    Label status;
    Button save;

    public NameForm(string root)
        : base(root, "Tratamento", "Tratamento",
               "Como o assistente te chama. O nome dele é sempre Nyx. "
               + "Depois de salvar, reinicie o Nyx.")
    {
        Page.Controls.Add(Theme.Label("Nome do assistente:", 0, 112, 190, 24, Theme.Text));
        name = Theme.Input(200, 109, 300);
        name.Text = "Nyx";
        name.ReadOnly = true;                              // fixed: nobody renames the assistant
        name.TabStop = false;
        Page.Controls.Add(Theme.Label("Como te chamar:", 0, 152, 190, 24, Theme.Text));
        address = Theme.Input(200, 149, 300);
        Page.Controls.Add(Theme.Label("(deixe vazio para nenhum tratamento)", 200, 178, 370, 20,
                                      Theme.Muted));
        save = Theme.PrimaryButton("Salvar", 0, 230, 140);
        save.Click += delegate { Save(); };
        status = Theme.Label("", 0, 275, 575, 70, Theme.Muted);
        Page.Controls.AddRange(new Control[] { name, address, save, status });
        Finish();
        Shown += async delegate
        {
            var answer = await Api.Call(Root, new[] { "config-ler" }, null);
            if (IsDisposed || Api.Failed(answer)) return;
            address.Text = Api.Text(answer, "tratamento");
        };
    }

    async void Save()
    {
        var input = new Dictionary<string, object> {
            { "tratamento", address.Text.Trim().Length == 0 ? "-" : address.Text.Trim() } };
        save.Enabled = false;
        Say(status, "Salvando e gerando a saudação... Se as vozes locais ainda não estiverem neste PC, "
                     + "elas são baixadas agora (cerca de 350 MB): pode levar alguns minutos.",
            Theme.Accent);
        var answer = await Api.Call(Root, new[] { "config-gravar" }, input);
        if (IsDisposed) return;
        save.Enabled = true;
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        var warning = Api.Text(answer, "aviso");
        Say(status, "✓ Salvo. Chame com \"Olá Nyx\". Reinicie o Nyx para valer."
                     + (warning.Length > 0 ? "\r\n" + warning : ""), Theme.Success);
    }
}

// ---------- AI engine: Claude or NVIDIA ----------

class EngineForm : NyxDialog
{
    public const string DefaultModel = "nvidia/nemotron-3.5-super-vl-120b-a12b";

    readonly ComboBox engine;
    readonly TextBox model, key;
    readonly Label status, stored;
    readonly Button save, test, forget;

    public EngineForm(string root)
        : base(root, Lang.T("Modelo de IA", "AI model"), Lang.T("Modelo de IA", "AI model"),
               Lang.T("Quem responde aos seus pedidos. Vale a partir da próxima conversa.",
                      "Who answers your requests. It applies from the next conversation."))
    {
        engine = Theme.Combo(0, 100, 420, Lang.T("Claude (padrão)", "Claude (default)"),
                             "NVIDIA Nemotron 3.5 Super");
        Page.Controls.Add(Theme.Label(Lang.T("Sua chave da NVIDIA:", "Your NVIDIA key:"), 0, 146, 170, 24, Theme.Text));
        key = Theme.Input(175, 143, 400, true);
        stored = Theme.Label("", 175, 172, 400, 20, Theme.Muted);
        Page.Controls.Add(Theme.Label(Lang.T("ID do modelo:", "Model ID:"), 0, 200, 170, 24, Theme.Text));
        model = Theme.Input(175, 197, 400);
        model.Text = DefaultModel;
        var site = Theme.Button(Lang.T("Criar uma chave no site da NVIDIA", "Create a key on the NVIDIA site"), 0, 236, 300);
        site.Click += delegate { Telas.OpenUrl("https://build.nvidia.com/settings/api-keys"); };
        forget = Lockable(Theme.Button(Lang.T("Apagar a chave", "Delete the key"), 310, 236, 170));
        forget.Click += delegate { Save("claude", true); };
        save = Lockable(Theme.PrimaryButton(Lang.T("Salvar", "Save"), 0, 282, 140));
        save.Click += delegate { Save(engine.SelectedIndex == 1 ? "nvidia" : "claude", false); };
        test = Lockable(Theme.Button(Lang.T("Testar a NVIDIA", "Test NVIDIA"), 150, 282, 170));
        test.Click += delegate { Test(); };
        status = Theme.Label("", 0, 326, 575, 48, Theme.Muted);
        Page.Controls.AddRange(new Control[] { engine, key, stored, model, site, forget, save, test, status });
        Finish();
        Shown += async delegate
        {
            SetBusy(true);
            var answer = await Api.Call(Root, new[] { "engine-status" }, null);
            if (IsDisposed) return;
            SetBusy(false);
            if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
            Fill(answer);
        };
    }

    void Fill(Dictionary<string, object> answer)
    {
        engine.SelectedIndex = Api.Text(answer, "engine") == "nvidia" ? 1 : 0;
        model.Text = Api.Text(answer, "model");
        bool has = Api.Flag(answer, "has_key");
        Say(stored, has ? Lang.T("✓ Chave guardada. Deixe vazio para manter.", "✓ Key stored. Leave empty to keep it.")
                        : Lang.T("Ainda sem chave.", "No key yet."), has ? Theme.Success : Theme.Muted);
    }

    async void Save(string choice, bool forgetKey)
    {
        var input = new Dictionary<string, object> {
            { "engine", choice }, { "model", model.Text.Trim() },
            { "key", forgetKey ? "" : key.Text.Trim() }, { "forget_key", forgetKey } };
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "engine-save" }, input);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        key.Clear();
        Fill(answer);
        Say(status, Lang.T("✓ Salvo. Vale a partir da próxima conversa.", "✓ Saved. It applies from the next conversation."),
            Theme.Success);
    }

    async void Test()
    {
        var input = new Dictionary<string, object> {
            { "key", key.Text.Trim() }, { "model", model.Text.Trim() }, { "language", Lang.Current } };
        SetBusy(true);
        Say(status, Lang.T("Perguntando à NVIDIA...", "Asking NVIDIA..."), Theme.Accent);
        var answer = await Api.Call(Root, new[] { "engine-test" }, input);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        bool worked = Api.Flag(answer, "worked");
        Say(status, (worked ? "✓ " : "✗ ") + Api.Text(answer, "message"), worked ? Theme.Success : Theme.Error);
    }
}

// ---------- permissions ----------

class PermissionsForm : NyxDialog
{
    static readonly string[] ChoiceIds = { "liberar", "confirmar", "bloquear" };
    static readonly string[] ChoiceNames = { "Liberado", "Pede confirmação", "Bloqueado" };

    readonly List<string> ids = new List<string>();
    readonly List<ComboBox> combos = new List<ComboBox>();
    Label ownCount;
    Label status;
    Button save;

    public PermissionsForm(string root)
        : base(root, "Permissões do Nyx", "Permissões",
               "O que o Nyx faz sozinho, o que ele pede confirmação por voz e o que nunca faz. "
               + "Vale na próxima vez que você chamar o Nyx.")
    {
        Page.Controls.Add(Theme.Label("Conferindo...", 0, 100, 575, 24, Theme.Muted));
        save = Theme.PrimaryButton("Salvar", 0, 440, 140);
        save.Enabled = false;
        save.Click += delegate { Save(); };
        status = Theme.Label("", 150, 444, 425, 30, Theme.Muted);
        Page.Controls.AddRange(new Control[] { save, status });
        Finish();
        Shown += async delegate
        {
            var answer = await Api.Call(Root, new[] { "permissoes-ler" }, null);
            if (IsDisposed) return;
            if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
            Build(answer);
        };
    }

    void Build(Dictionary<string, object> answer)
    {
        Page.SuspendLayout();
        for (int i = Page.Controls.Count - 1; i >= 0; i--)
        {
            var label = Page.Controls[i] as Label;
            if (label != null && label.Text == "Conferindo...") Page.Controls.RemoveAt(i);
        }
        int y = 92;
        var items = answer["itens"] as IEnumerable;
        foreach (Dictionary<string, object> item in items)
        {
            var title = Theme.Label(Api.Text(item, "titulo"), 0, y, 370, 20, Theme.Text);
            title.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            var description = Theme.Label(Api.Text(item, "descricao"), 0, y + 18, 370, 18, Theme.Muted);
            description.Font = new Font("Segoe UI", 8f);
            var combo = Theme.Combo(385, y + 4, 190);
            var allowed = new List<string>();
            foreach (var option in (IEnumerable)item["opcoes"]) allowed.Add(option.ToString());
            foreach (var id in ChoiceIds)
                if (allowed.Contains(id)) combo.Items.Add(ChoiceNames[Array.IndexOf(ChoiceIds, id)]);
            var current = Array.IndexOf(ChoiceIds, Api.Text(item, "valor"));
            combo.SelectedItem = ChoiceNames[current < 0 ? 1 : current];
            ids.Add(Api.Text(item, "id"));
            combos.Add(combo);
            Page.Controls.AddRange(new Control[] { title, description, combo });
            y += 40;
        }
        foreach (Dictionary<string, object> fixedItem in (IEnumerable)answer["fixos"])
        {
            var line = Theme.Label(Api.Text(fixedItem, "titulo") + ": " + Api.Text(fixedItem, "valor")
                                   + ". " + Api.Text(fixedItem, "descricao"), 0, y, 575, 18,
                                   Theme.Muted);
            line.Font = new Font("Segoe UI", 8f);
            Page.Controls.Add(line);
            y += 18;
        }
        var ownTitle = Theme.Label("Minhas regras", 0, y + 6, 160, 20, Theme.Accent);
        ownCount = Theme.Label(OwnSummary(answer), 165, y + 6, 250, 20, Theme.Muted);
        var own = Theme.Button("Abrir a tabela", 430, y, 145);
        own.Height = 26;
        own.Click += delegate { OpenOwnRules(); };
        Page.Controls.AddRange(new Control[] { ownTitle, ownCount, own });
        save.Enabled = true;
        Page.ResumeLayout();
    }

    static string OwnSummary(Dictionary<string, object> answer)
    {
        int count = 0;
        var list = answer.ContainsKey("proprias") ? answer["proprias"] as IEnumerable : null;
        if (list != null) foreach (var item in list) count++;
        return count == 0 ? "nenhuma ainda" : count + (count == 1 ? " regra" : " regras");
    }

    async void OpenOwnRules()
    {
        using (var form = new RulesForm(Root)) form.ShowDialog(this);
        var answer = await Api.Call(Root, new[] { "permissoes-ler" }, null);
        if (IsDisposed || Api.Failed(answer)) return;
        ownCount.Text = OwnSummary(answer);
    }

    async void Save()
    {
        var rules = new Dictionary<string, object>();
        for (int i = 0; i < ids.Count; i++)
        {
            var index = Array.IndexOf(ChoiceNames, combos[i].SelectedItem as string);
            rules[ids[i]] = ChoiceIds[index < 0 ? 1 : index];
        }
        var input = new Dictionary<string, object> { { "regras", rules } };
        save.Enabled = false;
        var answer = await Api.Call(Root, new[] { "permissoes-gravar" }, input);
        if (IsDisposed) return;
        save.Enabled = true;
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        Say(status, "✓ Salvo. Chame o Nyx de novo para valer.", Theme.Success);
    }
}

// ---------- own rules table ----------

class RulesForm : NyxDialog
{
    DataGridView grid;
    Label status;
    Button save;
    DataGridViewComboBoxColumn doColumn;

    public RulesForm(string root)
        : base(root, "Minhas regras do Nyx", "Minhas regras",
               "Cada linha: o que você pede e o que o Nyx faz. Escolha o comportamento na lista; "
               + "não dá para escrever outro. Valem na próxima vez que você chamar o Nyx.")
    {
        grid = new DataGridView
        {
            Bounds = new Rectangle(0, 96, 575, 226),
            BackgroundColor = Theme.Panel, GridColor = Color.FromArgb(48, 60, 88),
            BorderStyle = BorderStyle.FixedSingle, EnableHeadersVisualStyles = false,
            AllowUserToAddRows = false, AllowUserToDeleteRows = false,
            AllowUserToResizeRows = false, RowHeadersVisible = false,
            SelectionMode = DataGridViewSelectionMode.FullRowSelect, MultiSelect = false,
            ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.DisableResizing,
            ColumnHeadersHeight = 30, RowTemplate = { Height = 30 }
        };
        grid.DefaultCellStyle.BackColor = Theme.Panel;
        grid.DefaultCellStyle.ForeColor = Theme.Text;
        grid.DefaultCellStyle.SelectionBackColor = Color.FromArgb(48, 60, 88);
        grid.DefaultCellStyle.SelectionForeColor = Theme.Text;
        grid.ColumnHeadersDefaultCellStyle.BackColor = Theme.Background;
        grid.ColumnHeadersDefaultCellStyle.ForeColor = Theme.Accent;
        grid.ColumnHeadersDefaultCellStyle.SelectionBackColor = Theme.Background;
        var action = new DataGridViewTextBoxColumn
        {
            HeaderText = "Quando eu pedir...", Width = 320, MaxInputLength = 120,
            SortMode = DataGridViewColumnSortMode.NotSortable
        };
        doColumn = new DataGridViewComboBoxColumn
        {
            HeaderText = "O Nyx deve...", Width = 250, FlatStyle = FlatStyle.Flat,
            DisplayMember = "Nome", ValueMember = "Id",
            SortMode = DataGridViewColumnSortMode.NotSortable
        };
        grid.Columns.Add(action);
        grid.Columns.Add(doColumn);
        grid.DataError += delegate(object sender, DataGridViewDataErrorEventArgs e) { e.ThrowException = false; };
        var add = Lockable(Theme.Button("Adicionar regra", 0, 394, 150));
        add.Click += delegate
        {
            int index = grid.Rows.Add("", doColumn.Items.Count > 1 ? "confirmar" : null);
            grid.CurrentCell = grid.Rows[index].Cells[0];
            grid.BeginEdit(true);
        };
        var remove = Lockable(Theme.Button("Remover a selecionada", 160, 394, 200));
        remove.Click += delegate
        {
            if (grid.CurrentRow != null) grid.Rows.RemoveAt(grid.CurrentRow.Index);
        };
        save = Lockable(Theme.PrimaryButton("Salvar", 435, 394, 140));
        save.Click += delegate { Save(); };
        var limits = Theme.Label("As regras só mudam como o Nyx age no que ele já sabe fazer: terminal, "
            + "navegador, arquivos, mensagens, e-mail, celular e Steam. Elas não criam habilidade nova. "
            + "Se você pedir algo fora disso, ele avisa e deixa um pedido detalhado para o Claude Code "
            + "incluir no programa.", 0, 328, 575, 60, Theme.Accent);
        limits.Font = new Font("Segoe UI", 8.5f);
        status = Theme.Label("Exemplo: \"abrir o Steam\" -> Fazer direto.", 0, 440, 330, 40, Theme.Muted);
        var requests = Theme.Button("Ver pedidos para o Claude", 345, 436, 230);
        requests.Click += delegate { OpenRequests(); };
        Page.Controls.AddRange(new Control[] { grid, limits, add, remove, save, status, requests });
        Finish();
        Shown += async delegate
        {
            var answer = await Api.Call(Root, new[] { "permissoes-ler" }, null);
            if (IsDisposed || Api.Failed(answer)) return;
            var choices = new List<object>();
            foreach (Dictionary<string, object> choice in (IEnumerable)answer["fazeres"])
                choices.Add(new { Id = Api.Text(choice, "id"), Nome = Api.Text(choice, "nome") });
            doColumn.DataSource = choices;
            foreach (Dictionary<string, object> item in (IEnumerable)answer["proprias"])
                grid.Rows.Add(Api.Text(item, "acao"), Api.Text(item, "fazer"));
        };
    }

    // Requests the assistant wrote for features it lacks: the user hands them to Claude Code.
    void OpenRequests()
    {
        var file = Path.Combine(Telas.DataDir, "requests_for_claude.md");
        try
        {
            if (!File.Exists(file))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                File.WriteAllText(file, "# Pedidos para o Claude incluir no programa do Nyx" + Environment.NewLine
                    + Environment.NewLine + "Ainda não há pedidos. Quando o Nyx não conseguir fazer algo, "
                    + "ele escreve aqui o que falta, com detalhes. Copie e cole no Claude Code."
                    + Environment.NewLine);
            }
            Process.Start(new ProcessStartInfo("notepad.exe", Api.Quote(file)) { UseShellExecute = false });
        }
        catch (Exception error) { Alert(error.Message, true); }
    }

    async void Save()
    {
        grid.EndEdit();
        var list = new List<object>();
        foreach (DataGridViewRow row in grid.Rows)
        {
            var action = Convert.ToString(row.Cells[0].Value).Trim();
            var what = Convert.ToString(row.Cells[1].Value);
            if (action.Length == 0) continue;
            if (what.Length == 0)
            {
                Say(status, "✗ Escolha o que o Nyx deve fazer em: " + action, Theme.Error);
                return;
            }
            list.Add(new Dictionary<string, object> { { "acao", action }, { "fazer", what } });
        }
        save.Enabled = false;
        var answer = await Api.Call(Root, new[] { "permissoes-proprias" },
                                    new Dictionary<string, object> { { "proprias", list } });
        if (IsDisposed) return;
        save.Enabled = true;
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        Say(status, "✓ Salvo. Chame o Nyx de novo para valer.", Theme.Success);
    }
}

// ---------- Android phone (scrcpy) ----------

class PhoneForm : NyxDialog
{
    readonly TextBox connectAddress, pairAddress, code;
    readonly Label stateLine, detailLine, hintLine, checkedLine;
    readonly Button mirror;
    readonly Timer timer;
    string serial = "";
    bool busy;

    public PhoneForm(string root)
        : base(root, "Celular do Nyx", "Celular",
               "No celular: Opções do desenvolvedor > Depuração por Wi-Fi. PC e celular no mesmo "
               + "Wi-Fi.")
    {
        var card = new Panel { Bounds = new Rectangle(0, 82, 575, 142), BackColor = Theme.Panel };
        stateLine = Theme.Label("●  Conferindo...", 12, 8, 550, 28, Theme.Muted);
        stateLine.Font = new Font("Segoe UI", 13f, FontStyle.Bold);
        detailLine = Theme.Label("", 14, 38, 548, 22, Theme.Text);
        hintLine = Theme.Label("", 14, 60, 548, 40, Theme.Muted);
        var refresh = Lockable(Theme.Button("Atualizar", 14, 102, 120));
        refresh.Click += delegate { Ask("Conferindo...", new[] { "phone-status" }, null); };
        mirror = Theme.Button("Espelhar tela", 142, 102, 140);
        mirror.Visible = false;
        mirror.Click += delegate { Mirror(); };
        checkedLine = Theme.Label("", 292, 110, 270, 22, Theme.Muted);
        card.Controls.AddRange(new Control[] { stateLine, detailLine, hintLine, refresh, mirror,
                                               checkedLine });
        Page.Controls.Add(card);

        Page.Controls.Add(Theme.Label("Conectar (no dia a dia)", 0, 236, 575, 22, Theme.Accent));
        Page.Controls.Add(Theme.Label("IP:porta do topo da tela \"Depuração por Wi-Fi\". Ela muda "
            + "quando você religa.", 0, 258, 575, 22, Theme.Muted));
        connectAddress = Theme.Input(0, 286, 290);
        var connect = Lockable(Theme.PrimaryButton("Conectar", 300, 282, 170));
        connect.Click += delegate { Connect(); };

        Page.Controls.Add(new Label { Bounds = new Rectangle(0, 328, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        Page.Controls.Add(Theme.Label("Parear (só na primeira vez)", 0, 338, 575, 22, Theme.Accent));
        Page.Controls.Add(Theme.Label("Toque em \"Parear dispositivo com código\" e copie o que a "
            + "janelinha mostrar. A porta dela é outra.", 0, 360, 575, 40, Theme.Muted));
        Page.Controls.Add(Theme.Label("IP:porta", 0, 400, 200, 20, Theme.Text));
        Page.Controls.Add(Theme.Label("Código (6 números)", 210, 400, 150, 20, Theme.Text));
        pairAddress = Theme.Input(0, 422, 200);
        code = Theme.Input(210, 422, 140);
        var pair = Lockable(Theme.Button("Parear", 360, 418, 110));
        pair.Click += delegate { Pair(); };
        var qr = Lockable(Theme.Button("QR code", 476, 418, 99));
        qr.Click += delegate { PairByQr(); };
        Page.Controls.AddRange(new Control[] { connectAddress, connect, pairAddress, code, pair, qr });

        // Keeps the card true while the window is open (the phone sleeps, the Wi-Fi drops).
        timer = new Timer { Interval = 8000 };
        timer.Tick += delegate { Ask(null, new[] { "phone-status" }, null); };
        Shown += delegate { Ask("Conferindo...", new[] { "phone-status" }, null); timer.Start(); };
        FormClosed += delegate { timer.Dispose(); };
        Finish();
    }

    // One sentence and a color for each state of panel_api.py phone-*; shared with the panel.
    public static string Headline(Dictionary<string, object> answer, out Color color)
    {
        color = Theme.Error;
        if (Api.Failed(answer)) return "Erro";
        switch (Api.Text(answer, "state"))
        {
            case "connected": color = Theme.Success; return "Conectado";
            case "paired": color = Theme.Accent; return "Pareado, mas não conectado";
            case "disconnected": color = Theme.Muted; return "Desconectado";
            case "missing": color = Theme.Muted; return "Falta o scrcpy";
            default: return "Erro";
        }
    }

    // `waiting` is null for the silent periodic check, which must not lock the buttons.
    async void Ask(string waiting, string[] args, object input)
    {
        if (busy) return;
        busy = true;
        if (waiting != null)
        {
            SetBusy(true);
            Say(stateLine, "●  " + waiting, Theme.Accent);
        }
        var answer = await Api.Call(Root, args, input);
        busy = false;
        if (IsDisposed) return;
        SetBusy(false);
        // A failed attempt (wrong port, wrong code) stays on screen until the next action.
        if (waiting == null && stateLine.Tag != null
            && Api.Text(answer, "state") != "connected") return;
        stateLine.Tag = Api.Text(answer, "state") == "error" && args[0] != "phone-status"
                        ? "keep" : null;
        Show(answer);
    }

    void Show(Dictionary<string, object> answer)
    {
        Color color;
        var headline = Headline(answer, out color);
        Say(stateLine, "●  " + headline, color);
        var connected = Api.Text(answer, "state") == "connected";
        var model = Api.Text(answer, "model");
        var address = Api.Text(answer, "address");
        if (connected) detailLine.Text = model + "  —  " + address;
        else if (Api.Text(answer, "state") == "paired" && address.Length > 0)
            detailLine.Text = (model.Length > 0 ? model + "  —  " : "") + "último endereço: " + address;
        else detailLine.Text = "";
        var message = Api.Failed(answer) ? Api.Text(answer, "erro") : Api.Text(answer, "message");
        var hint = Api.Text(answer, "hint");
        if (connected) hintLine.Text = "Pronto para usar. Pode pedir ao Nyx por voz.";
        else
        {
            // Without a detail line, the explanation takes its place.
            if (detailLine.Text.Length == 0) { detailLine.Text = message; hintLine.Text = hint; }
            else hintLine.Text = message + " " + hint;
        }
        serial = connected ? Api.Text(answer, "serial") : "";
        mirror.Visible = connected;
        var last = Api.Text(answer, "last_address");
        // Never overwrites what the user typed.
        if (last.Length > 0 && !connectAddress.Modified) connectAddress.Text = last;
        checkedLine.Text = "conferido às " + DateTime.Now.ToString("HH:mm:ss");
    }

    void Connect()
    {
        var address = connectAddress.Text.Trim();
        Ask("Conectando...", address.Length == 0 ? new[] { "phone-status" }
                             : new[] { "phone-connect", address }, null);
    }

    void Pair()
    {
        if (busy) return;
        var data = new Dictionary<string, object>
            { { "address", pairAddress.Text.Trim() }, { "code", code.Text.Trim() } };
        code.Clear();
        Ask("Pareando...", new[] { "phone-pair" }, data);
    }

    void PairByQr()
    {
        timer.Stop();                       // one conversation with adb at a time
        using (var window = new QrForm(Root)) window.ShowDialog(this);
        stateLine.Tag = null;
        Ask("Conferindo...", new[] { "phone-status" }, null);
        timer.Start();
    }

    // The scrcpy package from winget carries adb.exe too.
    static string ToolsDir()
    {
        var packages = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Microsoft\WinGet\Packages");
        if (!Directory.Exists(packages)) return null;
        DirectoryInfo best = null;
        foreach (var package in new DirectoryInfo(packages).GetDirectories("Genymobile.scrcpy*"))
            foreach (var dir in package.GetDirectories("scrcpy-*"))
                if (best == null || dir.LastWriteTime > best.LastWriteTime) best = dir;
        return best == null ? null : best.FullName;
    }

    void Mirror()
    {
        try
        {
            Process.Start(new ProcessStartInfo(Path.Combine(ToolsDir(), "scrcpy.exe"),
                                               "--serial " + Api.Quote(serial))
                          { UseShellExecute = false, CreateNoWindow = true });
        }
        catch (Exception error) { Say(hintLine, "✗ " + error.Message, Theme.Error); }
    }
}

// Shows the pairing QR code and waits (panel_api.py phone-qr) for the phone to scan it.
class QrForm : NyxDialog
{
    readonly PictureBox picture;
    readonly Label status;

    public QrForm(string root)
        : base(root, "Parear com QR code", "Parear com QR code",
               "No celular: Depuração por Wi-Fi > \"Parear dispositivo com QR code\" e aponte a "
               + "câmera para o código abaixo.")
    {
        picture = new PictureBox { Bounds = new Rectangle(140, 94, 300, 300), BackColor = Color.White,
                                   SizeMode = PictureBoxSizeMode.CenterImage };
        status = Theme.Label("Gerando o código...", 0, 404, 575, 72, Theme.Accent);
        status.TextAlign = ContentAlignment.TopCenter;
        Page.Controls.AddRange(new Control[] { picture, status });
        Shown += delegate { Wait(); };
        Finish();
    }

    async void Wait()
    {
        var answer = await Api.Call(Root, new[] { "phone-qr" }, null, delegate(string rows)
        {
            if (IsHandleCreated && !IsDisposed)
                BeginInvoke((Action)delegate
                {
                    picture.Image = Draw(rows.Split(','), picture.Width);
                    Say(status, "Esperando o celular ler o código (até 2 minutos). Depois de ler, "
                                + "deixe a tela do celular ligada.", Theme.Accent);
                });
        });
        if (IsDisposed) return;
        Color color;
        var headline = PhoneForm.Headline(answer, out color);
        var message = Api.Failed(answer) ? Api.Text(answer, "erro") : Api.Text(answer, "message");
        if (Api.Text(answer, "state") == "connected")
            Say(status, "✓ Pareado e conectado: " + Api.Text(answer, "model"), color);
        else Say(status, headline + ". " + message + " " + Api.Text(answer, "hint"), color);
        picture.Visible = false;
    }

    // Black squares on white with the quiet margin the camera needs.
    public static Bitmap Draw(string[] rows, int size)
    {
        int cell = Math.Max(1, size / (rows.Length + 8));
        int side = cell * rows.Length;
        var image = new Bitmap(side, side);
        using (var g = Graphics.FromImage(image))
        {
            g.Clear(Color.White);
            for (int y = 0; y < rows.Length; y++)
                for (int x = 0; x < rows[y].Length; x++)
                    if (rows[y][x] == '1') g.FillRectangle(Brushes.Black, x * cell, y * cell, cell, cell);
        }
        return image;
    }
}

// ---------- other entry point: talk from a browser (call_server.py) ----------

// Windows Firewall rules for the home network. Both need the administrator prompt (UAC), asked
// only when the user clicks; everything is limited to this Python, Private networks and the
// local subnet.
static class CallFirewall
{
    const string Group = "Nyx call";

    public static bool Allow(string program, int port, int mediaPort)
    {
        var quoted = "'" + program.Replace("'", "''") + "'";
        var common = " -Group '" + Group + "' -Direction Inbound -Action Allow -Program $p"
                     + " -Profile Private -RemoteAddress LocalSubnet";
        return Elevated(
            "$ErrorActionPreference = 'Stop'\n"
            + "$p = " + quoted + "\n"
            + "Get-NetFirewallRule -Group '" + Group + "' -ErrorAction SilentlyContinue | Remove-NetFirewallRule\n"
            // port: the call and the phone page (HTTPS); mediaPort: video for TVs and VLC (HTTP).
            + "New-NetFirewallRule -DisplayName 'Nyx call (TCP)' -Protocol TCP -LocalPort " + port
            + (mediaPort > 0 ? "," + mediaPort : "") + common + " | Out-Null\n"
            + "New-NetFirewallRule -DisplayName 'Nyx call (UDP)' -Protocol UDP" + common + " | Out-Null\n"
            // A "Cancel" on an old Windows warning leaves a block rule, which would win.
            + "Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue | Get-NetFirewallRule"
            + " | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } | Disable-NetFirewallRule\n");
    }

    public static bool Remove()
    {
        return Elevated("Get-NetFirewallRule -Group '" + Group + "' | Remove-NetFirewallRule\n");
    }

    // False when the user refuses the prompt or the command fails.
    static bool Elevated(string script)
    {
        var encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(script));
        try
        {
            using (var process = Process.Start(new ProcessStartInfo("powershell.exe",
                "-NoProfile -WindowStyle Hidden -EncodedCommand " + encoded)
                { UseShellExecute = true, Verb = "runas", WindowStyle = ProcessWindowStyle.Hidden }))
            {
                process.WaitForExit();
                return process.ExitCode == 0;
            }
        }
        catch (System.ComponentModel.Win32Exception) { return false; }
    }
}

// Step by step setup with live checks. Not the "Celular" screen, where Nyx controls an Android.
class CallForm : NyxDialog
{
    class Row
    {
        public Label Title, Detail;
        public Button Action;
    }

    readonly Row password, network, firewall;
    readonly Label stateLine, messageLine;
    readonly Button toggle, showQr, revoke;
    readonly CheckBox autostart;
    readonly Timer timer;
    string program = "";
    int port, mediaPort;
    bool busy, running, published, firewallOn, loading;

    public CallForm(string root)
        : base(root, "Criar outro ponto de entrada para conversar com a Nyx",
               "Criar outro ponto de entrada",
               "Converse com a Nyx pelo navegador de um celular, tablet ou outro computador, na "
               + "rede da sua casa. (Para a Nyx mexer no celular, use Conectores > Celular.)")
    {
        password = AddRow(88, "Senha falada", "Criar senha", delegate { OpenPassword(); });
        network = AddRow(128, "Rede de casa", "Abrir ajustes",
                         delegate { Telas.OpenUrl("ms-settings:network"); });
        firewall = AddRow(168, "Firewall do Windows", "Liberar", delegate { AllowFirewall(); });

        Page.Controls.Add(new Label { Bounds = new Rectangle(0, 214, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        stateLine = Theme.Label("●  Conferindo...", 0, 218, 575, 24, Theme.Muted);
        stateLine.Font = new Font("Segoe UI", 12f, FontStyle.Bold);
        messageLine = Theme.Label("", 0, 243, 575, 36, Theme.Muted);
        toggle = Lockable(Theme.PrimaryButton("Ligar", 0, 282, 140));
        toggle.Click += delegate { Toggle(); };
        showQr = Lockable(Theme.Button("QR code e link", 148, 282, 190));
        showQr.Click += delegate { ShowQr(); };
        revoke = Lockable(Theme.Button("Gerar link novo", 346, 282, 160));
        revoke.Click += delegate { Revoke(); };
        autostart = Theme.Check("Ligar sozinho junto com o Windows", 0, 319, 420);
        autostart.Height = 20;
        autostart.CheckedChanged += delegate
        {
            if (loading) return;
            try { Telas.SetCallStartsWithWindows(root, autostart.Checked); }
            catch (Exception error) { Alert(error.Message, true); }
        };
        Page.Controls.AddRange(new Control[] { stateLine, messageLine, toggle, showQr, revoke, autostart });
        // Hidden while they cannot be used: disabled flat buttons are unreadable on this theme.
        toggle.Visible = showQr.Visible = revoke.Visible = autostart.Visible = false;

        // Each step is done outside this window: keep checking while it is open.
        timer = new Timer { Interval = 6000 };
        timer.Tick += delegate { Check(); };
        Shown += delegate { Check(); timer.Start(); };
        FormClosed += delegate { timer.Dispose(); };
        Finish();
    }

    Row AddRow(int y, string title, string action, EventHandler onClick)
    {
        var row = new Row
        {
            Title = Theme.Label("•  " + title, 0, y, 430, 19, Theme.Muted),
            Detail = Theme.Label("conferindo...", 16, y + 19, 420, 19, Theme.Muted),
            Action = Theme.Button(action, 440, y + 2, 135),
        };
        row.Title.Tag = title;
        row.Detail.AutoEllipsis = true;
        row.Action.Visible = false;
        row.Action.Click += onClick;
        Page.Controls.AddRange(new Control[] { row.Title, row.Detail, row.Action });
        return row;
    }

    // `done` is null while an earlier step still blocks this one.
    static void Mark(Row row, bool? done, string detail)
    {
        var mark = done == null ? "•  " : done.Value ? "✓ " : "✗ ";
        Say(row.Title, mark + (string)row.Title.Tag,
            done == null ? Theme.Muted : done.Value ? Theme.Success : Theme.Accent);
        row.Detail.Text = detail;
        row.Title.Visible = row.Detail.Visible = true;
        row.Action.Visible = done == false;
    }

    static List<string> Items(Dictionary<string, object> answer, string key)
    {
        var items = new List<string>();
        object value;
        if (answer.TryGetValue(key, out value) && value is IEnumerable && !(value is string))
            foreach (var item in (IEnumerable)value) items.Add(Convert.ToString(item));
        return items;
    }

    async void Check()
    {
        if (busy) return;
        busy = true;
        var answer = await Api.Call(Root, new[] { "call-status" }, null);
        busy = false;
        if (IsDisposed) return;
        Show(answer);
    }

    void Show(Dictionary<string, object> answer)
    {
        if (Api.Failed(answer))
        {
            Say(stateLine, "●  Não consegui conferir", Theme.Error);
            messageLine.Text = Api.Text(answer, "erro");
            return;
        }
        bool hasPassword = Api.Flag(answer, "password");
        var addresses = Items(answer, "lan_addresses");
        var secure = Items(answer, "lan_private");
        var listening = Items(answer, "listening");
        firewallOn = Api.Flag(answer, "firewall");
        program = Api.Text(answer, "program");
        int.TryParse(Api.Text(answer, "port"), out port);
        int.TryParse(Api.Text(answer, "media_port"), out mediaPort);
        running = Api.Flag(answer, "running");

        Mark(password, hasPassword, hasPassword ? "criada: a Nyx pede ao começar a conversa"
                                                : "obrigatória para ligar");
        if (addresses.Count == 0) Mark(network, false, "o PC não está em uma rede local");
        else if (secure.Count == 0)
            Mark(network, false, "o Windows a trata como Pública: em casa, mude para Privada");
        else Mark(network, true, "Privada, este PC é " + secure[0]);
        bool mediaOn = Api.Flag(answer, "media_firewall");
        if (firewallOn && !mediaOn)
            Mark(firewall, false, "falta a porta de vídeo para TVs (" + Api.Text(answer, "media_port")
                                  + "): clique em Liberar de novo");
        else
            Mark(firewall, firewallOn, firewallOn ? "liberado só para redes Privadas e a sub-rede local"
                                                  : "pede permissão de administrador (uma vez)");

        loading = true;
        autostart.Checked = Telas.CallStartsWithWindows();
        loading = false;

        bool homeReady = secure.Count > 0 && firewallOn;
        published = listening.Count > 0;
        if (published) Say(stateLine, "●  Ligado na rede de casa", Theme.Success);
        else if (running) Say(stateLine, "●  Ligado, mas nenhuma entrada aberta", Theme.Accent);
        else Say(stateLine, "●  Desligado", Theme.Muted);
        if (messageLine.Tag == null)
            Say(messageLine, published
                ? "Quem tiver o link e souber a senha controla este PC. Não o compartilhe."
                : hasPassword && homeReady ? "Clique em Ligar quando quiser usar."
                : "Complete os passos acima para poder ligar.", Theme.Muted);
        toggle.Text = running ? "Desligar" : "Ligar";
        toggle.Visible = running || (hasPassword && homeReady);
        showQr.Visible = published;
        revoke.Visible = hasPassword;
        autostart.Visible = hasPassword || autostart.Checked;
    }

    // Runs one action, keeps its message on screen and checks everything again.
    async Task<Dictionary<string, object>> Do(string waiting, params string[] command)
    {
        timer.Stop();
        while (busy) await Task.Delay(100);
        busy = true;
        SetBusy(true);
        Say(messageLine, waiting, Theme.Accent);
        var answer = await Api.Call(Root, command, null);
        busy = false;
        if (IsDisposed) return answer;
        SetBusy(false);
        messageLine.Tag = null;
        if (Api.Failed(answer)) Keep(Api.Text(answer, "erro"), Theme.Error);
        timer.Start();
        return answer;
    }

    void Keep(string text, Color color)
    {
        Say(messageLine, text, color);
        messageLine.Tag = "keep";
    }

    // What call-start answers.
    void Report(Dictionary<string, object> answer)
    {
        if (Api.Failed(answer)) return;
        var problem = Api.Text(answer, "problem");
        if (problem.Length > 0) Keep(problem, Theme.Error);
    }

    async void Toggle()
    {
        if (running)
        {
            await Do("Desligando...", "call-stop");
            if (IsDisposed) return;
            if (firewallOn && MessageBox.Show(this, "Desligado. Remover também a regra do Firewall? "
                    + "(pede permissão de administrador)", Text, MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question) == DialogResult.Yes)
            {
                if (!await Task.Run(() => CallFirewall.Remove()) && !IsDisposed)
                    Keep("A regra do Firewall não foi removida.", Theme.Accent);
            }
        }
        else
        {
            var answer = await Do("Ligando...", "call-start");
            if (IsDisposed) return;
            Report(answer);
        }
        if (!IsDisposed) Check();
    }

    async void AllowFirewall()
    {
        if (!File.Exists(program) || port <= 0) return;
        if (MessageBox.Show(this, "O Windows vai pedir permissão de administrador para liberar as "
                + "portas " + port + " e " + mediaPort + " (conversa, página do celular e vídeo para "
                + "TVs) e o áudio para o Python da Nyx, só em redes Privadas e só "
                + "para aparelhos da mesma sub-rede. Regras antigas de bloqueio desse Python são "
                + "desativadas. Continuar?", Text, MessageBoxButtons.YesNo,
                MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        Keep("Esperando a permissão do Windows...", Theme.Accent);
        var allowed = await Task.Run(() => CallFirewall.Allow(program, port, mediaPort));
        if (IsDisposed) return;
        if (allowed) Keep(running ? "Firewall liberado. A entrada abre em até 20 segundos."
                                  : "Firewall liberado.", Theme.Success);
        else Keep("O Firewall não foi alterado.", Theme.Error);
        Check();
    }

    void OpenPassword()
    {
        timer.Stop();
        Telas.Open(this, "senha", Root);
        timer.Start();
        Check();
    }

    void ShowQr()
    {
        timer.Stop();
        using (var window = new CallQrForm(Root)) window.ShowDialog(this);
        timer.Start();
    }

    async void Revoke()
    {
        if (MessageBox.Show(this, "Gerar um link novo? O link e o QR code atuais param de "
                            + "funcionar e uma conversa em andamento cai.", Text,
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        var answer = await Do("Trocando a chave...", "call-revoke");
        if (IsDisposed) return;
        if (!Api.Failed(answer))
            Keep("Link novo gerado. Abra o QR code de novo no aparelho.", Theme.Success);
        Check();
    }
}

// The pairing link and its QR code, only shown when asked.
class CallQrForm : NyxDialog
{
    readonly PictureBox picture;
    readonly TextBox link;
    readonly Label note;
    readonly Button copy;
    Dictionary<string, object> home;

    public CallQrForm(string root)
        : base(root, "QR code da Nyx", "QR code e link",
               "Aponte a câmera do outro aparelho para o código. O link é a chave de acesso: não "
               + "compartilhe nem fotografe.")
    {
        picture = new PictureBox { Bounds = new Rectangle(0, 92, 270, 270), BackColor = Color.White,
                                   SizeMode = PictureBoxSizeMode.CenterImage, Visible = false };
        note = Theme.Label("Gerando o código...", 286, 92, 289, 290, Theme.Accent);
        link = Theme.Input(0, 424, 440);
        link.ReadOnly = true;
        link.UseSystemPasswordChar = true;          // copied, not read over your shoulder
        copy = Theme.Button("Copiar link", 448, 420, 127);
        copy.Visible = false;
        copy.Click += delegate
        {
            try { Clipboard.SetText(link.Text); copy.Text = "✓ Copiado"; }
            catch (Exception error) { Alert(error.Message, true); }
        };
        Page.Controls.AddRange(new Control[] { picture, note, link, copy });
        Shown += delegate { Fetch(); };
        Finish();
    }

    async void Fetch()
    {
        var answer = await Api.Call(Root, new[] { "call-link" }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer)) { Say(note, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        object value;
        home = answer.TryGetValue("home", out value) ? value as Dictionary<string, object> : null;
        if (home == null) return;
        Present();
    }

    void Present()
    {
        var entry = home;
        var rows = new List<string>();
        foreach (var row in (IEnumerable)entry["qr"]) rows.Add((string)row);
        picture.Image = QrForm.Draw(rows.ToArray(), picture.Width);
        picture.Visible = copy.Visible = true;
        link.Text = Api.Text(entry, "link");
        copy.Text = "Copiar link";
        var print = Api.Text(entry, "fingerprint");
        Say(note, "REDE DE CASA\r\nO aparelho precisa estar no mesmo Wi-Fi ou rede do PC.\r\n\r\n"
              + "Na primeira vez o navegador avisa que a conexão não é particular, porque o "
              + "certificado foi criado por este PC. Toque em \"Avançado\" e em continuar (no "
              + "iPhone: \"Mostrar detalhes\" e \"visitar este site\")."
              + (print.Length > 29 ? "\r\n\r\nImpressão digital (SHA-256) começa com:\r\n"
                                     + print.Substring(0, 29) : "")
              + "\r\n\r\nSe o IP do PC mudar, leia o QR code de novo.",
            Theme.Text);
    }
}

// ---------- TorBox: optional debrid service recommended for Stremio (information only) ----------

// Plain links, no referral code. The API key is typed by the user on Torrentio's own page:
// this window never asks for it or stores it.
class TorBoxForm : NyxDialog
{
    public TorBoxForm(string root)
        : base(root, "TorBox (opcional)", "TorBox: recomendado, opcional",
               "A Nyx funciona sem ele. É um serviço pago de outra empresa, sem vínculo com a Nyx.")
    {
        var text = Theme.Label(
            "Por que usar\r\n"
            + "•  Carrega mais rápido e trava menos: o que já está no cache do TorBox começa direto.\r\n"
            + "•  Nas fontes do TorBox quem entra na rede torrent é ele: seu IP não aparece lá.\r\n\r\n"
            + "Como funciona\r\n"
            + "É um serviço \"debrid\": baixa o arquivo nos servidores dele e entrega ao Stremio como um "
            + "link comum. O plano grátis não libera addons: precisa de um plano pago.\r\n\r\n"
            + "Como instalar\r\n"
            + "1.  Crie a conta em torbox.app e escolha um plano pago.\r\n"
            + "2.  Nas configurações (Settings) do site, copie a sua chave de API.\r\n"
            + "3.  No navegador, abra torrentio.strem.fun/configure, escolha TorBox em Debrid "
            + "Provider, cole a chave e clique em Install, na mesma conta do Stremio da Nyx.\r\n"
            + "4.  Se já havia um Torrentio sem chave, remova-o em Addons no Stremio.\r\n\r\n"
            + "A chave é como uma senha: não dite para a Nyx nem mostre a ninguém. Fontes sem TorBox "
            + "continuam sendo torrent. Use só conteúdo que você tem direito de acessar.",
            0, 92, 585, 335, Theme.Text);
        var site = Theme.PrimaryButton("Abrir torbox.app", 0, 436, 180);
        site.Click += delegate { Telas.OpenUrl("https://torbox.app/"); };
        Page.Controls.AddRange(new Control[] { text, site });
        Finish();
    }
}

// ---------- Stremio: films and series by voice (assistente/stremio.py) ----------

// Two views. "Stremio e addons": is the desktop app installed (if not, downloads the official
// installer, checks its signature and runs it only after the user says yes), is the user signed
// in (Stremio Web in the Nyx's own Edge profile) and the recommended addons
// (assistente\stremio_addons.json). "Transmitir": status of the video server and of the hub, and
// the button to the devices window (DevicesForm), where TVs are found and phones are paired.
class StremioForm : NyxDialog
{
    readonly Label installLine, accountLine, openLine, serverLine, phoneLine, currentLine,
                   builtinLine;
    readonly Button mainTab, phoneTab, installOrOpen;
    readonly Panel mainView, phoneView, addonRows;
    readonly Timer timer;
    readonly List<Dictionary<string, object>> addons = new List<Dictionary<string, object>>();
    bool asking, installed, showingPhone;

    public StremioForm(string root) : this(root, false) { }

    public StremioForm(string root, bool phoneFirst)
        : base(root, "Stremio da Nyx", "Stremio",
               "Peça por voz: \"veja se tem o filme Jogos Vorazes\". Para ver em outro aparelho, "
               + "diga \"transmitir para a TV\" ou \"transmitir para o celular do João\".")
    {
        mainTab = Theme.Button("Stremio e addons", 0, 90, 170);
        mainTab.Click += delegate { ShowView(false); };
        phoneTab = Theme.Button("Transmitir", 178, 90, 120);
        phoneTab.Click += delegate { ShowView(true); };
        Page.Controls.AddRange(new Control[] { mainTab, phoneTab });

        // ----- Stremio e addons -----
        mainView = new Panel { Bounds = new Rectangle(0, 132, 590, 348) };
        var card = new Panel { Bounds = new Rectangle(0, 0, 575, 84), BackColor = Theme.Panel };
        installLine = Theme.Label("●  Conferindo...", 12, 6, 550, 24, Theme.Muted);
        accountLine = Theme.Label("", 12, 30, 550, 24, Theme.Muted);
        openLine = Theme.Label("", 12, 54, 550, 24, Theme.Muted);
        card.Controls.AddRange(new Control[] { installLine, accountLine, openLine });

        var refresh = Lockable(Theme.Button("Atualizar", 0, 92, 110));
        refresh.Click += delegate { Check(); };
        installOrOpen = Lockable(Theme.Button("Abrir o Stremio", 118, 92, 170));
        installOrOpen.Click += delegate
        {
            if (installed) Run("stremio-open", "Abrindo o Stremio...");
            else Install();
        };
        var login = Lockable(Theme.Button("Entrar na conta do Stremio", 296, 92, 230));
        login.Click += delegate { Login(); };

        var addonsTitle = Theme.Label("Addons recomendados", 0, 138, 300, 24, Theme.Accent);
        addonsTitle.Font = new Font("Segoe UI", 11f, FontStyle.Bold);
        var torbox = Theme.Button("Recomendado: TorBox", 355, 134, 220);
        torbox.Click += delegate
        {
            timer.Stop();
            using (var window = new TorBoxForm(Root)) window.ShowDialog(this);
            timer.Start();
        };
        builtinLine = Theme.Label("", 0, 170, 575, 34, Theme.Muted);
        addonRows = new Panel { Bounds = new Rectangle(0, 204, 590, 96), AutoScroll = true };
        var addonNote = Theme.Label(
            "Addons e TorBox são de terceiros, a Nyx não instala nenhum: use só conteúdo que você "
            + "tem direito de acessar.",
            0, 304, 575, 40, Theme.Muted);
        mainView.Controls.AddRange(new Control[] { card, refresh, installOrOpen, login, torbox,
                                                   addonsTitle, builtinLine, addonRows, addonNote });

        // ----- Transmitir -----
        phoneView = new Panel { Bounds = new Rectangle(0, 132, 590, 348), Visible = false };
        var phoneCard = new Panel { Bounds = new Rectangle(0, 0, 575, 80), BackColor = Theme.Panel };
        serverLine = Theme.Label("", 12, 6, 550, 24, Theme.Muted);
        phoneLine = Theme.Label("", 12, 28, 550, 24, Theme.Muted);
        currentLine = Theme.Label("", 12, 52, 550, 24, Theme.Muted);
        phoneCard.Controls.AddRange(new Control[] { serverLine, phoneLine, currentLine });
        var open = Theme.PrimaryButton("Dispositivos e como conectar", 0, 92, 270);
        open.Click += delegate { OpenDevices(false); };
        var pair = Theme.Button("Parear celular", 278, 92, 160);
        pair.Click += delegate { OpenDevices(true); };
        var steps = Theme.Label(
            "A Nyx manda o filme que está tocando no PC para:\r\n"
            + "•  TV com Chromecast ou Google TV\r\n"
            + "•  TV com DLNA (Samsung, LG, Sony, Philips, TCL e outras)\r\n"
            + "•  celular Android ou iPhone, com a página da Nyx aberta no navegador\r\n\r\n"
            + "Em Dispositivos: clique em Procurar dispositivos na rede (TVs) ou em Parear celular. "
            + "Lá também tem o passo a passo de cada tipo de aparelho.\r\n\r\n"
            + "Depois é só pedir: \"transmitir para a TV da sala\", \"transmitir para o celular "
            + "do João\", \"pausa a transmissão\".",
            0, 138, 575, 200, Theme.Text);
        phoneView.Controls.AddRange(new Control[] { phoneCard, open, pair, steps });
        Page.Controls.AddRange(new Control[] { mainView, phoneView });

        timer = new Timer { Interval = 5000 };
        timer.Tick += delegate { if (!asking) Check(); };
        Shown += delegate { ShowView(phoneFirst); LoadAddons(); Check(); timer.Start(); };
        FormClosed += delegate { timer.Dispose(); };
        Finish();
    }

    void ShowView(bool phone)
    {
        showingPhone = phone;
        mainView.Visible = !phone;
        phoneView.Visible = phone;
        foreach (var tab in new[] { mainTab, phoneTab })
        {
            bool on = (tab == phoneTab) == phone;
            tab.BackColor = on ? Theme.Accent : Theme.Panel;
            tab.ForeColor = on ? Theme.Background : Theme.Text;
        }
        if (phone && !asking) Check();
    }

    void OpenDevices(bool pair)
    {
        timer.Stop();
        using (var window = new DevicesForm(Root, pair)) window.ShowDialog(this);
        timer.Start();
    }

    static void Mark(Label label, bool on, string yes, string no)
    {
        Say(label, (on ? "✓  " : "✗  ") + (on ? yes : no), on ? Theme.Success : Theme.Error);
    }

    async void Check()
    {
        asking = true;
        var answer = await Api.Call(Root, new[] { "stremio-status" }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer))
        {
            asking = false;
            Say(installLine, "✗  " + Api.Text(answer, "erro"), Theme.Error);
            return;
        }
        installed = Api.Flag(answer, "installed");
        var version = Api.Text(answer, "version");
        Mark(installLine, installed, "Stremio instalado no PC" + (version.Length > 0 ? " (versão "
                                                                + version + ")" : ""),
             "Stremio não instalado: clique em Instalar o Stremio");
        installOrOpen.Text = installed ? "Abrir o Stremio" : "Instalar o Stremio";
        installOrOpen.BackColor = installed ? Theme.Panel : Theme.Accent;
        installOrOpen.ForeColor = installed ? Theme.Text : Theme.Background;
        bool app = Api.Flag(answer, "app"), web = Api.Flag(answer, "web");
        if (installed)
            Say(openLine, (app || web ? "✓  " : "•  ") + (app ? "Stremio aberto (app do PC)"
                          : web ? "Stremio Web aberto (perfil da Nyx no Edge)"
                          : "Stremio fechado (a Nyx abre sozinha quando precisa)"),
                app || web ? Theme.Success : Theme.Muted);
        else Say(openLine, "", Theme.Muted);
        Mark(serverLine, Api.Flag(answer, "server"), "Servidor de vídeo ligado (porta 11470)",
             "Servidor de vídeo desligado: abra o Stremio");
        Mark(phoneLine, Api.Flag(answer, "hub"), "Ponto de entrada ligado (celulares e link protegido)",
             "Ponto de entrada desligado (liga sozinho ao parear um celular)");
        var current = Api.Text(answer, "current");
        Say(currentLine, current.Length > 0 ? "Pronto para transmitir: " + current
                                            : "Nada tocando para transmitir ainda.", Theme.Muted);
        if (installed && (app || web)) await CheckAccount();
        else if (installed)
            Say(accountLine, "•  Conta: abra o Stremio para conferir", Theme.Muted);
        else Say(accountLine, "", Theme.Muted);
        asking = false;
    }

    // Signed in or not, and which addons are installed: ids only, never the e-mail or keys.
    async Task CheckAccount()
    {
        var answer = await Api.Call(Root, new[] { "stremio-account" }, null);
        if (IsDisposed || Api.Failed(answer)) return;
        object value;
        if (answer.TryGetValue("logged", out value) && value is bool)
            Mark(accountLine, (bool)value, "Conta do Stremio conectada",
                 "Sem conta: clique em Entrar na conta do Stremio");
        else Say(accountLine, "•  Conta: não deu para conferir agora", Theme.Muted);
        DrawAddons();
    }

    async void LoadAddons()
    {
        var answer = await Api.Call(Root, new[] { "stremio-addons" }, null);
        if (IsDisposed) return;
        object value;
        if (Api.Failed(answer) || !answer.TryGetValue("addons", out value) || !(value is IEnumerable))
        {
            Say(builtinLine, "Não consegui ler a lista de addons (stremio_addons.json).", Theme.Error);
            return;
        }
        addons.Clear();
        foreach (var item in (IEnumerable)value)
        {
            var addon = item as Dictionary<string, object>;
            if (addon != null) addons.Add(addon);
        }
        DrawAddons();
    }

    // Only the addons that come with Stremio are listed. The others are a written
    // recommendation: the person adds them inside Stremio, with no button here.
    void DrawAddons()
    {
        var builtin = new List<string>();
        foreach (var addon in addons)
            if (Api.Flag(addon, "builtin")) builtin.Add(Api.Text(addon, "name"));
        addonRows.Controls.Clear();
        addonRows.Controls.Add(Theme.Label(
            "Testados com a Nyx: Torrentio, FrostStream e o serviço TorBox. Se quiser, adicione "
            + "você mesmo no Stremio; quem escolhe a fonte é você.", 0, 8, 575, 60, Theme.Muted));
        Say(builtinLine, builtin.Count == 0 ? "" : "Já vêm no Stremio: " + string.Join(", ", builtin)
                         + ".", Theme.Muted);
    }

    async void Install()
    {
        SetBusy(true);
        Say(installLine, "Baixando o instalador oficial do Stremio (cerca de 70 MB)...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "stremio-install", "download" }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer))
        {
            SetBusy(false);
            Alert(Api.Text(answer, "erro"), true);
            Check();
            return;
        }
        var file = Api.Text(answer, "file");
        var question = "Baixei o instalador oficial do Stremio " + Api.Text(answer, "version")
            + " (" + Api.Text(answer, "size_mb") + " MB) do site stremio.com.\r\n"
            + "A assinatura digital confere: " + Api.Text(answer, "signer") + ".\r\n\r\n"
            + "Abrir o instalador agora?";
        if (MessageBox.Show(this, question, Text, MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question) == DialogResult.Yes)
        {
            Say(installLine, "Abrindo o instalador do Stremio...", Theme.Accent);
            answer = await Api.Call(Root, new[] { "stremio-install", "run", file }, null);
            if (IsDisposed) return;
            if (Api.Failed(answer)) Alert(Api.Text(answer, "erro"), true);
            else Alert(Api.Text(answer, "message") + " Depois clique em Atualizar.", false);
        }
        SetBusy(false);
        Check();
    }

    async void Login()
    {
        SetBusy(true);
        Say(accountLine, "Abrindo o Stremio para você entrar...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "stremio-login" }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) Alert(Api.Text(answer, "erro"), true);
        else Say(accountLine, "•  " + Api.Text(answer, "message"), Theme.Accent);
    }

    async void Run(string command, string message)
    {
        SetBusy(true);
        Say(showingPhone ? phoneLine : openLine, message, Theme.Accent);
        var answer = await Api.Call(Root, new[] { command }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) Alert(Api.Text(answer, "erro"), true);
        Check();
    }
}

// ---------- Home Assistant: smart home by voice (assistente\home_assistant.py) ----------

class HomeForm : NyxDialog
{
    class Dev
    {
        public string Id, Domain, Names, State;
        public bool Enabled, Sensitive;
        public List<string> Services = new List<string>();
    }

    const string SetupHelp =
        "COMO CONECTAR O HOME ASSISTANT (HA)\r\n\r\n"
        + "O HA é um programa que fica ligado na sua casa e conversa com luzes, tomadas, TV, "
        + "ar-condicionado, portões. A Nyx não o substitui: ela usa o HA para ligar e desligar as "
        + "coisas por voz. Por isso você precisa de um HA funcionando na sua rede.\r\n\r\n"
        + "1.  Ainda não tem HA? Instale em um mini PC, uma máquina virtual ou no Docker "
        + "(home-assistant.io/installation). Vale uma tarde. Já tem? Pule para o passo 2.\r\n"
        + "2.  Abra o HA no navegador: normalmente http://homeassistant.local:8123 ou o endereço "
        + "do aparelho com :8123 no fim.\r\n"
        + "3.  Crie o token: clique no seu nome (canto inferior esquerdo) > aba \"Segurança\" > "
        + "role até \"Tokens de acesso de longa duração\" > \"Criar token\". Dê o nome \"Nyx\" e "
        + "COPIE o texto grande que aparece (ele só aparece uma vez).\r\n"
        + "4.  Aqui nesta janela: clique em \"Procurar na rede\" (ou digite o endereço), cole o "
        + "token no campo e clique em \"Conectar\". O token fica guardado criptografado, só no seu "
        + "usuário do Windows.\r\n"
        + "5.  Volte à aba Dispositivos e clique em \"Sincronizar com o Home Assistant\". Marque "
        + "os dispositivos que a Nyx pode usar, escreva o nome que você fala (\"luz da sala\") e "
        + "marque \"Sensível\" nos que pedem confirmação por voz (portão, fechadura, alarme). "
        + "Clique em Salvar.\r\n"
        + "6.  Chame a Nyx de novo e diga: \"liga a luz da sala\".\r\n\r\n"
        + "TV SAMSUNG: no HA, vá em Configurações > Dispositivos e serviços. A TV costuma aparecer "
        + "em \"Descobertos\" (Samsung Smart TV); clique em Configurar. A TV mostra um aviso pedindo "
        + "permissão: escolha PERMITIR com o controle remoto. Para ligar a TV pela Nyx, ative na TV "
        + "\"Ligar com celular\" (Configurações > Geral > Rede > Configurações de especialista); "
        + "o HA liga por Wake-on-LAN e desliga pelo comando de rede. Depois sincronize aqui.\r\n\r\n"
        + "SEGURANÇA: o endereço http é só dentro da sua casa; o token viaja pela sua rede local. "
        + "Não abra o HA para a internet só por causa da Nyx. Nada de fechaduras, alarmes e "
        + "portões roda sem você dizer \"confirmo\" (ajuste em Permissões > Casa inteligente "
        + "sensível).\r\n\r\n"
        + "NÃO FUNCIONA?  \"Não consegui falar com o Home Assistant\": ele está desligado ou em "
        + "outra rede. \"Recusou o token\": crie outro token e conecte de novo. Dispositivo novo "
        + "no HA não aparece: clique em Sincronizar.";

    readonly Button listTab, setupTab, sync, apply, turnOn, turnOff, toggle, save, connect, find,
                    disconnect;
    readonly Panel listView, setupView, helpText;
    readonly ListView list;
    readonly TextBox search, nameBox, urlBox, tokenBox;
    readonly CheckBox sensitiveBox;
    readonly Label listLine, setupLine, hint;
    readonly List<Dev> devices = new List<Dev>();
    bool filling, connected;

    public HomeForm(string root)
        : base(root, "Casa inteligente (Home Assistant)", "Casa inteligente",
               "Controle luzes, TV e outros aparelhos pelo Home Assistant. Peça: \"liga a luz da "
               + "sala\" ou \"desliga a TV e apaga as luzes\".")
    {
        listTab = Theme.Button("Dispositivos", 0, 90, 140);
        listTab.Click += delegate { ShowView("list"); };
        setupTab = Theme.Button("Como conectar", 148, 90, 160);
        setupTab.Click += delegate { ShowView("setup"); };
        Page.Controls.AddRange(new Control[] { listTab, setupTab });

        // ----- Dispositivos -----
        listView = new Panel { Bounds = new Rectangle(0, 132, 590, 348) };
        hint = Theme.Label("Buscar:", 0, 8, 58, 20, Theme.Muted);
        search = Theme.Input(60, 4, 155);
        search.TextChanged += delegate { Fill(); };
        sync = Lockable(Theme.PrimaryButton("Sincronizar com o Home Assistant", 225, 0, 260));
        sync.Click += delegate { Sync(); };
        list = new ListView
        {
            Bounds = new Rectangle(0, 38, 575, 168), View = View.Details, FullRowSelect = true,
            MultiSelect = false, HideSelection = false, CheckBoxes = true, BackColor = Theme.Panel,
            ForeColor = Theme.Text, BorderStyle = BorderStyle.None,
            HeaderStyle = ColumnHeaderStyle.Nonclickable, Font = new Font("Segoe UI", 9.5f)
        };
        list.Columns.Add("Nome falado", 190);
        list.Columns.Add("Aparelho", 150);
        list.Columns.Add("Agora", 100);
        list.Columns.Add("Sensível", 110);
        list.OwnerDraw = true;
        list.DrawItem += delegate(object sender, DrawListViewItemEventArgs e) { e.DrawDefault = true; };
        list.DrawSubItem += delegate(object sender, DrawListViewSubItemEventArgs e) { e.DrawDefault = true; };
        list.DrawColumnHeader += delegate(object sender, DrawListViewColumnHeaderEventArgs e)
        {
            using (var back = new SolidBrush(Theme.Background)) e.Graphics.FillRectangle(back, e.Bounds);
            TextRenderer.DrawText(e.Graphics, e.Header.Text, new Font("Segoe UI", 9.5f, FontStyle.Bold),
                                  new Rectangle(e.Bounds.X + 4, e.Bounds.Y, e.Bounds.Width - 4, e.Bounds.Height),
                                  Theme.Accent, TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
        };
        list.ItemChecked += delegate(object sender, ItemCheckedEventArgs e)
        {
            if (filling) return;
            var dev = e.Item.Tag as Dev;
            if (dev != null) dev.Enabled = e.Item.Checked;
        };
        list.SelectedIndexChanged += delegate { Selected(); };
        nameBox = Theme.Input(0, 214, 300);
        sensitiveBox = Theme.Check("Sensível (pede \"confirmo\")", 308, 213, 190);
        apply = Theme.Button("Aplicar", 500, 209, 75);
        apply.Click += delegate { Apply(); };
        turnOn = Lockable(Theme.Button("Ligar / Abrir", 0, 246, 140));
        turnOn.Click += delegate { Act(new[] { "turn_on", "open_cover", "unlock", "open", "start", "press", "trigger" }); };
        turnOff = Lockable(Theme.Button("Desligar / Fechar", 148, 246, 160));
        turnOff.Click += delegate { Act(new[] { "turn_off", "close_cover", "lock", "return_to_base" }); };
        toggle = Lockable(Theme.Button("Alternar", 316, 246, 110));
        toggle.Click += delegate { Act(new[] { "toggle" }); };
        save = Lockable(Theme.PrimaryButton("Salvar", 435, 246, 140));
        save.Click += delegate { Save(); };
        listLine = Theme.Label("Conferindo...", 0, 290, 575, 58, Theme.Muted);
        listView.Controls.AddRange(new Control[] { search, hint, sync, list, nameBox, sensitiveBox,
            apply, turnOn, turnOff, toggle, save, listLine });

        // ----- Como conectar -----
        setupView = new Panel { Bounds = new Rectangle(0, 132, 590, 348), Visible = false };
        helpText = new Panel { Bounds = new Rectangle(0, 0, 590, 188), AutoScroll = true,
                               BackColor = Theme.Panel };
        helpText.Controls.Add(new Label { Location = new Point(10, 8), AutoSize = true,
            MaximumSize = new Size(548, 0), ForeColor = Theme.Text, Text = SetupHelp,
            Font = new Font("Segoe UI", 9.5f), BackColor = Theme.Panel });
        urlBox = Theme.Input(72, 198, 200);
        find = Lockable(Theme.Button("Procurar na rede", 282, 194, 158));
        find.Click += delegate { Find(); };
        tokenBox = Theme.Input(72, 232, 368, true);
        connect = Lockable(Theme.PrimaryButton("Conectar", 450, 232, 125));
        connect.Click += delegate { Connect(); };
        disconnect = Lockable(Theme.Button("Desconectar", 450, 194, 125));
        disconnect.Click += delegate { Disconnect(); };
        setupLine = Theme.Label("Exemplo de endereço: http://192.168.1.50:8123", 0, 268, 575, 74, Theme.Muted);
        var urlHint = Theme.Label("Endereço:", 0, 202, 70, 20, Theme.Muted);
        var tokenHint = Theme.Label("Token:", 0, 236, 70, 20, Theme.Muted);
        setupView.Controls.AddRange(new Control[] { helpText, urlBox, find, disconnect, tokenBox,
            connect, setupLine, urlHint, tokenHint });

        Page.Controls.AddRange(new Control[] { listView, setupView });
        ShowView("list");
        Shown += delegate { Reload(); };
        Finish();
    }

    void ShowView(string name)
    {
        listView.Visible = name == "list";
        setupView.Visible = name == "setup";
        listTab.BackColor = name == "list" ? Theme.Accent : Theme.Panel;
        listTab.ForeColor = name == "list" ? Theme.Background : Theme.Text;
        setupTab.BackColor = name == "setup" ? Theme.Accent : Theme.Panel;
        setupTab.ForeColor = name == "setup" ? Theme.Background : Theme.Text;
    }

    static List<string> Strings(object value)
    {
        var result = new List<string>();
        var items = value as IEnumerable;
        if (items != null && !(value is string)) foreach (var item in items) result.Add(item.ToString());
        return result;
    }

    // Replaces the model with what the Python side returned; keeps unsaved edits out on purpose.
    void LoadList(Dictionary<string, object> answer)
    {
        devices.Clear();
        var items = answer.ContainsKey("dispositivos") ? answer["dispositivos"] as IEnumerable : null;
        if (items != null)
            foreach (var raw in items)
            {
                var item = raw as Dictionary<string, object>;
                if (item == null) continue;
                var dev = new Dev { Id = Api.Text(item, "entity_id"), Domain = Api.Text(item, "domain"),
                                    State = Api.Text(item, "state"),
                                    Enabled = Api.Flag(item, "enabled"),
                                    Sensitive = Api.Flag(item, "sensitive"),
                                    Services = Strings(item.ContainsKey("services") ? item["services"] : null) };
                dev.Names = string.Join(", ", Strings(item.ContainsKey("names") ? item["names"] : null).ToArray());
                devices.Add(dev);
            }
        Fill();
    }

    static string StateText(string state)
    {
        switch (state)
        {
            case "on": return "● ligado";
            case "off": return "○ desligado";
            case "locked": return "trancado";
            case "unlocked": return "destrancado";
            case "open": return "aberto";
            case "closed": return "fechado";
            case "playing": return "tocando";
            case "paused": return "pausado";
            case "?": return "?";
            case "unavailable": return "indisponível";
            default: return state;
        }
    }

    void Fill()
    {
        var chosen = list.SelectedItems.Count > 0 ? (list.SelectedItems[0].Tag as Dev) : null;
        var text = search.Text.Trim().ToLowerInvariant();
        filling = true;
        list.BeginUpdate();
        list.Items.Clear();
        foreach (var dev in devices)
        {
            if (text.Length > 0 && dev.Names.ToLowerInvariant().IndexOf(text) < 0
                && dev.Id.ToLowerInvariant().IndexOf(text) < 0) continue;
            var item = new ListViewItem(new[] { dev.Names, dev.Id, StateText(dev.State),
                                                dev.Sensitive ? "sim" : "" });
            item.Tag = dev;
            item.Checked = dev.Enabled;
            item.ForeColor = dev.State == "on" ? Theme.Success : Theme.Text;
            list.Items.Add(item);
            if (dev == chosen) item.Selected = true;
        }
        list.EndUpdate();
        filling = false;
        Selected();
    }

    Dev Current()
    {
        return list.SelectedItems.Count > 0 ? list.SelectedItems[0].Tag as Dev : null;
    }

    void Selected()
    {
        var dev = Current();
        nameBox.Enabled = sensitiveBox.Enabled = apply.Enabled = dev != null;
        if (dev == null) { nameBox.Text = ""; sensitiveBox.Checked = false; return; }
        nameBox.Text = dev.Names;
        sensitiveBox.Checked = dev.Sensitive;
    }

    void Apply()
    {
        var dev = Current();
        if (dev == null) return;
        if (nameBox.Text.Trim().Length > 0) dev.Names = nameBox.Text.Trim();
        dev.Sensitive = sensitiveBox.Checked;
        Fill();
        Say(listLine, "Alterado. Clique em Salvar para valer.", Theme.Muted);
    }

    async void Reload()
    {
        var status = await Api.Call(Root, new[] { "ha-status" }, null);
        if (IsDisposed) return;
        connected = !Api.Failed(status) && Api.Flag(status, "conectado");
        if (!connected)
        {
            LoadList(new Dictionary<string, object>());
            Say(listLine, "Home Assistant ainda não conectado. Abra a aba Como conectar: o passo a "
                + "passo está lá, com o campo do endereço e do token.", Theme.Accent);
            ShowView("setup");
            urlBox.Text = "";
            return;
        }
        urlBox.Text = Api.Text(status, "url");
        var answer = await Api.Call(Root, new[] { "ha-dispositivos" }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer)) { Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        LoadList(answer);
        int total = devices.Count, used = devices.FindAll(d => d.Enabled).Count;
        if (!Api.Flag(status, "online"))
            Say(listLine, "✗  " + Api.Text(status, "aviso") + " Mostrando a lista salva.", Theme.Error);
        else if (total == 0)
            Say(listLine, "Conectado ao " + Api.Text(status, "casa") + " (HA " + Api.Text(status, "versao")
                + "). Clique em Sincronizar para trazer os dispositivos.", Theme.Success);
        else
            Say(listLine, "✓ Conectado. " + total + " dispositivos, " + used + " liberados para a Nyx. "
                + "Marque a caixa para liberar, edite o nome falado e clique em Salvar.", Theme.Muted);
    }

    async void Sync()
    {
        SetBusy(true);
        Say(listLine, "Buscando no Home Assistant...", Theme.Muted);
        var answer = await Api.Call(Root, new[] { "ha-sincronizar" }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        LoadList(answer);
        Say(listLine, "✓ " + devices.Count + " dispositivos. Os novos vêm desmarcados: marque os que a "
            + "Nyx pode usar, ajuste o nome falado e clique em Salvar.", Theme.Success);
    }

    async void Save()
    {
        var rows = new List<object>();
        foreach (var dev in devices)
            rows.Add(new Dictionary<string, object> {
                { "entity_id", dev.Id }, { "names", dev.Names }, { "enabled", dev.Enabled },
                { "sensitive", dev.Sensitive } });
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "ha-gravar" },
                                    new Dictionary<string, object> { { "dispositivos", rows } });
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        LoadList(answer);
        Say(listLine, "✓ Salvo. Chame a Nyx de novo para valer.", Theme.Success);
    }

    async void Act(string[] services)
    {
        var dev = Current();
        if (dev == null) { Say(listLine, "Selecione um dispositivo na lista.", Theme.Accent); return; }
        string service = null;
        foreach (var candidate in services) if (dev.Services.Contains(candidate)) { service = candidate; break; }
        if (service == null)
        {
            Say(listLine, "Este aparelho não tem essa ação.", Theme.Accent);
            return;
        }
        if (dev.Sensitive && MessageBox.Show(this, "\"" + dev.Names + "\" está marcado como sensível. "
            + "Executar mesmo assim?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question)
            != DialogResult.Yes) return;
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "ha-chamar", dev.Id, service }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        dev.State = Api.Text(answer, "estado").Split(',')[0];
        Fill();
        Say(listLine, "✓ " + dev.Names + ": " + Api.Text(answer, "estado"), Theme.Success);
    }

    async void Find()
    {
        SetBusy(true);
        Say(setupLine, "Procurando o Home Assistant na rede (uns 10 segundos)...", Theme.Muted);
        var answer = await Api.Call(Root, new[] { "ha-procurar" }, null);
        if (IsDisposed) return;
        SetBusy(false);
        var found = Api.Failed(answer) ? new List<string>() : Strings(answer["achados"]);
        if (Api.Failed(answer)) { Say(setupLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        if (found.Count == 0)
        {
            Say(setupLine, "Não achei nenhum. Digite o endereço à mão (o IP do aparelho do HA, com "
                + ":8123 no fim). Ele precisa estar ligado e na mesma rede.", Theme.Accent);
            return;
        }
        urlBox.Text = found[0];
        Say(setupLine, "✓ Achei: " + string.Join(" , ", found.ToArray()) + ". Agora cole o token e "
            + "clique em Conectar.", Theme.Success);
    }

    async void Connect()
    {
        SetBusy(true);
        Say(setupLine, "Testando o endereço e o token...", Theme.Muted);
        var answer = await Api.Call(Root, new[] { "ha-salvar" }, new Dictionary<string, object> {
            { "url", urlBox.Text }, { "token", tokenBox.Text } });
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer)) { Say(setupLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        tokenBox.Text = "";
        Say(setupLine, "✓ Conectado. Agora clique em Sincronizar na aba Dispositivos.", Theme.Success);
        ShowView("list");
        Reload();
    }

    async void Disconnect()
    {
        if (MessageBox.Show(this, "Esquecer o endereço e o token? Os nomes falados ficam guardados.",
            Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        var answer = await Api.Call(Root, new[] { "ha-desconectar" }, null);
        if (IsDisposed) return;
        if (Api.Failed(answer)) { Say(setupLine, "✗  " + Api.Text(answer, "erro"), Theme.Error); return; }
        urlBox.Text = "";
        Say(setupLine, "Desconectado. Para tirar o acesso de vez, apague o token no seu perfil do HA.",
            Theme.Muted);
    }
}

// ---------- devices to cast to (assistente\devices.py, hub in call_server.py) ----------

// Three views. "Aparelhos": the saved list (name, kind, on now, last seen), search the network,
// rename and remove. "Como conectar": step by step for each kind of device and what the Nyx says
// when something fails. "Parear celular": QR code (holds the hub key, asked only here), the
// short address to type and a 6-digit code. The Nyx opens it on "Parear celular" with
// --tela devices-pair (also the old --tela stremio-phone); --tela devices-help opens the steps.
class DevicesForm : NyxDialog
{
    readonly Button listTab, helpTab, pairTab, scan, rename, remove, newCode;
    readonly Panel listView, helpView, pairView, helpText;
    readonly ListView list;
    readonly TextBox nameBox;
    readonly Label listLine, hubLine, helpBody, pairInfo, pairNote;
    readonly PictureBox picture;
    readonly Timer timer;
    readonly Dictionary<string, Button> helpButtons = new Dictionary<string, Button>();
    bool asking, paired;
    string view = "";

    const string HelpChromecast =
        "TV COM CHROMECAST OU GOOGLE TV\r\n\r\n"
        + "1.  Ligue a TV (ou o Chromecast) e deixe na MESMA rede Wi-Fi do PC.\r\n"
        + "2.  Na aba Aparelhos, clique em \"Procurar dispositivos na rede\".\r\n"
        + "3.  Ela aparece como \"Chromecast / Google TV\". Se quiser, selecione e renomeie "
        + "(por exemplo \"TV da Sala\"): é o nome que você vai falar.\r\n"
        + "4.  Comece um filme pela Nyx e diga: \"transmitir para a TV da sala\".\r\n\r\n"
        + "Não aparece? Confira se o PC e a TV estão no mesmo Wi-Fi (redes \"convidado\" "
        + "costumam isolar os aparelhos) e se a TV não está em modo de espera profunda.\r\n\r\n"
        + "Vídeo protegido: para a TV buscar o vídeo por link com senha (que vence em 6 horas), "
        + "deixe ligado o ponto de entrada (Painel > Criar outro ponto de entrada) com o "
        + "Firewall liberado. Sem ele, a Nyx usa o endereço direto do Stremio (porta 11470), que "
        + "funciona mas não tem senha.";

    const string HelpDlna =
        "TV COM DLNA (SAMSUNG, LG, SONY, PHILIPS, TCL E OUTRAS)\r\n\r\n"
        + "1.  Ligue a TV de verdade (não em espera) e conecte na MESMA rede do PC, por Wi-Fi ou "
        + "cabo.\r\n"
        + "2.  Nas configurações da TV, procure por \"DLNA\", \"Compartilhamento de mídia\", "
        + "\"Media Renderer\" ou \"Acesso ao dispositivo\" e deixe ATIVADO. O nome muda de marca "
        + "para marca; em muitas TVs já vem ligado.\r\n"
        + "3.  Na aba Aparelhos, clique em \"Procurar dispositivos na rede\". Ela aparece como "
        + "\"TV (DLNA)\". Renomeie se quiser (\"TV do Quarto\").\r\n"
        + "4.  Se a TV perguntar se permite este PC, escolha PERMITIR.\r\n"
        + "5.  Diga: \"transmitir para a TV do quarto\".\r\n\r\n"
        + "Algumas TVs não tocam certos formatos (MKV, som 5.1). Se a tela ficar preta ou sem som, "
        + "escolha outra fonte do filme ou use um Chromecast.\r\n\r\n"
        + "Vídeo protegido: o mesmo da TV com Chromecast. Com o ponto de entrada ligado e o "
        + "Firewall liberado, a TV recebe um link com senha que vence em 6 horas.";

    const string HelpPhone =
        "CELULAR (ANDROID OU IPHONE)\r\n\r\n"
        + "Precisa ter a senha falada criada (Painel > Criar senha). O resto a Nyx liga sozinha.\r\n\r\n"
        + "1.  Conecte o celular no MESMO Wi-Fi do PC.\r\n"
        + "2.  Abra a aba \"Parear celular\" (aqui ao lado).\r\n"
        + "3.  Leia o QR code com a câmera do celular. Ou digite no navegador o endereço curto que "
        + "aparece lá e, na página, o código de 6 números.\r\n"
        + "4.  O navegador vai avisar \"Sua conexão não é particular\" (ou \"não é segura\"). Isso "
        + "aparece porque o certificado da página foi criado pelo SEU PC, e não por uma empresa "
        + "da internet. Aqui é seguro continuar: a página só existe na rede da sua casa e o "
        + "tráfego continua criptografado. Toque em \"Avançado\" e em \"Continuar\" (no iPhone: "
        + "\"Mostrar detalhes\" e \"visitar este site\"). Se quiser conferir, a impressão digital "
        + "aparece na aba Parear celular.\r\n"
        + "5.  Dê um nome ao celular (por exemplo \"Celular do João\") e toque em Parear. Só "
        + "precisa fazer isso uma vez.\r\n"
        + "6.  DEIXE A PÁGINA ABERTA (pode apagar a tela). Com a página fechada, o celular aparece "
        + "como desligado e não recebe. Dica: no Chrome, ⋮ > Adicionar à tela inicial; no "
        + "iPhone, Compartilhar > Adicionar à Tela de Início.\r\n"
        + "7.  Diga: \"transmitir para o celular do João\". O vídeo começa na página; se o "
        + "navegador pedir, toque em \"Toque para assistir\".\r\n\r\n"
        + "Dica do VLC: instale o app VLC no celular. Se um vídeo não tocar no navegador, toque em "
        + "\"Abrir no VLC\": ele toca qualquer formato. O botão \"Converter\" pede ao PC uma versão "
        + "que todo navegador toca (demora alguns segundos para começar).";

    const string HelpProblems =
        "QUANDO ALGO NÃO FUNCIONA (O QUE A NYX RESPONDE)\r\n\r\n"
        + "\"Ainda não conheço nenhum aparelho\"\r\n"
        + "    A lista está vazia. Clique em \"Procurar dispositivos na rede\" ou pareie um celular.\r\n\r\n"
        + "\"Não achei <nome> na lista. Conheço: ...\"\r\n"
        + "    O nome falado não bate com nenhum da lista. Renomeie o aparelho com um nome fácil "
        + "de falar, ou procure de novo se for um aparelho novo.\r\n\r\n"
        + "\"<TV> não respondeu\"\r\n"
        + "    A TV está desligada, em espera ou em outra rede. Ligue e confira o Wi-Fi; se ela "
        + "mudou de endereço, clique em Procurar de novo (a Nyx também procura sozinha).\r\n\r\n"
        + "\"<celular> não está conectado\"\r\n"
        + "    A página da Nyx está fechada no celular. Abra o atalho (ou o endereço da aba "
        + "Parear celular) e deixe aberta.\r\n\r\n"
        + "\"Tenho mais de um: ... Em qual?\"\r\n"
        + "    Há dois aparelhos ligados do mesmo tipo. Responda o nome, ou renomeie para "
        + "diferenciar (\"TV da Sala\", \"TV do Quarto\").\r\n\r\n"
        + "\"... não aceitou o vídeo\"\r\n"
        + "    A TV recebeu o pedido mas recusou. Tente de novo, outra fonte do filme, ou "
        + "desligue e ligue a TV.\r\n\r\n"
        + "Removeu um celular por engano? Pareie de novo: leva menos de um minuto.\r\n"
        + "Trocou o link em \"Criar outro ponto de entrada > Gerar link novo\"? Todos os "
        + "celulares precisam parear de novo e os links de vídeo antigos param na hora.";

    public DevicesForm(string root) : this(root, "list") { }

    public DevicesForm(string root, bool pairFirst) : this(root, pairFirst ? "pair" : "list") { }

    // start: "list", "help" or "pair".
    public DevicesForm(string root, string start)
        : base(root, "Dispositivos para transmitir", "Dispositivos para transmitir",
               "TVs e celulares que recebem o filme da Nyx. Peça: \"transmitir para a TV da sala\" "
               + "ou \"transmitir para o celular do João\".")
    {
        listTab = Theme.Button("Aparelhos", 0, 90, 130);
        listTab.Click += delegate { ShowView("list"); };
        helpTab = Theme.Button("Como conectar", 138, 90, 150);
        helpTab.Click += delegate { ShowView("help"); };
        pairTab = Theme.Button("Parear celular", 296, 90, 150);
        pairTab.Click += delegate { ShowView("pair"); };
        Page.Controls.AddRange(new Control[] { listTab, helpTab, pairTab });

        // ----- Aparelhos -----
        listView = new Panel { Bounds = new Rectangle(0, 132, 590, 348) };
        list = new ListView
        {
            Bounds = new Rectangle(0, 0, 575, 170), View = View.Details, FullRowSelect = true,
            MultiSelect = false, HideSelection = false, BackColor = Theme.Panel, ForeColor = Theme.Text,
            BorderStyle = BorderStyle.None, HeaderStyle = ColumnHeaderStyle.Nonclickable,
            Font = new Font("Segoe UI", 10f)
        };
        list.Columns.Add("Nome", 170);
        list.Columns.Add("Tipo", 165);
        list.Columns.Add("Agora", 95);
        list.Columns.Add("Visto por último", 145);
        list.SelectedIndexChanged += delegate { Selected(); };
        // Dark header: the native one stays white on this theme.
        list.OwnerDraw = true;
        list.DrawItem += delegate(object sender, DrawListViewItemEventArgs e) { e.DrawDefault = true; };
        list.DrawSubItem += delegate(object sender, DrawListViewSubItemEventArgs e) { e.DrawDefault = true; };
        list.DrawColumnHeader += delegate(object sender, DrawListViewColumnHeaderEventArgs e)
        {
            using (var back = new SolidBrush(Theme.Background)) e.Graphics.FillRectangle(back, e.Bounds);
            TextRenderer.DrawText(e.Graphics, e.Header.Text, new Font("Segoe UI", 9.5f, FontStyle.Bold),
                                  new Rectangle(e.Bounds.X + 4, e.Bounds.Y, e.Bounds.Width - 4, e.Bounds.Height),
                                  Theme.Accent, TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
        };
        scan = Lockable(Theme.PrimaryButton("Procurar dispositivos na rede", 0, 178, 260));
        scan.Click += delegate { Scan(); };
        nameBox = Theme.Input(0, 222, 250);
        rename = Lockable(Theme.Button("Renomear", 258, 218, 120));
        rename.Click += delegate { Rename(); };
        remove = Lockable(Theme.Button("Remover", 386, 218, 110));
        remove.Click += delegate { Remove(); };
        listLine = Theme.Label("Conferindo...", 0, 256, 575, 40, Theme.Muted);
        hubLine = Theme.Label("", 0, 296, 575, 52, Theme.Muted);
        hubLine.Font = new Font("Segoe UI", 9f);
        listView.Controls.AddRange(new Control[] { list, scan, nameBox, rename, remove, listLine, hubLine });

        // ----- Como conectar -----
        helpView = new Panel { Bounds = new Rectangle(0, 132, 590, 348), Visible = false };
        AddHelpButton("chromecast", "Chromecast / Google TV", 0, 0, 190, HelpChromecast);
        AddHelpButton("dlna", "TV DLNA", 196, 0, 110, HelpDlna);
        AddHelpButton("phone", "Celular", 312, 0, 100, HelpPhone);
        AddHelpButton("problems", "Se não funcionar", 418, 0, 157, HelpProblems);
        helpText = new Panel { Bounds = new Rectangle(0, 42, 590, 306), AutoScroll = true,
                               BackColor = Theme.Panel };
        helpBody = new Label { Location = new Point(10, 8), AutoSize = true,
                               MaximumSize = new Size(548, 0), ForeColor = Theme.Text,
                               Font = new Font("Segoe UI", 10f), BackColor = Theme.Panel };
        helpText.Controls.Add(helpBody);
        helpView.Controls.Add(helpText);

        // ----- Parear celular -----
        pairView = new Panel { Bounds = new Rectangle(0, 132, 590, 348), Visible = false };
        picture = new PictureBox { Bounds = new Rectangle(0, 0, 220, 220), BackColor = Color.White,
                                   SizeMode = PictureBoxSizeMode.CenterImage, Visible = false };
        pairInfo = Theme.Label("Preparando o pareamento...", 232, 0, 343, 220, Theme.Text);
        pairInfo.Font = new Font("Segoe UI", 10f);
        newCode = Lockable(Theme.Button("Gerar código novo", 0, 228, 180));
        newCode.Click += delegate { Pair(); };
        var openCall = Theme.Button("Criar outro ponto de entrada", 188, 228, 250);
        openCall.Click += delegate { timer.Stop(); Telas.Open(this, "call", Root); timer.Start(); };
        pairNote = Theme.Label(
            "Aviso de certificado no celular: aparece porque o certificado foi criado pelo seu PC, "
            + "não por uma empresa da internet. Aqui é seguro continuar (a página só existe na rede "
            + "da sua casa): toque em Avançado > Continuar; no iPhone, Mostrar detalhes > visitar "
            + "este site. Depois dê um nome ao celular e deixe a página aberta.",
            0, 266, 575, 82, Theme.Muted);
        pairNote.Font = new Font("Segoe UI", 9f);
        pairView.Controls.AddRange(new Control[] { picture, pairInfo, newCode, openCall, pairNote });

        Page.Controls.AddRange(new Control[] { listView, helpView, pairView });
        ShowHelp("chromecast");

        timer = new Timer { Interval = 8000 };
        timer.Tick += delegate { if (!asking && view == "list") Reload(false); };
        Shown += delegate { ShowView(start); Reload(false); timer.Start(); };
        FormClosed += delegate { timer.Dispose(); };
        Finish();
    }

    void AddHelpButton(string key, string text, int x, int y, int width, string body)
    {
        var button = Theme.Button(text, x, y, width);
        button.Tag = body;
        button.Click += delegate { ShowHelp(key); };
        helpButtons[key] = button;
        helpView.Controls.Add(button);
    }

    void ShowHelp(string key)
    {
        foreach (var pair in helpButtons)
        {
            bool on = pair.Key == key;
            pair.Value.BackColor = on ? Theme.Accent : Theme.Panel;
            pair.Value.ForeColor = on ? Theme.Background : Theme.Text;
        }
        helpBody.Text = (string)helpButtons[key].Tag;
        helpText.AutoScrollPosition = new Point(0, 0);
    }

    void ShowView(string name)
    {
        view = name;
        listView.Visible = name == "list";
        helpView.Visible = name == "help";
        pairView.Visible = name == "pair";
        foreach (var tab in new[] { listTab, helpTab, pairTab })
        {
            bool on = (tab == listTab && name == "list") || (tab == helpTab && name == "help")
                      || (tab == pairTab && name == "pair");
            tab.BackColor = on ? Theme.Accent : Theme.Panel;
            tab.ForeColor = on ? Theme.Background : Theme.Text;
        }
        if (name == "pair" && !paired) Pair();
    }

    static string When(string iso)
    {
        DateTime moment;
        if (string.IsNullOrEmpty(iso) || !DateTime.TryParse(iso, out moment)) return "nunca";
        var span = DateTime.Now - moment;
        if (span.TotalMinutes < 2) return "agora há pouco";
        if (span.TotalHours < 1) return "há " + (int)span.TotalMinutes + " min";
        if (moment.Date == DateTime.Today) return "hoje, " + moment.ToString("HH:mm");
        if (moment.Date == DateTime.Today.AddDays(-1)) return "ontem, " + moment.ToString("HH:mm");
        return moment.ToString("dd/MM HH:mm");
    }

    void Show(Dictionary<string, object> answer)
    {
        if (Api.Failed(answer))
        {
            Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error);
            return;
        }
        var chosen = list.SelectedItems.Count > 0 ? (string)list.SelectedItems[0].Tag : "";
        list.BeginUpdate();
        list.Items.Clear();
        int count = 0, on = 0;
        object value;
        if (answer.TryGetValue("devices", out value) && value is IEnumerable)
            foreach (var entry in (IEnumerable)value)
            {
                var device = entry as Dictionary<string, object>;
                if (device == null) continue;
                bool online = Api.Flag(device, "online");
                var item = new ListViewItem(new[] {
                    Api.Text(device, "name"), Api.Text(device, "kind_label"),
                    online ? "● ligado" : "○ desligado", online ? "agora" : When(Api.Text(device, "last_seen")) });
                item.Tag = Api.Text(device, "id");
                item.ForeColor = online ? Theme.Success : Theme.Muted;
                list.Items.Add(item);
                if ((string)item.Tag == chosen) item.Selected = true;
                count++;
                if (online) on++;
            }
        list.EndUpdate();
        if (listLine.Tag == null)
            Say(listLine, count == 0
                ? "Nenhum aparelho ainda. Ligue a TV e clique em Procurar dispositivos na rede; para "
                  + "um celular, use a aba Parear celular. Dúvidas: aba Como conectar."
                : count + (count == 1 ? " aparelho, " : " aparelhos, ") + on
                  + (on == 1 ? " ligado agora." : " ligados agora.")
                  + " Selecione um para renomear ou remover.", Theme.Muted);
        bool hub = Api.Flag(answer, "hub"), lan = Api.Flag(answer, "hub_lan");
        if (!hub || !lan)
            Say(hubLine, "•  Ponto de entrada desligado: celulares não recebem e as TVs usam o "
                + "endereço direto do Stremio (porta 11470, sem senha). Ele liga sozinho ao parear um "
                + "celular.", Theme.Muted);
        else if (!Api.Flag(answer, "protected"))
            Say(hubLine, "•  Celulares: ok. TVs: ainda pelo endereço direto do Stremio (sem senha). "
                + "Para usar link protegido, abra Criar outro ponto de entrada e clique em Liberar "
                + "no Firewall (libera a porta de vídeo).", Theme.Accent);
        else
            Say(hubLine, "✓  Vídeo para TVs e celulares por link protegido (assinado, vence em 6 "
                + "horas).", Theme.Success);
        Selected();
    }

    void Selected()
    {
        bool any = list.SelectedItems.Count > 0;
        rename.Visible = remove.Visible = nameBox.Visible = any;
        if (any && !nameBox.Focused) nameBox.Text = list.SelectedItems[0].Text;
    }

    async void Reload(bool keepMessage)
    {
        asking = true;
        var answer = await Api.Call(Root, new[] { "devices-list" }, null);
        asking = false;
        if (IsDisposed) return;
        if (!keepMessage) listLine.Tag = null;
        Show(answer);
    }

    async void Scan()
    {
        timer.Stop();
        SetBusy(true);
        listLine.Tag = "keep";
        Say(listLine, "Procurando TVs e Chromecasts na rede (uns 5 segundos)...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "devices-scan" }, null);
        if (IsDisposed) return;
        SetBusy(false);
        listLine.Tag = null;
        Show(answer);
        if (!Api.Failed(answer))
        {
            int found;
            int.TryParse(Api.Text(answer, "found"), out found);
            listLine.Tag = "keep";
            Say(listLine, found == 0
                ? "Não achei nenhuma TV agora. Confira se ela está ligada (não em espera) e no mesmo "
                  + "Wi-Fi do PC; veja a aba Como conectar."
                : "Achei " + found + (found == 1 ? " aparelho." : " aparelhos.")
                  + (Api.Flag(answer, "chromecast_search") ? "" : " (Chromecast indisponível: falta o "
                     + "pacote pychromecast; reinstale a Nyx.)"),
                found == 0 ? Theme.Accent : Theme.Success);
        }
        timer.Start();
    }

    async void Rename()
    {
        if (list.SelectedItems.Count == 0) return;
        var id = (string)list.SelectedItems[0].Tag;
        SetBusy(true);
        var input = new Dictionary<string, object> { { "id", id }, { "name", nameBox.Text.Trim() } };
        var answer = await Api.Call(Root, new[] { "devices-rename" }, input);
        if (IsDisposed) return;
        SetBusy(false);
        listLine.Tag = "keep";
        if (Api.Failed(answer)) Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error);
        else Say(listLine, "✓  Nome trocado. Agora diga \"transmitir para " + nameBox.Text.Trim()
                           + "\".", Theme.Success);
        Reload(true);
    }

    async void Remove()
    {
        if (list.SelectedItems.Count == 0) return;
        var item = list.SelectedItems[0];
        if (MessageBox.Show(this, "Remover \"" + item.Text + "\" da lista? Uma TV volta na próxima "
                            + "procura; um celular precisa parear de novo.", Text,
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        SetBusy(true);
        var answer = await Api.Call(Root, new[] { "devices-remove", (string)item.Tag }, null);
        if (IsDisposed) return;
        SetBusy(false);
        listLine.Tag = "keep";
        if (Api.Failed(answer)) Say(listLine, "✗  " + Api.Text(answer, "erro"), Theme.Error);
        else Say(listLine, "✓  Removido.", Theme.Success);
        Reload(true);
    }

    async void Pair()
    {
        SetBusy(true);
        picture.Visible = false;
        Say(pairInfo, "Ligando o ponto de entrada e criando o código...", Theme.Accent);
        var answer = await Api.Call(Root, new[] { "devices-pair" }, null);
        if (IsDisposed) return;
        SetBusy(false);
        if (Api.Failed(answer))
        {
            Say(pairInfo, "✗  Não deu para parear agora:\r\n\r\n" + Api.Text(answer, "erro")
                          + "\r\n\r\nResolva em \"Criar outro ponto de entrada\" (botão abaixo) e "
                          + "clique em Gerar código novo.", Theme.Error);
            return;
        }
        paired = true;
        var rows = new List<string>();
        object value;
        if (answer.TryGetValue("qr", out value) && value is IEnumerable)
            foreach (var row in (IEnumerable)value) rows.Add((string)row);
        if (rows.Count > 0)
        {
            picture.Image = QrForm.Draw(rows.ToArray(), picture.Width);
            picture.Visible = true;
        }
        var print = Api.Text(answer, "fingerprint");
        Say(pairInfo, "LEIA O QR CODE com a câmera do celular.\r\n\r\n"
            + "Ou digite no navegador do celular:\r\n" + Api.Text(answer, "short") + "\r\n"
            + "e, na página, o código:  " + Api.Text(answer, "code") + "\r\n"
            + "(vale " + Api.Text(answer, "minutes") + " minutos, uma vez)\r\n\r\n"
            + "O celular precisa estar no mesmo Wi-Fi do PC. O QR code é uma chave: não "
            + "fotografe nem compartilhe."
            + (print.Length > 0 ? "\r\n\r\nImpressão digital começa com:\r\n" + print : ""),
            Theme.Text);
        Reload(false);
    }
}

// ---------- icons: service logos (assets\icons, see CREDITS.md) and Windows glyphs ----------

static class Icons
{
    // Tile behind the Nyx's own items (assistant, password, folder...).
    public static readonly Color Tint = Color.FromArgb(38, 48, 74);

    // Brand colors from Simple Icons; near-black brands get a tone that shows on the dark theme.
    static readonly Dictionary<string, Color> Brands = new Dictionary<string, Color>
    {
        { "whatsapp", Color.FromArgb(0x25, 0xD3, 0x66) },
        { "messenger", Color.FromArgb(0x08, 0x66, 0xFF) },
        { "gmail", Color.FromArgb(0xEA, 0x43, 0x35) },
        { "android", Color.FromArgb(0x3D, 0xDC, 0x84) },
        { "stremio", Color.FromArgb(0x68, 0x5C, 0xEE) },
        { "steam", Color.FromArgb(0x17, 0x1A, 0x21) },
        { "claude", Color.FromArgb(0xD9, 0x77, 0x57) },
        { "modelcontextprotocol", Color.FromArgb(0x0B, 0x0B, 0x0B) },
    };

    static GraphicsPath Rounded(RectangleF box, float radius)
    {
        var path = new GraphicsPath();
        float d = radius * 2;
        path.AddArc(box.X, box.Y, d, d, 180, 90);
        path.AddArc(box.Right - d, box.Y, d, d, 270, 90);
        path.AddArc(box.Right - d, box.Bottom - d, d, d, 0, 90);
        path.AddArc(box.X, box.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    // Drawn at twice the size so it stays sharp when Windows scales the window.
    static Bitmap Tile(int size, Color back, out Graphics g)
    {
        int px = size * 2;
        var image = new Bitmap(px, px);
        g = Graphics.FromImage(image);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        g.Clear(Color.Transparent);
        if (back.A > 0)
            using (var brush = new SolidBrush(back))
            using (var path = Rounded(new RectangleF(0, 0, px - 1, px - 1), px * 0.22f))
                g.FillPath(brush, path);
        return image;
    }

    // A glyph of the Segoe MDL2 Assets font (Windows 10 and 11) on a rounded tile.
    public static Image Glyph(char glyph, int size, Color back, Color fore)
    {
        Graphics g;
        var image = Tile(size, back, out g);
        using (g)
        using (var font = new Font("Segoe MDL2 Assets", size * 2 * (back.A > 0 ? 0.48f : 0.8f),
                                   GraphicsUnit.Pixel))
        using (var brush = new SolidBrush(fore))
        using (var format = new StringFormat { Alignment = StringAlignment.Center,
                                               LineAlignment = StringAlignment.Center })
            g.DrawString(glyph.ToString(), font, brush, new RectangleF(0, 0, size * 2, size * 2),
                         format);
        if (back.A > 0) return image;
        var small = new Bitmap(image, size, size);   // menu icons: real size, no scaling
        image.Dispose();
        return small;
    }

    // The white logo of a service on a tile of its brand color; a generic glyph if missing.
    public static Image Brand(string name, int size)
    {
        Color color;
        var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("icon-" + name + ".png");
        if (stream == null || !Brands.TryGetValue(name, out color))
            return Glyph('\uE71B', size, Tint, Theme.Accent);
        Graphics g;
        var image = Tile(size, color, out g);
        using (g)
        using (stream)
        using (var logo = Image.FromStream(stream))
        {
            float inner = size * 2 * 0.6f, at = size * 2 * 0.2f;
            g.DrawImage(logo, at, at, inner, inner);
        }
        return image;
    }
}

