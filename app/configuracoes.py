"""Janela de configurações: abas LLM, Segurança, Integrações, Aparência, Uso e Dados."""

import html
import logging
import os
import shutil
from dataclasses import replace
from pathlib import Path

from keyring.errors import KeyringError
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app import config as configuracao
from app import dados, embeddings, registros, segredos, uso
from app.config import (
    ARGUMENTOS_MCP_MAXIMOS,
    ESCALAS,
    IDIOMAS_DA_REUNIAO,
    NIVEIS_MCP,
    NOME_MCP,
    NOMES_DE_PERFIL,
    ORCAMENTO_MAXIMO,
    QUADROS,
    RETENCAO_MAXIMA,
    REUNIAO_MINUTOS,
    SERVIDORES_MCP_MAXIMOS,
    SUGESTOES_DE_MODELO,
    TEXTO_MCP_MAXIMO,
    Config,
    Perfil,
    RegraMcp,
    ServidorMcp,
    erro_na_url,
)
from app.llm import testar_conexao, traduzir_erro
from app.permissoes import MODOS, Modo, Nivel
from app.plugins import API
from app.plugins.descoberta import Visao, instantaneo, pasta
from app.plugins.gerente import listar as listar_plugins
from app.tools import ErroDeFerramenta, abrir_app, arquivos, clima, outlook
from app.voice import reuniao, stt, tts

log = logging.getLogger(__name__)


FILTRO_DE_ARQUIVO = "Configurações do Orion (*.json)"


def _confirmar(pai: QWidget, titulo: str, pergunta: str, detalhe: str, acao: str) -> bool:
    """Cancelar é o padrão, e o texto nunca é interpretado como HTML."""
    caixa = QMessageBox(pai)
    caixa.setWindowTitle(titulo)
    caixa.setTextFormat(Qt.TextFormat.PlainText)
    caixa.setText(pergunta)
    caixa.setInformativeText(detalhe)
    confirmar = caixa.addButton(acao, QMessageBox.ButtonRole.DestructiveRole)
    caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
    caixa.exec()
    return caixa.clickedButton() is confirmar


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


def _dica(texto: str) -> str:
    """Tooltip a partir de texto que não é nosso: o Qt trata como HTML o que parece HTML."""
    return f"<span style='white-space:pre-wrap'>{html.escape(texto)}</span>"


def _apoio(texto: str, estilo: str = "apoio") -> QLabel:
    rotulo = QLabel(texto)
    rotulo.setObjectName(estilo)
    rotulo.setWordWrap(True)
    return rotulo


class ListaDePastas(QWidget):
    """Pasta principal e as extras, com as recusas explicadas."""

    def __init__(self, extras: tuple[str, ...]) -> None:
        super().__init__()
        listas = QVBoxLayout(self)
        listas.setContentsMargins(0, 0, 0, 0)
        listas.addWidget(_apoio(f"Pasta principal: {arquivos.raiz()}"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Outras pastas liberadas")
        self.lista.setMaximumHeight(72)
        self.lista.addItems(extras)
        self.titulo = _apoio("")
        listas.addWidget(self.titulo)
        listas.addWidget(self.lista)
        self.botao_adicionar = QPushButton("ADICIONAR PASTA…")
        self.botao_adicionar.setAutoDefault(False)
        self.botao_adicionar.clicked.connect(self._escolher)
        self.botao_remover = QPushButton("REMOVER PASTA")
        self.botao_remover.setAutoDefault(False)
        self.botao_remover.clicked.connect(self.remover)
        botoes = QHBoxLayout()
        botoes.addWidget(self.botao_adicionar)
        botoes.addWidget(self.botao_remover)
        botoes.addStretch()
        listas.addLayout(botoes)
        self.recusa = _apoio("", "aviso")
        self.recusa.hide()
        listas.addWidget(self.recusa)
        listas.addWidget(
            _apoio(
                "O que o Orion ler nelas pode ser enviado ao provedor do modelo. "
                "Arquivos ocultos por ponto, como .env, ficam de fora."
            )
        )
        self._atualizar()

    def _escolher(self) -> None:
        if escolhida := QFileDialog.getExistingDirectory(self, "Liberar pasta", str(Path.home())):
            self.adicionar(escolhida)

    def adicionar(self, caminho: str) -> None:
        problema = arquivos.problema_na_pasta(caminho)
        self.recusa.setText(f"✖ {problema}" if problema else "")
        self.recusa.setVisible(bool(problema))
        if not problema and str(pasta := Path(caminho).resolve()) not in self.liberadas():
            self.lista.addItem(str(pasta))
            self._atualizar()

    def remover(self) -> None:
        self.lista.takeItem(self.lista.currentRow())
        self._atualizar()

    def _atualizar(self) -> None:
        ha_pastas = self.lista.count() > 0
        self.lista.setVisible(ha_pastas)
        self.botao_remover.setVisible(ha_pastas)
        texto = "Outras pastas liberadas:" if ha_pastas else "Outras pastas liberadas: nenhuma."
        self.titulo.setText(texto)

    def liberadas(self) -> tuple[str, ...]:
        return tuple(self.lista.item(i).text() for i in range(self.lista.count()))


class ListaDeProgramas(QWidget):
    """Programas padrão, fixos, e os que o usuário liberou."""

    def __init__(self, extras: tuple[tuple[str, str], ...]) -> None:
        super().__init__()
        self._programas = dict(extras)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(_apoio(f"Programas padrão: {', '.join(abrir_app.APLICATIVOS)}."))
        self.titulo = _apoio("")
        self.lista = QListWidget()
        self.lista.setAccessibleName("Outros programas liberados")
        self.lista.setMaximumHeight(72)
        coluna.addWidget(self.titulo)
        coluna.addWidget(self.lista)
        self.botao_adicionar = QPushButton("ADICIONAR PROGRAMA…")
        self.botao_adicionar.setAutoDefault(False)
        self.botao_adicionar.clicked.connect(self._escolher)
        self.botao_remover = QPushButton("REMOVER PROGRAMA")
        self.botao_remover.setAutoDefault(False)
        self.botao_remover.clicked.connect(self.remover)
        botoes = QHBoxLayout()
        botoes.addWidget(self.botao_adicionar)
        botoes.addWidget(self.botao_remover)
        botoes.addStretch()
        coluna.addLayout(botoes)
        self.recusa = _apoio("", "aviso")
        self.recusa.hide()
        coluna.addWidget(self.recusa)
        coluna.addWidget(
            _apoio(
                "O Orion abre esses programas sem pedir confirmação; o modelo vê só o nome deles."
            )
        )
        self._atualizar()

    def _escolher(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(
            self,
            "Liberar programa",
            os.environ.get("ProgramFiles", str(Path.home())),
            "Programas (*.exe)",
        )
        if not caminho:
            return
        nome, aceito = QInputDialog.getText(
            self,
            "Liberar programa",
            "Nome para pedir ao Orion:",
            QLineEdit.EchoMode.Normal,
            Path(caminho).stem,
        )
        if aceito:
            self.adicionar(nome, caminho)

    def adicionar(self, nome: str, caminho: str) -> None:
        limpo = abrir_app.normalizar(nome)
        problema = abrir_app.problema_no_programa(nome, caminho)
        if not problema and limpo in self._programas:
            problema = f"Já existe um programa chamado '{limpo}'."
        if not problema and len(self._programas) >= abrir_app.PROGRAMAS_MAXIMOS:
            problema = f"O limite é de {abrir_app.PROGRAMAS_MAXIMOS} programas."
        self.recusa.setText(f"✖ {problema}" if problema else "")
        self.recusa.setVisible(bool(problema))
        if not problema:
            self._programas[limpo] = os.path.normpath(caminho)
            self._atualizar()

    def remover(self) -> None:
        if item := self.lista.currentItem():
            del self._programas[item.data(Qt.ItemDataRole.UserRole)]
            self._atualizar()

    def _atualizar(self) -> None:
        self.lista.clear()
        for nome, caminho in self._programas.items():
            item = QListWidgetItem(f"{nome}: {caminho}")
            item.setData(Qt.ItemDataRole.UserRole, nome)
            item.setToolTip(caminho)
            self.lista.addItem(item)
        ha_programas = bool(self._programas)
        self.lista.setVisible(ha_programas)
        self.botao_remover.setVisible(ha_programas)
        texto = "Outros programas liberados:"
        self.titulo.setText(texto if ha_programas else f"{texto} nenhum.")

    def liberados(self) -> tuple[tuple[str, str], ...]:
        return tuple(self._programas.items())


class BuscaDeContas(QThread):
    """Abrir o Outlook pode demorar: a janela não espera parada."""

    terminou = Signal(object, str)  # contas e mensagem de erro

    def run(self) -> None:
        try:
            self.terminou.emit(outlook.contas(), "")
        except ErroDeFerramenta as erro:
            self.terminou.emit((), str(erro))


class BaixaDoModelo(QThread):
    terminou = Signal(str)  # mensagem de erro; vazia quando deu certo

    def __init__(self, parent=None, qual: str = "reuniao") -> None:
        super().__init__(parent)
        self.qual = qual  # "reuniao", "voz" (ouvir, modelo menor) ou "fala" (ler as respostas)

    def run(self) -> None:
        baixar = {
            "reuniao": stt.baixar_modelo,
            "voz": stt.baixar_voz,
            "fala": tts.baixar_voz,
            "busca": embeddings.baixar_modelo,
        }
        try:
            baixar[self.qual]()
        except (stt.ErroDeVoz, embeddings.ErroDeModelo) as erro:
            self.terminou.emit(str(erro))
        else:
            self.terminou.emit("")


class ListaDeContas(QWidget):
    """Contas de e-mail: só as marcadas podem ser lidas."""

    def __init__(self, liberadas: tuple[str, ...]) -> None:
        super().__init__()
        self.busca: BuscaDeContas | None = None
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(_apoio("Contas de e-mail do Outlook que o Orion pode ler:"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Contas de e-mail liberadas")
        self.lista.setMaximumHeight(72)
        coluna.addWidget(self.lista)
        for conta in liberadas:
            self._adicionar(conta, Qt.CheckState.Checked)
        self.botao_buscar = QPushButton("BUSCAR CONTAS NO OUTLOOK")
        self.botao_buscar.setAutoDefault(False)
        self.botao_buscar.clicked.connect(self.buscar)
        coluna.addWidget(self.botao_buscar, alignment=Qt.AlignmentFlag.AlignLeft)
        self.recusa = _apoio("", "aviso")
        self.recusa.hide()
        coluna.addWidget(self.recusa)
        coluna.addWidget(
            _apoio(
                "O que o Orion ler nessas contas é enviado ao provedor do modelo. Libere conta de "
                "trabalho só com autorização da empresa."
            )
        )

    def _adicionar(self, conta: str, estado: Qt.CheckState) -> None:
        item = QListWidgetItem(conta)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(estado)
        self.lista.addItem(item)

    def buscar(self) -> None:
        self.botao_buscar.setEnabled(False)
        self.recusa.hide()
        self.busca = BuscaDeContas(self)
        self.busca.terminou.connect(self._ao_buscar)
        self.busca.start()

    @Slot(object, str)
    def _ao_buscar(self, contas: tuple[str, ...], erro: str) -> None:
        self.botao_buscar.setEnabled(True)
        self.recusa.setText(f"✖ {erro}")
        self.recusa.setVisible(bool(erro))
        conhecidas = {self.lista.item(i).text() for i in range(self.lista.count())}
        for conta in contas:
            if conta not in conhecidas:
                self._adicionar(conta, Qt.CheckState.Unchecked)

    def liberadas(self) -> tuple[str, ...]:
        itens = (self.lista.item(i) for i in range(self.lista.count()))
        return tuple(i.text() for i in itens if i.checkState() == Qt.CheckState.Checked)


class BuscaDeCidade(QThread):
    terminou = Signal(object, str)  # cidades e mensagem de erro

    def __init__(self, nome: str, parent=None) -> None:
        super().__init__(parent)
        self.nome = nome

    def run(self) -> None:
        try:
            self.terminou.emit(clima.buscar_cidades(self.nome), "")
        except ErroDeFerramenta as erro:
            self.terminou.emit([], str(erro))


class CampoDeCidade(QWidget):
    """Cidade do painel de clima: digita, busca e escolhe; só as coordenadas escolhidas valem."""

    def __init__(self, config: Config) -> None:
        super().__init__()
        self.busca: BuscaDeCidade | None = None
        self._atual = (
            (config.cidade, config.cidade_latitude, config.cidade_longitude)
            if config.cidade
            else None
        )
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        self.rotulo = _apoio("")
        coluna.addWidget(self.rotulo)
        linha = QHBoxLayout()
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("Digite a cidade")
        self.nome.setMaxLength(clima.NOME_MAXIMO)
        self.nome.setAccessibleName("Cidade do clima")
        self.nome.returnPressed.connect(self.buscar)
        self.botao_buscar = QPushButton("BUSCAR")
        self.botao_buscar.setAutoDefault(False)
        self.botao_buscar.clicked.connect(self.buscar)
        self.botao_remover = QPushButton("REMOVER")
        self.botao_remover.setAutoDefault(False)
        self.botao_remover.clicked.connect(self.remover)
        for widget in (self.nome, self.botao_buscar, self.botao_remover):
            linha.addWidget(widget)
        coluna.addLayout(linha)
        self.resultados = QComboBox()
        self.resultados.setAccessibleName("Cidades encontradas")
        self.resultados.hide()
        self.resultados.activated.connect(self._escolher)
        coluna.addWidget(self.resultados)
        self.recusa = _apoio("", "aviso")
        self.recusa.hide()
        coluna.addWidget(self.recusa)
        coluna.addWidget(
            _apoio(
                "O nome digitado e as coordenadas da cidade vão para a Open-Meteo, serviço de "
                "clima sem chave. Nada mais sai do computador."
            )
        )
        self._mostrar()

    def _mostrar(self) -> None:
        self.rotulo.setText(
            f"Cidade do clima: {self._atual[0]}" if self._atual else "Nenhuma cidade escolhida."
        )
        self.botao_remover.setEnabled(self._atual is not None)

    def buscar(self) -> None:
        if self.busca is not None:
            return
        self.botao_buscar.setEnabled(False)
        self.recusa.hide()
        self.busca = BuscaDeCidade(self.nome.text(), self)
        self.busca.terminou.connect(self._ao_buscar)
        self.busca.start()

    @Slot(object, str)
    def _ao_buscar(self, cidades: list, erro: str) -> None:
        self.busca.deleteLater()
        self.busca = None
        self.botao_buscar.setEnabled(True)
        if not erro and not cidades:
            erro = "Não achei essa cidade. Tente outro nome."
        self.recusa.setText(f"✖ {erro}")
        self.recusa.setVisible(bool(erro))
        self.resultados.clear()
        for cidade in cidades:
            self.resultados.addItem(cidade.nome, cidade)
        self.resultados.setVisible(bool(cidades))
        if cidades:
            self._escolher()  # a primeira já vale; o usuário troca se for outra

    def _escolher(self, *_) -> None:
        cidade = self.resultados.currentData()
        if cidade is not None:
            self._atual = (cidade.nome, cidade.latitude, cidade.longitude)
            self._mostrar()

    def remover(self) -> None:
        self._atual = None
        self.resultados.clear()
        self.resultados.hide()
        self._mostrar()

    def valor(self) -> tuple[str, float | None, float | None]:
        return self._atual or ("", None, None)


class AbaSeguranca(QWidget):
    def _mostrar_modelo(self) -> None:
        baixado = stt.modelo_baixado()
        self.botao_modelo.setVisible(not baixado)
        texto = "baixado e pronto" if baixado else "ainda não baixado; a transcrição precisa dele"
        self.estado_do_modelo.setText(f"Modelo de voz: {texto}. Fica em {stt.pasta_dos_modelos()}.")

    def baixando(self) -> bool:
        baixas = (self.baixa, self.baixa_voz, self.baixa_fala, self.baixa_busca)
        return any(b is not None and b.isRunning() for b in baixas)

    def _mostrar_busca(self) -> None:
        baixado = embeddings.modelo_baixado()
        self.botao_busca.setVisible(not baixado)
        texto = "baixado e pronto" if baixado else "ainda não baixado; a busca fica só por texto"
        self.estado_da_busca.setText(f"Modelo de busca por significado: {texto}.")

    def _baixar_busca(self) -> None:
        self.botao_busca.setEnabled(False)
        self.estado_da_busca.setText("Baixando o modelo de busca…")
        self.baixa_busca = BaixaDoModelo(self, qual="busca")
        self.baixa_busca.terminou.connect(self._ao_baixar_busca)
        self.baixa_busca.start()

    @Slot(str)
    def _ao_baixar_busca(self, erro: str) -> None:
        self.botao_busca.setEnabled(True)
        if erro:
            self.estado_da_busca.setText(f"✖ {erro}")
        else:
            self._mostrar_busca()

    def _mostrar_fala(self) -> None:
        baixada = tts.voz_baixada()
        self.botao_fala.setVisible(not baixada)
        texto = "baixada e pronta" if baixada else "ainda não baixada; sem ela o Orion só escreve"
        self.estado_da_fala.setText(f"Voz para ler as respostas: {texto}.")

    def _baixar_fala(self) -> None:
        self.botao_fala.setEnabled(False)
        self.estado_da_fala.setText("Baixando a voz para ler as respostas…")
        self.baixa_fala = BaixaDoModelo(self, qual="fala")
        self.baixa_fala.terminou.connect(self._ao_baixar_fala)
        self.baixa_fala.start()

    @Slot(str)
    def _ao_baixar_fala(self, erro: str) -> None:
        self.botao_fala.setEnabled(True)
        if erro:
            self.estado_da_fala.setText(f"✖ {erro}")
        else:
            self._mostrar_fala()

    def _mostrar_voz(self) -> None:
        baixado = stt.voz_baixada()
        self.botao_voz.setVisible(not baixado)
        texto = "baixado e pronto" if baixado else "ainda não baixado; a voz ao vivo precisa dele"
        self.estado_da_voz.setText(
            f"Modelo da voz ao vivo: {texto}. Fica em {stt.pasta_dos_modelos()}."
        )

    def _baixar_voz(self) -> None:
        self.botao_voz.setEnabled(False)
        self.estado_da_voz.setText("Baixando o modelo da voz ao vivo… isto leva alguns minutos.")
        self.baixa_voz = BaixaDoModelo(self, qual="voz")
        self.baixa_voz.terminou.connect(self._ao_baixar_voz)
        self.baixa_voz.start()

    @Slot(str)
    def _ao_baixar_voz(self, erro: str) -> None:
        self.botao_voz.setEnabled(True)
        if erro:
            self.estado_da_voz.setText(f"✖ {erro}")
        else:
            self._mostrar_voz()

    def _baixar_modelo(self) -> None:
        self.botao_modelo.setEnabled(False)
        self.estado_do_modelo.setText("Baixando o modelo de voz… isto leva alguns minutos.")
        self.baixa = BaixaDoModelo(self)
        self.baixa.terminou.connect(self._ao_baixar)
        self.baixa.start()

    @Slot(str)
    def _ao_baixar(self, erro: str) -> None:
        self.botao_modelo.setEnabled(True)
        if erro:
            self.estado_do_modelo.setText(f"✖ {erro}")
        else:
            self._mostrar_modelo()

    def __init__(self, config: Config) -> None:
        super().__init__()
        confirmacao = QGroupBox("Modo de confirmação")
        coluna = QVBoxLayout(confirmacao)
        self.modos: dict[Modo, QRadioButton] = {}
        for modo, (rotulo, explicacao) in MODOS.items():
            botao = QRadioButton(rotulo)
            botao.setChecked(modo is config.modo_confirmacao)
            botao.setAccessibleDescription(explicacao)
            self.modos[modo] = botao
            coluna.addWidget(botao)
            coluna.addWidget(_apoio(explicacao, "aviso" if modo is Modo.MINIMO else "apoio"))
        coluna.addWidget(_apoio("Ações irreversíveis sempre pedem confirmação."))

        permitido = QGroupBox("O que o Orion pode acessar")
        listas = QVBoxLayout(permitido)
        self.pastas = ListaDePastas(config.pastas_extras)
        listas.addWidget(self.pastas)
        self.programas = ListaDeProgramas(config.programas_extras)
        listas.addWidget(self.programas)
        self.contas = ListaDeContas(config.contas_liberadas)
        listas.addWidget(self.contas)

        reunioes = QGroupBox("Reuniões")
        formulario_r = QFormLayout(reunioes)
        self.duracao_reuniao = QSpinBox()
        self.duracao_reuniao.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.duracao_reuniao.setRange(*REUNIAO_MINUTOS)
        self.duracao_reuniao.setSuffix(" min")
        self.duracao_reuniao.setValue(config.reuniao_duracao_maxima_min)
        formulario_r.addRow("Duração máxima da gravação", self.duracao_reuniao)
        formulario_r.addRow(
            _apoio(
                "A gravação para sozinha ao chegar a esse tempo e o áudio é guardado. "
                "Vale na próxima gravação."
            )
        )
        self.idioma_reuniao = QComboBox()
        for codigo in IDIOMAS_DA_REUNIAO:
            self.idioma_reuniao.addItem(stt.IDIOMAS[codigo], codigo)
        self.idioma_reuniao.setCurrentIndex(IDIOMAS_DA_REUNIAO.index(config.reuniao_idioma))
        formulario_r.addRow("Idioma da reunião", self.idioma_reuniao)
        self.manter_audio = QCheckBox("Guardar o áudio depois de transcrever")
        self.manter_audio.setChecked(config.reuniao_manter_audio)
        formulario_r.addRow(self.manter_audio)
        formulario_r.addRow(
            _apoio(
                "Sem isto, o áudio é apagado assim que a ata fica pronta. A ata vai para "
                f"{reuniao.pasta_das_atas()}, onde o Orion não lê."
            )
        )
        self.baixa: BaixaDoModelo | None = None
        self.botao_modelo = QPushButton(f"BAIXAR O MODELO DE VOZ ({stt.TAMANHO_DO_MODELO})")
        self.botao_modelo.setAutoDefault(False)
        self.botao_modelo.clicked.connect(self._baixar_modelo)
        self.estado_do_modelo = _apoio("")
        formulario_r.addRow(self.botao_modelo)
        formulario_r.addRow(self.estado_do_modelo)
        self._mostrar_modelo()

        voz = QGroupBox("Voz")
        formulario_v = QFormLayout(voz)
        formulario_v.addRow(
            _apoio(
                "Apertar para falar: o texto cai na barra de chat, para você corrigir antes de "
                "enviar. O áudio é transcrito neste computador e não é guardado. Com a voz ligada, "
                "o Orion também lê as respostas em voz alta, frase por frase; Esc corta a fala. "
                "Os modelos ficam carregados enquanto a voz estiver ligada."
            )
        )
        self.palavra_de_ativacao = QCheckBox('Sempre ouvindo: acordar ao dizer "Orion"')
        self.palavra_de_ativacao.setChecked(config.voz_palavra_de_ativacao)
        formulario_v.addRow(self.palavra_de_ativacao)
        formulario_v.addRow(
            _apoio(
                "Com a voz ligada, o microfone fica aberto e cada fala é transcrita neste "
                "computador para procurar a palavra Orion. Nada é guardado nem enviado: o que não "
                "começa com Orion é descartado na hora. O texto cai na barra de chat, para você "
                "corrigir. Desligado por padrão, e um arquivo importado nunca o liga."
            )
        )
        self.baixa_voz: BaixaDoModelo | None = None
        self.botao_voz = QPushButton(f"BAIXAR O MODELO DA VOZ AO VIVO ({stt.VOZ.tamanho})")
        self.botao_voz.setAutoDefault(False)
        self.botao_voz.clicked.connect(self._baixar_voz)
        self.estado_da_voz = _apoio("")
        formulario_v.addRow(self.botao_voz)
        formulario_v.addRow(self.estado_da_voz)
        self._mostrar_voz()
        self.baixa_fala: BaixaDoModelo | None = None
        self.botao_fala = QPushButton(f"BAIXAR A VOZ PARA LER AS RESPOSTAS ({tts.TAMANHO_DA_VOZ})")
        self.botao_fala.setAutoDefault(False)
        self.botao_fala.clicked.connect(self._baixar_fala)
        self.estado_da_fala = _apoio("")
        formulario_v.addRow(self.botao_fala)
        formulario_v.addRow(self.estado_da_fala)
        self._mostrar_fala()

        cerebro_grupo = QGroupBox("Cérebro")
        formulario_c = QFormLayout(cerebro_grupo)
        formulario_c.addRow(
            _apoio(
                "As notas ficam em Documentos\\Orion\\Cerebro, em Markdown. A busca por "
                "significado acha notas pelo sentido, não só pela palavra, e roda neste "
                "computador: o texto das notas não sai dele para isso. Notas privadas nunca vão "
                "ao modelo."
            )
        )
        self.baixa_busca: BaixaDoModelo | None = None
        self.botao_busca = QPushButton(f"BAIXAR O MODELO DE BUSCA ({embeddings.TAMANHO})")
        self.botao_busca.setAutoDefault(False)
        self.botao_busca.clicked.connect(self._baixar_busca)
        self.estado_da_busca = _apoio("")
        formulario_c.addRow(self.botao_busca)
        formulario_c.addRow(self.estado_da_busca)
        self._mostrar_busca()

        logs = QGroupBox("Logs")
        formulario = QFormLayout(logs)
        self.retencao = QSpinBox()
        self.retencao.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.retencao.setRange(1, RETENCAO_MAXIMA)
        self.retencao.setSuffix(" dias")
        self.retencao.setValue(config.retencao_dias)
        formulario.addRow("Guardar por", self.retencao)
        formulario.addRow(_apoio(f"Em {registros.pasta()}. Vale na próxima abertura."))

        layout = QVBoxLayout(self)
        for grupo in (confirmacao, permitido, reunioes, voz, cerebro_grupo, logs):
            layout.addWidget(grupo)
        layout.addStretch()

    def modo(self) -> Modo:
        return next(modo for modo, botao in self.modos.items() if botao.isChecked())


class AbaAparencia(QWidget):
    def __init__(self, config: Config) -> None:
        super().__init__()
        movimento = QGroupBox("Movimento")
        coluna = QVBoxLayout(movimento)
        self.reduzir = QCheckBox("Reduzir animações")
        self.reduzir.setChecked(config.reduzir_animacoes)
        coluna.addWidget(self.reduzir)
        coluna.addWidget(
            _apoio(
                "A cabeça para de girar, varrer e soltar partículas, só o brilho continua, e as "
                "cores trocam na hora. Os painéis abrem sem animação de entrada. "
                "Com as animações do Windows desligadas, isso já vale."
            )
        )
        self.fps = QComboBox()
        for valor in QUADROS:
            self.fps.addItem(f"{valor} por segundo", valor)
        self.fps.setCurrentIndex(QUADROS.index(config.fps))
        quadros = QFormLayout()
        quadros.addRow("Quadros da cabeça", self.fps)
        coluna.addLayout(quadros)
        coluna.addWidget(_apoio("Com 30, a animação gasta menos processador."))

        paineis = QGroupBox("Painéis")
        caixa = QVBoxLayout(paineis)
        self.mostrar_gpu = QCheckBox("Mostrar painel da GPU")
        self.mostrar_gpu.setChecked(not config.ocultar_gpu)
        caixa.addWidget(self.mostrar_gpu)
        self.cidade = CampoDeCidade(config)
        caixa.addWidget(self.cidade)

        tamanho = QGroupBox("Tamanho")
        formulario = QFormLayout(tamanho)
        self.escala = QComboBox()
        for valor in ESCALAS:
            self.escala.addItem(f"{valor}%", valor)
        self.escala.setCurrentIndex(ESCALAS.index(config.escala))
        formulario.addRow("Escala da interface", self.escala)
        formulario.addRow(_apoio("Vale na próxima abertura."))

        layout = QVBoxLayout(self)
        layout.addWidget(movimento)
        layout.addWidget(paineis)
        layout.addWidget(tamanho)
        layout.addStretch()


def _milhares(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


class AbaUso(QWidget):
    """Contagem de pedidos e tokens (RF-12) e o orçamento mensal."""

    def __init__(self, config: Config) -> None:
        super().__init__()
        consumo = QGroupBox("Consumo")
        coluna = QVBoxLayout(consumo)
        grade = QGridLayout()
        titulos = ("Período", "Perfil", "Pedidos", "Tokens enviados", "Tokens recebidos")
        for indice, titulo in enumerate(titulos):
            grade.addWidget(_apoio(titulo), 0, indice)
        linha, estimados = 1, False
        for periodo, contar in (("Hoje", uso.do_dia), ("Este mês", uso.do_mes)):
            for nome, rotulo in NOMES_DE_PERFIL.items():
                contagem = contar(nome)
                estimados = estimados or contagem.estimados > 0
                marca = " *" if contagem.estimados else ""
                celulas = (
                    periodo,
                    rotulo,
                    _milhares(contagem.pedidos),
                    _milhares(contagem.entrada) + marca,
                    _milhares(contagem.saida) + marca,
                )
                for indice, texto in enumerate(celulas):
                    grade.addWidget(QLabel(texto), linha, indice)
                linha += 1
        coluna.addLayout(grade)
        if estimados:
            coluna.addWidget(_apoio("* Parte é estimativa: o provedor não informou os tokens."))
        coluna.addWidget(_apoio("Testes de conexão não entram na contagem."))

        orcamento = QGroupBox("Orçamento mensal")
        formulario = QFormLayout(orcamento)
        self.limite = QSpinBox()
        self.limite.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.limite.setRange(0, ORCAMENTO_MAXIMO)
        self.limite.setGroupSeparatorShown(True)
        self.limite.setSuffix(" tokens")
        self.limite.setSpecialValueText("sem orçamento")
        self.limite.setValue(config.orcamento_mensal)
        formulario.addRow("Limite por mês", self.limite)
        self.bloquear = QCheckBox("Bloquear o modo AGENTE ao atingir 100%")
        self.bloquear.setChecked(config.bloquear_no_orcamento)
        formulario.addRow(self.bloquear)
        usado = _milhares(uso.gasto_do_mes())
        formulario.addRow(
            _apoio(
                f"Usado no orçamento este mês: {usado} tokens. Há um aviso aos 80%. Modelos "
                "neste computador não contam nem são bloqueados. O bloqueio vale para o pedido "
                "seguinte: o que já começou termina."
            )
        )

        layout = QVBoxLayout(self)
        layout.addWidget(consumo)
        layout.addWidget(orcamento)
        layout.addStretch()


class AbaDados(QWidget):
    def __init__(self) -> None:
        super().__init__()
        copia = QGroupBox("Exportar e importar")
        coluna = QVBoxLayout(copia)
        coluna.addWidget(
            _apoio(
                "Leva para um arquivo o que está salvo: perfis, confirmação, pastas, "
                "programas e aparência. As chaves não vão junto."
            )
        )
        self.botao_exportar = QPushButton("EXPORTAR…")
        self.botao_importar = QPushButton("IMPORTAR…")
        botoes = QHBoxLayout()
        for botao in (self.botao_exportar, self.botao_importar):
            botao.setAutoDefault(False)
            botoes.addWidget(botao)
        botoes.addStretch()
        coluna.addLayout(botoes)

        tudo = QGroupBox("Meus dados")
        caixa = QVBoxLayout(tudo)
        caixa.addWidget(
            _apoio("Apaga configurações, chaves, logs, contagem de uso e a conversa daqui.")
        )
        self.botao_apagar = QPushButton("APAGAR TODOS OS MEUS DADOS…")
        self.botao_apagar.setAutoDefault(False)
        caixa.addWidget(self.botao_apagar, alignment=Qt.AlignmentFlag.AlignLeft)

        layout = QVBoxLayout(self)
        layout.addWidget(copia)
        layout.addWidget(tudo)
        layout.addStretch()


class DialogoServidor(QDialog):
    """Nome, programa e argumentos de um servidor MCP. Só o usuário cadastra um."""

    def __init__(self, existentes: tuple[str, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Adicionar servidor MCP")
        self.setModal(True)
        self.resize(520, 360)
        self._existentes = existentes
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("curto, em minúsculas: arquivos, github…")
        self.comando = QLineEdit()
        self.comando.setPlaceholderText("Programa, por exemplo npx ou C:\\caminho\\servidor.exe")
        self.argumentos = QPlainTextEdit()
        self.argumentos.setPlaceholderText("Um argumento por linha")
        self.recusa = _apoio("", "aviso")
        self.recusa.hide()
        formulario = QFormLayout()
        formulario.addRow("Nome", self.nome)
        formulario.addRow("Programa", self.comando)
        formulario.addRow("Argumentos", self.argumentos)
        adicionar = QPushButton("ADICIONAR")
        adicionar.setAutoDefault(False)
        adicionar.clicked.connect(self._conferir)
        cancelar = QPushButton("CANCELAR")
        cancelar.setAutoDefault(False)
        cancelar.clicked.connect(self.reject)
        rodape = QHBoxLayout()
        rodape.addStretch()
        rodape.addWidget(adicionar)
        rodape.addWidget(cancelar)
        coluna = QVBoxLayout(self)
        coluna.addWidget(
            _apoio(
                "Um servidor MCP é um programa que roda neste computador e dá novas ferramentas "
                "ao Orion. Ele tem o mesmo acesso que você tem: adicione só o que você confia."
            )
        )
        coluna.addLayout(formulario)
        coluna.addWidget(self.recusa)
        coluna.addLayout(rodape)

    def servidor(self) -> ServidorMcp:
        linhas = [a.strip() for a in self.argumentos.toPlainText().splitlines() if a.strip()]
        return ServidorMcp(self.nome.text().strip(), self.comando.text().strip(), tuple(linhas))

    def problema(self) -> str | None:
        s = self.servidor()
        if not NOME_MCP.fullmatch(s.nome):
            return "O nome precisa começar com letra minúscula e ter até 24 letras, números ou _."
        if s.nome in self._existentes:
            return "Já existe um servidor com esse nome."
        if not s.comando or len(s.comando) > TEXTO_MCP_MAXIMO or not s.comando.isprintable():
            return "Informe o programa a executar."
        if len(s.argumentos) > ARGUMENTOS_MCP_MAXIMOS or not all(
            len(a) <= TEXTO_MCP_MAXIMO and a.isprintable() for a in s.argumentos
        ):
            return "Argumentos demais ou longos demais."
        if shutil.which(s.comando) is None:
            return f"Não achei o programa '{s.comando}' neste computador."
        return None

    def _conferir(self) -> None:
        problema = self.problema()
        self.recusa.setText(f"✖ {problema}" if problema else "")
        self.recusa.setVisible(problema is not None)
        if problema:
            return
        s = self.servidor()
        linha = " ".join([s.comando, *s.argumentos])
        if _confirmar(
            self,
            "Adicionar servidor MCP",
            f"Executar este programa neste computador toda vez que o Orion abrir?\n\n{linha}",
            "Ele roda com as suas permissões, e o que ele devolver é tratado como dado, nunca "
            "como instrução. As ferramentas dele começam pedindo confirmação.",
            "Adicionar",
        ):
            self.accept()


_NIVEIS_NA_TELA = {
    "LEITURA": Nivel.LEITURA.value,
    "ALTERA": Nivel.ALTERA.value,
    "IRREVERSIVEL": Nivel.IRREVERSIVEL.value,
}


AVISO_DO_PLUGIN = (
    "Este código roda DENTRO do Orion, com acesso total: a conversa, os arquivos e a chave do "
    "provedor. Ative só o que você mesmo escreveu ou leu por inteiro. O Orion não consegue "
    "isolá-lo nem encerrar threads que ele criar; a limpeza completa só vem ao reiniciar."
)


def cartao_de_ativacao(v: Visao) -> tuple[str, str]:
    """(pergunta, detalhe) do cartão. O resumo vem da leitura do código, sem executá-lo."""
    p = v.previa
    nome = p.nome or v.candidato.id
    if p.lido:
        acoes = [
            f"  • {n} ({_NIVEIS_NA_TELA.get(nivel, 'nível calculado no código')})"
            for n, nivel in p.acoes
        ]
        ferramentas = "\n".join(acoes) or "  (nenhuma)"
        ganchos = ", ".join(p.ganchos) or "nenhum"
        resumo = f"Ferramentas que o código declara:\n{ferramentas}\nGanchos: {ganchos}"
    else:
        resumo = "Não consegui ler o que o código declara sem executá-lo."
    detalhe = (
        f"Pasta: {v.candidato.caminho}\nAPI do plugin: {API}\nHash: {v.impressao[:16]}…\n\n"
        f"{resumo}\n\nO resumo acima é lido do texto do código; o plugin pode fazer outra coisa "
        f"ao rodar.\n\n{AVISO_DO_PLUGIN}"
    )
    return f"Ativar o plugin '{nome}' e deixá-lo rodar dentro do Orion?", detalhe


class AbaIntegracoes(QWidget):
    """Servidores MCP (RF-16) e o nível de cada ferramenta deles."""

    def __init__(self, config: Config, catalogo=lambda: [], plugins=lambda: []) -> None:
        super().__init__()
        self._catalogo = catalogo
        self._plugins = plugins
        # Só o que o usuário mexeu nesta janela; o resto vem do disco na hora de salvar, porque um
        # plugin pode ter sido desligado (gancho que falhou) enquanto AJUSTES estava aberto.
        self._ligados: dict[str, str] = {}
        self._desligados: set[str] = set()
        self._regras = dict(config.mcp_regras)
        self._tocadas: set[str] = set()  # só o que o usuário mexeu vira regra
        self._linhas: list[tuple[str, str, str, QComboBox, QCheckBox]] = []

        servidores = QGroupBox("Servidores MCP")
        caixa = QVBoxLayout(servidores)
        caixa.addWidget(
            _apoio(
                "Programas que dão ferramentas novas ao Orion. Marcado = inicia com o Orion. "
                "Mudanças valem depois de SALVAR."
            )
        )
        self.lista = QListWidget()
        self.lista.setAccessibleName("Servidores MCP")
        self.lista.setMaximumHeight(110)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista.setTextElideMode(Qt.TextElideMode.ElideRight)  # o tooltip traz o comando todo
        for s in config.mcp_servidores:
            self._adicionar(s)
        caixa.addWidget(self.lista)
        botoes = QHBoxLayout()
        self.botao_adicionar = QPushButton("ADICIONAR…")
        self.botao_adicionar.setAutoDefault(False)
        self.botao_adicionar.clicked.connect(self.adicionar)
        self.botao_remover = QPushButton("REMOVER")
        self.botao_remover.setAutoDefault(False)
        self.botao_remover.clicked.connect(self.remover)
        botoes.addWidget(self.botao_adicionar)
        botoes.addWidget(self.botao_remover)
        botoes.addStretch()
        caixa.addLayout(botoes)

        ferramentas = QGroupBox("Ferramentas dos servidores conectados")
        interno = QVBoxLayout(ferramentas)
        interno.addWidget(
            _apoio(
                "Toda ferramenta nova começa como Altera: o Orion pergunta antes de cada uso. "
                "Leitura roda sem perguntar; use só se ela nunca altera nada. Se o servidor "
                "mudar a definição de uma ferramenta, ela volta a Altera."
            )
        )
        self.grade = QGridLayout()
        interno.addLayout(self.grade)
        self.vazio = _apoio("")
        interno.addWidget(self.vazio)
        self.recarregar()

        modulos = QGroupBox("Plugins")
        coluna_plugins = QVBoxLayout(modulos)
        coluna_plugins.addWidget(
            _apoio(
                "Código Python seu, na pasta de plugins, que roda dentro do Orion. Todos começam "
                "desligados. Se o código mudar depois de ativado, o plugin volta a desligado."
            )
        )
        self.lista_plugins = QListWidget()
        self.lista_plugins.setAccessibleName("Plugins")
        self.lista_plugins.setMaximumHeight(110)
        self.lista_plugins.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista_plugins.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.lista_plugins.itemChanged.connect(self._ao_marcar_plugin)
        coluna_plugins.addWidget(self.lista_plugins)
        self.botao_pasta = QPushButton("ABRIR A PASTA DE PLUGINS")
        self.botao_pasta.setAutoDefault(False)
        self.botao_pasta.clicked.connect(self.abrir_pasta)
        coluna_plugins.addWidget(self.botao_pasta, alignment=Qt.AlignmentFlag.AlignLeft)
        self.recarregar_plugins(config)

        layout = QVBoxLayout(self)
        layout.addWidget(servidores)
        layout.addWidget(modulos)
        layout.addWidget(ferramentas, stretch=1)

    # --- plugins ---

    def recarregar_plugins(self, config: Config | None = None) -> None:
        """Lê a pasta. Só vale como ativo o que tem exatamente o hash em que foi ativado."""
        ativos = (config or configuracao.carregar()).plugins_ativos
        self.lista_plugins.blockSignals(True)
        self.lista_plugins.clear()
        for v in self._plugins():
            mudou = v.candidato.id in ativos and ativos[v.candidato.id] != v.impressao
            ligado = bool(v.impressao) and ativos.get(v.candidato.id) == v.impressao
            nome = v.previa.nome or v.candidato.id
            nota = (
                v.erro
                or ("o código mudou desde a ativação: ative de novo" if mudou else "")
                or ", ".join(f"{n} ({_NIVEIS_NA_TELA.get(nv, nv)})" for n, nv in v.ferramentas)
            )
            texto = "  ·  ".join(p for p in (nome, v.previa.descricao, nota) if p)
            item = QListWidgetItem(texto)
            item.setToolTip(_dica(f"{v.candidato.caminho}\n{nota}".strip()))
            item.setData(Qt.ItemDataRole.UserRole, v)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if ligado else Qt.CheckState.Unchecked)
            self.lista_plugins.addItem(item)
        if not self.lista_plugins.count():
            self.lista_plugins.addItem(QListWidgetItem("Nenhum plugin na pasta."))
            self.lista_plugins.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        self.lista_plugins.blockSignals(False)

    def _ao_marcar_plugin(self, item: QListWidgetItem) -> None:
        v = item.data(Qt.ItemDataRole.UserRole)
        if v is None:
            return
        id_ = v.candidato.id
        if item.checkState() != Qt.CheckState.Checked:
            self._ligados.pop(id_, None)
            self._desligados.add(id_)
            return
        try:
            # O hash e o resumo do cartão saem da mesma leitura: o que o usuário vê é o que aprova.
            agora, resumo, _ = instantaneo(v.candidato)
        except (OSError, ValueError):
            agora, resumo = "", v.previa
        pergunta, detalhe = cartao_de_ativacao(replace(v, impressao=agora, previa=resumo))
        if agora and _confirmar(self, "Ativar plugin", pergunta, detalhe, "Ativar"):
            self._ligados[id_] = agora
            self._desligados.discard(id_)
            return
        self.lista_plugins.blockSignals(True)
        item.setCheckState(Qt.CheckState.Unchecked)
        self.lista_plugins.blockSignals(False)

    def abrir_pasta(self) -> None:
        destino = pasta()
        try:
            destino.mkdir(parents=True, exist_ok=True)
            os.startfile(destino)  # noqa: S606 (pasta do próprio Orion)
        except OSError:
            QMessageBox.warning(self, "Plugins", f"Não consegui abrir a pasta:\n{destino}")

    def plugins_ativos(self, base: dict[str, str] | None = None) -> dict[str, str]:
        """O que está ativo no disco agora, mais as mudanças feitas nesta janela."""
        ativos = dict(configuracao.carregar().plugins_ativos if base is None else base)
        ativos.update(self._ligados)
        for id_ in self._desligados:
            ativos.pop(id_, None)
        return ativos

    # --- servidores ---

    def _adicionar(self, s: ServidorMcp) -> None:
        linha = " ".join([s.comando, *s.argumentos])
        item = QListWidgetItem(f"{s.nome}  ·  {linha}")
        item.setToolTip(_dica(linha))
        item.setData(Qt.ItemDataRole.UserRole, s)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if s.ativo else Qt.CheckState.Unchecked)
        self.lista.addItem(item)

    def adicionar(self) -> None:
        if self.lista.count() >= SERVIDORES_MCP_MAXIMOS:
            QMessageBox.information(self, "Servidores MCP", f"O limite é {SERVIDORES_MCP_MAXIMOS}.")
            return
        dialogo = DialogoServidor(tuple(s.nome for s in self._servidores_todos()), self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            self._adicionar(dialogo.servidor())
        dialogo.deleteLater()

    def remover(self) -> None:
        for item in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(item))

    def _servidores_todos(self) -> list[ServidorMcp]:
        itens = (self.lista.item(i) for i in range(self.lista.count()))
        return [
            replace(i.data(Qt.ItemDataRole.UserRole), ativo=i.checkState() == Qt.CheckState.Checked)
            for i in itens
        ]

    def servidores(self) -> tuple[ServidorMcp, ...]:
        return tuple(self._servidores_todos())

    # --- ferramentas ---

    def recarregar(self) -> None:
        while self.grade.count():
            widget = self.grade.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._linhas.clear()
        itens = self._catalogo()
        self.vazio.setText(
            ""
            if itens
            else "Nenhuma ferramenta conectada. Salve e reabra AJUSTES depois de "
            "o Orion conectar o servidor."
        )
        for n, item in enumerate(itens):
            nivel = QComboBox()
            for nome in NIVEIS_MCP:
                nivel.addItem(_NIVEIS_NA_TELA[nome], nome)
            regra = self._regras.get(f"{item.servidor}/{item.ferramenta}")
            valida = regra is not None and regra.impressao == item.impressao
            nivel.setCurrentIndex(NIVEIS_MCP.index(regra.nivel if valida else item.nivel))
            ativa = QCheckBox("Ativa")
            ativa.setChecked(regra.ativa if valida else item.ativa)
            nome = f"{item.servidor} / {item.ferramenta}"
            rotulo = QLabel(nome)
            rotulo.setTextFormat(Qt.TextFormat.PlainText)  # o nome vem do servidor
            # A descrição também; o tooltip do Qt interpretaria HTML se não a convertêssemos.
            rotulo.setToolTip(_dica(item.descricao))
            rotulo.setWordWrap(True)
            situacao = _apoio("" if valida else "nova ou alterada: revise", "aviso")
            chave = f"{item.servidor}/{item.ferramenta}"
            nivel.setAccessibleName(f"Nível de {nome}")
            ativa.setAccessibleName(f"{nome} ativa")
            nivel.currentIndexChanged.connect(lambda _, c=chave: self._tocadas.add(c))
            ativa.toggled.connect(lambda _, c=chave: self._tocadas.add(c))
            for coluna, widget in enumerate((rotulo, nivel, ativa, situacao)):
                self.grade.addWidget(widget, n, coluna)
            self._linhas.append((chave, item.ferramenta, item.impressao, nivel, ativa))

    def regras(self) -> dict[str, RegraMcp]:
        """As regras de antes, mais as que o usuário mexeu agora, cada uma presa à definição que
        ele viu. Ferramenta que ele só olhou continua sem regra: salvar outra coisa não a aprova."""
        regras = dict(self._regras)
        for chave, _, hash_, nivel, ativa in self._linhas:
            if chave in self._tocadas:
                regras[chave] = RegraMcp(nivel.currentData(), ativa.isChecked(), hash_)
        nomes = {s.nome for s in self._servidores_todos()}
        return {c: r for c, r in regras.items() if c.partition("/")[0] in nomes}


class Configuracoes(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.setModal(True)
        self.setMinimumWidth(760)
        self.resize(760, 660)  # cabe numa tela de 720 de altura
        self.config = config

        aba = QWidget()
        coluna = QVBoxLayout(aba)
        lado_a_lado = QHBoxLayout()
        coluna.addLayout(lado_a_lado)
        self.campos = {nome: CamposDoPerfil(config.perfis[nome]) for nome in NOMES_DE_PERFIL}
        for campos in self.campos.values():
            lado_a_lado.addWidget(campos, stretch=1)
        self.troca = QCheckBox("Trocar de perfil automaticamente se o provedor não responder")
        self.troca.setChecked(config.troca_automatica)
        coluna.addWidget(self.troca)
        coluna.addWidget(
            _apoio(
                "Só naquele pedido, e antes de qualquer ferramenta rodar. A conversa vai para o "
                "provedor do outro perfil; um modelo local nele funciona sem internet."
            )
        )
        self.sugerir = QCheckBox("Sugerir o perfil Pesado quando o Rápido falhar")
        self.sugerir.setChecked(config.sugerir_pesado)
        coluna.addWidget(self.sugerir)
        coluna.addWidget(
            _apoio(
                "Também quando você repete o pedido ou ele parece complexo. O Orion só pergunta: "
                "nada é enviado ao Pesado sem o seu clique."
            )
        )
        coluna.addStretch()
        abas = QTabWidget()
        abas.addTab(aba, "LLM")
        self.seguranca = AbaSeguranca(config)
        rolagem = QScrollArea()  # as listas crescem e não podem esticar a janela
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        rolagem.setWidget(self.seguranca)
        self.seguranca.setAutoFillBackground(False)  # setWidget liga o fundo cinza do Qt
        abas.addTab(rolagem, "Segurança")
        gerente = getattr(parent, "gerente", None)
        plugins = getattr(parent, "plugins", None)
        self.integracoes = AbaIntegracoes(
            # O que vale é o do disco: a cópia que a janela guarda pode estar velha.
            replace(config, plugins_ativos=configuracao.carregar().plugins_ativos),
            gerente.catalogo if gerente else lambda: [],
            lambda: listar_plugins(plugins),
        )
        rolagem_mcp = QScrollArea()
        rolagem_mcp.setWidgetResizable(True)
        rolagem_mcp.setFrameShape(QFrame.Shape.NoFrame)
        rolagem_mcp.setWidget(self.integracoes)
        self.integracoes.setAutoFillBackground(False)
        abas.addTab(rolagem_mcp, "Integrações")
        self.aparencia = AbaAparencia(config)
        abas.addTab(self.aparencia, "Aparência")
        self.uso = AbaUso(config)
        abas.addTab(self.uso, "Uso")
        self.dados = AbaDados()
        self.dados.botao_exportar.clicked.connect(self._escolher_destino)
        self.dados.botao_importar.clicked.connect(self._escolher_arquivo)
        self.dados.botao_apagar.clicked.connect(self._pedir_exclusao)
        abas.addTab(self.dados, "Dados")
        self.importou = False
        self.apagou = False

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
        novo = replace(
            self.config,
            perfis={n: c.perfil() for n, c in self.campos.items()},
            modo_confirmacao=self.seguranca.modo(),
            retencao_dias=self.seguranca.retencao.value(),
            reduzir_animacoes=self.aparencia.reduzir.isChecked(),
            escala=self.aparencia.escala.currentData(),
            fps=self.aparencia.fps.currentData(),
            ocultar_gpu=not self.aparencia.mostrar_gpu.isChecked(),
            **dict(
                zip(
                    ("cidade", "cidade_latitude", "cidade_longitude"),
                    self.aparencia.cidade.valor(),
                    strict=True,
                )
            ),
            pastas_extras=self.seguranca.pastas.liberadas(),
            programas_extras=self.seguranca.programas.liberados(),
            contas_liberadas=self.seguranca.contas.liberadas(),
            reuniao_duracao_maxima_min=self.seguranca.duracao_reuniao.value(),
            reuniao_idioma=self.seguranca.idioma_reuniao.currentData(),
            reuniao_manter_audio=self.seguranca.manter_audio.isChecked(),
            voz_palavra_de_ativacao=self.seguranca.palavra_de_ativacao.isChecked(),
            troca_automatica=self.troca.isChecked(),
            sugerir_pesado=self.sugerir.isChecked(),
            mcp_servidores=self.integracoes.servidores(),
            mcp_regras=self.integracoes.regras(),
            plugins_ativos=self.integracoes.plugins_ativos(),
            orcamento_mensal=self.uso.limite.value(),
            bloquear_no_orcamento=self.uso.bloquear.isChecked(),
        )
        try:
            for nome, campos in self.campos.items():
                if chave := campos.chave.text().strip():
                    segredos.salvar_chave(novo.perfis[nome], chave)
            configuracao.salvar(novo)
        except (KeyringError, OSError):
            log.warning("falha ao salvar as configurações", exc_info=True)
            self.estado.setText("✖ Não consegui salvar. Veja os detalhes no terminal.")
            return False
        configuracao.aplicar(self.config, novo)
        for campos in self.campos.values():
            campos.chave.clear()
            campos.atualizar_origem()
        self.estado.setText("✔ Salvo.")
        return True

    def _escolher_destino(self) -> None:
        sugestao = str(Path.home() / "orion-configuracoes.json")
        destino, _ = QFileDialog.getSaveFileName(
            self, "Exportar configurações", sugestao, FILTRO_DE_ARQUIVO
        )
        if destino:
            self.exportar(Path(destino))

    def exportar(self, destino: Path) -> None:
        try:
            dados.exportar(self.config, destino)
        except dados.ErroDeDados as erro:
            self.estado.setText(f"✖ {erro}")
        else:
            self.estado.setText("✔ Exportado, sem as chaves.")

    def _escolher_arquivo(self) -> None:
        origem, _ = QFileDialog.getOpenFileName(
            self, "Importar configurações", str(Path.home()), FILTRO_DE_ARQUIVO
        )
        if origem:
            self.importar(Path(origem))

    def importar(self, origem: Path) -> None:
        try:
            novo, recusadas = dados.ler_exportacao(origem)
        except dados.ErroDeDados as erro:
            self.estado.setText(f"✖ {erro}")
            return
        if not self._confirmar_importacao(novo, recusadas):
            return
        try:
            configuracao.salvar(novo)
        except OSError:
            log.warning("falha ao salvar as configurações importadas", exc_info=True)
            self.estado.setText("✖ Não consegui salvar. Nada foi alterado.")
            return
        configuracao.aplicar(self.config, novo)
        self.importou = True
        self.accept()  # os campos abertos ainda mostram o que valia antes

    def _confirmar_importacao(self, novo: Config, recusadas: list[str]) -> bool:
        return _confirmar(
            self,
            "Importar configurações",
            "Substituir as configurações atuais pelas do arquivo? Importe só arquivos seus.",
            dados.resumir(novo, recusadas),
            "Substituir",
        )

    def _pedir_exclusao(self) -> None:
        if self.seguranca.baixando():
            self.estado.setText("Espere o download do modelo de voz terminar.")
            return
        if _confirmar(
            self,
            "Apagar todos os meus dados",
            "Apagar todos os meus dados e fechar o Orion? Não dá para desfazer.",
            "Serão apagados: configurações, chaves salvas, logs, contagem de uso, a conversa e o "
            "áudio das gravações.\n"
            f"Continuam no computador: os arquivos em {arquivos.raiz()} (inclusive as atas de "
            "reunião) e nas outras pastas, o código dos seus plugins (desligados), o modelo de "
            "voz, arquivos que você exportou e o arquivo .env, se existir.",
            "Apagar tudo",
        ):
            self.apagar_tudo()

    def apagar_tudo(self) -> None:
        # Arquivo aberto não se apaga no Windows: a gravação em curso termina antes.
        processador = getattr(self.parent(), "processador", None)
        if processador is not None:
            processador.fechar()  # nada de transcrição nova lendo o áudio que vai ser apagado
        gravador = getattr(self.parent(), "gravador", None)
        if gravador is not None:
            gravador.parar()
        ditado = getattr(self.parent(), "ditado", None)
        if ditado is not None:
            ditado.desligar()  # solta o microfone e o modelo
        falhas = dados.apagar_tudo(self.config)
        if falhas:
            texto = f"Não consegui apagar: {', '.join(falhas)}. O resto foi apagado."
        else:
            texto = "Dados apagados."
        QMessageBox.information(self, "Apagar todos os meus dados", f"{texto} O Orion vai fechar.")
        self.apagou = True
        self.accept()

    def done(self, resultado: int) -> None:
        if self.seguranca.baixando():
            # O download dura minutos e não se interrompe: esperar aqui congelaria o Orion.
            self.estado.setText("Baixando o modelo de voz… espere terminar para fechar.")
            return
        for campos in self.campos.values():
            if campos.teste is not None:
                campos.teste.wait()  # limitado pelo timeout do teste
        if self.seguranca.contas.busca is not None:
            self.seguranca.contas.busca.wait()
        if self.aparencia.cidade.busca is not None:
            self.aparencia.cidade.busca.wait()  # limitado pelo prazo da consulta
        super().done(resultado)
