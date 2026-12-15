import json
import logging
import os
import time

import pytest
from PySide6.QtWidgets import QApplication

from app import config, filtro, llm, registros
from app import janela as modulo_janela
from app.configuracoes import Configuracoes
from app.confirmacao import Confirmacao
from app.janela import Janela, descrever_chamada
from app.permissoes import Modo, Nivel, Pergunta, pode_lembrar, precisa_confirmar
from app.skills import Acao, Contexto, Habilidade, Registro
from tests.test_app import PERFIL, ClienteFalso, _chamada, _diz, _pede, registro_falso

APP = QApplication.instance() or QApplication([])
# CPF, CNPJ, cartão e chaves abaixo são inventados para os testes.
CHAVE = "nvapi-abcdefghijklmnop1234"


@pytest.mark.parametrize(
    ("modo", "nivel", "confirma", "lembra"),
    [
        (Modo.RIGOROSO, Nivel.LEITURA, False, False),
        (Modo.RIGOROSO, Nivel.ALTERA, True, False),
        (Modo.RIGOROSO, Nivel.IRREVERSIVEL, True, False),
        (Modo.EQUILIBRADO, Nivel.LEITURA, False, False),
        (Modo.EQUILIBRADO, Nivel.ALTERA, True, True),
        (Modo.EQUILIBRADO, Nivel.IRREVERSIVEL, True, False),
        (Modo.MINIMO, Nivel.LEITURA, False, False),
        (Modo.MINIMO, Nivel.ALTERA, False, False),
        (Modo.MINIMO, Nivel.IRREVERSIVEL, True, False),
    ],
)
def test_regra_de_confirmacao(modo, nivel, confirma, lembra):
    assert precisa_confirmar(modo, nivel, lembrada=False) is confirma
    assert pode_lembrar(modo, nivel) is lembra


def test_lembrada_so_vale_no_equilibrado_e_nunca_para_irreversivel():
    assert not precisa_confirmar(Modo.EQUILIBRADO, Nivel.ALTERA, lembrada=True)
    assert precisa_confirmar(Modo.RIGOROSO, Nivel.ALTERA, lembrada=True)
    assert precisa_confirmar(Modo.EQUILIBRADO, Nivel.IRREVERSIVEL, lembrada=True)


def _registro(nivel):
    acao = Acao("agir", "teste", nivel, lambda args, _: (True, "feito"))
    return Registro([Habilidade("Teste", "teste", (acao,))])


def _perguntas(registro, contexto, vezes, resposta=(True, True)):
    perguntas = []

    def confirmar(pergunta):
        perguntas.append(pergunta)
        return resposta

    for _ in range(vezes):
        registro.executar("agir", "{}", contexto, confirmar)
    return perguntas


def test_lembrar_vale_ate_uma_nova_sessao():
    registro = _registro(Nivel.ALTERA)
    contexto = Contexto()

    assert len(_perguntas(registro, contexto, 3)) == 1
    assert len(_perguntas(registro, Contexto(), 1)) == 1


def test_recusa_nunca_e_lembrada():
    perguntas = _perguntas(_registro(Nivel.ALTERA), Contexto(), 2, resposta=(False, True))

    assert len(perguntas) == 2


@pytest.mark.parametrize("modo", list(Modo))
def test_irreversivel_pergunta_sempre(modo):
    perguntas = _perguntas(_registro(Nivel.IRREVERSIVEL), Contexto(modo), 2)

    assert len(perguntas) == 2 and not perguntas[0].pode_lembrar


@pytest.mark.parametrize(
    ("texto", "segredo"),
    [
        (f"minha chave é {CHAVE}", CHAVE),
        ("CPF 123.456.789-00.", "123.456.789-00"),
        ("cpf 52998224725", "52998224725"),
        ("CNPJ 12.345.678/0001-95", "12.345.678/0001-95"),
        ("novo CNPJ 12.ABC.345/01DE-35", "12.ABC.345/01DE-35"),
        ("cnpj 11222333000181", "11222333000181"),
        ("cartão 4111 1111 1111 1111.", "4111 1111 1111 1111"),
        ("senha: Tr0ca!me", "Tr0ca!me"),
        ("a senha do wifi é batata", "batata"),
        ('{"password": "com espaço aqui"}', "com espaço aqui"),
        ("DB_PASSWORD=hunter2", "hunter2"),
        ("API_KEY=abcdefgh", "abcdefgh"),
        ("Authorization: Bearer abcdefghijklmnopqrstu", "abcdefghijklmnopqrstu"),
        ("postgres://dono:s3gredo@localhost/db", "s3gredo"),
        ("ghp_abcdefghijklmnopqrstuvwxyz0123", "ghp_abcdefghijklmnopqrstuvwxyz0123"),
        ("-----BEGIN PRIVATE KEY-----\nMIIabc\n-----END PRIVATE KEY-----", "MIIabc"),
    ],
)
def test_mascara_segredos(texto, segredo):
    mascarado = filtro.ocultar(texto)

    assert segredo not in mascarado
    assert "ocult" in mascarado
    assert filtro.ocultar(mascarado) == mascarado


@pytest.mark.parametrize(
    "texto",
    [
        "telefone (85) 99999-1234, data 12/12/2026, hora 01:36:24",
        "pedido 12345678901234 e protocolo 11111111111",
        "max_tokens=1024, a chave: consistência, palavra-chave: python",
        "número 4111 1111 1111 1112 não é cartão",
        "versão 3.14.2 em https://exemplo.com/artigo/2026",
    ],
)
def test_nao_mascara_texto_comum(texto):
    assert filtro.ocultar(texto) == texto


def test_mascara_chave_conhecida_e_variavel_do_ambiente(monkeypatch):
    monkeypatch.setenv("MEU_TOKEN", "valor-do-ambiente")

    texto = filtro.ocultar(
        "a: formato-proprio-123 b: valor-do-ambiente", None, ["formato-proprio-123"]
    )

    assert "formato-proprio" not in texto and "do-ambiente" not in texto


def test_chave_e_cpf_chegam_mascarados_ao_modelo():
    cliente = ClienteFalso(_diz("ok"))
    avisos = []
    historico = [{"role": "user", "content": f"chave {CHAVE} e CPF 123.456.789-00"}]

    llm.conversar(cliente, historico, PERFIL, ao_ocultar=avisos.append)

    enviado = json.dumps(cliente.pedidos, ensure_ascii=False)
    assert CHAVE not in enviado and "123.456.789-00" not in enviado
    assert "[chave oculta]" in enviado and "[CPF oculto]" in enviado
    assert filtro.resumir(avisos[-1]) == "1 × CPF, 1 × chave"
    assert CHAVE in historico[0]["content"]  # a conversa na tela não muda


def test_resultado_de_ferramenta_tambem_e_mascarado():
    cliente = ClienteFalso(_pede(_chamada('{"nome": "paint"}')), _diz("ok"))
    registro = registro_falso(lambda _: (True, "CPF do cliente: 123.456.789-00"), externo=True)

    llm.conversar(cliente, [], PERFIL, registro=registro)

    assert "123.456.789-00" not in cliente.pedidos[1][-1]["content"]


def test_descricao_da_chamada_nao_mostra_segredo_nem_conteudo():
    curta, completa = descrever_chamada(
        "criar_arquivo", {"caminho": "senha: abc123", "conteudo": "segredo"}
    )

    assert "abc123" not in curta + completa
    assert "<7 caracteres>" in completa
    assert descrever_chamada("x", "isto não é json")[1] == "Argumentos inválidos."


def test_log_em_arquivo_mascara_e_nao_copia_conteudo_externo(monkeypatch):
    raiz = logging.getLogger()
    antes, nivel = raiz.handlers[:], raiz.level
    try:
        registros.configurar(30)
        registro = registro_falso(lambda _: (True, "conteúdo do arquivo"), externo=True)
        registro.executar("abrir_app", {"nome": f"{CHAVE}"}, Contexto())
        try:
            raise ValueError("CPF 123.456.789-00")
        except ValueError:
            logging.getLogger("teste").exception("falhou")
        for destino in raiz.handlers:
            destino.flush()
        gravado = (registros.pasta() / registros.ARQUIVO).read_text(encoding="utf-8")
    finally:
        for destino in raiz.handlers:
            destino.close()
        raiz.handlers[:] = antes
        raiz.setLevel(nivel)

    assert "abrir_app ok: <19 caracteres>" in gravado
    assert CHAVE not in gravado and "123.456.789-00" not in gravado
    assert "conteúdo do arquivo" not in gravado


def test_apaga_logs_vencidos():
    registros.pasta().mkdir(parents=True)
    velho = registros.pasta() / f"{registros.ARQUIVO}.2026-01-01"
    novo = registros.pasta() / registros.ARQUIVO
    for arquivo in (velho, novo):
        arquivo.write_text("x", encoding="utf-8")
    passado = time.time() - 31 * 86400
    os.utime(velho, (passado, passado))

    registros.apagar_antigos(30)

    assert not velho.exists() and novo.exists()


def test_config_antiga_mantem_os_perfis():
    config.caminho().parent.mkdir(parents=True)
    perfil = {"url": config.URL_NVIDIA, "modelo": "meu/modelo", "suporta_ferramentas": True}
    antigo = {"ativo": "pesado", "perfis": {"rapido": perfil, "pesado": perfil}}
    config.caminho().write_text(json.dumps(antigo), encoding="utf-8")

    lido = config.carregar()

    assert lido.ativo == "pesado" and lido.perfil_ativo.modelo == "meu/modelo"
    assert lido.modo_confirmacao is Modo.EQUILIBRADO and lido.retencao_dias == 30


def test_config_guarda_modo_e_retencao_e_recusa_valor_invalido():
    salvo = config.padrao()
    salvo.modo_confirmacao, salvo.retencao_dias = Modo.RIGOROSO, 7
    config.salvar(salvo)
    assert config.carregar() == salvo

    dados = json.loads(config.caminho().read_text(encoding="utf-8"))
    dados.update(modo_confirmacao="nunca", retencao_dias=0)
    config.caminho().write_text(json.dumps(dados), encoding="utf-8")
    assert config.carregar() == config.padrao()


def test_aba_seguranca_salva_o_modo():
    atual = config.padrao()
    dialogo = Configuracoes(atual)
    dialogo.seguranca.modos[Modo.MINIMO].setChecked(True)
    dialogo.seguranca.retencao.setValue(10)

    assert dialogo.salvar()
    assert (atual.modo_confirmacao, atual.retencao_dias) == (Modo.MINIMO, 10)
    assert config.carregar().modo_confirmacao is Modo.MINIMO


@pytest.mark.parametrize("lembravel", [True, False])
def test_cartao_de_confirmacao(lembravel):
    pergunta = Pergunta("Criar x", "conteúdo", Nivel.ALTERA, Modo.EQUILIBRADO, lembravel)

    cartao = Confirmacao(pergunta, ocultados=2)

    assert cartao.cancelar.isDefault() and not cartao.confirmar.autoDefault()
    assert cartao.caixa_lembrar.isVisibleTo(cartao) is lembravel
    assert not cartao.lembrar
    assert "ALTERA" in cartao.nivel.text() and "2 segredos" in cartao.segredos.text()


def _esperar(janela):
    prazo = time.monotonic() + 10
    while janela._pedido is not None and time.monotonic() < prazo:
        APP.processEvents()


def test_linha_do_tempo_e_selo_no_modo_agente(monkeypatch):
    cliente = ClienteFalso(_pede(_chamada('{"nome": "paint"}')), _diz("Pronto."))
    monkeypatch.setattr(modulo_janela, "criar_cliente", lambda perfil: cliente)
    janela = Janela()
    janela.registro = registro_falso(lambda _: (True, "Abri."))
    janela.modo_agente.setChecked(True)

    janela.entrada.setPlainText("abre o paint, meu CPF é 123.456.789-00")
    janela.enviar()
    _esperar(janela)

    passos = janela.linha_do_tempo.passos
    assert [(p.texto, p.estado) for p in passos] == [
        ("pensando", "ok"),
        ('abrir_app("paint")', "ok"),
        ("resposta", "ok"),
    ]
    assert "Abri." in passos[1].detalhe.toPlainText()
    assert not janela.selo.isHidden() and "1 segredo" in janela.selo.text()
    janela.close()


def test_linha_do_tempo_no_modo_comando_marca_a_falha():
    janela = Janela()
    janela.registro = registro_falso(lambda _: (False, "Não encontrei."))
    janela.modo_comando.setChecked(True)

    janela.entrada.setPlainText("abrir x")
    janela.enviar()
    _esperar(janela)

    assert [p.estado for p in janela.linha_do_tempo.passos] == ["falha"]
    assert janela.selo.isHidden()
    janela.close()


def test_janela_lembra_a_confirmacao_na_sessao(monkeypatch, pasta_orion):
    pedidos = []

    class Dialogo:
        lembrar = True
        opcao_marcada = False

        def __init__(self, pergunta, ocultados, parent):
            pedidos.append(pergunta)

        def exec(self):
            return 1

        def deleteLater(self):
            pass

    monkeypatch.setattr(modulo_janela, "Confirmacao", Dialogo)
    janela = Janela()
    janela.modo_comando.setChecked(True)

    for nome in ("a.txt", "b.txt"):
        janela.entrada.setPlainText(f"criar arquivo {nome} com x")
        janela.enviar()
        _esperar(janela)

    assert len(pedidos) == 1
    assert (pasta_orion / "b.txt").exists()
    janela.close()


@pytest.mark.parametrize("trecho", ["a", "0123456789abcdef", "a.", "eyJ-", "senha", "x://", "sk-"])
def test_filtro_nao_trava_com_texto_longo(trecho):
    texto = (trecho * 40_000)[:40_000]
    inicio = time.perf_counter()

    filtro.ocultar(texto)

    assert time.perf_counter() - inicio < 1


def test_variavel_pwd_nao_mascara_a_pasta_atual(monkeypatch):
    monkeypatch.setenv("OLDPWD", "C:/projetos/orion")

    assert filtro.ocultar("salvo em C:/projetos/orion") == "salvo em C:/projetos/orion"
