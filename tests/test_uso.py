"""Contagem de uso e orçamento mensal (RF-12)."""

import json
from datetime import date
from types import SimpleNamespace

import openai
import pytest
from PySide6.QtWidgets import QApplication

from app import config as configuracao
from app import dados, llm, uso
from app import janela as modulo_janela
from app.config import Perfil

HOJE = date(2026, 12, 12)


@pytest.fixture(scope="module")
def app_qt():
    return QApplication.instance() or QApplication([])


class Fluxo(list):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def texto(conteudo):
    delta = SimpleNamespace(content=conteudo, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=None)


def contagem(entrada, saida):
    usado = SimpleNamespace(prompt_tokens=entrada, completion_tokens=saida)
    return SimpleNamespace(choices=[], usage=usado)


class Cliente:
    """Devolve um fluxo por pedido; uma exceção na lista é lançada no lugar."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._criar))

    def _criar(self, **parametros):
        self.pedidos.append(parametros)
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return Fluxo(resposta)


def conversar(cliente, perfil, **extras):
    consumo = []
    llm.conversar(
        cliente,
        [{"role": "user", "content": "oi"}],
        perfil=perfil,
        ao_consumir=lambda *dados: consumo.append(dados),
        **extras,
    )
    return consumo


def test_usa_os_tokens_informados_no_pedaco_sem_escolhas():
    perfil = Perfil("pesado")
    cliente = Cliente([texto("olá"), contagem(120, 7)])

    assert conversar(cliente, perfil) == [(perfil, 120, 7, False)]
    assert cliente.pedidos[0]["stream_options"] == {"include_usage": True}


def test_estima_e_nao_pede_contagem_a_provedor_desconhecido():
    perfil = Perfil("rapido", url="http://localhost:11434/v1")
    cliente = Cliente([texto("uma resposta")])

    [(_, entrada, saida, estimado)] = conversar(cliente, perfil)

    assert estimado and entrada > 0 and saida > 0
    assert "stream_options" not in cliente.pedidos[0]


def test_pedido_que_o_provedor_nao_aceitou_nao_conta():
    erro = openai.APIConnectionError(request=SimpleNamespace(headers={}))
    cliente = Cliente(erro, [texto("olá"), contagem(10, 2)])

    consumo = conversar(cliente, Perfil("rapido"), dormir=lambda _: None)

    assert [dados[1:] for dados in consumo] == [(10, 2, False)]


def test_resumo_tambem_conta():
    consumo = []
    cliente = Cliente([texto("resumo"), contagem(50, 5)])

    llm.resumir_conversa(
        cliente,
        Perfil("rapido"),
        "",
        [{"role": "user", "content": "oi"}],
        ao_consumir=lambda *dados: consumo.append(dados[1:]),
    )

    assert consumo == [(50, 5, False)]


def test_soma_por_perfil_dia_e_mes():
    uso.registrar("rapido", 10, 5, False, False, date(2026, 12, 1))
    uso.registrar("rapido", 20, 5, True, False, HOJE)
    uso.registrar("pesado", 100, 0, False, True, HOJE)

    assert uso.do_dia("rapido", HOJE).tokens == 25
    assert uso.do_mes("rapido", HOJE).pedidos == 2
    assert uso.do_mes("rapido", HOJE).estimados == 1
    assert uso.gasto_do_mes(HOJE) == 40  # o modelo local fica fora do orçamento


def test_descarta_dias_antigos_e_guarda_os_meses():
    uso.registrar("rapido", 1, 1, False, False, date(2026, 6, 1))
    uso.registrar("rapido", 1, 1, False, False, HOJE)

    salvo = json.loads(uso.caminho().read_text(encoding="utf-8"))

    assert list(salvo["dias"]) == ["2026-12-12"]
    assert sorted(salvo["meses"]) == ["2026-06", "2026-12"]


@pytest.mark.parametrize("conteudo", ["{", "[]", '{"meses": {"2026-12": {"rapido": "x"}}}'])
def test_arquivo_estragado_nao_derruba(conteudo):
    uso.caminho().parent.mkdir(parents=True)
    uso.caminho().write_text(conteudo, encoding="utf-8")

    assert uso.gasto_do_mes(HOJE) == 0
    uso.registrar("rapido", 1, 1, False, False, HOJE)
    assert uso.do_mes("rapido", HOJE).tokens == 2


def test_avisa_uma_vez_em_cada_nivel():
    uso.registrar("rapido", 80, 0, False, False, HOJE)
    assert uso.novo_aviso(100, HOJE) == 1
    assert uso.novo_aviso(100, HOJE) == 0
    uso.registrar("rapido", 20, 0, False, False, HOJE)
    assert uso.novo_aviso(100, HOJE) == 2
    assert uso.novo_aviso(100, HOJE) == 0
    assert uso.novo_aviso(0, HOJE) == 0


def preparar_janela(bloquear, url=configuracao.URL_NVIDIA):
    config = configuracao.padrao()
    config.perfis["rapido"] = Perfil("rapido", url=url)
    config.orcamento_mensal = 100
    config.bloquear_no_orcamento = bloquear
    configuracao.salvar(config)
    uso.registrar("rapido", 100, 0, False, False)
    janela = modulo_janela.Janela()
    janela.modo_agente.setChecked(True)
    janela.iniciados = []
    janela._iniciar = lambda pedido, perfil=None: janela.iniciados.append(pedido)
    return janela


def perguntar(janela, mensagem):
    janela.entrada.setPlainText(mensagem)
    janela.enviar()


def test_bloqueia_o_modo_agente_ao_atingir_o_orcamento(app_qt):
    janela = preparar_janela(bloquear=True)

    perguntar(janela, "oi")

    assert not janela.iniciados
    assert "esgotado" in janela.historico.mensagens[-1]["content"]
    assert janela.historico.para_llm() == []

    janela.modo_comando.setChecked(True)
    perguntar(janela, "abrir calculadora")
    assert len(janela.iniciados) == 1


@pytest.mark.parametrize(
    ("bloquear", "url"),
    [(False, configuracao.URL_NVIDIA), (True, "http://localhost:11434/v1")],
)
def test_so_bloqueia_provedor_de_fora_com_o_bloqueio_ligado(app_qt, bloquear, url):
    janela = preparar_janela(bloquear, url)

    perguntar(janela, "oi")

    assert len(janela.iniciados) == 1


def test_resposta_mostra_o_perfil(app_qt):
    janela = modulo_janela.Janela()

    janela._perfil_da_resposta = "pesado"
    janela._concluir("olá", "ocioso", perfil="pesado")

    assert janela.historico.lista.item(0).text() == "Orion (Pesado): olá"
    assert janela.historico.para_llm() == [{"role": "assistant", "content": "olá"}]


def test_importacao_recusa_orcamento_invalido_e_resume_o_valido(tmp_path):
    config = configuracao.padrao()
    config.orcamento_mensal = 1_500_000
    config.bloquear_no_orcamento = True
    destino = tmp_path / "copia.json"
    dados.exportar(config, destino)

    novo, recusadas = dados.ler_exportacao(destino)
    assert novo.orcamento_mensal == 1_500_000
    assert "1.500.000 tokens (com bloqueio)" in dados.resumir(novo, recusadas)

    conteudo = json.loads(destino.read_text(encoding="utf-8"))
    conteudo["orcamento_mensal"] = -5
    destino.write_text(json.dumps(conteudo), encoding="utf-8")
    assert dados.ler_exportacao(destino)[0].orcamento_mensal == 0


def test_apagar_tudo_leva_a_contagem():
    uso.registrar("rapido", 1, 1, False, False)

    assert dados.apagar_tudo(configuracao.padrao()) == []
    assert not uso.caminho().exists()
