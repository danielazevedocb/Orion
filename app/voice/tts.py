"""Texto para fala (v2, fase 8b): o Orion lê a resposta em voz alta, frase por frase.

O motor é o Piper (`piper-tts`, GPL-3.0-or-later), isolado em `MotorPiper`: trocá-lo não mexe no
resto. Quem fala é um par de threads: uma sintetiza a próxima frase enquanto a outra toca a atual.
Qt-free; a janela só alimenta o texto e consulta o estado.
"""

import logging
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from app.voice import saida as som
from app.voice import stt
from app.voice.stt import ErroDeVoz

log = logging.getLogger(__name__)

VOZ_PADRAO = "pt_BR-faber-medium"  # CC0; 63 MB
TAMANHO_DA_VOZ = "63 MB"
FRASE_MAXIMA = 300  # caracteres; acima disso corta na vírgula
FRASE_MINIMA = 12  # um pedaço mais curto cola na frase seguinte
FATIA_S = 0.1  # o som vai à placa em fatias: parar corta em até este tempo
GANHO_DO_NIVEL = 3.0  # a voz normal tem RMS por volta de 0,1 a 0,2 da escala cheia
ECO_S = 60.0  # por quanto tempo uma frase falada ainda pode voltar pelo microfone
_URL = re.compile(r"https?://\S+")
_BLOCO_DE_CODIGO = re.compile(r"```.*?```", re.DOTALL)
_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])\s+|\n+")


# --- texto ---


def limpar(texto: str) -> str:
    """Tira o que é marcação e não se lê: código, endereços, asteriscos, cabeçalhos."""
    texto = _BLOCO_DE_CODIGO.sub(" ", texto)
    texto = _URL.sub("link", texto)
    texto = re.sub(r"`([^`]*)`", r"\1", texto)
    texto = re.sub(r"(?m)^\s{0,3}(?:#{1,6}|>|[-*+]|\d+[.)])\s+", "", texto)
    texto = re.sub(r"[*_~]{1,3}([^*_~\n]+)[*_~]{1,3}", r"\1", texto)
    return re.sub(r"\s*\n\s*", "\n", texto).strip()


def _cortar(frase: str) -> list[str]:
    if len(frase) <= FRASE_MAXIMA:
        return [frase]
    partes, atual = [], ""
    for pedaco in re.split(r"(?<=[,;:])\s+", frase):
        while len(pedaco) > FRASE_MAXIMA:  # sem pontuação nenhuma: corta no espaço
            corte = pedaco.rfind(" ", 0, FRASE_MAXIMA) or FRASE_MAXIMA
            partes.append(pedaco[:corte])
            pedaco = pedaco[corte:].strip()
        if atual and len(atual) + len(pedaco) + 1 > FRASE_MAXIMA:
            partes.append(atual)
            atual = ""
        atual = f"{atual} {pedaco}".strip()
    return [*partes, atual] if atual else partes


def frases(texto: str) -> list[str]:
    """Frases prontas para falar; pedaços muito curtos se juntam à seguinte."""
    prontas: list[str] = []
    cola = ""
    for bruta in _FIM_DE_FRASE.split(limpar(texto)):
        frase = f"{cola} {bruta}".strip()
        if not frase:
            continue
        if len(frase) < FRASE_MINIMA:
            cola = frase
            continue
        cola = ""
        prontas += _cortar(frase)
    if cola:
        prontas.append(cola)
    return [f for f in prontas if re.search(r"\w", f)]


class Fatiador:
    """Recebe o texto aos pedaços, como o modelo escreve, e entrega as frases já completas."""

    def __init__(self) -> None:
        self._resto = ""

    def alimentar(self, pedaco: str) -> list[str]:
        self._resto += pedaco
        achadas = list(_FIM_DE_FRASE.finditer(self._resto))
        if not achadas:
            return []
        corte = achadas[-1].end()
        pronto, self._resto = self._resto[:corte], self._resto[corte:]
        # Um bloco de código aberto não se lê: espera o fechamento.
        if pronto.count("```") % 2:
            self._resto = pronto + self._resto
            return []
        return frases(pronto)

    def final(self) -> list[str]:
        resto, self._resto = self._resto, ""
        return frases(resto)


# --- voz ---


def pasta_das_vozes() -> Path:
    return stt.pasta_dos_modelos() / "vozes"


def voz_baixada(nome: str = VOZ_PADRAO) -> bool:
    pasta = pasta_das_vozes()
    return (pasta / f"{nome}.onnx").is_file() and (pasta / f"{nome}.onnx.json").is_file()


def baixar_voz(nome: str = VOZ_PADRAO) -> None:
    """Único ponto de rede da fala. Só roda por pedido do usuário, em AJUSTES."""
    from piper_tts import download_voices

    pasta = pasta_das_vozes()
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        download_voices.download_voice(nome, pasta)
    except Exception as erro:
        log.warning("falha ao baixar a voz", exc_info=True)
        raise ErroDeVoz("Não consegui baixar a voz. Confira a internet.") from erro


class Motor(Protocol):
    taxa: int

    def carregar(self) -> None: ...
    def sintetizar(self, frase: str) -> Iterator[bytes]: ...
    def liberar(self) -> None: ...


class MotorPiper:
    taxa = 22_050

    def __init__(self, nome: str = VOZ_PADRAO) -> None:
        self._nome = nome
        self._voz = None

    def carregar(self) -> None:
        from piper_tts import PiperVoice

        caminho = pasta_das_vozes() / f"{self._nome}.onnx"
        try:
            self._voz = PiperVoice.load(caminho)  # só arquivos locais: nunca baixa nada
        except Exception as erro:
            log.warning("falha ao carregar a voz", exc_info=True)
            raise ErroDeVoz("Não consegui carregar a voz.") from erro
        self.taxa = int(self._voz.config.sample_rate)

    def sintetizar(self, frase: str) -> Iterator[bytes]:
        for pedaco in self._voz.synthesize(frase):
            yield pedaco.audio_int16_bytes

    def liberar(self) -> None:
        self._voz = None


# --- falante ---


@dataclass(frozen=True)
class Estado:
    fase: str = "desligada"  # desligada, carregando, pronta, falando
    mensagem: str = ""  # erro, até reconhecer()


_FIM = object()


class Falante:
    def __init__(
        self,
        motor: Callable[[], Motor] = MotorPiper,
        saida: Callable[[], som.Saida] = som.saida_real,
        modelo_presente: Callable[[], bool] = voz_baixada,
    ) -> None:
        self._novo_motor = motor
        self._nova_saida = saida
        self._modelo_presente = modelo_presente
        self._trava = threading.Lock()
        self._estado = Estado()
        self._motor: Motor | None = None
        self._fatiador = Fatiador()
        self._texto: queue.Queue = queue.Queue()  # (geração, frase)
        self._audio: queue.Queue = queue.Queue(maxsize=3)  # (geração, taxa, pcm) ou _FIM
        self._geracao = 0  # parar() a muda: o que é de uma geração antiga é descartado
        self._pendentes = 0  # frases na fila ou tocando
        self._nivel = 0.0  # força da fatia que está tocando, de 0 a 1
        self._ditas: deque[tuple[float, str]] = deque(maxlen=12)  # (quando, frase)
        self._threads: list[threading.Thread] = []

    # --- consulta ---

    def estado(self) -> Estado:
        with self._trava:
            return self._estado

    def reconhecer(self) -> None:
        self._mudar(mensagem="")

    def nivel(self) -> float:
        """Força do som que sai agora, de 0 a 1: a cabeça acompanha a voz."""
        return self._nivel if self.estado().fase == "falando" else 0.0

    def ecos(self) -> tuple[str, ...]:
        """Frases faladas há pouco: o microfone pode ouvi-las de volta, e quem escuta as ignora."""
        limite = time.monotonic() - ECO_S
        with self._trava:
            return tuple(frase for quando, frase in self._ditas if quando >= limite)

    def _mudar(self, **campos) -> None:
        with self._trava:
            self._estado = Estado(**{**self._estado.__dict__, **campos})

    # --- ligar e desligar ---

    def ligar(self) -> None:
        """Carrega a voz em segundo plano. Sem o arquivo da voz, lança ErroDeVoz."""
        if not self._modelo_presente():
            raise ErroDeVoz("A voz para ler as respostas não foi baixada. Baixe em AJUSTES.")
        with self._trava:
            if self._estado.fase != "desligada":
                return
            self._estado = Estado(fase="carregando")
            self._geracao += 1
        threading.Thread(target=self._iniciar, name="fala-carga", daemon=True).start()

    def _iniciar(self) -> None:
        try:
            motor = self._novo_motor()
            motor.carregar()
        except Exception as erro:
            log.warning("falha ao ligar a fala", exc_info=True)
            texto = str(erro) if isinstance(erro, ErroDeVoz) else "Não consegui ligar a fala."
            self._mudar(fase="desligada", mensagem=texto)
            return
        with self._trava:
            if self._estado.fase != "carregando":  # desligada enquanto carregava
                motor.liberar()
                return
            self._motor = motor
            self._estado = Estado(fase="pronta")
            self._threads = [
                threading.Thread(target=self._sintetizar, args=(motor,), name="fala-voz"),
                threading.Thread(target=self._tocar, name="fala-som"),
            ]
            for fio in self._threads:  # dentro da trava: desligar() nunca vê um fio sem começar
                fio.daemon = True
                fio.start()

    def desligar(self, esperar_s: float = 5.0) -> None:
        self.parar()
        with self._trava:
            motor, self._motor = self._motor, None
            fios, self._threads = self._threads, []
            self._estado = Estado()
            self._geracao += 1
        if fios:
            self._texto.put(None)  # acorda a thread que sintetiza
        for fio in fios:
            fio.join(esperar_s)
        if motor is not None:
            motor.liberar()

    # --- fala ---

    def falar(self, texto: str) -> None:
        """Uma resposta inteira, já escrita."""
        self._enfileirar(frases(texto))

    def alimentar(self, pedaco: str) -> None:
        """Uma resposta que ainda chega: fala cada frase assim que ela fecha."""
        self._enfileirar(self._fatiador.alimentar(pedaco))

    def terminar(self) -> None:
        """A resposta acabou: fala o que sobrou sem pontuação final."""
        self._enfileirar(self._fatiador.final())

    def parar(self) -> None:
        """Corta a fala e esvazia o que estava na fila (Esc, F9, uma nova resposta)."""
        with self._trava:
            self._geracao += 1
            self._pendentes = 0
            self._nivel = 0.0
            if self._estado.fase == "falando":
                self._estado = Estado(fase="pronta", mensagem=self._estado.mensagem)
        self._fatiador = Fatiador()
        for fila in (self._texto, self._audio):
            while True:
                try:
                    fila.get_nowait()
                except queue.Empty:
                    break

    def _enfileirar(self, lista: list[str]) -> None:
        if not lista:
            return
        with self._trava:
            if self._estado.fase not in ("pronta", "falando"):
                return
            geracao = self._geracao
            agora = time.monotonic()
            self._ditas.extend((agora, frase) for frase in lista)
            self._pendentes += len(lista)
            self._estado = Estado(fase="falando", mensagem=self._estado.mensagem)
        for frase in lista:
            self._texto.put((geracao, frase))

    def _terminou_frase(self, geracao: int) -> None:
        with self._trava:
            if geracao != self._geracao:
                return
            self._pendentes = max(0, self._pendentes - 1)
            if self._estado.fase == "falando" and not self._pendentes:
                self._estado = Estado(fase="pronta", mensagem=self._estado.mensagem)

    def _sintetizar(self, motor: Motor) -> None:
        while True:
            item = self._texto.get()
            if item is None:
                self._audio.put(_FIM)
                return
            geracao, frase = item
            if geracao != self._geracao:
                continue
            try:
                pcm = b"".join(motor.sintetizar(frase))
            except Exception:
                log.warning("falha ao sintetizar a frase", exc_info=True)
                self._mudar(mensagem="Falha ao sintetizar a fala.")
                self._terminou_frase(geracao)
                continue
            if geracao == self._geracao:
                self._audio.put((geracao, motor.taxa, pcm))

    def _tocar(self) -> None:
        fluxo = None
        taxa_aberta = 0
        try:
            while True:
                try:
                    item = self._audio.get(timeout=0.5)
                except queue.Empty:
                    if fluxo is not None and not self._pendentes:
                        fluxo.fechar()  # fila vazia: solta a placa até a próxima resposta
                        fluxo, taxa_aberta = None, 0
                    continue
                if item is _FIM:
                    return
                geracao, taxa, pcm = item
                if geracao != self._geracao:
                    continue
                try:
                    if fluxo is None or taxa != taxa_aberta:
                        if fluxo is not None:
                            fluxo.fechar()
                        fluxo, taxa_aberta = self._nova_saida().abrir(taxa), taxa
                    fatia = int(taxa * FATIA_S) * 2
                    for inicio in range(0, len(pcm), fatia):
                        if geracao != self._geracao:  # cortada no meio da frase
                            fluxo.fechar()
                            fluxo, taxa_aberta = None, 0
                            break
                        pedaco = pcm[inicio : inicio + fatia]
                        amostras = np.frombuffer(pedaco, dtype=np.int16).astype(np.float32)
                        if amostras.size:
                            rms = float(np.sqrt(np.mean(amostras**2))) / 32768.0
                            self._nivel = min(1.0, rms * GANHO_DO_NIVEL)
                        fluxo.escrever(pedaco)
                except Exception as erro:
                    log.warning("falha ao tocar a fala", exc_info=True)
                    texto = str(erro) if isinstance(erro, ErroDeVoz) else "Falha ao tocar a fala."
                    self._mudar(mensagem=texto)
                    if fluxo is not None:
                        try:
                            fluxo.fechar()
                        except Exception:
                            log.debug("falha ao fechar a saída depois de um erro", exc_info=True)
                    fluxo, taxa_aberta = None, 0
                self._terminou_frase(geracao)
        finally:
            if fluxo is not None:
                try:
                    fluxo.fechar()
                except Exception:
                    log.warning("falha ao fechar a saída de som", exc_info=True)
