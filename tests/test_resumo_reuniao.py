"""Resumo de reuniões (v2, fase 7c): partes, confidencialidade, ata e a ferramenta."""

import pytest

from app import config, llm
from app.config import Config, Perfil
from app.permissoes import Modo, Nivel
from app.skills import Contexto, Registro
from app.tools import arquivos
from app.voice import resumo, reuniao

ATA = """---
tipo: reuniao
data: 2026-12-15T10:00:00
duracao: 00:30:00
confidencial: {conf}
titulo: "Planejamento"
---

# Planejamento

## Transcrição

**[00:00:01] Você:** Vamos fechar o prazo para sexta.

**[00:00:09] Participantes:** Ana cuida do relatório até quinta. Minha chave é nvapi-{chave}.
"""
CHAVE = "A" * 40


def escrever_ata(conf="sim", nome="2026-12-15_1000 Planejamento.md"):
    pasta = reuniao.pasta_das_atas()
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_text(ATA.format(conf=conf, chave=CHAVE), encoding="utf-8")
    return caminho


class Modelo:
    """Substitui llm.completar: registra o que o modelo recebeu."""

    def __init__(self, resposta="### Pontos principais\n- ok"):
        self.chamadas: list[tuple[str, str, int]] = []
        self.resposta = resposta

    def __call__(self, cliente, perfil, instrucao, material, limite, cancelado, consumir):
        self.chamadas.append((instrucao, material, limite))
        return self.resposta


@pytest.fixture
def modelo(monkeypatch):
    falso = Modelo()
    monkeypatch.setattr(llm, "completar", falso)
    monkeypatch.setattr(llm, "criar_cliente", lambda perfil, chave=None, timeout=30.0: object())
    return falso


def salvar_perfis(local: bool, ativo_local: bool = False):
    padrao = config.padrao()
    if local:
        padrao.perfis["pesado"] = Perfil("pesado", "http://localhost:11434/v1", "llama")
    padrao.ativo = "pesado" if ativo_local else "rapido"
    config.salvar(padrao)


def executar(contexto=None, modo=Modo.RIGOROSO, autorizar=True, acompanhar=False):
    contexto = contexto or Contexto(modo)
    perguntas = []

    def confirmar(pergunta):
        perguntas.append(pergunta)
        return autorizar, False, acompanhar

    ok, mensagem = Registro().executar("resumir_reuniao", {}, contexto, confirmar)
    return ok, mensagem, perguntas


# --- lógica pura ---


def test_partir_corta_nas_falas_e_respeita_o_limite():
    texto = "\n".join(f"fala {n} " + "x" * 40 for n in range(20))

    partes = resumo.partir(texto, 200)

    assert len(partes) > 1 and all(len(p) <= 200 for p in partes)
    assert "\n".join(partes) == texto  # nenhuma fala se perde nem se parte à toa


def test_partir_corta_fala_maior_que_o_limite():
    partes = resumo.partir("y" * 450, 200)

    assert [len(p) for p in partes] == [200, 200, 50]


def test_partir_vazio():
    assert resumo.partir("  \n ") == []


def test_reuniao_longa_tem_resumo_por_parte_e_um_final():
    pedidos = []

    def pedir(instrucao, material, limite):
        pedidos.append(instrucao)
        return f"r{len(pedidos)}"

    texto = "\n".join("fala " + "z" * 90 for _ in range(10))
    partes = len(resumo.partir(texto, 300))
    final = resumo.resumir(texto, pedir, parte_maxima=300)

    assert partes > 1 and final == f"r{partes + 1}"
    assert pedidos[:-1] == [resumo.PARCIAL] * partes and pedidos[-1] == resumo.FINAL


def test_acompanhamento_so_entra_quando_pedido():
    vistas = []
    resumo.resumir("fala", lambda i, m, n: vistas.append(i) or "x")
    resumo.resumir("fala", lambda i, m, n: vistas.append(i) or "x", acompanhamento=True)

    assert "Rascunho de e-mail" not in vistas[1] and "Rascunho de e-mail" in vistas[3]


def test_cancelado_devolve_vazio_sem_chamar_o_modelo():
    assert resumo.resumir("fala", lambda *_: "x", cancelado=lambda: True) == ""


def test_segredo_e_mascarado_antes_de_ir_ao_modelo():
    materiais = []
    resumo.resumir(f"minha chave nvapi-{CHAVE}", lambda i, m, n: materiais.append(m) or "x")

    assert CHAVE not in materiais[0]


def test_perfil_confidencial_so_local():
    nuvem = config.padrao()
    assert resumo.perfil_para(nuvem, True) is None
    assert resumo.perfil_para(nuvem, False).nome == "rapido"

    com_local = config.padrao()
    com_local.perfis["pesado"] = Perfil("pesado", "http://127.0.0.1:1234/v1", "m")
    assert resumo.perfil_para(com_local, True).nome == "pesado"
    com_local.ativo = "pesado"
    assert resumo.perfil_para(com_local, False).nome == "pesado"


def test_confidencial_na_ata_e_o_padrao_seguro():
    assert resumo.eh_confidencial(ATA.format(conf="sim", chave="x"))
    assert not resumo.eh_confidencial(ATA.format(conf="nao", chave="x"))
    assert resumo.eh_confidencial("# sem cabeçalho")
    # A transcrição não pode desmarcar a confidencialidade.
    assert resumo.eh_confidencial(ATA.format(conf="sim", chave="x") + "\nconfidencial: nao")


def test_gravar_poe_o_resumo_antes_da_transcricao_e_refazer_troca():
    ata = escrever_ata()

    resumo.gravar(ata, "# Titulo do modelo\n- um")
    resumo.gravar(ata, "- dois")
    texto = ata.read_text(encoding="utf-8")

    assert texto.count("resumo: sim") == 1 and texto.count(resumo.SECAO_RESUMO) == 1
    assert "- dois" in texto and "- um" not in texto
    assert texto.index(resumo.SECAO_RESUMO) < texto.index(resumo.SECAO_TRANSCRICAO)
    assert "Vamos fechar o prazo" in texto  # a transcrição continua inteira
    assert "\n# Titulo" not in texto  # título do modelo não vira seção da ata


def test_ata_sem_resumo_e_a_mais_recente_ainda_sem_ele():
    antiga = escrever_ata(nome="2026-12-14_0900.md")
    nova = escrever_ata(nome="2026-12-15_1000.md")
    assert resumo.ata_sem_resumo() == nova

    resumo.gravar(nova, "- x")
    assert resumo.ata_sem_resumo() == antiga


def test_sem_atas_nao_ha_o_que_resumir():
    assert resumo.ata_sem_resumo() is None


# --- ferramenta ---


def test_nivel_externo_pede_clique_em_todos_os_modos():
    acao = Registro().acoes["resumir_reuniao"]

    assert acao.nivel is Nivel.IRREVERSIVEL and acao.externo


@pytest.mark.parametrize("modo", list(Modo))
def test_sem_clique_nada_vai_ao_modelo(modelo, modo):
    salvar_perfis(local=False)
    ata = escrever_ata("nao")

    ok, _, perguntas = executar(modo=modo, autorizar=False)

    assert not ok and modelo.chamadas == [] and len(perguntas) == 1
    assert "resumo: sim" not in ata.read_text(encoding="utf-8")


def test_reuniao_nao_confidencial_informa_o_provedor_no_cartao(modelo):
    salvar_perfis(local=False)
    escrever_ata("nao")

    ok, mensagem, perguntas = executar()

    assert ok and "integrate.api.nvidia.com" in perguntas[0].detalhe
    assert CHAVE not in "".join(m for _, m, _ in modelo.chamadas)
    assert "Resumo gravado" in mensagem


def test_confidencial_sem_perfil_local_nao_pergunta_nem_envia(modelo):
    salvar_perfis(local=False)
    ata = escrever_ata("sim")

    ok, mensagem, perguntas = executar()

    assert not ok and perguntas == [] and modelo.chamadas == []
    assert "perfil local" in mensagem
    assert "resumo: sim" not in ata.read_text(encoding="utf-8")


def test_confidencial_usa_o_perfil_local_e_o_cartao_diz_que_nada_sai(modelo):
    salvar_perfis(local=True)
    ata = escrever_ata("sim")

    ok, _, perguntas = executar()

    assert ok and "Nada sai do computador" in perguntas[0].detalhe
    assert "localhost" not in perguntas[0].detalhe or "perfil local" in perguntas[0].detalhe
    assert resumo.SECAO_RESUMO in ata.read_text(encoding="utf-8")


def test_opcao_de_acompanhamento_vai_ao_modelo(modelo):
    salvar_perfis(local=False)
    escrever_ata("nao")

    executar(acompanhar=True)

    assert "Rascunho de e-mail" in modelo.chamadas[-1][0]


def test_resultado_vai_marcado_como_dado_para_o_modelo(modelo):
    salvar_perfis(local=False)
    escrever_ata("nao")
    contexto = Contexto(Modo.RIGOROSO)

    ok, texto = Registro().para_modelo("resumir_reuniao", "{}", contexto, lambda p: (True, False))

    assert ok and "<conteudo_externo>" in texto


def test_erro_do_provedor_nao_grava_nada(monkeypatch):
    salvar_perfis(local=False)
    ata = escrever_ata("nao")
    monkeypatch.setattr(llm, "criar_cliente", lambda *a, **k: (_ for _ in ()).throw(llm.SemChave()))

    ok, mensagem, _ = executar()

    assert not ok and "chave" in mensagem
    assert "resumo: sim" not in ata.read_text(encoding="utf-8")


def test_sem_ata_a_ferramenta_explica():
    salvar_perfis(local=False)

    ok, mensagem, perguntas = executar()

    assert not ok and perguntas == [] and "Não há ata" in mensagem


def test_cancelar_nao_grava(modelo):
    salvar_perfis(local=False)
    ata = escrever_ata("nao")
    contexto = Contexto(Modo.RIGOROSO)
    contexto.cancelado = lambda: True

    ok, _, _ = executar(contexto)

    assert not ok and "resumo: sim" not in ata.read_text(encoding="utf-8")


def test_comando_direto():
    registro = Registro()
    for texto in ("resumir reunião", "resume a reunião", "resuma a última ata"):
        assert registro.interpretar(texto) == ("resumir_reuniao", {})
    assert registro.interpretar("resume meus e-mails") != ("resumir_reuniao", {})


def test_raiz_das_atas_e_a_mesma_da_transcricao():
    assert reuniao.pasta_das_atas() == arquivos.raiz() / "Reunioes"


def test_config_tipo():
    assert isinstance(config.padrao(), Config)
