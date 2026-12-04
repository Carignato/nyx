// Nyx windows shared by the installer and the control panel (.NET Framework 4.x, C# 5).
// Every screen has the same look as the installer (Theme.cs) and talks to the Python side
// through assistente\painel_api.py: one JSON line in, one JSON line out.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Management;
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

    // Runs painel_api.py <args>. `input` (if any) goes to stdin as JSON: secrets never touch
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
            var script = Path.Combine(root, @"assistente\painel_api.py");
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
    public static string DataDir
    {
        get
        {
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Nyx");
        }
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

    // "Faça a Nyx te conhecer": opens the voice interview (conversa.py --conhecer). Returns a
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
            Process.Start(new ProcessStartInfo(python, "conversa.py --conhecer")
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

    public static Form Create(string screen, string root)
    {
        switch (screen)
        {
            case "mensagens": return new MessagesForm(root);
            case "senha": return new PasswordForm(root);
            case "conectores": return new ConnectorsForm(root);
            case "nome": return new NameForm(root);
            case "celular": return new PhoneForm(root);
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

    // Tests only: draws the window to a PNG after a few seconds, then closes it.
    public static void Capture(Form form, string file, int seconds)
    {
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
            var name = Theme.Label(row.Name, 24, y + 6, 150, 24, Theme.Text);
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
        if (file.Length == 0) file = Path.Combine(Telas.DataDir, "conectores.json");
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
    TextBox name, address, sounds;
    ComboBox voice;
    Label status;
    Button save;
    static readonly string[] VoiceIds = { "kokoro", "microsoft", "mista" };

    public NameForm(string root)
        : base(root, "Nome, tratamento e voz", "Nome, tratamento e voz",
               "Como o assistente se chama, como ele chama você e com que voz ele fala. Depois "
               + "de salvar, reinicie o Nyx.")
    {
        Page.Controls.Add(Theme.Label("Nome do assistente:", 0, 112, 190, 24, Theme.Text));
        name = Theme.Input(200, 109, 300);
        Page.Controls.Add(Theme.Label("Como te chamar:", 0, 152, 190, 24, Theme.Text));
        address = Theme.Input(200, 149, 300);
        Page.Controls.Add(Theme.Label("(deixe vazio para nenhum tratamento)", 200, 178, 370, 20,
                                      Theme.Muted));
        Page.Controls.Add(Theme.Label("Como soa (opcional):", 0, 212, 190, 24, Theme.Text));
        sounds = Theme.Input(200, 209, 300);
        Page.Controls.Add(Theme.Label("Só se o nome não for reconhecido: escreva como ele soa em "
            + "português, com palavras comuns separadas por vírgula.", 200, 238, 370, 44,
            Theme.Muted));
        Page.Controls.Add(Theme.Label("Voz do assistente:", 0, 292, 190, 24, Theme.Text));
        voice = Theme.Combo(200, 289, 300, "Kokoro (local, sem internet)",
                            "Microsoft (online, mais natural)",
                            "Mista (português Microsoft, inglês Kokoro)");
        Page.Controls.Add(Theme.Label("Kokoro baixa cerca de 350 MB na primeira vez.", 200, 322,
                                      370, 20, Theme.Muted));
        save = Theme.PrimaryButton("Salvar", 0, 360, 140);
        save.Click += delegate { Save(); };
        status = Theme.Label("", 0, 405, 575, 70, Theme.Muted);
        Page.Controls.AddRange(new Control[] { name, address, sounds, voice, save, status });
        Finish();
        Shown += async delegate
        {
            var answer = await Api.Call(Root, new[] { "config-ler" }, null);
            if (IsDisposed || Api.Failed(answer)) return;
            name.Text = Api.Text(answer, "nome");
            address.Text = Api.Text(answer, "tratamento");
            sounds.Text = Api.Text(answer, "variacoes");
            int index = Array.IndexOf(VoiceIds, Api.Text(answer, "voz"));
            voice.SelectedIndex = index < 0 ? 0 : index;
        };
    }

    async void Save()
    {
        var input = new Dictionary<string, object> {
            { "nome", name.Text.Trim() },
            { "tratamento", address.Text.Trim().Length == 0 ? "-" : address.Text.Trim() },
            { "variacoes", sounds.Text.Trim() },
            { "voz", VoiceIds[Math.Max(0, voice.SelectedIndex)] } };
        save.Enabled = false;
        Say(status, "Salvando e gerando a saudação... Se a Kokoro ainda não estiver neste PC, "
                     + "ela é baixada agora (cerca de 350 MB): pode levar alguns minutos.",
            Theme.Accent);
        var answer = await Api.Call(Root, new[] { "config-gravar" }, input);
        if (IsDisposed) return;
        save.Enabled = true;
        if (Api.Failed(answer)) { Say(status, "✗ " + Api.Text(answer, "erro"), Theme.Error); return; }
        var warning = Api.Text(answer, "aviso");
        Say(status, "✓ Salvo. Chame com \"Olá " + name.Text.Trim() + "\". Reinicie o Nyx para valer."
                     + (warning.Length > 0 ? "\r\n" + warning : ""), Theme.Success);
    }
}

// ---------- Android phone (scrcpy) ----------

class PhoneForm : NyxDialog
{
    TextBox pairAddress, code, connectAddress;
    Label status;

    public PhoneForm(string root)
        : base(root, "Celular do Nyx", "Parear celular",
               "No celular: Opções do desenvolvedor > Depuração por Wi-Fi. O pareamento é feito "
               + "só na primeira vez.")
    {
        Page.Controls.Add(Theme.Label("1. Parear (primeira vez)", 0, 100, 300, 24, Theme.Accent));
        Page.Controls.Add(Theme.Label("No celular, toque em \"Parear dispositivo com código\".",
                                      0, 126, 575, 22, Theme.Muted));
        Page.Controls.Add(Theme.Label("IP:porta:", 0, 160, 80, 24, Theme.Text));
        pairAddress = Theme.Input(90, 157, 200);
        var find = Lockable(Theme.Button("Procurar na rede", 300, 154, 170));
        find.Click += delegate { Find(); };
        Page.Controls.Add(Theme.Label("Código:", 0, 200, 80, 24, Theme.Text));
        code = Theme.Input(90, 197, 200);
        var pair = Lockable(Theme.PrimaryButton("Parear", 300, 194, 170));
        pair.Click += delegate { Pair(); };
        Page.Controls.Add(new Label { Bounds = new Rectangle(0, 250, 575, 1),
                                      BackColor = Color.FromArgb(48, 60, 88) });
        Page.Controls.Add(Theme.Label("2. Conectar e espelhar a tela", 0, 262, 300, 24, Theme.Accent));
        Page.Controls.Add(Theme.Label("O Nyx procura o celular sozinho. Se não achar, digite o "
            + "IP:porta da tela \"Depuração por Wi-Fi\":", 0, 288, 575, 40, Theme.Muted));
        connectAddress = Theme.Input(0, 332, 290);
        var connect = Lockable(Theme.PrimaryButton("Conectar", 300, 329, 170));
        connect.Click += delegate { Connect(); };
        status = Theme.Label("", 0, 380, 575, 90, Theme.Muted);
        Page.Controls.AddRange(new Control[] { pairAddress, find, code, pair, connectAddress,
                                               connect, status });
        Finish();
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

    static Task<string> Run(string exe, string arguments)
    {
        return Task.Run(delegate
        {
            var start = new ProcessStartInfo(exe, arguments)
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                RedirectStandardInput = true,
            };
            using (var process = Process.Start(start))
            {
                process.StandardInput.Close();
                var errors = process.StandardError.ReadToEndAsync();
                var output = process.StandardOutput.ReadToEnd();
                if (!process.WaitForExit(30000)) { try { process.Kill(); } catch (Exception) { } }
                return (output + errors.Result).Trim();
            }
        });
    }

    string Adb()
    {
        var dir = ToolsDir();
        if (dir != null) return Path.Combine(dir, "adb.exe");
        Say(status, "✗ O scrcpy não está instalado. No terminal: winget install Genymobile.scrcpy",
             Theme.Error);
        return null;
    }

    async void Find()
    {
        var adb = Adb();
        if (adb == null) return;
        SetBusy(true);
        Say(status, "Procurando na rede...", Theme.Accent);
        var output = await Run(adb, "mdns services");
        if (IsDisposed) return;
        SetBusy(false);
        var found = Regex.Match(output, @"_adb-tls-pairing\S*\s+(\S+:\d+)");
        if (found.Success)
        {
            pairAddress.Text = found.Groups[1].Value;
            Say(status, "✓ Celular encontrado. Confira se o endereço é o da tela e digite o código.",
                 Theme.Success);
        }
        else Say(status, "Não encontrei. Deixe a tela \"Parear dispositivo com código\" aberta no "
                          + "celular, ou digite o IP:porta dela.", Theme.Accent);
    }

    async void Pair()
    {
        var adb = Adb();
        if (adb == null) return;
        var address = pairAddress.Text.Trim();
        var pairing = code.Text.Trim();
        if (address.Length == 0 || pairing.Length == 0)
        {
            Say(status, "Preencha o IP:porta e o código.", Theme.Accent);
            return;
        }
        SetBusy(true);
        Say(status, "Pareando...", Theme.Accent);
        var output = await Run(adb, "pair " + Api.Quote(address) + " " + Api.Quote(pairing));
        if (IsDisposed) return;
        SetBusy(false);
        code.Clear();
        if (output.StartsWith("Successfully paired", StringComparison.OrdinalIgnoreCase))
            Say(status, "✓ Pareado. Agora clique em Conectar.", Theme.Success);
        else Say(status, "✗ Não pareou: " + output, Theme.Error);
    }

    async void Connect()
    {
        var adb = Adb();
        if (adb == null) return;
        SetBusy(true);
        Say(status, "Procurando o celular...", Theme.Accent);
        var address = connectAddress.Text.Trim();
        for (int attempt = 0; attempt < 5 && address.Length == 0; attempt++)
        {
            var found = Regex.Match(await Run(adb, "mdns services"), @"_adb-tls-connect\S*\s+(\S+:\d+)");
            if (found.Success) address = found.Groups[1].Value;
            else await Task.Delay(1000);
        }
        if (address.Length == 0)
        {
            SetBusy(false);
            Say(status, "Não achei o celular na rede. Digite o IP:porta da tela \"Depuração por "
                         + "Wi-Fi\" e tente de novo.", Theme.Accent);
            return;
        }
        var answer = await Run(adb, "connect " + Api.Quote(address));
        if (IsDisposed) return;
        SetBusy(false);
        if (!Regex.IsMatch(answer, @"^(already )?connected to", RegexOptions.IgnoreCase))
        {
            Say(status, "✗ Não conectou: " + answer + "\r\nSe for a primeira vez, faça o passo 1.",
                 Theme.Error);
            return;
        }
        Say(status, "✓ Conectado. Abrindo a tela do celular...", Theme.Success);
        try
        {
            Process.Start(new ProcessStartInfo(Path.Combine(ToolsDir(), "scrcpy.exe"),
                                               "--serial " + Api.Quote(address))
                          { UseShellExecute = false });
        }
        catch (Exception error) { Say(status, "✗ " + error.Message, Theme.Error); }
    }
}
