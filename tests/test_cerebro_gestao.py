"""Cérebro (v2, fase 9c): gerir notas pela interface e importar pastas e arquivos."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from app import cerebro, cerebro_importar
from app.cerebro import Cerebro
from app.tools import ErroDeFerramenta

AGORA = datetime(2026, 12, 15, 10, 30)


@pytest.fixture
def c():
    return Cerebro(incorporador=lambda: None)


def escrever(nome, texto):
    arquivo = cerebro.pasta() / nome
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    return arquivo


# --- listar e abrir ---


def test_listar_traz_as_mais_novas_primeiro_e_inclui_as_privadas(c):
    c.criar("Velha", "um", agora=datetime(2026, 1, 1, 9, 0))
    c.criar("Nova", "dois", agora=datetime(2026, 12, 1, 9, 0))
    c.criar("Íntima", "três", agora=datetime(2026, 6, 1, 9, 0), privada=True)

    achadas = c.listar()

    assert [r.titulo for r in achadas] == ["Nova", "Íntima", "Velha"]
    assert [r.privada for r in achadas] == [False, True, False]
    assert achadas[0].trecho == "dois"


def test_listar_filtra_e_limita(c):
    for n in range(6):
        c.criar(f"N{n}", "texto", agora=datetime(2026, 12, 1 + n, 9, 0))

    assert len(c.listar(limite=3)) == 3
    assert [r.titulo for r in c.listar(desde="2026-12-05")] == ["N5", "N4"]


def test_abrir_para_o_usuario_le_ate_a_privada(c):
    arquivo = c.criar("Íntima", "segredo de família", privada=True)
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()

    assert c.abrir(relativo).texto.endswith("segredo de família") and c.abrir(relativo).privada
    with pytest.raises(ErroDeFerramenta, match="privada"):
        c.ler(relativo)  # o modelo continua sem ler


def test_abrir_nao_sai_da_pasta(c):
    with pytest.raises(ErroDeFerramenta, match="não encontrada"):
        c.abrir("../config.json")


def test_links_da_nota_mostram_o_que_resolve_e_o_que_ainda_nao(c):
    escrever("A.md", "# A\n[[B]] [[Futura]]")
    escrever("B.md", "# B")

    assert c.links_da_nota("A.md") == [("B", "B.md"), ("Futura", None)]


# --- privada ---


def test_marcar_privada_move_para_a_pasta_privado_e_atualiza_o_cabecalho(c):
    arquivo = c.criar("Plano", "texto")
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()

    novo = c.definir_privada(relativo, True)

    assert novo == f"Privado/{arquivo.name}" and not arquivo.exists()
    assert "privado: sim" in (cerebro.pasta() / novo).read_text(encoding="utf-8")
    assert c.buscar("texto") == [] and len(c.buscar("texto", incluir_privadas=True)) == 1


def test_desmarcar_tira_da_pasta_privado(c):
    arquivo = c.criar("Plano", "texto", privada=True)
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()

    novo = c.definir_privada(relativo, False)

    assert novo == arquivo.name and (cerebro.pasta() / novo).exists()
    assert "privado: nao" in (cerebro.pasta() / novo).read_text(encoding="utf-8")
    assert not (cerebro.pasta() / "Privado").exists()  # a pasta vazia some
    assert [r.titulo for r in c.buscar("texto")] == ["Plano"]


def test_privada_so_pelo_cabecalho_numa_subpasta_vira_privada_de_verdade(c):
    escrever("sub/Nota.md", "# Nota\ncorpo")

    novo = c.definir_privada("sub/Nota.md", True)

    assert novo == "Privado/sub/Nota.md" and c.buscar("corpo") == []


def test_desmarcar_uma_de_cabecalho_numa_pasta_privado_tira_das_duas(c):
    escrever("Privado/sub/Nota.md", "---\nprivado: sim\n---\n# Nota\ncorpo")

    novo = c.definir_privada("Privado/sub/Nota.md", False)

    assert novo == "sub/Nota.md" and [r.titulo for r in c.buscar("corpo")] == ["Nota"]


def test_mover_nao_sobrescreve_uma_nota_que_ja_esta_la(c):
    escrever("Nota.md", "# Nota\npublica")
    escrever("Privado/Nota.md", "# Nota\nprivada")

    novo = c.definir_privada("Nota.md", True)

    assert novo == "Privado/Nota (2).md"
    assert "privada" in (cerebro.pasta() / "Privado/Nota.md").read_text(encoding="utf-8")


def test_privada_mantem_o_resto_do_cabecalho_e_cria_um_se_faltar(c):
    escrever("Solta.md", "# Solta\ncorpo")

    c.definir_privada("Solta.md", True)

    texto = (cerebro.pasta() / "Privado/Solta.md").read_text(encoding="utf-8")
    assert texto.startswith("---\nprivado: sim\n---\n# Solta")


# --- editar e apagar ---


def test_salvar_troca_o_texto_e_guarda_o_cabecalho(c):
    arquivo = c.criar("Plano", "versão antiga")
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()

    c.salvar_corpo(relativo, "# Plano\n\nversão nova sobre baleias")

    texto = arquivo.read_text(encoding="utf-8")
    assert texto.startswith("---\ntipo: nota\n") and "origem: orion" in texto
    assert "versão nova" in texto and "antiga" not in texto
    assert [r.titulo for r in c.buscar("baleias")] == ["Plano"]


def test_salvar_recusa_segredo_e_nao_toca_no_arquivo(c):
    arquivo = c.criar("Plano", "versão antiga")
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()

    with pytest.raises(ErroDeFerramenta, match="senha, chave"):
        c.salvar_corpo(relativo, "minha chave nvapi-abcdefghij1234567890abcdef")

    assert "antiga" in arquivo.read_text(encoding="utf-8")


def test_salvar_recusa_texto_gigante(c):
    arquivo = c.criar("Plano", "x")

    with pytest.raises(ErroDeFerramenta, match="grande demais"):
        c.salvar_corpo(arquivo.relative_to(cerebro.pasta()).as_posix(), "a" * 1_100_000)


def test_apagar_remove_o_arquivo_o_indice_e_a_pasta_vazia(c):
    arquivo = escrever("pasta/Nota.md", "# Nota\nbaleias")
    assert c.buscar("baleias")

    c.apagar("pasta/Nota.md")

    assert not arquivo.exists() and not arquivo.parent.exists()
    assert c.buscar("baleias") == [] and c.listar() == []


def test_apagar_nao_sai_da_pasta(c, tmp_path):
    fora = tmp_path / "fora.md"
    fora.write_text("x", encoding="utf-8")

    with pytest.raises(ErroDeFerramenta):
        c.apagar("../../fora.md")
    assert fora.exists()


# --- vetores ---


def test_incorporar_tudo_avisa_o_andamento(monkeypatch):
    import numpy as np

    class Fixo:
        def vetores(self, textos, tipo):
            return np.ones((len(textos), 384), dtype=np.float32) / 384**0.5

    monkeypatch.setattr(cerebro, "VETORES_POR_BUSCA", 2)
    c = Cerebro(incorporador=lambda: Fixo())
    for n in range(5):
        c.criar(f"N{n}", f"texto {n}", agora=datetime(2026, 12, 15, 10, n))
    andamento = []

    c.incorporar_tudo(lambda feitos, total: andamento.append((feitos, total)))

    # A sincronização do começo já calculou os 2 primeiros: o andamento conta o resto.
    assert andamento[0] == (0, 3) and andamento[-1] == (3, 3)
    assert c.pendentes() == 0


def test_incorporar_tudo_sem_o_modelo_nao_faz_nada(c):
    c.criar("N", "texto")

    c.incorporar_tudo()

    assert c.pendentes() == 0


# --- importar uma pasta ---


@pytest.fixture
def vault(tmp_path):
    base = tmp_path / "MeuVault"
    (base / ".obsidian").mkdir(parents=True)
    (base / ".obsidian" / "app.json").write_text("{}")
    (base / ".git").mkdir()
    (base / ".git" / "HEAD").write_text("ref")
    (base / "Projetos").mkdir()
    (base / "Projetos" / "Alfa.md").write_text("# Alfa\nVeja [[Beta]].", encoding="utf-8")
    (base / "Projetos" / "Beta.md").write_text("# Beta\ntexto", encoding="utf-8")
    (base / "Diario.md").write_text(
        "---\nprivado: sim\n---\n# Diário\nquerido diário", encoding="utf-8"
    )
    (base / "foto.png").write_bytes(b"png")
    (base / "Senhas.md").write_text("# Senhas\nsenha = hunter2senhaforte", encoding="utf-8")
    (base / "Gigante.md").write_text("x" * (cerebro.ARQUIVO_MAXIMO + 1), encoding="utf-8")
    (base / ".oculta.md").write_text("# oculta")
    return base


def test_previa_conta_sem_copiar_nada(vault):
    previa = cerebro_importar.prever(vault)

    assert sorted(previa.arquivos) == [
        "Diario.md",
        "Projetos/Alfa.md",
        "Projetos/Beta.md",
        "Senhas.md",
    ]
    assert previa.com_links == 1 and previa.privadas_declaradas == 1 and previa.com_segredo == 1
    assert previa.ignorados == {"oculto": 3, "nao_md": 1, "grande": 1}
    assert previa.destino == "MeuVault" and previa.tamanho > 0
    assert not cerebro.pasta().exists()


def test_importar_copia_com_a_estrutura_e_os_links_continuam(vault, c):
    relatorio = cerebro_importar.importar(vault, notas=c)

    assert relatorio.copiados == 4 and relatorio.pasta == "Importadas/MeuVault"
    base = cerebro.pasta() / "Importadas" / "MeuVault"
    assert (base / "Projetos" / "Alfa.md").read_text(encoding="utf-8") == "# Alfa\nVeja [[Beta]]."
    assert not (base / ".obsidian").exists() and not (base / "foto.png").exists()
    alfa = "Importadas/MeuVault/Projetos/Alfa.md"
    assert c.vizinhas(alfa).saidas == (("Importadas/MeuVault/Projetos/Beta.md", "Beta"),)
    assert (vault / "Projetos" / "Alfa.md").exists()  # a origem fica intacta


def test_importar_como_privadas_vai_para_privado(vault, c):
    relatorio = cerebro_importar.importar(vault, privadas=True, notas=c)

    assert relatorio.pasta == "Privado/Importadas/MeuVault"
    assert c.buscar("hunter2") == [] and c.buscar("Alfa") == []
    assert len(c.listar()) == 4  # o usuário vê todas


def test_nota_que_se_declara_privada_continua_privada_ao_importar_como_publica(vault, c):
    cerebro_importar.importar(vault, notas=c)

    assert c.buscar("querido diário") == []
    assert [r.titulo for r in c.buscar("Alfa")] == ["Alfa", "Beta"]


def test_importar_de_novo_nao_sobrescreve_cria_outra_pasta(vault, c):
    cerebro_importar.importar(vault, notas=c)
    segunda = cerebro_importar.importar(vault, notas=c)

    assert segunda.pasta == "Importadas/MeuVault (2)"
    assert (cerebro.pasta() / "Importadas" / "MeuVault" / "Diario.md").exists()


def test_importar_avisa_o_andamento(vault, c):
    andamento = []

    cerebro_importar.importar(vault, notas=c, progresso=lambda f, t: andamento.append((f, t)))

    assert andamento[0] == (0, 4) and andamento[-1] == (4, 4)


@pytest.mark.parametrize("onde", ["dentro", "contem", "igual"])
def test_nao_importa_o_proprio_cerebro(c, tmp_path, onde):
    base = cerebro.pasta()
    (base / "sub").mkdir(parents=True)
    alvo = {"dentro": base / "sub", "contem": base.parent, "igual": base}[onde]

    with pytest.raises(ErroDeFerramenta, match="fora do Cérebro"):
        cerebro_importar.prever(alvo)


def test_pasta_inexistente_ou_arquivo(c, tmp_path):
    with pytest.raises(ErroDeFerramenta, match="não existe"):
        cerebro_importar.prever(tmp_path / "nada")
    arquivo = tmp_path / "a.md"
    arquivo.write_text("x")
    with pytest.raises(ErroDeFerramenta, match="não existe"):
        cerebro_importar.prever(arquivo)


@pytest.mark.skipif(os.name != "nt", reason="junção do Windows")
def test_junção_para_outra_pasta_nao_e_seguida(vault, tmp_path):
    segredo = tmp_path / "fora"
    segredo.mkdir()
    (segredo / "Confidencial.md").write_text("# Confidencial\nnão importar")
    ligacao = vault / "Atalho"
    resultado = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(ligacao), str(segredo)], capture_output=True
    )
    if resultado.returncode != 0:
        pytest.skip("não consegui criar a junção")

    previa = cerebro_importar.prever(vault)

    assert "Atalho/Confidencial.md" not in previa.arquivos and previa.ignorados.get("link") == 1


def test_limite_de_notas_na_importacao(vault, monkeypatch):
    monkeypatch.setattr(cerebro, "NOTAS_MAXIMAS", 2)

    previa = cerebro_importar.prever(vault)

    assert len(previa.arquivos) == 2 and previa.ignorados.get("limite") == 2


# --- arquivos soltos ---


def test_arquivos_soltos_md_entra_como_esta_e_txt_vira_nota(tmp_path, c):
    md = tmp_path / "Ideia.md"
    md.write_text("# Ideia\ncorpo", encoding="utf-8")
    txt = tmp_path / "lembrete.txt"
    txt.write_text("comprar tinta", encoding="utf-8")
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF")

    relatorio = cerebro_importar.importar_arquivos([md, txt, pdf], notas=c)

    assert relatorio.copiados == 2 and relatorio.ignorados == {"nao_md": 1}
    base = cerebro.pasta() / "Importadas"
    assert (base / "Ideia.md").read_text(encoding="utf-8") == "# Ideia\ncorpo"
    nota = (base / "lembrete.md").read_text(encoding="utf-8")
    assert "origem: importada" in nota and "# lembrete" in nota and "comprar tinta" in nota
    assert [r.titulo for r in c.buscar("tinta")] == ["lembrete"]


def test_arquivos_soltos_privados_e_sem_sobrescrever(tmp_path, c):
    um = tmp_path / "Nota.md"
    um.write_text("# Um", encoding="utf-8")

    cerebro_importar.importar_arquivos([um], privadas=True, notas=c)
    cerebro_importar.importar_arquivos([um], privadas=True, notas=c)

    base = cerebro.pasta() / "Privado" / "Importadas"
    assert sorted(p.name for p in base.iterdir()) == ["Nota (2).md", "Nota.md"]


def test_arquivo_do_proprio_cerebro_e_oculto_e_gigante_sao_recusados(tmp_path, c):
    dentro = escrever("Minha.md", "# Minha")
    oculto = tmp_path / ".segredo.md"
    oculto.write_text("# s")
    grande = tmp_path / "Grande.md"
    grande.write_text("x" * (cerebro.ARQUIVO_MAXIMO + 1))
    pasta = tmp_path / "Pasta.md"
    pasta.mkdir()

    relatorio = cerebro_importar.importar_arquivos([dentro, oculto, grande, pasta], notas=c)

    assert relatorio.copiados == 0
    assert relatorio.ignorados == {"dentro": 1, "oculto": 1, "grande": 1, "link": 1}


def test_resumo_dos_ignorados_fala_em_portugues():
    texto = cerebro_importar.resumo_dos_ignorados({"oculto": 3, "grande": 1, "nao_md": 0})

    assert "3 (pasta ou arquivo oculto" in texto and "1 (arquivo maior" in texto
    assert "não é Markdown" not in texto
    assert Path  # noqa: B018
