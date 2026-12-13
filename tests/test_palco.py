"""Partículas do fundo, halo e abas da coluna direita."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QCursor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.cabeca import Cabeca
from app.janela import Janela

app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def cursor_parado(monkeypatch):
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(0, 0)))


def _quadro(cabeca, t):
    imagem = QImage(cabeca.size(), QImage.Format.Format_ARGB32)
    pintor = QPainter(imagem)
    cabeca.desenhar(pintor, t)
    pintor.end()
    return imagem


def test_particulas_somem_com_animacoes_reduzidas(monkeypatch):
    cabeca = Cabeca()
    cabeca.resize(600, 500)
    cabeca.reduzir_movimento = False
    com = _quadro(cabeca, 1.0)
    with monkeypatch.context() as troca:
        troca.setattr(cabeca, "_desenhar_particulas", lambda *_: None)
        assert com != _quadro(cabeca, 1.0)
    cabeca.reduzir_movimento = True
    monkeypatch.setattr(cabeca, "_desenhar_particulas", pytest.fail)
    _quadro(cabeca, 1.0)


def test_halo_some_nas_pontas():
    imagem = QImage(600, 500, QImage.Format.Format_ARGB32)
    imagem.fill(QColor("black"))
    pintor = QPainter(imagem)
    centro = imagem.rect().center().toPointF()
    Cabeca()._desenhar_halo(pintor, centro, 100.0, QColor("white"))
    pintor.end()

    def claridade(x_min, x_max):
        return max(
            imagem.pixelColor(x, y).red()
            for x in range(x_min, x_max)
            for y in range(int(centro.y()), imagem.height())
        )

    meio = int(centro.x())
    assert claridade(meio - 5, meio + 5) > 100
    # O arco maior acaba a cos(20°) da meia largura dele.
    ponta = meio - int(100 * (2.0 + 0.55 * 2) / 2 * 0.94)
    assert claridade(ponta - 1, ponta + 3) < 30


def test_abas_so_na_janela_estreita():
    janela = Janela()
    janela.resize(1100, 680)
    janela.show()
    app.processEvents()
    assert janela.abas.isVisible()
    assert janela.linha_do_tempo.isVisible() and not janela.notificacoes.isVisible()

    janela.resize(1300, 720)
    app.processEvents()
    assert not janela.abas.isVisible()
    assert janela.linha_do_tempo.isVisible() and janela.notificacoes.isVisible()
    janela.close()


def test_aba_conta_avisos_nao_vistos():
    janela = Janela()
    janela.resize(1100, 680)
    janela.show()
    app.processEvents()
    janela.aba_avisos.click()
    janela.aba_passos.click()

    janela.notificacoes.adicionar("erro", "Chave recusada", "ajustes")
    assert janela.aba_avisos.text() == "AVISOS (1)"
    assert "1 sem ver" in janela.aba_avisos.accessibleName()

    QTest.keyClick(janela.aba_avisos, Qt.Key.Key_Space)
    assert janela.notificacoes.isVisible() and not janela.linha_do_tempo.isVisible()
    assert janela.aba_avisos.text() == "AVISOS"
    janela.close()


def test_aviso_da_abertura_e_contado_e_o_numero_tem_teto():
    janela = Janela()
    janela.notificacoes.adicionar("aviso", "Antes de a janela aparecer")
    janela.show()
    app.processEvents()
    assert janela.aba_avisos.text() == "AVISOS (1)"
    for i in range(12):
        janela.notificacoes.adicionar("aviso", f"Mais um {i}")
    assert janela.aba_avisos.text() == "AVISOS (9+)"
    janela.close()
