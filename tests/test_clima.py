"""Clima: busca de cidade, tempo agora, painel, campo em AJUSTES e bloco do Desk."""

import io
import json
import urllib.error

import pytest
from PySide6.QtWidgets import QApplication

from app import config
from app.skills import Contexto, Registro
from app.tools import ErroDeFerramenta, clima

app = QApplication.instance() or QApplication([])

TEMPO = {
    "current": {"time": "2026-12-15T18:30", "temperature_2m": 27.1, "weather_code": 3},
    "daily": {"temperature_2m_max": [32.1], "temperature_2m_min": [21.2]},
}
BUSCA = {
    "results": [
        {
            "name": "Curitiba",
            "latitude": -25.42778,
            "longitude": -49.27306,
            "admin1": "Paraná",
            "country": "Brasil",
        },
        {"name": "Sem coordenada", "country": "X"},
        {"name": "Fora", "latitude": 99, "longitude": 0},
    ]
}


class Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def rede(monkeypatch):
    """Troca a rede: guarda as URLs pedidas e responde o que o teste puser em `.resposta`."""

    class Falsa:
        resposta: object = {}
        urls: list[str] = []
        erro: Exception | None = None

    def urlopen(pedido, timeout):
        Falsa.urls.append(pedido.full_url)
        assert timeout == clima.PRAZO_S
        if Falsa.erro:
            raise Falsa.erro
        corpo = Falsa.resposta
        return Resposta(corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode())

    Falsa.urls = []
    monkeypatch.setattr(clima.urllib.request, "urlopen", urlopen)
    return Falsa


def escolher(nome="Curitiba, Paraná, Brasil", lat=-25.4, lon=-49.2):
    atual = config.padrao()
    atual.cidade, atual.cidade_latitude, atual.cidade_longitude = nome, lat, lon
    config.salvar(atual)


def esperar(condicao, segundos=3):
    import time

    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        QApplication.processEvents()
        if condicao():
            return True
        time.sleep(0.01)
    return False


# --- ferramenta ---


def test_busca_devolve_so_resultado_com_coordenada_valida(rede):
    rede.resposta = BUSCA

    cidades = clima.buscar_cidades("Curitiba")

    assert cidades == [clima.Cidade("Curitiba, Paraná, Brasil", -25.42778, -49.27306)]
    assert rede.urls[0].startswith(clima.URL_BUSCA) and "name=Curitiba" in rede.urls[0]


def test_busca_sem_resultado_nao_quebra(rede):
    rede.resposta = {"generationtime_ms": 0.06}  # a API nem manda a chave "results"

    assert clima.buscar_cidades("zzzzqq") == []


@pytest.mark.parametrize("nome", ["", " a ", "x" * 200])
def test_busca_recusa_nome_curto_ou_longo_sem_ir_a_rede(rede, nome):
    with pytest.raises(ErroDeFerramenta):
        clima.buscar_cidades(nome)
    assert rede.urls == []


def test_tempo_agora_traduz_a_condicao(rede):
    rede.resposta = TEMPO

    tempo = clima.agora(-25.4, -49.2)

    assert tempo == clima.Clima(27.1, "Nublado", 21.2, 32.1)
    assert clima.resumo(tempo) == "27 °C · Nublado\nMín 21 °C · Máx 32 °C"
    assert "latitude=-25.4" in rede.urls[0] and "timezone=auto" in rede.urls[0]


def test_codigo_desconhecido_nao_derruba(rede):
    rede.resposta = {**TEMPO, "current": {**TEMPO["current"], "weather_code": 1234}}

    assert clima.agora(0, 0).condicao == "Condição desconhecida"


@pytest.mark.parametrize(
    "erro",
    [urllib.error.URLError("sem rede"), TimeoutError(), ConnectionResetError()],
)
def test_rede_fora_vira_mensagem_curta(rede, erro):
    rede.erro = erro

    with pytest.raises(ErroDeFerramenta, match="serviço de clima"):
        clima.agora(0, 0)


@pytest.mark.parametrize(
    "corpo",
    [b"nao e json", b"[1, 2]", {"error": True, "reason": "x"}, {"current": {}}, {"daily": 1}],
)
def test_resposta_estranha_vira_erro_da_ferramenta(rede, corpo):
    rede.resposta = corpo

    with pytest.raises(ErroDeFerramenta):
        clima.agora(0, 0)


def test_resposta_enorme_e_recusada(rede):
    rede.resposta = b"{" + b" " * (clima.TAMANHO_MAXIMO + 10) + b"}"

    with pytest.raises(ErroDeFerramenta, match="demais"):
        clima.agora(0, 0)


def test_coordenada_invalida_nao_chega_a_rede(rede):
    with pytest.raises(ErroDeFerramenta):
        clima.agora(120, 0)
    assert rede.urls == []


# --- configuração ---


def test_cidade_sobrevive_ao_arquivo():
    escolher()

    ajustes = config.carregar()

    assert (ajustes.cidade, ajustes.cidade_latitude) == ("Curitiba, Paraná, Brasil", -25.4)


@pytest.mark.parametrize(
    "campos",
    [
        {"cidade": "X", "cidade_latitude": 999, "cidade_longitude": 0},
        {"cidade": "X", "cidade_latitude": "1", "cidade_longitude": 0},
        {"cidade": "", "cidade_latitude": 1, "cidade_longitude": 1},
        {"cidade": "X" * 200, "cidade_latitude": 1, "cidade_longitude": 1},
        {"cidade": "X", "cidade_latitude": True, "cidade_longitude": 1},
    ],
)
def test_cidade_invalida_no_arquivo_e_ignorada(campos):
    dados = {**config.para_dados(config.padrao()), **campos}

    ajustes = config.de_dados(dados)

    assert ajustes.cidade == "" and ajustes.cidade_latitude is None


# --- painel ---


@pytest.fixture
def painel():
    from app.painel_clima import PainelClima

    p = PainelClima()
    yield p
    p.fechar()


def test_painel_sem_cidade_mostra_conectar_e_nao_consulta(painel, rede):
    emitido = []
    painel.conectar.connect(lambda: emitido.append(1))

    painel.atualizar()
    painel.botao.click()

    assert "não conectado" in painel.local.text()
    assert not painel.botao.isHidden() and emitido == [1] and rede.urls == []


def test_painel_mostra_temperatura_condicao_e_extremos(painel, rede):
    escolher()
    rede.resposta = TEMPO

    painel.atualizar()

    assert esperar(lambda: painel.conteudo.text() == "27 °C")
    assert "Nublado" in painel.detalhe.text() and "Máx 32 °C" in painel.detalhe.text()
    assert painel.local.text() == "Curitiba, Paraná, Brasil" and painel.botao.isHidden()


def test_painel_com_rede_fora_mostra_o_erro(painel, rede):
    escolher()
    rede.erro = urllib.error.URLError("sem rede")

    painel.atualizar()

    assert esperar(lambda: "serviço de clima" in painel.detalhe.text())
    assert painel._busca is None  # a próxima consulta pode começar


def test_cidade_removida_durante_a_consulta_volta_para_conectar(painel, monkeypatch):
    escolher()

    def lenta(lat, lon):
        config.salvar(config.padrao())  # o usuário remove a cidade enquanto a rede responde
        return clima.Clima(1, "Céu limpo", 0, 2)

    monkeypatch.setattr(clima, "agora", lenta)

    painel.atualizar()

    assert esperar(lambda: "não conectado" in painel.local.text())


def test_janela_tem_o_painel_so_na_coluna_larga():
    from app.janela import Janela

    j = Janela()
    try:
        j.show()
        j.resize(1400, 800)
        assert not j.painel_clima.isHidden()
        j.resize(1100, 700)
        assert j.painel_clima.isHidden()
    finally:
        j.close()


# --- AJUSTES ---


def test_campo_busca_escolhe_a_primeira_e_o_usuario_troca(rede):
    from app.configuracoes import CampoDeCidade

    rede.resposta = {
        "results": [
            {"name": "A", "latitude": 1, "longitude": 2},
            {"name": "B", "latitude": 3, "longitude": 4},
        ]
    }
    campo = CampoDeCidade(config.padrao())
    assert campo.valor() == ("", None, None) and not campo.botao_remover.isEnabled()

    campo.nome.setText("ab")
    campo.nome.returnPressed.emit()
    assert esperar(lambda: campo.valor()[0] == "A")
    campo.resultados.setCurrentIndex(1)
    campo._escolher()

    assert campo.valor() == ("B", 3.0, 4.0)
    campo.remover()
    assert campo.valor() == ("", None, None)


def test_campo_cidade_inexistente_avisa_e_mantem_a_atual(rede):
    from app.configuracoes import CampoDeCidade

    escolher()
    rede.resposta = {}
    campo = CampoDeCidade(config.carregar())

    campo.nome.setText("zzzzqq")
    campo.buscar()

    assert esperar(lambda: "Não achei" in campo.recusa.text())
    assert campo.valor()[0] == "Curitiba, Paraná, Brasil"


def test_salvar_em_ajustes_grava_a_cidade(rede):
    from app.configuracoes import Configuracoes

    ajustes = config.padrao()
    dialogo = Configuracoes(ajustes)
    dialogo.aparencia.cidade._atual = ("Curitiba, Paraná, Brasil", -25.4, -49.2)

    assert dialogo.salvar()

    assert config.carregar().cidade == "Curitiba, Paraná, Brasil"
    assert ajustes.cidade_latitude == -25.4
    dialogo.done(0)


# --- Desk ---


def test_desk_inclui_o_clima_so_com_cidade(rede):
    rede.resposta = TEMPO
    registro = Registro()

    _, sem = registro.executar("bom_dia", {}, Contexto())
    assert "Clima" not in sem and "AJUSTES" in sem and rede.urls == []

    escolher()
    ok, com = registro.executar("bom_dia", {}, Contexto())

    assert ok and "Clima em Curitiba, Paraná, Brasil:\n27 °C · Nublado" in com


def test_desk_so_com_clima_funciona_sem_outlook(rede):
    escolher()
    rede.resposta = TEMPO

    ok, texto = Registro().executar("bom_dia", {}, Contexto())

    assert ok and "Agenda" not in texto and "E-mails" not in texto


def test_desk_com_clima_fora_mostra_o_resto(rede, monkeypatch):
    from app.tools import outlook

    atual = config.padrao()
    atual.cidade, atual.cidade_latitude, atual.cidade_longitude = "C", 1.0, 2.0
    atual.contas_liberadas = ("eu@exemplo.com",)
    config.salvar(atual)
    rede.erro = urllib.error.URLError("sem rede")
    monkeypatch.setattr(outlook, "agenda", lambda: [])
    monkeypatch.setattr(outlook, "listar", lambda periodo: [])

    ok, texto = Registro().executar("bom_dia", {}, Contexto())

    assert ok and "serviço de clima" in texto and "nenhum compromisso" in texto


def test_desk_abre_sozinho_so_com_cidade():
    from app import desk

    ajustes = config.padrao()
    assert not desk.primeira_do_dia(ajustes)
    ajustes.cidade = "Curitiba"
    assert desk.primeira_do_dia(ajustes)
