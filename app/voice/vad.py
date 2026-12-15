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


LIMIAR_DE_FALA = 0.5
LIMIAR_DE_SILENCIO = 0.35  # entre os dois, a leitura é incerta e nada muda


class Segmentador:
    """Corta o áudio contínuo em falas: uma de cada vez, da primeira voz até a pausa.

    Guarda uma folga antes do começo, para não comer a primeira sílaba, e descarta o que é curto
    demais (estalo) ou longo demais (conversa, música): quem chama só recebe frases plausíveis.
    """

    def __init__(
        self,
        detector,
        silencio_s: float = 0.6,
        folga_s: float = 0.3,
        fala_minima_s: float = 0.3,
        maxima_s: float = 10.0,
    ) -> None:
        self._detector = detector
        self._silencio_s, self._fala_minima_s, self._maxima_s = silencio_s, fala_minima_s, maxima_s
        self._folga = max(1, int(folga_s * TAXA / BLOCO))
        self.reiniciar()

    def reiniciar(self) -> None:
        self._detector.reiniciar()
        self._pendente = np.zeros(0, dtype=np.float32)
        self._anel: list[np.ndarray] = []
        self._blocos: list[np.ndarray] = []
        self._em_fala = False
        self._ignorando = False  # uma fala longa demais: espera a pausa antes de voltar a ouvir
        self._silencio = 0
        self._de_fala = 0

    def _fim(self) -> np.ndarray | None:
        fala = self._de_fala * BLOCO / TAXA >= self._fala_minima_s
        audio = np.concatenate(self._blocos) if self._blocos and fala else None
        self._blocos, self._em_fala, self._silencio, self._de_fala = [], False, 0, 0
        return audio

    def alimentar(self, audio: np.ndarray) -> list[np.ndarray]:
        """Devolve as falas que terminaram com este trecho (quase sempre nenhuma)."""
        prontas: list[np.ndarray] = []
        self._pendente = np.concatenate([self._pendente, audio])
        while len(self._pendente) >= BLOCO:
            bloco, self._pendente = self._pendente[:BLOCO], self._pendente[BLOCO:]
            p = self._detector.probabilidade(bloco)
            falando = p >= LIMIAR_DE_FALA
            quieto = p < LIMIAR_DE_SILENCIO
            if self._ignorando:
                self._silencio = self._silencio + 1 if quieto else 0
                if self._silencio * BLOCO / TAXA >= self._silencio_s:
                    self._ignorando, self._silencio = False, 0
                continue
            if not self._em_fala:
                self._anel = [*self._anel, bloco][-self._folga :]
                if falando:
                    self._em_fala, self._blocos = True, list(self._anel)
                    self._anel, self._de_fala, self._silencio = [], 1, 0
                continue
            self._blocos.append(bloco)
            if falando:
                self._de_fala += 1
                self._silencio = 0
            elif quieto:
                self._silencio += 1
            if len(self._blocos) * BLOCO / TAXA > self._maxima_s:
                self._blocos, self._em_fala, self._de_fala = [], False, 0
                self._ignorando, self._silencio = True, 0
            elif self._silencio * BLOCO / TAXA >= self._silencio_s:
                if (fala := self._fim()) is not None:
                    prontas.append(fala)
        return prontas
