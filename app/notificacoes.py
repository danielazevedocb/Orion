"""Painel com os eventos da sessão: horário, nível e um texto curto. Nada vai para o disco."""

from PySide6.QtCore import QDateTime, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QPushButton

from app import tema
from app.filtro import ocultar
from app.paineis import PainelVidro

# nível: (ícone, nome lido em voz alta, cor)
NIVEIS = {
    "ok": ("✔", "ok", tema.OK),
    "aviso": ("⚠", "aviso", tema.WARN),
    "erro": ("✖", "erro", tema.DANGER),
}
LIMITE = 50
DESTAQUE_MS = 2000
_LARGURA_DO_TEXTO = 80
_NIVEL = Qt.ItemDataRole.UserRole
_ACAO = Qt.ItemDataRole.UserRole + 1
# ação que um item oferece: o texto que a anuncia
ACOES = {"ajustes": "abrir AJUSTES", "reunioes": "abrir a pasta das atas"}


class Notificacoes(PainelVidro):
    acionada = Signal(str)  # nome da ação do item escolhido
    adicionada = Signal()

    def __init__(self) -> None:
        super().__init__("Notificações")
        self.botao_limpar = QPushButton("LIMPAR")
        self.botao_limpar.setAccessibleName("Limpar notificações")
        self.botao_limpar.clicked.connect(self.limpar)
        self.vazio = QLabel("Nenhuma notificação.")
        self.vazio.setObjectName("apoio")
        self.vazio.setWordWrap(True)
        self.lista = QListWidget()
        self.lista.setAccessibleName("Notificações")
        self.lista.setWordWrap(True)
        self.lista.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.lista.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Clique para o mouse; itemActivated cobre o Enter.
        self.lista.itemClicked.connect(self._acionar)
        self.lista.itemActivated.connect(self._acionar)
        self.corpo.addWidget(self.botao_limpar, alignment=Qt.AlignmentFlag.AlignRight)
        self.corpo.addWidget(self.vazio)
        self.corpo.addWidget(self.lista, stretch=1)
        self.corpo.addStretch()

        self.destaque = QTimer(self)
        self.destaque.setSingleShot(True)
        self.destaque.setInterval(DESTAQUE_MS)
        self.destaque.timeout.connect(self._apagar_destaque)
        self.limpar()

    def adicionar(self, nivel: str, texto: str, acao: str | None = None) -> None:
        """A mais nova fica no topo, em destaque por um instante."""
        icone, nome, _ = NIVEIS[nivel]
        completo = " ".join(ocultar(texto).split())
        curto = completo
        if len(curto) > _LARGURA_DO_TEXTO:
            curto = f"{curto[: _LARGURA_DO_TEXTO - 1]}…"
        hora = QDateTime.currentDateTime().toString("HH:mm")

        convite = f" · {ACOES[acao]}" if acao else ""
        falado = f"{nome}, {hora}: {completo}{convite}"
        if (
            self.lista.count()
            and self.lista.item(0).data(Qt.ItemDataRole.AccessibleTextRole) == falado
        ):
            self.destaque.start()  # a mesma notificação no mesmo minuto não se repete
            return
        item = QListWidgetItem(f"{icone} {hora}  {curto}{convite}")
        item.setData(_ACAO, acao)
        item.setData(_NIVEL, nivel)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, falado)
        item.setToolTip(f"<p>{completo.replace('&', '&amp;').replace('<', '&lt;')}</p>")
        item.setForeground(QColor(tema.ACCENT))
        self.lista.insertItem(0, item)
        while self.lista.count() > LIMITE:
            self.lista.takeItem(self.lista.count() - 1)
        self.lista.scrollToTop()
        self._mostrar(True)
        self.destaque.start()
        self.adicionada.emit()

    def _acionar(self, item: QListWidgetItem) -> None:
        if acao := item.data(_ACAO):
            self.acionada.emit(acao)

    def limpar(self) -> None:
        self.lista.clear()
        self._mostrar(False)

    def _mostrar(self, ha_itens: bool) -> None:
        self.vazio.setVisible(not ha_itens)
        self.lista.setVisible(ha_itens)
        self.botao_limpar.setVisible(ha_itens)

    def _apagar_destaque(self) -> None:
        for linha in range(self.lista.count()):
            item = self.lista.item(linha)
            item.setForeground(QColor(NIVEIS[item.data(_NIVEL)][2]))
