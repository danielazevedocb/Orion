"""Efeitos do palco: cantoneiras e pulso de fim de ação."""

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from app import cabeca as modulo
from app.cabeca import DURACAO_DO_PULSO, Cabeca
from app.janela import Janela

app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def windows_com_animacoes(monkeypatch):
    monkeypatch.setattr(modulo, "_animacoes_do_sistema_ligadas", lambda: True)
    # A cabeça segue o mouse: preso, os quadros comparados não dependem dele.
    cursor = type("Cursor", (), {"pos": staticmethod(lambda: QPoint(0, 0))})
    monkeypatch.setattr(modulo, "QCursor", cursor)


def _cabeca():
    cabeca = Cabeca()
    cabeca.resize(600, 500)
    return cabeca


def _quadro(cabeca, t):
    imagem = QImage(cabeca.size(), QImage.Format.Format_ARGB32)
    pintor = QPainter(imagem)
    cabeca.desenhar(pintor, t)
    pintor.end()
    return imagem


def test_cantoneiras_nos_quatro_cantos():
    imagem = _quadro(_cabeca(), 0)

    for x, y in ((20, 10), (579, 10), (20, 489), (579, 489)):
        assert imagem.pixelColor(x, y).blue() > imagem.pixelColor(x, y + 3).blue() + 40


def test_pulso_aparece_e_some():
    cabeca = _cabeca()
    t = 10.0
    sem_pulso = _quadro(cabeca, t)
    cabeca.agora = lambda: t - 0.2
    cabeca.pulsar(True)

    assert _quadro(cabeca, t) != sem_pulso
    cabeca.agora = lambda: t - DURACAO_DO_PULSO
    cabeca.pulsar(True)
    assert _quadro(cabeca, t) == sem_pulso


def test_sem_pulso_com_animacoes_reduzidas():
    cabeca = _cabeca()
    cabeca.reduzir(True)
    antes = _quadro(cabeca, 0.2)
    cabeca.agora = lambda: 0.0

    cabeca.pulsar(False)

    assert _quadro(cabeca, 0.2) == antes


def test_fim_de_acao_dispara_o_pulso(monkeypatch):
    janela = Janela()
    chamadas = []
    monkeypatch.setattr(janela.cabeca, "pulsar", chamadas.append)

    janela._ao_terminar_ferramenta(True, "ok")

    assert chamadas == [True]
    janela.close()
