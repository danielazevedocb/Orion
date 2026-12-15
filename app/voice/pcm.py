"""Lê o PCM cru que a captura grava e o entrega como o Whisper quer: mono, 16 kHz, float32."""

from collections.abc import Callable
from pathlib import Path

import av
import numpy as np

from app.voice.captura import BYTES_POR_AMOSTRA

TAXA_DO_WHISPER = 16_000
SEGUNDOS_POR_BLOCO = 10  # lido e reamostrado aos poucos: um áudio de horas não cabe de uma vez


def quadros_de(arquivo: Path, canais: int) -> int:
    return arquivo.stat().st_size // (canais * BYTES_POR_AMOSTRA)


class Reamostrador:
    """Mistura os canais em um e reamostra para 16 kHz com o filtro do FFmpeg (via PyAV).

    Serve a quem lê um arquivo aos blocos e a quem recebe o áudio ao vivo: entra PCM de 16 bits
    intercalado, sai mono em int16.
    """

    def __init__(self, taxa: int, canais: int) -> None:
        self._taxa, self._canais = taxa, canais
        self._filtro = None
        if taxa != TAXA_DO_WHISPER:
            self._filtro = av.AudioResampler(format="s16", layout="mono", rate=TAXA_DO_WHISPER)

    @staticmethod
    def _quadros(resultado) -> list[np.ndarray]:
        return [quadro.to_ndarray().reshape(-1) for quadro in resultado]

    def alimentar(self, amostras: np.ndarray) -> list[np.ndarray]:
        # Um canal faltando no fim seria só lixo.
        amostras = amostras[: len(amostras) // self._canais * self._canais]
        if not amostras.size:
            return []
        mono = amostras.reshape(-1, self._canais).mean(axis=1).astype(np.int16)
        if self._filtro is None:
            return [mono]
        quadro = av.AudioFrame.from_ndarray(mono.reshape(1, -1), format="s16", layout="mono")
        quadro.sample_rate = self._taxa
        return self._quadros(self._filtro.resample(quadro))

    def esvaziar(self) -> list[np.ndarray]:
        """O que o filtro ainda guarda; chame no fim."""
        return [] if self._filtro is None else self._quadros(self._filtro.resample(None))


def ler_mono_16k(
    arquivo: Path, taxa: int, canais: int, cancelado: Callable[[], bool] = lambda: False
) -> np.ndarray:
    reamostrador = Reamostrador(taxa, canais)
    partes: list[np.ndarray] = []
    por_bloco = taxa * SEGUNDOS_POR_BLOCO * canais
    with arquivo.open("rb") as aberto:
        while not cancelado():
            bloco = np.fromfile(aberto, dtype=np.int16, count=por_bloco)
            if not bloco.size:
                break
            partes += reamostrador.alimentar(bloco)
    partes += reamostrador.esvaziar()
    if not partes:
        return np.zeros(0, dtype=np.float32)
    audio = np.concatenate(partes).astype(np.float32)
    partes.clear()  # solta os pedaços int16 antes do próximo passo
    audio /= 32768.0  # no lugar: uma cópia a menos de um áudio que pode ter horas
    return audio
