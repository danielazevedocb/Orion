"""Leitura de CPU, RAM e GPU NVIDIA.

CPU e RAM vêm do psutil. A CPU é o tempo ocupado, o mesmo número que o Gerenciador de Tarefas
mostra no Windows 11 atual (e não o contador '% Processor Utility', que considera a frequência).
"""

import logging
from dataclasses import dataclass

import psutil
import pynvml

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Gpu:
    """Campos que a placa não informa ficam como None."""

    uso: float | None = None
    vram_usada: int | None = None
    vram_total: int | None = None
    temperatura: int | None = None


class LeitorGpu:
    """Primeira GPU NVIDIA, via NVML."""

    def __init__(self) -> None:
        self._placa = None
        self._iniciado = False
        try:
            pynvml.nvmlInit()
            self._iniciado = True
            self._placa = pynvml.nvmlDeviceGetHandleByIndex(0)
        except pynvml.NVMLError as erro:
            log.info("GPU NVIDIA não detectada: %s", erro)

    def _memoria(self):
        # A versão 2 separa a memória reservada pelo driver, como o nvidia-smi faz.
        try:
            return pynvml.nvmlDeviceGetMemoryInfo(self._placa, version=pynvml.nvmlMemory_v2)
        except pynvml.NVMLError:  # driver antigo: a versão 1 soma a reserva ao uso
            return pynvml.nvmlDeviceGetMemoryInfo(self._placa)

    def ler(self) -> Gpu | None:
        """None quando não há GPU NVIDIA."""
        if self._placa is None:
            return None

        def campo(consultar):
            try:
                return consultar()
            except pynvml.NVMLError:
                return None

        memoria = campo(self._memoria)
        return Gpu(
            uso=campo(lambda: pynvml.nvmlDeviceGetUtilizationRates(self._placa).gpu),
            vram_usada=memoria.used if memoria else None,
            vram_total=memoria.total if memoria else None,
            temperatura=campo(
                lambda: pynvml.nvmlDeviceGetTemperature(self._placa, pynvml.NVML_TEMPERATURE_GPU)
            ),
        )

    def fechar(self) -> None:
        if self._iniciado:
            self._iniciado = False
            self._placa = None
            try:
                pynvml.nvmlShutdown()
            except pynvml.NVMLError:
                log.debug("falha ao encerrar o NVML", exc_info=True)


@dataclass(frozen=True)
class Metricas:
    cpu: float
    ram_percentual: float
    ram_usada: int
    ram_total: int
    gpu: Gpu | None


class Monitor:
    def __init__(self) -> None:
        psutil.cpu_percent(None)  # a primeira chamada só marca o início
        self._gpu = LeitorGpu()

    def ler(self) -> Metricas:
        memoria = psutil.virtual_memory()
        return Metricas(
            cpu=psutil.cpu_percent(None),  # desde a leitura anterior
            ram_percentual=memoria.percent,
            ram_usada=memoria.total - memoria.available,
            ram_total=memoria.total,
            gpu=self._gpu.ler(),
        )

    def fechar(self) -> None:
        self._gpu.fechar()
