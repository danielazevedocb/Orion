"""Painel do calendário: conectar, próximos compromissos, falha e relógio."""

from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication

from app import config
from app.painel_calendario import LINHAS, PainelCalendario, linha, proximos
from app.tools import ErroDeFerramenta, outlook

app = QApplication.instance() or QApplication([])

AGORA = datetime(2026, 12, 15, 12, 0)


def c(assunto, hora, horas=1, local="", dia_inteiro=False):
    inicio = AGORA.replace(hour=hora)
    return outlook.Compromisso(
        "eu@exemplo.com", inicio, inicio + timedelta(hours=horas), assunto, local, dia_inteiro
    )


def liberar(*contas):
    atual = config.padrao()
    atual.contas_liberadas = contas
    config.salvar(atual)


def esperar(condicao, segundos=3):
    import time

    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        QApplication.processEvents()
        if condicao():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def painel():
    p = PainelCalendario()
    yield p
    p.fechar()


def test_proximos_tira_o_que_ja_terminou_e_mantem_em_andamento_e_dia_inteiro():
    itens = [
        c("Manhã", 9),
        c("Agora", 11, horas=2),
        c("Tarde", 15),
        c("Feriado", 0, horas=24, dia_inteiro=True),
    ]

    assert [x.assunto for x in proximos(itens, AGORA)] == ["Agora", "Tarde", "Feriado"]


def test_linha_mostra_hora_e_local():
    assert linha(c("Daily", 9, local="Meet")) == "09:00–10:00  Daily · Meet"
    assert linha(c("Feriado", 0, 24, dia_inteiro=True)) == "Dia inteiro  Feriado"


def test_sem_conta_mostra_conectar_e_nao_abre_o_outlook(painel, monkeypatch):
    liberar()
    monkeypatch.setattr(outlook, "agenda", lambda: pytest.fail("abriu o Outlook"))
    emitido = []
    painel.conectar.connect(lambda: emitido.append(1))

    painel.atualizar()
    painel.botao.click()

    assert "não conectado" in painel.conteudo.text()
    assert not painel.botao.isHidden() and emitido == [1]


def test_mostra_os_compromissos_e_esconde_o_conectar(painel, monkeypatch):
    liberar("eu@exemplo.com")
    futuro = datetime.now().replace(hour=23, minute=0)
    item = outlook.Compromisso("x", futuro, futuro + timedelta(minutes=30), "Dentista", "", False)
    monkeypatch.setattr(outlook, "agenda", lambda: [item])

    painel.atualizar()

    assert esperar(lambda: "Dentista" in painel.conteudo.text())
    assert painel.botao.isHidden()


def test_limita_as_linhas_e_conta_o_resto(painel, monkeypatch):
    liberar("eu@exemplo.com")
    futuro = datetime.now().replace(hour=23, minute=0)
    itens = [
        outlook.Compromisso("x", futuro, futuro + timedelta(minutes=5), f"Item {n}", "", False)
        for n in range(LINHAS + 3)
    ]
    monkeypatch.setattr(outlook, "agenda", lambda: itens)

    painel.atualizar()

    assert esperar(lambda: "mais" in painel.conteudo.text())
    assert "+3 mais" in painel.conteudo.text()
    assert f"Item {LINHAS}" not in painel.conteudo.text()


def test_dia_sem_nada_pela_frente(painel, monkeypatch):
    liberar("eu@exemplo.com")
    monkeypatch.setattr(outlook, "agenda", lambda: [])

    painel.atualizar()

    assert esperar(lambda: painel.conteudo.text() == "Nada mais hoje.")


def test_outlook_fora_mostra_o_erro_sem_derrubar(painel, monkeypatch):
    liberar("eu@exemplo.com")

    def quebrada():
        raise ErroDeFerramenta("Abra o Outlook clássico.")

    monkeypatch.setattr(outlook, "agenda", quebrada)

    painel.atualizar()

    assert esperar(lambda: "Abra o Outlook" in painel.conteudo.text())
    assert painel._busca is None  # a próxima leitura pode começar


def test_defeito_inesperado_vira_mensagem_curta(painel, monkeypatch):
    liberar("eu@exemplo.com")
    monkeypatch.setattr(outlook, "agenda", lambda: 1 / 0)

    painel.atualizar()

    assert esperar(lambda: "Não consegui ler" in painel.conteudo.text())


def test_conta_desmarcada_durante_a_leitura_volta_para_conectar(painel, monkeypatch):
    liberar("eu@exemplo.com")

    def lenta():
        liberar()  # o usuário desmarca a conta enquanto o Outlook responde
        return []

    monkeypatch.setattr(outlook, "agenda", lenta)

    painel.atualizar()

    assert esperar(lambda: "não conectado" in painel.conteudo.text())


def test_janela_tem_o_painel_so_na_coluna_larga():
    from app.janela import Janela

    j = Janela()
    try:
        j.show()  # sem janela visível o Qt não envia o evento de tamanho
        j.resize(1400, 800)
        assert not j.painel_calendario.isHidden()
        j.resize(1100, 700)
        assert j.painel_calendario.isHidden()
    finally:
        j.close()
