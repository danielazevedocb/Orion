import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from app import janela as modulo_janela
from app import llm
from app.config import Perfil
from app.janela import Janela
from app.skills import Acao, Habilidade, Nivel, Registro
from app.tools import abrir_app as ferramenta


@pytest.fixture
def abertos(monkeypatch):
    """Impede que os testes abram programas de verdade."""
    registro: list[Path] = []
    monkeypatch.setattr(ferramenta, "localizar", lambda exe: Path("C:/falso") / exe)
    return registro


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Bloco de Notas", "bloco de notas"),
        ("o notepad.", "bloco de notas"),
        ("  Google   Chrome ", "chrome"),
        ("cmd", None),
        ("calc.exe & del", None),
        (r"C:\Windows\System32\cmd.exe", None),
    ],
)
def test_resolver_nome(texto, esperado):
    assert ferramenta.resolver_nome(texto) == esperado


def test_abre_somente_o_permitido(abertos):
    ok, _ = ferramenta.abrir_app("calculadora", iniciar=abertos.append)
    recusado, _ = ferramenta.abrir_app("powershell", iniciar=abertos.append)

    assert ok and not recusado
    assert [c.name for c in abertos] == ["calc.exe"]


def test_programa_ausente(monkeypatch):
    monkeypatch.setattr(ferramenta, "localizar", lambda exe: None)

    ok, mensagem = ferramenta.abrir_app("chrome", iniciar=pytest.fail)

    assert not ok
    assert "Não encontrei" in mensagem


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("abrir calculadora", ("abrir_app", {"nome": "calculadora"})),
        ("listar arquivos", ("listar_arquivos", {})),
        ("liste os arquivos da pasta notas", ("listar_arquivos", {"pasta": "notas"})),
        ("ler arquivo minha lista.txt", ("ler_arquivo", {"caminho": "minha lista.txt"})),
        (
            "criar arquivo a.txt com pão\ne leite",
            ("criar_arquivo", {"caminho": "a.txt", "conteudo": "pão\ne leite"}),
        ),
        ("pesquisar sobre PySide6", ("buscar_web", {"consulta": "PySide6"})),
        ("ler página https://exemplo.com/a", ("ler_pagina", {"url": "https://exemplo.com/a"})),
        ("como abrir uma conta?", None),
        ("qual é a capital do Ceará?", None),
    ],
)
def test_comando_direto(texto, esperado):
    assert Registro().interpretar(texto) == esperado


def registro_falso(executar, nivel=Nivel.LEITURA, externo=False):
    """Registro com uma ação abrir_app de mentira."""
    acao = Acao(
        nome="abrir_app",
        descricao="teste",
        nivel=nivel,
        executar=lambda args, _: executar(args["nome"]),
        parametros={"nome": {"type": "string"}},
        obrigatorios=("nome",),
        comandos=(re.compile(r"abrir (?P<nome>.+)$"),),
        externo=externo,
    )
    return Registro([Habilidade("Teste", "teste", (acao,))])


def proibido():
    return registro_falso(pytest.fail)


PERFIL = Perfil("rapido")


def _parte(conteudo=None, chamadas=None):
    delta = SimpleNamespace(content=conteudo, tool_calls=chamadas)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def _chamada(argumentos, nome="abrir_app", indice=0, identificador="c1"):
    funcao = SimpleNamespace(name=nome, arguments=argumentos)
    return SimpleNamespace(index=indice, id=identificador, function=funcao)


def _pede(*chamadas):
    return [_parte(chamadas=list(chamadas))]


def _diz(*pedacos):
    return [_parte(p) for p in pedacos]


class Fluxo(list):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


class ClienteFalso:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.parametros = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._criar))

    def _criar(self, **parametros):
        self.parametros.append(parametros)
        self.pedidos.append(list(parametros["messages"]))
        resposta = self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]
        return Fluxo(resposta)


def test_loop_executa_ferramenta_e_devolve_resultado():
    cliente = ClienteFalso(
        # argumentos partidos em dois pedaços, como no streaming
        _pede(_chamada('{"nome": ')) + _pede(_chamada('"paint"}', nome=None, identificador=None)),
        _diz("<thi", "nk>x</th", "ink>Pron", "to."),
    )
    nomes, pedacos = [], []

    def abrir(nome):
        nomes.append(nome)
        return True, "Abri paint."

    texto = llm.conversar(
        cliente,
        [{"role": "user", "content": "abre"}],
        PERFIL,
        registro=registro_falso(abrir),
        ao_receber_texto=pedacos.append,
    )

    assert texto == "Pronto."
    assert "".join(pedacos) == "Pronto."
    assert nomes == ["paint"]
    assert cliente.pedidos[1][-1] == {
        "role": "tool",
        "tool_call_id": "c1",
        "content": "Abri paint.",
    }


@pytest.mark.parametrize(
    "chamada",
    [
        _chamada("isto não é json"),
        _chamada("[]"),
        _chamada(json.dumps({"nome": 3})),
        _chamada("{}", nome="apagar_tudo"),
    ],
)
def test_chamada_invalida_volta_como_erro(chamada):
    cliente = ClienteFalso(_pede(chamada), _diz("ok"))

    llm.conversar(cliente, [], PERFIL, registro=proibido())

    assert cliente.pedidos[1][-1]["content"].startswith("Erro")


def test_loop_tem_limite_de_passos():
    cliente = ClienteFalso(_pede(_chamada('{"nome": "paint"}')))

    texto = llm.conversar(cliente, [], PERFIL, registro=registro_falso(lambda _: (True, "ok")))

    assert len(cliente.pedidos) == llm.LIMITE_PASSOS
    assert "limite" in texto


def test_perfil_sem_ferramentas_nao_as_envia_nem_executa():
    cliente = ClienteFalso(_diz("oi") + _pede(_chamada('{"nome": "paint"}')))

    texto = llm.conversar(
        cliente, [], Perfil("rapido", suporta_ferramentas=False), registro=proibido()
    )

    assert texto == "oi"
    assert "tools" not in cliente.parametros[0]


def test_ajustes_da_nvidia_nao_vao_a_outros_provedores():
    cliente = ClienteFalso(_diz("oi"))

    llm.conversar(cliente, [], Perfil("rapido", url="https://api.example.com/v1"))

    assert "extra_body" not in cliente.parametros[0]
    assert "temperature" not in cliente.parametros[0]


def test_cancelamento_interrompe_o_fluxo():
    cliente = ClienteFalso(_diz("a", "b"))

    assert llm.conversar(cliente, [], PERFIL, cancelado=lambda: True) == ""


def test_sem_chave():
    with pytest.raises(llm.SemChave):
        llm.criar_cliente(PERFIL)


def test_resposta_do_worker_atualiza_a_janela_na_thread_principal(monkeypatch):
    app = QApplication.instance() or QApplication([])
    threads = []
    original = Janela._concluir

    def espiar(janela, resposta, estado, enviar=True):
        threads.append(QThread.currentThread() == app.thread())
        original(janela, resposta, estado, enviar)

    monkeypatch.setattr(Janela, "_concluir", espiar)
    janela = Janela()
    janela.modo_agente.setChecked(True)
    janela.entrada.setPlainText("olá")
    janela.enviar()

    prazo = time.monotonic() + 10
    while janela._pedido is not None and time.monotonic() < prazo:
        app.processEvents()

    assert threads == [True]
    assert "Falta a chave" in janela.historico.mensagens[-1]["content"]
    janela.close()


@pytest.fixture
def janela_falsa(monkeypatch):
    """Janela sem rede: registra o que seria enviado ao modelo."""
    app = QApplication.instance() or QApplication([])
    enviados: list[list[dict]] = []

    def conversar(cliente, historico, **_):
        enviados.append(historico)
        return f"resposta {len(enviados)}"

    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda perfil: None)
    monkeypatch.setattr(modulo_janela, "conversar", conversar)
    janela = Janela()

    def enviar(texto):
        janela.entrada.setPlainText(texto)
        janela.enviar()
        prazo = time.monotonic() + 10
        while janela._pedido is not None and time.monotonic() < prazo:
            app.processEvents()

    yield janela, enviar, enviados
    janela.close()


def test_modo_agente_sempre_chama_o_modelo(janela_falsa):
    janela, enviar, enviados = janela_falsa
    janela.modo_agente.setChecked(True)

    enviar("abrir calculadora")

    assert enviados == [[{"role": "user", "content": "abrir calculadora"}]]


def test_modo_comando_nunca_chama_o_modelo(janela_falsa):
    janela, enviar, enviados = janela_falsa
    janela.modo_comando.setChecked(True)
    abertos = []
    janela.registro = registro_falso(lambda nome: (abertos.append(nome) or True, "Abri."))

    enviar("abrir calculadora")
    enviar("qual é a capital do Ceará?")

    assert abertos == ["calculadora"]
    assert enviados == []
    assert [m["content"] for m in janela.historico.para_llm()] == ["abrir calculadora", "Abri."]


def test_comando_que_falha_nao_vai_ao_modelo(janela_falsa):
    janela, enviar, _ = janela_falsa
    janela.modo_comando.setChecked(True)
    janela.registro = registro_falso(lambda _: (False, "Não encontrei."))

    enviar("abrir calculadora")

    assert janela.historico.mensagens[-1]["content"] == "Não encontrei."
    assert janela.historico.para_llm() == []


def test_conteudo_externo_de_comando_nao_vai_ao_modelo(janela_falsa):
    janela, enviar, _ = janela_falsa
    janela.modo_comando.setChecked(True)

    enviar("listar arquivos")

    assert "vazia" in janela.historico.mensagens[-1]["content"]
    assert janela.historico.para_llm() == []


@pytest.mark.parametrize("autorizar", [True, False])
def test_criar_arquivo_espera_a_confirmacao(janela_falsa, monkeypatch, pasta_orion, autorizar):
    janela, enviar, _ = janela_falsa
    janela.modo_comando.setChecked(True)
    pedidos = []

    class Dialogo:
        lembrar = False
        opcao_marcada = False

        def __init__(self, pergunta, ocultados, parent):
            pedidos.append(pergunta)

        def exec(self):
            return 1 if autorizar else 0

        def deleteLater(self):
            pass

    monkeypatch.setattr(modulo_janela, "Confirmacao", Dialogo)

    enviar("criar arquivo notas.txt com comprar café")

    assert pedidos[0].nivel is Nivel.ALTERA and pedidos[0].detalhe == "comprar café"
    assert (pasta_orion / "notas.txt").exists() is autorizar


def test_fechar_com_confirmacao_pendente_nao_trava(janela_falsa, monkeypatch, pasta_orion):
    janela, _, _ = janela_falsa
    janela.modo_comando.setChecked(True)
    # A janela nunca responde: o fechamento precisa destravar a thread sozinho.
    monkeypatch.setattr(Janela, "_ao_pedir_confirmacao", lambda *_: None)
    janela.entrada.setPlainText("criar arquivo notas.txt com x")
    janela.enviar()
    pedido = janela._pedido

    janela.close()

    assert pedido.isFinished()
    assert not (pasta_orion / "notas.txt").exists()


def test_edicao_e_exclusao_mudam_o_que_vai_ao_modelo(janela_falsa):
    janela, enviar, enviados = janela_falsa
    janela.modo_agente.setChecked(True)
    enviar("primeira")
    janela.historico.editar(0, "editada")
    janela.historico.apagar(1)

    enviar("segunda")

    assert [m["content"] for m in enviados[-1]] == ["editada", "segunda"]
    janela.historico.limpar()
    assert janela.historico.para_llm() == []


def test_avisos_de_erro_nao_vao_ao_modelo(janela_falsa):
    janela, _, _ = janela_falsa
    janela.historico.adicionar("user", "oi")
    janela.historico.adicionar("assistant", "Falta a chave", enviar=False)

    assert janela.historico.para_llm() == [{"role": "user", "content": "oi"}]


def test_historico_bloqueado_durante_pedido(janela_falsa):
    janela, _, _ = janela_falsa
    janela.historico.adicionar("user", "oi")
    janela.historico.bloquear(True)

    janela.historico.limpar()

    assert len(janela.historico.mensagens) == 1


def test_fontes_embutidas_carregam(janela_falsa):
    from app import tema

    assert tema.FONTE_LOGO == "Orbitron"
    assert tema.FONTE_TITULO == "Rajdhani"


def test_dialogos_do_historico_em_portugues(janela_falsa):
    janela, _, _ = janela_falsa
    janela.historico.adicionar("user", "oi")

    limpeza, apagar = janela.historico._criar_dialogo_de_limpeza()
    edicao = janela.historico._criar_dialogo_de_edicao("oi")

    assert apagar.text() == "Apagar 1 mensagem"
    assert limpeza.defaultButton().text() == "Cancelar"
    assert (edicao.okButtonText(), edicao.cancelButtonText()) == ("Salvar", "Cancelar")


@pytest.mark.parametrize("marcada", [True, False])
def test_caixa_confidencial_do_cartao_chega_a_gravacao(janela_falsa, monkeypatch, marcada):
    from test_gravacao import AudioFalso, Relogio

    from app.voice.captura import Gravador

    janela, enviar, _ = janela_falsa
    janela.modo_comando.setChecked(True)
    relogio = Relogio()
    janela.gravador = Gravador(AudioFalso(relogio=relogio), relogio)
    janela.contexto.gravador = janela.gravador

    class Dialogo:
        lembrar = False
        opcao_marcada = marcada

        def __init__(self, pergunta, ocultados, parent):
            pass

        def exec(self):
            return 1

        def deleteLater(self):
            pass

    monkeypatch.setattr(modulo_janela, "Confirmacao", Dialogo)

    enviar("gravar reunião")

    assert janela.gravador.ativa
    assert janela.gravador.parar().confidencial is marcada
