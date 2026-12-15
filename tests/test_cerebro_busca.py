"""Cérebro (v2, fase 9b): links, backlinks, busca por significado, fusão, filtros e vizinhas."""

import os
import sqlite3
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from app import cerebro, embeddings
from app.cerebro import Cerebro
from app.permissoes import Modo
from app.skills import Contexto, Registro
from app.tools import ErroDeFerramenta

# --- um incorporador falso, por conceitos ---

CONCEITOS = {
    "compras": ["comprar", "mercado", "leite", "pão", "pao", "café", "cafe", "supermercado"],
    "bolo": ["bolo", "receita", "cenoura", "forno", "assar"],
    "reuniao": ["reunião", "reuniao", "encontro", "quinta", "ana"],
    "verba": ["orçamento", "orcamento", "verba", "dinheiro", "custo"],
}
DIM = embeddings.DIMENSOES


class Falso:
    """Um conceito por dimensão: o cosseno mede quantos conceitos duas frases dividem."""

    def __init__(self):
        self.chamadas = []

    def vetores(self, textos, tipo):
        self.chamadas.append((tipo, len(textos)))
        saida = np.zeros((len(textos), DIM), dtype=np.float32)
        for i, texto in enumerate(textos):
            baixo = texto.lower()
            for n, palavras in enumerate(CONCEITOS.values()):
                saida[i, n] = sum(p in baixo for p in palavras)
            saida[i, 100 + zlib.crc32(baixo.encode()) % 200] = 0.01  # nunca é vetor nulo
            saida[i] /= np.linalg.norm(saida[i])
        return saida


@pytest.fixture
def falso(monkeypatch):
    monkeypatch.setattr(cerebro, "PISO_DE_SIGNIFICADO", 0.5)
    return Falso()


@pytest.fixture
def c(falso):
    return Cerebro(incorporador=lambda: falso)


@pytest.fixture
def so_texto():
    return Cerebro(incorporador=lambda: None)


AGORA = datetime(2026, 12, 15, 10, 30)


def nota(c, titulo, texto, **opcoes):
    agora = opcoes.pop("agora", AGORA)
    return c.criar(titulo, texto, agora=agora, **opcoes)


def escrever(nome, texto, privado=None):
    base = cerebro.pasta()
    arquivo = base / nome
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    return arquivo


# --- significado ---


def test_acha_pelo_sentido_sem_a_palavra_da_pergunta(c):
    nota(c, "Lista", "Lembrar de ir ao supermercado: leite e pão.")
    nota(c, "Outra", "Anotação sobre a manutenção do carro.")

    achados = c.buscar("o que preciso comprar?")

    assert [r.titulo for r in achados] == ["Lista"]
    assert achados[0].via == "significado"


def test_nota_achada_pelos_dois_caminhos_sobe_e_diz_as_duas_vias(c):
    nota(c, "Compras", "Comprar leite e pão no mercado hoje.")
    nota(c, "Receita", "Bolo de cenoura: assar no forno por 40 minutos.")

    achados = c.buscar("comprar leite")

    assert achados[0].titulo == "Compras" and achados[0].via == "texto e significado"


def test_piso_de_significado_corta_o_ruido(c, monkeypatch):
    nota(c, "Receita", "Bolo de cenoura no forno.")
    monkeypatch.setattr(cerebro, "PISO_DE_SIGNIFICADO", 0.99)

    assert c.buscar("quanto custa a verba") == []


def test_sem_o_modelo_a_busca_continua_por_texto(so_texto):
    nota(so_texto, "Compras", "Comprar leite e pão.")

    assert [r.via for r in so_texto.buscar("leite")] == ["texto"]
    assert so_texto.buscar("supermercado") == []  # sem o modelo, sentido não vale


def test_falha_do_modelo_nao_derruba_a_busca(monkeypatch):
    class Quebrado:
        def vetores(self, textos, tipo):
            raise embeddings.ErroDeModelo("quebrou")

    c = Cerebro(incorporador=lambda: Quebrado())
    nota(c, "Compras", "Comprar leite e pão.")

    assert [r.titulo for r in c.buscar("leite")] == ["Compras"]


def test_vetores_novos_chegam_aos_poucos(c, falso, monkeypatch):
    monkeypatch.setattr(cerebro, "VETORES_POR_BUSCA", 2)
    for n in range(5):
        nota(c, f"Nota {n}", f"texto {n} sobre compras", agora=datetime(2026, 12, 15, 10, n))

    c.sincronizar()  # cada passada calcula no máximo 2
    assert c.pendentes() == 3
    c.buscar("compras")
    assert c.pendentes() == 1
    c.buscar("compras")
    assert c.pendentes() == 0


def test_reindexar_calcula_todos_os_vetores(c, monkeypatch):
    monkeypatch.setattr(cerebro, "VETORES_POR_BUSCA", 1)
    for n in range(4):
        nota(c, f"Nota {n}", f"texto {n}", agora=datetime(2026, 12, 15, 10, n))

    c.reindexar()

    assert c.pendentes() == 0


def test_nota_editada_recalcula_so_o_vetor_dela(c, falso):
    arquivo = nota(c, "Plano", "versão antiga")
    c.buscar("plano")
    antes = len(falso.chamadas)

    arquivo.write_text("# Plano\ncomprar leite e pão no mercado", encoding="utf-8")
    c.buscar("leite")

    passagens = [n for tipo, n in falso.chamadas[antes:] if tipo == "passage"]
    assert passagens == [1]


def test_textos_longos_viram_varios_trechos(c):
    paragrafos = "\n\n".join(f"Parágrafo {n} " + "palavra " * 60 for n in range(10))
    nota(c, "Longa", paragrafos)

    c.sincronizar()

    con = sqlite3.connect(cerebro.caminho_do_indice())
    total = con.execute("SELECT COUNT(*) FROM trechos").fetchone()[0]
    assert 2 < total <= cerebro.TRECHOS_POR_NOTA


def test_trechos_cortam_nos_paragrafos_e_levam_o_titulo():
    pedacos = cerebro.trechos_de("Título", "um\n\ndois\n\n" + "x " * 600)

    assert all(p.startswith("Título\n") for p in pedacos)
    assert all(len(p) <= cerebro.TRECHO_CARACTERES + 10 for p in pedacos)
    assert cerebro.trechos_de("T", "") == ["T"]


def test_privadas_nunca_entram_na_busca_por_significado(c):
    nota(c, "Aberta", "Comprar pão no mercado.")
    nota(c, "Fechada", "Comprar leite no supermercado.", privada=True)

    assert [r.titulo for r in c.buscar("o que comprar")] == ["Aberta"]
    assert len(c.buscar("o que comprar", incluir_privadas=True)) == 2


# --- links e backlinks ---


def test_links_sao_resolvidos_pelo_nome_do_arquivo_e_ha_backlinks(c):
    escrever("Projeto X.md", "# Projeto X\nVeja [[Ana]] e [[reuniao-quinta|a reunião]].")
    escrever("Ana.md", "# Ana\nResponsável pelo relatório.")
    escrever("reuniao-quinta.md", "# Reunião de quinta\nDefinimos prazos.")

    projeto = c.vizinhas("Projeto X.md")
    ana = c.vizinhas("Ana.md")

    assert [t for _, t in projeto.saidas] == ["Ana", "Reunião de quinta"]
    assert projeto.entradas == ()
    assert ana.entradas == (("Projeto X.md", "Projeto X"),) and ana.saidas == ()


def test_link_com_secao_apelido_extensao_e_caixa_diferente(c):
    escrever("A.md", "# A\n[[b#secao]] [[B.md]] [[B|outro nome]] [[inexistente]]")
    escrever("B.md", "# B\ntexto")

    assert c.vizinhas("A.md").saidas == (("B.md", "B"),)  # as três formas apontam para B


def test_link_pelo_titulo_e_pelo_caminho_com_pasta(c):
    escrever("sub/Notas Soltas.md", "# Ideias de verão\ntexto")
    escrever("origem.md", "# Origem\n[[Ideias de verão]] e [[sub/Notas Soltas]]")

    assert c.vizinhas("origem.md").saidas == (("sub/Notas Soltas.md", "Ideias de verão"),)


def test_nome_repetido_em_pastas_vence_o_caminho_mais_curto(c):
    escrever("Ana.md", "# Ana raiz")
    escrever("pessoas/Ana.md", "# Ana pasta")
    escrever("x.md", "# X\n[[Ana]]")

    assert c.vizinhas("x.md").saidas == (("Ana.md", "Ana raiz"),)


def test_nota_nao_aponta_para_si_mesma(c):
    escrever("A.md", "# A\n[[A]]")

    assert c.vizinhas("A.md").saidas == ()


def test_link_que_estava_solto_se_resolve_quando_a_nota_aparece(c):
    escrever("A.md", "# A\n[[B]]")
    assert c.vizinhas("A.md").saidas == ()

    escrever("B.md", "# B")

    assert c.vizinhas("A.md").saidas == (("B.md", "B"),)


def test_apagar_a_nota_alvo_desfaz_o_link_e_o_backlink(c):
    escrever("A.md", "# A\n[[B]]")
    b = escrever("B.md", "# B")
    assert c.vizinhas("B.md").entradas

    b.unlink()

    assert c.vizinhas("A.md").saidas == ()


def test_notas_privadas_somem_dos_links_para_o_modelo(c):
    escrever("A.md", "# A\n[[Segredo]] [[Aberta]]")
    escrever("Privado/Segredo.md", "# Segredo")
    escrever("Aberta.md", "# Aberta\n[[A]]")

    visto = c.vizinhas("A.md")
    assert visto.saidas == (("Aberta.md", "Aberta"),)
    assert len(c.vizinhas("A.md", incluir_privadas=True).saidas) == 2
    assert c.vizinhas("Aberta.md").entradas == (("A.md", "A"),)


def test_links_dentro_do_cabecalho_ou_vazios_nao_contam(c):
    escrever("A.md", "---\ntitulo: x\n---\n# A\n[[ ]] [[]] [ [B] ] texto")

    assert c.vizinhas("A.md").saidas == ()


# --- vizinhas na busca ---


def test_notas_ligadas_as_melhores_entram_como_contexto(c):
    escrever("Orcamento.md", "# Orçamento\nO custo total do projeto é alto. Veja [[Fornecedor]].")
    escrever("Fornecedor.md", "# Fornecedor\nEmpresa contratada para a obra.")
    escrever("Outra.md", "# Outra\nnada a ver")

    achados = c.buscar("custo total")

    assert [r.titulo for r in achados] == ["Orçamento", "Fornecedor"]
    assert achados[1].via == "link" and achados[1].trecho.startswith("Empresa")


def test_vizinhas_do_contexto_sao_poucas_e_sem_privadas(c):
    escrever("Centro.md", "# Centro\nassunto central [[V1]] [[V2]] [[V3]] [[Segredo]]")
    for n in (1, 2, 3):
        escrever(f"V{n}.md", f"# V{n}\ntexto")
    escrever("Privado/Segredo.md", "# Segredo\ntexto")

    achados = c.buscar("assunto central")

    assert len(achados) == 1 + cerebro.VIZINHAS_MAXIMAS
    assert "Segredo" not in [r.titulo for r in achados]


# --- filtros ---


def test_filtra_por_origem_e_tipo(c):
    nota(c, "Minha nota", "assunto do projeto")
    c.gravar_resumo_de_reuniao(
        Path("2026-12-15_1000 Reuniao.md"), "Reunião", "assunto do projeto", False, AGORA
    )
    escrever("Importada.md", "# Importada\nassunto do projeto")

    assert {r.titulo for r in c.buscar("assunto projeto", origem="reuniao")} == {"Reunião"}
    assert {r.titulo for r in c.buscar("assunto projeto", tipo="reuniao")} == {"Reunião"}
    assert {r.titulo for r in c.buscar("assunto projeto", origem="importada")} == {"Importada"}
    assert len(c.buscar("assunto projeto", tipo="nota")) == 2


def test_filtra_por_periodo_com_o_dia_final_incluido(c):
    nota(c, "Velha", "tema comum", agora=datetime(2026, 11, 2, 9, 0))
    nota(c, "Meio", "tema comum", agora=datetime(2026, 12, 15, 23, 59))
    nota(c, "Nova", "tema comum", agora=datetime(2026, 12, 20, 8, 0))

    assert {r.titulo for r in c.buscar("tema", desde="2026-12-01")} == {"Meio", "Nova"}
    assert {r.titulo for r in c.buscar("tema", ate="2026-12-15")} == {"Velha", "Meio"}
    assert {r.titulo for r in c.buscar("tema", desde="2026-12-01", ate="2026-12-15")} == {"Meio"}


def test_nota_sem_data_no_cabecalho_usa_a_data_do_arquivo(c):
    escrever("Solta.md", "# Solta\ntema comum")

    hoje = datetime.now().strftime("%Y-%m-%d")
    assert [r.titulo for r in c.buscar("tema", desde=hoje)] == ["Solta"]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("desde", "ontem"),
        ("ate", "2026-13-40"),
        ("tipo", "a b"),
        ("origem", "x'; drop table notas;--"),
    ],
)
def test_filtro_invalido_e_recusado_sem_tocar_no_banco(c, campo, valor):
    nota(c, "Algo", "tema")

    with pytest.raises(ErroDeFerramenta):
        c.buscar("tema", **{campo: valor})
    c.buscar("tema")  # o índice continua de pé


# --- índice ---


def test_indice_de_versao_antiga_e_descartado_e_refeito(c):
    nota(c, "Plano", "texto sobre baleias")
    c.buscar("baleias")
    con = sqlite3.connect(cerebro.caminho_do_indice())
    con.execute("PRAGMA user_version = 1")
    con.execute("DROP TABLE links")
    con.commit()
    con.close()

    assert [r.titulo for r in c.buscar("baleias")] == ["Plano"]


# --- ferramentas ---


def pedir(nome, args, contexto=None):
    return Registro().executar(nome, args, contexto or Contexto(Modo.RIGOROSO))


def test_buscar_notas_mostra_a_via_a_data_e_a_nota_ligada(c, monkeypatch):
    monkeypatch.setattr(cerebro, "Cerebro", lambda: c)
    escrever(
        "Orcamento.md",
        "---\ncriada: 2026-12-10T09:00:00\n---\n# Orçamento\ncusto total [[Fornecedor]]",
    )
    escrever("Fornecedor.md", "# Fornecedor\nobra")

    ok, texto = pedir("buscar_notas", {"consulta": "custo total"})

    assert ok and "[Orcamento.md] Orçamento (por texto e significado, 2026-12-10)" in texto
    assert "[Fornecedor.md] Fornecedor (ligada a uma nota achada" in texto


def test_buscar_notas_aceita_os_filtros(c, monkeypatch):
    monkeypatch.setattr(cerebro, "Cerebro", lambda: c)
    nota(c, "Velha", "tema comum", agora=datetime(2026, 1, 2, 9, 0))
    nota(c, "Nova", "tema comum", agora=datetime(2026, 12, 2, 9, 0))

    ok, texto = pedir("buscar_notas", {"consulta": "tema", "desde": "2026-06-01", "tipo": "nota"})
    assert ok and "Nova" in texto and "Velha" not in texto

    ok, texto = pedir("buscar_notas", {"consulta": "tema", "desde": "amanhã"})
    assert not ok and "AAAA-MM-DD" in texto


def test_ler_nota_lista_para_onde_aponta_e_quem_cita(c, monkeypatch):
    monkeypatch.setattr(cerebro, "Cerebro", lambda: c)
    escrever("Ana.md", "# Ana\nresponsável")
    escrever("Projeto.md", "# Projeto\nfalar com [[Ana]]")

    ok, texto = pedir("ler_nota", {"caminho": "Ana.md"})
    assert ok and "Citada por: [Projeto.md] Projeto" in texto and "Liga para" not in texto

    ok, texto = pedir("ler_nota", {"caminho": "Projeto.md"})
    assert ok and "Liga para: [Ana.md] Ana" in texto


def test_esquema_de_buscar_notas_traz_os_filtros():
    esquema = next(e for e in Registro().esquemas() if e["function"]["name"] == "buscar_notas")

    campos = esquema["function"]["parameters"]["properties"]
    assert set(campos) == {"consulta", "tipo", "origem", "desde", "ate"}
    assert esquema["function"]["parameters"]["required"] == ["consulta"]


# --- modelo real, quando existe (ORION_MODELOS_DE_TESTE aponta para a pasta que o tem) ---


@pytest.fixture
def modelo_real(monkeypatch):
    base = os.environ.get("ORION_MODELOS_DE_TESTE")
    if not base:
        pytest.skip("defina ORION_MODELOS_DE_TESTE para testar com o modelo e5 de verdade")
    pasta = Path(base) / "embeddings" / "multilingual-e5-small"
    monkeypatch.setattr(embeddings, "pasta", lambda: pasta)
    if not embeddings.modelo_baixado():
        pytest.skip("o modelo e5 não está na pasta indicada")
    embeddings.liberar()
    yield
    embeddings.liberar()


def test_modelo_real_acha_por_sentido_em_portugues(modelo_real):
    c = Cerebro()
    nota(c, "Reunião com a Ana", "A reunião com a Ana ficou marcada para quinta-feira às 14h.")
    nota(c, "Bolo", "Receita de bolo de cenoura com cobertura de chocolate.")
    nota(c, "Orçamento", "Precisamos decidir o orçamento do projeto até o fim do mês.")
    nota(c, "Mercado", "Lembrar de comprar leite, pão e café no mercado.")

    esperado = {
        "quando é o encontro com a Ana?": "Reunião com a Ana",
        "o que preciso comprar?": "Mercado",
        "como faço um bolo?": "Bolo",
        "qual o valor da verba do projeto?": "Orçamento",
    }
    for pergunta, titulo in esperado.items():
        assert c.buscar(pergunta)[0].titulo == titulo, pergunta
    for fora in (
        "configurar o servidor kubernetes de produção",
        "quem ganhou a copa do mundo de 1994",
        "qual a capital da Mongólia",
        "como funciona a fotossíntese",
    ):
        assert c.buscar(fora) == [], fora  # nada nas notas fala disso


# --- ajustes ---


def test_ajustes_baixam_o_modelo_de_busca_so_quando_falta(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.configuracoes import Configuracoes

    QApplication.instance() or QApplication([])
    baixados = []
    monkeypatch.setattr(embeddings, "baixar_modelo", lambda: baixados.append(1))
    monkeypatch.setattr(embeddings, "modelo_baixado", lambda: bool(baixados))
    dialogo = Configuracoes(config.padrao())
    assert not dialogo.seguranca.botao_busca.isHidden()
    assert "só por texto" in dialogo.seguranca.estado_da_busca.text()

    dialogo.seguranca._baixar_busca()
    assert dialogo.seguranca.baixando()
    dialogo.seguranca.baixa_busca.wait()
    QApplication.processEvents()

    assert baixados == [1] and dialogo.seguranca.botao_busca.isHidden()
    assert "baixado e pronto" in dialogo.seguranca.estado_da_busca.text()


def test_erro_no_download_do_modelo_de_busca_aparece_e_o_botao_volta(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.configuracoes import Configuracoes

    QApplication.instance() or QApplication([])

    def falhar():
        raise embeddings.ErroDeModelo("Não consegui baixar o modelo de busca. Confira a internet.")

    monkeypatch.setattr(embeddings, "baixar_modelo", falhar)
    monkeypatch.setattr(embeddings, "modelo_baixado", lambda: False)
    dialogo = Configuracoes(config.padrao())

    dialogo.seguranca._baixar_busca()
    dialogo.seguranca.baixa_busca.wait()
    QApplication.processEvents()

    assert "internet" in dialogo.seguranca.estado_da_busca.text()
    assert (
        dialogo.seguranca.botao_busca.isEnabled() and not dialogo.seguranca.botao_busca.isHidden()
    )


def test_modelo_so_conta_como_baixado_com_os_dois_arquivos():
    assert not embeddings.modelo_baixado()
    base = embeddings.pasta()
    (base / "onnx").mkdir(parents=True)
    (base / "onnx" / "model_quantized.onnx").write_bytes(b"x")
    assert not embeddings.modelo_baixado()
    (base / "tokenizer.json").write_text("{}")

    assert embeddings.modelo_baixado() and embeddings.compartilhado() is not None
    embeddings.liberar()
