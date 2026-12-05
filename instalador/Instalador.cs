// Instalador passo a passo do Nyx (.NET Framework 4.x, C# 5).
// Compile com instalador\build.ps1. Os arquivos do projeto vão dentro do .exe.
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

[assembly: AssemblyTitle("Instalador do Nyx")]
[assembly: AssemblyProduct("Nyx")]
[assembly: AssemblyVersion("1.5.0.0")]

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
        // --atalhos <pasta>: only copies the panel and recreates the shortcuts (repair/tests).
        if (args.Length >= 2 && args[0] == "--atalhos")
        {
            Directory.CreateDirectory(args[1]);
            var result = Assistente.InstallControlPanel(Path.GetFullPath(args[1]));
            if (Array.IndexOf(args, "--silencioso") < 0)
                MessageBox.Show(result, "Nyx", MessageBoxButtons.OK);
            return result.StartsWith("Painel do Nyx instalado") ? 0 : 1;
        }
        var janela = new Assistente();
        if (args.Length == 2 && args[0] == "--capturar")
        {
            janela.Capturar(args[1]);      // só desenha as telas; não instala nada
            return 0;
        }
        if (args.Length == 4 && args[0] == "--ensaio")
            // Para testes: instala só o assistente, sem componentes nem início automático.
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
}

class Assistente : Form
{
    const string Distro = "Ubuntu-22.04";
    static readonly Color Fundo = Theme.Background;      // shared with the control panel
    static readonly Color Painel = Theme.Panel;
    static readonly Color Texto = Theme.Text;
    static readonly Color Suave = Theme.Muted;
    static readonly Color Laranja = Theme.Accent;
    static readonly string[] Titulos = { "Boas-vindas", "Requisitos", "Personalizar",
                                         "Voz", "Conectores", "Instalação", "Concluir" };

    readonly List<Panel> paginas = new List<Panel>();
    readonly List<Label> etapas = new List<Label>();
    Button voltar, avancar, cancelar;
    int atual;
    bool instalando, instalado, cancelado;
    Process emExecucao;

    TextBox pasta, nome, tratamento, comoSoa, registro;
    RadioButton vozKokoro, vozMicrosoft, vozMista;
    CheckBox aceito, obscura, celular, mensagens, firecrawl, mcps, iniciar;
    Label situacaoPython, situacaoClaude, situacaoChrome, situacaoWinget, situacaoFirecrawl,
          situacaoInstalacao, explicaCelular, explicaMensagens, explicaInicio, explicaConhecer;
    Button botaoPython, botaoClaude, botaoChrome, botaoSenha, botaoCelular, botaoMensagens,
           botaoInicio;
    ProgressBar progresso;
    bool temPython, temClaude, temWinget;

    public Assistente()
    {
        SuspendLayout();
        Theme.ApplyWindow(this, "Instalação do Nyx");

        MontarLateral();
        paginas.Add(PaginaBoasVindas());
        paginas.Add(PaginaRequisitos());
        paginas.Add(PaginaPersonalizar());
        paginas.Add(PaginaVoz());
        paginas.Add(PaginaComponentes());
        paginas.Add(PaginaInstalacao());
        paginas.Add(PaginaConcluir());
        foreach (var p in paginas) Controls.Add(p);

        voltar = Botao("Voltar", 520, 508, 100);
        avancar = Botao("Avançar", 628, 508, 100);
        cancelar = Botao("Cancelar", 736, 508, 100);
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
        var p = Pagina("Nyx", "Assistente de voz em português que controla este PC, o "
                       + "navegador e, se você quiser, um celular Android.");
        p.Controls.Add(Rotulo(
            "Este instalador vai:\r\n\r\n"
            + "   •  conferir e instalar os programas necessários;\r\n"
            + "   •  perguntar o nome do assistente e como chamar você;\r\n"
            + "   •  baixar os modelos de voz (cerca de 2 GB, mais as bibliotecas);\r\n"
            + "   •  deixar você escolher a voz falada: local (Kokoro), Microsoft ou mista;\r\n"
            + "   •  guiar o login, a senha falada, o celular e as mensagens.\r\n\r\n"
            + "Antes de continuar:\r\n\r\n"
            + "   •  o assistente executa comandos no seu computador;\r\n"
            + "   •  o texto dos pedidos e as telas lidas vão para a Anthropic;\r\n"
            + "   •  nas vozes Microsoft e mista, o texto das respostas faladas vai para a "
            + "Microsoft\r\n      (a voz Kokoro roda só no seu PC);\r\n"
            + "   •  é preciso uma conta com acesso ao Claude Code.", 0, 92, 580, 290));
        aceito = Caixa("Li e quero continuar", 390, false);
        aceito.CheckedChanged += delegate { Atualizar(); };
        p.Controls.Add(aceito);
        return p;
    }

    Panel PaginaRequisitos()
    {
        var p = Pagina("Requisitos", "Os botões instalam pelo winget, o gerenciador de "
                       + "pacotes do Windows. Pode aparecer um pedido de permissão.");
        situacaoWinget = Linha(p, "winget", 100);
        situacaoPython = Linha(p, "Python 3.12 (obrigatório)", 160);
        situacaoClaude = Linha(p, "Claude Code (obrigatório)", 220);
        situacaoChrome = Linha(p, "Google Chrome (navegador do assistente)", 280);
        botaoPython = Instalavel(p, 160, "Python.Python.3.12");
        botaoClaude = Instalavel(p, 220, "Anthropic.ClaudeCode");
        botaoChrome = Instalavel(p, 280, "Google.Chrome");
        var conferir = Botao("Conferir de novo", 0, 350, 160);
        conferir.Click += async delegate { await Conferir(); };
        p.Controls.Add(conferir);
        return p;
    }

    Label Linha(Panel p, string titulo, int y)
    {
        p.Controls.Add(Rotulo(titulo, 0, y, 400, 20));
        // A LinkLabel so a missing requirement can point to its install guide.
        var status = new LinkLabel { Text = "conferindo...", ForeColor = Suave,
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
        var botao = Botao("Instalar", 450, y + 4, 110);
        botao.Visible = false;
        botao.Click += delegate
        {
            // Janela própria: a pessoa vê o progresso e responde ao winget.
            Abrir("cmd.exe", "/k winget install --id " + pacote + " --exact", null);
        };
        p.Controls.Add(botao);
        return botao;
    }

    Panel PaginaPersonalizar()
    {
        var p = Pagina("Personalizar", "Você pode mudar tudo depois no "
                       + "Painel do Nyx (menu Iniciar ou área de trabalho).");
        pasta = Campo(p, "Pasta de instalação", 95, Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "Programs", "Nyx"), 460);
        var escolher = Botao("Escolher", 470, 115, 100);
        escolher.Click += delegate
        {
            using (var dialogo = new FolderBrowserDialog())
                if (dialogo.ShowDialog(this) == DialogResult.OK)
                    pasta.Text = Path.Combine(dialogo.SelectedPath, "Nyx");
        };
        p.Controls.Add(escolher);
        nome = Campo(p, "Nome do assistente (você vai chamar com \"Olá <nome>\")", 170,
                     "Nyx", 300);
        tratamento = Campo(p, "Como você quer ser chamado (deixe vazio para nenhum)", 235,
                           "senhor", 300);
        comoSoa = Campo(p, "Como o nome soa em português (só se ele não for reconhecido)",
                        300, "", 300);
        p.Controls.Add(Rotulo("Exemplo: nomes estrangeiros podem não ser reconhecidos. "
            + "Escreva palavras comuns parecidas, separadas por vírgula.", 0, 355, 560, 44,
            Suave));
        return p;
    }

    Panel PaginaVoz()
    {
        var p = Pagina("Voz", "Escolha como o assistente fala. Você pode trocar quando quiser, "
                       + "no Painel do Nyx (Nome, tratamento e voz).");
        vozKokoro = Radio("Kokoro (local) — recomendada", 100, true);
        p.Controls.Add(vozKokoro);
        p.Controls.Add(Rotulo("Roda no seu PC: sem internet e sem enviar o texto a ninguém. Baixa "
            + "mais cerca de 350 MB. O português tem um leve sotaque americano.",
            24, 128, 550, 44, Suave));
        vozMicrosoft = Radio("Microsoft (online)", 190, false);
        p.Controls.Add(vozMicrosoft);
        p.Controls.Add(Rotulo("Português mais natural, mas precisa de internet e envia o texto das "
            + "respostas faladas para a Microsoft.", 24, 218, 550, 44, Suave));
        vozMista = Radio("Mista", 280, false);
        p.Controls.Add(vozMista);
        p.Controls.Add(Rotulo("Português na voz da Microsoft e inglês na Kokoro (local). Baixa a "
            + "Kokoro também.", 24, 308, 550, 44, Suave));
        p.Controls.Add(Rotulo("Se a Kokoro não estiver instalada ou falhar, o Nyx usa a voz da "
            + "Microsoft sozinho.", 0, 380, 575, 44, Laranja));
        return p;
    }

    RadioButton Radio(string texto, int y, bool marcado)
    {
        return new RadioButton { Text = texto, Bounds = new Rectangle(0, y, 575, 26),
                                 Checked = marcado, ForeColor = Texto,
                                 Font = new Font("Segoe UI", 10.5f, FontStyle.Bold) };
    }

    string VozEscolhida
    {
        get { return vozMicrosoft.Checked ? "microsoft" : vozMista.Checked ? "mista" : "kokoro"; }
    }

    Panel PaginaComponentes()
    {
        var p = Pagina("Conectores", "Conectores ligam o assistente a outros programas. "
                       + "Marque os que quiser; o assistente de voz é sempre instalado.");
        obscura = Caixa("Conector Obscura: lê páginas da web (recomendado)", 100, true);
        celular = Caixa("Conector Celular (scrcpy): controla um Android pela rede", 135, false);
        // Não baixa nada: usa o Chrome e o Playwright que o assistente já tem.
        mensagens = Caixa("Conector Mensagens: WhatsApp, Teams, Facebook e Gmail",
                          170, false);
        firecrawl = Caixa("Conector Firecrawl: pesquisa na web (avançado)", 205, false);
        situacaoFirecrawl = Rotulo("Exige WSL com " + Distro + " e Docker já instalados.",
                                   20, 231, 560, 40, Suave);
        mcps = Caixa("Usar Obscura e Firecrawl também no Claude Code do terminal", 280, false);
        iniciar = Caixa("Iniciar o assistente junto com o Windows", 315, true);
        firecrawl.CheckedChanged += async delegate { await ConferirFirecrawl(); };
        p.Controls.AddRange(new Control[] { obscura, celular, mensagens, firecrawl,
                                            situacaoFirecrawl, mcps, iniciar });
        p.Controls.Add(Rotulo("Quer outros conectores? Depois da instalação você pode "
            + "adicionar qualquer conector MCP que quiser, no último passo ou "
            + "pelo Painel do Nyx.", 0, 370, 570, 44, Laranja));
        return p;
    }

    Panel PaginaInstalacao()
    {
        var p = Pagina("Instalação", "Pode levar vários minutos por causa dos downloads. "
                       + "Não feche a janela.");
        situacaoInstalacao = Rotulo("Clique em Instalar para começar.", 0, 92, 580, 22);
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
        var p = Pagina("Concluir", "Faça os passos abaixo na ordem. Depois, eles ficam no "
                       + "Painel do Nyx. Dica: digite \"nyx\" no menu Iniciar do Windows para abrir "
                       + "o Painel (há também um atalho na área de trabalho).");
        Acao(p, 100, "1. Entrar na conta", "Conecte o Claude Code à sua conta.",
             delegate { Abrir("cmd.exe", "/k claude", Destino()); });
        botaoSenha = Acao(p, 100 + PassoConcluir, "2. Criar senha",
             "Digite a senha só nessa janela. Nunca em um chat.",
             delegate { Telas.Open(this, "senha", Destino()); });
        botaoCelular = Acao(p, 100 + 2 * PassoConcluir, "3. Parear celular",
             "No celular: Opções do desenvolvedor > Depuração por Wi-Fi.",
             delegate { Telas.Open(this, "celular", Destino()); });
        explicaCelular = (Label)p.Controls[p.Controls.Count - 1];
        botaoMensagens = Acao(p, 100 + 3 * PassoConcluir, "4. Conectar mensagens",
             "Ligue WhatsApp, Teams, Facebook ou Gmail na janela que abrir.",
             delegate { Telas.Open(this, "mensagens", Destino()); });
        explicaMensagens = (Label)p.Controls[p.Controls.Count - 1];
        botaoInicio = Acao(p, 100 + 4 * PassoConcluir, "5. Iniciar agora", "",
             delegate { IniciarAgora(); });
        explicaInicio = (Label)p.Controls[p.Controls.Count - 1];
        Acao(p, 100 + 5 * PassoConcluir, "Faça a Nyx te conhecer",
             "Opcional: ela faz perguntas por voz sobre você (gostos, trabalho, como quer ser "
             + "chamado). Precisa do passo 1 feito.",
             delegate { ConhecerAgora(); });
        explicaConhecer = (Label)p.Controls[p.Controls.Count - 1];
        Acao(p, 100 + 6 * PassoConcluir, "Adicionar conectores",
             "Opcional: ligue qualquer conector MCP.",
             delegate { Telas.Open(this, "conectores", Destino()); });
        Acao(p, 100 + 7 * PassoConcluir, "Abrir a pasta", "Guia, documentação e scripts.",
             delegate { Abrir("explorer.exe", "\"" + Destino() + "\"", null); });
        return p;
    }

    // Abre a entrevista por voz: a assistente fala e pergunta sobre o usuário.
    void ConhecerAgora()
    {
        bool ok;
        AtualizarPath();
        var mensagem = Telas.StartInterview(Destino(), out ok);
        explicaConhecer.ForeColor = ok ? Theme.Success : Theme.Error;
        explicaConhecer.Text = (ok ? "✓ " : "✗ ") + mensagem;
    }

    // Liga o assistente e só mostra "iniciado" (verde) depois de ver o processo rodando.
    void IniciarAgora()
    {
        var chamado = "Olá " + nome.Text.Trim();
        botaoInicio.Enabled = false;
        explicaInicio.ForeColor = Laranja;
        explicaInicio.Text = "Iniciando o Nyx... aguarde alguns segundos.";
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
                botaoInicio.Text = "✓ Nyx iniciado";
                explicaInicio.ForeColor = Theme.Success;
                explicaInicio.Font = new Font(explicaInicio.Font, FontStyle.Bold);
                explicaInicio.Text = "✓ Pronto! O Nyx está rodando e escutando. Já pode falar \""
                                     + chamado + "\".";
            }
            else
            {
                explicaInicio.ForeColor = Theme.Error;
                explicaInicio.Text = "✗ Não consegui iniciar. Abra o Painel do Nyx e tente de novo.";
            }
        };
        relogio.Start();
    }

    // Distância entre os botões da página Concluir: 8 botões de 34 px cabem no painel de 475.
    const int PassoConcluir = 46;

    // Passo opcional: aparece só se marcado; os seguintes sobem e a numeração não tem buraco.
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

    // ---------- navegação ----------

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
            explicaInicio.Text = "Depois diga \"Olá " + nome.Text.Trim() + "\".";
            explicaInicio.ForeColor = Suave;
            explicaInicio.Font = Font;
            explicaConhecer.ForeColor = Suave;
            int topo = botaoSenha.Top, passo = 2;
            Posicionar(botaoCelular, explicaCelular, celular.Checked, "Parear celular",
                       ref topo, ref passo);
            Posicionar(botaoMensagens, explicaMensagens, mensagens.Checked, "Conectar mensagens",
                       ref topo, ref passo);
            Posicionar(botaoInicio, explicaInicio, true, "Iniciar agora", ref topo, ref passo);
        }
    }

    void Atualizar()
    {
        if (avancar == null) return;
        // Escondido em vez de desativado: o texto desativado some no fundo escuro.
        voltar.Visible = atual > 0 && atual < 6 && !instalando && !instalado;
        avancar.Text = atual == 5 && !instalado ? "Instalar"
                       : atual == 6 ? "Fechar" : "Avançar";
        avancar.Enabled = !instalando
            && (atual != 0 || aceito.Checked)
            && (atual != 1 || (temPython && temClaude));
        cancelar.Visible = atual < 6;
    }

    async void Avancar()
    {
        if (atual == 2 && !ValidarCampos()) return;
        if (atual == 5 && !instalado) { await Instalar(); return; }
        if (atual == 6) { Close(); return; }
        Mostrar(atual + 1);
    }

    bool ValidarCampos()
    {
        string problema = null;
        if (!Regex.IsMatch(nome.Text.Trim(), @"^\p{L}{3,15}( \p{L}{2,15})?$"))
            problema = "Nome: use uma ou duas palavras, só com letras (mínimo de 3).";
        else if (!Regex.IsMatch(tratamento.Text.Trim(), @"^(\p{L}+( \p{L}+){0,3})?$"))
            problema = "Tratamento: use só letras, em até quatro palavras.";
        else if (!Regex.IsMatch(comoSoa.Text.Trim(), @"^[\p{L} ,]*$"))
            problema = "\"Como soa\": use só letras e vírgulas.";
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
            if (!Path.IsPathRooted(pasta.Text.Trim())) return "Informe o caminho completo.";
            if (destino.IndexOfAny(new[] { '"', '%', '&' }) >= 0)
                return "A pasta não pode ter aspas, % ou &.";
            // Só atualiza uma instalação anterior; nunca escreve por cima de outra coisa.
            if (Directory.Exists(destino)
                && Directory.GetFileSystemEntries(destino).Length > 0
                && !File.Exists(Path.Combine(destino, @"assistente\nyx.py")))
                return "A pasta já tem outros arquivos. Escolha uma pasta vazia ou nova.";
            return null;
        }
        catch (Exception erro) { return "Pasta inválida: " + erro.Message; }
    }

    string Destino() { return Path.GetFullPath(pasta.Text.Trim()).TrimEnd('\\'); }
    string Assistentes() { return Path.Combine(Destino(), "assistente"); }

    // ---------- requisitos ----------

    static void AtualizarPath()
    {
        // Programas instalados agora só aparecem no PATH gravado no registro.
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
        Marcar(situacaoWinget, null, temWinget, "disponível", WingetHelp);
        Marcar(situacaoPython, botaoPython, temPython, "instalado", PythonHelp);
        Marcar(situacaoClaude, botaoClaude, temClaude, "instalado", ClaudeHelp);
        Marcar(situacaoChrome, botaoChrome, temChrome, "instalado", ChromeHelp);
        Atualizar();
    }

    // Official install guides: shown as a short clickable link when something is missing.
    const string WingetHelp = "https://learn.microsoft.com/pt-br/windows/package-manager/winget/";
    const string PythonHelp = "https://docs.python.org/3.12/using/windows.html";
    const string ClaudeHelp = "https://code.claude.com/docs/pt/setup";
    const string ChromeHelp = "https://support.google.com/chrome/answer/95346?hl=pt-BR";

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
            var prefix = "✗ não encontrado. Como instalar: ";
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

    async Task ConferirFirecrawl()
    {
        if (!firecrawl.Checked) return;
        situacaoFirecrawl.Text = "Conferindo o WSL e o Docker...";
        bool ok = await Responde("wsl.exe", "-d " + Distro + " --exec docker compose version");
        situacaoFirecrawl.Text = ok ? "✓ WSL e Docker encontrados."
            : "✗ Não achei Docker no " + Distro + ". Instale-os e marque de novo.";
        if (!ok) firecrawl.Checked = false;
    }

    // ---------- instalação ----------

    List<Passo> Passos()
    {
        var destino = Destino();
        Func<string, string, string> script = (arquivo, extras) =>
            "-NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(destino, arquivo)
            + "\"" + extras;
        var lista = new List<Passo>();
        lista.Add(new Passo { Nome = "Assistente de voz e modelos", Programa = "powershell.exe",
            Argumentos = script(@"scripts\instalar.ps1",
                " -Nome \"" + nome.Text.Trim() + "\" -Tratamento \""
                + (tratamento.Text.Trim().Length == 0 ? "-" : tratamento.Text.Trim())
                + "\" -ComoSoa \"" + comoSoa.Text.Trim() + "\" -Voz \"" + VozEscolhida + "\"") });
        if (obscura.Checked)
            lista.Add(new Passo { Nome = "Obscura", Programa = "powershell.exe",
                Argumentos = script(@"scripts\instalar-obscura.ps1", "") });
        if (celular.Checked)
            lista.Add(new Passo { Nome = "scrcpy (celular)", Programa = "winget.exe",
                Argumentos = "install --id Genymobile.scrcpy --exact --disable-interactivity "
                    + "--accept-source-agreements --accept-package-agreements",
                JaFeito = () => Responde("winget.exe",
                    "list --id Genymobile.scrcpy --exact --accept-source-agreements").Result });
        if (firecrawl.Checked)
            lista.Add(new Passo { Nome = "Firecrawl", Programa = "wsl.exe",
                Argumentos = "-d " + Distro + " --cd \"" + Path.Combine(destino, "firecrawl")
                    + "\" --exec bash setup.sh" });
        if (mcps.Checked)
            lista.Add(new Passo { Nome = "MCPs do Claude Code", Programa = "powershell.exe",
                Argumentos = script(@"scripts\instalar-mcps.ps1", "") });
        if (iniciar.Checked)
            lista.Add(new Passo { Nome = "Início junto com o Windows",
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
            situacaoInstalacao.Text = "Copiando os arquivos...";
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
                    Anotar("Já instalado.");
                else
                {
                    int codigo = await Executar(passo);
                    if (cancelado) throw new OperationCanceledException();
                    if (codigo != 0)
                        throw new Exception(passo.Nome + " falhou (código " + codigo + ").");
                }
                progresso.Value++;
            }
            instalado = true;
            situacaoInstalacao.Text = "Instalação concluída. Clique em Avançar.";
        }
        catch (OperationCanceledException)
        {
            situacaoInstalacao.Text = "Instalação cancelada.";
        }
        catch (Exception erro)
        {
            Anotar(erro.Message);
            situacaoInstalacao.Text = "Algo falhou. Veja o registro, corrija e clique em "
                                      + "Instalar de novo.";
        }
        finally
        {
            instalando = false;
            try { File.WriteAllText(Path.Combine(Destino(), "instalacao.log"),
                                    registro.Text, Encoding.UTF8); }
            catch (Exception) { }
            Atualizar();
        }
    }

    static void Extrair(string destino)
    {
        var recurso = Assembly.GetExecutingAssembly()
                              .GetManifestResourceStream("projeto.zip");
        if (recurso == null) throw new Exception("O instalador está incompleto.");
        var raiz = destino + Path.DirectorySeparatorChar;
        using (var zip = new ZipArchive(recurso, ZipArchiveMode.Read))
            foreach (var item in zip.Entries)
            {
                var caminho = Path.GetFullPath(Path.Combine(destino, item.FullName));
                if (!caminho.StartsWith(raiz, StringComparison.OrdinalIgnoreCase))
                    throw new Exception("Arquivo fora da pasta: " + item.FullName);
                Directory.CreateDirectory(Path.GetDirectoryName(caminho));
                item.ExtractToFile(caminho, true);
            }
    }

    // Copies the embedded control panel next to the project and adds a Start menu
    // shortcut "Nyx". Returns a line for the log; never fails the installation.
    public static string InstallControlPanel(string destination)
    {
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Nyx-Painel.exe");
        if (resource == null) return "Painel do Nyx: não incluído neste instalador.";
        try
        {
            var exe = Path.Combine(destination, "Nyx-Painel.exe");
            using (resource)
            using (var file = File.Create(exe))
                resource.CopyTo(file);
            InstallFace(destination);
            // Start menu folder "Nyx" with one shortcut per task, plus "Nyx" on the desktop.
            var folder = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.Programs), "Nyx");
            Directory.CreateDirectory(folder);
            var oldShortcut = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.Programs), "Nyx.lnk");
            if (File.Exists(oldShortcut)) File.Delete(oldShortcut);   // replaced by the folder
            string[][] items =
            {
                new[] { "Painel do Nyx", "", "Configurações, mensagens, celular e início" },
                new[] { "Iniciar o Nyx", "--tela iniciar", "Liga o assistente agora" },
                new[] { "Conectar mensagens", "--tela mensagens", "WhatsApp, Teams, Facebook e Gmail" },
                new[] { "Parear celular", "--tela celular", "Parear e espelhar um Android" },
                new[] { "Criar senha falada", "--tela senha", "Senha para ações sensíveis" },
                new[] { "Nome e tratamento", "--tela nome", "Como o Nyx se chama e te chama" },
                new[] { "Adicionar conectores", "--tela conectores", "Conectores MCP extras" },
            };
            foreach (var item in items)
                MakeShortcut(Path.Combine(folder, item[0] + ".lnk"), exe, item[1], destination,
                             item[2]);
            MakeShortcut(Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.DesktopDirectory), "Nyx.lnk"), exe, "", destination,
                "Painel do Nyx");
            return "Painel do Nyx instalado. Atalhos: área de trabalho (Nyx) e menu Iniciar > Nyx.";
        }
        catch (Exception error)
        {
            return "Painel do Nyx não foi instalado (" + error.Message + "). "
                   + "Feche o painel, se estiver aberto, e instale de novo.";
        }
    }

    // The animated face that sits on the desktop (nyx.py starts it). It may be running
    // from an earlier install: then the copy fails and the old one keeps working.
    static void InstallFace(string destination)
    {
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Nyx-Carinha.exe");
        if (resource == null) return;
        try
        {
            using (resource)
            using (var file = File.Create(Path.Combine(destination, "Nyx-Carinha.exe")))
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
                // O wsl.exe escreve em UTF-8 quando WSL_UTF8 está definido.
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
                processo.StandardInput.Close();    // nenhum passo pode ficar esperando tecla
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
        var resposta = MessageBox.Show(this, "A instalação está em andamento. Interromper?",
                                       Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
        e.Cancel = true;          // a janela fecha depois, quando o passo terminar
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
        Show();
        pasta.Text = destino;
        nome.Text = nomeTeste;
        tratamento.Text = tratamentoTeste;
        obscura.Checked = celular.Checked = mensagens.Checked = firecrawl.Checked = false;
        mcps.Checked = iniciar.Checked = false;
        if (!ValidarCampos()) return false;
        Mostrar(5);
        var tarefa = Instalar();
        while (!tarefa.IsCompleted)
        {
            Application.DoEvents();
            System.Threading.Thread.Sleep(50);
        }
        Application.DoEvents();          // grava as últimas linhas do registro
        File.WriteAllText(Path.Combine(Destino(), "instalacao.log"), registro.Text,
                          Encoding.UTF8);
        bool certo = instalado;
        Close();
        return certo;
    }

    public void Capturar(string saida)
    {
        Directory.CreateDirectory(saida);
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
