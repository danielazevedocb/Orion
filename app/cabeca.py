"""Cabeça holográfica em wireframe, desenhada com QPainter."""

import ctypes
import math
import os
import time
from collections import deque

from PySide6.QtCore import QElapsedTimer, QLineF, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from app import tema

ANEIS = 24
GOMOS = 32
FAIXAS_PROFUNDIDADE = 4
PASSO_DO_FUNDO = 3  # px entre as linhas de fundo do palco
DURACAO_DO_PULSO = 0.8  # segundos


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
        self.tracos = _criar_tracos()
        self.intervalo_ms = 1000 // 60  # em primeiro plano
        self._transicao = TransicaoDeCor(tema.ACCENT)
        self.reduzir(False)
        self.estado = "ocioso"
        self._ferramenta = ""
        self._ferramenta_ate = 0.0
        self._erro_ate = 0.0
        self._pulso_desde = -DURACAO_DO_PULSO
        self._pulso_cor = tema.OK
        self._linhas_de_fundo: tuple[tuple[int, int], list[QLineF]] = ((0, 0), [])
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

        fundo = QRadialGradient(centro, max(largura, altura) * 0.75)
        fundo.setColorAt(0, QColor(tema.BG_GRADIENTE_A))
        fundo.setColorAt(1, QColor(tema.BG_GRADIENTE_B))
        pintor.fillRect(self.rect(), fundo)
        self._desenhar_fundo(pintor)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)

        pensando = self.estado == "pensando"
        confirmando = self.estado == "confirmacao"
        cor_base = tema.AZUL if pensando else tema.WARN if confirmando else tema.ACCENT
        if self.estado == "erro" and t < self._erro_ate:
            cor_base = tema.DANGER
        cor_base = self._transicao.em(cor_base, t, imediata=self.reduzir_movimento)
        brilho = 0.85 + 0.15 * math.sin(2 * math.pi * t / 4)

        self._desenhar_halo(pintor, centro, raio, cor_base)
        projetar = self._camera(t, centro, raio, movimento)
        projetados = [projetar(ponto) for ponto in self.pontos]
        self._desenhar_malha(pintor, projetados, t, cor_base, brilho, movimento)
        self._desenhar_rosto(pintor, projetar, brilho)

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

        for a, b in self.arestas:
            xa, ya, za, va = projetados[a]
            xb, yb, zb, vb = projetados[b]
            linha = QLineF(xa, ya, xb, yb)
            if abs((va + vb) / 2 - varredura) < 0.07:
                destaque.append(linha)
                continue
            profundidade = ((za + zb) / 2 + 1) / 2
            indice = int(profundidade * FAIXAS_PROFUNDIDADE)
            faixas[max(0, min(FAIXAS_PROFUNDIDADE - 1, indice))].append(linha)

        for indice, linhas in enumerate(faixas):
            alfa = int((30 + 45 * indice) * brilho)
            pintor.setPen(QPen(_cor(cor_base, alfa), 1.0))
            pintor.drawLines(linhas)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, 230), 1.4))
        pintor.drawLines(destaque)

        caneta = QPen(_cor(tema.ACCENT_FORTE, int(150 * brilho)), 2.2)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        pintor.setPen(caneta)
        pintor.drawPoints([QPointF(x, y) for x, y, z, _ in projetados[::3] if z > 0.25])

    def _desenhar_rosto(self, pintor, projetar, brilho) -> None:
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(_cor(tema.ACCENT_FORTE, int(235 * brilho)), 1.8))
        for traco in self.tracos:
            pintor.drawPolyline([QPointF(*projetar(ponto)[:2]) for ponto in traco])

    def _desenhar_halo(self, pintor, centro, raio, cor_base) -> None:
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        base = centro.y() + raio * 1.36
        for i, alfa in enumerate((150, 90, 45)):
            largura = raio * (2.0 + 0.55 * i)
            area = QRectF(centro.x() - largura / 2, base - largura / 10, largura, largura / 5)
            pintor.setPen(QPen(_cor(cor_base, alfa), 1.5))
            pintor.drawArc(area, 200 * 16, 140 * 16)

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

    def _desenhar_fundo(self, pintor) -> None:
        """Linhas horizontais fixas, refeitas só quando o palco muda de tamanho."""
        tamanho = (self.width(), self.height())
        if self._linhas_de_fundo[0] != tamanho:
            largura, altura = tamanho
            linhas = [QLineF(0, y, largura, y) for y in range(0, altura, PASSO_DO_FUNDO)]
            self._linhas_de_fundo = (tamanho, linhas)
        pintor.setPen(QPen(_cor(tema.ACCENT, 9), 1.0))
        pintor.drawLines(self._linhas_de_fundo[1])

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
