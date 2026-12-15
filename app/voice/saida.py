"""Saída de som: toca PCM de 16 bits mono, aos poucos, para a fala poder ser cortada."""

import logging
from typing import Protocol

from app.voice.stt import ErroDeVoz

log = logging.getLogger(__name__)


class Fluxo(Protocol):
    def escrever(self, dados: bytes) -> None:
        """Bloqueia até o som caber no buffer da placa."""

    def fechar(self) -> None:
        """Corta o que ainda não tocou."""


class Saida(Protocol):
    def abrir(self, taxa: int) -> Fluxo: ...


class _FluxoPyAudio:
    def __init__(self, pa, fluxo) -> None:
        self._pa, self._fluxo = pa, fluxo

    def escrever(self, dados: bytes) -> None:
        self._fluxo.write(dados)

    def fechar(self) -> None:
        try:
            self._fluxo.close()
        finally:
            self._pa.terminate()


class PyAudioWPatch:
    """Windows: a saída padrão, pela biblioteca que já grava as reuniões."""

    def abrir(self, taxa: int) -> Fluxo:
        import pyaudiowpatch as pa

        p = pa.PyAudio()
        try:
            fluxo = p.open(format=pa.paInt16, channels=1, rate=taxa, output=True)
        except Exception as erro:
            p.terminate()
            log.warning("falha ao abrir a saída de som", exc_info=True)
            raise ErroDeVoz("Não consegui abrir a saída de som.") from erro
        return _FluxoPyAudio(p, fluxo)


def saida_real() -> Saida:
    return PyAudioWPatch()
