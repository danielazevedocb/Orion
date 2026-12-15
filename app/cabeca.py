"""Cabeça holográfica em wireframe, desenhada com QPainter."""

import ctypes
import math
import os
import random
import time
from collections import deque

from PySide6.QtCore import QElapsedTimer, QLineF, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from app import tema

ANEIS = 24
GOMOS = 32
FAIXAS_PROFUNDIDADE = 4
PASSO_DO_FUNDO = 3  # px entre as linhas de fundo do palco
DURACAO_DO_PULSO = 0.8  # segundos
DURACAO_DO_CORTE = 0.35  # a fala cortada: o anel que se fecha
SUAVIZAR_NIVEL = 0.35  # o quanto o brilho da voz anda em direção ao som a cada quadro
INTERVALO_DO_PISCAR = 4.5  # segundos
DURACAO_DO_PISCAR = 0.18
ALTURA_DOS_OLHOS = 0.1  # y do centro, nas coordenadas da malha
TRACOS_DOS_OLHOS = (0, 1, 3, 4)  # contorno e íris de cada olho em _criar_tracos
PARTICULAS = 48  # poeira no fundo do palco


def _ponto_cabeca(anel: int, gomo: int) -> tuple[float, float, float]:
    teta = math.pi * (0.02 + 0.88 * anel / (ANEIS - 1))
    fi = 2 * math.pi * gomo / GOMOS
    x = math.sin(teta) * math.cos(fi) * 0.78
    y = math.cos(teta) * 1.05
    z = math.sin(teta) * math.sin(fi) * 0.9
    return _deformar(x, y, z)


def _deformar(x: float, y: float, z: float) -> tuple[float, float, float]:
    if y < 0:  # afina o maxilar, mais na parte de trás que no queixo
        queda = min(1.0, -y)
        x *= 1 - 0.42 * queda**2
        z *= 1 - (0.12 if z > 0 else 0.45) * queda**2
    if z > 0:
        nariz = math.exp(-((x / 0.09) ** 2 + ((y + 0.1) / 0.17) ** 2))
        orbitas = math.exp(-(((abs(x) - 0.27) / 0.13) ** 2 + ((y - 0.1) / 0.09) ** 2))
        boca = math.exp(-((x / 0.2) ** 2 + ((y + 0.42) / 0.05) ** 2))
        z += 0.2 * nariz - 0.11 * orbitas - 0.05 * boca
    return x, y, z


def _criar_malha() -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    pontos = [_ponto_cabeca(a, g) for a in range(ANEIS) for g in range(GOMOS)]
    arestas = []
    for anel in range(ANEIS):
        for gomo in range(GOMOS):
            atual = anel * GOMOS + gomo
            arestas.append((atual, anel * GOMOS + (gomo + 1) % GOMOS))
            if anel + 1 < ANEIS:
                arestas.append((atual, atual + GOMOS))

    base = len(pontos)
    for nivel in range(4):
        y = -0.92 - 0.14 * nivel
        for gomo in range(GOMOS):
            fi = 2 * math.pi * gomo / GOMOS
            pontos.append((math.cos(fi) * 0.34, y, math.sin(fi) * 0.34 - 0.08))
            atual = base + nivel * GOMOS + gomo
            arestas.append((atual, base + nivel * GOMOS + (gomo + 1) % GOMOS))
            if nivel < 3:
                arestas.append((atual, atual + GOMOS))
    return pontos, arestas


def _na_frente(x: float, y: float) -> tuple[float, float, float]:
    """Ponto da face, um pouco à frente da malha."""
    afinado = x / (1 - 0.42 * min(1.0, max(0.0, -y)) ** 2)
    z = math.sqrt(max(0.0, 1 - (y / 1.05) ** 2 - (afinado / 0.78) ** 2)) * 0.9
    px, py, pz = _deformar(afinado, y, z)
    return px, py, pz + 0.04


def _elipse(cx: float, cy: float, rx: float, ry: float) -> list[tuple[float, float]]:
    return [
        (cx + rx * math.cos(2 * math.pi * i / 16), cy + ry * math.sin(2 * math.pi * i / 16))
        for i in range(17)
    ]


def _criar_tracos() -> list[list[tuple[float, float, float]]]:
    """Linhas do rosto: olhos, íris, sobrancelhas, nariz e boca."""
    contornos = []
    for lado in (-1, 1):
        contornos.append(_elipse(lado * 0.27, 0.1, 0.14, 0.055))
        contornos.append(_elipse(lado * 0.27, 0.1, 0.035, 0.035))
        contornos.append([(lado * x, y) for x, y in ((0.1, 0.21), (0.27, 0.26), (0.45, 0.2))])
    contornos.append(
        [
            (0.05, 0.14),
            (0.04, -0.05),
            (0.1, -0.19),
            (0.0, -0.23),
            (-0.1, -0.19),
            (-0.04, -0.05),
            (-0.05, 0.14),
        ]
    )
    contornos.append(
        [
            (-0.22, -0.42),
            (-0.08, -0.375),
            (0.0, -0.395),
            (0.08, -0.375),
            (0.22, -0.42),
            (0.0, -0.42),
            (-0.22, -0.42),
        ]
    )
    contornos.append([(-0.22, -0.42), (-0.09, -0.48), (0.09, -0.48), (0.22, -0.42)])
    return [[_na_frente(x, y) for x, y in contorno] for contorno in contornos]


def abertura_dos_olhos(t: float) -> float:
    """1 é o olho aberto; no meio do piscar chega a 0."""
    fase = t % INTERVALO_DO_PISCAR
    if fase >= DURACAO_DO_PISCAR:
        return 1.0
    return abs(2 * fase / DURACAO_DO_PISCAR - 1)


def _animacoes_do_sistema_ligadas() -> bool:
    """Respeita a opção do Windows 'Mostrar animações' (movimento reduzido)."""
    ligado = ctypes.c_int(1)
    spi_get_client_area_animation = 0x1042
    ctypes.windll.user32.SystemParametersInfoW(
        spi_get_client_area_animation, 0, ctypes.byref(ligado), 0
    )
    return bool(ligado.value)


class TransicaoDeCor:
    """Vai da cor que está na tela até o novo alvo, sem saltar se o alvo mudar no meio."""

    DURACAO = 0.3  # segundos

    def __init__(self, cor: str) -> None:
        self._origem = self._alvo = self._atual = QColor(cor)
        self._desde = 0.0

    def em(self, alvo: str, t: float, imediata: bool = False) -> QColor:
        alvo = QColor(alvo)
        if alvo != self._alvo:
            self._origem, self._alvo, self._desde = self._atual, alvo, t
        parte = 1.0 if imediata else min(1.0, max(0.0, (t - self._desde) / self.DURACAO))
        origem, fim = self._origem.getRgbF()[:3], alvo.getRgbF()[:3]
        mistura = (a + (b - a) * parte for a, b in zip(origem, fim, strict=True))
        self._atual = QColor.fromRgbF(*mistura)
        return self._atual


def _cor(hexadecimal: str | QColor, alfa: int) -> QColor:
    cor = QColor(hexadecimal)
    cor.setAlpha(max(0, min(255, alfa)))
    return cor


class Cabeca(QWidget):
    INTERVALO_SEGUNDO_PLANO_MS = 100

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(220)
        self.setAccessibleName("Cabeça holográfica do Orion")
        self.pontos, self.arestas = _criar_malha()
        # A altura do meio de cada aresta não muda com a rotação: só se calcula uma vez.
        self._arestas_com_altura = [
            (a, b, (self.pontos[a][1] + self.pontos[b][1]) / 2) for a, b in self.arestas
        ]
        # O desenho cobre o widget inteiro: a janela não precisa redesenhar o que fica atrás.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.tracos = _criar_tracos()
        # Semente fixa: a posição depende só do instante e do tamanho do palco.
        sorteio = random.Random(7)
        self._particulas = [
            (sorteio.random(), sorteio.random(), sorteio.random()) for _ in range(PARTICULAS)
        ]
        self.intervalo_ms = 1000 // 60  # em primeiro plano
        self._transicao = TransicaoDeCor(tema.ACCENT)
        self.reduzir(False)
        self.estado = "ocioso"
        self.gravando = False  # sobreposição: o chat segue usável durante a gravação
        self.voz = ""  # sobreposição: "", "ouvindo" ou "falando"
        self._nivel_alvo = 0.0  # força do som que o Orion está falando, de 0 a 1
        self._nivel = 0.0
        self._corte_desde = -DURACAO_DO_CORTE
        self._ferramenta = ""
        self._ferramenta_ate = 0.0
        self._erro_ate = 0.0
        self._pulso_desde = -DURACAO_DO_PULSO
        self._pulso_cor = tema.OK
        self._fundo: tuple[tuple[int, int, float], QPixmap] | None = None
        self._quadros: deque[float] = deque(maxlen=60)
        self._duracoes: deque[float] = deque(maxlen=60)
        self._relogio = QElapsedTimer()
        self._relogio.start()
        self.temporizador = QTimer(self)
        self.temporizador.setTimerType(Qt.TimerType.PreciseTimer)
        self.temporizador.timeout.connect(self.update)
        self.temporizador.start(self.intervalo_ms)

    def reduzir(self, pela_configuracao: bool) -> None:
        """A opção do Orion soma à do Windows: nenhuma das duas religa a outra."""
        self.reduzir_movimento = pela_configuracao or not _animacoes_do_sistema_ligadas()
        self.update()

    def definir_fps(self, fps: int) -> None:
        self.intervalo_ms = 1000 // fps

    def definir_estado(self, estado: str) -> None:
        self.estado = estado
        if estado == "erro":
            self._erro_ate = self.agora() + 0.8
        self.update()

    def definir_gravando(self, gravando: bool) -> None:
        self.gravando = gravando
        self.update()

    def definir_voz(self, voz: str, nivel: float = 0.0) -> None:
        """ "ouvindo": ondas e olhos fortes; "falando": o brilho acompanha o som (`nivel`)."""
        self.voz = voz
        self._nivel_alvo = max(0.0, min(1.0, nivel)) if voz == "falando" else 0.0

    def cortar_fala(self) -> None:
        """A fala foi interrompida: um anel se fecha depressa e a cabeça volta a ouvir."""
        if not self.reduzir_movimento:
            self._corte_desde = self.agora()

    def mostrar_ferramenta(self, nome: str) -> None:
        self._ferramenta = nome
        self._ferramenta_ate = self.agora() + 1.5

    def pulsar(self, ok: bool) -> None:
        """Anel curto quando uma ação termina; nada com movimento reduzido."""
        if self.reduzir_movimento:
            return
        self._pulso_cor = tema.OK if ok else tema.WARN
        self._pulso_desde = self.agora()

    def agora(self) -> float:
        return self._relogio.elapsed() / 1000

    def paintEvent(self, evento) -> None:  # noqa: N802
        inicio = time.perf_counter()
        pintor = QPainter(self)
        self.desenhar(pintor, self.agora())
        self._quadros.append(inicio)
        self._duracoes.append(time.perf_counter() - inicio)
        if os.environ.get("ORION_FPS"):
            self._desenhar_medidor(pintor)
        pintor.end()

    def desenhar(self, pintor: QPainter, t: float) -> None:
        largura, altura = self.width(), self.height()
        centro = QPointF(largura / 2, altura * 0.48)
        raio = min(largura * 0.32, altura * 0.30)
        movimento = 0.0 if self.reduzir_movimento else 1.0

        self._desenhar_fundo(pintor, centro)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        if movimento:
            self._desenhar_particulas(pintor, t)

        pensando = self.estado == "pensando"
        confirmando = self.estado == "confirmacao"
        cor_base = tema.AZUL if pensando else tema.WARN if confirmando else tema.ACCENT
        if self.estado == "erro" and t < self._erro_ate:
            cor_base = tema.DANGER
        cor_base = self._transicao.em(cor_base, t, imediata=self.reduzir_movimento)
        brilho = 0.85 + 0.15 * math.sin(2 * math.pi * t / 4)
        if self.voz == "ouvindo":
            brilho = 1.0  # olhos no máximo
        elif self.voz == "falando":
            self._nivel += (self._nivel_alvo - self._nivel) * SUAVIZAR_NIVEL
            # Com movimento reduzido o brilho não pisca no ritmo da voz: fica fixo e alto.
            brilho = 0.7 + 0.3 * self._nivel if movimento else 0.95

        self._desenhar_halo(pintor, centro, raio, cor_base)
        projetar = self._camera(t, centro, raio, movimento)
        projetados = [projetar(ponto) for ponto in self.pontos]
        self._desenhar_malha(pintor, projetados, t, cor_base, brilho, movimento)
        abertura = abertura_dos_olhos(t) if movimento else 1.0
        self._desenhar_rosto(pintor, projetar, brilho, abertura)

        if pensando and movimento:
            pintor.setPen(Qt.PenStyle.NoPen)
            pintor.setBrush(_cor(tema.ACCENT_FORTE, 180))
            for i in range(10):
                angulo = t * 1.6 + i * 2 * math.pi / 10
                posicao = centro + QPointF(
                    math.cos(angulo) * raio * 1.25, math.sin(angulo) * raio * 0.45
                )
                pintor.drawEllipse(posicao, 2.0, 2.0)

        executando = t < self._ferramenta_ate and not confirmando
        if executando:
            self._desenhar_execucao(pintor, centro, raio, t * movimento)

        parte = (t - self._pulso_desde) / DURACAO_DO_PULSO
        if 0 <= parte < 1 and movimento:
            self._desenhar_pulso(pintor, centro, raio, parte)

        pintor.setBrush(Qt.BrushStyle.NoBrush)
        self._desenhar_cantoneiras(pintor, cor_base)
        if confirmando:
            self._desenhar_alerta(pintor, centro, raio, t * movimento)
        else:
            pintor.setPen(QPen(_cor(tema.ACCENT, 90), 1.0))
            pintor.drawRoundedRect(QRectF(0.5, 0.5, largura - 1, altura - 1), 10, 10)

        if self.gravando:
            self._desenhar_gravacao(pintor, centro, raio, t * movimento)
        if self.voz == "ouvindo":
            self._desenhar_escuta(pintor, centro, raio, t * movimento)
        elif self.voz == "falando":
            self._desenhar_fala(pintor, centro, raio, self._nivel if movimento else 0.5)
        corte = (t - self._corte_desde) / DURACAO_DO_CORTE
        if 0 <= corte < 1 and movimento:
            self._desenhar_corte(pintor, centro, raio, corte)

        fonte = QFont(tema.FONTE_TITULO)
        fonte.setPixelSize(13)
        fonte.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        pintor.setFont(fonte)
        pintor.setPen(QColor(tema.TEXTO if executando else tema.TEXTO_SECUNDARIO))
        pintor.drawText(
            QRectF(0, 8, largura, 20),
            Qt.AlignmentFlag.AlignHCenter,
            f"EXECUTANDO: {self._ferramenta}" if executando else "INTERFACE NEURAL HOLOGRÁFICA",
        )

    def _camera(self, t: float, centro: QPointF, raio: float, movimento: float):
        """Devolve a função que projeta um ponto 3D na tela, neste instante."""
        cursor = self.mapFromGlobal(QCursor.pos())
        desvio_x = max(-1.0, min(1.0, (cursor.x() - centro.x()) / max(1.0, self.width())))
        desvio_y = max(-1.0, min(1.0, (cursor.y() - centro.y()) / max(1.0, self.height())))
        guinada = movimento * (math.radians(12) * math.sin(2 * math.pi * t / 9) + 0.18 * desvio_x)
        inclinacao = movimento * 0.2 * desvio_y
        cos_g, sen_g = math.cos(guinada), math.sin(guinada)
        cos_i, sen_i = math.cos(inclinacao), math.sin(inclinacao)

        def projetar(ponto):
            x, y, z = ponto
            x, z = x * cos_g + z * sen_g, -x * sen_g + z * cos_g
            y_r, z = y * cos_i - z * sen_i, y * sen_i + z * cos_i
            escala = 4.0 / (4.0 - z) * raio
            return centro.x() + x * escala, centro.y() - y_r * escala, z, y

        return projetar

    def _desenhar_malha(self, pintor, projetados, t, cor_base, brilho, movimento) -> None:
        periodo = 2.0 if self.estado == "pensando" else 6.0
        varredura = 1.1 - 2.5 * ((t % periodo) / periodo) if movimento else 9.0
        faixas: list[list[QLineF]] = [[] for _ in range(FAIXAS_PROFUNDIDADE)]
        destaque: list[QLineF] = []

        telas = [QPointF(x, y) for x, y, _, _ in projetados]
        fundos = [z for _, _, z, _ in projetados]
        ultima, por_unidade = FAIXAS_PROFUNDIDADE - 1, FAIXAS_PROFUNDIDADE / 4
        for a, b, altura in self._arestas_com_altura:
            linha = QLineF(telas[a], telas[b])
            if -0.07 < altura - varredura < 0.07:
                destaque.append(linha)
                continue
            # z vai de -1 a 1: a soma das duas pontas, mais 2, vai de 0 a 4.
            indice = int((fundos[a] + fundos[b] + 2) * por_unidade)
            faixas[0 if indice < 0 else ultima if indice > ultima else indice].append(linha)

        for indice, linhas in enumerate(faixas):
            alfa = int((30 + 45 * indice) * brilho)
            pintor.setPen(QPen(_cor(cor_base, alfa), 1.0))
            pintor.drawLines(linhas)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, 230), 1.4))
        pintor.drawLines(destaque)

        caneta = QPen(_cor(tema.ACCENT_FORTE, int(150 * brilho)), 2.2)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        pintor.setPen(caneta)
        pintor.drawPoints([p for p, z in zip(telas[::3], fundos[::3], strict=True) if z > 0.25])

    def _desenhar_rosto(self, pintor, projetar, brilho, abertura) -> None:
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, int(235 * brilho)), 1.8))
        for indice, traco in enumerate(self.tracos):
            if indice in TRACOS_DOS_OLHOS and abertura < 1:
                traco = [
                    (x, ALTURA_DOS_OLHOS + (y - ALTURA_DOS_OLHOS) * abertura, z)
                    for x, y, z in traco
                ]
            pintor.drawPolyline([QPointF(*projetar(ponto)[:2]) for ponto in traco])

    def _desenhar_halo(self, pintor, centro, raio, cor_base) -> None:
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        base = centro.y() + raio * 1.36
        for i, alfa in enumerate((190, 120, 70)):
            largura = raio * (2.0 + 0.55 * i)
            area = QRectF(centro.x() - largura / 2, base - largura / 10, largura, largura / 5)
            # O arco de 200° a 340° acaba em cos(20°) da meia largura: é ali que some.
            ponta = largura / 2 * math.cos(math.radians(20))
            degrade = QLinearGradient(centro.x() - ponta, 0, centro.x() + ponta, 0)
            for onde, opacidade in ((0, 0), (0.5, alfa), (1, 0)):
                degrade.setColorAt(onde, _cor(cor_base, opacidade))
            pintor.setPen(QPen(QBrush(degrade), 1.5))
            pintor.drawArc(area, 200 * 16, 140 * 16)

    def _desenhar_particulas(self, pintor: QPainter, t: float) -> None:
        """Pontos fracos que sobem devagar, em velocidades diferentes, e voltam por baixo."""
        largura, altura = self.width(), self.height()
        caneta = QPen(_cor(tema.ACCENT_FORTE, 55), 2.0)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        pintor.setPen(caneta)
        pintor.drawPoints(
            [
                QPointF(x * largura, (y - t * (0.006 + 0.012 * ritmo)) % 1.0 * altura)
                for x, y, ritmo in self._particulas
            ]
        )

    def _desenhar_execucao(self, pintor, centro, raio, t) -> None:
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, 200), 2.0))
        area = QRectF(centro.x() - raio * 1.3, centro.y() - raio * 1.3, raio * 2.6, raio * 2.6)
        for inicio in (0, 180):
            pintor.drawArc(area, int((inicio - t * 120) * 16), 70 * 16)

    def _desenhar_alerta(self, pintor, centro, raio, t) -> None:
        """Contorno âmbar no palco e na cabeça; com t = 0 (movimento reduzido), fica fixo."""
        pulso = 0.5 + 0.5 * math.cos(2 * math.pi * t / 1.2)
        pintor.setPen(QPen(_cor(tema.WARN, int(90 + 165 * pulso)), 2.0))
        pintor.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 10, 10)
        pintor.drawEllipse(centro, raio * 1.12, raio * 1.42)

    def _desenhar_gravacao(self, pintor, centro, raio, t) -> None:
        """Contorno vermelho na cabeça, por cima de qualquer estado; fixo com movimento reduzido."""
        pulso = 0.5 + 0.5 * math.cos(2 * math.pi * t / 1.6)
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.DANGER, int(110 + 145 * pulso)), 2.0))
        pintor.drawEllipse(centro, raio * 1.18, raio * 1.48)

    def _desenhar_escuta(self, pintor, centro, raio, t) -> None:
        """Ondas ciano que se afastam da cabeça; com t = 0 (movimento reduzido), ficam paradas."""
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            fase = (t / 1.5 + i / 3) % 1.0
            escala = 1.12 + 0.45 * fase
            pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, int(170 * (1 - fase))), 2.0))
            pintor.drawEllipse(centro, raio * escala, raio * escala * 1.25)

    def _desenhar_fala(self, pintor, centro, raio, nivel) -> None:
        """Um anel que cresce e acende com a força da voz."""
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, int(90 + 150 * nivel)), 2.0))
        escala = 1.12 + 0.12 * nivel
        pintor.drawEllipse(centro, raio * escala, raio * escala * 1.25)

    def _desenhar_corte(self, pintor, centro, raio, parte) -> None:
        """Anel âmbar que se fecha sobre a cabeça: a fala acabou de ser cortada."""
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.WARN, int(220 * (1 - parte))), 2.5))
        escala = 1.6 - 0.45 * parte
        pintor.drawEllipse(centro, raio * escala, raio * escala * 1.25)

    def _desenhar_fundo(self, pintor: QPainter, centro: QPointF) -> None:
        """Gradiente e linhas fixas, refeitos só quando o palco muda de tamanho ou de escala."""
        largura, altura = self.width(), self.height()
        escala = self.devicePixelRatioF()
        chave = (largura, altura, escala)
        if self._fundo is None or self._fundo[0] != chave:
            imagem = QPixmap(round(largura * escala), round(altura * escala))
            imagem.setDevicePixelRatio(escala)
            tinta = QPainter(imagem)
            gradiente = QRadialGradient(centro, max(largura, altura) * 0.75)
            gradiente.setColorAt(0, QColor(tema.BG_GRADIENTE_A))
            gradiente.setColorAt(1, QColor(tema.BG_GRADIENTE_B))
            tinta.fillRect(QRectF(0, 0, largura, altura), gradiente)
            tinta.setPen(QPen(_cor(tema.ACCENT, 9), 1.0))
            tinta.drawLines([QLineF(0, y, largura, y) for y in range(0, altura, PASSO_DO_FUNDO)])
            tinta.end()
            self._fundo = (chave, imagem)
        pintor.drawPixmap(0, 0, self._fundo[1])

    def _desenhar_cantoneiras(self, pintor, cor_base) -> None:
        recuo, braco = 10.5, 22.0
        pintor.setPen(QPen(_cor(cor_base, 150), 1.0))
        for x, sentido_x in ((recuo, 1), (self.width() - recuo, -1)):
            for y, sentido_y in ((recuo, 1), (self.height() - recuo, -1)):
                canto = QPointF(x, y)
                pintor.drawPolyline(
                    [
                        canto + QPointF(sentido_x * braco, 0),
                        canto,
                        canto + QPointF(0, sentido_y * braco),
                    ]
                )

    def _desenhar_pulso(self, pintor, centro, raio, parte) -> None:
        """Anel que cresce e some; `parte` vai de 0 a 1."""
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(self._pulso_cor, int(220 * (1 - parte))), 2.0))
        alcance = raio * (0.9 + 0.8 * parte)
        pintor.drawEllipse(centro, alcance, alcance)

    def _desenhar_medidor(self, pintor: QPainter) -> None:
        if len(self._quadros) < 2:
            return
        fps = (len(self._quadros) - 1) / max(1e-6, self._quadros[-1] - self._quadros[0])
        ms = 1000 * sum(self._duracoes) / len(self._duracoes)
        pintor.setPen(QColor(tema.TEXTO_SECUNDARIO))
        pintor.drawText(10, self.height() - 10, f"{fps:.0f} fps · {ms:.1f} ms por quadro")
