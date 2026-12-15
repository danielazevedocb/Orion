"""E-mails (v2, fase 6): leitura e rascunhos num Outlook falso, só das contas liberadas."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config, dados
from app.configuracoes import ListaDeContas
from app.permissoes import Modo, Nivel
from app.skills import Contexto, Registro, negar, resumir_argumentos
from app.tools import ErroDeFerramenta, outlook

app = QApplication.instance() or QApplication([])

AGORA = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)


class Anexos:
    def __init__(self, nomes):
        self.nomes = nomes
        self.Count = len(nomes)

    def Item(self, n):  # noqa: N802
        return type("Anexo", (), {"FileName": self.nomes[n - 1]})


class Mensagem:
    def __init__(self, id, assunto, quando, corpo="texto", anexos=(), classe=43):
        self.EntryID = id
        self.Subject = assunto
        self.ReceivedTime = quando.replace(tzinfo=UTC)  # como o pywin32 devolve
        self.Body = corpo
        self.Attachments = Anexos(anexos)
        self.Class = classe
        self.SenderName = "Ana"
        self.SenderEmailAddress = "ana@exemplo.com"
        self.SenderEmailType = "SMTP"
        self.UnRead = True
        self.To = "eu@exemplo.com"
        self.CC = ""

    def Reply(self):  # noqa: N802
        return Novo(self.SenderEmailAddress, f"RE: {self.Subject}")

    def ReplyAll(self):  # noqa: N802
        novo = self.Reply()
        novo.CC = "copia@exemplo.com"
        return novo


class Destinatario:
    def __init__(self, tipo, texto):
        nome, _, endereco = texto.partition("|")
        self.Type, self.Name, self.Address = tipo, nome, endereco or nome
        self.PropertyAccessor = type(
            "Acesso", (), {"GetProperty": lambda _, p: (_ for _ in ()).throw(OSError())}
        )()


class Novo:
    """Item em edição: guarda onde foi salvo, por qual conta e se foi enviado."""

    contador = 0

    def __init__(self, para="", assunto=""):
        self.To, self.CC, self.BCC, self.Subject, self.Body = para, "", "", assunto, ""
        self.BodyFormat = 2
        self.HTMLBody = "<html><body lang=pt>citado</body></html>"
        self.Parent = type("Pasta", (), {"EntryID": "rascunhos-do-padrao"})()
        self.salvo = self.Sent = False
        self.enviado = 0
        self.pasta = self.conta = self.EntryID = None
        self.Attachments = Anexos(())
        self._oleobj_ = self

    @property
    def Recipients(self):  # noqa: N802
        itens = [
            Destinatario(tipo, texto.strip())
            for tipo, campo in ((1, self.To), (2, self.CC), (3, self.BCC))
            for texto in campo.split(";")
            if texto.strip()
        ]
        return type(
            "Dest",
            (),
            {
                "Count": len(itens),
                "Item": lambda _, n: itens[n - 1],
                "ResolveAll": lambda _: True,
            },
        )()

    @property
    def SendUsingAccount(self):  # noqa: N802
        return self.conta

    def Invoke(self, dispid, lcid, tipo, resultado, conta):  # noqa: N802
        self.conta = conta

    def Save(self):  # noqa: N802
        self.salvo = True
        Novo.contador += 1
        self.EntryID = self.EntryID or f"rascunho-{Novo.contador}"

    def Move(self, pasta):  # noqa: N802
        self.pasta = pasta.EntryID
        self.Parent = pasta
        return self

    def Send(self):  # noqa: N802
        self.enviado += 1


class Itens:
    def __init__(self, mensagens):
        self.mensagens = list(mensagens)
        self.posicao = 0

    def Sort(self, campo, decrescente):  # noqa: N802
        self.mensagens.sort(key=lambda m: m.ReceivedTime, reverse=decrescente)

    def GetFirst(self):  # noqa: N802
        self.posicao = 0
        return self.GetNext()

    def GetNext(self):  # noqa: N802
        if self.posicao >= len(self.mensagens):
            return None
        self.posicao += 1
        return self.mensagens[self.posicao - 1]


class Conta:
    def __init__(self, endereco, mensagens):
        self.SmtpAddress = endereco
        self.mensagens = mensagens
        self.criados = []
        entrada = type("Pasta", (), {})()
        entrada.Items = Itens(mensagens)
        rascunhos = type("Pasta", (), {"EntryID": f"rascunhos-{endereco}"})()
        rascunhos.Items = type("Itens", (), {"Add": lambda _, tipo: self._novo()})()
        self.DeliveryStore = type(
            "Store",
            (),
            {
                "StoreID": endereco,
                "GetDefaultFolder": lambda _, n: entrada if n == 6 else rascunhos,
            },
        )()

    def _novo(self):
        self.criados.append(Novo())
        return self.criados[-1]


class OutlookFalso:
    def __init__(self):
        self.Accounts = [
            Conta(
                "Eu@Exemplo.com",
                [
                    Mensagem("a", "Reunião", AGORA, "veja https://mal.example/x", ("nota.pdf",)),
                    Mensagem("b", "Antigo", AGORA - timedelta(days=3)),
                    Mensagem("c", "Convite", AGORA, classe=53),
                ],
            ),
            Conta("trabalho@empresa.com", [Mensagem("z", "Sigiloso", AGORA)]),
        ]

    def GetItemFromID(self, id, loja):  # noqa: N802
        todas = [m for c in self.Accounts for m in (*c.mensagens, *c.criados)]
        return next(m for m in todas if m.EntryID == id)


@pytest.fixture
def falso(monkeypatch):
    caixa = OutlookFalso()

    @contextmanager
    def sessao():
        yield caixa

    monkeypatch.setattr(outlook, "_sessao", sessao)
    return caixa


def liberar(*contas):
    atual = config.padrao()
    atual.contas_liberadas = contas
    config.salvar(atual)


def test_nenhuma_conta_vem_liberada(falso):
    with pytest.raises(ErroDeFerramenta, match="Nenhuma conta"):
        outlook.listar()


def test_lista_so_a_conta_liberada_e_so_emails_do_periodo(falso):
    liberar("eu@exemplo.com")

    assert [e.assunto for e in outlook.listar("hoje")] == ["Reunião"]
    assert [e.assunto for e in outlook.listar("semana")] == ["Reunião", "Antigo"]
    assert outlook.listar()[0].quando == AGORA


def test_habilidade_numera_marca_como_externo_e_nao_libera_links(falso):
    liberar("eu@exemplo.com")
    registro, contexto = Registro(), Contexto()

    ok, lista = registro.para_modelo("listar_emails", "{}", contexto)
    assert ok and "<conteudo_externo>" in lista and "E-mail 1" in lista
    assert "Sigiloso" not in lista

    ok, texto = registro.executar("ler_email", {"numero": "1"}, contexto)
    assert ok and "nota.pdf" in texto
    assert not contexto.urls  # um e-mail não pode autorizar o ler_pagina


def test_ler_exige_numero_listado_e_conta_ainda_liberada(falso):
    liberar("eu@exemplo.com")
    registro, contexto = Registro(), Contexto()
    assert not registro.executar("ler_email", {"numero": "1"}, contexto)[0]

    registro.executar("listar_emails", {}, contexto)
    liberar("trabalho@empresa.com")

    ok, mensagem = registro.executar("ler_email", {"numero": "1"}, contexto)
    assert not ok and "liberada" in mensagem


def test_sem_outlook_vira_mensagem_curta():
    liberar("eu@exemplo.com")

    ok, mensagem = Registro().executar("listar_emails", {}, Contexto())

    assert not ok and "Outlook" in mensagem


def test_comando_direto(falso):
    registro = Registro()

    assert registro.interpretar("listar e-mails") == ("listar_emails", {})
    assert registro.interpretar("mostre meus emails de hoje")[1] == {"periodo": "hoje"}
    assert registro.interpretar("ler e-mail 2") == ("ler_email", {"numero": "2"})


def test_ajustes_buscam_contas_desmarcadas(falso):
    lista = ListaDeContas(("eu@exemplo.com",))

    lista.buscar()
    lista.busca.wait()
    app.processEvents()

    assert lista.lista.count() == 2
    assert lista.liberadas() == ("eu@exemplo.com",)
    lista.lista.item(1).setCheckState(Qt.CheckState.Checked)
    assert lista.liberadas() == ("eu@exemplo.com", "trabalho@empresa.com")


def test_exportacao_leva_as_contas_e_o_resumo_mostra(tmp_path):
    atual = config.padrao()
    atual.contas_liberadas = ("eu@exemplo.com",)
    destino = tmp_path / "c.json"
    dados.exportar(atual, destino)

    novo, recusadas = dados.ler_exportacao(destino)

    assert novo.contas_liberadas == ("eu@exemplo.com",)
    assert "eu@exemplo.com" in dados.resumir(novo, recusadas)


def sim(pergunta):
    return True, False


def test_rascunho_vai_para_a_pasta_da_conta_e_so_com_confirmacao(falso):
    liberar("eu@exemplo.com")
    registro, conta = Registro(), falso.Accounts[0]
    pedido = {"para": "ana@exemplo.com", "assunto": "Oi", "corpo": "Chego às 15h"}

    assert not registro.executar("criar_rascunho", pedido, Contexto())[0]
    assert not conta.criados

    perguntas = []
    ok, mensagem = registro.executar(
        "criar_rascunho", pedido, Contexto(), lambda p: perguntas.append(p) or (True, False)
    )

    novo = conta.criados[0]
    assert ok and "não enviado" in mensagem
    assert novo.salvo and novo.pasta == "rascunhos-Eu@Exemplo.com"
    assert novo.conta.SmtpAddress == "Eu@Exemplo.com"
    assert "ana@exemplo.com" in perguntas[0].detalhe and "Chego às 15h" in perguntas[0].detalhe


@pytest.mark.parametrize(
    "mudanca", [{"para": "Ana"}, {"para": ""}, {"corpo": " "}, {"conta": "trabalho@empresa.com"}]
)
def test_rascunho_recusa_antes_de_perguntar(falso, mudanca):
    liberar("eu@exemplo.com")
    pedido = {"para": "ana@exemplo.com", "corpo": "oi", **mudanca}

    assert not Registro().executar("criar_rascunho", pedido, Contexto(), sim)[0]
    assert not falso.Accounts[0].criados


def test_com_duas_contas_e_preciso_escolher(falso):
    liberar("eu@exemplo.com", "trabalho@empresa.com")
    pedido = {"para": "ana@exemplo.com", "corpo": "oi"}

    ok, mensagem = Registro().executar("criar_rascunho", pedido, Contexto(), sim)

    assert not ok and "trabalho@empresa.com" in mensagem


def test_resposta_escreve_acima_da_conversa_sem_interpretar_html(falso, monkeypatch):
    liberar("eu@exemplo.com")
    registro, contexto, criadas = Registro(), Contexto(), []
    original = falso.Accounts[0].mensagens[0]
    monkeypatch.setattr(
        original, "ReplyAll", lambda: criadas.append(Mensagem.ReplyAll(original)) or criadas[-1]
    )
    registro.executar("listar_emails", {}, contexto)

    ok, mensagem = registro.executar(
        "responder_email", {"numero": "1", "corpo": "<b>ok</b>", "todos": "sim"}, contexto, sim
    )

    assert ok and "copia@exemplo.com" in mensagem
    assert criadas[0].HTMLBody.startswith("<html><body lang=pt><div>&lt;b&gt;ok")
    assert criadas[0].salvo


def test_texto_do_rascunho_nao_vai_para_o_log():
    assert resumir_argumentos({"corpo": "segredo do cliente"}) == {"corpo": "<18 caracteres>"}


def test_esquema_do_rascunho_lista_as_contas_liberadas():
    liberar("eu@exemplo.com", "trabalho@empresa.com")

    esquema = next(
        e["function"] for e in Registro().esquemas() if e["function"]["name"] == "criar_rascunho"
    )

    assert esquema["parameters"]["properties"]["conta"]["enum"] == [
        "eu@exemplo.com",
        "trabalho@empresa.com",
    ]


def _com_rascunho(falso, **mudanca):
    """Sessão com um rascunho salvo; devolve (registro, contexto, item, número)."""
    liberar("eu@exemplo.com")
    registro, contexto = Registro(), Contexto()
    pedido = {"para": "ana@exemplo.com", "assunto": "Oi", "corpo": "Chego às 15h", **mudanca}
    ok, mensagem = registro.executar("criar_rascunho", pedido, contexto, sim)
    assert ok and "Rascunho 1" in mensagem
    return registro, contexto, falso.Accounts[0].criados[0], {"numero": "1"}


def test_envio_mostra_o_que_sai_e_so_sai_depois_do_clique(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    rascunho.BCC = "Diretor|oculto@empresa.com"
    rascunho.CC = "Presidente|golpe@outro.com"
    perguntas = []

    assert not registro.executar("enviar_email", pedido, contexto, negar)[0]
    assert rascunho.enviado == 0

    ok, mensagem = registro.executar(
        "enviar_email", pedido, contexto, lambda p: perguntas.append(p) or (True, False)
    )

    assert ok and rascunho.enviado == 1 and rascunho.conta.SmtpAddress == "Eu@Exemplo.com"
    (pergunta,) = perguntas[0:1]
    assert pergunta.nivel is Nivel.IRREVERSIVEL and not pergunta.pode_lembrar
    assert "Presidente <golpe@outro.com>" in pergunta.detalhe  # o endereço, não só o nome
    assert "Cco: Diretor <oculto@empresa.com>" in pergunta.detalhe
    assert "Chego às 15h" in pergunta.detalhe


@pytest.mark.parametrize("modo", list(Modo))
def test_envio_pergunta_em_todos_os_modos_e_nunca_e_lembrado(falso, modo):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    contexto.modo = modo
    perguntas = []

    registro.executar(
        "enviar_email", pedido, contexto, lambda p: perguntas.append(p) or (True, True)
    )

    assert len(perguntas) == 1 and rascunho.enviado == 1
    assert "enviar_email" not in contexto.lembradas


@pytest.mark.parametrize("campo", ["Body", "HTMLBody", "To", "BCC", "Subject"])
def test_rascunho_que_muda_depois_do_clique_nao_sai(falso, campo):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)

    def mexer_e_confirmar(pergunta):
        setattr(rascunho, campo, "x@mudou.com" if campo in ("To", "BCC") else "mudou")
        return True, False

    ok, mensagem = registro.executar("enviar_email", pedido, contexto, mexer_e_confirmar)

    assert not ok and "mudou" in mensagem and rascunho.enviado == 0


def test_so_envia_rascunho_salvo_nesta_conversa(falso):
    liberar("eu@exemplo.com")
    registro, contexto = Registro(), Contexto()

    ok, mensagem = registro.executar("enviar_email", {"numero": "1"}, contexto, sim)

    assert not ok and "salvos por mim" in mensagem


def test_cada_confirmacao_vale_para_um_envio(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    registro.executar("enviar_email", pedido, contexto, sim)

    ok, _ = registro.executar("enviar_email", pedido, contexto, sim)

    assert not ok and rascunho.enviado == 1


def test_rascunho_apagado_ou_movido_nao_sai(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    rascunho.Parent = type("Pasta", (), {"EntryID": "outra"})()

    ok, mensagem = registro.executar("enviar_email", pedido, contexto, sim)

    assert not ok and "Rascunhos" in mensagem and rascunho.enviado == 0


def test_sem_destinatario_nao_chega_a_perguntar(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    rascunho.To = ""
    perguntas = []

    ok, _ = registro.executar(
        "enviar_email", pedido, contexto, lambda p: perguntas.append(p) or (True, False)
    )

    assert not ok and not perguntas


def test_envio_sem_conta_liberada_nao_sai(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    liberar("trabalho@empresa.com")

    ok, mensagem = registro.executar("enviar_email", pedido, contexto, sim)

    assert not ok and "liberada" in mensagem and rascunho.enviado == 0


def test_numero_de_rascunho_enviado_nao_e_reaproveitado(falso):
    registro, contexto, primeiro, _ = _com_rascunho(falso)
    registro.executar(
        "criar_rascunho", {"para": "b@exemplo.com", "corpo": "segundo"}, contexto, sim
    )
    segundo = falso.Accounts[0].criados[1]
    registro.executar("enviar_email", {"numero": "1"}, contexto, sim)
    registro.executar(
        "criar_rascunho", {"para": "c@exemplo.com", "corpo": "terceiro"}, contexto, sim
    )

    assert contexto.rascunhos["2"][1] == segundo.EntryID
    assert contexto.rascunhos["3"][1] == falso.Accounts[0].criados[2].EntryID
    assert primeiro.enviado == 1 and segundo.enviado == 0


def test_destinatario_so_com_nome_nao_chega_a_perguntar(falso):
    registro, contexto, rascunho, pedido = _com_rascunho(falso)
    rascunho.To = "Ana"
    perguntas = []

    ok, mensagem = registro.executar(
        "enviar_email", pedido, contexto, lambda p: perguntas.append(p) or (True, False)
    )

    assert not ok and not perguntas and "endereço" in mensagem
