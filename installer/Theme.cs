// Shared look of the installer and the control panel (.NET Framework 4.x, C# 5).
using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using System.Reflection;
using System.Windows.Forms;

// UI language shared by the installer and the panel: "pt" (default) or "en".
// Order: --lang on the command line (Set), NYX_LANGUAGE, "language" in %LOCALAPPDATA%\Nyx\config.json.
static class Lang
{
    static string current;

    public static string Current
    {
        get { if (current == null) current = Detect(); return current; }
    }

    public static bool En { get { return Current == "en"; } }

    public static void Set(string code) { current = Normalize(code) ?? "pt"; }

    // T("texto em portugues", "english text")
    public static string T(string pt, string en) { return En ? en : pt; }

    public static string Normalize(string code)
    {
        if (code == null) return null;
        code = code.Trim().ToLowerInvariant();
        if (code.StartsWith("en")) return "en";
        if (code.StartsWith("pt")) return "pt";
        return null;
    }

    // Language of Windows, used as the default choice in the installer.
    public static string Windows
    {
        get { return CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "pt" ? "pt" : "en"; }
    }

    static string Detect()
    {
        var env = Normalize(Environment.GetEnvironmentVariable("NYX_LANGUAGE"));
        if (env != null) return env;
        try
        {
            var file = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.LocalApplicationData), "Nyx", "config.json");
            if (File.Exists(file))
            {
                var match = Regex.Match(File.ReadAllText(file), "\"language\"\\s*:\\s*\"([a-zA-Z-]+)\"");
                if (match.Success) return Normalize(match.Groups[1].Value) ?? "pt";
            }
        }
        catch (Exception) { }
        return "pt";
    }
}

static class Theme
{
    public static readonly Color Background = Color.FromArgb(16, 22, 36);
    public static readonly Color Panel = Color.FromArgb(24, 32, 51);
    public static readonly Color Text = Color.FromArgb(240, 243, 250);
    public static readonly Color Muted = Color.FromArgb(150, 163, 190);
    public static readonly Color Accent = Color.FromArgb(242, 140, 40);
    public static readonly Color Success = Color.FromArgb(110, 214, 140);
    public static readonly Color Link = Color.FromArgb(120, 180, 255);
    public static readonly Color Error = Color.FromArgb(235, 105, 105);

    public static Label Label(string text, int x, int y, int width, int height, Color? color = null)
    {
        return new Label { Text = text, Bounds = new Rectangle(x, y, width, height),
                           ForeColor = color ?? Text, UseMnemonic = false };
    }

    public static Button Button(string text, int x, int y, int width)
    {
        var button = new Button { Text = text, Bounds = new Rectangle(x, y, width, 34),
                                  FlatStyle = FlatStyle.Flat, BackColor = Panel,
                                  ForeColor = Text, UseVisualStyleBackColor = false };
        button.FlatAppearance.BorderColor = Accent;
        return button;
    }

    // Orange filled button for the main action of a page.
    public static Button PrimaryButton(string text, int x, int y, int width)
    {
        var button = Button(text, x, y, width);
        button.BackColor = Accent;
        button.ForeColor = Background;
        return button;
    }

    public static Label Title(string text, int x, int y, int width)
    {
        var title = Label(text, x, y, width, 38, Accent);
        title.Font = new Font("Segoe UI", 17f, FontStyle.Bold);
        return title;
    }

    // Window frame shared by both programs: dark, fixed size, centered, DPI aware.
    public static void ApplyWindow(Form form, string caption)
    {
        form.Text = caption;
        form.ClientSize = new Size(860, 560);
        form.FormBorderStyle = FormBorderStyle.FixedSingle;
        form.MaximizeBox = false;
        form.StartPosition = FormStartPosition.CenterScreen;
        form.BackColor = Background;
        form.ForeColor = Text;
        form.Font = new Font("Segoe UI", 9.75f);
        try { form.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
        catch (Exception) { }
    }

    // Left column with the logo (embedded as the "logo.png" resource).
    public static Panel Sidebar()
    {
        var sidebar = new Panel { Bounds = new Rectangle(0, 0, 220, 560), BackColor = Panel };
        var logo = new PictureBox { Bounds = new Rectangle(20, 20, 180, 180),
                                    SizeMode = PictureBoxSizeMode.Zoom };
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png");
        if (resource != null) logo.Image = Image.FromStream(resource);
        sidebar.Controls.Add(logo);
        return sidebar;
    }

    // Text box in the dark style. Pass password = true to hide what is typed.
    public static TextBox Input(int x, int y, int width, bool password = false)
    {
        return new TextBox { Bounds = new Rectangle(x, y, width, 26), BackColor = Panel,
                             ForeColor = Text, BorderStyle = BorderStyle.FixedSingle,
                             UseSystemPasswordChar = password };
    }

    public static ComboBox Combo(int x, int y, int width, params string[] items)
    {
        var combo = new ComboBox { Bounds = new Rectangle(x, y, width, 28),
                                   DropDownStyle = ComboBoxStyle.DropDownList,
                                   FlatStyle = FlatStyle.Flat, BackColor = Panel, ForeColor = Text };
        combo.DrawMode = DrawMode.OwnerDrawFixed;
        combo.ItemHeight = 20;
        combo.DrawItem += delegate(object sender, DrawItemEventArgs e)
        {
            if (e.Index < 0) return;
            bool selected = (e.State & DrawItemState.Selected) != 0
                            && (e.State & DrawItemState.ComboBoxEdit) == 0;
            using (var brush = new SolidBrush(selected ? Accent : Panel))
                e.Graphics.FillRectangle(brush, e.Bounds);
            TextRenderer.DrawText(e.Graphics, combo.Items[e.Index].ToString(), e.Font,
                                  e.Bounds, selected ? Background : Text,
                                  TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
        };
        combo.Items.AddRange(items);
        if (items.Length > 0) combo.SelectedIndex = 0;
        return combo;
    }

    public static CheckBox Check(string text, int x, int y, int width)
    {
        return new CheckBox { Text = text, Bounds = new Rectangle(x, y, width, 24),
                              ForeColor = Text, FlatStyle = FlatStyle.Flat };
    }
}
