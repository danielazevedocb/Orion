"""Efeitos do palco: cantoneiras e pulso de fim de ação."""

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from app import cabeca as modulo
from app.cabeca import (
    DURACAO_DO_PISCAR,
    DURACAO_DO_PULSO,
    INTERVALO_DO_PISCAR,
    Cabeca,
    abertura_dos_olhos,
)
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


def test_fundo_guardado_e_refeito_quando_o_palco_muda():
    cabeca = _cabeca()
    _quadro(cabeca, 0)
    primeiro = cabeca._fundo
    _quadro(cabeca, 1)
    assert cabeca._fundo is primeiro

    cabeca.resize(800, 640)
    _quadro(cabeca, 1)
    assert cabeca._fundo[1].size() == cabeca.size() * cabeca.devicePixelRatioF()


def test_olhos_piscam_e_reabrem():
    meio = INTERVALO_DO_PISCAR + DURACAO_DO_PISCAR / 2

    assert abertura_dos_olhos(meio) == pytest.approx(0, abs=1e-9)
    assert abertura_dos_olhos(meio + DURACAO_DO_PISCAR) == 1


def test_sem_piscar_com_animacoes_reduzidas():
    # Os dois instantes têm o mesmo brilho: só o piscar poderia diferenciá-los.
    cabeca = _cabeca()
    cabeca.reduzir(True)

    assert _quadro(cabeca, DURACAO_DO_PISCAR / 2) == _quadro(cabeca, 2 - DURACAO_DO_PISCAR / 2)


# --- voz: ouvindo, falando, cortada ---


def test_ouvindo_desenha_ondas_e_elas_se_afastam():
    cabeca = _cabeca()
    quieta = _quadro(cabeca, 10.0)

    cabeca.definir_voz("ouvindo")

    assert _quadro(cabeca, 10.0) != quieta
    assert _quadro(cabeca, 10.0) != _quadro(cabeca, 10.5)  # as ondas andam


def test_ouvindo_com_animacoes_reduzidas_fica_parado_mas_visivel():
    cabeca = _cabeca()
    cabeca.reduzir(True)
    quieta = _quadro(cabeca, 10.0)

    cabeca.definir_voz("ouvindo")

    assert _quadro(cabeca, 10.0) != quieta
    assert _quadro(cabeca, 10.0) == _quadro(cabeca, 10.7)


def test_falando_acompanha_a_forca_da_voz():
    cabeca = _cabeca()
    cabeca.definir_voz("falando", 0.0)
    for _ in range(30):  # o brilho anda aos poucos até o alvo
        baixo = _quadro(cabeca, 10.0)
    cabeca.definir_voz("falando", 1.0)
    for _ in range(30):
        alto = _quadro(cabeca, 10.0)

    assert alto != baixo


def test_falando_com_animacoes_reduzidas_nao_pisca_no_ritmo_da_voz():
    cabeca = _cabeca()
    cabeca.reduzir(True)
    cabeca.definir_voz("falando", 0.1)
    fraca = _quadro(cabeca, 10.0)
    cabeca.definir_voz("falando", 0.9)

    assert _quadro(cabeca, 10.0) == fraca


def test_voz_desligada_volta_ao_desenho_normal():
    cabeca = _cabeca()
    normal = _quadro(cabeca, 10.0)
    cabeca.definir_voz("ouvindo")
    cabeca.definir_voz("")

    assert _quadro(cabeca, 10.0) == normal


def test_fala_cortada_mostra_um_anel_que_some():
    cabeca = _cabeca()
    t = 10.0
    normal = _quadro(cabeca, t)
    cabeca.agora = lambda: t - 0.1
    cabeca.cortar_fala()

    assert _quadro(cabeca, t) != normal
    cabeca.agora = lambda: t - modulo.DURACAO_DO_CORTE
    cabeca.cortar_fala()
    assert _quadro(cabeca, t) == normal


def test_fala_cortada_nao_anima_com_movimento_reduzido():
    cabeca = _cabeca()
    cabeca.reduzir(True)
    antes = _quadro(cabeca, 0.2)
    cabeca.agora = lambda: 0.0

    cabeca.cortar_fala()

    assert _quadro(cabeca, 0.2) == antes
