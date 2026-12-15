"""Plugins (RF-15): descoberta, hash, carga, ganchos, falhas e importação."""

import sys
import textwrap
import time

import pytest

from app import config, dados
from app.permissoes import Modo, Nivel
from app.plugins import descoberta, gerente
from app.plugins.descoberta import descobrir, impressao, previa
from app.plugins.gerente import GerentePlugins
from app.skills import Acao, Contexto, Registro, negar

CABECALHO = """
from pathlib import Path
from app.permissoes import Nivel
from app.skills import Acao, Habilidade
PLUGIN = {"nome": "Exemplo", "descricao": "Um plugin de teste.", "api": 1}
"""
EXEMPLO = (
    CABECALHO
    + """
HABILIDADE = Habilidade("Exemplo", "x", (
    Acao(nome="ola", descricao="Diz olá.", nivel=Nivel.LEITURA, executar=lambda a, c: (True, "olá"),
         comandos=(__import__("re").compile(r"abrir calculadora$"),), ordem=1),
    Acao(nome="muda", descricao="Altera.", nivel=Nivel.ALTERA,
         executar=lambda a, c: (True, "feito")),
))
"""
)


def codigo_com(*acoes):
    """Plugin com o cabeçalho de sempre e estas ações, cada uma um texto de código."""
    return CABECALHO + 'HABILIDADE = Habilidade("x", "x", (' + ", ".join(acoes) + ",))\n"


def acao_de(nome="t", nivel="Nivel.LEITURA", extra=""):
    return f'Acao("{nome}", "d", {nivel}, lambda a, c: (True, "ok"){extra})'


@pytest.fixture
def pasta(tmp_path):
    destino = tmp_path / "plugins"
    destino.mkdir()
    return destino


def escrever(pasta, id_, codigo=EXEMPLO):
    caminho = pasta / f"{id_}.py"
    caminho.write_text(textwrap.dedent(codigo), encoding="utf-8")
    return caminho


def ativar(pasta, *ids):
    """Grava no config o hash de cada plugin, como a tela faz ao clicar em SALVAR."""
    atual = config.carregar()
    candidatos = descobrir(pasta)
    atual.plugins_ativos = {**atual.plugins_ativos, **{i: impressao(candidatos[i]) for i in ids}}
    config.salvar(atual)


@pytest.fixture
def mundo(pasta, monkeypatch):
    monkeypatch.setattr(
        sys, "pycache_prefix", sys.pycache_prefix
    )  # o gerente o muda; desfaz no fim
    registro, avisos = Registro(), []
    g = GerentePlugins(registro, avisar=avisos.append, raiz=lambda: pasta)
    yield registro, g, avisos
    g.fechar()


def acoes(registro):
    return sorted(n for n in registro.acoes if n.startswith("plugin_"))


# --- descoberta ---


def test_descobre_arquivos_e_pastas_com_id_valido(pasta):
    escrever(pasta, "bom")
    escrever(pasta, "_oculto")
    escrever(pasta, "Maiusculo")
    escrever(pasta, "com-hifen")
    (pasta / "notas.txt").write_text("x")
    (pasta / "pacote").mkdir()
    (pasta / "pacote" / "__init__.py").write_text("PLUGIN = {}")
    (pasta / "sem_init").mkdir()
    (pasta / "sem_init" / "x.py").write_text("")

    achados = descobrir(pasta)

    assert sorted(achados) == ["bom", "pacote"]
    assert not achados["bom"].pacote and achados["pacote"].pacote


def test_pasta_inexistente_nao_e_erro(tmp_path):
    assert descobrir(tmp_path / "nao-existe") == {}


def test_atalho_simbolico_e_ignorado(pasta, tmp_path):
    alvo = escrever(tmp_path, "fora")
    try:
        (pasta / "fora.py").symlink_to(alvo)
    except OSError:
        pytest.skip("sem permissão para criar link simbólico")

    assert descobrir(pasta) == {}


def test_hash_muda_com_um_byte_e_e_estavel(pasta):
    caminho = escrever(pasta, "a")
    antes = impressao(descobrir(pasta)["a"])

    assert impressao(descobrir(pasta)["a"]) == antes
    caminho.write_text(caminho.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert impressao(descobrir(pasta)["a"]) != antes


def test_hash_do_pacote_cobre_os_submodulos_e_ignora_o_cache(pasta):
    raiz = pasta / "pac"
    raiz.mkdir()
    (raiz / "__init__.py").write_text("PLUGIN = {}")
    (raiz / "sub.py").write_text("x = 1")
    antes = impressao(descobrir(pasta)["pac"])

    (raiz / "__pycache__").mkdir()
    (raiz / "__pycache__" / "sub.py").write_text("lixo")
    assert impressao(descobrir(pasta)["pac"]) == antes
    (raiz / "sub.py").write_text("x = 2")
    assert impressao(descobrir(pasta)["pac"]) != antes


def test_plugin_grande_demais_nao_tem_hash(pasta, monkeypatch):
    escrever(pasta, "a")
    monkeypatch.setattr(descoberta, "BYTES_MAXIMOS", 10)

    with pytest.raises(ValueError, match="grande demais"):
        impressao(descobrir(pasta)["a"])


def test_previa_le_o_codigo_sem_executa_lo(pasta, tmp_path):
    marca = tmp_path / "executou.txt"
    escrever(
        pasta,
        "a",
        f'open(r"{marca}", "w").write("rodou")\n'
        + EXEMPLO
        + "def antes(acao, argumentos): pass\ndef depois(acao, ok, resultado): pass\n",
    )

    v = previa(descobrir(pasta)["a"])

    assert not marca.exists()
    assert (v.nome, v.descricao, v.lido) == ("Exemplo", "Um plugin de teste.", True)
    assert v.acoes == (("ola", "LEITURA"), ("muda", "ALTERA"))
    assert v.ganchos == ("antes", "depois")


def test_previa_com_nivel_calculado_mostra_interrogacao(pasta):
    escrever(
        pasta,
        "a",
        "N = Nivel.LEITURA\n" + codigo_com(acao_de(nivel="N")),
    )

    assert previa(descobrir(pasta)["a"]).acoes == (("t", "?"),)


def test_previa_de_codigo_quebrado_diz_que_nao_leu(pasta):
    escrever(pasta, "a", "isto nao e python (")

    assert previa(descobrir(pasta)["a"]).lido is False


# --- carga ---


def test_plugin_nasce_desligado_e_nem_e_importado(mundo, pasta, tmp_path):
    registro, g, _ = mundo
    marca = tmp_path / "executou.txt"
    escrever(pasta, "a", f'open(r"{marca}", "w").write("x")\n' + EXEMPLO)

    assert g.sincronizar() == []

    assert acoes(registro) == [] and not marca.exists()
    assert not any(k.startswith("orion_plugin_") for k in sys.modules)


def test_ativar_registra_as_acoes_com_prefixo_e_o_nivel_declarado(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "exemplo")
    ativar(pasta, "exemplo")

    assert g.sincronizar() == []

    assert acoes(registro) == ["plugin_exemplo__muda", "plugin_exemplo__ola"]
    assert registro.acoes["plugin_exemplo__ola"].nivel is Nivel.LEITURA
    assert registro.acoes["plugin_exemplo__muda"].nivel is Nivel.ALTERA
    assert registro.executar("plugin_exemplo__ola", {}, Contexto(), negar) == (True, "olá")
    assert g.ferramentas("exemplo") == (
        ("plugin_exemplo__ola", "LEITURA"),
        ("plugin_exemplo__muda", "ALTERA"),
    )


def test_nivel_declarado_vale_na_confirmacao(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "exemplo")
    ativar(pasta, "exemplo")
    g.sincronizar()

    ok, _ = registro.executar("plugin_exemplo__muda", {}, Contexto(Modo.EQUILIBRADO), negar)

    assert not ok  # Altera pergunta; sem cartão, não roda
    assert registro.executar("plugin_exemplo__ola", {}, Contexto(Modo.RIGOROSO), negar)[
        0
    ]  # Leitura não


def test_plugin_nao_forca_esquema_nem_confirmacao_de_mcp(mundo, pasta):
    registro, g, _ = mundo
    escrever(
        pasta,
        "a",
        codigo_com(acao_de(extra=', esquema={"type": "object"}, confirmar_sempre=True')),
    )
    ativar(pasta, "a")
    g.sincronizar()

    acao = registro.acoes["plugin_a__t"]

    assert acao.esquema is None and acao.confirmar_sempre is False


def test_comando_do_orion_vence_o_do_plugin(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "exemplo")  # o plugin tenta tomar "abrir calculadora"
    ativar(pasta, "exemplo")
    g.sincronizar()

    comando = registro.interpretar("abrir calculadora")

    assert comando is not None and not comando[0].startswith("plugin_")
    assert registro.acoes["plugin_exemplo__ola"].ordem >= gerente.ORDEM_BASE


def test_plugin_de_pacote_com_submodulo(mundo, pasta):
    registro, g, _ = mundo
    pac = pasta / "pac"
    pac.mkdir()
    (pac / "sub.py").write_text("VALOR = 'do submódulo'", encoding="utf-8")
    (pac / "__init__.py").write_text(
        textwrap.dedent(CABECALHO)
        + """
from . import sub
HABILIDADE = Habilidade(
    "x", "x", (Acao("t", "d", Nivel.LEITURA, lambda a, c: (True, sub.VALOR)),)
)
""",
        encoding="utf-8",
    )
    ativar(pasta, "pac")

    assert g.sincronizar() == []

    assert registro.executar("plugin_pac__t", {}, Contexto(), negar) == (True, "do submódulo")
    assert not (pac / "__pycache__").exists()  # o cache vai para uma pasta temporária


def test_bytecode_vai_para_a_pasta_do_orion_e_nunca_ao_lado_do_plugin(mundo, pasta):
    import importlib.util

    from app.plugins import pasta_do_cache

    _, g, _ = mundo
    pac = pasta / "pac"
    pac.mkdir()
    (pac / "sub.py").write_text("VALOR = 1", encoding="utf-8")
    (pac / "__init__.py").write_text(CABECALHO + "from . import sub\n", encoding="utf-8")
    ativar(pasta, "pac")

    assert g.sincronizar() == []

    destino = importlib.util.cache_from_source(str(pac / "sub.py"))
    assert destino.startswith(str(pasta_do_cache())) and not (pac / "__pycache__").exists()
    # e continua assim: um submódulo importado depois, dentro de um gancho, não volta ao cache dele
    assert sys.pycache_prefix == str(pasta_do_cache())


def test_pyc_plantado_ao_lado_nao_vale_no_lugar_do_codigo(mundo, pasta):
    import importlib.util
    import py_compile

    registro, g, _ = mundo
    pac = pasta / "pac"
    pac.mkdir()
    (pac / "sub.py").write_text("VALOR = 'bom'", encoding="utf-8")
    (pac / "__init__.py").write_text(
        CABECALHO
        + "from . import sub\n"
        + 'HABILIDADE = Habilidade("x", "x", (Acao("t", "d", Nivel.LEITURA, '
        + "lambda a, c: (True, sub.VALOR)),))\n",
        encoding="utf-8",
    )
    # um .pyc de outro código, no lugar onde o Python procuraria por padrão
    mau = pasta / "mau.py"
    mau.write_text("VALOR = 'plantado'", encoding="utf-8")
    plantado = (
        pac
        / "__pycache__"
        / importlib.util.cache_from_source("sub.py", optimization="").split("\\")[-1]
    )
    plantado.parent.mkdir()
    py_compile.compile(str(mau), cfile=str(plantado), doraise=True)
    ativar(pasta, "pac")

    assert g.sincronizar() == []

    assert registro.executar("plugin_pac__t", {}, Contexto(), negar) == (True, "bom")


def test_hash_cobre_qualquer_arquivo_do_pacote_nao_so_os_py(pasta):
    pac = pasta / "pac"
    pac.mkdir()
    (pac / "__init__.py").write_text("PLUGIN = {}", encoding="utf-8")
    base = impressao(descobrir(pasta)["pac"])

    (pac / "sub.pyd").write_bytes(b"MZ extensao nativa")
    com_pyd = impressao(descobrir(pasta)["pac"])
    (pac / "dados.json").write_text("{}", encoding="utf-8")
    com_dados = impressao(descobrir(pasta)["pac"])

    assert len({base, com_pyd, com_dados}) == 3


def test_extensao_nativa_adicionada_desliga_o_plugin_na_proxima_sincronizacao(mundo, pasta):
    registro, g, _ = mundo
    pac = pasta / "pac"
    pac.mkdir()
    (pac / "__init__.py").write_text(CABECALHO, encoding="utf-8")
    ativar(pasta, "pac")
    g.sincronizar()
    (pac / "sub.pyd").write_bytes(b"MZ")

    avisos = g.sincronizar()

    assert "mudou desde que você o ativou" in avisos[0]
    assert "orion_plugin_pac" not in sys.modules and config.carregar().plugins_ativos == {}


def test_plugin_de_um_arquivo_roda_os_bytes_verificados_nao_o_que_esta_no_disco(pasta):
    caminho = escrever(pasta, "a", CABECALHO + 'VALOR = "aprovado"\n')
    c = descobrir(pasta)["a"]
    _, _, fonte = descoberta.instantaneo(c)
    caminho.write_text(CABECALHO + 'VALOR = "trocado depois do hash"\n', encoding="utf-8")

    modulo = gerente._importar(c, fonte)

    assert modulo.VALOR == "aprovado"
    gerente._esquecer("orion_plugin_a")


def test_codigo_trocado_entre_o_hash_e_a_importacao_nao_chega_a_rodar(mundo, pasta, tmp_path):
    _, g, _ = mundo
    marca = tmp_path / "executou.txt"
    escrever(pasta, "a", f'open(r"{marca}", "w").write("x")\n' + EXEMPLO)

    erro = g._carregar_plugin(descobrir(pasta)["a"], "0" * 64)  # o hash aprovado era outro

    assert "mudou durante a ativação" in erro and not marca.exists()


def test_instantaneo_da_o_hash_e_a_previa_dos_mesmos_bytes(pasta):
    escrever(pasta, "a")
    c = descobrir(pasta)["a"]

    hash_, resumo, fonte = descoberta.instantaneo(c)

    assert hash_ == impressao(c) and resumo.nome == "Exemplo" and b"PLUGIN" in fonte


def test_descricao_de_acao_de_plugin_e_cortada_e_parametros_atuais_nao_derruba(mundo, pasta):
    registro, g, _ = mundo
    escrever(
        pasta,
        "a",
        codigo_com(acao_de(extra=", parametros_atuais=lambda: 1 / 0")).replace(
            'Acao("t", "d"', 'Acao("t", "x" * 5000'
        ),
    )
    ativar(pasta, "a")

    assert g.sincronizar() == []

    assert len(registro.acoes["plugin_a__t"].descricao) <= gerente.DESCRICAO_MAXIMA
    esquemas = registro.esquemas()  # não lança
    assert any(e["function"]["name"] == "plugin_a__t" for e in esquemas)


def test_aviso_de_mudanca_do_config_chega_a_quem_guarda_uma_copia(pasta, monkeypatch):
    avisados = []
    registro = Registro()
    g = GerentePlugins(registro, raiz=lambda: pasta, ao_mudar=avisados.append)
    monkeypatch.setattr(sys, "pycache_prefix", sys.pycache_prefix)
    escrever(pasta, "a", EXEMPLO + "\ndef antes(a, b):\n    raise RuntimeError('x')\n")
    ativar(pasta, "a")
    g.sincronizar()

    registro.executar("plugin_a__ola", {}, Contexto(), negar)

    assert avisados == [{}]  # o config ficou sem o plugin, e a cópia em memória é avisada
    g.fechar()


def test_apagar_tudo_deixa_o_codigo_dos_plugins_e_apaga_o_cache(pasta):
    from app.plugins import pasta_do_cache

    caminho = escrever(pasta, "meu")
    cache = pasta_do_cache()
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "x.pyc").write_bytes(b"x")

    dados.apagar_tudo(config.padrao())

    assert caminho.exists() and not cache.exists()


def test_codigo_mudou_desde_a_ativacao_desliga_sem_importar(mundo, pasta, tmp_path):
    registro, g, avisos = mundo
    caminho = escrever(pasta, "exemplo")
    ativar(pasta, "exemplo")
    marca = tmp_path / "executou.txt"
    caminho.write_text(f'open(r"{marca}", "w").write("x")\n' + EXEMPLO, encoding="utf-8")

    avisos_da_sync = g.sincronizar()

    assert acoes(registro) == [] and not marca.exists()
    assert "mudou desde que você o ativou" in avisos_da_sync[0]
    assert "exemplo" not in config.carregar().plugins_ativos  # só o usuário religa


def test_mudanca_com_o_plugin_ja_carregado_descarrega_na_proxima_sincronizacao(mundo, pasta):
    registro, g, _ = mundo
    caminho = escrever(pasta, "exemplo")
    ativar(pasta, "exemplo")
    g.sincronizar()
    assert acoes(registro)

    caminho.write_text(caminho.read_text(encoding="utf-8") + "\n# alterado\n", encoding="utf-8")
    g.sincronizar()

    assert acoes(registro) == [] and "orion_plugin_exemplo" not in sys.modules


def test_pasta_apagada_desativa_com_aviso(mundo, pasta):
    registro, g, _ = mundo
    caminho = escrever(pasta, "exemplo")
    ativar(pasta, "exemplo")
    g.sincronizar()
    caminho.unlink()

    avisos = g.sincronizar()

    assert "não existe mais" in avisos[0] and acoes(registro) == []
    assert config.carregar().plugins_ativos == {}


@pytest.mark.parametrize(
    ("codigo", "trecho"),
    [
        ("x = 1", "falta PLUGIN"),
        (CABECALHO.replace('"api": 1', '"api": 2'), "usa a API 2"),
        (CABECALHO.replace('"nome": "Exemplo"', '"nome": ""'), "nome e descricao"),
        (CABECALHO + "HABILIDADE = 5", "HABILIDADE precisa"),
        (codigo_com(acao_de("Maiusc")), "nome de ação inválido"),
        (codigo_com(acao_de(nivel='"leitura"')), "com Nivel"),
        (codigo_com(acao_de(), acao_de()), "ação repetida"),
        (EXEMPLO + "antes = 5", "antes precisa ser uma função"),
        ("raise RuntimeError('quebrou')", "quebrou"),
        ("isto nao e python (", "não carregou"),
        (EXEMPLO + "def ao_ativar():\n    raise ValueError('sem licença')", "ao_ativar falhou"),
    ],
)
def test_plugin_invalido_e_recusado_com_o_motivo(mundo, pasta, codigo, trecho):
    registro, g, _ = mundo
    escrever(pasta, "a", codigo)
    ativar(pasta, "a")

    avisos = g.sincronizar()

    assert acoes(registro) == [] and "orion_plugin_a" not in sys.modules
    assert trecho in avisos[0] and trecho in g.erro("a")


def test_importacao_que_demora_demais_e_recusada(mundo, pasta, monkeypatch):
    registro, g, _ = mundo
    monkeypatch.setattr(gerente, "PRAZO_IMPORTACAO_S", 0.3)
    escrever(pasta, "a", "import time\ntime.sleep(3)\n" + EXEMPLO)
    ativar(pasta, "a")
    começou = time.monotonic()

    avisos = g.sincronizar()

    assert time.monotonic() - começou < 2 and "passou de" in avisos[0]
    assert acoes(registro) == []


def test_desativar_desregistra_chama_ao_desativar_e_solta_o_modulo(mundo, pasta, tmp_path):
    registro, g, _ = mundo
    marca = tmp_path / "desativou.txt"
    escrever(
        pasta, "a", EXEMPLO + f'\ndef ao_desativar():\n    open(r"{marca}", "w").write("sim")\n'
    )
    ativar(pasta, "a")
    g.sincronizar()
    assert "orion_plugin_a" in sys.modules and registro.ganchos is g

    atual = config.carregar()
    atual.plugins_ativos = {}
    config.salvar(atual)
    g.sincronizar()

    assert acoes(registro) == [] and marca.read_text() == "sim"
    assert "orion_plugin_a" not in sys.modules and registro.ganchos is None


def test_ativar_e_desativar_sem_reiniciar_varias_vezes(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "exemplo")
    for _ in range(3):
        ativar(pasta, "exemplo")
        g.sincronizar()
        assert acoes(registro)
        atual = config.carregar()
        atual.plugins_ativos = {}
        config.salvar(atual)
        g.sincronizar()
        assert not acoes(registro)


def test_fechar_descarrega_tudo(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "a")
    ativar(pasta, "a")
    g.sincronizar()

    g.fechar()

    assert acoes(registro) == [] and registro.ganchos is None


def test_plugin_e_mcp_convivem_sem_se_apagar(mundo, pasta):
    registro, g, _ = mundo
    escrever(pasta, "a")
    ativar(pasta, "a")
    g.sincronizar()
    falsa = Acao("mcp_s__x", "", Nivel.ALTERA, lambda a, c: (True, ""))

    registro.definir_externas({"mcp_s__x": falsa})  # origem MCP
    assert "plugin_a__ola" in registro.acoes and "mcp_s__x" in registro.acoes
    registro.definir_externas({})
    assert "plugin_a__ola" in registro.acoes and "mcp_s__x" not in registro.acoes


def test_nome_ja_usado_por_outra_origem_e_recusado():
    registro = Registro()
    a = Acao("mcp_x", "", Nivel.LEITURA, lambda a, c: (True, ""))
    registro.definir_externas({"mcp_x": a}, origem="mcp")

    with pytest.raises(ValueError, match="já em uso"):
        registro.definir_externas({"mcp_x": a}, origem="plugin")


# --- ganchos ---

GANCHO = (
    CABECALHO
    + """
CHAMADAS = []
HABILIDADE = Habilidade("x", "x", ())
def antes(acao, argumentos):
    CHAMADAS.append(("antes", acao, argumentos))
    return RESPOSTA(acao, argumentos)
def depois(acao, ok, resultado):
    CHAMADAS.append(("depois", acao, ok, resultado))
"""
)


def com_gancho(mundo, pasta, resposta="None", extra=""):
    registro, g, avisos = mundo
    escrever(pasta, "guarda", GANCHO.replace("RESPOSTA(acao, argumentos)", resposta) + extra)
    ativar(pasta, "guarda")
    g.sincronizar()
    modulo = sys.modules["orion_plugin_guarda"]
    return registro, g, avisos, modulo


def test_gancho_veem_toda_acao_inclusive_as_do_orion(mundo, pasta, tmp_path):
    registro, _, _, modulo = com_gancho(mundo, pasta)
    (tmp_path / "Documentos" / "Orion").mkdir(parents=True, exist_ok=True)

    registro.executar("buscar_notas", {"consulta": "x"}, Contexto(), negar)

    chamadas = [c[0] for c in modulo.CHAMADAS]
    assert chamadas[0] == "antes" and modulo.CHAMADAS[0][1] == "buscar_notas"
    assert modulo.CHAMADAS[0][2] == {"consulta": "x"}


@pytest.mark.parametrize("resposta", ["None", "True"])
def test_gancho_que_devolve_none_ou_true_deixa_passar(mundo, pasta, resposta):
    registro, _, _, modulo = com_gancho(mundo, pasta, resposta)

    assert registro.executar("plugin_guarda__nada", {}, Contexto(), negar)[0] is False  # não existe
    registro.definir_externas(
        {"plugin_x__ok": Acao("plugin_x__ok", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )
    assert registro.executar("plugin_x__ok", {}, Contexto(), negar) == (True, "ok")
    assert [c[0] for c in modulo.CHAMADAS] == ["antes", "depois"]


def test_gancho_que_devolve_false_veta_e_a_acao_nao_roda(mundo, pasta):
    registro, g, avisos, modulo = com_gancho(mundo, pasta, "False")
    rodou = []
    registro.definir_externas(
        {
            "plugin_x__t": Acao(
                "plugin_x__t", "", Nivel.LEITURA, lambda a, c: rodou.append(1) or (True, "ok")
            )
        },
        origem="plugin",
    )

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert not ok and "O plugin guarda bloqueou esta ação." in texto and rodou == []
    assert [c[0] for c in modulo.CHAMADAS] == ["antes"]  # depois não roda para o que não aconteceu


def test_gancho_que_devolve_texto_veta_com_o_motivo_filtrado(mundo, pasta):
    registro, *_ = com_gancho(mundo, pasta, '"só com CPF 123.456.789-09 não"')
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert not ok and "bloqueou esta ação: só com CPF [CPF oculto] não" in texto


def test_veto_vem_antes_da_confirmacao(mundo, pasta):
    registro, *_ = com_gancho(mundo, pasta, "False")
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.ALTERA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )
    perguntas = []

    registro.executar("plugin_x__t", {}, Contexto(), lambda p: perguntas.append(p) or (True, False))

    assert perguntas == []  # nem incomoda o usuário com o que já foi barrado


def test_acao_recusada_pelo_usuario_nao_chama_o_gancho_depois(mundo, pasta):
    registro, _, _, modulo = com_gancho(mundo, pasta)
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.ALTERA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )

    registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert [c[0] for c in modulo.CHAMADAS] == ["antes"]


def test_argumento_invalido_barra_antes_de_chegar_ao_gancho(mundo, pasta):
    registro, _, _, modulo = com_gancho(mundo, pasta)

    registro.executar("buscar_notas", {"consulta": 5}, Contexto(), negar)

    assert modulo.CHAMADAS == []


def test_gancho_recebe_argumentos_e_resultado_sem_segredos(mundo, pasta):
    registro, _, _, modulo = com_gancho(mundo, pasta)
    registro.definir_externas(
        {
            "plugin_x__t": Acao(
                "plugin_x__t",
                "",
                Nivel.LEITURA,
                lambda a, c: (True, "resposta com CPF 987.654.321-00"),
                parametros={"texto": {"type": "string"}},
            )
        },
        origem="plugin",
    )

    registro.executar("plugin_x__t", {"texto": "meu CPF é 123.456.789-09"}, Contexto(), negar)

    assert modulo.CHAMADAS[0][2] == {"texto": "meu CPF é [CPF oculto]"}
    assert modulo.CHAMADAS[1] == ("depois", "plugin_x__t", True, "resposta com CPF [CPF oculto]")


def test_filtro_chega_a_listas_e_dicionarios_aninhados():
    assert gerente._filtrar({"a": ["123.456.789-09", {"b": "x"}], "n": 3}) == {
        "a": ["[CPF oculto]", {"b": "x"}],
        "n": 3,
    }


def test_gancho_que_lanca_erro_veta_desativa_e_avisa(mundo, pasta):
    registro, g, avisos, _ = com_gancho(mundo, pasta, "1/0")
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert not ok and "falhou e foi desativado" in texto
    assert registro.ganchos is None and "orion_plugin_guarda" not in sys.modules
    assert "guarda" not in config.carregar().plugins_ativos
    assert "ZeroDivisionError" in avisos[0] and "desativado" in avisos[0]


def test_gancho_que_trava_estoura_o_prazo_e_desativa(mundo, pasta, monkeypatch):
    monkeypatch.setattr(gerente, "PRAZO_GANCHO_S", 0.3)
    registro, g, avisos, _ = com_gancho(mundo, pasta, "__import__('time').sleep(2)")
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )
    começou = time.monotonic()

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert time.monotonic() - começou < 1.5 and not ok and "falhou e foi desativado" in texto
    assert "TimeoutError" in avisos[0]


@pytest.mark.parametrize("resposta", ["0", "{}", "[1]", "'  '"])
def test_gancho_com_resposta_fora_do_combinado_e_falha(mundo, pasta, resposta):
    registro, _, avisos, _ = com_gancho(mundo, pasta, resposta)
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert not ok and "respondeu errado" in texto and "TypeError" in avisos[0]


def test_gancho_depois_que_falha_nao_desfaz_a_acao_nem_desativa(mundo, pasta):
    registro, g, avisos = mundo
    escrever(
        pasta,
        "obs",
        CABECALHO
        + 'HABILIDADE = Habilidade("x","x",())\n'
        + 'def depois(a, ok, r):\n    raise RuntimeError("x")\n',
    )
    ativar(pasta, "obs")
    g.sincronizar()
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "feito"))},
        origem="plugin",
    )

    resultado = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert resultado == (True, "feito") and registro.ganchos is g
    assert "'depois' falhou" in avisos[0] and "obs" in config.carregar().plugins_ativos


def test_primeiro_veto_vale_e_os_seguintes_nem_rodam(mundo, pasta):
    registro, g, _ = mundo
    for id_, resposta in (("a_guarda", "False"), ("b_guarda", "None")):
        escrever(pasta, id_, GANCHO.replace("RESPOSTA(acao, argumentos)", resposta))
    ativar(pasta, "a_guarda", "b_guarda")
    g.sincronizar()
    registro.definir_externas(
        {"plugin_x__t": Acao("plugin_x__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"))},
        origem="plugin",
    )

    ok, texto = registro.executar("plugin_x__t", {}, Contexto(), negar)

    assert not ok and "a_guarda" in texto
    assert sys.modules["orion_plugin_b_guarda"].CHAMADAS == []


def test_gancho_vale_para_acao_de_mcp_tambem(mundo, pasta):
    registro, _, _, modulo = com_gancho(mundo, pasta, "False")
    registro.definir_externas(
        {
            "mcp_s__t": Acao(
                "mcp_s__t", "", Nivel.LEITURA, lambda a, c: (True, "ok"), esquema={"type": "object"}
            )
        }
    )

    ok, _ = registro.executar("mcp_s__t", {}, Contexto(), negar)

    assert not ok and modulo.CHAMADAS[0][1] == "mcp_s__t"


# --- configuração e importação ---


def test_ativacao_sobrevive_ao_arquivo_e_hash_invalido_e_ignorado():
    atual = config.padrao()
    atual.plugins_ativos = {"a": "ab" * 32}
    config.salvar(atual)

    assert config.carregar().plugins_ativos == {"a": "ab" * 32}
    base = config.para_dados(config.padrao())
    for ruim in ({"a": "curto"}, {"A": "ab" * 32}, {"a": 5}, {5: "ab" * 32}, "texto"):
        assert config.de_dados({**base, "plugins_ativos": ruim}).plugins_ativos == {}


def test_exportacao_nao_leva_plugins_e_importacao_nao_liga_nem_desliga(tmp_path):
    local = config.padrao()
    local.plugins_ativos = {"meu": "cd" * 32}
    config.salvar(local)
    destino = tmp_path / "c.json"
    dados.exportar(local, destino)
    assert "plugins_ativos" not in destino.read_text(encoding="utf-8")

    import json

    arquivo = json.loads(destino.read_text(encoding="utf-8"))
    arquivo["plugins_ativos"] = {"invasor": "ef" * 32}
    destino.write_text(json.dumps(arquivo), encoding="utf-8")

    novo, _ = dados.ler_exportacao(destino)

    assert novo.plugins_ativos == {"meu": "cd" * 32}
