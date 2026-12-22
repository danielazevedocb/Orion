"""Janela principal: cabeçalho, três colunas e barra de chat."""

import json
import logging
import re
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path

import openai
import psutil
from PySide6.QtCore import (
    QAbstractAnimation,
    QEvent,
    QPropertyAnimation,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QRadialGradient,
    QShortcut,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import config as configuracao
from app import desk, modos, rede, tema, uso
from app.avisos import Cartao
from app.cabeca import Cabeca
from app.config import NOMES_DE_PERFIL, Perfil, eh_local, host
from app.configuracoes import Configuracoes
from app.confirmacao import Confirmacao
from app.desk import CartaoDesk
from app.filtro import Achados, frase, ocultar, resumir
from app.historico import Historico, cortar_resumo, mensagem_de_resumo
from app.linha_do_tempo import LinhaDoTempo
from app.llm import (
    SemChave,
    UrlInvalida,
    conversar,
    criar_cliente,
    desistiu,
    provedor_fora,
    resumir_conversa,
    tempo_de_espera,
    tipo_de_erro,
    traduzir_erro,
)
from app.mcp.gerente import Gerente
from app.metricas import Monitor
from app.notificacoes import Notificacoes
from app.paineis import (
    PainelGpu,
    PainelHora,
    PainelSistema,
    PainelVidro,
    animar_entrada,
    brilho,
)
from app.painel_calendario import PainelCalendario
from app.painel_cerebro import PainelCerebro
from app.painel_clima import PainelClima
from app.painel_mapa import PainelMapa
from app.permissoes import Nivel, Pergunta
from app.plugins.gerente import GerentePlugins
from app.segredos import obter_chave
from app.skills import SEM_AUTORIZACAO, Contexto, Registro, resumir_argumentos
from app.tools import arquivos
from app.voice import captura, reuniao, stt, tts
from app.voice.ditado import Ditado

log = logging.getLogger(__name__)

PADRAO_PERFIL = re.compile(
    r"^(?:usa|use|usar|troca|troque|muda|mude|volta|volte|ativa|ative)(?: para)?"
    r"(?: o| a)?(?: perfil)? (rapido|pesado)$"
)
LARGURA_LATERAL = 210
LARGURA_SEM_ABAS = 1280  # abaixo disto a coluna direita mostra um painel por vez
ROTULOS_DA_VOZ = {
    "desligada": "VOZ",
    "carregando": "VOZ…",
    "pronta": "VOZ LIGADA",
    "vigiando": "OUÇO ORION",
    "ouvindo": "OUVINDO",
    "transcrevendo": "TRANSCREVENDO",
}
DICAS_DA_VOZ = {
    "desligada": "Ligar a voz: depois, F9 para falar",
    "carregando": "Carregando o modelo de voz…",
    "pronta": "F9 para falar. Clique para desligar a voz e liberar o modelo",
    "vigiando": "Diga Orion ou aperte F9. Clique para desligar a voz e fechar o microfone",
    "ouvindo": "Fale. A frase termina na pausa; F9 ou clique terminam agora, Esc cancela",
    "transcrevendo": "Transformando a fala em texto…",
}
SELO_COMPLETO_A_PARTIR_DE = 1150  # abaixo disto o selo mostra só ● e o tempo
LIMITE_DO_DETALHE = 4000
CONVITE = "Escreva sua mensagem para o ORION…"
TROCA_DE_EXEMPLO_MS = 4000
ESTADOS = {
    "ocioso": ("● SISTEMA ONLINE", tema.OK, "Ocioso"),
    "pensando": ("● PENSANDO", tema.ACCENT, "Pensando"),
    "confirmacao": ("● AGUARDANDO CONFIRMAÇÃO", tema.WARN, "Aguardando confirmação"),
    "erro": ("● ERRO", tema.DANGER, "Último pedido falhou"),
    "cancelando": ("● CANCELANDO", tema.WARN, "Cancelando"),
}


def comando_de_perfil(texto: str) -> str | None:
    """Reconhece 'usa o pesado' ou 'volta para o rápido'."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    achado = PADRAO_PERFIL.match(" ".join(sem_acento.lower().split()).strip(" .!"))
    return achado.group(1) if achado else None


def descrever_chamada(nome: str, argumentos: str | dict) -> tuple[str, str]:
    """(linha curta, parâmetros completos) de uma chamada, já sem segredos."""
    try:
        dados = json.loads(argumentos or "{}") if isinstance(argumentos, str) else argumentos
        seguros = resumir_argumentos(dados)
    except (ValueError, AttributeError):
        return f"{nome}(…)", "Argumentos inválidos."
    curta = ", ".join(f'"{valor}"' for valor in seguros.values())
    completa = "\n".join(f"{chave}: {valor}" for chave, valor in seguros.items())
    return f"{nome}({curta})", completa


class Pedido(QThread):
    """Roda fora da thread da janela: rede, ferramentas e a espera pela confirmação."""

    respondeu = Signal(str)
    falhou = Signal(str, str, int)  # mensagem, tipo de erro e espera em segundos
    recebeu = Signal(str)
    usou_ferramenta = Signal(str, object)  # nome e argumentos
    terminou_ferramenta = Signal(bool, str)
    ocultou = Signal(object)  # achados do filtro
    pediu_confirmacao = Signal(object)  # Pergunta
    tentou_de_novo = Signal(str, int)  # tipo do erro e segundos até a nova tentativa
    trocou_de_perfil = Signal(str, str)  # perfil que vai responder e tipo do erro do outro
    resumiu = Signal(str, object, str)  # resumo (vazio se falhou), mensagens cobertas, tipo do erro
    consumiu = Signal(object, int, int, bool)  # perfil, tokens enviados e recebidos, estimativa

    def __init__(self, tarefa: Callable[["Pedido"], tuple[bool, str]], parent: QWidget) -> None:
        super().__init__(parent)
        self._tarefa = tarefa
        self._decidido = threading.Event()
        self._autorizado = False
        self._lembrar = False
        self._opcao = False
        self.comando = False  # veio do modo COMANDO
        # Próprio: o Qt esquece o pedido de interrupção quando a thread termina.
        self.cancelado = False
        self.enviar_resposta = True

    def run(self) -> None:
        try:
            ok, resposta = self._tarefa(self)
        except Exception as erro:  # toda falha vira mensagem na conversa
            self.falhou.emit(traduzir_erro(erro), tipo_de_erro(erro), tempo_de_espera(erro))
        else:
            if ok:
                self.respondeu.emit(resposta)
            else:
                self.falhou.emit(resposta, "", 0)

    def confirmar(self, pergunta: Pergunta) -> tuple[bool, bool, bool]:
        """Chamado nesta thread; espera a resposta da janela."""
        self._decidido.clear()
        self._autorizado = self._lembrar = self._opcao = False
        self.pediu_confirmacao.emit(pergunta)
        # Espera curta e repetida: fechar a janela precisa destravar a thread.
        while not self._decidido.wait(0.1):
            if self.isInterruptionRequested():
                return False, False, False
        autorizado = self._autorizado and not self.isInterruptionRequested()
        return autorizado, autorizado and self._lembrar, self._opcao

    def responder(self, autorizado: bool, lembrar: bool = False, opcao: bool = False) -> None:
        self._autorizado = autorizado
        self._lembrar = lembrar
        self._opcao = opcao
        self._decidido.set()


class Sincronia(QThread):
    """Liga os plugins e os servidores MCP de AJUSTES, fora da thread da interface."""

    pronta = Signal(list)  # avisos, um por plugin ou servidor que falhou

    def __init__(self, plugins: GerentePlugins, mcp: Gerente, parent: QWidget) -> None:
        super().__init__(parent)
        self._plugins, self._mcp = plugins, mcp

    def run(self) -> None:
        avisos: list[str] = []
        for nome, sincronizar in (
            ("Plugins", self._plugins.sincronizar),
            ("Servidores MCP", lambda: self._mcp.sincronizar(self.isInterruptionRequested)),
        ):
            try:
                avisos += sincronizar()
            except Exception:
                log.exception("sincronização de %s falhou", nome)
                avisos.append(f"{nome}: falha inesperada. Veja o log.")
        self.pronta.emit(avisos)


class Entrada(QTextEdit):
    enviar = Signal()

    def keyPressEvent(self, evento: QKeyEvent) -> None:  # noqa: N802
        enter = evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if enter and not evento.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.enviar.emit()
            return
        super().keyPressEvent(evento)


class Janela(QWidget):
    plugin_avisou = Signal(str)  # vem da thread do pedido, onde os ganchos rodam
    plugins_mudaram = Signal(object)  # plugins_ativos regravado fora da thread da interface

    def __init__(self) -> None:
        super().__init__()
        tema.carregar_fontes()
        self.setWindowTitle("Orion")
        self.setMinimumSize(1000, 640)
        # Com escala alta, o tamanho padrão pode passar da área útil da tela.
        self.resize(QSize(1280, 720).boundedTo(self.screen().availableSize()))
        self.setStyleSheet(tema.folha_de_estilo())
        self._pedido: Pedido | None = None
        self._desk: desk.Resumo | None = None  # o Desk automático do dia, em segundo plano
        self._confirmacao: Confirmacao | None = None
        self.registro = Registro()
        self.gerente = Gerente(self.registro)  # os servidores só abrem em iniciar_integracoes()
        self.plugins = GerentePlugins(
            self.registro, avisar=self.plugin_avisou.emit, ao_mudar=self.plugins_mudaram.emit
        )
        self.plugins_mudaram.connect(self._ao_mudar_plugins)
        self.plugin_avisou.connect(self._ao_avisar_de_plugin)
        self._sincronia: Sincronia | None = None
        self._ressincronizar = False
        self._parcial = ""
        self._perfil_da_resposta = ""  # rótulo da resposta que está chegando
        self._achados: Achados = set()
        self._ferramenta = ""
        self._falha_avisada = False
        self._perfil_do_pedido: Perfil | None = None  # None: o ativo
        self._pedido_a_repetir = ""  # o texto que o cartão do Pesado oferece refazer
        self._repetido = False  # o usuário mandou o mesmo pedido outra vez
        self._ferramenta_falhou = False  # a última ferramenta deu erro
        self._barrado = False  # o usuário recusou ou a pasta não está liberada
        self._alterou = False  # uma ferramenta já mudou algo neste pedido
        self._estado = "ocioso"
        self.offline = False
        self._sondagem: rede.Sondagem | None = None
        self._espera = 0
        self._resposta_sem_internet = False  # um modelo local respondeu no lugar do provedor
        self.config = configuracao.carregar()
        self.contexto = Contexto(self.config.modo_confirmacao)
        self.processador = reuniao.Processador()
        # Ao parar, por qualquer motivo, a transcrição começa sozinha.
        self.gravador = captura.Gravador(ao_terminar=lambda g: self.processador.enfileirar(g.pasta))
        self.contexto.gravador = self.gravador
        self.contexto.processador = self.processador
        self._transcrevendo = False
        self._gravando = False
        self.ditado = Ditado()  # voz ao vivo: só o usuário abre o microfone
        self.falante = tts.Falante()  # lê as respostas quando a voz está ligada
        self._falou_em_fluxo = False  # a resposta atual já foi falada aos pedaços
        self._vigia_falhou = False  # a escuta por "Orion" caiu: só volta ao religar a voz
        self.painel_cerebro: PainelCerebro | None = None
        self._cortada_por_voz = False  # "Orion" cortou a fala (vem de outra thread)

        self._entrou = False  # a entrada dos painéis roda uma vez
        self.cabeca = Cabeca()
        self.cabeca.reduzir(self.config.reduzir_animacoes)
        self.historico = Historico(animar=not self.cabeca.reduzir_movimento)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(self._criar_cabecalho())
        layout.addLayout(self._criar_colunas(), stretch=1)
        layout.addLayout(self._criar_barra_de_chat())
        # Antes de qualquer aviso: o que já nasce numa aba escondida precisa ser contado.
        self._mostrar_direita()

        atalho = QShortcut(QKeySequence("Ctrl+,"), self)
        atalho.activated.connect(self.abrir_ajustes)
        cerebro_atalho = QShortcut(QKeySequence("Ctrl+K"), self)
        cerebro_atalho.activated.connect(self.abrir_cerebro)
        falar = QShortcut(QKeySequence(Qt.Key.Key_F9), self)
        falar.activated.connect(self.falar)
        # Os diálogos são outras janelas: neles o Esc continua só fechando o diálogo.
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.activated.connect(self.cancelar_ou_fechar)

        self.monitor: Monitor | None = None
        self.relogio_de_metricas = QTimer(self)
        self.relogio_de_metricas.timeout.connect(self.atualizar_metricas)
        # Iniciar o NVML leva cerca de meio segundo: a janela aparece antes.
        QTimer.singleShot(0, self.iniciar_monitor)

        self.relogio_de_espera = QTimer(self)
        self.relogio_de_espera.setInterval(1000)
        self.relogio_de_espera.timeout.connect(self._contar_espera)

        self.painel_gpu.setVisible(not self.config.ocultar_gpu)
        self.painel_gpu.ocultar.connect(self.ocultar_painel_da_gpu)
        self.notificacoes.acionada.connect(self._acionar_notificacao)

        # Um exemplo por habilidade, os mesmos da saudação do primeiro uso.
        self._exemplos = [h.acoes[0].exemplo for h in self.registro.habilidades]
        self._exemplos = [exemplo for exemplo in self._exemplos if exemplo]
        self._exemplo = 0
        self.relogio_de_exemplos = QTimer(self)
        self.relogio_de_exemplos.timeout.connect(self._trocar_exemplo)
        self.relogio_de_exemplos.start(TROCA_DE_EXEMPLO_MS)
        self._mostrar_exemplo()

        self.aplicar_animacoes()
        self._definir_estado("ocioso")
        self.entrada.setFocus()

        self.rede = rede.informacao()
        if self.rede is not None:
            self.rede.reachabilityChanged.connect(self._ao_mudar_rede)
        self._ao_mudar_rede()

    def aplicar_animacoes(self) -> None:
        """Leva a opção de reduzir animações a tudo o que se move, sem reabrir o app."""
        self.cabeca.reduzir(self.config.reduzir_animacoes)
        animar = not self.cabeca.reduzir_movimento
        self.cabeca.definir_fps(self.config.fps)
        self._ajustar_quadros()
        for parte in (self.historico, self.painel_sistema, self.painel_gpu, self.linha_do_tempo):
            parte.animar(animar)
        if animar:
            self.pulso.start()
        else:
            self.pulso.stop()
            self.indicador.graphicsEffect().setOpacity(1.0)

    def _criar_cabecalho(self) -> QFrame:
        cabecalho = QFrame()
        cabecalho.setObjectName("cabecalho")
        cabecalho.setFixedHeight(44)

        logo = self.logo = QLabel("O.R.I.O.N.")
        logo.setObjectName("logo")
        logo.setGraphicsEffect(brilho(alfa=110, raio=16))

        self.indicador = QLabel()
        self.indicador.setObjectName("status")
        opacidade = QGraphicsOpacityEffect(self.indicador)
        opacidade.setOpacity(1.0)
        self.indicador.setGraphicsEffect(opacidade)
        self.pulso = QPropertyAnimation(opacidade, b"opacity", self)
        self.pulso.setDuration(2400)
        self.pulso.setKeyValueAt(0, 1.0)
        self.pulso.setKeyValueAt(0.5, 0.45)
        self.pulso.setKeyValueAt(1, 1.0)
        self.pulso.setLoopCount(-1)

        self.modo_comando = QPushButton("COMANDO")
        self.modo_comando.setToolTip("Só comandos diretos, sem IA. Exemplo: abrir calculadora")
        self.modo_agente = QPushButton("AGENTE")
        self.modo_agente.setToolTip("A IA entende o pedido e usa as ferramentas")
        self.modo_auto = QPushButton("AUTO")
        self.modo_auto.setToolTip("Comando conhecido roda direto; o resto vai para a IA")
        self.modos = QButtonGroup(self)
        for botao in (self.modo_comando, self.modo_agente, self.modo_auto):
            botao.setCheckable(True)
            botao.setAccessibleName(f"Modo {botao.text().lower()}")
            self.modos.addButton(botao)
        self.tentar = QPushButton("TENTAR DE NOVO")
        self.tentar.setToolTip("Testar de novo a conexão com o provedor")
        self.tentar.clicked.connect(self.tentar_de_novo)
        self.tentar.hide()
        self.selo_gravacao = QPushButton()
        self.selo_gravacao.setObjectName("gravando")
        self.selo_gravacao.setAccessibleName("Parar a gravação")
        self.selo_gravacao.setToolTip("Parar a gravação e guardar o áudio")
        self.selo_gravacao.clicked.connect(self.parar_gravacao)
        self.selo_gravacao.hide()
        self.selo_transcricao = QLabel()
        self.selo_transcricao.setObjectName("status")
        self.selo_transcricao.hide()
        self.relogio_de_gravacao = QTimer(self)
        self.relogio_de_gravacao.timeout.connect(self._atualizar_gravacao)
        self.relogio_de_gravacao.start(500)

        perfil = self.config.perfil_ativo
        pronto = eh_local(perfil.url) or obter_chave(perfil)[0]
        (self.modo_agente if pronto else self.modo_comando).setChecked(True)

        self.perfis = QButtonGroup(self)
        self.botoes_de_perfil = {}
        for nome, rotulo in NOMES_DE_PERFIL.items():
            botao = QPushButton(rotulo.upper())
            botao.setCheckable(True)
            botao.setChecked(nome == self.config.ativo)
            botao.setAccessibleName(f"Perfil {rotulo}")
            botao.setToolTip(f"Usar o perfil {rotulo}")
            botao.clicked.connect(lambda _, n=nome: self.mudar_perfil(n))
            self.perfis.addButton(botao)
            self.botoes_de_perfil[nome] = botao

        microfone = self.botao_microfone = QPushButton(ROTULOS_DA_VOZ["desligada"])
        microfone.setAccessibleName("Voz")
        microfone.setToolTip(DICAS_DA_VOZ["desligada"])
        microfone.clicked.connect(self.alternar_voz)
        self.relogio_da_voz = QTimer(self)
        self.relogio_da_voz.timeout.connect(self._atualizar_voz)
        self.relogio_da_voz.start(150)
        self.botao_cerebro = QPushButton("CÉREBRO")
        self.botao_cerebro.setToolTip("Notas e busca (Ctrl+K)")
        self.botao_cerebro.clicked.connect(self.abrir_cerebro)
        self.ajustes = QPushButton("AJUSTES")
        self.ajustes.setToolTip("Configurações (Ctrl+,)")
        self.ajustes.clicked.connect(self.abrir_ajustes)

        linha = QHBoxLayout(cabecalho)
        linha.setContentsMargins(0, 0, 0, 6)
        linha.addWidget(logo)
        linha.addSpacing(12)
        linha.addWidget(self.indicador)
        linha.addWidget(self.tentar)
        linha.addSpacing(8)
        linha.addWidget(self.selo_gravacao)
        linha.addWidget(self.selo_transcricao)
        linha.addStretch()
        linha.addWidget(self.modo_comando)
        linha.addWidget(self.modo_agente)
        linha.addWidget(self.modo_auto)
        linha.addSpacing(16)
        for botao in self.botoes_de_perfil.values():
            linha.addWidget(botao)
        linha.addStretch()
        linha.addWidget(microfone)
        linha.addWidget(self.botao_cerebro)
        linha.addWidget(self.ajustes)
        return cabecalho

    def _criar_colunas(self) -> QHBoxLayout:
        agentes = PainelVidro("Agentes")
        nomes = agentes.adicionar_texto(" · ".join(h.nome for h in self.registro.habilidades))
        nomes.setToolTip("\n".join(self.registro.acoes))
        self.estado_agente = agentes.adicionar_texto("")

        esquerda = QVBoxLayout()
        esquerda.setSpacing(10)
        esquerda.addWidget(PainelHora())
        animar = not self.cabeca.reduzir_movimento
        self.painel_sistema = PainelSistema(animar)
        self.painel_gpu = PainelGpu(animar)
        esquerda.addWidget(self.painel_sistema)
        esquerda.addWidget(self.painel_gpu)
        esquerda.addWidget(agentes)
        esquerda.addStretch()

        centro = QVBoxLayout()
        centro.setSpacing(10)
        self.cartao_de_limite = Cartao()
        self.cartao_de_limite.acionado.connect(self._trocar_de_perfil)
        self.cartao_de_permissao = Cartao()
        self.cartao_de_permissao.acionado.connect(self.liberar_pasta)
        self.cartao_do_pesado = Cartao()
        self.cartao_do_pesado.acionado.connect(self.repetir_com_o_pesado)
        centro.addWidget(self.cabeca, stretch=1)
        centro.addWidget(self.cartao_de_limite)
        centro.addWidget(self.cartao_de_permissao)
        centro.addWidget(self.cartao_do_pesado)
        self.cartao_do_desk = CartaoDesk()
        self.cartao_do_desk.ler.connect(self._ler_o_desk)
        centro.addWidget(self.cartao_do_desk)
        centro.addWidget(self.historico)

        direita = QVBoxLayout()
        direita.setSpacing(10)
        self.aba_passos = QPushButton("PASSOS")
        self.aba_avisos = QPushButton("AVISOS")
        self.abas = QWidget()
        linha = QHBoxLayout(self.abas)
        linha.setContentsMargins(0, 0, 0, 0)
        grupo = QButtonGroup(self)
        for botao in (self.aba_passos, self.aba_avisos):
            botao.setCheckable(True)
            grupo.addButton(botao)
            linha.addWidget(botao)
        self.aba_passos.setChecked(True)
        self.aba_passos.setAccessibleName("Linha do tempo")
        self.abas.hide()
        self._avisos_nao_vistos = 0
        direita.addWidget(self.abas)
        self.linha_do_tempo = LinhaDoTempo(animar)
        direita.addWidget(self.linha_do_tempo, stretch=3)
        self.painel_mapa = PainelMapa()
        self.painel_mapa.conectar.connect(self.abrir_ajustes)
        direita.addWidget(self.painel_mapa)
        self.painel_clima = PainelClima()
        self.painel_clima.conectar.connect(self.abrir_ajustes)
        direita.addWidget(self.painel_clima)
        self.painel_calendario = PainelCalendario()
        self.painel_calendario.conectar.connect(self.abrir_ajustes)
        direita.addWidget(self.painel_calendario)
        self.notificacoes = Notificacoes()
        direita.addWidget(self.notificacoes, stretch=2)
        self.notificacoes.adicionada.connect(self._contar_aviso)
        self.aba_passos.clicked.connect(self._mostrar_direita)
        self.aba_avisos.clicked.connect(self._mostrar_direita)

        colunas = QHBoxLayout()
        colunas.setSpacing(10)
        for coluna, peso in ((esquerda, 1), (centro, 3), (direita, 1)):
            moldura = QWidget()
            moldura.setLayout(coluna)
            coluna.setContentsMargins(0, 0, 0, 0)
            if peso == 1:
                moldura.setMinimumWidth(LARGURA_LATERAL)
            colunas.addWidget(moldura, stretch=peso)
        return colunas

    def resizeEvent(self, evento) -> None:  # noqa: N802
        super().resizeEvent(evento)
        # Estreita, os botões e o estado não cabem com o logotipo; o nome continua no título.
        self.logo.setVisible(self.width() >= SELO_COMPLETO_A_PARTIR_DE)
        self._mostrar_direita()

    def _mostrar_direita(self) -> None:
        """Janela larga: os dois painéis. Estreita: o da aba escolhida."""
        estreita = self.width() < LARGURA_SEM_ABAS
        passos = self.aba_passos.isChecked()
        self.abas.setVisible(estreita)
        self.linha_do_tempo.setVisible(not estreita or passos)
        for painel in (self.painel_mapa, self.painel_clima, self.painel_calendario):
            painel.setVisible(not estreita)  # nas abas, só passos e avisos
        self.notificacoes.setVisible(not estreita or not passos)
        if not estreita or not passos:
            self._avisos_nao_vistos = 0
        self._rotular_avisos()

    def _contar_aviso(self) -> None:
        if self.notificacoes.isHidden():
            self._avisos_nao_vistos += 1
            self._rotular_avisos()

    def _rotular_avisos(self) -> None:
        novos = self._avisos_nao_vistos
        self.aba_avisos.setText(f"AVISOS ({novos if novos < 10 else '9+'})" if novos else "AVISOS")
        nome = f"Notificações, {novos} sem ver" if novos else "Notificações"
        self.aba_avisos.setAccessibleName(nome)

    def _criar_barra_de_chat(self) -> QHBoxLayout:
        seta = QLabel("➤")
        seta.setObjectName("seta")
        self.entrada = Entrada()
        self.entrada.setAcceptRichText(False)
        self.entrada.setTabChangesFocus(True)
        self.entrada.setFixedHeight(48)
        self.entrada.setAccessibleName("Mensagem para o Orion")
        self.entrada.setPlaceholderText(CONVITE)
        self.entrada.enviar.connect(self.enviar)
        self.botao = QPushButton("ENVIAR")
        self.botao.setFixedHeight(48)
        self.botao.clicked.connect(self.enviar)
        self.selo = QPushButton()
        self.selo.setFixedHeight(48)
        self.selo.setToolTip("Ver o que foi mascarado antes de ir ao modelo")
        self.selo.clicked.connect(self.mostrar_ocultados)
        self.selo.hide()
        barra = QHBoxLayout()
        barra.addWidget(seta)
        barra.addWidget(self.entrada)
        barra.addWidget(self.selo)
        barra.addWidget(self.botao)
        return barra

    def _trocar_exemplo(self) -> None:
        if not self.cabeca.reduzir_movimento:
            self._exemplo += 1
        self._mostrar_exemplo()

    def _mostrar_exemplo(self) -> None:
        """Sugere comandos só até o usuário mandar a primeira mensagem."""
        conversando = any(m["role"] == "user" for m in self.historico.mensagens)
        if conversando or not self._exemplos:
            self.entrada.setPlaceholderText(CONVITE)
            return
        exemplo = self._exemplos[self._exemplo % len(self._exemplos)]
        self.entrada.setPlaceholderText(f"Escreva sua mensagem ou experimente: {exemplo}")

    def _definir_estado(self, estado: str) -> None:
        self._estado = estado
        self.cabeca.definir_estado(estado)
        self.estado_agente.setText(ESTADOS[estado][2])
        self._mostrar_indicador()

    def _mostrar_indicador(self) -> None:
        texto, cor, _ = ESTADOS[self._estado]
        # Enquanto há um pedido, o que ele está fazendo importa mais que a rede.
        if self.offline and self._estado in ("ocioso", "erro"):
            texto, cor = "● MODO OFFLINE", tema.WARN
        self.indicador.setText(texto)
        self.indicador.setStyleSheet(f"color: {cor};")

    def definir_offline(self, offline: bool) -> None:
        if offline and not self.offline:
            self.notificacoes.adicionar(
                "aviso", "Sem conexão. Os comandos locais continuam no modo COMANDO."
            )
        self.offline = offline
        self.tentar.setVisible(offline)
        self._mostrar_indicador()

    @Slot()
    def _ao_mudar_rede(self, *_) -> None:
        # Um provedor neste computador não depende da internet.
        local = eh_local(self.config.perfil_ativo.url)
        if not local and rede.sem_internet(self.rede):
            self.definir_offline(True)
        elif local or self.rede is not None:
            self.definir_offline(False)

    def tentar_de_novo(self) -> None:
        if self._sondagem is not None:
            return
        if rede.desligada(self.rede):
            self.notificacoes.adicionar("aviso", "O Windows ainda está sem rede.")
            return
        self.tentar.setEnabled(False)
        self.tentar.setText("TESTANDO…")
        self._sondagem = rede.Sondagem(self.config.perfil_ativo, self)
        self._sondagem.terminou.connect(self._ao_sondar)
        self._sondagem.start()

    @Slot(bool, str, str)
    def _ao_sondar(self, offline: bool, mensagem: str, tipo: str) -> None:
        self._sondagem.wait()
        self._sondagem.deleteLater()
        self._sondagem = None
        self.tentar.setEnabled(True)
        self.tentar.setText("TENTAR DE NOVO")
        self.definir_offline(offline)
        if mensagem:
            self.notificacoes.adicionar("erro", mensagem, "ajustes" if tipo == "chave" else None)

    def _outro_perfil(self) -> str:
        return next(nome for nome in NOMES_DE_PERFIL if nome != self.config.ativo)

    def mostrar_limite(self, espera: int) -> None:
        self._espera = espera
        botao = f"USAR {NOMES_DE_PERFIL[self._outro_perfil()].upper()}"
        self.cartao_de_limite.mostrar(self._texto_do_limite(), botao)
        if espera:
            self.relogio_de_espera.start()

    def _texto_do_limite(self) -> str:
        if self._espera:
            return f"Limite da API atingido. Tente de novo em {self._espera} s."
        return "Limite da API atingido. O provedor não informou o tempo de espera."

    def _contar_espera(self) -> None:
        self._espera -= 1
        if self._espera > 0:
            self.cartao_de_limite.definir_texto(self._texto_do_limite())
            return
        self.relogio_de_espera.stop()
        self.cartao_de_limite.definir_texto("Já pode tentar de novo.")

    def _trocar_de_perfil(self) -> None:
        if self._pedido is None:
            self._esconder_limite()
            self.mudar_perfil(self._outro_perfil())

    def _esconder_limite(self) -> None:
        self.relogio_de_espera.stop()
        self.cartao_de_limite.hide()

    def liberar_pasta(self) -> None:
        """Só o usuário escolhe a pasta: o caminho pedido pelo modelo nunca é sugerido."""
        if self._pedido is not None:
            return
        escolhida = QFileDialog.getExistingDirectory(self, "Liberar pasta", str(Path.home()))
        if not escolhida:
            return
        if problema := arquivos.problema_na_pasta(escolhida):
            self.cartao_de_permissao.definir_texto(problema)
            return
        pasta = str(Path(escolhida).resolve())
        antes = self.config.pastas_extras
        self.config.pastas_extras = tuple(dict.fromkeys((*antes, pasta)))
        try:
            configuracao.salvar(self.config)
        except OSError:
            log.warning("não foi possível liberar a pasta", exc_info=True)
            self.config.pastas_extras = antes
            self.cartao_de_permissao.definir_texto("Não consegui salvar. Tente de novo.")
            return
        self.cartao_de_permissao.hide()
        self.notificacoes.adicionar("ok", "Pasta liberada. Repita o pedido.")

    def ocultar_painel_da_gpu(self) -> None:
        self.config.ocultar_gpu = True
        self.painel_gpu.hide()
        try:
            configuracao.salvar(self.config)
        except OSError:
            log.warning("não foi possível salvar a opção do painel", exc_info=True)
            self.notificacoes.adicionar("erro", "Não consegui salvar a opção do painel.")
            return
        self.notificacoes.adicionar("ok", "Painel da GPU oculto. Para voltar: AJUSTES, Aparência.")

    def _acionar_notificacao(self, acao: str) -> None:
        if acao == "ajustes":
            self.abrir_ajustes()
        elif acao == "reunioes":
            pasta = reuniao.pasta_das_atas()
            pasta.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pasta)))

    def _ocupar(self, ocupado: bool) -> None:
        perfis = self.botoes_de_perfil.values()
        cartoes = (self.cartao_de_limite, self.cartao_de_permissao, self.cartao_do_pesado)
        controles = (self.botao, *self.modos.buttons(), self.ajustes)
        for widget in (*controles, *perfis, *(cartao.botao for cartao in cartoes)):
            widget.setEnabled(not ocupado)
        self.historico.bloquear(ocupado)

    def enviar(self) -> None:
        texto = self.entrada.toPlainText().strip()
        if not texto or self._pedido is not None:
            return
        self.entrada.clear()
        self._cortar_fala()
        self._falou_em_fluxo = False
        self.cartao_do_pesado.hide()
        self._repetido = self._repetiu(texto)
        self.historico.adicionar("user", texto)
        self._mostrar_exemplo()

        if perfil := comando_de_perfil(texto):
            self.historico.mensagens[-1]["enviar"] = False
            self.mudar_perfil(perfil)
            self._concluir(f"Perfil {NOMES_DE_PERFIL[perfil]} ativado.", "ocioso", False)
            return

        self.contexto.permitir_urls_do_texto(texto)
        self._limpar_avisos_do_pedido()
        if self.modo_comando.isChecked():
            self._executar_comando(texto, self.registro.interpretar(texto))
        elif self.modo_auto.isChecked() and (comando := modos.comando_direto(self.registro, texto)):
            self._executar_comando(texto, comando)
        else:
            self._perguntar_ao_modelo(self.config.perfil_ativo)

    def _limpar_avisos_do_pedido(self) -> None:
        self.linha_do_tempo.limpar()
        self._achados = set()
        self.selo.hide()
        self._esconder_limite()
        self.cartao_de_permissao.hide()
        self.cartao_do_pesado.hide()
        self.contexto.sem_permissao = False

    def _ultimo_pedido(self) -> dict | None:
        return next((m for m in reversed(self.historico.mensagens) if m["role"] == "user"), None)

    def _repetiu(self, texto: str) -> bool:
        """Compara com o pedido anterior; um cancelado ou fora do contexto não conta."""
        anterior = self._ultimo_pedido()
        return (
            anterior is not None
            and anterior["enviar"]
            and modos.mesmo_pedido(texto, anterior["content"])
        )

    def _pesado_disponivel(self) -> bool:
        rapido, pesado = self.config.perfis["rapido"], self.config.perfis["pesado"]
        return (
            (rapido.url, rapido.modelo) != (pesado.url, pesado.modelo)
            and (eh_local(pesado.url) or bool(obter_chave(pesado)[0]))
            and not self._sem_orcamento(pesado)
        )

    def _sugerir_pesado(self, falhou: bool) -> None:
        """Só pergunta: nada vai ao Pesado sem o clique, e o perfil ativo não muda (RF-14)."""
        pedido = self._ultimo_pedido()
        if (
            not self.config.sugerir_pesado
            or self._perfil_da_resposta != "rapido"
            or pedido is None
            or not self._pesado_disponivel()
        ):
            return
        if (falhou or self._ferramenta_falhou) and not self._barrado:
            motivo = "O perfil Rápido não deu conta deste pedido."
        elif self._repetido:
            motivo = "Você repetiu o pedido."
        elif modos.parece_complexo(pedido["content"]):
            motivo = "Este pedido parece complexo."
        else:
            return
        aviso = " O que já foi feito pode se repetir." if self._alterou else ""
        self._pedido_a_repetir = pedido["content"]
        self.cartao_do_pesado.mostrar(
            f"{motivo} Quer repetir com o Pesado?{aviso}", "REPETIR COM O PESADO"
        )

    def repetir_com_o_pesado(self) -> None:
        """Refaz só este pedido, no lugar da resposta anterior."""
        if self._pedido is not None:
            return
        self.cartao_do_pesado.hide()
        pedido = self._ultimo_pedido()
        # O histórico é editável: o pedido oferecido pode não existir mais.
        if pedido is None or pedido["content"] != self._pedido_a_repetir:
            self.notificacoes.adicionar("aviso", "O pedido mudou no histórico. Envie de novo.")
            return
        self._cortar_fala()
        self._falou_em_fluxo = False
        self._repetido = False
        self.historico.tirar_ultima_resposta()
        self._limpar_avisos_do_pedido()
        self._perguntar_ao_modelo(self.config.perfis["pesado"])

    def _sem_orcamento(self, perfil: Perfil) -> bool:
        """Só com o bloqueio ligado; um modelo neste computador não gasta orçamento."""
        limite = self.config.orcamento_mensal
        if not (self.config.bloquear_no_orcamento and limite) or eh_local(perfil.url):
            return False
        return uso.nivel(uso.gasto_do_mes(), limite) == 2

    def _perguntar_ao_modelo(self, perfil: Perfil) -> None:
        if self._sem_orcamento(perfil):
            self._tirar_do_contexto()
            texto = (
                "Orçamento de tokens do mês esgotado. Ajuste em AJUSTES, aba Uso, "
                "ou use o modo COMANDO."
            )
            self.notificacoes.adicionar("erro", texto, "ajustes")
            self._concluir(texto, "erro", False)
            return
        historico = self.historico.para_llm()
        antigas, resumo = self.historico.a_resumir(), self.historico.resumo
        recentes = self.historico.depois_de(antigas)
        perfis = tuple(self.config.perfis.values())
        outro = next(p for p in perfis if p.nome != perfil.nome)
        # Dois perfis iguais falhariam juntos.
        trocar = (
            self.config.troca_automatica
            and perfil is self.config.perfil_ativo  # repetir com o Pesado não volta ao Rápido
            and (outro.url, outro.modelo) != (perfil.url, perfil.modelo)
            and not self._sem_orcamento(outro)
        )

        def tarefa(pedido: Pedido) -> tuple[bool, str]:
            nonlocal historico
            agiu = False  # já houve texto ou ferramenta: refazer duplicaria a ação
            conhecidos = tuple(chave for p in perfis if (chave := obter_chave(p)[0]))
            self.contexto.ao_consumir = pedido.consumiu.emit
            self.contexto.cancelado = pedido.isInterruptionRequested

            def usar_ferramenta(nome: str, argumentos: str) -> None:
                nonlocal agiu
                agiu = True
                pedido.usou_ferramenta.emit(nome, argumentos)

            def receber(pedaco: str) -> None:
                nonlocal agiu
                agiu = True
                pedido.recebeu.emit(pedaco)

            def perguntar(cliente, escolhido) -> str:
                return conversar(
                    cliente,
                    historico,
                    perfil=escolhido,
                    registro=self.registro,
                    contexto=self.contexto,
                    confirmar=pedido.confirmar,
                    ao_usar_ferramenta=usar_ferramenta,
                    ao_terminar_ferramenta=pedido.terminou_ferramenta.emit,
                    ao_ocultar=pedido.ocultou.emit,
                    conhecidos=conhecidos,
                    ao_receber_texto=receber,
                    cancelado=pedido.isInterruptionRequested,
                    ao_tentar_de_novo=pedido.tentou_de_novo.emit,
                    ao_consumir=pedido.consumiu.emit,
                )

            def resumir_antigas() -> None:
                """Falhar aqui nunca derruba o pedido: ele segue só com o que cabe."""
                nonlocal historico
                texto, tipo = "", ""
                try:
                    cliente = criar_cliente(perfil)
                    texto = cortar_resumo(
                        resumir_conversa(
                            cliente,
                            perfil,
                            resumo,
                            antigas,
                            conhecidos,
                            pedido.isInterruptionRequested,
                            pedido.consumiu.emit,
                        )
                    )
                except (openai.APIError, SemChave, UrlInvalida) as erro:
                    log.warning("não foi possível resumir a conversa: %s", type(erro).__name__)
                    tipo = tipo_de_erro(erro)
                if texto:
                    historico = [mensagem_de_resumo(texto), *recentes]
                pedido.resumiu.emit(texto, antigas, tipo)

            if antigas:
                resumir_antigas()
            if pedido.isInterruptionRequested():
                return True, ""

            try:
                return True, perguntar(criar_cliente(perfil), perfil)
            except openai.APIError as erro:
                if not trocar or agiu or not provedor_fora(erro):
                    raise
                # Sem conexão, o outro perfil no mesmo servidor falharia do mesmo jeito.
                mesmo_servidor = host(outro.url) == host(perfil.url)
                if tipo_de_erro(erro) == "offline" and mesmo_servidor:
                    raise
                if pedido.isInterruptionRequested():
                    raise
                try:
                    reserva = criar_cliente(outro)
                except (SemChave, UrlInvalida):
                    raise erro from None
                pedido.trocou_de_perfil.emit(outro.nome, tipo_de_erro(erro))
                return True, perguntar(reserva, outro)

        self.linha_do_tempo.adicionar("resumindo a conversa" if antigas else "pensando")
        self._iniciar(Pedido(tarefa, self), perfil)

    def cancelar_ou_fechar(self) -> None:
        """Esc: cancela o pedido ao modelo; sem um para cancelar, fecha o histórico.

        Um comando direto não é cancelável: a ação já está em andamento.
        """
        if self._cortar_fala():
            return
        if self.ditado.estado().fase in ("ouvindo", "transcrevendo"):
            self.ditado.cancelar()
            return
        pedido = self._pedido
        if pedido is None:
            self.historico.alternar.setChecked(False)
            return
        if pedido.comando or pedido.cancelado:
            return
        pedido.cancelado = True
        pedido.requestInterruption()
        self._definir_estado("cancelando")  # a rede pode demorar a soltar

    def _cancelado(self) -> None:
        self.linha_do_tempo.concluir("falha", "Cancelado por você.", "cancelado")
        if self._parcial:
            self.historico.adicionar(
                "assistant", self._parcial, enviar=False, perfil=self._perfil_da_resposta
            )
        self._tirar_do_contexto()
        feito = " O que já foi executado continua feito." if self._executou else ""
        self._concluir(f"Pedido cancelado.{feito}", "ocioso", False, falar=False)

    def _tirar_do_contexto(self) -> None:
        """A última mensagem do usuário não volta a ir ao modelo."""
        for turno in reversed(self.historico.mensagens):
            if turno["role"] == "user":
                turno["enviar"] = False
                break

    def _url_do_pedido(self) -> str:
        return (self._perfil_do_pedido or self.config.perfil_ativo).url

    def _iniciar(self, pedido: Pedido, perfil: Perfil | None = None) -> None:
        self._definir_estado("pensando")
        self._parcial = ""
        self._falha_avisada = False
        self._executou = False
        self._ferramenta_falhou = self._barrado = self._alterou = False
        self._perfil_do_pedido = perfil
        # Um modelo local respondendo não prova que a internet do perfil ativo voltou.
        self._resposta_sem_internet = (
            self.offline
            and eh_local(self._url_do_pedido())
            and not eh_local(self.config.perfil_ativo.url)
        )
        self._perfil_da_resposta = perfil.nome if perfil else ""
        self._pedido = pedido
        self._ocupar(True)
        pedido.recebeu.connect(self._ao_receber)
        pedido.usou_ferramenta.connect(self._ao_usar_ferramenta)
        pedido.terminou_ferramenta.connect(self._ao_terminar_ferramenta)
        pedido.ocultou.connect(self._ao_ocultar)
        pedido.pediu_confirmacao.connect(self._ao_pedir_confirmacao)
        pedido.tentou_de_novo.connect(self._ao_tentar_de_novo)
        pedido.trocou_de_perfil.connect(self._ao_trocar_de_perfil)
        pedido.resumiu.connect(self._ao_resumir)
        pedido.consumiu.connect(self._ao_consumir)
        # Métodos (e não lambdas) garantem a execução na thread da janela.
        pedido.respondeu.connect(self._ao_responder)
        pedido.falhou.connect(self._ao_falhar)
        pedido.finished.connect(self._liberar)
        pedido.start()

    def mudar_perfil(self, nome: str) -> None:
        if self._pedido is not None:
            return
        self.config.ativo = nome
        self.botoes_de_perfil[nome].setChecked(True)
        self.cartao_do_pesado.hide()
        try:
            configuracao.salvar(self.config)
        except OSError:
            log.warning("não foi possível salvar o perfil ativo", exc_info=True)
            self.notificacoes.adicionar("erro", "Não consegui salvar o perfil ativo.")
        self._ao_mudar_rede()

    def abrir_cerebro(self) -> None:
        """Uma só janela do Cérebro: aberta, só volta ao primeiro plano."""
        if self.painel_cerebro is None:
            self.painel_cerebro = PainelCerebro(self)
        self.painel_cerebro.show()
        self.painel_cerebro.raise_()
        self.painel_cerebro.activateWindow()
        self.painel_cerebro.consulta.setFocus()

    def abrir_ajustes(self) -> None:
        if self._pedido is None:
            dialogo = Configuracoes(self.config, self)
            dialogo.exec()
            dialogo.deleteLater()
            if dialogo.apagou:
                self.close()  # nada do que está em memória pode voltar para o disco
                return
            if dialogo.importou:
                self._ao_importar()
            self.contexto.modo = self.config.modo_confirmacao
            self.aplicar_animacoes()
            self.painel_gpu.setVisible(not self.config.ocultar_gpu)
            self.painel_calendario.atualizar()  # as contas liberadas podem ter mudado
            self.painel_clima.atualizar()  # e a cidade
            self.painel_mapa.atualizar()
            self.iniciar_integracoes()  # plugins e servidores ligados, desligados ou mudados
            self._ao_mudar_rede()
            self.entrada.setFocus()

    def saudar(self) -> None:
        """Depois do assistente. Um exemplo por habilidade, todos úteis numa instalação nova."""
        exemplos = "\n".join(
            f"• {h.acoes[0].exemplo}" for h in self.registro.habilidades if h.acoes[0].exemplo
        )
        saudacao = f"Olá! Eu sou o Orion. Para começar, experimente:\n{exemplos}"
        self.historico.adicionar("assistant", saudacao, enviar=False)

    def iniciar_integracoes(self) -> None:
        """Liga os plugins e os servidores MCP de AJUSTES; sem nenhum, não faz nada."""
        if self._sincronia is not None:
            self._ressincronizar = True  # AJUSTES mudou no meio da leitura: refaz ao terminar
            return
        ajustes = configuracao.carregar()
        ha_algo = (
            any(s.ativo for s in ajustes.mcp_servidores)
            or ajustes.plugins_ativos
            or self.plugins.ativos()
            or self.gerente.catalogo()
        )
        if not ha_algo:
            return  # nada a abrir nem a fechar
        self._sincronia = Sincronia(self.plugins, self.gerente, self)
        self._sincronia.pronta.connect(self._ao_sincronizar)
        self._sincronia.start()

    @Slot(list)
    def _ao_sincronizar(self, avisos: list) -> None:
        self._sincronia.deleteLater()
        self._sincronia = None
        for aviso in avisos:
            self.notificacoes.adicionar("aviso", aviso, "ajustes")
        if self._ressincronizar:
            self._ressincronizar = False
            self.iniciar_integracoes()

    @Slot(object)
    def _ao_mudar_plugins(self, ativos: dict) -> None:
        """A cópia do config em memória não pode manter ligado o que o disco já desligou: o próximo
        SALVAR, em AJUSTES ou no Desk, a gravaria de volta."""
        self.config.plugins_ativos = dict(ativos)

    @Slot(str)
    def _ao_avisar_de_plugin(self, texto: str) -> None:
        self.notificacoes.adicionar("aviso", texto, "ajustes")

    def abrir_desk_do_dia(self) -> None:
        """Primeira abertura do dia, com e-mail liberado: só o cartão, sem voz nem LLM."""
        if self._desk is not None or not desk.primeira_do_dia(self.config):
            return
        self._desk = desk.Resumo(self.registro, self.contexto, self)
        self._desk.pronto.connect(self._ao_gerar_o_desk)
        self._desk.start()

    @Slot(bool, str)
    def _ao_gerar_o_desk(self, ok: bool, texto: str) -> None:
        self._desk.deleteLater()
        self._desk = None
        if ok:
            # Só depois de gerar: com o Outlook fechado, a próxima abertura tenta de novo.
            desk.marcar_o_dia(self.config)
            self.cartao_do_desk.mostrar(texto)

    def _ler_o_desk(self, texto: str) -> None:
        if self.falante.estado().fase not in ("pronta", "falando"):
            self.notificacoes.adicionar("aviso", "Ligue a voz (botão VOZ) para ler o Desk.")
            return
        self._cortar_fala()
        self.falante.falar(texto)

    def _ao_importar(self) -> None:
        self.botoes_de_perfil[self.config.ativo].setChecked(True)
        self.contexto.lembradas.clear()  # o modo de confirmação pode ter mudado
        self.cartao_de_permissao.hide()
        self._esconder_limite()
        self.notificacoes.adicionar(
            "ok", "Configurações importadas. Confira as chaves na aba LLM.", "ajustes"
        )

    def _executar_comando(self, texto: str, comando: tuple[str, dict] | None) -> None:
        if comando is None:
            # Comandos sem resposta útil ao modelo não viram turnos soltos no contexto.
            self.historico.mensagens[-1]["enviar"] = False
            exemplos = "; ".join(self.registro.exemplos())
            self._concluir(f"No modo COMANDO eu entendo: {exemplos}.", "ocioso", False)
            return
        nome, argumentos = comando

        def tarefa(pedido: Pedido) -> tuple[bool, str]:
            pedido.usou_ferramenta.emit(nome, argumentos)
            self.contexto.ao_consumir = pedido.consumiu.emit
            self.contexto.cancelado = pedido.isInterruptionRequested
            ok, mensagem = self.registro.executar(nome, argumentos, self.contexto, pedido.confirmar)
            pedido.terminou_ferramenta.emit(ok, mensagem)
            return ok, mensagem

        pedido = Pedido(tarefa, self)
        pedido.comando = True
        # Conteúdo de arquivos e da web obtido por comando não entra no contexto do modelo.
        if self.registro.acoes[nome].externo:
            pedido.enviar_resposta = False
            self.historico.mensagens[-1]["enviar"] = False
        self._iniciar(pedido)

    @Slot(str)
    def _ao_receber(self, pedaco: str) -> None:
        if self._pedido is not None and self._pedido.cancelado:
            return
        self._parcial += pedaco
        self.historico.mostrar_parcial(self._parcial, self._perfil_da_resposta)
        self._falou_em_fluxo = True
        self.falante.alimentar(pedaco)

    @Slot(str, object)
    def _ao_usar_ferramenta(self, nome: str, argumentos: object) -> None:
        self._parcial = ""  # o texto anterior à ferramenta não faz parte da resposta
        self.falante.terminar()  # mas o que já foi escrito se fala por inteiro
        self._falou_em_fluxo = False
        self._ferramenta = nome
        self.cabeca.mostrar_ferramenta(nome)
        self.estado_agente.setText(f"Executando {nome}")
        self.linha_do_tempo.concluir("ok")  # o "pensando" que levou à chamada
        chamada, parametros = descrever_chamada(nome, argumentos)
        self.linha_do_tempo.adicionar(chamada, detalhe=parametros)

    @Slot(bool, str)
    def _ao_terminar_ferramenta(self, ok: bool, resultado: str) -> None:
        # Só o nome da ação: o resultado pode trazer conteúdo de arquivos ou da web.
        situacao = "concluída" if ok else "não concluída"
        self.notificacoes.adicionar(
            "ok" if ok else "aviso", f"{self._ferramenta}: ação {situacao}."
        )
        self._falha_avisada = self._falha_avisada or not ok
        self._ferramenta_falhou = not ok
        if not ok and (self.contexto.sem_permissao or resultado == SEM_AUTORIZACAO):
            self._barrado = True  # outro modelo esbarraria no mesmo lugar
        acao = self.registro.acoes.get(self._ferramenta)
        if ok and acao is not None and acao.nivel is not Nivel.LEITURA:
            self._alterou = True
        if not ok and self.contexto.sem_permissao:
            self.cartao_de_permissao.mostrar(
                "O Orion só acessa pastas que você liberar. Para usar outra, libere a pasta "
                "e repita o pedido.",
                "LIBERAR PASTA…",
            )
        if ok and self._ferramenta == "bom_dia":
            self.cartao_do_desk.mostrar(resultado)
        self.cabeca.pulsar(ok)
        self._executou = True
        passo = next(
            (p for p in reversed(self.linha_do_tempo.passos) if p.estado == "andamento"), None
        )
        if passo is not None:
            anterior = passo.detalhe.toPlainText().removeprefix(passo.texto).strip()
            texto = ocultar(resultado)[:LIMITE_DO_DETALHE]
            detalhe = f"{anterior}\n\nResultado ({'ok' if ok else 'falhou'}):\n{texto}"
            self.linha_do_tempo.concluir("ok" if ok else "falha", detalhe.strip())
        pedido = self._pedido
        if pedido is not None and not (pedido.comando or pedido.cancelado):
            self.linha_do_tempo.adicionar("pensando")

    @Slot(object)
    def _ao_ocultar(self, achados: Achados) -> None:
        # Só chega de novo quando o filtro acha mais do que antes.
        self.notificacoes.adicionar("aviso", f"Segredos ocultados: {resumir(achados)}.")
        self._achados = achados
        self.selo.setText(frase(len(achados)))
        self.selo.show()

    def mostrar_ocultados(self) -> None:
        QMessageBox.information(
            self,
            "Segredos ocultados",
            f"Mascarado antes de ir ao modelo neste pedido: {resumir(self._achados)}.",
        )

    MOTIVOS_DA_PARADA = {
        "limite": "Gravação parada: chegou à duração máxima. O áudio foi guardado.",
        "disco": "Gravação parada: pouco espaço em disco. O áudio foi guardado.",
        "erro": "Gravação parada por um erro de áudio. O que foi captado foi guardado.",
    }

    # --- voz ao vivo ---

    def _voz_ocupada(self) -> str:
        """O que impede a voz agora; vazio se nada. Microfone e GPU têm um dono por vez."""
        if self.gravador.ativa:
            return "Pare a gravação da reunião antes de usar a voz."
        if self.processador.estado().fase != "ocioso":
            return "Espere a transcrição da reunião terminar para usar a voz."
        return ""

    def alternar_voz(self) -> None:
        """O botão: desligada liga; ligada e quieta desliga; ouvindo termina a fala."""
        fase = self.ditado.estado().fase
        self._vigia_falhou = False
        if fase == "ouvindo":
            self.ditado.terminar()
        elif fase in ("pronta", "vigiando"):
            self.ditado.desligar()
            self.falante.desligar()
        elif fase == "desligada":
            if motivo := self._voz_ocupada():
                self.notificacoes.adicionar("aviso", motivo)
                return
            try:
                self.ditado.ligar()
            except stt.ErroDeVoz as erro:
                self.notificacoes.adicionar("aviso", str(erro), "ajustes")
                return
            try:
                self.falante.ligar()  # sem a voz baixada, só se ouve: as respostas ficam no texto
            except stt.ErroDeVoz as erro:
                self.notificacoes.adicionar("aviso", str(erro), "ajustes")
        self._atualizar_voz()

    def falar(self) -> None:
        """F9: começa a ouvir uma frase ou termina a em curso; com a voz desligada, liga."""
        if self.ditado.estado().fase == "vigiando":
            self.ditado.parar_vigia()  # o microfone passa da vigia para esta fala
        fase = self.ditado.estado().fase
        if fase == "ouvindo":
            self.ditado.terminar()
        elif fase == "pronta":
            if motivo := self._voz_ocupada():
                self.notificacoes.adicionar("aviso", motivo)
                return
            self._cortar_fala()  # o microfone não pode captar a própria voz do Orion
            try:
                self.ditado.ouvir()
            except stt.ErroDeVoz as erro:
                self.notificacoes.adicionar("aviso", str(erro))
        elif fase == "desligada":
            self.alternar_voz()  # liga; a próxima F9 fala
            return
        self._atualizar_voz()

    def _cortar_fala(self) -> bool:
        """Corta a fala que está saindo, com o anel na cabeça. Devolve se havia o que cortar."""
        if self.falante.estado().fase != "falando":
            return False
        self.falante.parar()
        self.cabeca.cortar_fala()
        return True

    def _interromper_pela_voz(self) -> None:
        """ "Orion" por cima da fala: vem da thread da escuta, então só corta o som; o anel da
        cabeça fica para o relógio da janela."""
        self.falante.parar()
        self._cortada_por_voz = True

    def _vigiar_se_for_o_caso(self, estado) -> None:
        """Liga e desliga a escuta por "Orion" conforme AJUSTES e o que ocupa o microfone."""
        quer = self.config.voz_palavra_de_ativacao and not self._voz_ocupada()
        if estado.vigia_caiu:
            self._vigia_falhou = True  # não tentar de novo em loop: quem decide é o usuário
        if estado.fase == "vigiando" and not quer:
            self.ditado.parar_vigia()
        elif estado.fase == "pronta" and quer and not self._vigia_falhou:
            try:
                self.ditado.vigiar(
                    falando=lambda: self.falante.estado().fase == "falando",
                    ecos=self.falante.ecos,
                    ao_interromper=self._interromper_pela_voz,
                )
            except stt.ErroDeVoz as erro:
                self._vigia_falhou = True
                self.notificacoes.adicionar("aviso", f"Voz: {erro}")

    def _atualizar_voz(self) -> None:
        estado = self.ditado.estado()
        if self._voz_ocupada():
            if estado.fase in ("ouvindo", "transcrevendo"):
                self.ditado.cancelar()  # uma gravação começou: o microfone é dela
            self.falante.parar()  # e a fala sairia gravada na reunião
        fala = self.falante.estado()
        if fala.mensagem:
            self.notificacoes.adicionar("aviso", f"Fala: {fala.mensagem}")
            self.falante.reconhecer()
        self._vigiar_se_for_o_caso(estado)
        if self._cortada_por_voz:
            self._cortada_por_voz = False
            self.cabeca.cortar_fala()
        if self.falante.estado().fase == "falando":
            self.cabeca.definir_voz("falando", self.falante.nivel())
        elif estado.fase == "ouvindo" or estado.acordado:
            self.cabeca.definir_voz("ouvindo")
        else:
            self.cabeca.definir_voz("")
        rotulo = "ouvindo" if estado.acordado else estado.fase
        botao = self.botao_microfone
        botao.setText(ROTULOS_DA_VOZ[rotulo])
        botao.setToolTip(DICAS_DA_VOZ[rotulo])
        botao.setEnabled(estado.fase not in ("carregando", "transcrevendo"))
        if estado.resultado == "texto":
            atual = self.entrada.toPlainText().rstrip()
            # Nunca é enviado sozinho: o usuário corrige e envia.
            self.entrada.setPlainText(f"{atual} {estado.texto}".strip())
            self.entrada.moveCursor(QTextCursor.MoveOperation.End)
            self.entrada.setFocus()
        elif estado.resultado == "erro":
            self.notificacoes.adicionar("aviso", f"Voz: {estado.mensagem}")
        if estado.resultado:
            self.ditado.reconhecer()

    def _atualizar_gravacao(self) -> None:
        self._atualizar_transcricao()
        estado = self.gravador.estado()
        if estado.ativa:
            # Na janela mais estreita o cabeçalho não comporta o texto inteiro.
            rotulo = "GRAVANDO " if self.width() >= SELO_COMPLETO_A_PARTIR_DE else ""
            self.selo_gravacao.setText(f"● {rotulo}{captura.formatar(estado.decorrido)}")
            if not self._gravando:
                self._gravando = True
                self.selo_gravacao.show()
                self.botao_microfone.hide()  # o microfone é da gravação; cede o lugar
                self.cabeca.definir_gravando(True)
            return
        if self._gravando:
            self._gravando = False
            self.selo_gravacao.hide()
            self.botao_microfone.show()
            self.cabeca.definir_gravando(False)
        if estado.parada_sozinha:
            self.gravador.reconhecer()
            texto = self.MOTIVOS_DA_PARADA.get(estado.parada_sozinha, "Gravação parada.")
            self.notificacoes.adicionar("aviso", texto)

    def _atualizar_transcricao(self) -> None:
        estado = self.processador.estado()
        em_curso = estado.fase != "ocioso"
        if em_curso:
            cheio = self.width() >= SELO_COMPLETO_A_PARTIR_DE
            progresso = f"{int(estado.progresso * 100)}%" if estado.fase == "transcrevendo" else ""
            if estado.fase == "preparando":
                texto = "PREPARANDO A TRANSCRIÇÃO" if cheio else "ATA…"
            else:
                texto = f"TRANSCREVENDO {progresso}" if cheio else f"ATA {progresso}"
            self.selo_transcricao.setText(texto)
            self.selo_transcricao.setToolTip("Transcrevendo a reunião gravada, em segundo plano")
        # Offline e gravando numa janela estreita: o aviso do modelo cede o lugar. O progresso
        # continua nas Notificações quando a ata fica pronta.
        aperto = self.width() < SELO_COMPLETO_A_PARTIR_DE and not self.tentar.isHidden()
        self.selo_transcricao.setVisible(em_curso and not aperto)
        if estado.resultado == "pronta":
            self.notificacoes.adicionar("ok", f"Ata pronta: {estado.ata.name}", "reunioes")
        elif estado.resultado == "erro":
            self.notificacoes.adicionar("erro", f"Transcrição: {estado.mensagem} Áudio guardado.")
        if estado.resultado:
            self.processador.reconhecer()

    def parar_gravacao(self) -> None:
        gravacao = self.gravador.parar()
        if gravacao is not None:
            self.notificacoes.adicionar(
                "ok", f"Gravação parada: {captura.formatar(gravacao.duracao)}. Áudio guardado."
            )
        self._atualizar_gravacao()

    @Slot(object)
    def _ao_pedir_confirmacao(self, pergunta: Pergunta) -> None:
        pedido = self._pedido
        if pedido is None or pedido.isInterruptionRequested():
            return
        self._definir_estado("confirmacao")
        self._confirmacao = Confirmacao(pergunta, len(self._achados), self)
        autorizado = self._confirmacao.exec() == QDialog.DialogCode.Accepted
        lembrar = autorizado and self._confirmacao.lembrar
        opcao = self._confirmacao.opcao_marcada
        self._confirmacao.deleteLater()
        self._confirmacao = None
        self._definir_estado("pensando")
        pedido.responder(autorizado, lembrar, opcao)

    @Slot(str, int)
    def _ao_tentar_de_novo(self, tipo: str, espera: int) -> None:
        # O aviso sai já na primeira falha, sem esperar as tentativas acabarem (RF-11).
        if tipo == "offline" and not eh_local(self._url_do_pedido()):
            self.definir_offline(True)
        self.notificacoes.adicionar(
            "aviso", f"O provedor não respondeu. Nova tentativa em {espera} s."
        )

    @Slot(str, str)
    def _ao_trocar_de_perfil(self, nome: str, tipo: str) -> None:
        """Vale só para este pedido: o perfil escolhido pelo usuário continua o mesmo."""
        local = eh_local(self.config.perfis[nome].url)
        if tipo == "offline" and local and not eh_local(self._url_do_pedido()):
            self.definir_offline(True)  # o modelo local responder não traz a internet de volta
            self._resposta_sem_internet = True
        self._perfil_da_resposta = nome
        rotulo = NOMES_DE_PERFIL[nome]
        texto = f"Sem resposta. Este pedido vai para o perfil {rotulo}."
        self.notificacoes.adicionar("aviso", texto)
        self.linha_do_tempo.concluir("falha", texto, "sem resposta")
        self.linha_do_tempo.adicionar(f"pensando (perfil {rotulo})")

    @Slot(object, int, int, bool)
    def _ao_consumir(self, perfil: Perfil, entrada: int, saida: int, estimado: bool) -> None:
        uso.registrar(perfil.nome, entrada, saida, estimado, eh_local(perfil.url))
        alcancado = uso.novo_aviso(self.config.orcamento_mensal)
        if alcancado == 1:
            self.notificacoes.adicionar(
                "aviso", "80% do orçamento de tokens do mês já foi usado.", "ajustes"
            )
        elif alcancado == 2:
            self.notificacoes.adicionar("erro", "Orçamento de tokens do mês esgotado.", "ajustes")

    @Slot(str, object, str)
    def _ao_resumir(self, texto: str, cobertas: list[dict], tipo: str) -> None:
        if self._pedido is not None and self._pedido.cancelado:
            return
        if texto:
            self.historico.guardar_resumo(texto, cobertas)
            self.linha_do_tempo.concluir("ok", ocultar(texto)[:LIMITE_DO_DETALHE])
        else:
            self.linha_do_tempo.concluir("falha", "Não consegui resumir as mensagens antigas.")
        # Sem rede, o aviso não pode esperar o pedido principal falhar também (RF-11).
        if tipo == "offline" and not eh_local(self._url_do_pedido()):
            self.definir_offline(True)
            self.notificacoes.adicionar("aviso", "O provedor não respondeu.")
        self.linha_do_tempo.adicionar("pensando")

    @Slot(str)
    def _ao_responder(self, resposta: str) -> None:
        if self._pedido.cancelado:
            self._cancelado()
            return
        if not self._pedido.comando:
            if not self._resposta_sem_internet:
                self.definir_offline(False)
            self.linha_do_tempo.concluir("ok", ocultar(resposta)[:LIMITE_DO_DETALHE], "resposta")
        self._concluir(resposta, "ocioso", self._pedido.enviar_resposta, self._perfil_da_resposta)
        if not self._pedido.comando:
            self._sugerir_pesado(desistiu(resposta))

    @Slot(str, str, int)
    def _ao_falhar(self, mensagem: str, tipo: str = "", espera: int = 0) -> None:
        if self._pedido is not None and self._pedido.cancelado:
            self._cancelado()
            return
        # No modo COMANDO a falha da ação já virou notificação.
        if not (self._falha_avisada and self._pedido is not None and self._pedido.comando):
            self.notificacoes.adicionar("erro", mensagem, "ajustes" if tipo == "chave" else None)
        if tipo == "limite":
            self.mostrar_limite(espera)
        elif tipo == "offline" and not eh_local(self._url_do_pedido()):
            self.definir_offline(True)
        self.linha_do_tempo.concluir("falha", ocultar(mensagem)[:LIMITE_DO_DETALHE], "falhou")
        if self._parcial:
            self.historico.adicionar(
                "assistant", self._parcial, enviar=False, perfil=self._perfil_da_resposta
            )
        if self._pedido is not None and self._pedido.comando:  # o pedido recusado sai do contexto
            self._tirar_do_contexto()
        self._concluir(mensagem, "erro", False)
        # Chave, limite e falta de rede têm aviso próprio, e o Pesado não os resolveria.
        if self._pedido is not None and not self._pedido.comando and not tipo:
            self._sugerir_pesado(True)

    def _concluir(
        self,
        resposta: str,
        estado: str,
        enviar: bool = True,
        perfil: str = "",
        falar: bool = True,
    ) -> None:
        self.historico.adicionar("assistant", resposta, enviar, perfil)
        # Só a resposta que deu certo é lida; erro e cancelamento ficam no texto e nas notificações.
        if falar and estado == "ocioso":
            if self._falou_em_fluxo:
                self.falante.terminar()
            else:
                self.falante.falar(resposta)
        else:
            self.falante.parar()
        self._falou_em_fluxo = False
        self._definir_estado(estado)

    def _liberar(self) -> None:
        self._pedido.deleteLater()
        self._pedido = None
        self._ocupar(False)

    def iniciar_monitor(self) -> None:
        if self.monitor is None:
            self.monitor = Monitor()
            self.relogio_de_metricas.start(1000)

    def atualizar_metricas(self) -> None:
        if self.monitor is None:
            return
        try:
            metricas = self.monitor.ler()
        except (OSError, RuntimeError, psutil.Error):
            log.debug("falha ao ler as métricas", exc_info=True)
            self.painel_sistema.sem_dados()
            return
        self.painel_sistema.atualizar(metricas)
        self.painel_gpu.atualizar(metricas)

    def paintEvent(self, evento) -> None:  # noqa: N802
        pintor = QPainter(self)
        fundo = QRadialGradient(self.rect().center(), max(self.width(), self.height()) * 0.7)
        fundo.setColorAt(0, QColor(tema.BG_GRADIENTE_A))
        fundo.setColorAt(1, QColor(tema.BG_GRADIENTE_B))
        pintor.fillRect(self.rect(), fundo)
        pintor.end()

    def _ajustar_quadros(self) -> None:
        """Parada se minimizada, devagar em segundo plano, no limite escolhido em primeiro."""
        temporizador = self.cabeca.temporizador
        if self.isMinimized():
            temporizador.stop()
        elif self.isActiveWindow():
            temporizador.start(self.cabeca.intervalo_ms)
        else:
            temporizador.start(Cabeca.INTERVALO_SEGUNDO_PLANO_MS)

    def showEvent(self, evento) -> None:  # noqa: N802
        super().showEvent(evento)
        if not self._entrou:
            self._entrou = True
            if not self.cabeca.reduzir_movimento:
                # Depois de o layout assentar; só os painéis que estiverem à vista.
                animar_entrada([p for p in self.findChildren(PainelVidro) if p.isVisible()], self)

    def changeEvent(self, evento: QEvent) -> None:  # noqa: N802
        if evento.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            self._ajustar_quadros()
            if self.isMinimized():
                if self.pulso.state() == QAbstractAnimation.State.Running:
                    self.pulso.pause()
                self.relogio_de_metricas.stop()
            else:
                if self.monitor is not None and not self.relogio_de_metricas.isActive():
                    self.relogio_de_metricas.start(1000)
                if self.pulso.state() == QAbstractAnimation.State.Paused:
                    self.pulso.resume()
        super().changeEvent(evento)

    def closeEvent(self, evento) -> None:  # noqa: N802
        # Fechar a janela nunca descarta uma reunião: para e guarda o que foi captado.
        self.relogio_de_gravacao.stop()
        if self._pedido is not None:
            self.hide()
            self._pedido.requestInterruption()
            if self._confirmacao is not None:
                self._confirmacao.reject()
            self._pedido.wait()  # limitado pelo timeout do cliente HTTP
        if self._sondagem is not None:
            self._sondagem.wait()  # limitado pelo timeout do teste
        self.painel_calendario.fechar()
        if self._sincronia is not None:
            self._sincronia.requestInterruption()
            self._sincronia.wait()
        self.gerente.fechar()  # encerra os servidores MCP e os processos filhos deles
        self.plugins.fechar()
        self.painel_clima.fechar()
        if self._desk is not None:
            self._desk.wait()  # a leitura do Outlook termina sozinha
        # Primeiro o processador: parar a gravação abaixo não pode disparar uma transcrição.
        if self.processador.estado().fase != "ocioso":
            self.hide()  # carregar o modelo não se interrompe; a espera não precisa aparecer
        self.processador.fechar()  # o que falta transcrever fica para "transcrever reunião"
        if self.painel_cerebro is not None:
            self.painel_cerebro.close()  # espera a tarefa em curso: ela mexe no índice
        self.relogio_da_voz.stop()
        self.ditado.desligar()  # solta o microfone e o modelo
        self.falante.desligar()  # e a saída de som
        # Depois do pedido: uma gravação iniciada por ele agora já está de pé e também é guardada.
        if self.gravador.parar() is not None:
            log.info("janela fechada durante a gravação; áudio guardado")
        self.relogio_de_espera.stop()
        self.relogio_de_metricas.stop()
        if self.monitor is not None:
            self.monitor.fechar()
            self.monitor = None
        super().closeEvent(evento)
