"""Log em %LOCALAPPDATA%\\Orion\\logs, com segredos mascarados e retenção em dias."""

import logging
import os
import time
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from app.filtro import ocultar

log = logging.getLogger(__name__)

ARQUIVO = "orion.log"
FORMATO = "%(asctime)s %(levelname)s %(name)s %(message)s"
# Bibliotecas que registram endereços completos, com o que foi pesquisado.
_BARULHENTAS = ("ddgs", "primp", "httpx", "httpx2", "httpcore", "httpcore2")


class FormatoSemSegredos(logging.Formatter):
    """Mascara o texto final, inclusive o das exceções."""

    def format(self, registro: logging.LogRecord) -> str:
        return ocultar(super().format(registro))


def pasta() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    return Path(base) / "Orion" / "logs"


def apagar_antigos(dias: int) -> None:
    limite = time.time() - dias * 86400
    for arquivo in pasta().glob(f"{ARQUIVO}*"):
        try:
            if arquivo.stat().st_mtime < limite:
                arquivo.unlink()
        except OSError:
            log.warning("não foi possível apagar o log antigo %s", arquivo.name)


def encerrar() -> None:
    """Fecha os arquivos de log: no Windows, um arquivo aberto não pode ser apagado."""
    raiz = logging.getLogger()
    for destino in [d for d in raiz.handlers if isinstance(d, logging.FileHandler)]:
        raiz.removeHandler(destino)
        destino.close()


def configurar(dias: int) -> None:
    """Chamado só pelo ponto de entrada: importar o app não grava nada em disco."""
    formato = FormatoSemSegredos(FORMATO)
    destinos: list[logging.Handler] = [logging.StreamHandler()]
    problema = None
    try:
        pasta().mkdir(parents=True, exist_ok=True)
        apagar_antigos(dias)
        destinos.append(
            TimedRotatingFileHandler(
                pasta() / ARQUIVO,
                when="midnight",
                backupCount=dias,
                encoding="utf-8",
                delay=True,
            )
        )
    except OSError as erro:
        problema = erro
    for destino in destinos:
        destino.setFormatter(formato)
    logging.basicConfig(level=logging.INFO, handlers=destinos, force=True)
    for nome in _BARULHENTAS:
        logging.getLogger(nome).setLevel(logging.WARNING)
    if problema:
        log.warning("sem log em arquivo: %s", problema)
