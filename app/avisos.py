"""Cartão de aviso no palco: explica o que falta e oferece a saída."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class Cartao(QFrame):
    acionado = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("cartao")
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.botao = QPushButton()
        self.botao.clicked.connect(self.acionado)
        dispensar = QPushButton("DISPENSAR")
        dispensar.clicked.connect(self.hide)
        linha = QHBoxLayout(self)
        linha.addWidget(self.texto, stretch=1)
        linha.addWidget(self.botao)
        linha.addWidget(dispensar)
        self.hide()

    def mostrar(self, texto: str, rotulo_do_botao: str) -> None:
        self.definir_texto(texto)
        self.botao.setText(rotulo_do_botao)
        self.botao.setAccessibleDescription(texto)
        self.show()

    def definir_texto(self, texto: str) -> None:
        self.texto.setText(f"⚠ {texto}")
