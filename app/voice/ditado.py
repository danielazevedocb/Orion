"""Voz ao vivo, fatia 8a: apertar para falar. O microfone vira texto na barra de chat.

Qt-free e com estado consultado pela janela, como o `Processador` das reuniões. O modelo fica
carregado enquanto a voz estiver ligada e é liberado ao desligar. Só o usuário abre o microfone:
nada aqui é uma ferramenta do modelo.
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.voice import captura, pcm, stt
from app.voice.vad import BLOCO, TAXA, SileroVad

log = logging.getLogger(__name__)

SEM_MODELO = "O modelo de voz ao vivo não foi baixado. Baixe em AJUSTES, aba Segurança, em Voz."
IDIOMA = "pt"
LIMIAR_DE_FALA = 0.5
LIMIAR_DE_SILENCIO = 0.35  # entre os dois, a leitura é incerta e nada muda
SILENCIO_DE_FIM_S = 0.9  # pausa depois da fala que encerra a frase
FALA_MAXIMA_S = 30.0
SEM_FALA_S = 6.0  # ninguém falou: a escuta desiste
SEM_AUDIO_S = 3.0  # o microfone não entregou nada: relógio de parede


@dataclass(frozen=True)
class Estado:
    fase: str = "desligada"  # desligada, carregando, pronta, ouvindo, transcrevendo
    dispositivo: str = ""  # "GPU" ou "CPU", com o modelo carregado
    resultado: str = ""  # "texto" ou "erro", até reconhecer()
    texto: str = ""
    mensagem: str = ""


class _Fim:
    """Por que a escuta acabou."""

    FALA = "fala"
    CANCELADA = "cancelada"
    SEM_FALA = "sem_fala"
    SEM_AUDIO = "sem_audio"


class Ditado:
    def __init__(
        self,
        backend: captura.Backend | None = None,
        transcritor: Callable[[], stt.Transcritor] = lambda: stt.Transcritor(modelo=stt.VOZ),
        detector: Callable[[], SileroVad] = SileroVad,
        modelo_presente: Callable[[], bool] = stt.voz_baixada,
        idioma: str = IDIOMA,
        silencio_s: float = SILENCIO_DE_FIM_S,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._backend = backend
        self._novo_transcritor = transcritor
        self._novo_detector = detector
        self._modelo_presente = modelo_presente
        self._idioma = idioma
        self._silencio_s = silencio_s
        self._relogio = relogio
        self._trava = threading.Lock()
        self._estado = Estado()
        self._transcritor: stt.Transcritor | None = None
        self._detector: SileroVad | None = None
        self._thread: threading.Thread | None = None  # a escuta em curso
        self._carga: threading.Thread | None = None
        self._terminar = threading.Event()  # o usuário encerrou a fala
        self._cancelar = threading.Event()

    # --- consulta ---

    def estado(self) -> Estado:
        with self._trava:
            return self._estado

    def reconhecer(self) -> None:
        self._mudar(resultado="", texto="", mensagem="")

    def _mudar(self, **campos) -> None:
        with self._trava:
            self._estado = Estado(**{**self._estado.__dict__, **campos})

    # --- ligar e desligar ---

    def ligar(self) -> None:
        """Carrega o modelo em segundo plano. Falhas viram `resultado == "erro"`."""
        if not self._modelo_presente():
            raise stt.ErroDeVoz(SEM_MODELO)
        with self._trava:
            if self._estado.fase != "desligada":
                return
            self._estado = Estado(fase="carregando")
        self._carga = threading.Thread(target=self._carregar, name="voz-carga", daemon=True)
        self._carga.start()

    def _carregar(self) -> None:
        transcritor = None
        try:
            transcritor = self._novo_transcritor()
            dispositivo = transcritor.carregar()
            # A primeira conta na GPU leva segundos (cuDNN): paga-se aqui, não na primeira fala.
            transcritor.transcrever(np.zeros(TAXA, dtype=np.float32), self._idioma)
            detector = self._novo_detector()
        except Exception as erro:
            log.warning("falha ao ligar a voz", exc_info=True)
            if transcritor is not None:
                transcritor.liberar()
            texto = str(erro) if isinstance(erro, stt.ErroDeVoz) else "Não consegui ligar a voz."
            self._mudar(fase="desligada", dispositivo="", resultado="erro", mensagem=texto)
            return
        with self._trava:
            if self._estado.fase != "carregando":  # desligada enquanto carregava
                desligada = True
            else:
                desligada = False
                self._transcritor, self._detector = transcritor, detector
                self._estado = Estado(fase="pronta", dispositivo=dispositivo)
        if desligada:
            transcritor.liberar()

    def desligar(self, esperar_s: float = 10.0) -> None:
        self._cancelar.set()
        for fio in (self._thread, self._carga):
            if fio is not None and fio.is_alive() and fio is not threading.current_thread():
                fio.join(esperar_s)
        with self._trava:
            transcritor, self._transcritor, self._detector = self._transcritor, None, None
            self._estado = Estado()
        if transcritor is not None:
            transcritor.liberar()

    # --- escuta ---

    def ouvir(self) -> None:
        """Abre o microfone e escuta uma frase. Lança ErroDeVoz se não puder começar."""
        with self._trava:
            if self._estado.fase != "pronta":
                raise stt.ErroDeVoz("A voz não está pronta.")
            detector = self._detector
            self._estado = Estado(fase="ouvindo", dispositivo=self._estado.dispositivo)
        self._terminar.clear()
        self._cancelar.clear()
        fila: queue.SimpleQueue = queue.SimpleQueue()
        try:
            dispositivo = self._microfone()
            fechar = self._abrir(dispositivo, lambda dados, _quadros: fila.put(dados))
        except (captura.ErroDeGravacao, stt.ErroDeVoz) as erro:
            self._voltar()  # quem chamou mostra o erro; não duplicar no estado
            raise stt.ErroDeVoz(str(erro)) from erro
        self._thread = threading.Thread(
            target=self._laco,
            args=(fila, fechar, dispositivo, detector),
            name="voz-escuta",
            daemon=True,
        )
        self._thread.start()

    def terminar(self) -> None:
        """O usuário acabou de falar: transcreve o que foi captado."""
        self._terminar.set()

    def cancelar(self) -> None:
        self._cancelar.set()

    def _voltar(self, resultado: str = "", mensagem: str = "", texto: str = "") -> None:
        self._mudar(fase="pronta", resultado=resultado, mensagem=mensagem, texto=texto)

    def _backend_atual(self) -> captura.Backend:
        if self._backend is None:
            self._backend = captura._backend_real()
        return self._backend

    def _microfone(self) -> captura.Dispositivo:
        try:
            _, microfone = self._backend_atual().dispositivos()
        except captura.ErroDeGravacao:
            raise
        except Exception as erro:
            log.warning("falha ao listar os dispositivos de áudio", exc_info=True)
            raise stt.ErroDeVoz("Não consegui consultar os dispositivos de áudio.") from erro
        if microfone is None:
            raise stt.ErroDeVoz("Não encontrei um microfone.")
        return microfone

    def _abrir(self, dispositivo, ao_receber) -> Callable[[], None]:
        try:
            return self._backend_atual().abrir(dispositivo, ao_receber)
        except captura.ErroDeGravacao:
            raise
        except Exception as erro:
            log.warning("falha ao abrir o microfone", exc_info=True)
            raise stt.ErroDeVoz(f"Não consegui abrir {dispositivo.nome}.") from erro

    def _laco(self, fila, fechar, dispositivo, detector) -> None:
        try:
            audio, fim = self._captar(fila, dispositivo, detector)
        except Exception:
            log.exception("falha inesperada na escuta")
            audio, fim = None, "erro"
        finally:
            try:
                fechar()
            except Exception:
                log.warning("falha ao fechar o microfone", exc_info=True)
        if fim == _Fim.FALA:
            self._transcrever(audio)
        elif fim == _Fim.CANCELADA:
            self._voltar()
        elif fim == _Fim.SEM_FALA:
            self._voltar("erro", "Não ouvi nenhuma fala.")
        elif fim == _Fim.SEM_AUDIO:
            self._voltar("erro", "O microfone não enviou áudio.")
        else:
            self._voltar("erro", "Falha ao escutar.")

    def _captar(self, fila, dispositivo, detector) -> tuple[np.ndarray, str]:
        reamostrador = pcm.Reamostrador(dispositivo.taxa, dispositivo.canais)
        detector.reiniciar()
        pedacos: list[np.ndarray] = []
        pendente = np.zeros(0, dtype=np.float32)  # o que ainda não completou um bloco do VAD
        amostras = 0
        visto_fala, silencio = False, 0
        ultimo_audio = self._relogio()
        while True:
            if self._cancelar.is_set():
                return np.zeros(0, dtype=np.float32), _Fim.CANCELADA
            if self._terminar.is_set():
                break
            try:
                dados = fila.get(timeout=0.05)
            except queue.Empty:
                if self._relogio() - ultimo_audio >= SEM_AUDIO_S:
                    return np.zeros(0, dtype=np.float32), _Fim.SEM_AUDIO
                continue
            ultimo_audio = self._relogio()
            bruto = np.frombuffer(dados, dtype=np.int16)
            for parte in reamostrador.alimentar(bruto):
                voz = parte.astype(np.float32) / 32768.0
                pedacos.append(voz)
                amostras += len(voz)
                pendente = np.concatenate([pendente, voz])
                while len(pendente) >= BLOCO:
                    probabilidade = detector.probabilidade(pendente[:BLOCO])
                    pendente = pendente[BLOCO:]
                    if probabilidade >= LIMIAR_DE_FALA:
                        visto_fala, silencio = True, 0
                    elif probabilidade < LIMIAR_DE_SILENCIO and visto_fala:
                        silencio += 1
            if visto_fala and silencio * BLOCO / TAXA >= self._silencio_s:
                break
            if amostras / TAXA >= FALA_MAXIMA_S:
                break
            if not visto_fala and amostras / TAXA >= SEM_FALA_S:
                return np.zeros(0, dtype=np.float32), _Fim.SEM_FALA
        pedacos += [p.astype(np.float32) / 32768.0 for p in reamostrador.esvaziar()]
        audio = np.concatenate(pedacos) if pedacos else np.zeros(0, dtype=np.float32)
        return audio, _Fim.FALA if visto_fala else _Fim.SEM_FALA

    def _transcrever(self, audio: np.ndarray) -> None:
        self._mudar(fase="transcrevendo")
        try:
            with self._trava:
                transcritor = self._transcritor
            if transcritor is None or self._cancelar.is_set():
                self._voltar()
                return
            trechos = transcritor.transcrever(audio, self._idioma, cancelado=self._cancelar.is_set)
            texto = " ".join(t.texto for t in trechos).strip()
        except Exception as erro:
            log.warning("falha ao transcrever a fala", exc_info=True)
            texto_erro = str(erro) if isinstance(erro, stt.ErroDeVoz) else "Falha ao transcrever."
            self._voltar("erro", texto_erro)
            return
        if self._cancelar.is_set():
            self._voltar()
        elif texto:
            self._voltar("texto", texto=texto)
        else:
            self._voltar("erro", "Não entendi o que foi dito.")
