"""Cartão de confirmação das ações que alteram algo."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from app import tema
from app.filtro import frase
from app.permissoes import MODOS, Nivel, Pergunta


class Confirmacao(QDialog):
    def __init__(self, pergunta: Pergunta, ocultados: int = 0, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confirmar ação")
        self.setMinimumWidth(480)
        cor = tema.DANGER if pergunta.nivel is Nivel.IRREVERSIVEL else tema.WARN

        texto = QLabel(pergunta.resumo)
        texto.setTextFormat(Qt.TextFormat.PlainText)  # o texto vem do modelo
        texto.setWordWrap(True)

        self.nivel = QLabel(f"NÍVEL: {pergunta.nivel.value.upper()}")
        self.nivel.setStyleSheet(
            f"color: {cor}; border: 1px solid {cor}; border-radius: 4px; padding: 2px 8px;"
        )
        self.modo = QLabel(f"Modo de confirmação: {MODOS[pergunta.modo][0]}")
        self.modo.setObjectName("apoio")
        etiquetas = QHBoxLayout()
        etiquetas.addWidget(self.nivel)
        etiquetas.addWidget(self.modo)
        etiquetas.addStretch()

        self.detalhe = QPlainTextEdit(pergunta.detalhe)
        self.detalhe.setReadOnly(True)
        self.detalhe.setAccessibleName("Conteúdo da ação")
        self.detalhe.setVisible(bool(pergunta.detalhe))

        self.segredos = QLabel(f"{frase(ocultados)} do modelo neste pedido")
        self.segredos.setObjectName("aviso")
        self.segredos.setVisible(ocultados > 0)

        self.caixa_lembrar = QCheckBox("Não perguntar de novo para esta ação até fechar o Orion")
        self.caixa_lembrar.setVisible(pergunta.pode_lembrar)

        self.caixa_opcao = QCheckBox(pergunta.opcao.texto if pergunta.opcao else "")
        self.caixa_opcao.setChecked(bool(pergunta.opcao and pergunta.opcao.padrao))
        self.caixa_opcao.setVisible(pergunta.opcao is not None)

        self.confirmar = QPushButton("CONFIRMAR")
        self.confirmar.setAutoDefault(False)
        self.confirmar.setStyleSheet(f"color: {tema.OK};")
        self.confirmar.clicked.connect(self.accept)
        self.cancelar = QPushButton("CANCELAR")
        self.cancelar.setStyleSheet(f"color: {tema.DANGER};")
        self.cancelar.setDefault(True)  # Enter nunca autoriza
        self.cancelar.clicked.connect(self.reject)

        botoes = QHBoxLayout()
        botoes.addStretch()
        botoes.addWidget(self.cancelar)
        botoes.addWidget(self.confirmar)
        # A borda fica em um quadro interno: o QSS não a desenha na janela do diálogo.
        cartao = QFrame()
        cartao.setObjectName("cartao")
        cartao.setStyleSheet(f"QFrame#cartao {{ border: 1px solid {cor}; border-radius: 8px; }}")
        fora = QVBoxLayout(self)
        fora.addWidget(cartao)
        layout = QVBoxLayout(cartao)
        layout.addWidget(texto)
        layout.addLayout(etiquetas)
        layout.addWidget(self.detalhe)
        layout.addWidget(self.segredos)
        layout.addWidget(self.caixa_lembrar)
        layout.addWidget(self.caixa_opcao)
        layout.addLayout(botoes)
        self.cancelar.setFocus()

    @property
    def opcao_marcada(self) -> bool:
        return self.caixa_opcao.isChecked()

    @property
    def lembrar(self) -> bool:
        return self.caixa_lembrar.isChecked()
