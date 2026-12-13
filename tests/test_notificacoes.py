import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from app import tema
from app.janela import Janela, Pedido
from app.notificacoes import LIMITE, Notificacoes


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def janela(app_qt):
    janela = Janela()
    yield janela
    janela.close()


def _textos(painel):
    return [painel.lista.item(i).text() for i in range(painel.lista.count())]


def test_mais_nova_no_topo_com_icone_e_nivel_lido(app_qt):
    painel = Notificacoes()
    assert not painel.vazio.isHidden() and painel.botao_limpar.isHidden()

    painel.adicionar("ok", "primeira")
    painel.adicionar("erro", "segunda")

    topo = painel.lista.item(0)
    assert topo.text().startswith("✖") and topo.text().endswith("segunda")
    assert topo.data(Qt.ItemDataRole.AccessibleTextRole).startswith("erro, ")
    assert painel.vazio.isHidden() and not painel.botao_limpar.isHidden()


def test_destaque_dura_um_instante(app_qt):
    painel = Notificacoes()
    painel.adicionar("aviso", "algo")
    item = painel.lista.item(0)
    assert item.foreground().color() == QColor(tema.ACCENT)

    painel.destaque.timeout.emit()

    assert item.foreground().color() == QColor(tema.WARN)


def test_limite_segredo_mascarado_texto_curto_e_limpar(app_qt):
    painel = Notificacoes()
    for numero in range(LIMITE + 5):
        painel.adicionar("ok", f"evento {numero}")
    assert painel.lista.count() == LIMITE

    painel.adicionar("erro", "chave nvapi-abcdefghijklmnopqrstuvwxyz " + "x" * 200)
    topo = painel.lista.item(0)
    visivel = topo.text() + topo.toolTip() + topo.data(Qt.ItemDataRole.AccessibleTextRole)
    assert "abcdefghij" not in visivel and topo.text().endswith("…")

    painel.limpar()
    assert painel.lista.count() == 0 and not painel.vazio.isHidden()


def test_resultado_da_ferramenta_nao_vai_para_a_notificacao(janela):
    janela._ao_usar_ferramenta("ler_arquivo", {"nome": "a.txt"})
    janela._ao_terminar_ferramenta(True, "conteúdo particular do arquivo")

    (texto,) = _textos(janela.notificacoes)
    assert "ler_arquivo: ação concluída." in texto and "particular" not in texto


def test_falha_no_modo_comando_avisa_uma_vez(janela):
    janela._pedido = Pedido(lambda _: (False, ""), janela)
    janela._pedido.comando = True

    janela._ao_usar_ferramenta("abrir_app", {"nome": "x"})
    janela._ao_terminar_ferramenta(False, "Programa não permitido.")
    janela._ao_falhar("Programa não permitido.")

    assert len(_textos(janela.notificacoes)) == 1
    janela._pedido = None


def test_falha_do_provedor_vira_erro(janela):
    janela._ao_falhar("Sem conexão com o provedor.")

    (texto,) = _textos(janela.notificacoes)
    assert texto.startswith("✖") and "Sem conexão" in texto


def test_segredo_ocultado_vira_aviso_sem_o_valor(janela):
    janela._ao_ocultar({("CPF", "529.982.247-25")})

    (texto,) = _textos(janela.notificacoes)
    assert texto.startswith("⚠") and "CPF" in texto and "529" not in texto
