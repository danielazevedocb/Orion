"""Janela do protótipo: cabeça, histórico e barra de chat."""

import logging
import re

import openai
from PySide6.QtCore import QEvent, Qt, QThread, Signal, Slot
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from prototipo import tema
from prototipo.abrir_app import abrir_app, resolver_nome
from prototipo.cabeca import Cabeca
from prototipo.llm import SemChave, conversar, criar_cliente

log = logging.getLogger(__name__)

LIMITE_HISTORICO = 20
PADRAO_COMANDO = re.compile(r"^\s*(?:abrir|abre|abra)\s+(.+)$", re.IGNORECASE)


def comando_direto(texto: str) -> str | None:
    """Reconhece 'abrir X' para um X permitido; funciona sem LLM."""
    achado = PADRAO_COMANDO.match(texto)
    return resolver_nome(achado.group(1)) if achado else None


class Pedido(QThread):
    respondeu = Signal(str)
    falhou = Signal(str)
    usou_ferramenta = Signal(str)

    def __init__(self, historico: list[dict], parent: QWidget) -> None:
        super().__init__(parent)
        self._historico = historico

    def run(self) -> None:
        try:
            resposta = conversar(
                criar_cliente(),
                self._historico,
                ao_usar_ferramenta=lambda nome, _: self.usou_ferramenta.emit(nome),
                cancelado=self.isInterruptionRequested,
            )
        except SemChave:
            self.falhou.emit(
                "Falta a chave da API. Defina a variável NVIDIA_API_KEY no terminal e "
                "abra o Orion de novo. Comandos como 'abrir calculadora' funcionam sem ela."
            )
        except openai.AuthenticationError:
            self.falhou.emit("A chave da API foi recusada. Confira a NVIDIA_API_KEY.")
        except openai.RateLimitError:
            self.falhou.emit("Limite de requisições atingido. Espere um pouco e tente de novo.")
        except openai.APIConnectionError:
            self.falhou.emit("Não consegui falar com o provedor. Confira a internet.")
        except openai.APIStatusError as erro:
            log.warning("provedor respondeu %s", erro.status_code)
            self.falhou.emit(f"O provedor respondeu com erro {erro.status_code}.")
        except Exception:
            log.exception("falha inesperada no pedido")
            self.falhou.emit("Algo deu errado. Veja os detalhes no terminal.")
        else:
            self.respondeu.emit(resposta)


class Entrada(QTextEdit):
    enviar = Signal()

    def keyPressEvent(self, evento: QKeyEvent) -> None:  # noqa: N802
        enter = evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if enter and not evento.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.enviar.emit()
            return
        super().keyPressEvent(evento)


class Janela(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Orion (protótipo)")
        self.resize(1280, 720)
        self.setMinimumSize(800, 600)
        self.setStyleSheet(tema.QSS)
        self._historico: list[dict] = []
        self._pedido: Pedido | None = None

        logo = QLabel("O.R.I.O.N.")
        logo.setObjectName("logo")
        self.status = QLabel()
        self.status.setObjectName("status")
        cabecalho = QHBoxLayout()
        cabecalho.addWidget(logo)
        cabecalho.addStretch()
        cabecalho.addWidget(self.status)

        self.cabeca = Cabeca()
        self.conversa = QPlainTextEdit(readOnly=True)
        self.conversa.setFixedHeight(160)
        self.conversa.setAccessibleName("Histórico da conversa")
        self.conversa.setPlaceholderText("A conversa aparece aqui. Tente: abrir calculadora")

        self.entrada = Entrada()
        self.entrada.setAcceptRichText(False)
        self.entrada.setTabChangesFocus(True)
        self.entrada.setFixedHeight(48)
        self.entrada.setAccessibleName("Mensagem para o Orion")
        self.entrada.setPlaceholderText("Escreva sua mensagem para o ORION…")
        self.entrada.enviar.connect(self.enviar)
        self.botao = QPushButton("ENVIAR")
        self.botao.setFixedHeight(48)
        self.botao.clicked.connect(self.enviar)
        barra = QHBoxLayout()
        barra.addWidget(self.entrada)
        barra.addWidget(self.botao)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addLayout(cabecalho)
        layout.addWidget(self.cabeca, stretch=1)
        layout.addWidget(self.conversa)
        layout.addLayout(barra)

        self._definir_estado("ocioso")
        self.entrada.setFocus()

    def _definir_estado(self, estado: str) -> None:
        self.cabeca.definir_estado(estado)
        textos = {"ocioso": "● PRONTO", "pensando": "● PENSANDO", "erro": "● ERRO"}
        self.status.setText(textos[estado])

    def _registrar(self, autor: str, texto: str) -> None:
        self.conversa.appendPlainText(f"{autor}: {texto}")

    def _guardar(self, papel: str, texto: str) -> None:
        self._historico.append({"role": papel, "content": texto})
        del self._historico[:-LIMITE_HISTORICO]

    def enviar(self) -> None:
        texto = self.entrada.toPlainText().strip()
        if not texto or self._pedido is not None:
            return
        self.entrada.clear()
        self._registrar("Você", texto)
        self._guardar("user", texto)

        if app := comando_direto(texto):
            ok, mensagem = abrir_app(app)
            self.cabeca.mostrar_ferramenta("abrir_app")
            self._concluir(mensagem, "ocioso" if ok else "erro")
            return

        self._definir_estado("pensando")
        self.botao.setEnabled(False)
        self._pedido = Pedido(list(self._historico), self)
        self._pedido.usou_ferramenta.connect(self.cabeca.mostrar_ferramenta)
        # Métodos (e não lambdas) garantem a execução na thread da janela.
        self._pedido.respondeu.connect(self._ao_responder)
        self._pedido.falhou.connect(self._ao_falhar)
        self._pedido.finished.connect(self._liberar)
        self._pedido.start()

    @Slot(str)
    def _ao_responder(self, resposta: str) -> None:
        self._concluir(resposta, "ocioso")

    @Slot(str)
    def _ao_falhar(self, mensagem: str) -> None:
        self._concluir(mensagem, "erro")

    def _concluir(self, resposta: str, estado: str) -> None:
        self._registrar("Orion", resposta)
        self._guardar("assistant", resposta)
        self._definir_estado(estado)

    def _liberar(self) -> None:
        self._pedido.deleteLater()
        self._pedido = None
        self.botao.setEnabled(True)

    def changeEvent(self, evento: QEvent) -> None:  # noqa: N802
        if evento.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            temporizador = self.cabeca.temporizador
            if self.isMinimized():
                temporizador.stop()
            else:
                temporizador.start(
                    Cabeca.INTERVALO_MS
                    if self.isActiveWindow()
                    else Cabeca.INTERVALO_SEGUNDO_PLANO_MS
                )
        super().changeEvent(evento)

    def closeEvent(self, evento) -> None:  # noqa: N802
        if self._pedido is not None:
            self.hide()
            self._pedido.requestInterruption()
            self._pedido.wait()  # limitado pelo timeout do cliente HTTP
        super().closeEvent(evento)
