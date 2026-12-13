"""Histórico editável da conversa, guardado só em memória.

A lista `mensagens` é a única fonte: o que é editado ou apagado aqui deixa de ir ao LLM.
"""

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.paineis import PainelVidro

LIMITE_CONTEXTO = 20
ALTURA_ABERTO = 130
AUTORES = {"user": "Você", "assistant": "Orion"}


class Historico(PainelVidro):
    def __init__(self, animar: bool = True) -> None:
        super().__init__("Histórico")
        self.mensagens: list[dict] = []
        self._bloqueado = False
        self._parcial: QListWidgetItem | None = None

        self.alternar = QPushButton()
        self.alternar.setCheckable(True)
        self.alternar.toggled.connect(self._abrir)
        self.botao_editar = QPushButton("EDITAR")
        self.botao_editar.clicked.connect(self._pedir_edicao)
        self.botao_apagar = QPushButton("APAGAR")
        self.botao_apagar.clicked.connect(self._apagar_selecionada)
        self.botao_limpar = QPushButton("LIMPAR TUDO")
        self.botao_limpar.clicked.connect(self._pedir_limpeza)
        botoes = QHBoxLayout()
        botoes.addWidget(self.alternar)
        botoes.addStretch()
        for botao in (self.botao_editar, self.botao_apagar, self.botao_limpar):
            botoes.addWidget(botao)

        self.lista = QListWidget()
        self.lista.setAccessibleName("Histórico da conversa")
        self.lista.setWordWrap(True)
        # Por pixel: uma resposta mais alta que a lista continua legível até o fim.
        self.lista.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.lista.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista.itemActivated.connect(lambda _: self._pedir_edicao())
        self.lista.currentRowChanged.connect(lambda _: self._atualizar_botoes())
        apagar = QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.lista)
        apagar.setContext(Qt.ShortcutContext.WidgetShortcut)
        apagar.activated.connect(self._apagar_selecionada)

        conteudo = QVBoxLayout()
        conteudo.addLayout(botoes)
        conteudo.addWidget(self.lista)
        self.corpo.addLayout(conteudo)

        self._animacao = QPropertyAnimation(self.lista, b"maximumHeight", self)
        self.animar(animar)
        self._animacao.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animacao.finished.connect(self._ao_terminar_animacao)
        self.lista.setMaximumHeight(0)
        self.lista.hide()
        self._abrir(False)
        self._atualizar_botoes()

    def animar(self, ligado: bool) -> None:
        self._animacao.setDuration(200 if ligado else 0)

    def adicionar(self, papel: str, texto: str, enviar: bool = True) -> None:
        """Com enviar=False a mensagem aparece, mas não vai ao modelo (avisos e comandos)."""
        self.mensagens.append({"role": papel, "content": texto, "enviar": enviar})
        self._redesenhar(len(self.mensagens) - 1)
        self.alternar.setChecked(True)

    def para_llm(self) -> list[dict]:
        """Cópias só com os campos da API."""
        validas = [m for m in self.mensagens if m["enviar"]]
        return [{"role": m["role"], "content": m["content"]} for m in validas[-LIMITE_CONTEXTO:]]

    def mostrar_parcial(self, texto: str) -> None:
        """Resposta que ainda está chegando; só entra na lista de mensagens ao terminar."""
        if self._parcial is None:
            self._parcial = QListWidgetItem()
            self.lista.addItem(self._parcial)
            self.alternar.setChecked(True)
        self._parcial.setText(f"{AUTORES['assistant']}: {texto}")
        self.lista.scrollToBottom()

    def editar(self, indice: int, texto: str) -> None:
        if self._bloqueado or not texto.strip():
            return
        self.mensagens[indice]["content"] = texto.strip()
        self._redesenhar(indice)

    def apagar(self, indice: int) -> None:
        if self._bloqueado:
            return
        del self.mensagens[indice]
        self._redesenhar(min(indice, len(self.mensagens) - 1))

    def limpar(self) -> None:
        if self._bloqueado:
            return
        self.mensagens.clear()
        self._redesenhar(-1)

    def bloquear(self, bloqueado: bool) -> None:
        """Impede alterações enquanto há uma resposta a caminho."""
        self._bloqueado = bloqueado
        self._atualizar_botoes()

    def _redesenhar(self, selecionada: int) -> None:
        self.lista.clear()
        self._parcial = None
        self.lista.addItems([f"{AUTORES[m['role']]}: {m['content']}" for m in self.mensagens])
        self.lista.setCurrentRow(selecionada)
        self.lista.scrollToBottom()
        self._atualizar_botoes()

    def _atualizar_botoes(self) -> None:
        tem_selecao = self.lista.currentRow() >= 0 and not self._bloqueado
        self.botao_editar.setEnabled(tem_selecao)
        self.botao_apagar.setEnabled(tem_selecao)
        self.botao_limpar.setEnabled(bool(self.mensagens) and not self._bloqueado)

    def _abrir(self, aberto: bool) -> None:
        self.alternar.setText("OCULTAR" if aberto else "MOSTRAR")
        self.alternar.setAccessibleName("Ocultar histórico" if aberto else "Mostrar histórico")
        for botao in (self.botao_editar, self.botao_apagar, self.botao_limpar):
            botao.setVisible(aberto)
        if aberto:
            self.lista.show()
        self._animacao.stop()
        self._animacao.setStartValue(self.lista.maximumHeight())
        self._animacao.setEndValue(ALTURA_ABERTO if aberto else 0)
        self._animacao.start()

    def _ao_terminar_animacao(self) -> None:
        if not self.alternar.isChecked():
            self.lista.hide()

    def _apagar_selecionada(self) -> None:
        if (indice := self.lista.currentRow()) >= 0:
            self.apagar(indice)

    def _criar_dialogo_de_edicao(self, texto: str) -> QInputDialog:
        dialogo = QInputDialog(self)
        dialogo.setWindowTitle("Editar mensagem")
        dialogo.setLabelText("Texto da mensagem:")
        dialogo.setOption(QInputDialog.InputDialogOption.UsePlainTextEditForTextInput)
        dialogo.setTextValue(texto)
        dialogo.setOkButtonText("Salvar")
        dialogo.setCancelButtonText("Cancelar")
        return dialogo

    def _criar_dialogo_de_limpeza(self) -> tuple[QMessageBox, QPushButton]:
        total = len(self.mensagens)
        mensagens = "1 mensagem" if total == 1 else f"{total} mensagens"
        dialogo = QMessageBox(self)
        dialogo.setWindowTitle("Limpar histórico")
        dialogo.setText(f"Apagar {mensagens} desta conversa? Não dá para desfazer.")
        apagar = dialogo.addButton(f"Apagar {mensagens}", QMessageBox.ButtonRole.DestructiveRole)
        cancelar = dialogo.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        dialogo.setDefaultButton(cancelar)
        return dialogo, apagar

    def _pedir_edicao(self) -> None:
        indice = self.lista.currentRow()
        if indice < 0 or self._bloqueado:
            return
        dialogo = self._criar_dialogo_de_edicao(self.mensagens[indice]["content"])
        if dialogo.exec():
            self.editar(indice, dialogo.textValue())

    def _pedir_limpeza(self) -> None:
        dialogo, apagar = self._criar_dialogo_de_limpeza()
        dialogo.exec()
        if dialogo.clickedButton() is apagar:
            self.limpar()
