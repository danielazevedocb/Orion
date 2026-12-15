"""Painel do mapa: projeção, coordenadas, estados e desenho."""

import pytest
from PySide6.QtWidgets import QApplication

from app import config
from app.painel_mapa import PainelMapa, coordenadas, projetar

app = QApplication.instance() or QApplication([])


def escolher(nome="Curitiba, Paraná, Brasil", lat=-25.43, lon=-49.27):
    atual = config.padrao()
    atual.cidade, atual.cidade_latitude, atual.cidade_longitude = nome, lat, lon
    config.salvar(atual)


@pytest.mark.parametrize(
    ("lat", "lon", "x", "y"),
    [
        (0, 0, 100, 25),  # o centro
        (90, -180, 0, 0),  # canto superior esquerdo
        (-90, 180, 200, 50),  # canto inferior direito
        (45, 90, 150, 12.5),
    ],
)
def test_projecao_poe_cada_ponto_no_lugar(lat, lon, x, y):
    ponto = projetar(lat, lon, 200, 50)

    assert (ponto.x(), ponto.y()) == (x, y)


def test_sul_fica_abaixo_e_oeste_a_esquerda_do_centro():
    ponto = projetar(-25.43, -49.27, 200, 100)

    assert ponto.x() < 100 and ponto.y() > 50


@pytest.mark.parametrize(
    ("lat", "lon", "texto"),
    [
        (-25.43, -49.27, "25,43° S · 49,27° O"),
        (51.5, -0.12, "51,50° N · 0,12° O"),
        (35.68, 139.69, "35,68° N · 139,69° L"),
        (0, 0, "0,00° N · 0,00° L"),
    ],
)
def test_coordenadas_em_portugues(lat, lon, texto):
    assert coordenadas(lat, lon) == texto


@pytest.fixture
def painel():
    return PainelMapa()


def test_sem_cidade_mostra_conectar_e_esconde_o_desenho(painel):
    emitido = []
    painel.conectar.connect(lambda: emitido.append(1))

    painel.botao.click()

    assert "não conectado" in painel.local.text()
    assert painel.grade.isHidden() and not painel.botao.isHidden() and emitido == [1]


def test_com_cidade_mostra_nome_e_coordenadas(painel):
    escolher()

    painel.atualizar()

    assert painel.local.text() == "Curitiba, Paraná, Brasil\n25,43° S · 49,27° O"
    assert not painel.grade.isHidden() and painel.botao.isHidden()
    assert painel.grade.local == (-25.43, -49.27)


def test_cidade_removida_volta_para_conectar(painel):
    escolher()
    painel.atualizar()

    config.salvar(config.padrao())
    painel.atualizar()

    assert painel.grade.local is None and "não conectado" in painel.local.text()


def test_painel_nao_usa_rede(painel, monkeypatch):
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("usou a rede"))
    escolher()

    painel.atualizar()


def test_desenho_marca_a_cidade_so_quando_ha_cidade():
    from app.painel_mapa import Grade

    grade = Grade()
    grade.resize(300, 100)

    vazio = grade.grab().toImage()
    grade.definir((-25.43, -49.27))
    marcado = grade.grab().toImage()

    ponto = projetar(-25.43, -49.27, 299, 99)
    x, y = round(ponto.x()), round(ponto.y())
    assert (marcado.width(), marcado.height()) == (300, 100)
    assert marcado.pixelColor(x, y) != vazio.pixelColor(x, y)  # o centro do marcador
    assert marcado.pixelColor(x, y).blue() > 150  # ciano claro, não o fundo escuro


def test_altura_acompanha_a_largura_com_minimo():
    from app.painel_mapa import ALTURA_MINIMA, PROPORCAO, Grade

    grade = Grade()

    assert grade.heightForWidth(300) == round(300 / PROPORCAO)
    assert grade.heightForWidth(60) == ALTURA_MINIMA


def test_janela_tem_o_mapa_so_na_coluna_larga():
    from app.janela import Janela

    j = Janela()
    try:
        j.show()
        j.resize(1400, 800)
        assert not j.painel_mapa.isHidden()
        j.resize(1100, 700)
        assert j.painel_mapa.isHidden()
    finally:
        j.close()


def test_mapa_acompanha_a_cidade_apos_ajustes(monkeypatch):
    from app import janela as modulo
    from app.janela import Janela

    j = Janela()
    try:
        assert j.painel_mapa.grade.local is None

        class Dialogo:
            apagou = importou = False

            def __init__(self, *a):
                escolher()

            def exec(self):
                pass

            def deleteLater(self):
                pass

        monkeypatch.setattr(modulo, "Configuracoes", Dialogo)
        j.abrir_ajustes()

        assert j.painel_mapa.grade.local == (-25.43, -49.27)
    finally:
        j.close()
