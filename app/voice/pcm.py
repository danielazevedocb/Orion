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


def ler_mono_16k(
    arquivo: Path, taxa: int, canais: int, cancelado: Callable[[], bool] = lambda: False
) -> np.ndarray:
    """Mistura os canais em um e reamostra com o filtro do FFmpeg (via PyAV)."""
    reamostrador = None
    if taxa != TAXA_DO_WHISPER:
        reamostrador = av.AudioResampler(format="s16", layout="mono", rate=TAXA_DO_WHISPER)
    partes: list[np.ndarray] = []

    def guardar(quadros) -> None:
        for quadro in quadros:
            partes.append(quadro.to_ndarray().reshape(-1))

    por_bloco = taxa * SEGUNDOS_POR_BLOCO * canais
    with arquivo.open("rb") as aberto:
        while not cancelado():
            bloco = np.fromfile(aberto, dtype=np.int16, count=por_bloco)
            bloco = bloco[: len(bloco) // canais * canais]  # um canal faltando seria só lixo
            if not bloco.size:
                break
            mono = bloco.reshape(-1, canais).mean(axis=1).astype(np.int16)
            if reamostrador is None:
                partes.append(mono)
                continue
            quadro = av.AudioFrame.from_ndarray(mono.reshape(1, -1), format="s16", layout="mono")
            quadro.sample_rate = taxa
            guardar(reamostrador.resample(quadro))
    if reamostrador is not None:
        guardar(reamostrador.resample(None))  # esvazia o que o filtro ainda guarda
    if not partes:
        return np.zeros(0, dtype=np.float32)
    audio = np.concatenate(partes).astype(np.float32)
    partes.clear()  # solta os pedaços int16 antes do próximo passo
    audio /= 32768.0  # no lugar: uma cópia a menos de um áudio que pode ter horas
    return audio
