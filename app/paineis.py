"""Painéis de vidro das colunas laterais."""

from PySide6.QtCore import QDateTime, QLocale, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QLabel, QVBoxLayout

from app import tema


def brilho(alfa: int = 38, raio: int = 18) -> QGraphicsDropShadowEffect:
    """Sombra ciano suave. Não use em widgets animados: o efeito redesenha tudo."""
    efeito = QGraphicsDropShadowEffect()
    cor = QColor(tema.ACCENT)
    cor.setAlpha(alfa)
    efeito.setColor(cor)
    efeito.setBlurRadius(raio)
    efeito.setOffset(0, 0)
    return efeito


class PainelVidro(QFrame):
    def __init__(self, titulo: str) -> None:
        super().__init__()
        self.setObjectName("painel")
        self.setGraphicsEffect(brilho())
        self.corpo = QVBoxLayout(self)
        self.corpo.setContentsMargins(12, 10, 12, 12)
        self.corpo.setSpacing(4)
        rotulo = QLabel(titulo.upper())
        rotulo.setObjectName("tituloPainel")
        linha = QFrame()
        linha.setObjectName("linha")
        linha.setFixedHeight(1)
        self.corpo.addWidget(rotulo)
        self.corpo.addWidget(linha)

    def adicionar_texto(self, texto: str, estilo: str = "apoio") -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setObjectName(estilo)
        rotulo.setWordWrap(True)
        self.corpo.addWidget(rotulo)
        return rotulo


class PainelHora(PainelVidro):
    def __init__(self) -> None:
        super().__init__("Hora local")
        self.hora = self.adicionar_texto("", "valorGrande")
        self.data = self.adicionar_texto("")
        self._local = QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil)
        temporizador = QTimer(self)
        temporizador.timeout.connect(self.atualizar)
        temporizador.start(1000)
        self.atualizar()

    def atualizar(self) -> None:
        agora = QDateTime.currentDateTime()
        self.hora.setText(agora.toString("HH:mm:ss"))
        self.data.setText(self._local.toString(agora.date(), "dddd, d 'de' MMMM"))


def painel_sem_dados(titulo: str, rotulos: str) -> PainelVidro:
    painel = PainelVidro(titulo)
    painel.adicionar_texto(rotulos, "valorGrande")
    painel.adicionar_texto("sem dados")
    return painel


def painel_vazio(titulo: str, explicacao: str) -> PainelVidro:
    painel = PainelVidro(titulo)
    painel.adicionar_texto(explicacao)
    painel.corpo.addStretch()
    return painel
