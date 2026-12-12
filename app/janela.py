"""Janela principal: cabeçalho, três colunas e barra de chat."""

import logging
import os
import re

import openai
from PySide6.QtCore import QEvent, QPropertyAnimation, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import tema
from app.abrir_app import APLICATIVOS, abrir_app, resolver_nome
from app.cabeca import Cabeca
from app.historico import Historico
from app.llm import SemChave, conversar, criar_cliente
from app.paineis import PainelHora, PainelVidro, brilho, painel_sem_dados, painel_vazio

log = logging.getLogger(__name__)

PADRAO_COMANDO = re.compile(r"^\s*(?:abrir|abre|abra)\s+(.+)$", re.IGNORECASE)
LARGURA_LATERAL = 210
ESTADOS = {
    "ocioso": ("● SISTEMA ONLINE", tema.OK, "Ocioso"),
    "pensando": ("● PENSANDO", tema.ACCENT, "Pensando"),
    "erro": ("● ERRO", tema.DANGER, "Último pedido falhou"),
}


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
                "Falta a chave da API. Preencha NVIDIA_API_KEY no arquivo .env e abra o "
                "Orion de novo, ou use o modo COMANDO, que funciona sem ela."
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
        tema.carregar_fontes()
        self.setWindowTitle("Orion")
        self.resize(1280, 720)
        self.setMinimumSize(1000, 640)
        self.setStyleSheet(tema.folha_de_estilo())
        self._pedido: Pedido | None = None

        self.cabeca = Cabeca()
        self.historico = Historico(animar=not self.cabeca.reduzir_movimento)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(self._criar_cabecalho())
        layout.addLayout(self._criar_colunas(), stretch=1)
        layout.addLayout(self._criar_barra_de_chat())

        self._definir_estado("ocioso")
        self.entrada.setFocus()

    def _criar_cabecalho(self) -> QFrame:
        cabecalho = QFrame()
        cabecalho.setObjectName("cabecalho")
        cabecalho.setFixedHeight(44)

        logo = QLabel("O.R.I.O.N.")
        logo.setObjectName("logo")
        logo.setGraphicsEffect(brilho(alfa=110, raio=16))

        self.indicador = QLabel()
        self.indicador.setObjectName("status")
        opacidade = QGraphicsOpacityEffect(self.indicador)
        opacidade.setOpacity(1.0)
        self.indicador.setGraphicsEffect(opacidade)
        self.pulso = QPropertyAnimation(opacidade, b"opacity", self)
        self.pulso.setDuration(2400)
        self.pulso.setKeyValueAt(0, 1.0)
        self.pulso.setKeyValueAt(0.5, 0.45)
        self.pulso.setKeyValueAt(1, 1.0)
        self.pulso.setLoopCount(-1)
        if not self.cabeca.reduzir_movimento:
            self.pulso.start()

        self.modo_comando = QPushButton("COMANDO")
        self.modo_comando.setToolTip("Só comandos diretos, sem IA. Exemplo: abrir calculadora")
        self.modo_agente = QPushButton("AGENTE")
        self.modo_agente.setToolTip("A IA entende o pedido e usa as ferramentas")
        self.modos = QButtonGroup(self)
        for botao in (self.modo_comando, self.modo_agente):
            botao.setCheckable(True)
            botao.setAccessibleName(f"Modo {botao.text().lower()}")
            self.modos.addButton(botao)
        inicial = self.modo_agente if os.environ.get("NVIDIA_API_KEY") else self.modo_comando
        inicial.setChecked(True)

        microfone = QPushButton("MICROFONE")
        microfone.setEnabled(False)
        microfone.setToolTip("A voz chega na v2")
        ajustes = QPushButton("AJUSTES")
        ajustes.setEnabled(False)
        ajustes.setToolTip("A tela de configurações ainda não foi implementada")

        linha = QHBoxLayout(cabecalho)
        linha.setContentsMargins(0, 0, 0, 6)
        linha.addWidget(logo)
        linha.addSpacing(12)
        linha.addWidget(self.indicador)
        linha.addStretch()
        linha.addWidget(self.modo_comando)
        linha.addWidget(self.modo_agente)
        linha.addStretch()
        linha.addWidget(microfone)
        linha.addWidget(ajustes)
        return cabecalho

    def _criar_colunas(self) -> QHBoxLayout:
        agentes = PainelVidro("Agentes")
        agentes.adicionar_texto("abrir_app")
        self.estado_agente = agentes.adicionar_texto("")

        esquerda = QVBoxLayout()
        esquerda.setSpacing(10)
        esquerda.addWidget(PainelHora())
        esquerda.addWidget(painel_sem_dados("Sistema", "CPU —  RAM —"))
        esquerda.addWidget(painel_sem_dados("GPU NVIDIA", "—"))
        esquerda.addWidget(agentes)
        esquerda.addStretch()

        centro = QVBoxLayout()
        centro.setSpacing(10)
        centro.addWidget(self.cabeca, stretch=1)
        centro.addWidget(self.historico)

        direita = QVBoxLayout()
        direita.setSpacing(10)
        direita.addWidget(
            painel_vazio("Linha do tempo", "Os passos do pedido vão aparecer aqui."), stretch=1
        )
        direita.addWidget(painel_vazio("Notificações", "Nenhuma notificação."), stretch=1)

        colunas = QHBoxLayout()
        colunas.setSpacing(10)
        for coluna, peso in ((esquerda, 1), (centro, 3), (direita, 1)):
            moldura = QWidget()
            moldura.setLayout(coluna)
            coluna.setContentsMargins(0, 0, 0, 0)
            if peso == 1:
                moldura.setMinimumWidth(LARGURA_LATERAL)
            colunas.addWidget(moldura, stretch=peso)
        return colunas

    def _criar_barra_de_chat(self) -> QHBoxLayout:
        seta = QLabel("➤")
        seta.setObjectName("seta")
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
        barra.addWidget(seta)
        barra.addWidget(self.entrada)
        barra.addWidget(self.botao)
        return barra

    def _definir_estado(self, estado: str) -> None:
        texto, cor, descricao = ESTADOS[estado]
        self.cabeca.definir_estado(estado)
        self.indicador.setText(texto)
        self.indicador.setStyleSheet(f"color: {cor};")
        self.estado_agente.setText(descricao)

    def _ocupar(self, ocupado: bool) -> None:
        for widget in (self.botao, self.modo_comando, self.modo_agente):
            widget.setEnabled(not ocupado)
        self.historico.bloquear(ocupado)

    def enviar(self) -> None:
        texto = self.entrada.toPlainText().strip()
        if not texto or self._pedido is not None:
            return
        self.entrada.clear()
        self.historico.adicionar("user", texto)

        if self.modo_comando.isChecked():
            self._executar_comando(texto)
            return

        self._definir_estado("pensando")
        self._pedido = Pedido(self.historico.para_llm(), self)
        self._ocupar(True)
        self._pedido.usou_ferramenta.connect(self._ao_usar_ferramenta)
        # Métodos (e não lambdas) garantem a execução na thread da janela.
        self._pedido.respondeu.connect(self._ao_responder)
        self._pedido.falhou.connect(self._ao_falhar)
        self._pedido.finished.connect(self._liberar)
        self._pedido.start()

    def _executar_comando(self, texto: str) -> None:
        app = comando_direto(texto)
        if app is None:
            disponiveis = ", ".join(APLICATIVOS)
            self._concluir(
                f"No modo COMANDO eu entendo 'abrir <programa>': {disponiveis}.", "ocioso", True
            )
            return
        ok, mensagem = abrir_app(app)
        self.cabeca.mostrar_ferramenta("abrir_app")
        self._concluir(mensagem, "ocioso" if ok else "erro", not ok)

    @Slot(str)
    def _ao_usar_ferramenta(self, nome: str) -> None:
        self.cabeca.mostrar_ferramenta(nome)
        self.estado_agente.setText(f"Executando {nome}")

    @Slot(str)
    def _ao_responder(self, resposta: str) -> None:
        self._concluir(resposta, "ocioso")

    @Slot(str)
    def _ao_falhar(self, mensagem: str) -> None:
        self._concluir(mensagem, "erro", True)

    def _concluir(self, resposta: str, estado: str, erro: bool = False) -> None:
        self.historico.adicionar("assistant", resposta, erro)
        self._definir_estado(estado)

    def _liberar(self) -> None:
        self._pedido.deleteLater()
        self._pedido = None
        self._ocupar(False)

    def paintEvent(self, evento) -> None:  # noqa: N802
        pintor = QPainter(self)
        fundo = QRadialGradient(self.rect().center(), max(self.width(), self.height()) * 0.7)
        fundo.setColorAt(0, QColor(tema.BG_GRADIENTE_A))
        fundo.setColorAt(1, QColor(tema.BG_GRADIENTE_B))
        pintor.fillRect(self.rect(), fundo)
        pintor.end()

    def changeEvent(self, evento: QEvent) -> None:  # noqa: N802
        if evento.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            temporizador = self.cabeca.temporizador
            if self.isMinimized():
                temporizador.stop()
                self.pulso.pause()
            else:
                self.pulso.resume()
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
