import json

import pytest
from PySide6.QtCore import QAbstractAnimation
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from app import cabeca as modulo_cabeca
from app import config, tema
from app.__main__ import aplicar_escala
from app.cabeca import Cabeca
from app.configuracoes import Configuracoes
from app.janela import Janela


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def windows_com_animacoes(monkeypatch):
    monkeypatch.setattr(modulo_cabeca, "_animacoes_do_sistema_ligadas", lambda: True)


def _borda(cabeca, t):
    imagem = QImage(cabeca.size(), QImage.Format.Format_ARGB32)
    pintor = QPainter(imagem)
    cabeca.desenhar(pintor, t)
    pintor.end()
    return imagem.pixelColor(cabeca.width() // 2, 1)


def _ambar(cor):
    alvo = QColor(tema.WARN)
    return cor.red() > 2 * cor.blue() and cor.red() > alvo.red() // 3


def test_contorno_ambar_so_na_confirmacao_e_pulsa(app_qt):
    cabeca = Cabeca()
    cabeca.resize(600, 500)
    assert not _ambar(_borda(cabeca, 0))

    cabeca.definir_estado("confirmacao")

    cheio, fraco = _borda(cabeca, 0), _borda(cabeca, 0.6)
    assert _ambar(cheio) and cheio.red() > fraco.red()


def test_contorno_fica_fixo_com_animacoes_reduzidas(app_qt):
    cabeca = Cabeca()
    cabeca.resize(600, 500)
    cabeca.reduzir(True)
    cabeca.definir_estado("confirmacao")

    assert _borda(cabeca, 0) == _borda(cabeca, 0.6)


def test_config_guarda_aparencia_e_recusa_valor_invalido():
    ajustes = config.padrao()
    ajustes.reduzir_animacoes, ajustes.escala = True, 125
    config.salvar(ajustes)
    assert config.carregar() == ajustes

    dados = json.loads(config.caminho().read_text(encoding="utf-8"))
    dados.update(reduzir_animacoes="sim", escala=300)
    config.caminho().write_text(json.dumps(dados), encoding="utf-8")
    lido = config.carregar()
    assert (lido.reduzir_animacoes, lido.escala) == (False, 100)


def test_aba_aparencia_salva(app_qt):
    ajustes = config.padrao()
    dialogo = Configuracoes(ajustes)
    dialogo.aparencia.reduzir.setChecked(True)
    dialogo.aparencia.escala.setCurrentText("110%")

    assert dialogo.salvar()

    assert (ajustes.reduzir_animacoes, ajustes.escala) == (True, 110)
    assert config.carregar() == ajustes


def test_janela_aplica_a_opcao_sem_reabrir(app_qt):
    janela = Janela()
    assert janela.pulso.state() == QAbstractAnimation.State.Running

    janela.config.reduzir_animacoes = True
    janela.aplicar_animacoes()

    assert janela.cabeca.reduzir_movimento
    assert janela.pulso.state() == QAbstractAnimation.State.Stopped
    assert janela.painel_sistema.cpu.barra._animacao.duration() == 0

    janela.config.reduzir_animacoes = False
    janela.aplicar_animacoes()
    assert janela.pulso.state() == QAbstractAnimation.State.Running
    janela.close()


def test_opcao_do_orion_nao_religa_o_que_o_windows_desligou(app_qt, monkeypatch):
    monkeypatch.setattr(modulo_cabeca, "_animacoes_do_sistema_ligadas", lambda: False)
    cabeca = Cabeca()
    cabeca.reduzir(False)

    assert cabeca.reduzir_movimento


@pytest.mark.parametrize(("escala", "fator"), [(100, None), (125, "1.25"), (90, "0.9")])
def test_escala(monkeypatch, escala, fator):
    ambiente = {}
    monkeypatch.setattr("os.environ", ambiente)

    assert aplicar_escala(escala) is (fator is not None)

    assert ambiente.get("QT_SCALE_FACTOR") == fator


def test_escala_definida_fora_do_orion_e_respeitada(monkeypatch):
    ambiente = {"QT_SCALE_FACTOR": "2"}
    monkeypatch.setattr("os.environ", ambiente)

    assert not aplicar_escala(125)
    assert ambiente["QT_SCALE_FACTOR"] == "2"
