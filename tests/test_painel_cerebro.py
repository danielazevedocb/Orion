"""Painel do Cérebro (v2, fase 9c): buscar, ler, links, privada, editar, apagar e importar."""

import time
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app import cerebro, painel_cerebro
from app.cerebro import Cerebro
from app.painel_cerebro import AssistenteDeImportacao, PainelCerebro

app = QApplication.instance() or QApplication([])


def esperar(condicao, segundos=5.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        app.processEvents()
        if condicao():
            return True
        time.sleep(0.01)
    app.processEvents()
    return condicao()


def sossegar(painel):
    """Espera as tarefas em curso e entrega os resultados à janela."""
    painel.esperar()
    for _ in range(5):
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def c():
    return Cerebro(incorporador=lambda: None)


@pytest.fixture
def painel(c):
    p = PainelCerebro(notas=c)
    yield p
    p.close()


def escrever(nome, texto):
    arquivo = cerebro.pasta() / nome
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    return arquivo


def titulos(painel):
    return [painel.lista.item(i).text().split("\n")[0] for i in range(painel.lista.count())]


def abrir(painel, caminho):
    painel.abrir(caminho)
    assert esperar(lambda: painel._atual == caminho)


class Resposta:
    """Substitui a caixa de confirmação: devolve sempre a resposta combinada."""

    def __init__(self, monkeypatch, resposta=True):
        self.perguntas = []
        monkeypatch.setattr(
            painel_cerebro,
            "_confirmar",
            lambda pai, titulo, pergunta, detalhe, acao: (
                self.perguntas.append((titulo, pergunta, detalhe)) or resposta
            ),
        )


# --- lista e busca ---


def test_ao_abrir_lista_as_notas_mais_novas_com_cadeado_nas_privadas(c, painel):
    c.criar("Velha", "um", agora=datetime(2026, 1, 1, 9, 0))
    c.criar("Íntima", "dois", agora=datetime(2026, 6, 1, 9, 0), privada=True)

    painel.show()
    assert esperar(lambda: painel.lista.count() == 2)

    assert titulos(painel) == ["[privada] Íntima", "Velha"]
    assert "2 nota(s)" in painel.estado.text()


def test_sem_notas_diz_que_nao_ha(painel):
    painel.show()

    assert esperar(lambda: "Nenhuma nota ainda" in painel.estado.text())


def test_buscar_mostra_a_via_a_data_e_a_origem_no_item(c, painel):
    c.criar("Compras", "comprar leite no mercado", agora=datetime(2026, 12, 15, 10, 30))
    painel.consulta.setText("leite")

    painel.buscar()

    assert esperar(lambda: painel.lista.count() == 1)
    item = painel.lista.item(0).text()
    assert "Compras" in item and "texto" in item and "2026-12-15" in item
    assert "1 nota(s) achada(s)" in painel.estado.text()


def test_a_busca_do_painel_inclui_as_privadas_do_proprio_usuario(c, painel):
    c.criar("Íntima", "assunto reservado", privada=True)
    painel.consulta.setText("reservado")

    painel.buscar()

    assert esperar(lambda: painel.lista.count() == 1)
    assert titulos(painel) == ["[privada] Íntima"]


def test_busca_sem_resultado(c, painel):
    c.criar("Algo", "tema")
    painel.consulta.setText("kubernetes")

    painel.buscar()

    assert esperar(lambda: "Nenhuma nota encontrada" in painel.estado.text())


def test_filtros_de_tipo_origem_e_data(c, painel):
    c.criar("Velha", "tema comum", agora=datetime(2026, 1, 2, 9, 0))
    c.criar("Nova", "tema comum", agora=datetime(2026, 12, 2, 9, 0))
    c.gravar_resumo_de_reuniao(Path("r.md"), "Reunião", "tema comum", False, datetime(2026, 12, 3))
    painel.consulta.setText("tema")

    painel.origem.setCurrentIndex(2)  # de reunião
    sossegar(painel)
    assert esperar(lambda: titulos(painel) == ["Reunião"])

    painel.origem.setCurrentIndex(0)
    painel.desde.setDate(painel.desde.date().fromString("2026-06-01", "yyyy-MM-dd"))
    sossegar(painel)
    assert esperar(lambda: sorted(titulos(painel)) == ["Nova", "Reunião"])

    painel.tipo.setCurrentIndex(1)  # nota
    sossegar(painel)
    assert esperar(lambda: titulos(painel) == ["Nova"])


def test_so_a_busca_mais_nova_vale(c, painel):
    c.criar("Alfa", "tema alfa")
    c.criar("Beta", "tema beta")

    painel.consulta.setText("alfa")
    painel.buscar()
    painel.consulta.setText("beta")
    painel.buscar()
    sossegar(painel)

    assert esperar(lambda: titulos(painel) == ["Beta"])


# --- cartão ---


def test_escolher_na_lista_abre_o_cartao_com_o_texto_em_markdown(c, painel):
    arquivo = c.criar("Plano", "um **plano** simples\n\n- item um\n- item dois")
    painel.show()
    assert esperar(lambda: painel.lista.count() == 1)

    painel.lista.setCurrentRow(0)

    relativo = arquivo.name
    assert esperar(lambda: painel._atual == relativo)
    assert painel.titulo.text() == "Plano"
    assert relativo in painel.meta.text() and "feita pelo Orion" in painel.meta.text()
    assert "plano" in painel.texto.toPlainText() and "item dois" in painel.texto.toPlainText()
    assert "<b" in painel.texto.toHtml() or "font-weight" in painel.texto.toHtml()
    assert painel.botao_editar.isEnabled() and not painel.botao_privada.isChecked()


def test_links_viram_clicaveis_e_o_clique_abre_a_nota(c, painel):
    escrever("Projeto.md", "# Projeto\nFalar com [[Ana|a Ana]] e ver [[Futura]].")
    escrever("Ana.md", "# Ana\nResponsável pelo relatório.")
    abrir(painel, "Projeto.md")

    html = painel.texto.toHtml()
    assert 'href="nota:Ana.md"' in html and "a Ana" in html
    assert "[[" not in painel.texto.toPlainText()  # nada de colchetes crus
    assert "Futura" in painel.texto.toPlainText() and 'href="nota:Futura' not in html

    painel._ao_clicar_no_link(QUrl("nota:Ana.md"))
    assert esperar(lambda: painel._atual == "Ana.md")
    assert painel.titulo.text() == "Ana"


def test_citada_por_e_liga_para_aparecem_e_navegam(c, painel):
    escrever("Ana.md", "# Ana\ntexto")
    escrever("Projeto.md", "# Projeto\n[[Ana]]")
    abrir(painel, "Ana.md")

    assert "Citada por" in painel.relacionadas.text() and "Projeto" in painel.relacionadas.text()
    assert not painel.relacionadas.isHidden()

    painel._ao_clicar_relacionada("nota:Projeto.md")
    assert esperar(lambda: painel._atual == "Projeto.md")
    assert "Liga para" in painel.relacionadas.text()


def test_voltar_retorna_pela_pilha_de_notas(c, painel):
    escrever("A.md", "# A\n[[B]]")
    escrever("B.md", "# B")
    abrir(painel, "A.md")
    assert not painel.botao_voltar.isEnabled()

    painel._ao_clicar_no_link(QUrl("nota:B.md"))
    assert esperar(lambda: painel._atual == "B.md")
    assert esperar(lambda: painel.botao_voltar.isEnabled())

    painel.voltar()
    assert esperar(lambda: painel._atual == "A.md")


def test_so_links_de_nota_abrem_nada_de_fora(c, painel, monkeypatch):
    escrever("A.md", "# A\n[mal](https://exemplo.com) e [arquivo](file:///C:/Windows/win.ini)")
    abrir(painel, "A.md")
    aberturas = []
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda u: aberturas.append(u))

    painel._ao_clicar_no_link(QUrl("https://exemplo.com"))
    painel._ao_clicar_no_link(QUrl("file:///C:/Windows/win.ini"))

    assert aberturas == [] and painel._atual == "A.md"


def test_titulo_e_html_nao_viram_html_no_rodape(c, painel):
    escrever("Alvo.md", "# Alvo\nx")
    escrever("Origem.md", "# <img src=x onerror=1> Origem\n[[Alvo]]")
    abrir(painel, "Alvo.md")

    assert "<img" not in painel.relacionadas.text()
    assert "&lt;img" in painel.relacionadas.text()


def test_nota_inexistente_mostra_o_erro_e_limpa_o_cartao(c, painel):
    painel.abrir("sumiu.md")

    assert esperar(lambda: "não encontrada" in painel.erro.text())
    assert painel.titulo.text() == "Escolha uma nota" and not painel.botao_editar.isEnabled()


# --- privada ---


def test_marcar_como_privada_move_a_nota_e_atualiza_a_lista(c, painel):
    arquivo = c.criar("Plano", "texto")
    abrir(painel, arquivo.name)

    painel.botao_privada.click()

    novo = f"Privado/{arquivo.name}"
    assert esperar(lambda: painel._atual == novo)
    assert painel.botao_privada.isChecked() and (cerebro.pasta() / novo).exists()
    assert esperar(lambda: titulos(painel) == ["[privada] Plano"])


def test_tornar_publica_pergunta_antes_e_respeita_o_nao(c, painel, monkeypatch):
    arquivo = c.criar("Plano", "texto", privada=True)
    relativo = f"Privado/{arquivo.name}"
    abrir(painel, relativo)
    resposta = Resposta(monkeypatch, resposta=False)

    painel.botao_privada.click()  # desmarca: pergunta

    assert "provedor do modelo" in resposta.perguntas[0][2]
    assert painel.botao_privada.isChecked() and arquivo.exists()  # ficou como estava


def test_tornar_publica_com_o_sim_tira_da_pasta_privado(c, painel, monkeypatch):
    arquivo = c.criar("Plano", "texto", privada=True)
    abrir(painel, f"Privado/{arquivo.name}")
    Resposta(monkeypatch, resposta=True)

    painel.botao_privada.click()

    assert esperar(lambda: painel._atual == arquivo.name)
    assert not painel.botao_privada.isChecked()


# --- editar ---


def test_editar_e_salvar_troca_o_texto_e_volta_ao_cartao(c, painel):
    arquivo = c.criar("Plano", "versão antiga")
    abrir(painel, arquivo.name)

    painel.botao_editar.click()
    assert esperar(lambda: painel._editando)
    assert painel.editor.toPlainText().endswith("versão antiga")
    assert not painel.botao_salvar.isHidden() and painel.botao_editar.isHidden()
    assert not painel.botao_apagar.isEnabled()  # nada de apagar no meio da edição

    painel.editor.setPlainText("# Plano\n\nversão nova sobre baleias")
    painel.botao_salvar.click()

    assert esperar(lambda: not painel._editando and "baleias" in painel.texto.toPlainText())
    assert "origem: orion" in arquivo.read_text(encoding="utf-8")  # o cabeçalho ficou
    assert painel.botao_editar.isVisibleTo(painel)


def test_salvar_com_segredo_mostra_o_erro_e_continua_editando(c, painel):
    arquivo = c.criar("Plano", "versão antiga")
    abrir(painel, arquivo.name)
    painel.botao_editar.click()
    assert esperar(lambda: painel._editando)

    painel.editor.setPlainText("chave nvapi-abcdefghij1234567890abcdef")
    painel.botao_salvar.click()

    assert esperar(lambda: "senha, chave" in painel.erro.text())
    assert painel._editando and painel.botao_salvar.isEnabled()
    assert "antiga" in arquivo.read_text(encoding="utf-8")


def test_cancelar_sem_mudar_nao_pergunta_e_com_mudanca_pergunta(c, painel, monkeypatch):
    arquivo = c.criar("Plano", "versão antiga")
    abrir(painel, arquivo.name)
    painel.botao_editar.click()
    assert esperar(lambda: painel._editando)
    resposta = Resposta(monkeypatch, resposta=False)

    painel.botao_cancelar.click()
    assert not painel._editando and resposta.perguntas == []

    painel.botao_editar.click()
    assert esperar(lambda: painel._editando)
    painel.editor.setPlainText("mudei")
    painel.botao_cancelar.click()
    assert painel._editando and len(resposta.perguntas) == 1  # disse não: segue editando
    Resposta(monkeypatch, resposta=True)
    painel.botao_cancelar.click()
    assert not painel._editando
    assert "antiga" in arquivo.read_text(encoding="utf-8")


def test_nao_abre_outra_nota_no_meio_da_edicao(c, painel):
    escrever("A.md", "# A")
    escrever("B.md", "# B")
    abrir(painel, "A.md")
    painel.botao_editar.click()
    assert esperar(lambda: painel._editando)

    painel.abrir("B.md")
    sossegar(painel)

    assert painel._atual == "A.md"


# --- apagar ---


def test_apagar_pede_confirmacao_e_remove_do_disco_e_da_lista(c, painel, monkeypatch):
    arquivo = c.criar("Plano", "texto")
    abrir(painel, arquivo.name)
    resposta = Resposta(monkeypatch, resposta=True)

    painel.botao_apagar.click()

    assert esperar(lambda: not arquivo.exists())
    assert "Não dá para desfazer" in resposta.perguntas[0][2]
    assert esperar(lambda: painel.titulo.text() == "Escolha uma nota")
    assert esperar(lambda: painel.lista.count() == 0)


def test_apagar_com_o_nao_nao_apaga(c, painel, monkeypatch):
    arquivo = c.criar("Plano", "texto")
    abrir(painel, arquivo.name)
    Resposta(monkeypatch, resposta=False)

    painel.botao_apagar.click()
    sossegar(painel)

    assert arquivo.exists() and painel._atual == arquivo.name


# --- importar pasta (assistente) ---


@pytest.fixture
def vault(tmp_path):
    base = tmp_path / "MeuVault"
    (base / ".obsidian").mkdir(parents=True)
    (base / ".obsidian" / "app.json").write_text("{}")
    (base / "Projetos").mkdir()
    (base / "Projetos" / "Alfa.md").write_text("# Alfa\nVeja [[Beta]].", encoding="utf-8")
    (base / "Projetos" / "Beta.md").write_text("# Beta\ntexto", encoding="utf-8")
    return base


def test_assistente_previa_importa_e_indexa(c, vault):
    a = AssistenteDeImportacao(None, vault, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)

    assert "2 notas" in a.resumo.text() and "1 com links" in a.resumo.text()
    assert "oculto" in a.resumo.text()
    assert a.lista_previa.count() == 2 and not a.privadas.isChecked()
    assert a.aviso_de_segredo.isHidden()

    a.botao_importar.click()
    assert esperar(lambda: a.concluido)

    assert a.paginas.currentIndex() == 2 and "Pronto: 2 notas" in a.fase.text()
    assert a.botao_fechar.isEnabled()
    assert (cerebro.pasta() / "Importadas" / "MeuVault" / "Projetos" / "Alfa.md").exists()
    assert [r.titulo for r in c.buscar("Alfa")] == ["Alfa", "Beta"]


def test_assistente_avisa_de_segredo_e_ja_marca_privadas(c, tmp_path):
    base = tmp_path / "Notas"
    base.mkdir()
    (base / "Senhas.md").write_text("# Senhas\nsenha = hunter2senhaforte", encoding="utf-8")
    a = AssistenteDeImportacao(None, base, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)

    assert not a.aviso_de_segredo.isHidden() and a.privadas.isChecked()
    a.botao_importar.click()
    assert esperar(lambda: a.concluido)

    assert (cerebro.pasta() / "Privado" / "Importadas" / "Notas" / "Senhas.md").exists()
    assert c.buscar("hunter2") == []


def test_assistente_recusa_o_proprio_cerebro_e_fica_no_passo_um(c):
    (cerebro.pasta() / "sub").mkdir(parents=True)
    a = AssistenteDeImportacao(None, cerebro.pasta() / "sub", c)

    assert esperar(lambda: "fora do Cérebro" in a.erro.text())
    assert a.paginas.currentIndex() == 0 and a.botao_pasta.isEnabled()


def test_assistente_pasta_sem_notas_nao_deixa_importar(c, tmp_path):
    vazia = tmp_path / "Vazia"
    vazia.mkdir()
    a = AssistenteDeImportacao(None, vazia, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)

    assert not a.botao_importar.isEnabled() and a.lista_previa.count() == 0


def test_assistente_voltar_retorna_ao_passo_um(c, vault):
    a = AssistenteDeImportacao(None, vault, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)

    a.botao_voltar.click()

    assert a.paginas.currentIndex() == 0


def test_assistente_nao_fecha_no_meio_da_importacao(c, vault):
    a = AssistenteDeImportacao(None, vault, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)
    a.botao_importar.click()

    a.reject()  # tarefa em curso: o pedido é ignorado
    assert esperar(lambda: a.concluido)
    a.accept()


def test_assistente_com_erro_na_importacao_mostra_e_libera_o_fechar(c, vault, monkeypatch):
    a = AssistenteDeImportacao(None, vault, c)
    assert esperar(lambda: a.paginas.currentIndex() == 1)

    def quebrar(*args, **kwargs):
        raise cerebro.ErroDeFerramenta("O disco está cheio.")

    monkeypatch.setattr(painel_cerebro.cerebro_importar, "importar", quebrar)
    a.botao_importar.click()

    assert esperar(lambda: "disco está cheio" in a.final.text())
    assert a.botao_fechar.isEnabled() and not a.concluido


def test_painel_importar_pasta_atualiza_a_lista(c, painel, vault, monkeypatch):
    painel.show()
    sossegar(painel)
    monkeypatch.setattr(
        AssistenteDeImportacao, "exec", lambda self: self.__dict__.update(concluido=True)
    )

    painel.importar_pasta(vault)

    assert esperar(lambda: painel.estado.text() != "")


# --- arrastar arquivos ---


def soltar(painel, caminhos):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in caminhos])
    evento = QDropEvent(
        QPoint(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    painel.dropEvent(evento)


class CaixaFalsa:
    """Responde à caixa de 'Importar / Importar como privadas / Cancelar'."""

    def __init__(self, monkeypatch, botao):
        self.botao, self.criadas = botao, []
        outer = self

        class Caixa:
            class ButtonRole:
                pass

            def __init__(self, *a):
                self.botoes = {}
                self._clicado = None

            def setWindowTitle(self, *a): ...
            def setText(self, *a): ...
            def setInformativeText(self, *a): ...

            def addButton(self, texto, papel):
                self.botoes[texto] = texto
                return texto

            def setDefaultButton(self, *a): ...
            def exec(self):
                self._clicado = outer.botao

            def clickedButton(self):
                return self._clicado

        monkeypatch.setattr(
            painel_cerebro,
            "QMessageBox",
            type("QM", (Caixa,), {"ButtonRole": QMessageBox.ButtonRole}),
        )


def test_arrastar_arquivos_importa_md_e_txt(c, painel, tmp_path, monkeypatch):
    md = tmp_path / "Ideia.md"
    md.write_text("# Ideia\ncorpo", encoding="utf-8")
    txt = tmp_path / "nota.txt"
    txt.write_text("comprar tinta", encoding="utf-8")
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF")
    CaixaFalsa(monkeypatch, "Importar")

    soltar(painel, [md, txt, pdf])

    assert esperar(lambda: "2 nota(s) importada(s)" in painel.estado.text())
    assert "não é Markdown" in painel.estado.text()
    assert (cerebro.pasta() / "Importadas" / "Ideia.md").exists()


def test_arrastar_como_privadas(c, painel, tmp_path, monkeypatch):
    md = tmp_path / "Ideia.md"
    md.write_text("# Ideia\ncorpo", encoding="utf-8")
    CaixaFalsa(monkeypatch, "Importar como privadas")

    soltar(painel, [md])

    assert esperar(lambda: (cerebro.pasta() / "Privado" / "Importadas" / "Ideia.md").exists())


def test_arrastar_e_cancelar_nao_importa_nada(c, painel, tmp_path, monkeypatch):
    md = tmp_path / "Ideia.md"
    md.write_text("# Ideia", encoding="utf-8")
    CaixaFalsa(monkeypatch, "Cancelar")

    soltar(painel, [md])
    sossegar(painel)

    assert not (cerebro.pasta() / "Importadas").exists()


def test_arrastar_uma_pasta_abre_o_assistente(c, painel, vault, monkeypatch):
    abertas = []
    monkeypatch.setattr(painel, "importar_pasta", lambda pasta=None: abertas.append(pasta))

    soltar(painel, [vault])

    assert abertas == [vault]


# --- janela ---


def test_botao_e_atalho_abrem_uma_so_janela_do_cerebro():
    from app import config
    from app.janela import Janela

    config.salvar(config.padrao())
    janela = Janela()
    try:
        assert janela.botao_cerebro.text() == "CÉREBRO" and janela.painel_cerebro is None

        janela.botao_cerebro.click()
        primeiro = janela.painel_cerebro
        janela.abrir_cerebro()

        assert primeiro is not None and janela.painel_cerebro is primeiro and primeiro.isVisible()
        primeiro.esperar()
    finally:
        janela.close()
    assert not primeiro.isVisible()
