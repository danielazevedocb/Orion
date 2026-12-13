"""Assistente de primeira execução (D7): boas-vindas, provedor e chave, perfis e permissões."""

import logging
from dataclasses import replace

from keyring.errors import KeyringError
from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import config as configuracao
from app import segredos, tema
from app.cabeca import Cabeca
from app.config import (
    NOMES_DE_PERFIL,
    SUGESTOES_DE_MODELO,
    URL_NVIDIA,
    Config,
    Perfil,
    eh_local,
    eh_nvidia,
    erro_na_url,
    host,
)
from app.configuracoes import ListaDePastas, TesteDeConexao
from app.permissoes import MODOS

log = logging.getLogger(__name__)

PROVEDORES = (
    ("NVIDIA (modelos gratuitos)", URL_NVIDIA),
    ("Neste computador (Ollama)", "http://localhost:11434/v1"),
    ("Outro provedor compatível com a OpenAI", "https://"),
)
MODELO_PESADO_DA_NVIDIA = SUGESTOES_DE_MODELO[-1]


def primeira_execucao() -> bool:
    return not configuracao.caminho().exists()


def _texto(conteudo: str, estilo: str = "") -> QLabel:
    rotulo = QLabel(conteudo)
    rotulo.setObjectName(estilo)
    rotulo.setWordWrap(True)
    return rotulo


def _botao(texto: str) -> QPushButton:
    botao = QPushButton(texto)
    botao.setAutoDefault(False)
    return botao


class Assistente(QDialog):
    """Nada é gravado antes de CONCLUIR (ou de PULAR, que grava só os valores atuais)."""

    def __init__(self, config: Config) -> None:
        super().__init__()
        tema.carregar_fontes()
        self.setStyleSheet(tema.folha_de_estilo())
        self.setWindowTitle("Boas-vindas ao Orion")
        self.setMinimumSize(620, 560)
        self.config = config
        self.concluiu = False
        self.teste: TesteDeConexao | None = None
        self._host = ""
        self.modelos: dict[str, QComboBox] = {}

        self.titulo = _texto("", "tituloPainel")
        self.paginas = QStackedWidget()
        self._titulos = []
        for titulo, pagina in (
            ("Boas-vindas", self._pagina_de_boas_vindas()),
            ("Provedor e chave", self._pagina_do_provedor()),
            ("Perfis", self._pagina_dos_perfis()),
            ("Permissões", self._pagina_de_permissoes()),
        ):
            self._titulos.append(titulo)
            self.paginas.addWidget(pagina)

        self.botao_pular = _botao("PULAR ASSISTENTE")
        self.botao_pular.clicked.connect(self.pular)
        self.botao_voltar = _botao("VOLTAR")
        self.botao_voltar.clicked.connect(lambda: self._ir(self.paginas.currentIndex() - 1))
        self.botao_avancar = _botao("")
        self.botao_avancar.clicked.connect(self.avancar)
        rodape = QHBoxLayout()
        rodape.addWidget(self.botao_pular)
        rodape.addStretch()
        rodape.addWidget(self.botao_voltar)
        rodape.addWidget(self.botao_avancar)

        self.estado = _texto("", "aviso")
        layout = QVBoxLayout(self)
        layout.addWidget(self.titulo)
        layout.addWidget(self.paginas, stretch=1)
        layout.addWidget(self.estado)
        layout.addLayout(rodape)

        self._mudar_provedor()
        self._ir(0)

    def _pagina_de_boas_vindas(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        logo = _texto("O.R.I.O.N.", "logo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        frase = _texto("Seu assistente no Windows. Vamos deixar tudo pronto em mais três passos.")
        frase.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cabeca = Cabeca()
        self.cabeca.reduzir(self.config.reduzir_animacoes)
        coluna.addWidget(logo)
        coluna.addWidget(self.cabeca, stretch=1)
        coluna.addWidget(frase)
        return pagina

    def _pagina_do_provedor(self) -> QWidget:
        pagina = QWidget()
        self.provedor = QComboBox()
        for rotulo, url in PROVEDORES:
            self.provedor.addItem(rotulo, url)
        self.url = QLineEdit()
        self.chave = QLineEdit()
        self.chave.setEchoMode(QLineEdit.EchoMode.Password)
        self.rotulo_do_modelo = QLabel("Modelo")
        self.modelo_de_teste = QLineEdit()
        self.botao_testar = _botao("TESTAR CONEXÃO")
        self.botao_testar.clicked.connect(self.testar)
        self.resultado = _texto("", "apoio")

        formulario = QFormLayout(pagina)
        formulario.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        formulario.addRow("Provedor", self.provedor)
        formulario.addRow("URL do provedor", self.url)
        formulario.addRow("Chave da API", self.chave)
        formulario.addRow(self.rotulo_do_modelo, self.modelo_de_teste)
        formulario.addRow(self.botao_testar)
        formulario.addRow(self.resultado)
        formulario.addRow(
            _texto(
                "A chave fica no Gerenciador de Credenciais do Windows. Sem chave, só o modo "
                "COMANDO funciona; dá para informar depois em AJUSTES.",
                "apoio",
            )
        )
        self.provedor.currentIndexChanged.connect(self._mudar_provedor)
        self.url.textChanged.connect(self._mudar_url)
        return pagina

    def _pagina_dos_perfis(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.addWidget(_texto("Você troca de perfil no cabeçalho, quando quiser.", "apoio"))
        self.ferramentas: dict[str, QCheckBox] = {}
        explicacoes = {"rapido": "Para o dia a dia.", "pesado": "Para pedidos difíceis."}
        for nome, rotulo in NOMES_DE_PERFIL.items():
            grupo = QGroupBox(f"Perfil {rotulo}")
            caixa = QVBoxLayout(grupo)
            modelo = QComboBox()
            modelo.setEditable(True)
            modelo.setAccessibleName(f"Modelo do perfil {rotulo}")
            ferramentas = QCheckBox("Suporta ferramentas")
            ferramentas.setChecked(self.config.perfis[nome].suporta_ferramentas)
            for parte in (_texto(explicacoes[nome], "apoio"), modelo, ferramentas):
                caixa.addWidget(parte)
            self.modelos[nome], self.ferramentas[nome] = modelo, ferramentas
            coluna.addWidget(grupo)
        coluna.addStretch()
        return pagina

    def _pagina_de_permissoes(self) -> QWidget:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        permitido = QGroupBox("Pastas")
        self.pastas = ListaDePastas(self.config.pastas_extras)
        QVBoxLayout(permitido).addWidget(self.pastas)
        confirmacoes = QGroupBox("Confirmações")
        caixa = QVBoxLayout(confirmacoes)
        rotulo, explicacao = MODOS[self.config.modo_confirmacao]
        caixa.addWidget(_texto(f"Modo {rotulo}: {explicacao}"))
        caixa.addWidget(
            _texto(
                "Ações irreversíveis sempre pedem confirmação. Para mudar o modo: AJUSTES, "
                "aba Segurança.",
                "apoio",
            )
        )
        coluna.addWidget(permitido)
        coluna.addWidget(confirmacoes)
        coluna.addStretch()
        return pagina

    def _mudar_provedor(self) -> None:
        url = self.provedor.currentData()
        self.url.setText(url)
        self.url.setReadOnly(url == URL_NVIDIA)

    def _mudar_url(self) -> None:
        url = self.url.text().strip()
        self.resultado.clear()
        self.estado.clear()
        novo = "" if erro_na_url(url) else host(url)
        if novo == self._host:
            return
        self._host = novo
        # Uma chave digitada para um provedor não pode seguir para outro.
        self.chave.clear()
        nvidia = not erro_na_url(url) and eh_nvidia(url)
        for campo in (self.rotulo_do_modelo, self.modelo_de_teste):
            campo.setVisible(not nvidia)
        self.modelo_de_teste.clear()
        for combo in self.modelos.values():
            combo.clear()
        self._atualizar_placeholder()

    def _atualizar_placeholder(self) -> None:
        if not self._host:
            self.chave.setPlaceholderText("")
            return
        chave, origem = segredos.obter_chave(Perfil("rapido", self.url.text().strip()))
        if chave:
            texto = f"{segredos.mascarar(chave)} ({origem})"
        elif eh_local(self.url.text().strip()):
            texto = "não é preciso neste computador"
        else:
            texto = "cole a chave aqui"
        self.chave.setPlaceholderText(texto)

    def _preencher_modelos(self) -> None:
        """Só preenche o que está vazio: voltar um passo não apaga o que foi escolhido."""
        nvidia = eh_nvidia(self.url.text().strip())
        for nome, combo in self.modelos.items():
            atual = combo.currentText().strip()
            if nvidia:
                padrao = MODELO_PESADO_DA_NVIDIA if nome == "pesado" else SUGESTOES_DE_MODELO[0]
                if not combo.count():
                    combo.addItems(SUGESTOES_DE_MODELO)
            else:
                padrao = self.modelo_de_teste.text().strip()
            combo.setCurrentText(atual or padrao)

    def _modelo_do_teste(self) -> str:
        if eh_nvidia(self.url.text().strip()):
            return SUGESTOES_DE_MODELO[0]
        return self.modelo_de_teste.text().strip()

    def testar(self) -> None:
        url = self.url.text().strip()
        sem_modelo = None if self._modelo_do_teste() else "Informe o modelo."
        if problema := erro_na_url(url) or sem_modelo:
            self.resultado.setText(f"✖ {problema}")
            return
        self.botao_testar.setEnabled(False)
        self.resultado.setText("Testando…")
        perfil = Perfil("rapido", url, self._modelo_do_teste())
        self.teste = TesteDeConexao(perfil, self.chave.text().strip() or None, self)
        self.teste.terminou.connect(self._ao_testar)
        self.teste.start()

    @Slot(str)
    def _ao_testar(self, mensagem: str) -> None:
        self.resultado.setText(mensagem)
        self.botao_testar.setEnabled(True)

    def _ir(self, indice: int) -> None:
        self.paginas.setCurrentIndex(indice)
        total = self.paginas.count()
        self.titulo.setText(f"Passo {indice + 1} de {total} · {self._titulos[indice]}".upper())
        self.estado.clear()
        self.botao_voltar.setVisible(indice > 0)
        self.botao_avancar.setText("CONCLUIR" if indice == total - 1 else "AVANÇAR")
        if indice == 0:
            self.cabeca.temporizador.start()
        else:
            self.cabeca.temporizador.stop()

    def avancar(self) -> None:
        indice = self.paginas.currentIndex()
        if indice == 1:
            if problema := erro_na_url(self.url.text().strip()):
                self.estado.setText(f"✖ {problema}")
                return
            self._preencher_modelos()
        if indice == 2 and not all(c.currentText().strip() for c in self.modelos.values()):
            self.estado.setText("✖ Informe o modelo dos dois perfis.")
            return
        if indice == self.paginas.count() - 1:
            self.concluir()
        else:
            self._ir(indice + 1)

    def concluir(self) -> None:
        url = self.url.text().strip()
        perfis = {
            nome: Perfil(nome, url, combo.currentText().strip(), self.ferramentas[nome].isChecked())
            for nome, combo in self.modelos.items()
        }
        novo = replace(self.config, perfis=perfis, pastas_extras=self.pastas.liberadas())
        try:
            # A entrada do cofre é por perfil: os dois usam o mesmo provedor.
            if chave := self.chave.text().strip():
                for perfil in perfis.values():
                    segredos.salvar_chave(perfil, chave)
            configuracao.salvar(novo)
        except (KeyringError, OSError):
            log.warning("falha ao salvar a configuração inicial", exc_info=True)
            self.estado.setText("✖ Não consegui salvar. Tente de novo ou use PULAR.")
            return
        configuracao.aplicar(self.config, novo)
        self.concluiu = True
        self.accept()

    def pular(self) -> None:
        """Grava os valores atuais para o assistente não voltar; falha não prende ninguém."""
        try:
            configuracao.salvar(self.config)
        except OSError:
            log.warning("não foi possível registrar que o assistente foi pulado", exc_info=True)
        self.reject()

    def showEvent(self, evento: QShowEvent) -> None:  # noqa: N802
        super().showEvent(evento)
        self.botao_avancar.setFocus()

    def done(self, resultado: int) -> None:
        self.cabeca.temporizador.stop()
        if self.teste is not None:
            self.teste.wait()  # limitado pelo timeout do teste
        super().done(resultado)
