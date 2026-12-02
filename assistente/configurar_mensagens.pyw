"""Conecta o WhatsApp, o Teams, o Facebook Messenger e o Gmail ao Nyx, numa janela simples.

Abra por configurar-mensagens.cmd (dois cliques). O login é feito por você na janela do
navegador (QR code, senha, código), e a senha de app do Gmail é digitada só aqui: ela fica
criptografada neste PC e nada disso passa pelo Claude.
O Nyx pode ficar ligado esperando o chamado: só uma conversa em andamento usa a sessão.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import asyncio
import queue
import webbrowser
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from mensageiros import SERVICOS, ErroConector, Navegador, criar_mensageiros, pasta_dados  # noqa: E402
from mensageiros.trava import TravaPerfil  # noqa: E402
import gmail  # noqa: E402

TITULO = "Mensagens e e-mail do Nyx"
NOMES = {"whatsapp": "WhatsApp", "teams": "Teams", "facebook": "Facebook Messenger",
         "gmail": "Gmail"}
ACCOUNTS = (*SERVICOS, "gmail")
APP_PASSWORDS_URL = "https://myaccount.google.com/apppasswords"
COMO_CONECTAR = {
    "whatsapp": "Vai abrir uma janela com um QR code. No celular: WhatsApp > Configurações (ou ⋮) > "
                "Dispositivos conectados > Conectar dispositivo, e aponte a câmera para o QR code.",
    "teams": "Vai abrir a página de login da Microsoft. Entre com sua conta e confirme o código, se pedir.",
    "facebook": "Vai abrir o login do Facebook. Entre com sua conta. Se pedir o PIN das conversas "
                "protegidas, digite também.",
}
MENSAGEM_TESTE = "Mensagem de teste do Nyx ✅"
CORES = {"logado": "#1a9e4b", "deslogado": "#c0392b", "recusado": "#c0392b", "outro": "#7f8c8d"}


def marca(servico):
    return pasta_dados() / "perfis" / f"{servico}.conectado"


async def _com(servico, acao):
    nav = Navegador()
    try:
        return await acao(criar_mensageiros(nav)[servico])
    finally:
        await nav.fechar()        # solta a sessão para o assistente


def _gmail_status():
    if not gmail.is_configured():
        return "deslogado"
    try:
        gmail.check_login(*gmail.load_credentials())
        return "logado"
    except gmail.GmailError:
        return "recusado"


async def op_status(servico):
    if servico == "gmail":
        return await asyncio.to_thread(_gmail_status)
    if not marca(servico).exists():   # nunca conectado: nem abre o navegador
        return "deslogado"
    return (await _com(servico, lambda m: m.status()))["estado"]


async def op_conectar(servico):
    return (await _com(servico, lambda m: m.login_interativo(timeout=300)))["estado"]


async def op_testar(servico, contato):
    if servico == "gmail":
        def send_test():
            recipient = contato or gmail.load_credentials()[0]   # empty: send to yourself
            gmail.Gmail().run_action("send", to=recipient, subject="Teste do Nyx",
                                     text=MENSAGEM_TESTE)
            return {"confirmado": True, "enviado_para": recipient}
        return await asyncio.to_thread(send_test)
    return await _com(servico, lambda m: m.enviar(contato, MENSAGEM_TESTE))


def op_desconectar(servico):
    if servico == "gmail":
        gmail.delete_credentials()
        return
    trava = TravaPerfil(pasta_dados() / "perfis" / f"{servico}.lock", servico)
    trava.adquirir()                  # recusa se uma conversa estiver usando
    try:
        marca(servico).unlink(missing_ok=True)
        perfil = pasta_dados() / "perfis" / servico
        shutil.rmtree(perfil, ignore_errors=True)
    finally:
        trava.soltar()
    if perfil.exists():
        raise ErroConector("Não consegui apagar tudo: termine a conversa com o Nyx e tente de novo.")


def mensagem_amigavel(erro):
    texto = str(erro)
    baixo = texto.lower()
    if isinstance(erro, gmail.GmailError):
        return texto
    if isinstance(erro, ErroConector):
        if "não está conectado" in baixo:
            return "Este serviço ainda não está conectado. Clique em Conectar primeiro."
        return texto
    if "closed" in baixo or "fechad" in baixo:
        return "A janela foi fechada antes de terminar."
    if "chrome" in baixo and ("not found" in baixo or "executable" in baixo or "distribution" in baixo):
        return "Não encontrei o Google Chrome. Instale o Chrome e tente de novo."
    return f"Algo deu errado:\n{texto[:400]}"


class App:
    def __init__(self, root):
        self.root = root
        self.fila = queue.Queue()
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.botoes = []
        self.linhas = {}

        root.title(TITULO)
        root.resizable(False, False)
        estilo = ttk.Style()
        estilo.configure("TButton", font=("Segoe UI", 10), padding=5)
        estilo.configure("Titulo.TLabel", font=("Segoe UI", 15, "bold"))
        estilo.configure("Grupo.TLabelframe.Label", font=("Segoe UI", 10, "bold"))

        f = ttk.Frame(root, padding=16)
        f.grid()
        ttk.Label(f, text=TITULO, style="Titulo.TLabel").grid(sticky="w")
        ttk.Label(f, text="Não converse com o Nyx enquanto usa esta janela.",
                  font=("Segoe UI", 9)).grid(sticky="w", pady=(0, 8))

        contas = ttk.LabelFrame(f, text=" Contas ", style="Grupo.TLabelframe", padding=10)
        contas.grid(sticky="ew")
        for n, servico in enumerate(ACCOUNTS):
            bolinha = tk.Label(contas, text="●", font=("Segoe UI", 13), fg=CORES["outro"])
            bolinha.grid(row=n, column=0, padx=(0, 4))
            ttk.Label(contas, text=NOMES[servico], width=18, font=("Segoe UI", 10)).grid(row=n, column=1, sticky="w")
            estado = ttk.Label(contas, text="verificando...", width=16, font=("Segoe UI", 9))
            estado.grid(row=n, column=2, sticky="w")
            conectar = ttk.Button(contas, text="Conectar", command=lambda s=servico: self.conectar(s))
            conectar.grid(row=n, column=3, padx=4, pady=2)
            sair = ttk.Button(contas, text="Desconectar", command=lambda s=servico: self.desconectar(s))
            sair.grid(row=n, column=4, pady=2)
            self.linhas[servico] = (bolinha, estado)
            self.botoes += [conectar, sair]

        teste = ttk.LabelFrame(f, text=" Testar ", style="Grupo.TLabelframe", padding=10)
        teste.grid(sticky="ew", pady=(10, 0))
        ttk.Label(teste, text="Serviço:").grid(row=0, column=0, sticky="w")
        self.servico_teste = ttk.Combobox(teste, state="readonly", width=20,
                                          values=[NOMES[s] for s in ACCOUNTS])
        self.servico_teste.current(0)
        self.servico_teste.grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(teste, text="Contato, grupo ou e-mail:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.contato = ttk.Entry(teste, width=32, font=("Segoe UI", 10))
        self.contato.grid(row=1, column=1, sticky="w", padx=4, pady=(6, 0))
        enviar = ttk.Button(teste, text="Enviar mensagem de teste", command=self.testar)
        enviar.grid(row=2, column=1, sticky="w", padx=4, pady=(8, 0))
        atualizar = ttk.Button(f, text="Atualizar", command=self.atualizar)
        atualizar.grid(sticky="e", pady=(10, 0))
        self.botoes += [enviar, atualizar]

        root.after(100, self._processar_fila)
        self.atualizar()

    # --- infraestrutura -------------------------------------------------------------
    def _rodar(self, coro, ao_terminar, servico=None, texto="trabalhando..."):
        for b in self.botoes:
            b.state(["disabled"])
        if servico:
            self._mostrar(servico, "outro", texto)
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        fut.add_done_callback(lambda f: self.fila.put((ao_terminar, servico, f)))

    def _processar_fila(self):
        while not self.fila.empty():
            ao_terminar, servico, fut = self.fila.get()
            for b in self.botoes:
                b.state(["!disabled"])
            erro = fut.exception()
            if erro is not None:
                if servico:
                    self._mostrar(servico, "outro", "não verificado")
                messagebox.showerror(TITULO, mensagem_amigavel(erro))
            else:
                ao_terminar(fut.result())
        self.root.after(100, self._processar_fila)

    def _mostrar(self, servico, chave, texto):
        bolinha, estado = self.linhas[servico]
        bolinha.configure(fg=CORES.get(chave, CORES["outro"]))
        estado.configure(text=texto)

    def _mostrar_estado(self, servico, est):
        textos = {"logado": "conectado", "deslogado": "não conectado", "precisa_pin": "pede o PIN",
                  "recusado": "senha recusada"}
        self._mostrar(servico, est if est in CORES else "outro", textos.get(est, est))

    # --- ações ----------------------------------------------------------------------
    def atualizar(self):
        async def todos():
            return [(s, await op_status(s)) for s in ACCOUNTS]

        def fim(resultados):
            for servico, est in resultados:
                self._mostrar_estado(servico, est)
        for s in ACCOUNTS:
            self._mostrar(s, "outro", "verificando...")
        self._rodar(todos(), fim)

    def conectar(self, servico):
        if servico == "gmail":
            GmailDialog(self)
            return
        if not messagebox.askokcancel(TITULO, COMO_CONECTAR[servico]):
            return

        def fim(est):
            self._mostrar_estado(servico, est)
            if est == "logado":
                messagebox.showinfo(TITULO, f"{NOMES[servico]} conectado.")
            else:
                messagebox.showwarning(TITULO, "Não terminou a tempo. Clique em Conectar de novo.")
        self._rodar(op_conectar(servico), fim, servico, "aguardando você...")

    def testar(self):
        servico = ACCOUNTS[self.servico_teste.current()]
        contato = self.contato.get().strip()
        if not contato and servico != "gmail":
            messagebox.showwarning(TITULO, "Digite o nome do contato ou grupo.")
            return
        destino = contato or "você mesmo"
        if not messagebox.askyesno(TITULO, f'Enviar "{MENSAGEM_TESTE}" para "{destino}" no {NOMES[servico]}?'):
            return

        def fim(r):
            self._mostrar_estado(servico, "logado")
            if r.get("confirmado"):
                messagebox.showinfo(TITULO, f'Mensagem enviada para "{r["enviado_para"]}".')
            else:
                messagebox.showwarning(TITULO, f'Enviei para "{r["enviado_para"]}", mas não vi a '
                                               "mensagem aparecer. Confira no aplicativo.")
        self._rodar(op_testar(servico, contato), fim, servico, "enviando...")

    def desconectar(self, servico):
        if not messagebox.askyesno(TITULO, f"Desconectar o {NOMES[servico]} deste computador?\n"
                                           "O assistente não vai mais ler nem enviar mensagens nele."):
            return
        try:
            op_desconectar(servico)
        except Exception as erro:
            messagebox.showerror(TITULO, mensagem_amigavel(erro))
            return
        self._mostrar_estado(servico, "deslogado")
        if servico == "whatsapp":
            messagebox.showinfo(TITULO, "Desconectado. Para terminar, no celular: WhatsApp > "
                                        "Dispositivos conectados > toque neste computador > Desconectar.")
        elif servico == "gmail":
            messagebox.showinfo(TITULO, "A senha de app foi apagada deste PC. Para revogá-la de vez, "
                                        "apague a senha \"Nyx\" em " + APP_PASSWORDS_URL)
        else:
            messagebox.showinfo(TITULO, "Desconectado deste computador.")


class GmailDialog(tk.Toplevel):
    """Asks for the address and app password. The password only lives here until saved."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Conectar o Gmail")
        self.resizable(False, False)
        self.transient(app.root)
        f = ttk.Frame(self, padding=16)
        f.grid()
        ttk.Label(f, justify="left", wraplength=430, font=("Segoe UI", 10), text=(
            "1. Sua conta Google precisa da verificação em duas etapas ligada.\n"
            "2. Abra a página de senhas de app, crie uma com o nome Nyx e copie as 16 letras.\n"
            "3. Cole abaixo. A senha fica criptografada só neste computador; o Nyx nunca a "
            "envia para o Claude. Use a senha de app, não a senha normal da conta."
        )).grid(sticky="w", columnspan=2)
        ttk.Button(f, text="Abrir a página de senhas de app",
                   command=lambda: webbrowser.open(APP_PASSWORDS_URL)).grid(sticky="w", pady=(8, 10),
                                                                        columnspan=2)
        ttk.Label(f, text="E-mail do Gmail:").grid(row=2, column=0, sticky="w")
        self.address = ttk.Entry(f, width=34, font=("Segoe UI", 10))
        self.address.grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Senha de app:").grid(row=3, column=0, sticky="w")
        self.password = ttk.Entry(f, width=34, font=("Segoe UI", 10), show="•")
        self.password.grid(row=3, column=1, sticky="w", pady=2)
        buttons = ttk.Frame(f)
        buttons.grid(row=4, column=1, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancelar", command=self.destroy).grid(row=0, column=0, padx=4)
        ttk.Button(buttons, text="Testar e salvar", command=self.save).grid(row=0, column=1)
        self.address.focus_set()
        self.grab_set()

    def save(self):
        address, password = self.address.get().strip(), self.password.get()
        self.password.delete(0, "end")   # remove it from the screen right away
        if not address or not password.strip():
            messagebox.showwarning(TITULO, "Preencha o e-mail e a senha de app.", parent=self)
            return
        self.destroy()

        def done(_):
            self.app._mostrar_estado("gmail", "logado")
            messagebox.showinfo(TITULO, "Gmail conectado.")
        self.app._rodar(asyncio.to_thread(gmail.save_credentials, address, password), done,
                        "gmail", "testando...")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
