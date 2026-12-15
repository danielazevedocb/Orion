"""Painel do mapa (RF-07): onde fica a cidade escolhida, desenhado por código.

Uma grade de meridianos e paralelos em ciano, sem costas nem ruas e sem baixar nada: só mostra a
posição da cidade no mundo. A cidade vem de AJUSTES, a mesma do clima.
"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from app import config as configuracao
from app import tema
from app.paineis import PainelVidro

ALTURA_MINIMA = 50
PASSO_GRAUS = 30  # entre uma linha da grade e a seguinte
PROPORCAO = 3.0  # largura por altura; achatado de propósito, para a coluna lateral não encher


def projetar(latitude: float, longitude: float, largura: float, altura: float) -> QPointF:
    """Projeção equiretangular, achatada na altura: (0°, 0°) no centro, norte em cima."""
    x = (longitude + 180) / 360 * largura
    y = (90 - latitude) / 180 * altura
    return QPointF(x, y)


def coordenadas(latitude: float, longitude: float) -> str:
    """'25,43° S · 49,27° O', com vírgula decimal e o hemisfério em letra."""
    ns = "N" if latitude >= 0 else "S"
    lo = "L" if longitude >= 0 else "O"
    return f"{abs(latitude):.2f}° {ns} · {abs(longitude):.2f}° {lo}".replace(".", ",")


class Grade(QWidget):
    """O desenho: fundo escuro, grade ciano e a marca da cidade."""

    def __init__(self) -> None:
        super().__init__()
        self.local: tuple[float, float] | None = None
        self.setMinimumHeight(ALTURA_MINIMA)
        self.setAccessibleName("Mapa")

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, largura: int) -> int:  # noqa: N802
        return max(ALTURA_MINIMA, round(largura / PROPORCAO))

    def definir(self, local: tuple[float, float] | None) -> None:
        self.local = local
        self.update()

    def paintEvent(self, evento) -> None:  # noqa: N802
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        largura, altura = self.width() - 1, self.height() - 1
        pintor.fillRect(self.rect(), QColor(tema.BG_BASE))
        fraco = QColor(tema.ACCENT_FRACO)
        fraco.setAlphaF(0.45)
        for grau in range(-180, 181, PASSO_GRAUS):
            principal = grau == 0
            pintor.setPen(QPen(QColor(tema.ACCENT_FRACO) if principal else fraco, 1))
            x = projetar(0, grau, largura, altura).x()
            pintor.drawLine(QPointF(x, 0), QPointF(x, altura))
        for grau in range(-90, 91, PASSO_GRAUS):
            principal = grau == 0
            pintor.setPen(QPen(QColor(tema.ACCENT_FRACO) if principal else fraco, 1))
            y = projetar(grau, 0, largura, altura).y()
            pintor.drawLine(QPointF(0, y), QPointF(largura, y))
        pintor.setPen(QPen(fraco, 1))
        pintor.drawRect(QRectF(0, 0, largura, altura))
        if self.local is not None:
            self._marcar(pintor, projetar(*self.local, largura, altura), largura, altura)
        pintor.end()

    @staticmethod
    def _marcar(pintor: QPainter, ponto: QPointF, largura: float, altura: float) -> None:
        mira = QColor(tema.ACCENT)
        mira.setAlphaF(0.55)
        pintor.setPen(QPen(mira, 1, Qt.PenStyle.DashLine))
        pintor.drawLine(QPointF(ponto.x(), 0), QPointF(ponto.x(), altura))
        pintor.drawLine(QPointF(0, ponto.y()), QPointF(largura, ponto.y()))
        halo = QColor(tema.ACCENT)
        halo.setAlphaF(0.25)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(halo)
        pintor.drawEllipse(ponto, 8, 8)
        pintor.setPen(QPen(QColor(tema.ACCENT_FORTE), 1.5))
        pintor.setBrush(QColor(tema.ACCENT))
        pintor.drawEllipse(ponto, 3.5, 3.5)


class PainelMapa(PainelVidro):
    conectar = Signal()

    def __init__(self) -> None:
        super().__init__("Mapa")
        self.grade = Grade()
        self.corpo.addWidget(self.grade)
        self.local = self.adicionar_texto("")
        self.botao = QPushButton("ESCOLHER CIDADE")
        self.botao.setToolTip("Escolha a cidade em AJUSTES, aba Aparência")
        self.botao.clicked.connect(self.conectar)
        self.corpo.addWidget(self.botao)
        self.atualizar()

    def atualizar(self) -> None:
        """Lê a cidade de AJUSTES; é só ler o arquivo, sem rede nem thread."""
        ajustes = configuracao.carregar()
        if not ajustes.cidade or ajustes.cidade_latitude is None:
            self.grade.definir(None)
            self.grade.setVisible(False)
            self.local.setText("Mapa não conectado.")
            self.botao.show()
            self.setAccessibleDescription("Mapa não conectado")
            return
        posicao = (ajustes.cidade_latitude, ajustes.cidade_longitude)
        self.grade.definir(posicao)
        self.grade.setVisible(True)
        self.botao.hide()
        texto = f"{ajustes.cidade}\n{coordenadas(*posicao)}"
        self.local.setText(texto)
        self.setAccessibleDescription(texto.replace("\n", ". "))
