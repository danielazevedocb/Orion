"""Detector de fala (Silero) com estado, para decidir o fim de uma frase ao vivo.

Usa o modelo ONNX que o faster-whisper já traz, sem dependência nova. O invólucro do
faster-whisper zera o estado a cada chamada; aqui `h`, `c` e o contexto passam de um bloco ao
seguinte. Depende dos nomes de entrada do modelo `silero_vad_v6.onnx` do faster-whisper 1.2.1.
"""

from pathlib import Path

import numpy as np

TAXA = 16_000
BLOCO = 512  # amostras por previsão: 32 ms a 16 kHz
CONTEXTO = 64


def _caminho_do_modelo() -> Path:
    import faster_whisper

    return Path(faster_whisper.__file__).parent / "assets" / "silero_vad_v6.onnx"


class SileroVad:
    """Uma instância por escuta: o estado interno é da frase em curso."""

    def __init__(self, caminho: Path | None = None) -> None:
        import onnxruntime

        opcoes = onnxruntime.SessionOptions()
        opcoes.inter_op_num_threads = opcoes.intra_op_num_threads = 1
        opcoes.log_severity_level = 4
        self._sessao = onnxruntime.InferenceSession(
            str(caminho or _caminho_do_modelo()),
            providers=["CPUExecutionProvider"],
            sess_options=opcoes,
        )
        self.reiniciar()

    def reiniciar(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._contexto = np.zeros((1, CONTEXTO), dtype=np.float32)

    def probabilidade(self, bloco: np.ndarray) -> float:
        """Chance de haver fala neste bloco de `BLOCO` amostras float32 em 16 kHz."""
        if bloco.shape != (BLOCO,):
            raise ValueError(f"o bloco precisa ter {BLOCO} amostras")
        entrada = np.concatenate([self._contexto, bloco.reshape(1, -1)], axis=1)
        saida, self._h, self._c = self._sessao.run(
            None, {"input": entrada.astype(np.float32), "h": self._h, "c": self._c}
        )
        self._contexto = entrada[:, -CONTEXTO:]
        return float(saida.reshape(-1)[0])
