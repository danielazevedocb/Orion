"""Janela de configurações: aba LLM, com os perfis Rápido e Pesado."""

import logging
from dataclasses import replace

from keyring.errors import KeyringError
from PySide6.QtCore import QThread, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app import config as configuracao
from app import segredos
from app.config import NOMES_DE_PERFIL, SUGESTOES_DE_MODELO, Config, Perfil, erro_na_url
from app.llm import testar_conexao, traduzir_erro

log = logging.getLogger(__name__)


class TesteDeConexao(QThread):
    terminou = Signal(str)

    def __init__(self, perfil: Perfil, chave: str | None, parent: QWidget) -> None:
        super().__init__(parent)
        self._perfil = perfil
        self._chave = chave

    def run(self) -> None:
        try:
            testar_conexao(self._perfil, self._chave)
        except Exception as erro:  # qualquer falha vira mensagem na tela
            self.terminou.emit(f"✖ {traduzir_erro(erro)}")
        else:
            self.terminou.emit("✔ Conexão funcionando.")


class CamposDoPerfil(QGroupBox):
    def __init__(self, perfil: Perfil) -> None:
        super().__init__(f"Perfil {NOMES_DE_PERFIL[perfil.nome]}")
        self.nome = perfil.nome
        self.teste: TesteDeConexao | None = None

        self.url = QLineEdit(perfil.url)
        self.url.editingFinished.connect(self.atualizar_origem)
        self.chave = QLineEdit()
        self.chave.setEchoMode(QLineEdit.EchoMode.Password)
        self.modelo = QComboBox()
        self.modelo.setEditable(True)
        self.modelo.addItems(SUGESTOES_DE_MODELO)
        self.modelo.setCurrentText(perfil.modelo)
        self.ferramentas = QCheckBox("Suporta ferramentas")
        self.ferramentas.setChecked(perfil.suporta_ferramentas)
        self.aviso = QLabel("⚠ Sem ferramentas, este perfil só conversa: não abre programas.")
        self.aviso.setObjectName("aviso")
        self.aviso.setWordWrap(True)
        self.aviso.setVisible(not perfil.suporta_ferramentas)
        self.ferramentas.toggled.connect(lambda marcado: self.aviso.setVisible(not marcado))

        self.botao_testar = QPushButton("TESTAR CONEXÃO")
        self.botao_testar.setAutoDefault(False)
        self.botao_testar.clicked.connect(self.testar)
        self.botao_remover = QPushButton("REMOVER CHAVE")
        self.botao_remover.setAutoDefault(False)
        self.botao_remover.clicked.connect(self._pedir_remocao)
        botoes = QHBoxLayout()
        botoes.addWidget(self.botao_testar)
        botoes.addWidget(self.botao_remover)

        self.estado = QLabel()
        self.estado.setObjectName("apoio")
        self.estado.setWordWrap(True)

        formulario = QFormLayout(self)
        formulario.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        formulario.addRow("URL do provedor", self.url)
        formulario.addRow("Chave da API", self.chave)
        formulario.addRow("Modelo", self.modelo)
        formulario.addRow(self.ferramentas)
        formulario.addRow(self.aviso)
        formulario.addRow(botoes)
        formulario.addRow(self.estado)
        self.atualizar_origem()

    def perfil(self) -> Perfil:
        return Perfil(
            self.nome,
            self.url.text().strip(),
            self.modelo.currentText().strip(),
            self.ferramentas.isChecked(),
        )

    def problema(self) -> str | None:
        if erro := erro_na_url(self.url.text().strip()):
            return erro
        return None if self.modelo.currentText().strip() else "Informe o modelo."

    def atualizar_origem(self) -> None:
        """Mostra a chave em uso só de forma mascarada; o campo nunca é preenchido."""
        chave, origem = segredos.obter_chave(self.perfil())
        self.chave.setPlaceholderText(
            f"{segredos.mascarar(chave)} ({origem})" if chave else "nenhuma chave salva"
        )

    def testar(self) -> None:
        if problema := self.problema():
            self.estado.setText(f"✖ {problema}")
            return
        self.botao_testar.setEnabled(False)
        self.estado.setText("Testando…")
        self.teste = TesteDeConexao(self.perfil(), self.chave.text().strip() or None, self)
        self.teste.terminou.connect(self._ao_testar)
        self.teste.start()

    @Slot(str)
    def _ao_testar(self, mensagem: str) -> None:
        self.estado.setText(mensagem)
        self.botao_testar.setEnabled(True)

    def remover(self) -> None:
        perfil = self.perfil()
        try:
            removida = segredos.remover_chave(perfil)
        except KeyringError:
            log.warning("falha ao remover a chave", exc_info=True)
            self.estado.setText("✖ Não consegui acessar o Gerenciador de Credenciais.")
            return
        texto = "Chave removida." if removida else "Não havia chave salva neste perfil."
        if segredos.obter_chave(perfil)[0]:
            texto += " Ainda há uma chave no arquivo .env ou no terminal."
        self.estado.setText(texto)
        self.chave.clear()
        self.atualizar_origem()

    def _pedir_remocao(self) -> None:
        caixa = QMessageBox(self)
        caixa.setWindowTitle("Remover chave")
        caixa.setText(f"Remover a chave salva do perfil {NOMES_DE_PERFIL[self.nome]}?")
        remover = caixa.addButton("Remover chave", QMessageBox.ButtonRole.DestructiveRole)
        caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        caixa.exec()
        if caixa.clickedButton() is remover:
            self.remover()


class Configuracoes(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.setModal(True)
        self.setMinimumWidth(760)
        self.config = config

        aba = QWidget()
        lado_a_lado = QHBoxLayout(aba)
        self.campos = {nome: CamposDoPerfil(config.perfis[nome]) for nome in NOMES_DE_PERFIL}
        for campos in self.campos.values():
            lado_a_lado.addWidget(campos, stretch=1)
        abas = QTabWidget()
        abas.addTab(aba, "LLM")

        self.estado = QLabel()
        self.estado.setObjectName("apoio")
        self.botao_salvar = QPushButton("SALVAR")
        self.botao_salvar.setAutoDefault(False)
        self.botao_salvar.clicked.connect(self.salvar)
        fechar = QPushButton("FECHAR")
        fechar.setAutoDefault(False)
        fechar.clicked.connect(self.reject)
        rodape = QHBoxLayout()
        rodape.addWidget(self.estado, stretch=1)
        rodape.addWidget(self.botao_salvar)
        rodape.addWidget(fechar)

        layout = QVBoxLayout(self)
        layout.addWidget(abas)
        layout.addLayout(rodape)

    def salvar(self) -> bool:
        for nome, campos in self.campos.items():
            if problema := campos.problema():
                self.estado.setText(f"✖ Perfil {NOMES_DE_PERFIL[nome]}: {problema}")
                return False
        novo = replace(self.config, perfis={n: c.perfil() for n, c in self.campos.items()})
        try:
            for nome, campos in self.campos.items():
                if chave := campos.chave.text().strip():
                    segredos.salvar_chave(novo.perfis[nome], chave)
            configuracao.salvar(novo)
        except (KeyringError, OSError):
            log.warning("falha ao salvar as configurações", exc_info=True)
            self.estado.setText("✖ Não consegui salvar. Veja os detalhes no terminal.")
            return False
        self.config.perfis = novo.perfis
        for campos in self.campos.values():
            campos.chave.clear()
            campos.atualizar_origem()
        self.estado.setText("✔ Salvo.")
        return True

    def done(self, resultado: int) -> None:
        for campos in self.campos.values():
            if campos.teste is not None:
                campos.teste.wait()  # limitado pelo timeout do teste
        super().done(resultado)
