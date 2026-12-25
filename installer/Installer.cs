// Instalador passo a passo do Nyx (.NET Framework 4.x, C# 5).
// Build with installer\build.ps1. The project files go inside the .exe.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("Nyx Installer")]
[assembly: AssemblyProduct("Nyx")]
[assembly: AssemblyVersion("1.14.1.0")]

static class Programa
{
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        // --lang pt|en skips the language question (tests, scripted installs).
        int langArg = Array.IndexOf(args, "--lang");
        if (langArg >= 0 && langArg + 1 < args.Length) Lang.Set(args[langArg + 1]);
        else if (args.Length == 0 || args[0] != "--atalhos") Lang.Set(LanguageChooser.Ask());
        if (langArg >= 0)
        {
            var rest = new List<string>(args);
            rest.RemoveRange(langArg, 2);
            args = rest.ToArray();
        }
        // --atalhos <pasta>: only copies the panel and recreates the shortcuts (repair/tests).
        if (args.Length >= 2 && args[0] == "--atalhos")
        {
            Directory.CreateDirectory(args[1]);
            var result = Assistente.InstallControlPanel(Path.GetFullPath(args[1]));
            if (Array.IndexOf(args, "--silencioso") < 0)
                MessageBox.Show(result, "Nyx", MessageBoxButtons.OK);
            return result.StartsWith("Painel do Nyx instalado") || result.StartsWith("Nyx Panel installed") ? 0 : 1;
        }
        var janela = new Assistente();
        if (args.Length == 2 && args[0] == "--capturar")
        {
            janela.Capturar(args[1]);      // only draws the screens; installs nothing
            return 0;
        }
        if (args.Length == 4 && args[0] == "--ensaio")
            // For tests: installs only the assistant, with no components or autostart.
            return janela.Ensaiar(args[1], args[2], args[3]) ? 0 : 1;
        Application.Run(janela);
        return 0;
    }
}

class Passo
{
    public string Nome;
    public string Programa;
    public string Argumentos;
    public Func<bool> JaFeito;
    public string Entrada;                // sent through stdin: secrets never go in the command line
}

class Assistente : Form
{
    static readonly Color Fundo = Theme.Background;      // shared with the control panel
    static readonly Color Painel = Theme.Panel;
    static readonly Color Texto = Theme.Text;
    static readonly Color Suave = Theme.Muted;
    static readonly Color Laranja = Theme.Accent;
    static string[] Titulos
    {
        get
        {
            return new[] { Lang.T("Boas-vindas", "Welcome"), Lang.T("Requisitos", "Requirements"),
                           Lang.T("Personalizar", "Customize"), Lang.T("Conectores", "Connectors"),
                           Lang.T("Instalação", "Installation"), Lang.T("Concluir", "Finish") };
        }
    }

    readonly List<Panel> paginas = new List<Panel>();
    readonly List<Label> etapas = new List<Label>();
    Button voltar, avancar, cancelar;
    int atual;
    bool instalando, instalado, cancelado;
    Process emExecucao;

    TextBox pasta, nome, tratamento, comoSoa, registro, chaveNvidia;
    ComboBox motor;
    Label chaveRotulo;
    CheckBox aceito, obscura, celular, mensagens, mcps, iniciar;
    Label situacaoPython, situacaoClaude, situacaoChrome, situacaoWinget,
          situacaoInstalacao, explicaCelular, explicaMensagens, explicaInicio, explicaConhecer;
    Button botaoPython, botaoClaude, botaoChrome, botaoSenha, botaoCelular, botaoMensagens,
           botaoInicio;
    ProgressBar progresso;
    bool temPython, temClaude, temWinget;

    public Assistente()
    {
        SuspendLayout();
        Theme.ApplyWindow(this, Lang.T("Instalação do Nyx", "Nyx Setup"));

        MontarLateral();
        paginas.Add(PaginaBoasVindas());
        paginas.Add(PaginaRequisitos());
        paginas.Add(PaginaPersonalizar());
        paginas.Add(PaginaComponentes());
        paginas.Add(PaginaInstalacao());
        paginas.Add(PaginaConcluir());
        foreach (var p in paginas) Controls.Add(p);

        voltar = Botao(Lang.T("Voltar", "Back"), 520, 508, 100);
        avancar = Botao(Lang.T("Avançar", "Next"), 628, 508, 100);
        cancelar = Botao(Lang.T("Cancelar", "Cancel"), 736, 508, 100);
        avancar.BackColor = Laranja;
        avancar.ForeColor = Fundo;
        voltar.Click += delegate { Mostrar(atual - 1); };
        avancar.Click += delegate { Avancar(); };
        cancelar.Click += delegate { Close(); };
        Controls.AddRange(new Control[] { voltar, avancar, cancelar });

        FormClosing += AoFechar;
        AutoScaleDimensions = new SizeF(96f, 96f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(false);
        Mostrar(0);
    }

    // ---------- desenho ----------

    void MontarLateral()
    {
        var lateral = Theme.Sidebar();
        for (int i = 0; i < Titulos.Length; i++)
        {
            var etapa = Rotulo((i + 1) + ".  " + Titulos[i], 24, 225 + i * 34, 180, 26, Suave);
            etapas.Add(etapa);
            lateral.Controls.Add(etapa);
        }
        Controls.Add(lateral);
    }

    static Label Rotulo(string texto, int x, int y, int l, int a, Color? cor = null)
    {
        return Theme.Label(texto, x, y, l, a, cor);
    }

    static Button Botao(string texto, int x, int y, int largura)
    {
        return Theme.Button(texto, x, y, largura);
    }

    static CheckBox Caixa(string texto, int y, bool marcada)
    {
        return new CheckBox { Text = texto, Bounds = new Rectangle(0, y, 580, 24),
                              Checked = marcada, ForeColor = Texto };
    }

    TextBox Campo(Panel p, string rotulo, int y, string valor, int largura)
    {
        p.Controls.Add(Rotulo(rotulo, 0, y, 580, 20));
        var campo = new TextBox { Bounds = new Rectangle(0, y + 22, largura, 26), Text = valor,
                                  BackColor = Painel, ForeColor = Texto,
                                  BorderStyle = BorderStyle.FixedSingle };
        p.Controls.Add(campo);
        return campo;
    }

    Panel Pagina(string titulo, string explicacao)
    {
        var p = new Panel { Bounds = new Rectangle(248, 20, 590, 475), Visible = false };
        var cabeca = Rotulo(titulo, 0, 0, 590, 38, Laranja);
        cabeca.Font = new Font("Segoe UI", 17f, FontStyle.Bold);
        p.Controls.Add(cabeca);
        p.Controls.Add(Rotulo(explicacao, 0, 44, 580, 44, Suave));
        return p;
    }

    Panel PaginaBoasVindas()
    {
        var p = Pagina("Nyx", Lang.T("Assistente de voz em português que controla este PC, o "
                       + "navegador e, se você quiser, um celular Android.",
                       "Voice assistant that controls this PC, the browser and, if you "
                       + "want, an Android phone. It speaks English and Portuguese."));
        p.Controls.Add(Rotulo(Lang.En ?
            "This installer will:\r\n\r\n"
            + "   •  check for and install the programs it needs;\r\n"
            + "   •  ask how you want to be addressed (the assistant is always called Nyx);\r\n"
            + "   •  download the local models and voices (about 3 GB, plus libraries);\r\n"
            + "   •  guide you through sign-in, the spoken password, the phone and messaging.\r\n\r\n"
            + "Before you continue:\r\n\r\n"
            + "   •  the assistant runs commands on your computer;\r\n"
            + "   •  your requests and the screens it reads go to Anthropic (or to NVIDIA, if chosen);\r\n"
            + "   •  the voices (Kokoro, in English and Portuguese) run only on your PC;\r\n"
            + "   •  you need Claude Code, with a Claude account or your own NVIDIA key."
            :
            "Este instalador vai:\r\n\r\n"
            + "   •  conferir e instalar os programas necessários;\r\n"
            + "   •  perguntar como chamar você (o assistente se chama sempre Nyx);\r\n"
            + "   •  baixar os modelos e as vozes locais (cerca de 3 GB, mais as bibliotecas);\r\n"
            + "   •  guiar o login, a senha falada, o celular e as mensagens.\r\n\r\n"
            + "Antes de continuar:\r\n\r\n"
            + "   •  o assistente executa comandos no seu computador;\r\n"
            + "   •  os pedidos e as telas lidas vão para a Anthropic (ou a NVIDIA, se escolher);\r\n"
            + "   •  as vozes (Kokoro, em português e em inglês) rodam só no seu PC;\r\n"
            + "   •  é preciso o Claude Code, com conta do Claude ou chave própria da NVIDIA.", 0, 92, 580, 290));
        aceito = Caixa(Lang.T("Li e quero continuar", "I have read this and want to continue"), 390, false);
        aceito.CheckedChanged += delegate { Atualizar(); };
        p.Controls.Add(aceito);
        return p;
    }

    Panel PaginaRequisitos()
    {
        var p = Pagina(Lang.T("Requisitos", "Requirements"), Lang.T("Os botões instalam pelo winget, o gerenciador de "
                       + "pacotes do Windows. Pode aparecer um pedido de permissão.",
                       "The buttons install through winget, the Windows package manager. "
                       + "A permission prompt may appear."));
        situacaoWinget = Linha(p, "winget", 100);
        situacaoPython = Linha(p, Lang.T("Python 3.12 (obrigatório)", "Python 3.12 (required)"), 160);
        situacaoClaude = Linha(p, Lang.T("Claude Code (obrigatório)", "Claude Code (required)"), 220);
        situacaoChrome = Linha(p, Lang.T("Google Chrome (navegador do assistente)", "Google Chrome (the assistant's browser)"), 280);
        botaoPython = Instalavel(p, 160, "Python.Python.3.12");
        botaoClaude = Instalavel(p, 220, "Anthropic.ClaudeCode");
        botaoChrome = Instalavel(p, 280, "Google.Chrome");
        var conferir = Botao(Lang.T("Conferir de novo", "Check again"), 0, 350, 160);
        conferir.Click += async delegate { await Conferir(); };
        p.Controls.Add(conferir);
        return p;
    }

    Label Linha(Panel p, string titulo, int y)
    {
        p.Controls.Add(Rotulo(titulo, 0, y, 400, 20));
        // A LinkLabel so a missing requirement can point to its install guide.
        var status = new LinkLabel { Text = Lang.T("conferindo...", "checking..."), ForeColor = Suave,
                                     Bounds = new Rectangle(0, y + 22, 440, 36),
                                     UseMnemonic = false, LinkArea = new LinkArea(0, 0),
                                     LinkColor = Color.FromArgb(120, 180, 255),
                                     ActiveLinkColor = Laranja };
        status.LinkClicked += delegate
        {
            var url = status.Tag as string;
            if (url == null) return;
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
            catch (Exception error) { MessageBox.Show(this, error.Message, Text); }
        };
        p.Controls.Add(status);
        return status;
    }

    Button Instalavel(Panel p, int y, string pacote)
    {
        var botao = Botao(Lang.T("Instalar", "Install"), 450, y + 4, 110);
        botao.Visible = false;
        botao.Click += delegate
        {
            // Own window: the person sees the progress and answers winget.
            Abrir("cmd.exe", "/k winget install --id " + pacote + " --exact", null);
        };
        p.Controls.Add(botao);
        return botao;
    }

    Panel PaginaPersonalizar()
    {
        var p = Pagina(Lang.T("Personalizar", "Customize"), Lang.T("Você pode mudar o resto depois no "
                       + "Painel do Nyx (menu Iniciar ou área de trabalho).",
                       "You can change the rest later in the Nyx Panel "
                       + "(Start menu or desktop)."));
        pasta = Campo(p, Lang.T("Pasta de instalação", "Install folder"), 95, Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "Programs", "Nyx"), 460);
        var escolher = Botao(Lang.T("Escolher", "Browse"), 470, 115, 100);
        escolher.Click += delegate
        {
            using (var dialogo = new FolderBrowserDialog())
                if (dialogo.ShowDialog(this) == DialogResult.OK)
                    pasta.Text = Path.Combine(dialogo.SelectedPath, "Nyx");
        };
        p.Controls.Add(escolher);
        nome = Campo(p, Lang.T("Nome do assistente (fixo: você vai chamar com \"Olá Nyx\")",
                     "Assistant name (fixed: you will call it with \"Hi Nyx\")"), 170,
                     "Nyx", 300);
        nome.ReadOnly = true;                       // the name is always Nyx
        nome.TabStop = false;
        tratamento = Campo(p, Lang.T("Como você quer ser chamado (deixe vazio para nenhum)",
                           "How you want to be addressed (leave empty for none)"), 235,
                           Lang.T("senhor", "sir"), 300);
        comoSoa = new TextBox();                    // no longer asked: not added to the page

        p.Controls.Add(Rotulo(Lang.T("Modelo de IA (dá para trocar depois no Painel)",
                       "AI model (you can change it later in the Panel)"), 0, 292, 580, 20));
        motor = Theme.Combo(0, 314, 300, Lang.T("Claude (padrão)", "Claude (default)"), "NVIDIA Nemotron 3.5 Super");
        chaveRotulo = Rotulo(Lang.T("Sua chave da NVIDIA", "Your NVIDIA key"), 310, 292, 260, 20);
        chaveRotulo.Visible = false;
        chaveNvidia = Theme.Input(310, 315, 260, true);
        chaveNvidia.Visible = false;
        if (Telas.UsesNvidia()) motor.SelectedIndex = 1;      // an update keeps the earlier choice
        motor.SelectedIndexChanged += delegate { MostrarNvidia(); };
        p.Controls.AddRange(new Control[] { motor, chaveRotulo, chaveNvidia });
        MostrarNvidia();
        return p;
    }

    bool UsaNvidia() { return motor.SelectedIndex == 1; }

    void MostrarNvidia()
    {
        chaveRotulo.Visible = chaveNvidia.Visible = UsaNvidia();
    }

    static string ArquivoDoMotor() { return Path.Combine(Telas.DataDir, "ai_engine.json"); }

    Panel PaginaComponentes()
    {
        var p = Pagina(Lang.T("Conectores", "Connectors"), Lang.T("Conectores ligam o assistente a outros programas. "
                       + "Marque os que quiser; o assistente de voz é sempre instalado.",
                       "Connectors link the assistant to other programs. Tick the ones you "
                       + "want; the voice assistant is always installed."));
        obscura = Caixa(Lang.T("Conector Obscura: lê páginas da web (recomendado)", "Obscura connector: reads web pages (recommended)"), 100, true);
        celular = Caixa(Lang.T("Conector Celular (scrcpy): controla um Android pela rede", "Phone connector (scrcpy): controls an Android over the network"), 135, false);
        // Downloads nothing: uses the Chrome and Playwright the assistant already has.
        mensagens = Caixa(Lang.T("Conector Mensagens: WhatsApp, Teams, Facebook e Gmail", "Messaging connector: WhatsApp, Teams, Facebook and Gmail"),
                          170, false);
        mcps = Caixa(Lang.T("Usar o Obscura também no Claude Code do terminal", "Also use Obscura in Claude Code in the terminal"), 205, false);
        iniciar = Caixa(Lang.T("Iniciar o assistente junto com o Windows", "Start the assistant with Windows"), 240, true);
        p.Controls.AddRange(new Control[] { obscura, celular, mensagens, mcps, iniciar });
        p.Controls.Add(Rotulo(Lang.T("Quer outros conectores? Depois da instalação você pode "
            + "adicionar qualquer conector MCP que quiser, no último passo ou "
            + "pelo Painel do Nyx.", "Want other connectors? After the installation you can add "
            + "any MCP connector you like, in the last step or in the Nyx Panel."), 0, 370, 570, 44, Laranja));
        return p;
    }

    Panel PaginaInstalacao()
    {
        var p = Pagina(Lang.T("Instalação", "Installation"), Lang.T("Pode levar vários minutos por causa dos downloads. "
                       + "Não feche a janela.", "It can take several minutes because of the downloads. "
                       + "Do not close the window."));
        situacaoInstalacao = Rotulo(Lang.T("Clique em Instalar para começar.", "Click Install to start."), 0, 92, 580, 22);
        progresso = new ProgressBar { Bounds = new Rectangle(0, 118, 575, 14) };
        registro = new TextBox { Bounds = new Rectangle(0, 142, 575, 325), Multiline = true,
                                 ReadOnly = true, ScrollBars = ScrollBars.Vertical,
                                 BackColor = Painel, ForeColor = Suave,
                                 BorderStyle = BorderStyle.FixedSingle,
                                 Font = new Font("Consolas", 8.5f) };
        p.Controls.AddRange(new Control[] { situacaoInstalacao, progresso, registro });
        return p;
    }

    Panel PaginaConcluir()
    {
        var p = Pagina(Lang.T("Concluir", "Finish"), Lang.T("Faça os passos abaixo na ordem. Depois, eles ficam no "
                       + "Painel do Nyx. Dica: digite \"nyx\" no menu Iniciar do Windows para abrir "
                       + "o Painel (há também um atalho na área de trabalho).",
                       "Do the steps below in order. Afterwards they live in the Nyx Panel. "
                       + "Tip: type \"nyx\" in the Windows Start menu to open the Panel "
                       + "(there is also a desktop shortcut)."));
        Acao(p, 100, Lang.T("1. Entrar na conta", "1. Sign in"), Lang.T("Conecte o Claude Code à sua conta. Com a NVIDIA, pule.",
             "Connect Claude Code to your account. With NVIDIA, skip it."),
             delegate { Abrir("cmd.exe", "/k claude", Destino()); });
        botaoSenha = Acao(p, 100 + PassoConcluir, Lang.T("2. Criar senha", "2. Create password"),
             Lang.T("Digite a senha só nessa janela. Nunca em um chat.", "Type the password only in that window. Never in a chat."),
             delegate { Telas.Open(this, "senha", Destino()); });
        botaoCelular = Acao(p, 100 + 2 * PassoConcluir, Lang.T("3. Parear celular", "3. Pair phone"),
             Lang.T("No celular: Opções do desenvolvedor > Depuração por Wi-Fi.", "On the phone: Developer options > Wireless debugging."),
             delegate { Telas.Open(this, "celular", Destino()); });
        explicaCelular = (Label)p.Controls[p.Controls.Count - 1];
        botaoMensagens = Acao(p, 100 + 3 * PassoConcluir, Lang.T("4. Conectar mensagens", "4. Connect messaging"),
             Lang.T("Ligue WhatsApp, Teams, Facebook ou Gmail na janela que abrir.", "Turn on WhatsApp, Teams, Facebook or Gmail in the window that opens."),
             delegate { Telas.Open(this, "mensagens", Destino()); });
        explicaMensagens = (Label)p.Controls[p.Controls.Count - 1];
        botaoInicio = Acao(p, 100 + 4 * PassoConcluir, Lang.T("5. Iniciar agora", "5. Start now"), "",
             delegate { IniciarAgora(); });
        explicaInicio = (Label)p.Controls[p.Controls.Count - 1];
        Acao(p, 100 + 5 * PassoConcluir, Lang.T("Faça a Nyx te conhecer", "Let Nyx get to know you"),
             Lang.T("Opcional: ela faz perguntas por voz sobre você (gostos, trabalho, como quer ser "
             + "chamado). Precisa do passo 1 feito.", "Optional: she asks you questions by voice (tastes, work, how you want to be "
             + "addressed). Needs step 1 done."),
             delegate { ConhecerAgora(); });
        explicaConhecer = (Label)p.Controls[p.Controls.Count - 1];
        Acao(p, 100 + 6 * PassoConcluir, Lang.T("Adicionar conectores", "Add connectors"),
             Lang.T("Opcional: ligue qualquer conector MCP.", "Optional: turn on any MCP connector."),
             delegate { Telas.Open(this, "conectores", Destino()); });
        Acao(p, 100 + 7 * PassoConcluir, Lang.T("Abrir a pasta", "Open the folder"), Lang.T("Documentação e scripts.", "Documentation and scripts."),
             delegate { Abrir("explorer.exe", "\"" + Destino() + "\"", null); });
        return p;
    }

    // Opens the voice interview: the assistant speaks and asks about the user.
    void ConhecerAgora()
    {
        bool ok;
        AtualizarPath();
        var mensagem = Telas.StartInterview(Destino(), out ok);
        explicaConhecer.ForeColor = ok ? Theme.Success : Theme.Error;
        explicaConhecer.Text = (ok ? "✓ " : "✗ ") + mensagem;
    }

    // Starts the assistant and only shows "iniciado" (green) after seeing the process running.
    void IniciarAgora()
    {
        var chamado = Lang.T("Olá ", "Hi ") + nome.Text.Trim();
        botaoInicio.Enabled = false;
        explicaInicio.ForeColor = Laranja;
        explicaInicio.Text = Lang.T("Iniciando o Nyx... aguarde alguns segundos.", "Starting Nyx... wait a few seconds.");
        AtualizarPath();
        Telas.StartAssistant(Destino());
        int tentativas = 0;
        var relogio = new Timer { Interval = 1500 };
        relogio.Tick += delegate
        {
            tentativas++;
            bool rodando = Telas.IsRunning();
            if (!rodando && tentativas < 8) return;
            relogio.Dispose();
            botaoInicio.Enabled = true;
            if (rodando)
            {
                botaoInicio.BackColor = Theme.Success;
                botaoInicio.ForeColor = Fundo;
                botaoInicio.Text = Lang.T("✓ Nyx iniciado", "✓ Nyx started");
                explicaInicio.ForeColor = Theme.Success;
                explicaInicio.Font = new Font(explicaInicio.Font, FontStyle.Bold);
                explicaInicio.Text = Lang.T("✓ Pronto! O Nyx está rodando e escutando. Já pode falar \"",
                                            "✓ Done! Nyx is running and listening. You can say \"")
                                     + chamado + "\".";
            }
            else
            {
                explicaInicio.ForeColor = Theme.Error;
                explicaInicio.Text = Lang.T("✗ Não consegui iniciar. Abra o Painel do Nyx e tente de novo.", "✗ Could not start. Open the Nyx Panel and try again.");
            }
        };
        relogio.Start();
    }

    // Spacing between the buttons of the Finish page: 8 buttons of 34 px fit in the 475 panel.
    const int PassoConcluir = 46;

    // Optional step: appears only if checked; the following ones move up so the numbering has no gap.
    static void Posicionar(Button botao, Label explica, bool visivel, string titulo,
                           ref int topo, ref int numero)
    {
        botao.Visible = visivel;
        explica.Visible = visivel;
        if (!visivel) return;
        topo += PassoConcluir;
        numero++;
        botao.Top = topo;
        explica.Top = topo + 8;
        botao.Text = numero + ". " + titulo;
    }

    Button Acao(Panel p, int y, string titulo, string explicacao, EventHandler aoClicar)
    {
        var botao = Botao(titulo, 0, y, 170);
        botao.Click += aoClicar;
        p.Controls.Add(botao);
        p.Controls.Add(Rotulo(explicacao, 185, y + 8, 390, 40, Suave));
        return botao;
    }

    // ---------- navigation ----------

    void Mostrar(int numero)
    {
        atual = numero;
        for (int i = 0; i < paginas.Count; i++)
        {
            paginas[i].Visible = i == numero;
            etapas[i].ForeColor = i == numero ? Laranja : Suave;
            etapas[i].Font = new Font(Font, i == numero ? FontStyle.Bold : FontStyle.Regular);
        }
        Atualizar();
        if (numero == 1) { var ignorada = Conferir(); }
        if (numero == 6)
        {
            explicaInicio.Text = Lang.T("Depois diga \"Olá ", "Then say \"Hi ") + nome.Text.Trim() + "\".";
            explicaInicio.ForeColor = Suave;
            explicaInicio.Font = Font;
            explicaConhecer.ForeColor = Suave;
            int topo = botaoSenha.Top, passo = 2;
            Posicionar(botaoCelular, explicaCelular, celular.Checked, Lang.T("Parear celular", "Pair phone"),
                       ref topo, ref passo);
            Posicionar(botaoMensagens, explicaMensagens, mensagens.Checked, Lang.T("Conectar mensagens", "Connect messaging"),
                       ref topo, ref passo);
            Posicionar(botaoInicio, explicaInicio, true, Lang.T("Iniciar agora", "Start now"), ref topo, ref passo);
        }
    }

    void Atualizar()
    {
        if (avancar == null) return;
        // Escondido em vez de desativado: o texto desativado some no fundo escuro.
        voltar.Visible = atual > 0 && atual < 5 && !instalando && !instalado;
        avancar.Text = atual == 4 && !instalado ? Lang.T("Instalar", "Install")
                       : atual == 5 ? Lang.T("Fechar", "Close") : Lang.T("Avançar", "Next");
        avancar.Enabled = !instalando
            && (atual != 0 || aceito.Checked)
            && (atual != 1 || (temPython && temClaude));
        cancelar.Visible = atual < 5;
    }

    async void Avancar()
    {
        if (atual == 2 && !ValidarCampos()) return;
        if (atual == 4 && !instalado) { await Instalar(); return; }
        if (atual == 5) { Close(); return; }
        Mostrar(atual + 1);
    }

    bool ValidarCampos()
    {
        string problema = null;
        if (!Regex.IsMatch(tratamento.Text.Trim(), @"^(\p{L}+( \p{L}+){0,3})?$"))
            problema = Lang.T("Tratamento: use só letras, em até quatro palavras.", "Form of address: letters only, up to four words.");
        else if (UsaNvidia() && chaveNvidia.Text.Trim().Length == 0 && !Telas.UsesNvidia())
            problema = Lang.T("Informe a sua chave da NVIDIA ou escolha o Claude.",
                              "Enter your NVIDIA key or choose Claude.");
        else if (UsaNvidia() && chaveNvidia.Text.Trim().Length > 0
                 && !Regex.IsMatch(chaveNvidia.Text.Trim(), @"^[\x21-\x7e]{20,200}$"))
            problema = Lang.T("A chave da NVIDIA parece incompleta: copie de novo, sem espaços.",
                              "The NVIDIA key looks incomplete: copy it again, without spaces.");
        else problema = ProblemaDaPasta();
        if (problema == null) return true;
        MessageBox.Show(this, problema, Text, MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
        return false;
    }

    string ProblemaDaPasta()
    {
        try
        {
            var destino = Destino();
            if (!Path.IsPathRooted(pasta.Text.Trim())) return Lang.T("Informe o caminho completo.", "Enter the full path.");
            if (destino.IndexOfAny(new[] { '"', '%', '&' }) >= 0)
                return Lang.T("A pasta não pode ter aspas, % ou &.", "The folder cannot contain quotes, % or &.");
            // Only updates a previous installation; never writes over something else.
            if (Directory.Exists(destino)
                && Directory.GetFileSystemEntries(destino).Length > 0
                && !File.Exists(Path.Combine(destino, @"assistente\nyx.py")))
                return Lang.T("A pasta já tem outros arquivos. Escolha uma pasta vazia ou nova.", "The folder already has other files. Choose an empty or new folder.");
            return null;
        }
        catch (Exception erro) { return Lang.T("Pasta inválida: ", "Invalid folder: ") + erro.Message; }
    }

    string Destino() { return Path.GetFullPath(pasta.Text.Trim()).TrimEnd('\\'); }
    string Assistentes() { return Path.Combine(Destino(), "assistente"); }

    // ---------- requisitos ----------

    static void AtualizarPath()
    {
        // Programs installed just now only show up in the PATH saved in the registry.
        var maquina = Environment.GetEnvironmentVariable("Path",
                                                         EnvironmentVariableTarget.Machine);
        var usuario = Environment.GetEnvironmentVariable("Path",
                                                         EnvironmentVariableTarget.User);
        Environment.SetEnvironmentVariable("Path", maquina + ";" + usuario);
    }

    static Task<bool> Responde(string programa, string argumentos)
    {
        return Task.Run(() =>
        {
            try
            {
                var inicio = new ProcessStartInfo(programa, argumentos)
                { UseShellExecute = false, CreateNoWindow = true,
                  RedirectStandardOutput = true, RedirectStandardError = true };
                using (var processo = Process.Start(inicio))
                {
                    processo.OutputDataReceived += delegate { };
                    processo.ErrorDataReceived += delegate { };
                    processo.BeginOutputReadLine();
                    processo.BeginErrorReadLine();
                    if (!processo.WaitForExit(60000)) { processo.Kill(); return false; }
                    return processo.ExitCode == 0;
                }
            }
            catch (Exception) { return false; }
        });
    }

    async Task Conferir()
    {
        AtualizarPath();
        temWinget = await Responde("cmd.exe", "/c where winget");
        temPython = await Responde("cmd.exe", "/c py -3.12 -c \"print(1)\"");
        temClaude = await Responde("cmd.exe", "/c where claude");
        bool temChrome = false;
        foreach (var base_ in new[] { "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA",
                                      "ProgramW6432" })
        {
            var raiz = Environment.GetEnvironmentVariable(base_);
            if (raiz != null && File.Exists(Path.Combine(raiz,
                    @"Google\Chrome\Application\chrome.exe"))) temChrome = true;
        }
        Marcar(situacaoWinget, null, temWinget, Lang.T("disponível", "available"), WingetHelp);
        Marcar(situacaoPython, botaoPython, temPython, Lang.T("instalado", "installed"), PythonHelp);
        Marcar(situacaoClaude, botaoClaude, temClaude, Lang.T("instalado", "installed"), ClaudeHelp);
        Marcar(situacaoChrome, botaoChrome, temChrome, Lang.T("instalado", "installed"), ChromeHelp);
        Atualizar();
    }

    // Official install guides: shown as a short clickable link when something is missing.
    static string WingetHelp { get { return "https://learn.microsoft.com/" + Lang.T("pt-br", "en-us") + "/windows/package-manager/winget/"; } }
    const string PythonHelp = "https://docs.python.org/3.12/using/windows.html";
    static string ClaudeHelp { get { return "https://code.claude.com/docs/" + Lang.T("pt", "en") + "/setup"; } }
    static string ChromeHelp { get { return "https://support.google.com/chrome/answer/95346?hl=" + Lang.T("pt-BR", "en"); } }

    static string ShortLink(string url)
    {
        var uri = new Uri(url);
        var host = uri.Host.StartsWith("www.") ? uri.Host.Substring(4) : uri.Host;
        var segments = uri.AbsolutePath.Trim('/').Split('/');
        var last = segments[segments.Length - 1];
        return segments.Length > 2 ? host + "/…/" + last : host + uri.AbsolutePath.TrimEnd('/');
    }

    void Marcar(Label rotulo, Button botao, bool ok, string sim, string helpUrl)
    {
        var link = rotulo as LinkLabel;
        if (ok)
        {
            rotulo.Text = "✓ " + sim;
            if (link != null) { link.LinkArea = new LinkArea(0, 0); link.Tag = null; }
        }
        else
        {
            var prefix = Lang.T("✗ não encontrado. Como instalar: ", "✗ not found. How to install: ");
            var shortLink = ShortLink(helpUrl);
            rotulo.Text = prefix + shortLink;
            if (link != null)
            {
                link.LinkArea = new LinkArea(prefix.Length, shortLink.Length);
                link.Tag = helpUrl;
            }
        }
        rotulo.ForeColor = ok ? Color.FromArgb(110, 214, 140) : Laranja;
        if (botao != null) botao.Visible = !ok && temWinget;
    }

    // ---------- installation ----------

    List<Passo> Passos()
    {
        var destino = Destino();
        Func<string, string, string> script = (arquivo, extras) =>
            "-NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(destino, arquivo)
            + "\"" + extras;
        var lista = new List<Passo>();
        lista.Add(new Passo { Nome = Lang.T("Assistente de voz e modelos", "Voice assistant and models"), Programa = "powershell.exe",
            Argumentos = script(@"scripts\install.ps1",
                " -Nome \"Nyx\" -Tratamento \""
                + (tratamento.Text.Trim().Length == 0 ? "-" : tratamento.Text.Trim())
                + "\" -Idioma " + Lang.Current) });
        // With Claude there is only something to write when an earlier choice exists.
        if (UsaNvidia() || File.Exists(ArquivoDoMotor()))
            lista.Add(new Passo { Nome = Lang.T("Modelo de IA", "AI model"),
                Programa = Path.Combine(destino, @"assistente\venv\Scripts\python.exe"),
                Argumentos = "\"" + Path.Combine(destino, @"assistente\ai_engine.py") + "\" --install",
                Entrada = new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(
                    new Dictionary<string, object> {
                        { "engine", UsaNvidia() ? "nvidia" : "claude" },
                        { "key", UsaNvidia() ? chaveNvidia.Text.Trim() : "" } }) });
        if (obscura.Checked)
            lista.Add(new Passo { Nome = "Obscura", Programa = "powershell.exe",
                Argumentos = script(@"scripts\install-obscura.ps1", "") });
        if (celular.Checked)
            lista.Add(new Passo { Nome = Lang.T("scrcpy (celular)", "scrcpy (phone)"), Programa = "winget.exe",
                Argumentos = "install --id Genymobile.scrcpy --exact --disable-interactivity "
                    + "--accept-source-agreements --accept-package-agreements",
                JaFeito = () => Responde("winget.exe",
                    "list --id Genymobile.scrcpy --exact --accept-source-agreements").Result });
        if (mcps.Checked)
            lista.Add(new Passo { Nome = Lang.T("MCPs do Claude Code", "Claude Code MCPs"), Programa = "powershell.exe",
                Argumentos = script(@"scripts\install-mcps.ps1", "") });
        if (iniciar.Checked)
            lista.Add(new Passo { Nome = Lang.T("Início junto com o Windows", "Start with Windows"),
                Programa = Path.Combine(destino, @"assistente\venv\Scripts\python.exe"),
                Argumentos = "\"" + Path.Combine(destino, @"assistente\nyx.py")
                    + "\" --instalar" });
        return lista;
    }

    async Task Instalar()
    {
        var problema = ProblemaDaPasta();
        if (problema != null) { MessageBox.Show(this, problema, Text); return; }
        instalando = true;
        cancelado = false;
        Atualizar();
        registro.Clear();
        try
        {
            AtualizarPath();
            situacaoInstalacao.Text = Lang.T("Copiando os arquivos...", "Copying files...");
            Extrair(Destino());
            Anotar(InstallControlPanel(Destino()));
            var passos = Passos();
            progresso.Maximum = passos.Count;
            progresso.Value = 0;
            foreach (var passo in passos)
            {
                situacaoInstalacao.Text = passo.Nome + "...";
                Anotar("=== " + passo.Nome + " ===");
                if (passo.JaFeito != null && await Task.Run(passo.JaFeito))
                    Anotar(Lang.T("Já instalado.", "Already installed."));
                else
                {
                    int codigo = await Executar(passo);
                    if (cancelado) throw new OperationCanceledException();
                    if (codigo != 0)
                        throw new Exception(passo.Nome + Lang.T(" falhou (código ", " failed (code ") + codigo + ").");
                }
                progresso.Value++;
            }
            instalado = true;
            situacaoInstalacao.Text = Lang.T("Instalação concluída. Clique em Avançar.", "Installation complete. Click Next.");
        }
        catch (OperationCanceledException)
        {
            situacaoInstalacao.Text = Lang.T("Instalação cancelada.", "Installation cancelled.");
        }
        catch (Exception erro)
        {
            Anotar(erro.Message);
            situacaoInstalacao.Text = Lang.T("Algo falhou. Veja o registro, corrija e clique em "
                                      + "Instalar de novo.", "Something failed. Check the log, fix it and click Install again.");
        }
        finally
        {
            instalando = false;
            try { File.WriteAllText(Path.Combine(Destino(), "install.log"),
                                    registro.Text, Encoding.UTF8); }
            catch (Exception) { }
            Atualizar();
        }
    }

    static void Extrair(string destino)
    {
        var recurso = Assembly.GetExecutingAssembly()
                              .GetManifestResourceStream("projeto.zip");
        if (recurso == null) throw new Exception(Lang.T("O instalador está incompleto.", "The installer is incomplete."));
        var raiz = destino + Path.DirectorySeparatorChar;
        using (var zip = new ZipArchive(recurso, ZipArchiveMode.Read))
            foreach (var item in zip.Entries)
            {
                var caminho = Path.GetFullPath(Path.Combine(destino, item.FullName));
                if (!caminho.StartsWith(raiz, StringComparison.OrdinalIgnoreCase))
                    throw new Exception(Lang.T("Arquivo fora da pasta: ", "File outside the folder: ") + item.FullName);
                Directory.CreateDirectory(Path.GetDirectoryName(caminho));
                item.ExtractToFile(caminho, true);
            }
    }

    // Copies the embedded control panel next to the project and adds a Start menu
    // shortcut "Nyx". Returns a line for the log; never fails the installation.
    public static string InstallControlPanel(string destination)
    {
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Nyx-Panel.exe");
        if (resource == null) return Lang.T("Painel do Nyx: não incluído neste instalador.", "Nyx Panel: not included in this installer.");
        try
        {
            var exe = Path.Combine(destination, "Nyx-Panel.exe");
            using (resource)
            using (var file = File.Create(exe))
                resource.CopyTo(file);
            InstallCompanion(destination, "Nyx-Face.exe");
            InstallCompanion(destination, "Nyx-Draw.exe");
            // Start menu folder "Nyx" with one shortcut per task, plus "Nyx" on the desktop.
            var folder = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.Programs), "Nyx");
            Directory.CreateDirectory(folder);
            var oldShortcut = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.Programs), "Nyx.lnk");
            if (File.Exists(oldShortcut)) File.Delete(oldShortcut);   // replaced by the folder
            // name (pt), name (en), arguments, description (pt), description (en)
            string[][] items =
            {
                new[] { "Painel do Nyx", "Nyx Panel", "", "Configurações, mensagens, celular e início", "Settings, messaging, phone and startup" },
                new[] { "Iniciar o Nyx", "Start Nyx", "--tela iniciar", "Liga o assistente agora", "Starts the assistant now" },
                new[] { "Conectar mensagens", "Connect messaging", "--tela mensagens", "WhatsApp, Teams, Facebook e Gmail", "WhatsApp, Teams, Facebook and Gmail" },
                new[] { "Parear celular", "Pair phone", "--tela celular", "Parear e espelhar um Android", "Pair and mirror an Android phone" },
                new[] { "Outro ponto de entrada", "Another entry point", "--tela call", "Converse com a Nyx por outro aparelho", "Talk to Nyx from another device" },
                new[] { "Criar senha falada", "Create spoken password", "--tela senha", "Senha para ações sensíveis", "Password for sensitive actions" },
                new[] { "Tratamento", "Form of address", "--tela nome", "Como o Nyx te chama", "How Nyx addresses you" },
                new[] { "Adicionar conectores", "Add connectors", "--tela conectores", "Conectores MCP extras", "Extra MCP connectors" },
            };
            foreach (var item in items)
            {
                // The shortcut of the other language (from an earlier install) goes away.
                var other = Path.Combine(folder, item[Lang.En ? 0 : 1] + ".lnk");
                if (File.Exists(other)) File.Delete(other);
                MakeShortcut(Path.Combine(folder, item[Lang.En ? 1 : 0] + ".lnk"), exe, item[2],
                             destination, item[Lang.En ? 4 : 3]);
            }
            MakeShortcut(Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.DesktopDirectory), "Nyx.lnk"), exe, "", destination,
                Lang.T("Painel do Nyx", "Nyx Panel"));
            return Lang.T("Painel do Nyx instalado. Atalhos: área de trabalho (Nyx) e menu Iniciar > Nyx.",
                          "Nyx Panel installed. Shortcuts: desktop (Nyx) and Start menu > Nyx.");
        }
        catch (Exception error)
        {
            return Lang.T("Painel do Nyx não foi instalado (", "Nyx Panel was not installed (") + error.Message + "). "
                   + Lang.T("Feche o painel, se estiver aberto, e instale de novo.", "Close the panel if it is open and install again.");
        }
    }

    // The animated face (nyx.py starts it) and the screen drawing tool. One may be running
    // from an earlier install: then the copy fails and the old one keeps working.
    static void InstallCompanion(string destination, string name)
    {
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if (resource == null) return;
        try
        {
            using (resource)
            using (var file = File.Create(Path.Combine(destination, name)))
                resource.CopyTo(file);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    static void MakeShortcut(string file, string target, string arguments, string workingDir,
                             string description)
    {
        var shellType = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(shellType);
        try
        {
            object link = shellType.InvokeMember("CreateShortcut",
                BindingFlags.InvokeMethod, null, shell, new object[] { file });
            var linkType = link.GetType();
            Action<string, object> set = (property, value) => linkType.InvokeMember(
                property, BindingFlags.SetProperty, null, link, new[] { value });
            set("TargetPath", target);
            set("Arguments", arguments);
            set("WorkingDirectory", workingDir);
            set("Description", description);
            set("IconLocation", target + ",0");
            linkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, link, null);
            Marshal.FinalReleaseComObject(link);
        }
        finally { Marshal.FinalReleaseComObject(shell); }
    }

    Task<int> Executar(Passo passo)
    {
        return Task.Run(() =>
        {
            var inicio = new ProcessStartInfo(passo.Programa, passo.Argumentos)
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                RedirectStandardInput = true,
                // wsl.exe writes UTF-8 when WSL_UTF8 is set.
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            inicio.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            inicio.EnvironmentVariables["WSL_UTF8"] = "1";
            using (var processo = new Process { StartInfo = inicio })
            {
                processo.OutputDataReceived += (s, e) => Anotar(e.Data);
                processo.ErrorDataReceived += (s, e) => Anotar(e.Data);
                processo.Start();
                emExecucao = processo;
                if (passo.Entrada != null) processo.StandardInput.Write(passo.Entrada);
                processo.StandardInput.Close();    // no step may sit waiting for a key
                processo.BeginOutputReadLine();
                processo.BeginErrorReadLine();
                processo.WaitForExit();
                emExecucao = null;
                return processo.ExitCode;
            }
        });
    }

    void Anotar(string linha)
    {
        if (linha == null || IsDisposed) return;
        if (InvokeRequired) { BeginInvoke(new Action<string>(Anotar), linha); return; }
        registro.AppendText(linha + "\r\n");
    }

    void Abrir(string programa, string argumentos, string pastaDeTrabalho)
    {
        try
        {
            AtualizarPath();
            var inicio = new ProcessStartInfo(programa, argumentos) { UseShellExecute = false };
            if (pastaDeTrabalho != null) inicio.WorkingDirectory = pastaDeTrabalho;
            Process.Start(inicio);
        }
        catch (Exception erro) { MessageBox.Show(this, erro.Message, Text); }
    }

    void AoFechar(object origem, FormClosingEventArgs e)
    {
        if (!instalando) return;
        var resposta = MessageBox.Show(this, Lang.T("A instalação está em andamento. Interromper?", "The installation is in progress. Stop it?"),
                                       Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
        e.Cancel = true;          // the window closes later, when the step finishes
        if (resposta != DialogResult.Yes) return;
        cancelado = true;
        var processo = emExecucao;
        try
        {
            if (processo != null)
                Process.Start(new ProcessStartInfo("taskkill.exe",
                    "/T /F /PID " + processo.Id)
                    { UseShellExecute = false, CreateNoWindow = true });
        }
        catch (Exception) { }
    }

    // ---------- testes ----------

    public bool Ensaiar(string destino, string nomeTeste, string tratamentoTeste)
    {
        MoveToSecondary();
        Show();
        pasta.Text = destino;
        nome.Text = nomeTeste;
        tratamento.Text = tratamentoTeste;
        obscura.Checked = celular.Checked = mensagens.Checked = false;
        mcps.Checked = iniciar.Checked = false;
        if (!ValidarCampos()) return false;
        Mostrar(4);
        var tarefa = Instalar();
        while (!tarefa.IsCompleted)
        {
            Application.DoEvents();
            System.Threading.Thread.Sleep(50);
        }
        Application.DoEvents();          // writes the last lines of the log
        File.WriteAllText(Path.Combine(Destino(), "install.log"), registro.Text,
                          Encoding.UTF8);
        bool certo = instalado;
        Close();
        return certo;
    }

    // Test windows go to the secondary monitor, when there is one, to stay off the main screen.
    void MoveToSecondary()
    {
        foreach (var screen in Screen.AllScreens)
            if (!screen.Primary)
            {
                StartPosition = FormStartPosition.Manual;
                Location = new Point(screen.WorkingArea.Left + 40, screen.WorkingArea.Top + 40);
                return;
            }
    }

    public void Capturar(string saida)
    {
        Directory.CreateDirectory(saida);
        MoveToSecondary();
        Show();
        for (int i = 0; i < paginas.Count; i++)
        {
            Mostrar(i);
            var limite = DateTime.Now.AddSeconds(i == 1 ? 8 : 1);
            while (DateTime.Now < limite)
            {
                Application.DoEvents();
                System.Threading.Thread.Sleep(30);
            }
            using (var imagem = new Bitmap(Width, Height))
            {
                DrawToBitmap(imagem, new Rectangle(0, 0, Width, Height));
                imagem.Save(Path.Combine(saida, "tela-" + (i + 1) + ".png"), ImageFormat.Png);
            }
        }
        Close();
    }
}

// First window: asks the language of the installer and of the installed assistant.
// The choice defaults to the language of Windows. Closing the window keeps that default.
static class LanguageChooser
{
    public static string Ask()
    {
        string chosen = Lang.Windows;
        using (var form = new Form())
        {
            Theme.ApplyWindow(form, "Nyx");
            form.ClientSize = new Size(420, 250);
            var logo = new PictureBox { Bounds = new Rectangle(150, 14, 120, 120),
                                        SizeMode = PictureBoxSizeMode.Zoom };
            var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png");
            if (resource != null) logo.Image = Image.FromStream(resource);
            form.Controls.Add(logo);
            var title = Theme.Label("Language / Idioma", 0, 140, 420, 26, Theme.Text);
            title.TextAlign = ContentAlignment.MiddleCenter;
            title.Font = new Font("Segoe UI", 12f, FontStyle.Bold);
            form.Controls.Add(title);
            var english = Theme.Button("English", 40, 184, 160);
            var portuguese = Theme.Button("Português (Brasil)", 220, 184, 160);
            (Lang.Windows == "pt" ? portuguese : english).BackColor = Theme.Accent;
            (Lang.Windows == "pt" ? portuguese : english).ForeColor = Theme.Background;
            english.Click += delegate { chosen = "en"; form.Close(); };
            portuguese.Click += delegate { chosen = "pt"; form.Close(); };
            form.Controls.AddRange(new Control[] { english, portuguese });
            form.AcceptButton = Lang.Windows == "pt" ? portuguese : english;
            form.ShowDialog();
        }
        return chosen;
    }
}
