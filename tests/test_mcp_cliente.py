"""Cliente MCP por stdio, contra um servidor falso de verdade (um processo Python)."""

import os
import sys
import time
from pathlib import Path

import psutil
import pytest

from app.config import ServidorMcp
from app.mcp import cliente as modulo
from app.mcp.cliente import ClienteMcp
from app.tools import ErroDeFerramenta

FALSO = str(Path(__file__).parent / "mcp_servidor_falso.py")


def servidor(modo="normal", *extra, nome="falso"):
    return ServidorMcp(nome, sys.executable, ("-I", FALSO, modo, *extra))


@pytest.fixture
def abrir():
    abertos = []

    def criar(modo="normal", *extra):
        c = ClienteMcp(servidor(modo, *extra))
        abertos.append(c)
        return c

    yield criar
    for c in abertos:
        c.fechar()


def esperar(condicao, segundos=5):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return False


def test_handshake_lista_e_chama(abrir):
    c = abrir()

    nomes = [f.nome for f in c.ferramentas()]
    ok, texto = c.chamar("eco", {"texto": "olá"})

    assert "eco" in nomes and "soma" in nomes
    assert (ok, texto) == (True, "olá")
    assert c.chamar("soma", {"a": 2, "b": 3}) == (True, "5")  # argumentos que não são texto


def test_lista_segue_a_paginacao(abrir):
    nomes = [f.nome for f in abrir("paginas").ferramentas()]

    assert nomes == [
        "eco",
        "soma",
        "falha",
        "veneno",
        "imagem",
        "ambiente",
        "nome.com-ponto",
        "quebrado",
    ]


def test_descricao_e_esquema_vao_na_ferramenta_com_impressao_estavel(abrir):
    a = {f.nome: f for f in abrir().ferramentas()}["eco"]
    b = {f.nome: f for f in abrir().ferramentas()}["eco"]

    assert a.descricao == "Repete o texto." and a.esquema["required"] == ["texto"]
    assert a.impressao == b.impressao and len(a.impressao) == 64


@pytest.mark.parametrize("nome", ["<b>falso</b>", "com espaço!", "a\nb", "a/b", "ação"])
def test_nome_com_caracter_fora_do_protocolo_e_ignorado(nome):
    assert ClienteMcp._ferramenta({"name": nome, "inputSchema": {}}) is None


def test_servidor_falso_nao_expoe_os_nomes_enganosos(abrir):
    nomes = [f.nome for f in abrir().ferramentas()]

    assert "<b>falso</b>" not in nomes and "com espaço!" not in nomes


def test_ferramenta_malformada_e_ignorada():
    assert ClienteMcp._ferramenta({"name": "x", "inputSchema": "nao"}) is None
    assert ClienteMcp._ferramenta({"name": "", "inputSchema": {}}) is None
    assert ClienteMcp._ferramenta({"name": "x" * 200, "inputSchema": {}}) is None
    assert ClienteMcp._ferramenta({"name": "x", "inputSchema": {"type": "array"}}) is None
    assert ClienteMcp._ferramenta("texto") is None
    grande = {"type": "object", "properties": {"a": {"description": "y" * 30_000}}}
    assert ClienteMcp._ferramenta({"name": "x", "inputSchema": grande}) is None


def test_descricao_do_servidor_e_cortada():
    f = ClienteMcp._ferramenta(
        {"name": "x", "description": "a\n" * 1000, "inputSchema": {"type": "object"}}
    )

    assert len(f.descricao) <= modulo.DESCRICAO_MAXIMA and "\n" not in f.descricao


def test_isError_vira_falha_com_o_texto(abrir):
    assert abrir().chamar("falha", {}) == (False, "deu errado")


def test_conteudo_que_nao_e_texto_vira_marca(abrir):
    ok, texto = abrir().chamar("imagem", {})

    assert ok and texto == "[conteúdo image omitido]"


def test_resultado_grande_e_cortado(abrir):
    ok, texto = abrir("grande").chamar("eco", {})

    assert (
        ok and len(texto) < modulo.RESULTADO_MAXIMO + 50 and texto.endswith("[resultado cortado]")
    )


def test_erro_do_servidor_vira_erro_da_ferramenta(abrir):
    with pytest.raises(ErroDeFerramenta, match="recusou: sem inexistente"):
        abrir().chamar("inexistente", {})


def test_versao_antiga_do_protocolo_e_aceita_e_desconhecida_nao(abrir):
    assert abrir("antigo").ferramentas()
    with pytest.raises(ErroDeFerramenta, match="versão do protocolo"):
        abrir("versao_ruim").ferramentas()


def test_log_solto_no_stdout_nao_atrapalha(abrir):
    assert abrir("lixo").chamar("eco", {"texto": "ok"}) == (True, "ok")


def test_pedidos_do_servidor_sao_respondidos_sem_travar(abrir):
    c = abrir("pergunta")

    assert c.chamar("eco", {"texto": "ok"}) == (True, "ok")


def test_prazo_esgotado_encerra_o_processo_e_o_proximo_uso_recomeca(abrir):
    c = abrir("trava")
    c.iniciar()
    pid = c._processo.pid

    with pytest.raises(ErroDeFerramenta, match="não respondeu"):
        c.chamar("eco", {}, prazo=0.5)

    assert not c.vivo and esperar(lambda: not psutil.pid_exists(pid))
    c.iniciar()  # um processo novo
    assert c.vivo and c._processo.pid != pid


def test_cancelar_encerra_o_processo(abrir):
    c = abrir("trava")
    c.iniciar()
    começou = time.monotonic()

    with pytest.raises(ErroDeFerramenta, match="Cancelado"):
        c.chamar("eco", {}, cancelado=lambda: time.monotonic() - começou > 0.3)

    assert not c.vivo


def test_servidor_que_cai_no_meio_da_chamada(abrir):
    c = abrir("cai")

    with pytest.raises(ErroDeFerramenta, match="encerrou sozinho"):
        c.chamar("eco", {})
    assert not c.vivo


def test_programa_que_nao_existe():
    c = ClienteMcp(ServidorMcp("x", "programa-que-nao-existe-12345"))

    with pytest.raises(ErroDeFerramenta, match="Não achei o programa"):
        c.iniciar()


def test_o_servidor_nao_recebe_a_chave_do_provedor(abrir, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-segredo")
    monkeypatch.setenv("OUTRA_COISA", "x")

    ok, texto = abrir().chamar("ambiente", {})

    nomes = texto.split(",")
    assert ok and "NVIDIA_API_KEY" not in nomes and "OUTRA_COISA" not in nomes
    assert "SYSTEMROOT" in nomes  # o que o Windows exige para o processo funcionar


def test_ambiente_so_tem_o_que_esta_na_lista(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "x")

    assert set(modulo.ambiente()) <= {
        n for n in os.environ if n.upper() in modulo.AMBIENTE_PERMITIDO
    }
    assert "NVIDIA_API_KEY" not in modulo.ambiente()


def test_fechar_mata_a_arvore_inteira_inclusive_o_neto(tmp_path):
    arquivo = tmp_path / "neto.pid"
    c = ClienteMcp(servidor("filho", str(arquivo)))
    c.iniciar()
    assert esperar(arquivo.exists)
    neto = int(arquivo.read_text())
    assert psutil.pid_exists(neto)

    c.fechar()

    assert esperar(lambda: not psutil.pid_exists(neto))


def test_fechar_duas_vezes_e_inofensivo(abrir):
    c = abrir()
    c.iniciar()

    c.fechar()
    c.fechar()

    assert not c.vivo


@pytest.mark.parametrize("argumento", ["a&b", "a|b", "a>b", "a^b", "%PATH%", 'a"b', "a\nb"])
def test_script_cmd_recusa_argumento_que_o_cmd_interpretaria(tmp_path, monkeypatch, argumento):
    script = tmp_path / "servidor.cmd"
    script.write_text("@echo off\n")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    with pytest.raises(ErroDeFerramenta, match="cmd.exe"):
        modulo.comando_completo(ServidorMcp("x", "servidor.cmd", (argumento,)))
    assert modulo.comando_completo(ServidorMcp("x", "servidor.cmd", ("seguro",)))[1:] == ["seguro"]


def test_um_exe_aceita_qualquer_argumento():
    comando = modulo.comando_completo(ServidorMcp("x", sys.executable, ("a&b",)))

    assert comando[1:] == ["a&b"]


def test_o_job_object_sozinho_leva_o_neto_se_o_taskkill_falhar(tmp_path, monkeypatch):
    monkeypatch.setattr(modulo, "_matar_arvore", lambda pid: None)  # sem o taskkill
    arquivo = tmp_path / "neto.pid"
    c = ClienteMcp(servidor("filho", str(arquivo)))
    c.iniciar()
    assert esperar(arquivo.exists)
    neto = int(arquivo.read_text())
    assert c._job.handle is not None

    c.fechar()

    assert esperar(lambda: not psutil.pid_exists(neto))


def test_script_cmd_funciona_e_a_arvore_cmd_python_some_ao_fechar(tmp_path, monkeypatch):
    # A cadeia do `npx.cmd`: cmd.exe → programa. É o caminho que um servidor real percorre.
    (tmp_path / "servidor.cmd").write_text(
        f'@echo off\r\n"{sys.executable}" -I "{FALSO}" normal\r\n'
    )
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    c = ClienteMcp(ServidorMcp("viacmd", "servidor.cmd"))

    assert c.chamar("eco", {"texto": "x"}) == (True, "x")
    filhos = [p.pid for p in psutil.Process(c._processo.pid).children(recursive=True)]
    c.fechar()

    assert filhos and esperar(lambda: not any(psutil.pid_exists(p) for p in filhos))


def test_prazo_da_primeira_partida_cobre_um_download():
    assert modulo.PRAZO_INICIO_S >= 60
