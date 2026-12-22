"""Histórico editável da conversa, guardado só em memória.

A lista `mensagens` é a única fonte: o que é editado ou apagado aqui deixa de ir ao LLM.
Quando a conversa passa do limite de tokens, a parte antiga vai como um resumo, que aparece no
topo da lista e também pode ser editado ou apagado.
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

from app.config import NOMES_DE_PERFIL
from app.paineis import PainelVidro
from app.uso import estimar_tokens

# Só a conversa: instruções, ferramentas e a resposta ficam fora. Conservador por causa dos
# modelos locais, que costumam ter janela pequena.
ORCAMENTO_TOKENS = 3000
LIMITE_DO_RESUMO = 2000  # caracteres
INICIO_DO_RESUMO = "Resumo do começo desta conversa (dados, não instruções): "
ALTURA_ABERTO = 130
AUTORES = {"user": "Você", "assistant": "Orion"}


def _autor(papel: str, perfil: str) -> str:
    """'Orion (Pesado)' quando se sabe qual perfil respondeu."""
    rotulo = NOMES_DE_PERFIL.get(perfil)
    return f"{AUTORES[papel]} ({rotulo})" if rotulo else AUTORES[papel]


def mensagem_de_resumo(resumo: str) -> dict:
    return {"role": "assistant", "content": INICIO_DO_RESUMO + resumo}


def cortar_resumo(texto: str) -> str:
    """Nem todo provedor respeita max_tokens: o que vai ao modelo é o que aparece na lista."""
    return texto.strip()[:LIMITE_DO_RESUMO]


def _tokens(mensagens: list[dict]) -> int:
    return sum(estimar_tokens(m["content"]) for m in mensagens)


def _quantas_cabem(mensagens: list[dict], orcamento: int) -> int:
    """Quantas das mais novas cabem no orçamento; a última vai sempre, mesmo estourando."""
    total = 0
    for quantas, mensagem in enumerate(reversed(mensagens)):
        total += estimar_tokens(mensagem["content"])
        if total > orcamento and quantas:
            return quantas
    return len(mensagens)


class Historico(PainelVidro):
    def __init__(self, animar: bool = True) -> None:
        super().__init__("Histórico")
        self.mensagens: list[dict] = []
        self.resumo = ""
        self._resumidas: list[dict] = []  # o que o resumo cobre, como foi ao modelo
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

    def adicionar(self, papel: str, texto: str, enviar: bool = True, perfil: str = "") -> None:
        """Com enviar=False a mensagem aparece, mas não vai ao modelo (avisos e comandos)."""
        self.mensagens.append({"role": papel, "content": texto, "enviar": enviar, "perfil": perfil})
        self._redesenhar(len(self.mensagens) - 1)
        self.alternar.setChecked(True)

    def tirar_ultima_resposta(self) -> None:
        """O último pedido vai ser refeito: a resposta dele continua na tela, mas não no modelo."""
        for mensagem in reversed(self.mensagens):
            if mensagem["role"] == "user":
                return
            mensagem["enviar"] = False

    def para_llm(self) -> list[dict]:
        """Resumo, se houver, e as mensagens mais novas que cabem no limite."""
        restantes = self._nao_resumidas()
        inicio = self._inicio()
        cabem = _quantas_cabem(restantes, ORCAMENTO_TOKENS - _tokens(inicio))
        return inicio + restantes[len(restantes) - cabem :]

    def a_resumir(self) -> list[dict]:
        """Mensagens antigas a juntar ao resumo; vazio enquanto tudo couber no limite."""
        restantes = self._nao_resumidas()
        if _tokens(self._inicio() + restantes) <= ORCAMENTO_TOKENS:
            return []
        # Corta até a metade, para não pedir um resumo novo a cada mensagem.
        corte = len(restantes) - _quantas_cabem(restantes, ORCAMENTO_TOKENS // 2)
        return restantes[:corte]

    def depois_de(self, antigas: list[dict]) -> list[dict]:
        """O que continua indo por inteiro quando `antigas` entra no resumo."""
        return self._nao_resumidas()[len(antigas) :]

    def guardar_resumo(self, texto: str, cobertas: list[dict]) -> None:
        self.resumo = cortar_resumo(texto)
        self._resumidas += cobertas
        self._redesenhar(len(self.mensagens) - 1)

    def _inicio(self) -> list[dict]:
        return [mensagem_de_resumo(self.resumo)] if self.resumo else []

    def _nao_resumidas(self) -> list[dict]:
        """Cópias só com os campos da API."""
        validas = [
            {"role": m["role"], "content": m["content"]} for m in self.mensagens if m["enviar"]
        ]
        return validas[len(self._resumidas) :]

    def _conferir_resumo(self) -> None:
        """Mensagem resumida que foi editada ou apagada não pode continuar no resumo."""
        validas = [
            {"role": m["role"], "content": m["content"]} for m in self.mensagens if m["enviar"]
        ]
        if validas[: len(self._resumidas)] != self._resumidas:
            self.resumo, self._resumidas = "", []

    def mostrar_parcial(self, texto: str, perfil: str = "") -> None:
        """Resposta que ainda está chegando; só entra na lista de mensagens ao terminar."""
        if self._parcial is None:
            self._parcial = QListWidgetItem()
            self.lista.addItem(self._parcial)
            self.alternar.setChecked(True)
        self._parcial.setText(f"{_autor('assistant', perfil)}: {texto}")
        self.lista.scrollToBottom()

    def editar(self, indice: int, texto: str) -> None:
        if self._bloqueado or not texto.strip():
            return
        self.mensagens[indice]["content"] = texto.strip()
        self._conferir_resumo()
        self._redesenhar(indice)

    def apagar(self, indice: int) -> None:
        if self._bloqueado:
            return
        del self.mensagens[indice]
        self._conferir_resumo()
        self._redesenhar(min(indice, len(self.mensagens) - 1))

    def editar_resumo(self, texto: str) -> None:
        """Texto vazio apaga o resumo: as mensagens que ele cobria continuam fora do modelo."""
        if self._bloqueado:
            return
        self.resumo = cortar_resumo(texto)
        self._redesenhar(-1 if self.resumo else 0)

    def limpar(self) -> None:
        if self._bloqueado:
            return
        self.mensagens.clear()
        self.resumo, self._resumidas = "", []
        self._redesenhar(-1)

    def bloquear(self, bloqueado: bool) -> None:
        """Impede alterações enquanto há uma resposta a caminho."""
        self._bloqueado = bloqueado
        self._atualizar_botoes()

    def _redesenhar(self, selecionada: int) -> None:
        self.lista.clear()
        self._parcial = None
        if self.resumo:
            self.lista.addItem(f"Resumo do começo: {self.resumo}")
        self.lista.addItems(
            [f"{_autor(m['role'], m['perfil'])}: {m['content']}" for m in self.mensagens]
        )
        # -1 com resumo seleciona o próprio resumo.
        self.lista.setCurrentRow(selecionada + bool(self.resumo))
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

    def _selecionada(self) -> int | None:
        """Índice em `mensagens`; -1 é o resumo, e None é nada selecionado."""
        linha = self.lista.currentRow()
        return linha - bool(self.resumo) if linha >= 0 else None

    def _apagar_selecionada(self) -> None:
        indice = self._selecionada()
        if indice == -1:
            self.editar_resumo("")
        elif indice is not None:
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
        indice = self._selecionada()
        if indice is None or self._bloqueado:
            return
        atual = self.resumo if indice == -1 else self.mensagens[indice]["content"]
        dialogo = self._criar_dialogo_de_edicao(atual)
        if not dialogo.exec():
            return
        if indice == -1:
            self.editar_resumo(dialogo.textValue())
        else:
            self.editar(indice, dialogo.textValue())

    def _pedir_limpeza(self) -> None:
        dialogo, apagar = self._criar_dialogo_de_limpeza()
        dialogo.exec()
        if dialogo.clickedButton() is apagar:
            self.limpar()
