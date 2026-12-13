"""D9: limite de quadros, transição de cor e entrada dos painéis."""

import pytest
from PySide6.QtCore import Qt, QVariantAnimation
from PySide6.QtWidgets import QApplication

from app import cabeca as modulo
from app import config, tema
from app.cabeca import Cabeca, TransicaoDeCor
from app.configuracoes import Configuracoes
from app.janela import Janela
from app.paineis import PainelVidro, Surgimento

app = QApplication.instance() or QApplication([])
_DIRETOS = Qt.FindChildOption.FindDirectChildrenOnly


@pytest.fixture(autouse=True)
def animacoes_do_windows(monkeypatch):
    monkeypatch.setattr(modulo, "_animacoes_do_sistema_ligadas", lambda: True)


def test_fps_salvo_e_validado():
    ajustes = config.padrao()
    dialogo = Configuracoes(ajustes)
    dialogo.aparencia.fps.setCurrentIndex(1)

    assert dialogo.salvar()
    assert config.carregar().fps == 30

    dados = config.para_dados(ajustes)
    for invalido in (45, "30", True, None):
        dados["fps"] = invalido
        assert config.de_dados(dados).fps == 60


@pytest.mark.parametrize(
    ("minimizada", "ativa", "ativo", "intervalo"),
    [(False, True, True, 33), (False, False, True, 100), (True, False, False, None)],
)
def test_temporizador_segue_o_limite(monkeypatch, minimizada, ativa, ativo, intervalo):
    janela = Janela()
    janela.config.fps = 30
    monkeypatch.setattr(janela, "isMinimized", lambda: minimizada)
    monkeypatch.setattr(janela, "isActiveWindow", lambda: ativa)

    janela.aplicar_animacoes()

    temporizador = janela.cabeca.temporizador
    assert temporizador.isActive() is ativo
    if intervalo:
        assert temporizador.interval() == intervalo


def test_cor_muda_em_300_ms_sem_saltar():
    transicao = TransicaoDeCor(tema.ACCENT)
    inicio = transicao.em(tema.ACCENT, 1.0).name()

    assert transicao.em(tema.WARN, 2.0).name() == inicio
    meio = transicao.em(tema.WARN, 2.15).name()
    assert meio not in (inicio, tema.WARN.lower())
    # Alvo novo no meio do caminho: parte da cor que está na tela.
    assert transicao.em(tema.DANGER, 2.15).name() == meio
    assert transicao.em(tema.DANGER, 2.45).name() == tema.DANGER.lower()


def test_movimento_reduzido_troca_a_cor_na_hora():
    transicao = TransicaoDeCor(tema.ACCENT)

    assert transicao.em(tema.WARN, 5.0, imediata=True).name() == tema.WARN.lower()


def test_cabeca_usa_a_transicao():
    cabeca = Cabeca()
    cabeca.definir_estado("confirmacao")
    cabeca.grab()

    assert cabeca._transicao._alvo.name() == tema.WARN.lower()


def test_paineis_entram_uma_vez_e_terminam_inteiros():
    janela = Janela()
    janela.show()
    app.processEvents()

    efeitos = [p.graphicsEffect() for p in janela.findChildren(PainelVidro) if p.isVisible()]
    assert efeitos and all(isinstance(e, Surgimento) for e in efeitos)
    assert efeitos[-1].progresso == 0
    filhos = janela.findChildren(QVariantAnimation, options=_DIRETOS)
    animacao = next(a for a in filhos if type(a) is QVariantAnimation)  # o pulso é subclasse
    animacao.setCurrentTime(animacao.duration())
    assert all(e.progresso == 1 for e in efeitos)

    janela.hide()
    janela.show()
    app.processEvents()
    assert [
        p.graphicsEffect() for p in janela.findChildren(PainelVidro) if p.isVisible()
    ] == efeitos


def test_sem_entrada_com_animacoes_reduzidas():
    ajustes = config.padrao()
    ajustes.reduzir_animacoes = True
    config.salvar(ajustes)
    janela = Janela()
    janela.show()
    app.processEvents()

    paineis = janela.findChildren(PainelVidro)
    assert not any(isinstance(p.graphicsEffect(), Surgimento) for p in paineis)
