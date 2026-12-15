"""Cartão do Desk no palco: o resumo do dia, com Ler em voz alta e Fechar (RF-17)."""

from datetime import date

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app import config as configuracao
from app.skills import Contexto, Registro

# O cartão cabe no palco; o texto inteiro continua no chat.
LINHAS_MAXIMAS = 14


def primeira_do_dia(ajustes: configuracao.Config, hoje: date | None = None) -> bool:
    """Só com fonte conectada (conta de e-mail ou cidade); sem nenhuma, não abre sozinho."""
    conectada = bool(ajustes.contas_liberadas or ajustes.cidade)
    return conectada and ajustes.desk_ultimo_dia != (hoje or date.today()).isoformat()


def marcar_o_dia(ajustes: configuracao.Config, hoje: date | None = None) -> None:
    dia = (hoje or date.today()).isoformat()
    # Sobre o que está no disco: a cópia em memória pode estar velha (plugin desativado por
    # outra thread) e gravá-la inteira desfaria isso.
    atual = configuracao.carregar()
    atual.desk_ultimo_dia = ajustes.desk_ultimo_dia = dia
    configuracao.salvar(atual)


class Resumo(QThread):
    """Gera o Desk fora da thread da interface: o Outlook pode demorar."""

    pronto = Signal(bool, str)

    def __init__(self, registro: Registro, contexto: Contexto, parent=None) -> None:
        super().__init__(parent)
        self._registro, self._contexto = registro, contexto

    def run(self) -> None:
        ok, texto = self._registro.executar("bom_dia", {}, self._contexto)
        self.pronto.emit(ok, texto)


class CartaoDesk(QFrame):
    ler = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("desk")
        titulo = QLabel("DESK · RESUMO DO DIA")
        titulo.setObjectName("tituloPainel")
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._completo = ""
        self.botao_ler = QPushButton("LER EM VOZ ALTA")
        self.botao_ler.clicked.connect(lambda: self.ler.emit(self._completo))
        fechar = QPushButton("FECHAR")
        fechar.clicked.connect(self.hide)
        botoes = QHBoxLayout()
        botoes.addStretch()
        botoes.addWidget(self.botao_ler)
        botoes.addWidget(fechar)
        coluna = QVBoxLayout(self)
        coluna.addWidget(titulo)
        coluna.addWidget(self.texto)
        coluna.addLayout(botoes)
        self.hide()

    def mostrar(self, resumo: str) -> None:
        self._completo = resumo
        linhas = resumo.splitlines()
        visivel = "\n".join(linhas[:LINHAS_MAXIMAS])
        if len(linhas) > LINHAS_MAXIMAS:
            visivel += "\n… o resumo inteiro está no chat."
        self.texto.setText(visivel)
        self.botao_ler.setAccessibleDescription("Lê o resumo do dia em voz alta")
        self.show()
