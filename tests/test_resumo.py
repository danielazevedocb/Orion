"""RF-09: limite do histórico por tokens e resumo automático das partes antigas."""

import httpx2 as httpx
import openai
import pytest
from PySide6.QtWidgets import QApplication

from app import config, llm
from app import janela as modulo_janela
from app.historico import (
    INICIO_DO_RESUMO,
    LIMITE_DO_RESUMO,
    ORCAMENTO_TOKENS,
    Historico,
    estimar_tokens,
)
from app.janela import Janela

LONGA = "palavra " * 400  # cerca de mil tokens


@pytest.fixture
def historico():
    QApplication.instance() or QApplication([])
    return Historico(animar=False)


def _encher(historico, pares=4):
    for numero in range(pares):
        historico.adicionar("user", f"pergunta {numero} {LONGA}")
        historico.adicionar("assistant", f"resposta {numero}")


def _resumir(historico, texto="o começo"):
    antigas = historico.a_resumir()
    historico.guardar_resumo(texto, antigas)
    return antigas


def test_conversa_curta_vai_inteira(historico):
    _encher(historico, 1)
    assert len(historico.para_llm()) == 2 and not historico.a_resumir()


def test_limite_mantem_as_mais_novas(historico):
    _encher(historico)
    enviadas = historico.para_llm()
    assert enviadas[-1]["content"] == "resposta 3"
    assert sum(estimar_tokens(m["content"]) for m in enviadas) <= ORCAMENTO_TOKENS


def test_mensagem_maior_que_o_limite_vai_mesmo_assim(historico):
    historico.adicionar("user", LONGA * 5)
    assert len(historico.para_llm()) == 1 and not historico.a_resumir()


def test_resumo_substitui_o_comeco(historico):
    _encher(historico)
    antigas = _resumir(historico)
    enviadas = historico.para_llm()

    assert antigas[0]["content"].startswith("pergunta 0")
    assert enviadas[0]["content"] == INICIO_DO_RESUMO + "o começo"
    assert enviadas[1:] == historico.depois_de([])
    assert len(antigas) + len(enviadas) - 1 == 8
    assert not historico.a_resumir()  # só volta a resumir quando encher de novo
    assert historico.lista.item(0).text() == "Resumo do começo: o começo"
    assert historico.lista.count() == 9


@pytest.mark.parametrize("acao", ["editar", "apagar", "limpar"])
def test_mexer_no_que_foi_resumido_descarta_o_resumo(historico, acao):
    _encher(historico)
    _resumir(historico)
    if acao == "editar":
        historico.editar(0, "outra coisa")
    elif acao == "apagar":
        historico.apagar(0)
    else:
        historico.limpar()
    assert not historico.resumo
    assert not any(INICIO_DO_RESUMO in m["content"] for m in historico.para_llm())


def test_mexer_depois_do_corte_mantem_o_resumo(historico):
    _encher(historico)
    _resumir(historico)
    historico.apagar(7)
    assert historico.resumo == "o começo"


def test_resumo_pode_ser_apagado_na_lista(historico):
    _encher(historico)
    antigas = _resumir(historico)
    historico.lista.setCurrentRow(0)
    historico._apagar_selecionada()

    assert not historico.resumo and len(historico.mensagens) == 8
    assert len(historico.para_llm()) == 8 - len(antigas)  # o que ele cobria não volta


def test_linha_selecionada_desconta_o_resumo(historico):
    _encher(historico)
    _resumir(historico)
    historico.lista.setCurrentRow(8)
    historico._apagar_selecionada()
    assert [m["content"] for m in historico.mensagens][-1].startswith("pergunta 3")


class _Fluxo:
    def __enter__(self):
        delta = type("Delta", (), {"content": "<think>x</think>resumo", "tool_calls": None})
        return [type("Parte", (), {"choices": [type("Escolha", (), {"delta": delta})]})]

    def __exit__(self, *_):
        return False


def test_pedido_de_resumo_passa_pelo_filtro_de_segredos():
    enviados = []

    class Cliente:
        chat = completions = property(lambda self: self)

        def create(self, messages, **_):
            enviados.extend(messages)
            return _Fluxo()

    antigas = [{"role": "user", "content": "meu CPF é 529.982.247-25 e a senha é abc123xyz"}]
    texto = llm.resumir_conversa(
        Cliente(), config.Perfil("rapido"), "chave segredo-salvo", antigas, ("segredo-salvo",)
    )
    conversa = enviados[-1]["content"]

    assert texto == "resumo"
    assert "529.982" not in conversa and "segredo-salvo" not in conversa
    assert "Resumo anterior" in conversa


@pytest.fixture
def janela(monkeypatch):
    QApplication.instance() or QApplication([])
    janela = Janela()
    janela.modo_agente.setChecked(True)
    janela.enviados = []

    def conversar(cliente, historico, **_):
        janela.enviados.append(historico)
        return "pronto"

    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda perfil: None)
    monkeypatch.setattr(modulo_janela, "conversar", conversar)
    _encher(janela.historico)
    yield janela
    janela.close()


def _enviar(janela):
    janela.entrada.setPlainText("e agora?")
    janela.enviar()
    janela._pedido.wait()
    QApplication.processEvents()
    return janela.enviados[-1]


def test_janela_resume_antes_de_perguntar(janela, monkeypatch):
    monkeypatch.setattr(modulo_janela, "resumir_conversa", lambda *_: "o começo")
    enviadas = _enviar(janela)

    assert enviadas[0]["content"] == INICIO_DO_RESUMO + "o começo"
    assert enviadas[-1]["content"] == "e agora?"
    assert janela.historico.resumo == "o começo"
    assert janela.historico.para_llm()[:-1] == enviadas


def test_resumo_grande_demais_e_cortado_antes_de_ir(janela, monkeypatch):
    monkeypatch.setattr(modulo_janela, "resumir_conversa", lambda *_: "x" * 5000)
    enviadas = _enviar(janela)

    assert len(enviadas[0]["content"]) == len(INICIO_DO_RESUMO) + LIMITE_DO_RESUMO
    assert janela.historico.para_llm()[:-1] == enviadas


@pytest.mark.parametrize(
    ("erro", "offline"),
    [
        (openai.APIConnectionError(request=httpx.Request("POST", "https://x.test")), True),
        (llm.SemChave(), False),
    ],
)
def test_falha_no_resumo_nao_derruba_o_pedido(janela, monkeypatch, erro, offline):
    def falhar(*_):
        raise erro

    avisos = []
    monkeypatch.setattr(modulo_janela, "resumir_conversa", falhar)
    monkeypatch.setattr(janela, "definir_offline", avisos.append)
    enviadas = _enviar(janela)

    assert enviadas[-1]["content"] == "e agora?" and not janela.historico.resumo
    assert not any(INICIO_DO_RESUMO in m["content"] for m in enviadas)
    assert janela.historico.mensagens[-1]["content"] == "pronto"
    assert (True in avisos) is offline


def test_modo_comando_nao_resume(janela, monkeypatch):
    monkeypatch.setattr(modulo_janela, "resumir_conversa", lambda *_: pytest.fail("chamou o LLM"))
    janela.modo_comando.setChecked(True)
    janela.entrada.setPlainText("bom dia")
    janela.enviar()
    assert not janela.historico.resumo
