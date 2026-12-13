import httpx2 as httpx
import openai
import pytest
from PySide6.QtNetwork import QNetworkInformation
from PySide6.QtWidgets import QApplication

from app import config, rede
from app import janela as modulo_janela
from app.janela import Janela
from app.llm import SemChave, criar_cliente, tempo_de_espera, tipo_de_erro, traduzir_erro
from app.metricas import Metricas

PEDIDO = httpx.Request("POST", "https://exemplo.test/v1/chat/completions")


def _status(classe, codigo, cabecalhos=None):
    resposta = httpx.Response(codigo, headers=cabecalhos, request=PEDIDO)
    return classe("falhou", response=resposta, body=None)


def _demora(causa):
    erro = openai.APITimeoutError(request=PEDIDO)
    erro.__cause__ = causa
    return erro


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def janela(app_qt):
    janela = Janela()
    yield janela
    janela.close()


@pytest.mark.parametrize(
    ("erro", "tipo"),
    [
        (SemChave(), "chave"),
        (_status(openai.AuthenticationError, 401), "chave"),
        (_status(openai.RateLimitError, 429), "limite"),
        (openai.APIConnectionError(request=PEDIDO), "offline"),
        (_demora(httpx.ConnectTimeout("x")), "offline"),
        (_demora(httpx.ReadTimeout("x")), ""),
        (_status(openai.InternalServerError, 500), ""),
        (ValueError(), ""),
    ],
)
def test_tipo_de_erro(erro, tipo):
    assert tipo_de_erro(erro) == tipo


def test_demora_na_resposta_nao_e_falta_de_rede():
    assert "demorou" in traduzir_erro(_demora(httpx.ReadTimeout("x")))


@pytest.mark.parametrize(
    ("cabecalhos", "espera"),
    [({"retry-after": "12"}, 12), ({"retry-after": "0.5"}, 1), ({}, 0), ({"retry-after": "x"}, 0)],
)
def test_tempo_de_espera(cabecalhos, espera):
    assert tempo_de_espera(_status(openai.RateLimitError, 429, cabecalhos)) == espera


def test_conexao_desiste_antes_de_cinco_segundos():
    cliente = criar_cliente(config.Perfil("rapido"), "chave-de-teste")
    assert cliente.timeout.connect < 5 and cliente.timeout.read == 30


def test_chave_invalida_vira_atalho_para_os_ajustes(janela, monkeypatch):
    aberturas = []
    monkeypatch.setattr(janela, "abrir_ajustes", lambda: aberturas.append(1))

    janela._ao_falhar("A chave da API foi recusada.", "chave")
    item = janela.notificacoes.lista.item(0)
    janela.notificacoes.lista.itemActivated.emit(item)

    assert item.text().endswith("abrir AJUSTES") and aberturas == [1]


def test_aviso_comum_nao_abre_nada(janela, monkeypatch):
    monkeypatch.setattr(janela, "abrir_ajustes", lambda: pytest.fail("não devia abrir"))
    janela._ao_falhar("O provedor respondeu com erro 500.")
    janela.notificacoes.lista.itemClicked.emit(janela.notificacoes.lista.item(0))


def test_limite_conta_o_tempo_e_troca_de_perfil(janela):
    janela._ao_falhar("Limite atingido.", "limite", 2)
    cartao = janela.cartao_de_limite
    assert "em 2 s" in cartao.texto.text() and cartao.botao.text() == "USAR PESADO"

    janela._contar_espera()
    janela._contar_espera()
    assert "Já pode" in cartao.texto.text() and not janela.relogio_de_espera.isActive()

    cartao.botao.click()
    assert janela.config.ativo == "pesado" and cartao.isHidden()


def test_limite_sem_tempo_informado_nao_inventa_contagem(janela):
    janela.mostrar_limite(0)
    assert "não informou" in janela.cartao_de_limite.texto.text()
    assert not janela.relogio_de_espera.isActive()


def test_offline_no_cabecalho_e_comando_continua(janela):
    janela._ao_falhar("Sem conexão.", "offline")
    assert janela.indicador.text() == "● MODO OFFLINE" and not janela.tentar.isHidden()

    janela.modo_comando.setChecked(True)
    janela.entrada.setPlainText("listar arquivos")
    janela.enviar()
    janela._pedido.wait()
    QApplication.processEvents()

    assert "vazia" in janela.historico.mensagens[-1]["content"]
    assert janela.offline

    janela.definir_offline(False)
    assert janela.indicador.text() == "● SISTEMA ONLINE" and janela.tentar.isHidden()


def test_provedor_local_nao_vira_offline(janela):
    janela.config.perfis["rapido"] = config.Perfil("rapido", url="http://localhost:11434/v1")
    janela._ao_falhar("Sem conexão.", "offline")
    assert not janela.offline


@pytest.mark.parametrize(("erro", "continua"), [(None, False), ("rede", True), ("chave", False)])
def test_sondagem(app_qt, monkeypatch, erro, continua):
    def testar(perfil):
        if erro == "rede":
            raise openai.APIConnectionError(request=PEDIDO)
        if erro == "chave":
            raise _status(openai.AuthenticationError, 401)

    monkeypatch.setattr(rede, "testar_conexao", testar)
    respostas = []
    sondagem = rede.Sondagem(config.Perfil("rapido"), None)
    sondagem.terminou.connect(lambda *dados: respostas.append(dados))
    sondagem.run()

    assert respostas[0][0] is continua


def test_painel_da_gpu_pode_ser_ocultado_e_volta_pelos_ajustes(janela):
    painel = janela.painel_gpu
    painel.atualizar(Metricas(1, 1, 1, 2, None))
    assert not painel.botao_ocultar.isHidden()

    painel.botao_ocultar.click()

    assert painel.isHidden() and config.carregar().ocultar_gpu
    dialogo = modulo_janela.Configuracoes(janela.config, janela)
    dialogo.aparencia.mostrar_gpu.setChecked(True)
    assert dialogo.salvar() and not config.carregar().ocultar_gpu


def test_paineis_sem_dados(janela):
    assert not janela.painel_sistema.cpu.legenda.isHidden()
    janela.iniciar_monitor()
    janela.atualizar_metricas()
    assert janela.painel_sistema.cpu.legenda.isHidden()

    def quebrar():
        raise OSError("sem contador")

    janela.monitor.ler = quebrar
    janela.atualizar_metricas()

    assert janela.painel_sistema.cpu.valor.text() == "—"
    assert not janela.painel_sistema.cpu.legenda.isHidden()


class _Rede:
    def __init__(self, alcance):
        self.alcance = alcance

    def reachability(self):
        return self.alcance


@pytest.mark.parametrize(
    ("nome", "desligada", "sem_internet"),
    [
        ("Disconnected", True, True),
        ("Local", False, True),
        ("Site", False, True),
        ("Online", False, False),
        ("Unknown", False, False),
    ],
)
def test_alcance_da_rede(nome, desligada, sem_internet):
    falsa = _Rede(getattr(QNetworkInformation.Reachability, nome))
    assert rede.desligada(falsa) is desligada
    assert rede.sem_internet(falsa) is sem_internet


def test_chave_recusada_no_teste_tambem_leva_aos_ajustes(janela, monkeypatch):
    def testar(perfil):
        raise _status(openai.AuthenticationError, 401)

    monkeypatch.setattr(rede, "testar_conexao", testar)
    janela.definir_offline(True)
    janela.tentar_de_novo()
    janela._sondagem.wait()
    QApplication.processEvents()

    assert not janela.offline
    assert janela.notificacoes.lista.item(0).text().endswith("abrir AJUSTES")
