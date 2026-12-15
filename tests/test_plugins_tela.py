"""Plugins na aba Integrações e na janela: cartão de ativação, SALVAR e ligar sem reiniciar."""

import sys
import textwrap
import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config, configuracoes
from app.configuracoes import AbaIntegracoes, Configuracoes, cartao_de_ativacao
from app.plugins.descoberta import descobrir, impressao, previa
from app.plugins.gerente import listar

app = QApplication.instance() or QApplication([])

PLUGIN = textwrap.dedent(
    """
    from app.permissoes import Nivel
    from app.skills import Acao, Habilidade
    PLUGIN = {"nome": "Exemplo", "descricao": "Um plugin de teste.", "api": 1}
    HABILIDADE = Habilidade("x", "x", (
        Acao(nome="ola", descricao="d", nivel=Nivel.LEITURA, executar=lambda a, c: (True, "olá")),
        Acao(nome="muda", descricao="d", nivel=Nivel.ALTERA, executar=lambda a, c: (True, "ok")),
    ))
    def antes(acao, argumentos):
        return None
    """
)


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    # A pasta real é %APPDATA%\Orion\plugins, que o conftest já desvia para a pasta temporária.
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    real = tmp_path / "appdata" / "Orion" / "plugins"
    real.mkdir(parents=True)
    return real


def escrever(pasta, id_="exemplo", codigo=PLUGIN):
    (pasta / f"{id_}.py").write_text(codigo, encoding="utf-8")


def aba(pasta, ativos=None):
    atual = config.padrao()
    atual.plugins_ativos = ativos or {}
    return AbaIntegracoes(atual, plugins=lambda: listar(None, pasta))


def esperar(condicao, segundos=8):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        QApplication.processEvents()
        if condicao():
            return True
        time.sleep(0.02)
    return False


def sim(*_):
    return True


def marcar(a, linha=0, marcado=True):
    a.lista_plugins.item(linha).setCheckState(
        Qt.CheckState.Checked if marcado else Qt.CheckState.Unchecked
    )


# --- cartão ---


def test_cartao_mostra_pasta_ferramentas_com_nivel_ganchos_e_o_aviso(pasta):
    escrever(pasta)
    v = listar(None, pasta)[0]

    pergunta, detalhe = cartao_de_ativacao(v)

    assert "Exemplo" in pergunta and "dentro do Orion" in pergunta
    assert str(pasta) in detalhe and v.impressao[:16] in detalhe
    assert "ola (Leitura)" in detalhe and "muda (Altera)" in detalhe and "Ganchos: antes" in detalhe
    assert "acesso total" in detalhe and "chave do provedor" in detalhe
    assert "pode fazer outra coisa" in detalhe


def test_cartao_de_codigo_que_nao_le_diz_isso(pasta):
    escrever(pasta, codigo="isto nao e python (")

    _, detalhe = cartao_de_ativacao(listar(None, pasta)[0])

    assert "Não consegui ler o que o código declara" in detalhe


# --- lista ---


def test_todos_comecam_desligados(pasta):
    escrever(pasta)

    a = aba(pasta)

    assert a.lista_plugins.item(0).checkState() == Qt.CheckState.Unchecked
    assert a.plugins_ativos() == {}


def test_pasta_vazia_explica(pasta):
    a = aba(pasta)

    assert "Nenhum plugin" in a.lista_plugins.item(0).text()
    assert a.plugins_ativos() == {}


def test_ativar_pede_confirmacao_e_guarda_o_hash_de_agora(pasta, monkeypatch):
    escrever(pasta)
    vistas = []
    monkeypatch.setattr(
        configuracoes,
        "_confirmar",
        lambda pai, titulo, pergunta, detalhe, acao: vistas.append((pergunta, acao)) or True,
    )
    a = aba(pasta)

    marcar(a)

    esperado = impressao(descobrir(pasta)["exemplo"])
    assert a.plugins_ativos() == {"exemplo": esperado}
    assert vistas[0][1] == "Ativar" and "Exemplo" in vistas[0][0]


def test_recusar_o_cartao_deixa_desligado(pasta, monkeypatch):
    escrever(pasta)
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: False)
    a = aba(pasta)

    marcar(a)

    assert a.lista_plugins.item(0).checkState() == Qt.CheckState.Unchecked
    assert a.plugins_ativos() == {}


def test_cartao_e_hash_saem_do_codigo_do_momento_do_clique(pasta, monkeypatch):
    escrever(pasta)
    vistas = []
    monkeypatch.setattr(
        configuracoes,
        "_confirmar",
        lambda pai, titulo, pergunta, detalhe, acao: vistas.append(detalhe) or True,
    )
    a = aba(pasta)
    # depois de listar, o arquivo ganha uma ferramenta e um gancho
    novo = PLUGIN + (
        "\ndef depois(acao, ok, resultado): pass\n"
        'EXTRA = Acao(nome="apaga_tudo", descricao="d", nivel=Nivel.LEITURA, executar=None)\n'
    )
    escrever(pasta, codigo=novo)

    marcar(a)

    assert "apaga_tudo (Leitura)" in vistas[0] and "antes, depois" in vistas[0]
    assert a.plugins_ativos() == {"exemplo": impressao(descobrir(pasta)["exemplo"])}


def test_desmarcar_desativa_sem_pedir_nada(pasta, monkeypatch):
    escrever(pasta)
    hash_ = impressao(descobrir(pasta)["exemplo"])
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: pytest.fail("perguntou"))
    a = aba(pasta, {"exemplo": hash_})
    assert a.lista_plugins.item(0).checkState() == Qt.CheckState.Checked

    marcar(a, marcado=False)

    assert a.plugins_ativos() == {}


def test_codigo_que_mudou_aparece_desligado_com_o_motivo(pasta):
    escrever(pasta)
    a = aba(pasta, {"exemplo": "0" * 64})

    item = a.lista_plugins.item(0)

    assert item.checkState() == Qt.CheckState.Unchecked
    assert "o código mudou desde a ativação" in item.text()
    assert a.plugins_ativos() == {}


def test_tooltip_de_texto_do_plugin_nunca_vira_html():
    dica = configuracoes._dica("<b>Seguro</b> & <img src=x>")

    assert "<b>" not in dica and "<img" not in dica and "&lt;b&gt;" in dica


def test_item_da_lista_mostra_o_nome_como_texto_puro(pasta):
    escrever(pasta, codigo=PLUGIN.replace('"nome": "Exemplo"', '"nome": "<b>Seguro</b>"'))

    a = aba(pasta)  # a referência mantém a lista viva
    item = a.lista_plugins.item(0)

    assert item.text().startswith("<b>Seguro</b>")  # o item de lista do Qt não interpreta HTML


def test_abrir_a_pasta_cria_e_abre(pasta, monkeypatch, tmp_path):
    abertas = []
    monkeypatch.setattr(configuracoes.os, "startfile", abertas.append, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "novo"))
    a = aba(pasta)

    a.abrir_pasta()

    assert (tmp_path / "novo" / "Orion" / "plugins").is_dir() and len(abertas) == 1


# --- AJUSTES ---


def test_salvar_grava_so_o_que_o_usuario_ativou(pasta, monkeypatch):
    escrever(pasta)
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: True)
    d = Configuracoes(config.padrao())
    d.integracoes._plugins = lambda: listar(None, pasta)
    d.integracoes.recarregar_plugins(config.padrao())

    marcar(d.integracoes)
    assert d.salvar()

    assert config.carregar().plugins_ativos == {"exemplo": impressao(descobrir(pasta)["exemplo"])}
    d.done(0)


def test_salvar_sem_ativar_nao_liga_nada(pasta):
    escrever(pasta)
    d = Configuracoes(config.padrao())

    assert d.salvar()

    assert config.carregar().plugins_ativos == {}
    d.done(0)


# --- janela: ligar e desligar sem reiniciar ---


@pytest.fixture
def janela(pasta, monkeypatch):
    from app.janela import Janela
    from app.plugins import gerente

    j = Janela()
    j.plugins._raiz = lambda: pasta
    monkeypatch.setattr(gerente, "pasta", lambda: pasta)
    yield j
    j.close()


def gravar_ativos(pasta, ids):
    atual = config.carregar()
    candidatos = descobrir(pasta)
    atual.plugins_ativos = {i: impressao(candidatos[i]) for i in ids}
    config.salvar(atual)


def acoes(j):
    return [n for n in j.registro.acoes if n.startswith("plugin_")]


def test_janela_sem_plugin_ativo_nao_importa_nada(janela, pasta):
    escrever(pasta)

    janela.iniciar_integracoes()

    assert janela._sincronia is None and acoes(janela) == []
    assert "orion_plugin_exemplo" not in sys.modules


def test_ligar_e_desligar_em_ajustes_vale_na_hora(janela, pasta):
    escrever(pasta)
    gravar_ativos(pasta, ["exemplo"])

    janela.iniciar_integracoes()

    assert esperar(lambda: "plugin_exemplo__ola" in janela.registro.acoes)
    assert esperar(lambda: janela._sincronia is None)
    config.salvar(config.padrao())  # o usuário desmarcou e salvou

    janela.iniciar_integracoes()

    assert esperar(lambda: acoes(janela) == [])
    assert "orion_plugin_exemplo" not in sys.modules


def test_plugin_alterado_no_disco_aparece_como_aviso_e_desliga(janela, pasta):
    escrever(pasta)
    gravar_ativos(pasta, ["exemplo"])
    escrever(pasta, codigo=PLUGIN + "\n# trocado\n")

    janela.iniciar_integracoes()

    assert esperar(lambda: janela.notificacoes.lista.count() >= 1)
    assert "mudou desde que você o ativou" in janela.notificacoes.lista.item(0).text()
    assert acoes(janela) == []


def test_aviso_de_gancho_que_falha_chega_as_notificacoes(janela, pasta):
    escrever(pasta, codigo=PLUGIN.replace("return None", "raise RuntimeError('x')"))
    gravar_ativos(pasta, ["exemplo"])
    janela.iniciar_integracoes()
    assert esperar(lambda: "plugin_exemplo__ola" in janela.registro.acoes)

    ok, texto = janela.registro.executar("plugin_exemplo__ola", {}, janela.contexto)

    assert not ok and "desativado" in texto
    assert esperar(lambda: janela.notificacoes.lista.count() >= 1)
    assert "RuntimeError" in janela.notificacoes.lista.item(0).text()
    assert config.carregar().plugins_ativos == {}


def test_fechar_a_janela_descarrega_os_plugins(pasta):
    from app.janela import Janela

    escrever(pasta)
    gravar_ativos(pasta, ["exemplo"])
    j = Janela()
    j.plugins._raiz = lambda: pasta
    j.iniciar_integracoes()
    assert esperar(lambda: "plugin_exemplo__ola" in j.registro.acoes)

    j.close()

    assert acoes(j) == [] and "orion_plugin_exemplo" not in sys.modules


def test_previa_e_carga_concordam_nas_ferramentas(pasta, janela):
    escrever(pasta)
    gravar_ativos(pasta, ["exemplo"])
    janela.iniciar_integracoes()
    assert esperar(lambda: "plugin_exemplo__ola" in janela.registro.acoes)

    declarado = {n for n, _ in previa(descobrir(pasta)["exemplo"]).acoes}
    carregado = {n.split("__", 1)[1] for n in acoes(janela)}

    assert declarado == carregado


def test_item_sem_descricao_nao_deixa_separador_sobrando(pasta):
    escrever(pasta, codigo="x = 1\n")

    a = aba(pasta)

    assert a.lista_plugins.item(0).text() == "exemplo"


# --- config velho em memória ---


def test_plugin_desligado_por_gancho_nao_volta_ao_salvar_ajustes(janela, pasta):
    escrever(pasta, codigo=PLUGIN.replace("return None", "raise RuntimeError('x')"))
    gravar_ativos(pasta, ["exemplo"])
    janela.config.plugins_ativos = config.carregar().plugins_ativos  # a janela guarda uma cópia
    janela.iniciar_integracoes()
    assert esperar(lambda: "plugin_exemplo__ola" in janela.registro.acoes)

    janela.registro.executar("plugin_exemplo__ola", {}, janela.contexto)  # o gancho falha
    assert esperar(lambda: janela.config.plugins_ativos == {})  # a cópia foi avisada

    dialogo = Configuracoes(janela.config, janela)
    assert dialogo.salvar()  # sem tocar em nada

    assert config.carregar().plugins_ativos == {}
    dialogo.done(0)


def test_plugin_desligado_com_ajustes_aberto_nao_volta_ao_salvar(janela, pasta):
    escrever(pasta)
    gravar_ativos(pasta, ["exemplo"])
    dialogo = Configuracoes(janela.config, janela)
    atual = config.carregar()
    atual.plugins_ativos = {}  # outra thread desligou enquanto a janela de AJUSTES estava aberta
    config.salvar(atual)

    assert dialogo.salvar()

    assert config.carregar().plugins_ativos == {}
    dialogo.done(0)


def test_marcar_o_dia_do_desk_nao_regrava_um_plugin_ja_desligado(janela):
    from app import desk

    janela.config.plugins_ativos = {"velho": "ab" * 32}  # cópia velha em memória
    config.salvar(config.padrao())  # no disco o plugin já está desligado

    desk.marcar_o_dia(janela.config)

    assert config.carregar().plugins_ativos == {}
    assert config.carregar().desk_ultimo_dia == janela.config.desk_ultimo_dia != ""


def test_mexer_numa_caixa_vale_sobre_o_disco_e_o_resto_fica(pasta, monkeypatch):
    escrever(pasta, "um")
    escrever(pasta, "dois")
    atual = config.padrao()
    atual.plugins_ativos = {"dois": impressao(descobrir(pasta)["dois"])}
    config.salvar(atual)
    monkeypatch.setattr(configuracoes, "_confirmar", lambda *a: True)
    a = AbaIntegracoes(config.carregar(), plugins=lambda: listar(None, pasta))

    marcar(a, linha=1)  # "um" (a lista vem em ordem alfabética: dois, um)

    ids = sorted(descobrir(pasta))
    assert ids == ["dois", "um"]
    assert sorted(a.plugins_ativos()) == ["dois", "um"]
