"""Esc cancela o pedido ao modelo ou fecha o histórico."""

import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import janela as modulo_janela
from app.janela import Janela
from app.llm import conversar

app = QApplication.instance() or QApplication([])


def _esperar(condicao):
    prazo = time.monotonic() + 10
    while not condicao() and time.monotonic() < prazo:
        app.processEvents()
    assert condicao()


@pytest.fixture
def janela():
    janela = Janela()
    janela.modo_agente.setChecked(True)
    janela.show()
    janela.activateWindow()
    app.processEvents()
    yield janela
    janela.close()


def _esc(janela):
    QTest.keyClick(janela.entrada, Qt.Key.Key_Escape)


def test_esc_cancela_o_pedido(janela, monkeypatch):
    def lento(*_, cancelado, ao_receber_texto, **__):
        ao_receber_texto("Começo da resposta")
        while not cancelado():
            time.sleep(0.01)
        return ""

    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda _: None)
    monkeypatch.setattr(modulo_janela, "conversar", lento)
    janela.entrada.setPlainText("conte uma história")
    janela.enviar()
    _esperar(lambda: janela._parcial)

    _esc(janela)
    assert "CANCELANDO" in janela.indicador.text()
    _esperar(lambda: janela._pedido is None)

    mensagens = janela.historico.mensagens
    assert [m["content"] for m in mensagens[-2:]] == ["Começo da resposta", "Pedido cancelado."]
    assert janela.historico.para_llm() == []
    assert janela.linha_do_tempo.passos[-1].texto == "cancelado"
    assert janela.botao.isEnabled()


def test_esc_sem_pedido_fecha_o_historico(janela):
    janela.historico.adicionar("assistant", "oi")
    assert janela.historico.alternar.isChecked()
    _esc(janela)
    assert not janela.historico.alternar.isChecked()


def test_cancelado_antes_de_pedir_nao_chega_ao_provedor():
    assert conversar(None, [], perfil=_Perfil(), cancelado=lambda: True) == ""


class _Perfil:
    suporta_ferramentas = False
