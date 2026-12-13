"""Painéis de vidro das colunas laterais."""

from PySide6.QtCore import (
    QAbstractAnimation,
    QDateTime,
    QEasingCurve,
    QLocale,
    QObject,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import tema
from app.metricas import Metricas

_LOCAL = QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil)
_GIB = 1024**3
SEM_VALOR = "—"


def _sombrear(efeito: QGraphicsDropShadowEffect, alfa: int, raio: int) -> None:
    cor = QColor(tema.ACCENT)
    cor.setAlpha(alfa)
    efeito.setColor(cor)
    efeito.setBlurRadius(raio)
    efeito.setOffset(0, 0)


def brilho(alfa: int = 38, raio: int = 18) -> QGraphicsDropShadowEffect:
    """Sombra ciano suave. Não use em widgets animados: o efeito redesenha tudo."""
    efeito = QGraphicsDropShadowEffect()
    _sombrear(efeito, alfa, raio)
    return efeito


class Surgimento(QGraphicsDropShadowEffect):
    """A sombra de `brilho` que também faz o painel aparecer, subindo alguns pixels."""

    DESLOCAMENTO = 8  # px; cabe na margem do desfoque

    def __init__(self) -> None:
        super().__init__()
        _sombrear(self, 38, 18)
        self.progresso = 0.0

    def definir(self, progresso: float) -> None:
        self.progresso = max(0.0, min(1.0, progresso))
        self.update()

    def draw(self, pintor: QPainter) -> None:
        pintor.save()
        pintor.setOpacity(self.progresso)
        pintor.translate(0, (1 - self.progresso) * self.DESLOCAMENTO)
        super().draw(pintor)
        pintor.restore()


ENTRADA_MS = 250
ESCALONAMENTO_MS = 60


def animar_entrada(paineis: list[QWidget], pai: QObject) -> QVariantAnimation:
    """Um relógio só para todos: cada painel começa um pouco depois do anterior."""
    efeitos = []
    for painel in paineis:
        efeito = Surgimento()
        painel.setGraphicsEffect(efeito)  # substitui a sombra, que era igual
        efeitos.append(efeito)
    total = ENTRADA_MS + ESCALONAMENTO_MS * max(0, len(efeitos) - 1)
    animacao = QVariantAnimation(pai)
    animacao.setStartValue(0.0)
    animacao.setEndValue(float(total))
    animacao.setDuration(total)

    def avancar(instante: float) -> None:
        for ordem, efeito in enumerate(efeitos):
            parte = (instante - ordem * ESCALONAMENTO_MS) / ENTRADA_MS
            suave = 1 - (1 - max(0.0, min(1.0, parte))) ** 3
            efeito.definir(suave)

    animacao.valueChanged.connect(avancar)
    animacao.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return animacao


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
        temporizador = QTimer(self)
        temporizador.timeout.connect(self.atualizar)
        temporizador.start(1000)
        self.atualizar()

    def atualizar(self) -> None:
        agora = QDateTime.currentDateTime()
        self.hora.setText(agora.toString("HH:mm:ss"))
        self.data.setText(_LOCAL.toString(agora.date(), "dddd, d 'de' MMMM"))


def _numero(valor: float, casas: int = 1) -> str:
    return _LOCAL.toString(float(valor), "f", casas)


def cor_da_barra(percentual: float) -> str:
    if percentual > 95:
        return tema.DANGER
    return tema.WARN if percentual > 80 else tema.ACCENT


class Barra(QWidget):
    """Barra fina de 4 px; o número ao lado informa o mesmo, sem depender da cor."""

    def __init__(self, animar: bool) -> None:
        super().__init__()
        self.setFixedHeight(4)
        self.percentual = 0.0
        self._exibido = 0.0
        self._animacao = QVariantAnimation(self)
        self.animar(animar)
        self._animacao.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animacao.valueChanged.connect(self._desenhar_em)

    def animar(self, ligado: bool) -> None:
        self._animacao.setDuration(200 if ligado else 0)

    def definir(self, percentual: float) -> None:
        self.percentual = max(0.0, min(100.0, percentual))
        self._animacao.stop()
        if not self._animacao.duration():
            self._desenhar_em(self.percentual)
            return
        self._animacao.setStartValue(self._exibido)
        self._animacao.setEndValue(self.percentual)
        self._animacao.start()

    def _desenhar_em(self, valor: float) -> None:
        self._exibido = float(valor)
        self.update()

    def paintEvent(self, evento) -> None:  # noqa: N802
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setPen(Qt.PenStyle.NoPen)
        trilho = QColor(tema.ACCENT_FRACO)
        trilho.setAlphaF(0.3)
        pintor.setBrush(trilho)
        pintor.drawRoundedRect(QRectF(self.rect()), 2, 2)
        pintor.setBrush(QColor(cor_da_barra(self.percentual)))
        largura = self.width() * self._exibido / 100
        pintor.drawRoundedRect(QRectF(0, 0, largura, self.height()), 2, 2)
        pintor.end()


class Medida(QWidget):
    """Rótulo, valor grande e barra."""

    def __init__(self, rotulo: str, animar: bool) -> None:
        super().__init__()
        nome = QLabel(rotulo)
        nome.setObjectName("apoio")
        self.valor = QLabel(SEM_VALOR)
        self.valor.setObjectName("valorGrande")
        # Na mesma linha do traço, para o painel não crescer.
        self.legenda = QLabel("sem dados")
        self.legenda.setObjectName("apoio")
        linha = QHBoxLayout()
        linha.addWidget(nome, alignment=Qt.AlignmentFlag.AlignBottom)
        linha.addStretch()
        linha.addWidget(self.legenda, alignment=Qt.AlignmentFlag.AlignBottom)
        linha.addWidget(self.valor)
        self.barra = Barra(animar)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(linha)
        layout.addWidget(self.barra)
        self.setAccessibleName(rotulo)

    def definir(self, percentual: float | None) -> None:
        texto = SEM_VALOR if percentual is None else f"{_numero(percentual)}%"
        self.valor.setText(texto)
        self.legenda.setVisible(percentual is None)
        self.barra.definir(percentual or 0.0)
        self.setAccessibleDescription("sem dados" if percentual is None else texto)


class PainelSistema(PainelVidro):
    def __init__(self, animar: bool = True) -> None:
        super().__init__("Sistema")
        self.cpu = Medida("CPU", animar)
        self.ram = Medida("RAM", animar)
        self.corpo.addWidget(self.cpu)
        self.corpo.addWidget(self.ram)
        self.detalhe = self.adicionar_texto(SEM_VALOR)

    def animar(self, ligado: bool) -> None:
        for medida in (self.cpu, self.ram):
            medida.barra.animar(ligado)

    def sem_dados(self) -> None:
        self.cpu.definir(None)
        self.ram.definir(None)
        self.detalhe.setText(SEM_VALOR)

    def atualizar(self, metricas: Metricas) -> None:
        self.cpu.definir(metricas.cpu)
        self.ram.definir(metricas.ram_percentual)
        self.detalhe.setText(
            f"{_numero(metricas.ram_usada / _GIB)} GB de {_numero(metricas.ram_total / _GIB)} GB"
        )


class PainelGpu(PainelVidro):
    ocultar = Signal()

    def __init__(self, animar: bool = True) -> None:
        super().__init__("GPU NVIDIA")
        self.ausente = self.adicionar_texto("GPU NVIDIA não detectada")
        self.ausente.hide()
        self.botao_ocultar = QPushButton("OCULTAR PAINEL")
        self.botao_ocultar.setToolTip("Para voltar: AJUSTES, aba Aparência")
        self.botao_ocultar.clicked.connect(self.ocultar)
        self.botao_ocultar.hide()
        self.corpo.addWidget(self.botao_ocultar)
        self.uso = Medida("USO", animar)
        self.vram = Medida("VRAM", animar)
        self.corpo.addWidget(self.uso)
        self.corpo.addWidget(self.vram)
        self.detalhe = self.adicionar_texto(SEM_VALOR)

    def animar(self, ligado: bool) -> None:
        for medida in (self.uso, self.vram):
            medida.barra.animar(ligado)

    def atualizar(self, metricas: Metricas) -> None:
        gpu = metricas.gpu
        self.ausente.setVisible(gpu is None)
        self.botao_ocultar.setVisible(gpu is None)
        for widget in (self.uso, self.vram, self.detalhe):
            widget.setVisible(gpu is not None)
        if gpu is None:
            return
        self.uso.definir(gpu.uso)
        tem_vram = gpu.vram_usada is not None and bool(gpu.vram_total)
        self.vram.definir(100 * gpu.vram_usada / gpu.vram_total if tem_vram else None)
        memoria = (
            f"{_numero(gpu.vram_usada / _GIB)} de {_numero(gpu.vram_total / _GIB)} GB"
            if tem_vram
            else SEM_VALOR
        )
        calor = SEM_VALOR if gpu.temperatura is None else f"{gpu.temperatura} °C"
        self.detalhe.setText(f"{memoria} · {calor}")
