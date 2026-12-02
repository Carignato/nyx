"""Conecta o WhatsApp, o Teams e o Facebook Messenger ao Nyx, numa janela simples.

Abra por configurar-mensagens.cmd (dois cliques). O login é feito por você na janela do
navegador (QR code, senha, código): nada disso passa por este programa nem pelo Claude.
O Nyx pode ficar ligado esperando o chamado: só uma conversa em andamento usa a sessão.
"""
import asyncio
import queue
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

TITULO = "Mensagens do Nyx"
NOMES = {"whatsapp": "WhatsApp", "teams": "Teams", "facebook": "Facebook Messenger"}
COMO_CONECTAR = {
    "whatsapp": "Vai abrir uma janela com um QR code. No celular: WhatsApp > Configurações (ou ⋮) > "
                "Dispositivos conectados > Conectar dispositivo, e aponte a câmera para o QR code.",
    "teams": "Vai abrir a página de login da Microsoft. Entre com sua conta e confirme o código, se pedir.",
    "facebook": "Vai abrir o login do Facebook. Entre com sua conta. Se pedir o PIN das conversas "
                "protegidas, digite também.",
}
MENSAGEM_TESTE = "Mensagem de teste do Nyx ✅"
CORES = {"logado": "#1a9e4b", "deslogado": "#c0392b", "outro": "#7f8c8d"}


def marca(servico):
    return pasta_dados() / "perfis" / f"{servico}.conectado"


async def _com(servico, acao):
    nav = Navegador()
    try:
        return await acao(criar_mensageiros(nav)[servico])
    finally:
        await nav.fechar()        # solta a sessão para o assistente


async def op_status(servico):
    if not marca(servico).exists():   # nunca conectado: nem abre o navegador
        return "deslogado"
    return (await _com(servico, lambda m: m.status()))["estado"]


async def op_conectar(servico):
    return (await _com(servico, lambda m: m.login_interativo(timeout=300)))["estado"]


async def op_testar(servico, contato):
    return await _com(servico, lambda m: m.enviar(contato, MENSAGEM_TESTE))


def op_desconectar(servico):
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
        for n, servico in enumerate(SERVICOS):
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
                                          values=[NOMES[s] for s in SERVICOS])
        self.servico_teste.current(0)
        self.servico_teste.grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(teste, text="Contato ou grupo:").grid(row=1, column=0, sticky="w", pady=(6, 0))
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
        textos = {"logado": "conectado", "deslogado": "não conectado", "precisa_pin": "pede o PIN"}
        self._mostrar(servico, est if est in CORES else "outro", textos.get(est, est))

    # --- ações ----------------------------------------------------------------------
    def atualizar(self):
        async def todos():
            return [(s, await op_status(s)) for s in SERVICOS]

        def fim(resultados):
            for servico, est in resultados:
                self._mostrar_estado(servico, est)
        for s in SERVICOS:
            self._mostrar(s, "outro", "verificando...")
        self._rodar(todos(), fim)

    def conectar(self, servico):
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
        servico = SERVICOS[self.servico_teste.current()]
        contato = self.contato.get().strip()
        if not contato:
            messagebox.showwarning(TITULO, "Digite o nome do contato ou grupo.")
            return
        if not messagebox.askyesno(TITULO, f'Enviar "{MENSAGEM_TESTE}" para "{contato}" no {NOMES[servico]}?'):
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
        else:
            messagebox.showinfo(TITULO, "Desconectado deste computador.")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
