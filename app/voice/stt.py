"""Fala para texto com o faster-whisper. Serve às reuniões (fase 7) e, depois, à voz (fase 8).

Nada daqui importa o faster-whisper ao ser carregado: o módulo pesa segundos e só importa a quem
transcreve.
"""

import functools
import gc
import logging
import os
import sysconfig
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModeloDeVoz:
    nome: str  # o nome que o faster-whisper conhece
    repositorio: str  # nome da pasta no cache
    tamanho: str


# Reuniões: o mais preciso, carregado só enquanto transcreve. Voz ao vivo: menor, fica carregado
# enquanto a voz estiver ligada.
REUNIAO = ModeloDeVoz("large-v3-turbo", "mobiuslabsgmbh--faster-whisper-large-v3-turbo", "1,6 GB")
VOZ = ModeloDeVoz("small", "Systran--faster-whisper-small", "0,5 GB")
MODELO, REPOSITORIO, TAMANHO_DO_MODELO = REUNIAO.nome, REUNIAO.repositorio, REUNIAO.tamanho
IDIOMAS = {"pt": "Português", "en": "Inglês", "es": "Espanhol", "auto": "Detectar sozinho"}
_ERROS_DE_GPU = ("cublas", "cudnn", "cuda", "cudart")


class ErroDeVoz(Exception):
    """Mensagem pronta para mostrar ao usuário."""


@dataclass(frozen=True)
class Trecho:
    inicio: float  # segundos desde o começo da faixa
    fim: float
    texto: str


def pasta_dos_modelos() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    return Path(base) / "Orion" / "modelos"


def _baixado(modelo: ModeloDeVoz) -> bool:
    """Sem importar nada pesado: procura o arquivo do modelo no cache."""
    padrao = f"models--{modelo.repositorio}/snapshots/*/model.bin"
    return any(pasta_dos_modelos().glob(padrao))


def modelo_baixado() -> bool:
    return _baixado(REUNIAO)


def voz_baixada() -> bool:
    return _baixado(VOZ)


def _baixar(modelo: ModeloDeVoz) -> None:
    """Único ponto que usa a rede. Só roda por pedido do usuário, em AJUSTES."""
    from faster_whisper.utils import download_model

    pasta = pasta_dos_modelos()
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        download_model(modelo.nome, cache_dir=str(pasta))
    except Exception as erro:
        log.warning("falha ao baixar o modelo de voz", exc_info=True)
        raise ErroDeVoz("Não consegui baixar o modelo de voz. Confira a internet.") from erro


def baixar_modelo() -> None:
    _baixar(REUNIAO)


def baixar_voz() -> None:
    _baixar(VOZ)


_dlls_liberadas = False


def _liberar_dlls_da_nvidia() -> None:
    """No Windows, as bibliotecas CUDA do pip não estão no caminho de busca das DLLs."""
    global _dlls_liberadas
    if _dlls_liberadas:
        return
    _dlls_liberadas = True
    base = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
    for pasta in base.glob("*/bin"):
        os.add_dll_directory(str(pasta))
        os.environ["PATH"] = f"{pasta}{os.pathsep}{os.environ.get('PATH', '')}"


Fabrica = Callable[[str, str, str], object]  # (dispositivo, tipo de cálculo, pasta) → modelo


def _fabrica_real(dispositivo: str, calculo: str, pasta: str, modelo: str = MODELO):
    _liberar_dlls_da_nvidia()
    from faster_whisper import WhisperModel

    # local_files_only: transcrever nunca baixa nada sozinho.
    return WhisperModel(
        modelo, device=dispositivo, compute_type=calculo, download_root=pasta, local_files_only=True
    )


class Transcritor:
    """Um modelo carregado por vez, liberado no fim: a GPU não é do Orion o tempo todo."""

    def __init__(self, fabrica: Fabrica | None = None, modelo: ModeloDeVoz = REUNIAO) -> None:
        self._fabrica = fabrica or functools.partial(_fabrica_real, modelo=modelo.nome)
        self._modelo = None
        self.dispositivo = ""  # "GPU" ou "CPU", depois de carregar

    def carregar(self, so_cpu: bool = False) -> str:
        pasta = str(pasta_dos_modelos())
        if not so_cpu:
            try:
                self._modelo = self._fabrica("cuda", "int8_float16", pasta)
                self.dispositivo = "GPU"
                return self.dispositivo
            except Exception:
                log.warning("sem GPU para o modelo de voz; usando a CPU", exc_info=True)
        try:
            self._modelo = self._fabrica("cpu", "int8", pasta)
        except Exception as erro:
            log.warning("falha ao carregar o modelo de voz", exc_info=True)
            raise ErroDeVoz("Não consegui carregar o modelo de voz.") from erro
        self.dispositivo = "CPU"
        return self.dispositivo

    def transcrever(
        self,
        audio: np.ndarray,
        idioma: str | None,
        ao_progresso: Callable[[float], None] = lambda _: None,
        cancelado: Callable[[], bool] = lambda: False,
        dica: str | None = None,
    ) -> list[Trecho]:
        """Texto com o tempo de cada trecho. Cai para a CPU se a GPU falhar na primeira conta.

        `dica` é um texto que puxa o vocabulário do modelo (o nome "Orion", por exemplo).
        """
        if self._modelo is None:
            self.carregar()
        try:
            return self._rodar(audio, idioma, ao_progresso, cancelado, dica)
        except RuntimeError as erro:
            # Uma DLL CUDA faltando só aparece ao calcular, não ao carregar.
            if self.dispositivo != "GPU" or not any(
                nome in str(erro).lower() for nome in _ERROS_DE_GPU
            ):
                raise
            log.warning("a GPU falhou ao transcrever; repetindo na CPU", exc_info=True)
            self.liberar()
            self.carregar(so_cpu=True)
            return self._rodar(audio, idioma, ao_progresso, cancelado, dica)

    def _rodar(self, audio, idioma, ao_progresso, cancelado, dica=None) -> list[Trecho]:
        segmentos, info = self._modelo.transcribe(
            audio,
            language=None if idioma in (None, "auto") else idioma,
            vad_filter=True,
            condition_on_previous_text=False,  # evita repetir a mesma frase em silêncio
            initial_prompt=dica,
        )
        trechos = []
        total = max(float(info.duration), 0.001)
        for segmento in segmentos:  # o trabalho acontece aqui, segmento a segmento
            if cancelado():
                break
            if texto := segmento.text.strip():
                trechos.append(Trecho(float(segmento.start), float(segmento.end), texto))
            ao_progresso(min(1.0, float(segmento.end) / total))
        return trechos

    def liberar(self) -> None:
        self._modelo = None
        self.dispositivo = ""
        gc.collect()  # o CTranslate2 devolve a VRAM quando o objeto é destruído
