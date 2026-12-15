"""Painel do clima (RF-07): tempo agora e mínima e máxima do dia, da cidade escolhida em AJUSTES."""

import logging

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QPushButton

from app import config as configuracao
from app.paineis import PainelVidro
from app.tools import ErroDeFerramenta, clima

log = logging.getLogger(__name__)

REFRESCO_MS = 30 * 60 * 1000  # o modelo da Open-Meteo atualiza de hora em hora


class Busca(QThread):
    """Consulta o serviço fora da thread da interface."""

    pronta = Signal(object, str)  # (Clima ou None, erro)

    def __init__(self, latitude: float, longitude: float, parent=None) -> None:
        super().__init__(parent)
        self._local = (latitude, longitude)

    def run(self) -> None:
        try:
            self.pronta.emit(clima.agora(*self._local), "")
        except ErroDeFerramenta as erro:
            self.pronta.emit(None, str(erro))
        except Exception:
            log.exception("clima falhou")
            self.pronta.emit(None, "Não consegui ler o clima.")


class PainelClima(PainelVidro):
    conectar = Signal()

    def __init__(self) -> None:
        super().__init__("Clima")
        self.local = self.adicionar_texto("")
        self.conteudo = self.adicionar_texto("", "valorGrande")
        self.detalhe = self.adicionar_texto("")
        self.botao = QPushButton("ESCOLHER CIDADE")
        self.botao.setToolTip("Escolha a cidade em AJUSTES, aba Aparência")
        self.botao.clicked.connect(self.conectar)
        self.corpo.addWidget(self.botao)
        self._busca: Busca | None = None
        self._relogio = QTimer(self)
        self._relogio.timeout.connect(self.atualizar)
        self._mostrar_conectar()

    def iniciar(self) -> None:
        self._relogio.start(REFRESCO_MS)
        self.atualizar()

    def _mostrar_conectar(self) -> None:
        self.local.setText("Clima não conectado.")
        self.conteudo.hide()
        self.detalhe.hide()
        self.botao.show()
        self.setAccessibleDescription("Clima não conectado")

    def atualizar(self) -> None:
        """Relê o clima. Sem cidade escolhida, não consulta nada e mostra 'conectar'."""
        ajustes = configuracao.carregar()
        if not ajustes.cidade or ajustes.cidade_latitude is None:
            self._mostrar_conectar()
            return
        self.local.setText(ajustes.cidade)
        if self._busca is not None:
            return  # uma consulta já está em curso
        self._busca = Busca(ajustes.cidade_latitude, ajustes.cidade_longitude, self)
        self._busca.pronta.connect(self._ao_ler)
        self._busca.start()

    def _ao_ler(self, achado: clima.Clima | None, erro: str) -> None:
        self._busca.deleteLater()
        self._busca = None
        if not configuracao.carregar().cidade:  # removida durante a consulta
            self._mostrar_conectar()
            return
        self.botao.hide()
        if achado is None:
            self.conteudo.hide()
            self.detalhe.setText(erro)
            self.detalhe.show()
            return
        self.conteudo.setText(f"{achado.temperatura:.0f} °C")
        self.conteudo.show()
        self.detalhe.setText(
            f"{achado.condicao}\nMín {achado.minima:.0f} °C · Máx {achado.maxima:.0f} °C"
        )
        self.detalhe.show()
        self.setAccessibleDescription(clima.resumo(achado).replace("\n", ". "))

    def fechar(self) -> None:
        self._relogio.stop()
        if self._busca is not None:
            self._busca.wait()
