"""Sinais de falta de rede: o aviso do Windows e um teste do provedor."""

from PySide6.QtCore import QThread, Signal
from PySide6.QtNetwork import QNetworkInformation
from PySide6.QtWidgets import QWidget

from app.config import Perfil
from app.llm import testar_conexao, tipo_de_erro, traduzir_erro


def informacao() -> QNetworkInformation | None:
    """None quando o sistema não informa; aí só a falha de um pedido revela a falta de rede."""
    return QNetworkInformation.instance() if QNetworkInformation.loadDefaultBackend() else None


def desligada(rede: QNetworkInformation | None) -> bool:
    """Nenhuma conexão: nem adianta testar o provedor."""
    return rede is not None and rede.reachability() == QNetworkInformation.Reachability.Disconnected


def sem_internet(rede: QNetworkInformation | None) -> bool:
    """Desligada, ou ligada só à rede local (roteador sem internet).

    O Windows pode errar aqui; por isso isto só acende o aviso, e nunca bloqueia um pedido.
    """
    alcance = QNetworkInformation.Reachability
    sem = (alcance.Disconnected, alcance.Local, alcance.Site)
    return rede is not None and rede.reachability() in sem


class Sondagem(QThread):
    terminou = Signal(bool, str, str)  # continua sem conexão; mensagem e tipo do erro, se houve

    def __init__(self, perfil: Perfil, parent: QWidget) -> None:
        super().__init__(parent)
        self.perfil = perfil

    def run(self) -> None:
        try:
            testar_conexao(self.perfil)
        except Exception as erro:  # qualquer falha vira resposta para a janela
            tipo = tipo_de_erro(erro)
            self.terminou.emit(tipo == "offline", traduzir_erro(erro), tipo)
        else:
            self.terminou.emit(False, "", "")
