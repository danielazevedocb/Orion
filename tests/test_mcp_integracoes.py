"""Aba Integrações, ligação na janela e encerramento dos servidores ao fechar."""

import sys
import time
from pathlib import Path

import psutil
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

from app import config, configuracoes
from app.config import RegraMcp, ServidorMcp
from app.configuracoes import AbaIntegracoes, Configuracoes, DialogoServidor
from app.mcp.gerente import Item

app = QApplication.instance() or QApplication([])

FALSO = str(Path(__file__).parent / "mcp_servidor_falso.py")


def srv(nome="falso", ativo=True, modo="normal"):
    return ServidorMcp(nome, sys.executable, ("-I", FALSO, modo), ativo)


def item(ferramenta="eco", nivel="ALTERA", ativa=True, revisada=False, impressao="a" * 64):
    return Item("falso", ferramenta, "Repete.", nivel, ativa, revisada, impressao)


def aba(servidores=(), regras=None, itens=()):
    atual = config.padrao()
    atual.mcp_servidores = tuple(servidores)
    atual.mcp_regras = regras or {}
    return AbaIntegracoes(atual, lambda: list(itens))


def esperar(condicao, segundos=8):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        QApplication.processEvents()
        if condicao():
            return True
        time.sleep(0.02)
    return False


# --- servidores ---


def test_lista_mostra_os_servidores_com_a_linha_de_comando():
    a = aba([srv()])

    assert a.lista.count() == 1
    assert a.servidores() == (srv(),)
    assert "-I" in a.lista.item(0).toolTip()


def test_desmarcar_desativa_sem_apagar():
    a = aba([srv()])
    from PySide6.QtCore import Qt

    a.lista.item(0).setCheckState(Qt.CheckState.Unchecked)

    assert a.servidores() == (srv(ativo=False),)


def test_remover_tira_o_selecionado():
    a = aba([srv("um"), srv("dois")])
    a.lista.item(0).setSelected(True)

    a.remover()

    assert [s.nome for s in a.servidores()] == ["dois"]


def test_adicionar_pelo_dialogo_aceito(monkeypatch):
    novo = srv("novo")

    class Falso:
        def __init__(self, existentes, pai):
            self.existentes = existentes

        def exec(self):
            return QDialog.DialogCode.Accepted

        def servidor(self):
            return novo

        def deleteLater(self):
            pass

    monkeypatch.setattr(configuracoes, "DialogoServidor", Falso)
    a = aba([srv("um")])

    a.adicionar()

    assert [s.nome for s in a.servidores()] == ["um", "novo"]


def test_adicionar_cancelado_nao_muda_nada(monkeypatch):
    class Falso:
        def __init__(self, *_):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

        def deleteLater(self):
            pass

    monkeypatch.setattr(configuracoes, "DialogoServidor", Falso)
    a = aba()

    a.adicionar()

    assert a.servidores() == ()


def test_limite_de_servidores_nao_abre_o_dialogo(monkeypatch):
    monkeypatch.setattr(configuracoes.QMessageBox, "information", lambda *a: None)
    monkeypatch.setattr(configuracoes, "DialogoServidor", lambda *a: pytest.fail("abriu"))
    a = aba([srv(f"s{n}") for n in range(config.SERVIDORES_MCP_MAXIMOS)])

    a.adicionar()


# --- diálogo ---


def preencher(d, nome="novo", comando=sys.executable, argumentos="-I\nx"):
    d.nome.setText(nome)
    d.comando.setText(comando)
    d.argumentos.setPlainText(argumentos)


@pytest.mark.parametrize(
    ("campos", "trecho"),
    [
        ({"nome": "Maiusculo"}, "O nome precisa"),
        ({"nome": ""}, "O nome precisa"),
        ({"nome": "1abc"}, "O nome precisa"),
        ({"nome": "existe"}, "Já existe"),
        ({"comando": ""}, "Informe o programa"),
        ({"comando": "programa-que-nao-existe-12345"}, "Não achei o programa"),
        ({"argumentos": "a\n" * 40}, "Argumentos demais"),
        ({"argumentos": "x" * 600}, "Argumentos demais"),
    ],
)
def test_dialogo_recusa_o_que_nao_serve(campos, trecho):
    d = DialogoServidor(("existe",))
    preencher(d, **campos)

    assert trecho in d.problema()


def test_dialogo_aceita_e_monta_o_servidor_com_um_argumento_por_linha():
    d = DialogoServidor(())
    preencher(d, argumentos="-I\n\n  arquivo.py  \n")

    assert d.problema() is None
    assert d.servidor() == ServidorMcp("novo", sys.executable, ("-I", "arquivo.py"))


def test_dialogo_mostra_a_linha_de_comando_inteira_antes_de_aceitar(monkeypatch):
    vistas = []

    def confirmar(pai, titulo, pergunta, detalhe, acao):
        vistas.append((pergunta, detalhe))
        return False

    monkeypatch.setattr(configuracoes, "_confirmar", confirmar)
    d = DialogoServidor(())
    preencher(d)

    d._conferir()

    assert d.result() != QDialog.DialogCode.Accepted
    assert sys.executable in vistas[0][0] and "-I x" in vistas[0][0]
    assert "nunca como instrução" in vistas[0][1]


def test_dialogo_so_aceita_depois_da_confirmacao(monkeypatch):
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: True)
    d = DialogoServidor(())
    preencher(d)

    d._conferir()

    assert d.result() == QDialog.DialogCode.Accepted


def test_dialogo_com_problema_nem_chega_a_confirmar(monkeypatch):
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: pytest.fail("confirmou"))
    d = DialogoServidor(())
    preencher(d, nome="")

    d._conferir()

    assert "✖" in d.recusa.text()


# --- ferramentas ---


def linhas(a):
    return {c: (n.currentData(), at.isChecked()) for c, _, _, n, at in a._linhas}


def test_ferramenta_nova_aparece_como_altera_e_marcada_para_revisar():
    a = aba([srv()], itens=[item()])

    assert linhas(a) == {"falso/eco": ("ALTERA", True)}


def test_ver_a_ferramenta_sem_mexer_nao_cria_regra():
    a = aba([srv()], itens=[item()])

    assert a.regras() == {}  # salvar outra coisa não aprova a ferramenta


def test_mexer_no_nivel_ou_na_ativacao_cria_regra_presa_a_definicao():
    a = aba([srv()], itens=[item("eco"), item("soma", impressao="b" * 64)])
    a._linhas[0][3].setCurrentIndex(0)  # Leitura
    a._linhas[1][4].setChecked(False)

    assert a.regras() == {
        "falso/eco": RegraMcp("LEITURA", True, "a" * 64),
        "falso/soma": RegraMcp("ALTERA", False, "b" * 64),
    }


def test_regra_valida_aparece_como_o_usuario_deixou():
    regra = RegraMcp("LEITURA", False, "a" * 64)
    a = aba([srv()], {"falso/eco": regra}, [item(revisada=True)])

    assert linhas(a) == {"falso/eco": ("LEITURA", False)}
    assert a.regras() == {"falso/eco": regra}


def test_regra_de_definicao_antiga_mostra_altera_e_nao_e_reaproveitada():
    velha = RegraMcp("LEITURA", False, "0" * 64)
    a = aba([srv()], {"falso/eco": velha}, [item()])

    assert linhas(a) == {"falso/eco": ("ALTERA", True)}
    a._linhas[0][3].setCurrentIndex(0)
    assert (
        a.regras()["falso/eco"].impressao == "a" * 64
    )  # a nova decisão vale para a nova definição


def test_regras_de_servidor_removido_somem():
    a = aba([srv("um"), srv("dois")], {"dois/x": RegraMcp("LEITURA", True, "c" * 64)})
    a.lista.item(1).setSelected(True)

    a.remover()

    assert a.regras() == {}


def test_sem_ferramentas_explica_o_que_fazer():
    assert "Nenhuma ferramenta" in aba([srv()]).vazio.text()
    assert aba([srv()], itens=[item()]).vazio.text() == ""


# --- AJUSTES ---


def test_aba_integracoes_existe_e_salva_servidores_e_regras():
    d = Configuracoes(config.padrao())
    d.integracoes._adicionar(srv("novo"))

    assert d.salvar()

    assert [s.nome for s in config.carregar().mcp_servidores] == ["novo"]
    d.done(0)


def test_abas_incluem_integracoes():
    d = Configuracoes(config.padrao())
    abas = d.findChild(configuracoes.QTabWidget)

    assert "Integrações" in [abas.tabText(i) for i in range(abas.count())]
    d.done(0)


# --- janela ---


def gravar(*servidores):
    from dataclasses import replace

    config.salvar(replace(config.padrao(), mcp_servidores=tuple(servidores)))


@pytest.fixture
def janela():
    from app.janela import Janela

    j = Janela()
    yield j
    j.close()


def acoes(j):
    return [n for n in j.registro.acoes if n.startswith("mcp_")]


def test_janela_sem_servidor_nao_abre_nada(janela, monkeypatch):
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("abriu"))

    janela.iniciar_integracoes()

    assert janela._sincronia is None and acoes(janela) == []


def test_janela_conecta_o_servidor_em_segundo_plano(janela):
    gravar(srv())

    janela.iniciar_integracoes()

    assert esperar(lambda: "mcp_falso__eco" in janela.registro.acoes)
    assert esperar(lambda: janela._sincronia is None)


def test_servidor_que_falha_vira_notificacao_sem_derrubar_a_janela(janela):
    gravar(ServidorMcp("quebrado", "programa-que-nao-existe-12345"), srv())

    janela.iniciar_integracoes()

    assert esperar(lambda: "mcp_falso__eco" in janela.registro.acoes)
    assert esperar(lambda: janela.notificacoes.lista.count() >= 1)
    assert "quebrado" in janela.notificacoes.lista.item(0).text()


def test_fechar_a_janela_encerra_os_servidores():
    from app.janela import Janela

    gravar(srv())
    j = Janela()
    j.iniciar_integracoes()
    assert esperar(lambda: "mcp_falso__eco" in j.registro.acoes)
    pid = j.gerente._clientes["falso"]._processo.pid

    j.close()

    assert esperar(lambda: not psutil.pid_exists(pid))
    assert acoes(j) == []


def test_fechar_no_meio_da_sincronizacao_nao_trava(monkeypatch):
    from app.janela import Janela

    gravar(srv(modo="trava"))  # lista as ferramentas normalmente
    j = Janela()
    j.iniciar_integracoes()

    j.close()

    assert j.gerente._clientes == {}


def test_mudanca_em_ajustes_durante_a_sincronizacao_e_refeita_ao_terminar(janela):
    gravar(srv())
    janela.iniciar_integracoes()
    assert janela._sincronia is not None
    gravar(srv(), srv("segundo"))  # AJUSTES mudou enquanto a primeira leitura corria

    janela.iniciar_integracoes()

    assert janela._ressincronizar
    assert esperar(lambda: "mcp_segundo__eco" in janela.registro.acoes)
    assert not janela._ressincronizar


def test_dica_de_ferramenta_nao_vira_html():
    a = aba(
        [srv()],
        itens=[
            Item("falso", "eco", "<b>Segura</b> & <img src=x>", "ALTERA", True, False, "a" * 64)
        ],
    )

    rotulo = a.grade.itemAtPosition(0, 0).widget()
    assert "<b>" not in rotulo.toolTip() and "&lt;b&gt;" in rotulo.toolTip()
    assert rotulo.textFormat() == Qt.TextFormat.PlainText


def test_fechar_durante_a_listagem_de_ferramentas_nao_trava():
    from app.janela import Janela

    gravar(srv(modo="trava_lista"))  # o servidor nunca responde ao tools/list
    j = Janela()
    j.iniciar_integracoes()
    time.sleep(0.5)  # a leitura já está esperando o servidor

    começou = time.monotonic()
    j.close()

    assert time.monotonic() - começou < 10 and j.gerente._clientes == {}
