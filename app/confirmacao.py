"""Cartão de confirmação das ações que alteram algo."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from app import tema


class Confirmacao(QDialog):
    def __init__(self, resumo: str, detalhe: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confirmar ação")
        self.setMinimumWidth(480)

        texto = QLabel(resumo)
        texto.setTextFormat(Qt.TextFormat.PlainText)  # o texto vem do modelo
        texto.setWordWrap(True)

        self.detalhe = QPlainTextEdit(detalhe)
        self.detalhe.setReadOnly(True)
        self.detalhe.setAccessibleName("Conteúdo da ação")
        self.detalhe.setVisible(bool(detalhe))

        confirmar = QPushButton("CONFIRMAR")
        confirmar.setAutoDefault(False)
        confirmar.clicked.connect(self.accept)
        self.cancelar = QPushButton("CANCELAR")
        self.cancelar.setDefault(True)  # Enter nunca autoriza
        self.cancelar.clicked.connect(self.reject)

        botoes = QHBoxLayout()
        botoes.addStretch()
        botoes.addWidget(self.cancelar)
        botoes.addWidget(confirmar)
        # A borda fica em um quadro interno: o QSS não a desenha na janela do diálogo.
        cartao = QFrame()
        cartao.setObjectName("cartao")
        cartao.setStyleSheet(
            f"QFrame#cartao {{ border: 1px solid {tema.WARN}; border-radius: 8px; }}"
        )
        fora = QVBoxLayout(self)
        fora.addWidget(cartao)
        layout = QVBoxLayout(cartao)
        layout.addWidget(texto)
        layout.addWidget(self.detalhe)
        layout.addLayout(botoes)
        self.cancelar.setFocus()
