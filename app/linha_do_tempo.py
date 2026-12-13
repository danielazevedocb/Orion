"""Painel com os passos do pedido atual; clicar em um passo mostra os detalhes."""

from PySide6.QtCore import QDateTime, Qt, QTimer
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import tema
from app.paineis import PainelVidro

ICONES = {"andamento": "◐", "ok": "✔", "falha": "✖", "info": "•"}
CORES = {"andamento": tema.ACCENT, "ok": tema.OK, "falha": tema.DANGER, "info": tema.WARN}
_GIRO = "◐◓◑◒"
_LARGURA_DO_TEXTO = 24
_SEM_PASSOS = "Os passos do pedido vão aparecer aqui."


def _curto(texto: str) -> str:
    linha = " ".join(texto.split())
    return linha if len(linha) <= _LARGURA_DO_TEXTO else f"{linha[: _LARGURA_DO_TEXTO - 1]}…"


class Passo(QWidget):
    def __init__(self, texto: str, estado: str, detalhe: str) -> None:
        super().__init__()
        self.texto = texto
        self.estado = estado
        self.hora = QDateTime.currentDateTime().toString("HH:mm:ss")

        self.botao = QPushButton()
        self.botao.setObjectName("passo")
        self.botao.setCheckable(True)
        self.botao.toggled.connect(self._expandir)
        # Caixa de texto, e não rótulo: quebra caminhos e endereços sem espaços.
        self.detalhe = QPlainTextEdit()  # só texto puro: vem de ferramentas e do modelo
        self.detalhe.setObjectName("detalhe")
        self.detalhe.setReadOnly(True)
        self.detalhe.setTabChangesFocus(True)
        self.detalhe.setFixedHeight(130)
        self.detalhe.setAccessibleName("Detalhes do passo")
        self.detalhe.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.botao)
        layout.addWidget(self.detalhe)
        self.definir(estado, detalhe)

    def definir(self, estado: str, detalhe: str | None = None) -> None:
        self.estado = estado
        if detalhe is not None:
            completo = f"{self.texto}\n{detalhe}" if detalhe else self.texto
            self.detalhe.setPlainText(completo)
        self.botao.setStyleSheet(f"color: {CORES[estado]};")
        self.botao.setAccessibleName(f"{self.texto}: {estado}, {self.hora}")
        self.desenhar(ICONES[estado])

    def desenhar(self, icone: str) -> None:
        # "&" num botão vira atalho; precisa ser dobrado.
        self.botao.setText(f"{icone} {self.hora}\n{_curto(self.texto)}".replace("&", "&&"))

    def _expandir(self, aberto: bool) -> None:
        self.detalhe.setVisible(aberto)


class LinhaDoTempo(PainelVidro):
    def __init__(self, animar: bool = True) -> None:
        super().__init__("Linha do tempo")
        self.passos: list[Passo] = []
        self._quadro = 0

        self.alternar = QPushButton("OCULTAR")
        self.alternar.setCheckable(True)
        self.alternar.setChecked(True)
        self.alternar.setAccessibleName("Ocultar linha do tempo")
        self.alternar.toggled.connect(self._abrir)
        self.corpo.addWidget(self.alternar, alignment=Qt.AlignmentFlag.AlignRight)

        lista = QWidget()
        lista.setObjectName("passos")
        self._lista = QVBoxLayout(lista)
        self._lista.setContentsMargins(0, 0, 0, 0)
        self._lista.setSpacing(4)
        self.vazio = QLabel(_SEM_PASSOS)
        self.vazio.setObjectName("apoio")
        self.vazio.setWordWrap(True)
        self._lista.addWidget(self.vazio)
        self._lista.addStretch()

        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolagem.setWidget(lista)
        self.corpo.addWidget(self.rolagem, stretch=1)

        self._giro = QTimer(self)
        self._giro.setInterval(250)
        self._giro.timeout.connect(self._girar)
        self._animar = animar

    def animar(self, ligado: bool) -> None:
        self._animar = ligado
        if not ligado:
            self._giro.stop()
            for passo in self.passos:
                passo.desenhar(ICONES[passo.estado])

    def limpar(self) -> None:
        for passo in self.passos:
            passo.hide()
            passo.deleteLater()
        self.passos.clear()
        self.vazio.show()
        self._giro.stop()

    def adicionar(self, texto: str, estado: str = "andamento", detalhe: str = "") -> Passo:
        passo = Passo(texto, estado, detalhe)
        self.vazio.hide()
        self._lista.insertWidget(self._lista.count() - 1, passo)
        self.passos.append(passo)
        if estado == "andamento" and self._animar:
            self._giro.start()
        # O layout só conhece o novo tamanho depois de voltar ao laço de eventos.
        QTimer.singleShot(0, self, lambda: self.rolagem.ensureWidgetVisible(self.passos[-1]))
        return passo

    def concluir(self, estado: str, detalhe: str | None = None, texto: str | None = None) -> None:
        """Encerra o passo em andamento, se houver."""
        for passo in reversed(self.passos):
            if passo.estado == "andamento":
                passo.texto = texto or passo.texto
                passo.definir(estado, detalhe)
                break
        if not any(p.estado == "andamento" for p in self.passos):
            self._giro.stop()

    def _girar(self) -> None:
        self._quadro = (self._quadro + 1) % len(_GIRO)
        for passo in self.passos:
            if passo.estado == "andamento":
                passo.desenhar(_GIRO[self._quadro])

    def _abrir(self, aberto: bool) -> None:
        self.rolagem.setVisible(aberto)
        self.alternar.setText("OCULTAR" if aberto else "MOSTRAR")
        self.alternar.setAccessibleName(f"{'Ocultar' if aberto else 'Mostrar'} linha do tempo")
