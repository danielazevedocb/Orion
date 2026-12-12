import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from app import abrir_app as ferramenta
from app import janela as modulo_janela
from app import llm
from app.janela import Janela, comando_direto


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
        ("abrir calculadora", "calculadora"),
        ("Abre o Bloco de Notas", "bloco de notas"),
        ("como abrir uma conta?", None),
        ("abre o cmd", None),
    ],
)
def test_comando_direto(texto, esperado):
    assert comando_direto(texto) == esperado


def _resposta(conteudo=None, chamadas=None):
    mensagem = SimpleNamespace(content=conteudo, tool_calls=chamadas)
    return SimpleNamespace(choices=[SimpleNamespace(message=mensagem)])


def _chamada(argumentos, nome="abrir_app"):
    funcao = SimpleNamespace(name=nome, arguments=argumentos)
    return SimpleNamespace(id="c1", function=funcao)


class ClienteFalso:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._criar))

    def _criar(self, **parametros):
        self.pedidos.append(list(parametros["messages"]))
        return self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]


def test_loop_executa_ferramenta_e_devolve_resultado():
    cliente = ClienteFalso(
        _resposta(chamadas=[_chamada(json.dumps({"nome": "paint"}))]),
        _resposta("<think>x</think>Pronto."),
    )
    nomes = []

    def abrir(nome):
        nomes.append(nome)
        return True, "Abri paint."

    texto = llm.conversar(cliente, [{"role": "user", "content": "abre"}], abrir=abrir)

    assert texto == "Pronto."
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
        _chamada('{"nome": 3}'),
        _chamada("{}", nome="apagar_tudo"),
    ],
)
def test_chamada_invalida_volta_como_erro(chamada):
    cliente = ClienteFalso(_resposta(chamadas=[chamada]), _resposta("ok"))

    llm.conversar(cliente, [], abrir=pytest.fail)

    assert cliente.pedidos[1][-1]["content"].startswith("Erro")


def test_loop_tem_limite_de_passos():
    cliente = ClienteFalso(_resposta(chamadas=[_chamada('{"nome": "paint"}')]))

    texto = llm.conversar(cliente, [], abrir=lambda _: (True, "ok"))

    assert len(cliente.pedidos) == llm.LIMITE_PASSOS
    assert "limite" in texto


def test_sem_chave(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    with pytest.raises(llm.SemChave):
        llm.criar_cliente()


def test_resposta_do_worker_atualiza_a_janela_na_thread_principal(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    threads = []
    original = Janela._concluir

    def espiar(janela, resposta, estado, erro=False):
        threads.append(QThread.currentThread() == app.thread())
        original(janela, resposta, estado, erro)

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
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    enviados: list[list[dict]] = []

    def conversar(cliente, historico, **_):
        enviados.append(historico)
        return f"resposta {len(enviados)}"

    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda: None)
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


def test_modo_comando_nunca_chama_o_modelo(janela_falsa, monkeypatch):
    janela, enviar, enviados = janela_falsa
    janela.modo_comando.setChecked(True)
    abertos = []
    monkeypatch.setattr(
        modulo_janela, "abrir_app", lambda nome: (abertos.append(nome) or True, "Abri.")
    )

    enviar("abrir calculadora")
    enviar("qual é a capital do Ceará?")

    assert abertos == ["calculadora"]
    assert enviados == []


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
    janela.historico.adicionar("assistant", "Falta a chave", erro=True)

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
