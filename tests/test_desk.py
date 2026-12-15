"""Desk: resumo do dia com agenda e e-mails, sem LLM."""

from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest

from app import config
from app.skills import Contexto, Registro
from app.tools import ErroDeFerramenta, outlook

AGORA = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)


class Item:
    def __init__(self, id, assunto, quando, lido=False, classe=43):
        self.EntryID, self.Subject, self.Class = id, assunto, classe
        self.ReceivedTime = quando
        self.UnRead = not lido
        self.SenderName, self.SenderEmailAddress, self.SenderEmailType = "Ana", "a@x.com", "SMTP"
        self.Body, self.To = "texto", "eu@exemplo.com"
        self.Attachments = type("A", (), {"Count": 0})()


class Compromisso:
    def __init__(self, assunto, inicio, horas=1, local="", dia_inteiro=False):
        self.Subject, self.Location, self.AllDayEvent = assunto, local, dia_inteiro
        self.Start, self.End = inicio, inicio + timedelta(hours=horas)


class Itens:
    def __init__(self, itens):
        self.itens, self.filtro, self.IncludeRecurrences = list(itens), None, False
        self.posicao = 0

    def Sort(self, campo, decrescente=False):  # noqa: N802
        reverso = decrescente
        chave = "ReceivedTime" if "Received" in campo else "Start"
        self.itens.sort(key=lambda i: getattr(i, chave), reverse=reverso)

    def Restrict(self, filtro):  # noqa: N802
        self.filtro = filtro
        return self.itens

    def GetFirst(self):  # noqa: N802
        self.posicao = 0
        return self.GetNext()

    def GetNext(self):  # noqa: N802
        if self.posicao >= len(self.itens):
            return None
        self.posicao += 1
        return self.itens[self.posicao - 1]


class Conta:
    def __init__(self, emails, agenda):
        self.SmtpAddress = "eu@exemplo.com"
        self.entrada, self.agenda = Itens(emails), Itens(agenda)
        pastas = {6: self.entrada, 9: self.agenda}
        self.DeliveryStore = type(
            "Store",
            (),
            {
                "StoreID": "x",
                "GetDefaultFolder": lambda _, n: type("P", (), {"Items": pastas[n]})(),
            },
        )()


@pytest.fixture
def conta(monkeypatch):
    c = Conta(
        [
            Item("a", "Contrato", AGORA),
            Item("b", "Já lido", AGORA, lido=True),
            Item("c", "Convite", AGORA, classe=53),
        ],
        [
            Compromisso("Daily", AGORA.replace(hour=9), local="Meet"),
            Compromisso("Feriado", AGORA.replace(hour=0), 24, dia_inteiro=True),
        ],
    )

    @contextmanager
    def sessao():
        yield type("Outlook", (), {"Accounts": [c]})()

    monkeypatch.setattr(outlook, "_sessao", sessao)
    return c


def liberar(*contas):
    atual = config.padrao()
    atual.contas_liberadas = contas
    config.salvar(atual)


def test_bom_dia_junta_agenda_e_so_emails_nao_lidos_de_hoje(conta):
    liberar("eu@exemplo.com")
    registro, contexto = Registro(), Contexto()

    ok, texto = registro.executar("bom_dia", {}, contexto)

    assert ok
    assert texto.index("dia inteiro Feriado") < texto.index("09:00–10:00 Daily (Meet)")
    assert "Contrato" in texto and "Já lido" not in texto and "Convite" not in texto
    assert "(1)" in texto
    assert contexto.emails  # o número do e-mail serve para "ler e-mail 1"
    assert conta.agenda.IncludeRecurrences
    assert "[Start] <" in conta.agenda.filtro


def test_resultado_vai_marcado_como_externo(conta):
    liberar("eu@exemplo.com")

    ok, texto = Registro().para_modelo("bom_dia", "{}", Contexto())

    assert ok and "<conteudo_externo>" in texto


def test_sem_conta_liberada_nao_toca_no_outlook(monkeypatch):
    liberar()
    monkeypatch.setattr(outlook, "_sessao", lambda: pytest.fail("abriu o Outlook"))

    ok, texto = Registro().executar("bom_dia", {}, Contexto())

    assert ok and "AJUSTES" in texto and "Agenda" not in texto


def test_falha_numa_fonte_nao_derruba_a_outra(conta, monkeypatch):
    liberar("eu@exemplo.com")

    def quebrada():
        raise ErroDeFerramenta("Agenda fora do ar.")

    monkeypatch.setattr(outlook, "agenda", quebrada)

    ok, texto = Registro().executar("bom_dia", {}, Contexto())

    assert ok and "Agenda fora do ar." in texto and "Contrato" in texto


def test_agenda_vazia_e_caixa_vazia(conta):
    liberar("eu@exemplo.com")
    conta.agenda.itens.clear()
    conta.entrada.itens.clear()

    _, texto = Registro().executar("bom_dia", {}, Contexto())

    assert "nenhum compromisso hoje" in texto and "nenhum não lido hoje" in texto


@pytest.mark.parametrize("frase", ["bom dia", "Bom dia!", "bom dia, Orion", "resumo do dia"])
def test_comando_direto(frase):
    assert Registro().interpretar(frase) == ("bom_dia", {})


def test_bom_dia_no_meio_de_frase_nao_dispara():
    assert Registro().interpretar("bom dia, abre o bloco de notas") is None


# --- cartão na janela ---


class FalanteFalso:
    def __init__(self, fase):
        self.fase, self.ditas = fase, []

    def estado(self):
        return type("E", (), {"fase": self.fase, "mensagem": ""})()

    def falar(self, texto):
        self.ditas.append(texto)

    def parar(self):
        pass

    def desligar(self):
        pass


@pytest.fixture
def janela():
    from PySide6.QtWidgets import QApplication

    from app.janela import Janela

    QApplication.instance() or QApplication([])
    j = Janela()
    yield j
    j.close()


def esperar(condicao, segundos=3):
    import time

    from PySide6.QtWidgets import QApplication

    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        QApplication.processEvents()
        if condicao():
            return True
        time.sleep(0.01)
    return False


def test_primeira_do_dia_so_com_conta_e_uma_vez(conta):
    from datetime import date

    from app import desk

    ajustes = config.padrao()
    assert not desk.primeira_do_dia(ajustes)  # sem conta liberada
    ajustes.contas_liberadas = ("eu@exemplo.com",)
    assert desk.primeira_do_dia(ajustes, date(2026, 12, 15))
    desk.marcar_o_dia(ajustes, date(2026, 12, 15))
    assert not desk.primeira_do_dia(ajustes, date(2026, 12, 15))
    assert desk.primeira_do_dia(ajustes, date(2026, 12, 16))
    assert config.carregar().desk_ultimo_dia == "2026-12-15"  # sobrevive ao fechar o app


def test_data_invalida_no_arquivo_e_ignorada():
    dados = config.para_dados(config.padrao())
    dados["desk_ultimo_dia"] = "ontem"
    assert config.de_dados(dados).desk_ultimo_dia == ""


def test_janela_abre_o_desk_sozinha_e_nao_repete(conta, janela):
    liberar("eu@exemplo.com")
    janela.config.contas_liberadas = ("eu@exemplo.com",)

    janela.abrir_desk_do_dia()
    assert esperar(lambda: janela.cartao_do_desk.isVisibleTo(janela))
    assert "Contrato" in janela.cartao_do_desk.texto.text()
    assert janela.config.desk_ultimo_dia

    janela.cartao_do_desk.hide()
    janela.abrir_desk_do_dia()
    assert janela._desk is None and not janela.cartao_do_desk.isVisibleTo(janela)


def test_outlook_fora_nao_marca_o_dia(janela):
    liberar("eu@exemplo.com")
    janela.config.contas_liberadas = ("eu@exemplo.com",)  # o Outlook falso da conftest falha

    janela.abrir_desk_do_dia()
    assert esperar(lambda: janela._desk is None)

    assert janela.config.desk_ultimo_dia == ""


def test_ler_em_voz_alta_so_com_a_voz_pronta(janela):
    janela.cartao_do_desk.mostrar("Bom dia!\n• 09:00 Daily")

    janela.falante = FalanteFalso("desligada")
    janela.cartao_do_desk.botao_ler.click()
    assert janela.falante.ditas == []

    janela.falante = FalanteFalso("pronta")
    janela.cartao_do_desk.botao_ler.click()
    assert janela.falante.ditas == ["Bom dia!\n• 09:00 Daily"]


def test_comando_bom_dia_mostra_o_cartao(conta, janela):
    liberar("eu@exemplo.com")
    janela._ferramenta = "bom_dia"

    janela._ao_terminar_ferramenta(True, "Bom dia! resumo")

    assert janela.cartao_do_desk.isVisibleTo(janela)


def test_cartao_corta_resumo_longo_mas_le_o_inteiro(janela):
    texto = "\n".join(f"linha {n}" for n in range(30))

    janela.cartao_do_desk.mostrar(texto)

    assert "linha 29" not in janela.cartao_do_desk.texto.text()
    assert janela.cartao_do_desk._completo == texto


def test_tudo_fora_do_ar_e_falha_e_nao_resumo(monkeypatch):
    liberar("eu@exemplo.com")  # o Outlook falso da conftest falha

    ok, texto = Registro().executar("bom_dia", {}, Contexto())

    assert not ok and "Outlook" in texto
