import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from prototipo import abrir_app as ferramenta
from prototipo import llm
from prototipo.janela import Janela, comando_direto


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

    def espiar(janela, resposta, estado):
        threads.append(QThread.currentThread() == app.thread())
        original(janela, resposta, estado)

    monkeypatch.setattr(Janela, "_concluir", espiar)
    janela = Janela()
    janela.entrada.setPlainText("olá")
    janela.enviar()

    prazo = time.monotonic() + 10
    while janela._pedido is not None and time.monotonic() < prazo:
        app.processEvents()

    assert threads == [True]
    assert "Falta a chave" in janela.conversa.toPlainText()
    janela.close()
