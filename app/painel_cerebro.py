"""Painel do Cérebro (v2, fase 9c): buscar, ler, editar, marcar como privada, apagar e importar.

É o painel do próprio usuário: mostra tudo, inclusive as notas privadas. O que o Orion (o modelo)
pode ler é outra regra, em `cerebro.py`. Tudo que toca arquivos ou o índice roda numa thread: a
busca por significado calcula vetores e pode levar um segundo.
"""

import html
import logging
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, unquote

from PySide6.QtCore import QDate, Qt, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app import cerebro, cerebro_importar, tema
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

ESQUEMA = "nota:"
CAMINHO = Qt.ItemDataRole.UserRole  # onde cada item da lista guarda o caminho da nota
SEM_DATA = QDate(2000, 1, 1)
PREVIA_DE_ARQUIVOS = 20
_LINK = re.compile(r"\[\[([^\]|#\n]+)(#[^\]|\n]*)?(?:\|([^\]\n]*))?\]\]")
FALHA = "Algo deu errado. Veja os detalhes no terminal."


class Tarefa(QThread):
    """Roda uma função fora da janela e devolve o resultado, ou a mensagem de erro."""

    pronta = Signal(object, str)
    andamento = Signal(int, int, str)

    def __init__(self, fazer: Callable, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fazer = fazer

    def run(self) -> None:
        try:
            self.pronta.emit(self._fazer(self), "")
        except ErroDeFerramenta as erro:
            self.pronta.emit(None, str(erro))
        except Exception:
            log.exception("falha numa tarefa do painel do Cérebro")
            self.pronta.emit(None, FALHA)


def _confirmar(pai: QWidget, titulo: str, pergunta: str, detalhe: str, acao: str) -> bool:
    """Cancelar é o padrão, e o texto nunca é interpretado como HTML."""
    caixa = QMessageBox(pai)
    caixa.setWindowTitle(titulo)
    caixa.setTextFormat(Qt.TextFormat.PlainText)
    caixa.setText(pergunta)
    caixa.setInformativeText(detalhe)
    confirmar = caixa.addButton(acao, QMessageBox.ButtonRole.DestructiveRole)
    caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
    caixa.exec()
    return caixa.clickedButton() is confirmar


def _apoio(texto: str = "", estilo: str = "apoio") -> QLabel:
    rotulo = QLabel(texto)
    rotulo.setObjectName(estilo)
    rotulo.setWordWrap(True)
    return rotulo


def _com_links_clicaveis(corpo: str, resolvidos: dict[str, str]) -> str:
    """Troca [[nota]] por um link que o painel entende; o que não existe fica em itálico."""

    def trocar(achado: re.Match) -> str:
        alvo, apelido = achado.group(1).strip(), (achado.group(3) or "").strip()
        texto = (apelido or alvo).replace("[", "(").replace("]", ")")
        destino = resolvidos.get(alvo)
        if destino is None:
            return f"*{texto}*"
        return f"[{texto}]({ESQUEMA}{quote(destino)})"

    return _LINK.sub(trocar, corpo)


def _html_do_markdown(markdown: str) -> str:
    """O Qt pinta os links de azul-escuro, que some no fundo do Orion: troca pela cor do tema."""
    documento = QTextDocument()
    documento.setMarkdown(markdown)
    return re.sub(r"(?i)color:\s*#0000ff", f"color:{tema.ACCENT_FORTE}", documento.toHtml())


class AssistenteDeImportacao(QDialog):
    """Três passos: escolher a pasta, ver o que entra, importar e indexar."""

    def __init__(
        self,
        parent: QWidget | None = None,
        pasta: Path | None = None,
        notas: cerebro.Cerebro | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Importar pasta de notas")
        self.setModal(True)
        self.resize(560, 460)
        self._notas = notas or cerebro.Cerebro()
        self._previa: cerebro_importar.Previa | None = None
        self._tarefa: Tarefa | None = None
        self.concluido = False
        self.relatorio: cerebro_importar.Relatorio | None = None

        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_pasta())
        self.paginas.addWidget(self._pagina_previa())
        self.paginas.addWidget(self._pagina_indexar())
        coluna = QVBoxLayout(self)
        coluna.addWidget(self.paginas)
        if pasta is not None:
            self._escolher(pasta)

    # --- passo 1 ---

    def _pagina_pasta(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.addWidget(_apoio("PASSO 1 DE 3 · ESCOLHER A PASTA", "status"))
        coluna.addWidget(
            _apoio(
                "Uma pasta de notas Markdown, como um vault do Obsidian. As notas são copiadas "
                "para o Cérebro; a pasta original não é alterada. Os links [[ ]] continuam "
                "valendo. Pastas e arquivos ocultos (.obsidian, .git) ficam de fora."
            )
        )
        self.botao_pasta = QPushButton("ESCOLHER PASTA…")
        self.botao_pasta.setAutoDefault(False)
        self.botao_pasta.clicked.connect(self.escolher_pasta)
        self.rotulo_pasta = _apoio("Nenhuma pasta escolhida.")
        self.erro = _apoio("", "aviso")
        coluna.addWidget(self.botao_pasta)
        coluna.addWidget(self.rotulo_pasta)
        coluna.addWidget(self.erro)
        coluna.addStretch()
        return pagina

    def escolher_pasta(self) -> None:
        escolhida = QFileDialog.getExistingDirectory(self, "Escolher a pasta de notas")
        if escolhida:
            self._escolher(Path(escolhida))

    def _escolher(self, pasta: Path) -> None:
        self.botao_pasta.setEnabled(False)
        self.erro.setText("")
        self.rotulo_pasta.setText(f"Lendo {pasta}…")
        self._tarefa = Tarefa(lambda _: cerebro_importar.prever(pasta), self)
        self._tarefa.pronta.connect(self._ao_prever)
        self._tarefa.start()

    @Slot(object, str)
    def _ao_prever(self, previa, erro: str) -> None:
        self.botao_pasta.setEnabled(True)
        if erro:
            self.rotulo_pasta.setText("Nenhuma pasta escolhida.")
            self.erro.setText(f"✖ {erro}")
            return
        self._previa = previa
        self._mostrar_previa(previa)
        self.paginas.setCurrentIndex(1)

    # --- passo 2 ---

    def _pagina_previa(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.addWidget(_apoio("PASSO 2 DE 3 · O QUE VAI ENTRAR", "status"))
        self.resumo = _apoio("")
        self.lista_previa = QListWidget()
        self.lista_previa.setAccessibleName("Notas que serão importadas")
        self.aviso_de_segredo = _apoio("", "aviso")
        self.privadas = QCheckBox("Marcar todas como privadas (o Orion nunca as lê nem as envia)")
        self.botao_voltar = QPushButton("VOLTAR")
        self.botao_voltar.setAutoDefault(False)
        self.botao_voltar.clicked.connect(lambda: self.paginas.setCurrentIndex(0))
        self.botao_importar = QPushButton("IMPORTAR")
        self.botao_importar.setAutoDefault(False)
        self.botao_importar.clicked.connect(self.importar)
        linha = QHBoxLayout()
        linha.addWidget(self.botao_voltar)
        linha.addStretch()
        linha.addWidget(self.botao_importar)
        for item in (self.resumo, self.lista_previa, self.aviso_de_segredo, self.privadas):
            coluna.addWidget(item)
        coluna.addLayout(linha)
        return pagina

    def _mostrar_previa(self, previa: cerebro_importar.Previa) -> None:
        megas = previa.tamanho / 1_000_000
        linhas = [
            f"{len(previa.arquivos)} notas ({megas:.1f} MB) de {previa.origem}.",
            f"{previa.com_links} com links [[ ]]; {previa.privadas_declaradas} já privadas.",
        ]
        if ignorados := cerebro_importar.resumo_dos_ignorados(previa.ignorados):
            linhas.append(f"Ficam de fora: {ignorados}.")
        self.resumo.setText("\n".join(linhas))
        self.lista_previa.clear()
        self.lista_previa.addItems(previa.arquivos[:PREVIA_DE_ARQUIVOS])
        if len(previa.arquivos) > PREVIA_DE_ARQUIVOS:
            self.lista_previa.addItem(f"… e mais {len(previa.arquivos) - PREVIA_DE_ARQUIVOS}")
        self.aviso_de_segredo.setText(
            f"⚠ {previa.com_segredo} nota(s) parecem ter senha, chave ou documento pessoal. "
            "Marcá-las como privadas é o mais seguro."
            if previa.com_segredo
            else ""
        )
        self.aviso_de_segredo.setVisible(bool(previa.com_segredo))
        self.privadas.setChecked(bool(previa.com_segredo))
        self.botao_importar.setEnabled(bool(previa.arquivos))

    # --- passo 3 ---

    def _pagina_indexar(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.addWidget(_apoio("PASSO 3 DE 3 · IMPORTAR E INDEXAR", "status"))
        self.fase = _apoio("")
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.final = _apoio("", "aviso")
        self.botao_fechar = QPushButton("FECHAR")
        self.botao_fechar.setAutoDefault(False)
        self.botao_fechar.setEnabled(False)
        self.botao_fechar.clicked.connect(self.accept)
        for item in (self.fase, self.barra, self.final):
            coluna.addWidget(item)
        coluna.addStretch()
        coluna.addWidget(self.botao_fechar)
        return pagina

    def importar(self) -> None:
        if self._previa is None:
            return
        origem, privadas = self._previa.origem, self.privadas.isChecked()
        self.paginas.setCurrentIndex(2)
        self.fase.setText("Copiando as notas…")
        self.barra.setRange(0, 0)

        def fazer(tarefa: Tarefa):
            relatorio = cerebro_importar.importar(
                origem,
                privadas,
                self._notas,
                lambda feitos, total: tarefa.andamento.emit(feitos, total, "copiando"),
            )
            self._notas.incorporar_tudo(
                lambda feitos, total: tarefa.andamento.emit(feitos, total, "vetores")
            )
            return relatorio

        self._tarefa = Tarefa(fazer, self)
        self._tarefa.andamento.connect(self._ao_andar)
        self._tarefa.pronta.connect(self._ao_importar)
        self._tarefa.start()

    @Slot(int, int, str)
    def _ao_andar(self, feitos: int, total: int, fase: str) -> None:
        self.fase.setText(
            "Copiando as notas…" if fase == "copiando" else "Calculando a busca por significado…"
        )
        self.barra.setRange(0, max(total, 1))
        self.barra.setValue(feitos)

    @Slot(object, str)
    def _ao_importar(self, relatorio, erro: str) -> None:
        self.botao_fechar.setEnabled(True)
        self.barra.setRange(0, 1)
        self.barra.setValue(1 if not erro else 0)
        if erro:
            self.fase.setText("A importação parou.")
            self.final.setText(f"✖ {erro}")
            return
        self.concluido = True
        self.relatorio = relatorio
        self.fase.setText(f"Pronto: {relatorio.copiados} notas em Cérebro\\{relatorio.pasta}.")
        self.final.setText("")

    def done(self, resultado: int) -> None:
        if self._tarefa is not None and self._tarefa.isRunning():
            return  # copiar não se interrompe no meio: espera acabar
        super().done(resultado)


class PainelCerebro(QDialog):
    def __init__(self, parent: QWidget | None = None, notas: cerebro.Cerebro | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cérebro")
        self.setModal(False)
        self.resize(1000, 660)
        self.setAcceptDrops(True)
        self._notas = notas or cerebro.Cerebro()
        self._atual: str | None = None  # caminho da nota aberta
        self._historico: list[str] = []
        self._senha = 0  # a busca mais nova vence; as antigas são descartadas
        self._tarefas: set[Tarefa] = set()
        self._editando = False
        self._texto_original = ""
        self._criar_interface()
        atalho = QShortcut(QKeySequence("Ctrl+S"), self)
        atalho.activated.connect(self._salvar_se_editando)

    # --- montagem ---

    def _criar_interface(self) -> None:
        self.consulta = QLineEdit()
        self.consulta.setPlaceholderText("Buscar nas notas (ou deixe vazio para ver as mais novas)")
        self.consulta.setAccessibleName("Buscar nas notas")
        self.consulta.returnPressed.connect(self.buscar)
        self.botao_buscar = QPushButton("BUSCAR")
        self.botao_buscar.setAutoDefault(False)
        self.botao_buscar.clicked.connect(self.buscar)
        self.botao_importar = QPushButton("IMPORTAR PASTA…")
        self.botao_importar.setAutoDefault(False)
        self.botao_importar.clicked.connect(self.importar_pasta)
        topo = QHBoxLayout()
        topo.addWidget(self.consulta, stretch=1)
        topo.addWidget(self.botao_buscar)
        topo.addWidget(self.botao_importar)

        self.tipo = QComboBox()
        for rotulo, valor in (("Qualquer tipo", None), ("Nota", "nota"), ("Reunião", "reuniao")):
            self.tipo.addItem(rotulo, valor)
        self.origem = QComboBox()
        for rotulo, valor in (
            ("Qualquer origem", None),
            ("Feita pelo Orion", "orion"),
            ("De reunião", "reuniao"),
            ("Importada", "importada"),
        ):
            self.origem.addItem(rotulo, valor)
        self.desde, self.ate = QDateEdit(), QDateEdit()
        for campo, dica in ((self.desde, "Desde"), (self.ate, "Até")):
            campo.setCalendarPopup(True)
            campo.setDisplayFormat("dd/MM/yyyy")
            campo.setMinimumDate(SEM_DATA)
            campo.setSpecialValueText("qualquer data")
            campo.setDate(SEM_DATA)
            campo.setAccessibleName(dica)
        for combo in (self.tipo, self.origem):
            combo.currentIndexChanged.connect(lambda _: self.buscar())
        for campo in (self.desde, self.ate):
            campo.dateChanged.connect(lambda _: self.buscar())
        filtros = QHBoxLayout()
        for rotulo, campo in (
            (None, self.tipo),
            (None, self.origem),
            ("de", self.desde),
            ("até", self.ate),
        ):
            if rotulo:
                filtros.addWidget(_apoio(rotulo))
            filtros.addWidget(campo)
        filtros.addStretch()

        self.lista = QListWidget()
        self.lista.setAccessibleName("Notas")
        self.lista.setMinimumWidth(300)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.lista.currentItemChanged.connect(self._ao_escolher)
        self.estado = _apoio("")
        esquerda = QVBoxLayout()
        esquerda.addWidget(self.lista, stretch=1)
        esquerda.addWidget(self.estado)

        self.titulo = QLabel("")
        self.titulo.setObjectName("tituloPainel")
        self.titulo.setWordWrap(True)
        self.meta = _apoio("")
        self.texto = QTextBrowser()
        self.texto.setOpenLinks(False)
        self.texto.setOpenExternalLinks(False)
        self.texto.setAccessibleName("Texto da nota")
        self.texto.anchorClicked.connect(self._ao_clicar_no_link)
        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName("Editar a nota")
        self.paginas = QStackedWidget()
        self.paginas.addWidget(self.texto)
        self.paginas.addWidget(self.editor)
        self.relacionadas = QLabel("")
        self.relacionadas.setWordWrap(True)
        self.relacionadas.setTextFormat(Qt.TextFormat.RichText)
        self.relacionadas.setOpenExternalLinks(False)
        self.relacionadas.linkActivated.connect(self._ao_clicar_relacionada)
        self.erro = _apoio("", "aviso")

        self.botao_voltar = QPushButton("‹")
        self.botao_voltar.setAccessibleName("Voltar para a nota anterior")
        self.botao_voltar.setToolTip("Voltar para a nota anterior")
        self.botao_voltar.setAutoDefault(False)
        self.botao_voltar.clicked.connect(self.voltar)
        self.botao_privada = QPushButton("PRIVADA")
        self.botao_privada.setCheckable(True)
        self.botao_privada.setToolTip("Privada: o Orion nunca a lê nem a envia ao modelo")
        self.botao_privada.clicked.connect(self.alternar_privada)
        self.botao_editar = QPushButton("EDITAR")
        self.botao_editar.clicked.connect(self.editar)
        self.botao_salvar = QPushButton("SALVAR")
        self.botao_salvar.clicked.connect(self.salvar)
        self.botao_cancelar = QPushButton("CANCELAR")
        self.botao_cancelar.clicked.connect(self.cancelar_edicao)
        self.botao_apagar = QPushButton("APAGAR")
        self.botao_apagar.clicked.connect(self.apagar)
        for botao in (
            self.botao_voltar,
            self.botao_privada,
            self.botao_editar,
            self.botao_salvar,
            self.botao_cancelar,
            self.botao_apagar,
        ):
            botao.setAutoDefault(False)
        acoes = QHBoxLayout()
        for botao in (
            self.botao_voltar,
            self.botao_privada,
            self.botao_editar,
            self.botao_salvar,
            self.botao_cancelar,
        ):
            acoes.addWidget(botao)
        acoes.addStretch()
        acoes.addWidget(self.botao_apagar)
        direita = QVBoxLayout()
        for item in (self.titulo, self.meta):
            direita.addWidget(item)
        direita.addWidget(self.paginas, stretch=1)
        direita.addWidget(self.relacionadas)
        direita.addWidget(self.erro)
        direita.addLayout(acoes)

        meio = QHBoxLayout()
        meio.addLayout(esquerda, stretch=2)
        meio.addLayout(direita, stretch=3)
        coluna = QVBoxLayout(self)
        coluna.addLayout(topo)
        coluna.addLayout(filtros)
        coluna.addLayout(meio, stretch=1)
        coluna.addWidget(
            _apoio(
                "Arraste arquivos .md ou .txt para cá para importá-los. "
                "As privadas aparecem como [privada]."
            )
        )
        self._mostrar_cartao(None)

    # --- tarefas ---

    def _rodar(self, fazer: Callable, ao_terminar: Callable[[object, str], None]) -> None:
        tarefa = Tarefa(fazer, self)
        self._tarefas.add(tarefa)

        def terminou(resultado, erro, tarefa=tarefa):
            self._tarefas.discard(tarefa)
            ao_terminar(resultado, erro)

        tarefa.pronta.connect(terminou)
        tarefa.finished.connect(tarefa.deleteLater)
        tarefa.start()

    def esperar(self, ms: int = 10_000) -> None:
        """Para o fechamento e os testes: deixa as tarefas em curso acabarem."""
        for tarefa in list(self._tarefas):
            tarefa.wait(ms)

    # --- lista e busca ---

    def showEvent(self, evento) -> None:  # noqa: N802
        super().showEvent(evento)
        self.buscar()

    def _filtros(self) -> dict:
        def data(campo: QDateEdit) -> str | None:
            return None if campo.date() == SEM_DATA else campo.date().toString("yyyy-MM-dd")

        return {
            "tipo": self.tipo.currentData(),
            "origem": self.origem.currentData(),
            "desde": data(self.desde),
            "ate": data(self.ate),
        }

    def buscar(self) -> None:
        consulta = self.consulta.text().strip()
        filtros = self._filtros()
        self._senha += 1
        senha = self._senha
        self.estado.setText("Buscando…" if consulta else "Lendo as notas…")

        def fazer(_):
            if consulta:
                return self._notas.buscar(
                    consulta, limite=cerebro.RESULTADOS_MAXIMOS, incluir_privadas=True, **filtros
                )
            return self._notas.listar(limite=100, **filtros)

        self._rodar(fazer, lambda r, e: self._ao_buscar(senha, consulta, r, e))

    def _ao_buscar(self, senha: int, consulta: str, achados, erro: str) -> None:
        if senha != self._senha:
            return  # chegou uma busca mais nova
        atual = self._atual
        self.lista.blockSignals(True)
        self.lista.clear()
        if erro:
            self.estado.setText(f"✖ {erro}")
            self.lista.blockSignals(False)
            return
        for r in achados:
            self.lista.addItem(self._item(r))
        for i in range(self.lista.count()):
            if self.lista.item(i).data(CAMINHO) == atual:
                self.lista.setCurrentRow(i)
        self.lista.blockSignals(False)
        if not achados:
            self.estado.setText("Nenhuma nota encontrada." if consulta else "Nenhuma nota ainda.")
        else:
            quantas = f"{len(achados)} nota(s)"
            self.estado.setText(quantas + (" achada(s)." if consulta else ", as mais novas."))

    @staticmethod
    def _item(r: cerebro.Resultado) -> QListWidgetItem:
        cadeado = "[privada] " if r.privada else ""
        via = f" · {r.via}" if r.via else ""
        data = f" · {r.criada[:10]}" if r.criada else ""
        item = QListWidgetItem(f"{cadeado}{r.titulo}\n{r.trecho[:90]}\n{r.caminho}{via}{data}")
        item.setData(CAMINHO, r.caminho)
        item.setToolTip(r.caminho)
        return item

    def _ao_escolher(self, item: QListWidgetItem | None, _antigo=None) -> None:
        if item is not None and not self._editando:
            self.abrir(item.data(CAMINHO))

    # --- cartão ---

    def abrir(self, caminho: str, empilhar: bool = True) -> None:
        if self._editando:
            return
        if empilhar and self._atual and self._atual != caminho:
            self._historico.append(self._atual)

        def fazer(_):
            nota = self._notas.abrir(caminho)
            ligacoes = self._notas.links_da_nota(caminho)
            vizinhas = self._notas.vizinhas(caminho, incluir_privadas=True)
            return nota, ligacoes, vizinhas

        self._rodar(fazer, lambda r, e: self._ao_abrir(caminho, r, e))

    def _ao_abrir(self, caminho: str, resultado, erro: str) -> None:
        if erro:
            self._mostrar_cartao(None)
            self.erro.setText(f"✖ {erro}")
            return
        nota, ligacoes, vizinhas = resultado
        self._atual = caminho
        resolvidos = {alvo: destino for alvo, destino in ligacoes if destino}
        self.titulo.setText(nota.titulo)
        origem = {"orion": "feita pelo Orion", "reuniao": "de reunião"}.get(
            nota.origem, nota.origem
        )
        self.meta.setText(f"{nota.caminho} · {origem} · {nota.criada[:10]}")
        self.texto.setHtml(_html_do_markdown(_com_links_clicaveis(nota.texto, resolvidos)))
        self.relacionadas.setText(self._html_das_relacionadas(vizinhas))
        self.relacionadas.setVisible(bool(self.relacionadas.text()))
        self.erro.setText("")
        self.botao_privada.blockSignals(True)
        self.botao_privada.setChecked(nota.privada)
        self.botao_privada.blockSignals(False)
        self._mostrar_cartao(nota)

    @staticmethod
    def _html_das_relacionadas(vizinhas: cerebro.Vizinhas) -> str:
        def lista(rotulo: str, pares) -> str:
            if not pares:
                return ""
            itens = "; ".join(
                f'<a style="color:{tema.ACCENT_FORTE}" href="{ESQUEMA}{quote(c)}">'
                f"{html.escape(t)}</a>"
                for c, t in pares
            )
            return f"<p><b>{rotulo}:</b> {itens}</p>"

        return lista("Liga para", vizinhas.saidas) + lista("Citada por", vizinhas.entradas)

    def _mostrar_cartao(self, nota: cerebro.Nota | None) -> None:
        aberta = nota is not None
        if not aberta:
            self._atual = None
            self.titulo.setText("Escolha uma nota")
            self.meta.setText("")
            self.texto.clear()
            self.relacionadas.setText("")
            self.relacionadas.hide()
        for botao in (self.botao_privada, self.botao_editar, self.botao_apagar):
            botao.setEnabled(aberta and not self._editando)
        self.botao_voltar.setEnabled(bool(self._historico) and not self._editando)
        self.botao_salvar.setVisible(self._editando)
        self.botao_cancelar.setVisible(self._editando)
        self.botao_editar.setVisible(not self._editando)
        self.paginas.setCurrentIndex(1 if self._editando else 0)

    def _ao_clicar_no_link(self, url: QUrl) -> None:
        destino = url.toString()
        if destino.startswith(ESQUEMA):  # só links de nota; o resto de um Markdown não abre
            self.abrir(unquote(destino.removeprefix(ESQUEMA)))

    def _ao_clicar_relacionada(self, destino: str) -> None:
        if destino.startswith(ESQUEMA):
            self.abrir(unquote(destino.removeprefix(ESQUEMA)))

    def voltar(self) -> None:
        if self._historico and not self._editando:
            self.abrir(self._historico.pop(), empilhar=False)

    # --- privada, editar, apagar ---

    def alternar_privada(self) -> None:
        if self._atual is None or self._editando:
            return
        caminho, privada = self._atual, self.botao_privada.isChecked()
        if not privada and not _confirmar(
            self,
            "Tornar pública",
            "Tornar esta nota pública?",
            "O Orion poderá ler o texto dela e enviá-lo ao provedor do modelo quando você "
            "perguntar sobre o assunto.",
            "Tornar pública",
        ):
            self.botao_privada.setChecked(True)
            return

        def fazer(_):
            return self._notas.definir_privada(caminho, privada)

        def terminou(novo, erro: str) -> None:
            if erro:
                self.erro.setText(f"✖ {erro}")
                self.botao_privada.setChecked(not privada)
                return
            self._historico = [novo if h == caminho else h for h in self._historico]
            self._atual = None
            self.abrir(novo, empilhar=False)
            self.buscar()

        self._rodar(fazer, terminou)

    def editar(self) -> None:
        if self._atual is None:
            return
        caminho = self._atual

        def fazer(_):
            return self._notas.abrir(caminho).texto

        def terminou(texto, erro: str) -> None:
            if erro:
                self.erro.setText(f"✖ {erro}")
                return
            self._editando = True
            self._texto_original = texto
            self.editor.setPlainText(texto)
            self.erro.setText("")
            self._mostrar_cartao(self._nota_aberta())
            self.editor.setFocus()

        self._rodar(fazer, terminou)

    def _nota_aberta(self) -> cerebro.Nota | None:
        return None if self._atual is None else cerebro.Nota(self._atual, "", "", False, "")

    def _salvar_se_editando(self) -> None:
        if self._editando:
            self.salvar()

    def salvar(self) -> None:
        if not self._editando or self._atual is None:
            return
        caminho, texto = self._atual, self.editor.toPlainText()
        self.botao_salvar.setEnabled(False)

        def fazer(_):
            self._notas.salvar_corpo(caminho, texto)

        def terminou(_, erro: str) -> None:
            self.botao_salvar.setEnabled(True)
            if erro:
                self.erro.setText(f"✖ {erro}")
                return
            self._editando = False
            self._atual = None
            self.abrir(caminho, empilhar=False)
            self.buscar()

        self._rodar(fazer, terminou)

    def cancelar_edicao(self) -> None:
        if not self._editando:
            return
        mudou = self.editor.toPlainText() != self._texto_original
        if mudou and not _confirmar(
            self,
            "Descartar as mudanças",
            "Descartar o que você escreveu?",
            "A nota volta ao que estava.",
            "Descartar",
        ):
            return
        self._editando = False
        self.erro.setText("")
        self._mostrar_cartao(self._nota_aberta())

    def apagar(self) -> None:
        if self._atual is None or self._editando:
            return
        caminho = self._atual
        if not _confirmar(
            self,
            "Apagar a nota",
            f"Apagar {self.titulo.text()}?",
            f"O arquivo {caminho} será apagado do disco. Não dá para desfazer.",
            "Apagar",
        ):
            return

        def terminou(_, erro: str) -> None:
            if erro:
                self.erro.setText(f"✖ {erro}")
                return
            self._historico = [h for h in self._historico if h != caminho]
            self._mostrar_cartao(None)
            self.buscar()

        self._rodar(lambda _: self._notas.apagar(caminho), terminou)

    # --- importar ---

    def importar_pasta(self, pasta: Path | None = None) -> None:
        assistente = AssistenteDeImportacao(self, pasta, self._notas)
        assistente.exec()
        concluido = assistente.concluido
        assistente.deleteLater()
        if concluido:
            self.buscar()

    def dragEnterEvent(self, evento) -> None:  # noqa: N802
        if evento.mimeData().hasUrls() and any(u.isLocalFile() for u in evento.mimeData().urls()):
            evento.acceptProposedAction()

    def dropEvent(self, evento) -> None:  # noqa: N802
        caminhos = [Path(u.toLocalFile()) for u in evento.mimeData().urls() if u.isLocalFile()]
        evento.acceptProposedAction()
        self.importar_arrastados(caminhos)

    def importar_arrastados(self, caminhos: list[Path]) -> None:
        if not caminhos:
            return
        if len(caminhos) == 1 and caminhos[0].is_dir():
            self.importar_pasta(caminhos[0])  # uma pasta solta abre o assistente
            return
        caixa = QMessageBox(self)
        caixa.setWindowTitle("Importar para o Cérebro")
        caixa.setText(f"Importar {len(caminhos)} arquivo(s) para o Cérebro?")
        caixa.setInformativeText(
            "Só .md e .txt entram. As privadas o Orion nunca lê nem envia ao modelo."
        )
        publico = caixa.addButton("Importar", QMessageBox.ButtonRole.AcceptRole)
        privado = caixa.addButton("Importar como privadas", QMessageBox.ButtonRole.AcceptRole)
        caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        caixa.exec()
        escolhido = caixa.clickedButton()
        if escolhido not in (publico, privado):
            return
        privadas = escolhido == privado

        def terminou(relatorio, erro: str) -> None:
            if erro:
                self.estado.setText(f"✖ {erro}")
                return
            texto = f"{relatorio.copiados} nota(s) importada(s)."
            if ignorados := cerebro_importar.resumo_dos_ignorados(relatorio.ignorados):
                texto += f" Ficaram de fora: {ignorados}."
            self.buscar()
            self.estado.setText(texto)

        self._rodar(
            lambda _: cerebro_importar.importar_arquivos(caminhos, privadas, self._notas),
            terminou,
        )

    def done(self, resultado: int) -> None:
        self.esperar()
        super().done(resultado)
