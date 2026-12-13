"""RF-11: novas tentativas com espera crescente e troca automática de perfil."""

import httpx2 as httpx
import openai
import pytest
from PySide6.QtWidgets import QApplication

from app import config, dados
from app import janela as modulo_janela
from app.janela import Janela
from app.llm import SemChave, conversar

PEDIDO = httpx.Request("POST", "https://exemplo.test/v1/chat/completions")
PERFIL = config.Perfil("rapido", suporta_ferramentas=False)


def _status(classe, codigo):
    return classe("falhou", response=httpx.Response(codigo, request=PEDIDO), body=None)


def _rede():
    return openai.APIConnectionError(request=PEDIDO)


def _demora(causa):
    erro = openai.APITimeoutError(request=PEDIDO)
    erro.__cause__ = causa
    return erro


class _Parte:
    def __init__(self, texto):
        delta = type("Delta", (), {"content": texto, "tool_calls": None})
        self.choices = [type("Escolha", (), {"delta": delta})]


class _Fluxo:
    def __init__(self, itens):
        self.itens = itens

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __iter__(self):
        for item in self.itens:
            if isinstance(item, Exception):
                raise item
            yield _Parte(item)


class _Cliente:
    """Cada roteiro é um erro ao conectar ou a lista do que o fluxo entrega."""

    def __init__(self, *roteiros):
        self.roteiros = list(roteiros)
        self.pedidos = 0
        self.chat = self.completions = self

    def create(self, **_):
        self.pedidos += 1
        roteiro = self.roteiros.pop(0)
        if isinstance(roteiro, Exception):
            raise roteiro
        return _Fluxo(roteiro)


def _conversar(cliente, **extras):
    return conversar(cliente, [{"role": "user", "content": "oi"}], PERFIL, **extras)


@pytest.mark.parametrize(
    "erro",
    [_rede(), _status(openai.InternalServerError, 503), _demora(httpx.ConnectTimeout("x"))],
)
def test_repete_com_espera_crescente(erro):
    cliente = _Cliente(erro, erro, ["pronto"])
    avisos, pausas = [], []
    resposta = _conversar(
        cliente, ao_tentar_de_novo=lambda _, s: avisos.append(s), dormir=pausas.append
    )
    assert resposta == "pronto" and cliente.pedidos == 3
    assert avisos == [1, 2] and round(sum(pausas)) == 3


def test_desiste_depois_das_tentativas():
    cliente = _Cliente(_rede(), _rede(), _rede())
    with pytest.raises(openai.APIConnectionError):
        _conversar(cliente, dormir=lambda _: None)
    assert cliente.pedidos == 3


@pytest.mark.parametrize(
    "erro",
    [
        _status(openai.AuthenticationError, 401),
        _status(openai.NotFoundError, 404),
        _status(openai.RateLimitError, 429),
        _demora(httpx.ReadTimeout("x")),
    ],
)
def test_nao_repete_o_que_nao_melhora(erro):
    cliente = _Cliente(erro)
    with pytest.raises(type(erro)):
        _conversar(cliente, dormir=lambda _: pytest.fail("não devia esperar"))
    assert cliente.pedidos == 1


def test_nao_repete_depois_de_receber_texto():
    cliente = _Cliente(["meio", _rede()])
    with pytest.raises(openai.APIConnectionError):
        _conversar(cliente, dormir=lambda _: pytest.fail("duplicaria o texto"))
    assert cliente.pedidos == 1


def test_cancelado_a_espera_do_provedor_nao_avisa_nova_tentativa():
    cliente, parar = _Cliente(_rede()), []
    original = cliente.create

    def cancela_e_falha(**extras):
        parar.append(True)
        return original(**extras)

    cliente.create = cancela_e_falha
    resposta = _conversar(
        cliente,
        cancelado=lambda: bool(parar),
        ao_tentar_de_novo=lambda *_: pytest.fail("não devia avisar"),
    )
    assert resposta == "" and cliente.pedidos == 1


def test_cancelar_interrompe_a_espera():
    cliente = _Cliente(_rede())
    parar = []
    assert _conversar(cliente, cancelado=lambda: bool(parar), dormir=parar.append) == ""
    assert cliente.pedidos == 1 and len(parar) == 1


@pytest.fixture
def janela(monkeypatch):
    QApplication.instance() or QApplication([])
    janela = Janela()
    janela.config.troca_automatica = True
    janela.config.perfis["pesado"] = config.Perfil("pesado", url="https://outro.test/v1")
    janela.modo_agente.setChecked(True)
    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda perfil: perfil.nome)
    yield janela
    janela.close()


def _enviar(janela, monkeypatch, falso):
    usados = []

    def conversa(cliente, historico, perfil, **extras):
        usados.append(perfil.nome)
        return falso(perfil, extras)

    monkeypatch.setattr(modulo_janela, "conversar", conversa)
    janela.entrada.setPlainText("oi")
    janela.enviar()
    janela._pedido.wait()
    QApplication.processEvents()
    return usados, janela.historico.mensagens[-1]["content"]


def _so_o_pesado(perfil, _):
    if perfil.nome == "rapido":
        raise _rede()
    return "do pesado"


def test_troca_automatica_vale_so_para_o_pedido(janela, monkeypatch):
    usados, resposta = _enviar(janela, monkeypatch, _so_o_pesado)

    assert usados == ["rapido", "pesado"] and resposta == "do pesado"
    assert janela.config.ativo == "rapido" and not janela.offline
    assert "perfil Pesado" in janela.notificacoes.lista.item(0).text()


def test_modelo_local_responde_e_o_aviso_de_offline_fica(janela, monkeypatch):
    janela.config.perfis["pesado"] = config.Perfil("pesado", url="http://localhost:11434/v1")
    usados, resposta = _enviar(janela, monkeypatch, _so_o_pesado)

    assert resposta == "do pesado" and janela.offline


@pytest.mark.parametrize(
    ("erro", "usados"),
    [(_rede(), ["rapido"]), (_status(openai.InternalServerError, 503), ["rapido", "pesado"])],
)
def test_mesmo_servidor_so_troca_quando_o_problema_e_do_modelo(janela, monkeypatch, erro, usados):
    janela.config.perfis["pesado"] = config.Perfil("pesado", modelo="outro-modelo")

    def falso(perfil, _):
        if perfil.nome == "rapido":
            raise erro
        return "do pesado"

    assert _enviar(janela, monkeypatch, falso)[0] == usados


def test_sem_a_opcao_nao_troca(janela, monkeypatch):
    janela.config.troca_automatica = False
    usados, _ = _enviar(janela, monkeypatch, _so_o_pesado)
    assert usados == ["rapido"] and janela.offline


def test_perfis_iguais_nao_trocam(janela, monkeypatch):
    janela.config.perfis["pesado"] = config.Perfil("pesado")
    usados, _ = _enviar(janela, monkeypatch, _so_o_pesado)
    assert usados == ["rapido"]


def test_nao_troca_depois_de_uma_ferramenta(janela, monkeypatch):
    def falso(perfil, extras):
        extras["ao_usar_ferramenta"]("abrir_app", '{"nome": "paint"}')
        raise _rede()

    usados, _ = _enviar(janela, monkeypatch, falso)
    assert usados == ["rapido"]


def test_outro_perfil_sem_chave_mantem_o_erro_original(janela, monkeypatch):
    def criar(perfil):
        if perfil.nome == "pesado":
            raise SemChave
        return perfil.nome

    monkeypatch.setattr(modulo_janela, "criar_cliente", criar)
    usados, resposta = _enviar(janela, monkeypatch, _so_o_pesado)
    assert usados == ["rapido"] and "Sem conexão" in resposta


def test_primeira_falha_ja_avisa(janela):
    janela._ao_tentar_de_novo("offline", 1)
    assert janela.offline
    assert "Nova tentativa em 1 s" in janela.notificacoes.lista.item(0).text()


def test_opcao_e_salva_e_aparece_na_importacao():
    ajustes = config.padrao()
    assert not ajustes.troca_automatica  # arquivo antigo, sem o campo, continua desligado
    assert "Troca automática" not in dados.resumir(ajustes, [])
    ajustes.troca_automatica = True
    config.salvar(ajustes)
    assert config.carregar().troca_automatica
    assert "Troca automática" in dados.resumir(ajustes, [])


def test_caixa_nos_ajustes_salva_a_opcao(janela):
    dialogo = modulo_janela.Configuracoes(janela.config, janela)
    assert dialogo.troca.isChecked()
    dialogo.troca.setChecked(False)
    assert dialogo.salvar() and not config.carregar().troca_automatica
