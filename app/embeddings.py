"""Busca por significado: vetores de texto com o multilingual-e5-small, rodando neste computador.

O modelo (118 MB, MIT) só é baixado por clique em AJUSTES. Sem ele o Cérebro continua buscando por
texto. Nada daqui importa o onnxruntime ou o tokenizers ao ser carregado.
"""

import logging
import threading
from pathlib import Path

import numpy as np

from app.voice import stt

log = logging.getLogger(__name__)

REPOSITORIO = "Xenova/multilingual-e5-small"
ARQUIVOS = ("onnx/model_quantized.onnx", "tokenizer.json")
TAMANHO = "118 MB"
DIMENSOES = 384
TOKENS_MAXIMOS = 256  # o modelo foi treinado com até 512; trechos de ~700 caracteres cabem folgados
LOTE = 8


class ErroDeModelo(Exception):
    """Mensagem pronta para mostrar ao usuário."""


def pasta() -> Path:
    return stt.pasta_dos_modelos() / "embeddings" / "multilingual-e5-small"


def modelo_baixado() -> bool:
    return all((pasta() / arquivo).is_file() for arquivo in ARQUIVOS)


def baixar_modelo() -> None:
    """Único ponto de rede da busca por significado. Só roda por pedido do usuário."""
    from huggingface_hub import hf_hub_download

    destino = pasta()
    destino.mkdir(parents=True, exist_ok=True)
    try:
        for arquivo in ARQUIVOS:
            hf_hub_download(REPOSITORIO, arquivo, local_dir=destino)
    except Exception as erro:
        log.warning("falha ao baixar o modelo de busca", exc_info=True)
        raise ErroDeModelo("Não consegui baixar o modelo de busca. Confira a internet.") from erro


class Incorporador:
    """Texto vira vetor unitário de 384 números; o cosseno é o produto escalar."""

    def __init__(self) -> None:
        self._sessao = None
        self._tokenizador = None
        self._trava = threading.Lock()

    def carregar(self) -> None:
        if self._sessao is not None:
            return
        import onnxruntime
        from tokenizers import Tokenizer

        base = pasta()
        try:
            tokenizador = Tokenizer.from_file(str(base / "tokenizer.json"))
            tokenizador.enable_truncation(max_length=TOKENS_MAXIMOS)
            tokenizador.enable_padding(pad_id=1, pad_token="<pad>")  # <pad> do XLM-RoBERTa
            opcoes = onnxruntime.SessionOptions()
            opcoes.log_severity_level = 4
            self._sessao = onnxruntime.InferenceSession(
                str(base / ARQUIVOS[0]), opcoes, providers=["CPUExecutionProvider"]
            )
            self._tokenizador = tokenizador
        except Exception as erro:
            log.warning("falha ao carregar o modelo de busca", exc_info=True)
            raise ErroDeModelo("Não consegui carregar o modelo de busca.") from erro

    def vetores(self, textos: list[str], tipo: str) -> np.ndarray:
        """`tipo` é "query" (a pergunta) ou "passage" (o texto guardado): o modelo os diferencia."""
        if not textos:
            return np.zeros((0, DIMENSOES), dtype=np.float32)
        with self._trava:
            self.carregar()
            saidas = []
            for inicio in range(0, len(textos), LOTE):
                lote = [f"{tipo}: {t}" for t in textos[inicio : inicio + LOTE]]
                codificados = self._tokenizador.encode_batch(lote)
                ids = np.array([c.ids for c in codificados], dtype=np.int64)
                mascara = np.array([c.attention_mask for c in codificados], dtype=np.int64)
                entradas = {
                    "input_ids": ids,
                    "attention_mask": mascara,
                    "token_type_ids": np.zeros_like(ids),
                }
                oculto = self._sessao.run(None, entradas)[0]
                peso = mascara[..., None].astype(np.float32)
                media = (oculto * peso).sum(axis=1) / peso.sum(axis=1)
                saidas.append(media / np.linalg.norm(media, axis=1, keepdims=True))
        return np.concatenate(saidas).astype(np.float32)


_compartilhado: Incorporador | None = None
_trava_compartilhado = threading.Lock()


def compartilhado() -> Incorporador | None:
    """Um só por processo (carregar leva cerca de 1 s). None se o modelo não foi baixado."""
    global _compartilhado
    if not modelo_baixado():
        return None
    with _trava_compartilhado:
        if _compartilhado is None:
            _compartilhado = Incorporador()
        return _compartilhado


def liberar() -> None:
    global _compartilhado
    with _trava_compartilhado:
        _compartilhado = None
