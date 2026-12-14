"""E-mails (v2, fase 6): leitura e rascunhos num Outlook falso, só das contas liberadas."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config, dados
from app.configuracoes import ListaDeContas
from app.skills import Contexto, Registro, resumir_argumentos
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


class Novo:
    """Item em edição: guarda onde foi salvo e por qual conta."""

    def __init__(self, para="", assunto=""):
        self.To, self.CC, self.Subject, self.Body = para, "", assunto, ""
        self.BodyFormat = 2
        self.HTMLBody = "<html><body lang=pt>citado</body></html>"
        self.Parent = type("Pasta", (), {"EntryID": "rascunhos-do-padrao"})()
        self.salvo = False
        self.pasta = self.conta = None
        self._oleobj_ = self

    def Invoke(self, dispid, lcid, tipo, resultado, conta):  # noqa: N802
        self.conta = conta.SmtpAddress

    def Save(self):  # noqa: N802
        self.salvo = True

    def Move(self, pasta):  # noqa: N802
        self.pasta = pasta.EntryID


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
        return next(m for c in self.Accounts for m in c.mensagens if m.EntryID == id)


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
    assert (
        novo.salvo and novo.pasta == "rascunhos-Eu@Exemplo.com" and novo.conta == "Eu@Exemplo.com"
    )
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
