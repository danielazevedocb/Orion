"""Painel do calendário (RF-07): os compromissos que faltam hoje, lidos do Outlook."""

import logging
from datetime import datetime

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QPushButton

from app import config as configuracao
from app.paineis import PainelVidro
from app.tools import ErroDeFerramenta, outlook

log = logging.getLogger(__name__)

LINHAS = 4  # o painel não pode empurrar o resto da coluna
REFRESCO_MS = 5 * 60 * 1000


def proximos(
    compromissos: list[outlook.Compromisso], agora: datetime | None = None
) -> list[outlook.Compromisso]:
    """Em andamento ou por vir; o que já terminou sai. Dia inteiro vale o dia todo."""
    agora = agora or datetime.now()
    return [c for c in compromissos if c.dia_inteiro or c.fim > agora]


def linha(c: outlook.Compromisso) -> str:
    hora = "Dia inteiro" if c.dia_inteiro else f"{c.inicio:%H:%M}–{c.fim:%H:%M}"
    local = f" · {c.local}" if c.local else ""
    return f"{hora}  {c.assunto}{local}"


class Busca(QThread):
    """Lê a agenda fora da thread da interface: o Outlook pode demorar."""

    pronta = Signal(object, str)  # (compromissos ou None, erro)

    def run(self) -> None:
        try:
            self.pronta.emit(outlook.agenda(), "")
        except ErroDeFerramenta as erro:
            self.pronta.emit(None, str(erro))
        except Exception:
            log.exception("calendário falhou")
            self.pronta.emit(None, "Não consegui ler o calendário.")


class PainelCalendario(PainelVidro):
    conectar = Signal()

    def __init__(self) -> None:
        super().__init__("Calendário")
        self.conteudo = self.adicionar_texto("")
        self.botao = QPushButton("CONECTAR")
        self.botao.setToolTip("Libere uma conta de e-mail em AJUSTES, aba Segurança")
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
        self.conteudo.setText("Calendário não conectado.")
        self.botao.show()
        self.setAccessibleDescription("Calendário não conectado")

    def atualizar(self) -> None:
        """Relê a agenda. Sem conta liberada, não toca no Outlook e mostra 'conectar'."""
        if not configuracao.carregar().contas_liberadas:
            self._mostrar_conectar()
            return
        if self._busca is not None:
            return  # uma leitura já está em curso
        self._busca = Busca(self)
        self._busca.pronta.connect(self._ao_ler)
        self._busca.start()

    def _ao_ler(self, achados: list[outlook.Compromisso] | None, erro: str) -> None:
        self._busca.deleteLater()
        self._busca = None
        if not configuracao.carregar().contas_liberadas:  # desmarcada durante a leitura
            self._mostrar_conectar()
            return
        self.botao.hide()
        if achados is None:
            self.conteudo.setText(erro)
            return
        faltam = proximos(achados)
        if not faltam:
            self.conteudo.setText("Nada mais hoje.")
        else:
            texto = "\n".join(linha(c) for c in faltam[:LINHAS])
            if len(faltam) > LINHAS:
                texto += f"\n+{len(faltam) - LINHAS} mais"
            self.conteudo.setText(texto)
        self.setAccessibleDescription(self.conteudo.text())

    def fechar(self) -> None:
        self._relogio.stop()
        if self._busca is not None:
            self._busca.wait()
