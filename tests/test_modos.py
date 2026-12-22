"""Modo AUTO e sugestão do perfil Pesado (RF-14)."""

import time

import httpx2 as httpx
import openai
import pytest
from PySide6.QtWidgets import QApplication

from app import config, llm, modos
from app import janela as modulo_janela
from app.janela import Janela
from app.skills import SEM_AUTORIZACAO, Registro


@pytest.fixture(scope="module")
def registro():
    return Registro()


@pytest.mark.parametrize(
    ("texto", "acao"),
    [
        ("abrir Chrome", "abrir_app"),
        ("abre o bloco de notas", "abrir_app"),
        ("listar arquivos", "listar_arquivos"),
        ("ler arquivo notas.txt", "ler_arquivo"),
        ('ler arquivo "minhas notas.txt"', "ler_arquivo"),
        ("listar e-mails de hoje", "listar_emails"),
        ("bom dia", "bom_dia"),
    ],
)
def test_comando_conhecido_vai_direto(registro, texto, acao):
    assert modos.comando_direto(registro, texto)[0] == acao


@pytest.mark.parametrize(
    "texto",
    [
        "organize minha semana",
        "abre o Chrome e pesquisa o preço do dólar",
        "abre o Word",
        "leia o arquivo notas.txt e me diga o que tem",
        "crie um arquivo frutas.txt com uma lista de dez frutas",
        "anota os pontos principais desta conversa",
        "pesquise uma receita de bolo e resuma",
        "busca nas notas o que decidi sobre a Ana",
        "leia a página https://exemplo.com",
    ],
)
def test_pedido_que_precisa_ser_entendido_vai_ao_agente(registro, texto):
    assert modos.comando_direto(registro, texto) is None


def test_complexidade_e_repeticao():
    assert modos.parece_complexo("Organize minha semana")
    assert modos.parece_complexo("faça uma ESTRATÉGIA de estudo")
    assert modos.parece_complexo("a" * modos.LONGO)
    assert not modos.parece_complexo("qual é a capital do Ceará?")
    assert modos.mesmo_pedido("Qual é a capital?", "qual e a CAPITAL")
    assert not modos.mesmo_pedido("e agora?", "qual é a capital?")
    assert not modos.mesmo_pedido("?", "!")


@pytest.fixture
def cena(monkeypatch):
    """Janela sem rede. `cena.falso` faz o papel do modelo; `usados` guarda (perfil, histórico)."""
    app = QApplication.instance() or QApplication([])
    janela = Janela()
    janela.config.perfis["pesado"] = config.Perfil("pesado", url="http://localhost:1/v1")
    janela.modo_agente.setChecked(True)

    class Cena:
        usados: list = []
        falso = staticmethod(lambda perfil, extras: f"do {perfil.nome}")

        def esperar(self):
            prazo = time.monotonic() + 10
            while janela._pedido is not None and time.monotonic() < prazo:
                app.processEvents()
            assert janela._pedido is None

        def enviar(self, texto):
            janela.entrada.setPlainText(texto)
            janela.enviar()
            self.esperar()

        def repetir(self):
            janela.cartao_do_pesado.botao.click()
            self.esperar()

        @property
        def sugeriu(self):
            return not janela.cartao_do_pesado.isHidden()

    cena = Cena()
    cena.usados = []
    cena.janela = janela

    def conversar(cliente, historico, perfil, **extras):
        cena.usados.append((perfil.nome, [m["content"] for m in historico]))
        return cena.falso(perfil, extras)

    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda perfil: None)
    monkeypatch.setattr(modulo_janela, "conversar", conversar)
    yield cena
    janela.close()


def _ferramenta(nome, ok, mensagem):
    def falso(perfil, extras):
        extras["ao_usar_ferramenta"](nome, "{}")
        extras["ao_terminar_ferramenta"](ok, mensagem)
        return "pronto"

    return falso


def test_auto_escolhe_entre_direto_e_agente(cena, monkeypatch):
    executados = []
    monkeypatch.setattr(
        cena.janela.registro,
        "executar",
        lambda nome, *_: (executados.append(nome) or True, "Abri."),
    )
    cena.janela.modo_auto.setChecked(True)

    cena.enviar("abrir Chrome")
    assert executados == ["abrir_app"] and cena.usados == [] and not cena.sugeriu
    cena.enviar("organize minha semana")
    assert executados == ["abrir_app"] and [p for p, _ in cena.usados] == ["rapido"]


def test_repetir_vale_so_para_o_pedido_e_troca_a_resposta(cena):
    cena.falso = lambda perfil, _: llm.SEM_RESPOSTA if perfil.nome == "rapido" else "resolvido"
    cena.enviar("quem foi Ada Lovelace?")
    assert cena.sugeriu and len(cena.usados) == 1  # só perguntou

    cena.repetir()

    assert cena.usados[1] == ("pesado", ["quem foi Ada Lovelace?"])
    assert cena.janela.config.ativo == "rapido" and not cena.sugeriu
    assert [m["content"] for m in cena.janela.historico.para_llm()] == [
        "quem foi Ada Lovelace?",
        "resolvido",
    ]
    assert cena.janela.historico.mensagens[-1]["perfil"] == "pesado"


def test_sugere_quando_a_ferramenta_da_erro(cena):
    cena.falso = _ferramenta("ler_arquivo", False, "O arquivo não existe.")
    cena.enviar("leia x")
    assert cena.sugeriu and "se repetir" not in cena.janela.cartao_do_pesado.texto.text()


def test_ferramenta_que_se_recuperou_nao_sugere(cena):
    def falso(perfil, extras):
        _ferramenta("ler_arquivo", False, "O arquivo não existe.")(perfil, extras)
        return _ferramenta("listar_arquivos", True, "a.txt")(perfil, extras)

    cena.falso = falso
    cena.enviar("leia x")
    assert not cena.sugeriu


def test_recusa_do_usuario_nao_e_falha_do_modelo(cena):
    cena.falso = _ferramenta("criar_arquivo", False, SEM_AUTORIZACAO)
    cena.enviar("crie x")
    assert not cena.sugeriu


def test_avisa_que_uma_acao_feita_pode_se_repetir(cena):
    def falso(perfil, extras):
        _ferramenta("criar_arquivo", True, "Criado.")(perfil, extras)
        return llm.PAROU_NOS_PASSOS

    cena.falso = falso
    cena.enviar("crie x")
    assert "pode se repetir" in cena.janela.cartao_do_pesado.texto.text()


def test_sugere_no_pedido_repetido_e_no_complexo(cena):
    cena.enviar("qual é a capital do Ceará?")
    assert not cena.sugeriu
    cena.enviar("Qual é a capital do Ceará")
    assert cena.sugeriu and "repetiu" in cena.janela.cartao_do_pesado.texto.text()
    cena.enviar("oi")
    assert not cena.sugeriu
    cena.enviar("organize minha semana")
    assert cena.sugeriu and "complexo" in cena.janela.cartao_do_pesado.texto.text()


@pytest.mark.parametrize(("codigo", "sugere"), [(500, True), (429, False), (401, False)])
def test_erro_do_provedor(cena, codigo, sugere):
    classe = {
        500: openai.InternalServerError,
        429: openai.RateLimitError,
        401: openai.AuthenticationError,
    }[codigo]

    def falso(perfil, _):
        pedido = httpx.Request("POST", "https://x.test")
        raise classe("x", response=httpx.Response(codigo, request=pedido), body=None)

    cena.falso = falso
    cena.enviar("oi")
    assert cena.sugeriu is sugere


@pytest.mark.parametrize("caso", ["desligada", "ativo pesado", "sem chave", "perfis iguais"])
def test_quando_nao_sugerir(cena, caso):
    ajustes = cena.janela.config
    cena.falso = lambda *_: llm.SEM_RESPOSTA
    if caso == "desligada":
        ajustes.sugerir_pesado = False
    elif caso == "ativo pesado":
        ajustes.ativo = "pesado"
    elif caso == "sem chave":
        ajustes.perfis["pesado"] = config.Perfil("pesado", url="https://outro.test/v1")
    else:
        ajustes.perfis["pesado"] = config.Perfil("pesado")
    cena.enviar("oi")
    assert not cena.sugeriu


def test_pedido_apagado_do_historico_nao_e_refeito(cena):
    cena.falso = lambda *_: llm.SEM_RESPOSTA
    cena.enviar("oi")
    cena.janela.historico.limpar()
    cena.repetir()
    assert len(cena.usados) == 1


def test_opcao_vem_ligada_e_e_salva(cena):
    assert config.padrao().sugerir_pesado
    dialogo = modulo_janela.Configuracoes(cena.janela.config, cena.janela)
    dialogo.sugerir.setChecked(False)
    assert dialogo.salvar() and not config.carregar().sugerir_pesado


@pytest.mark.parametrize("estado", ["ocioso", "confirmacao", "offline"])
def test_cabecalho_cabe_na_largura_minima(cena, estado):
    """Com o AUTO, nenhum texto do cabeçalho pode ser cortado na janela menor."""
    janela = cena.janela
    janela.resize(1000, 640)
    janela.show()
    if estado == "offline":
        janela.definir_offline(True)
    else:
        janela._definir_estado(estado)
    QApplication.processEvents()
    botoes = (*janela.modos.buttons(), janela.botao_microfone, janela.ajustes, janela.tentar)
    for parte in (*botoes, janela.indicador):
        assert parte.isHidden() or parte.width() >= parte.sizeHint().width()
