"""Exemplos de comando na caixa de mensagem, até a conversa começar."""

from PySide6.QtWidgets import QApplication

from app.janela import CONVITE, Janela

app = QApplication.instance() or QApplication([])


def test_exemplos_se_alternam(monkeypatch):
    janela = Janela()
    monkeypatch.setattr(janela.cabeca, "reduzir_movimento", False)
    primeiro = janela.entrada.placeholderText()
    assert "abrir calculadora" in primeiro

    janela._trocar_exemplo()

    assert janela.entrada.placeholderText() != primeiro
    janela.close()


def test_exemplo_fica_parado_com_animacoes_reduzidas(monkeypatch):
    janela = Janela()
    monkeypatch.setattr(janela.cabeca, "reduzir_movimento", True)
    primeiro = janela.entrada.placeholderText()

    janela._trocar_exemplo()

    assert janela.entrada.placeholderText() == primeiro
    janela.close()


def test_somem_na_conversa_e_voltam_ao_limpar():
    janela = Janela()
    janela.historico.adicionar("assistant", "Olá!", enviar=False)
    janela._mostrar_exemplo()
    assert janela.entrada.placeholderText() != CONVITE

    janela.historico.adicionar("user", "oi")
    janela._mostrar_exemplo()
    assert janela.entrada.placeholderText() == CONVITE

    janela.historico.limpar()
    janela._mostrar_exemplo()
    assert janela.entrada.placeholderText() != CONVITE
    janela.close()
