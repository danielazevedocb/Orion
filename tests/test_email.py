"""E-mails (v2, fase 6a): leitura num Outlook falso, só das contas liberadas."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config, dados
from app.configuracoes import ListaDeContas
from app.skills import Contexto, Registro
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
        pasta = type("Pasta", (), {})()
        pasta.Items = Itens(mensagens)
        self.DeliveryStore = type(
            "Store", (), {"StoreID": endereco, "GetDefaultFolder": lambda _, n: pasta}
        )()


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
