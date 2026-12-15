"""Captura do áudio da reunião: o som do sistema (loopback WASAPI) e o microfone, em duas faixas.

O áudio vai direto para o disco, em PCM de 16 bits no formato do dispositivo, sem passar pela RAM
e sem cabeçalho que uma queda do programa deixaria inválido. Quem mexe nos arquivos é uma só
thread; o PortAudio só entrega blocos a uma fila.
"""

import logging
import os
import queue
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.config import gravar_json

log = logging.getLogger(__name__)

SISTEMA, MICROFONE = "sistema", "microfone"
BYTES_POR_AMOSTRA = 2  # PCM de 16 bits
# O loopback não entrega blocos quando nada toca. Um atraso menor que isto é jitter do relógio;
# acima, é silêncio de verdade e vira zeros, para as faixas continuarem alinhadas.
LACUNA_MINIMA_S = 0.5
ESPACO_MINIMO = 500 * 1024**2  # bytes livres; abaixo disso a gravação para
VERIFICAR_DISCO_S = 5.0
ESPERA_DA_FILA_S = 0.2
ESPERA_PELO_ESCRITOR_S = 15.0
VERSAO_DA_META = 1


class ErroDeGravacao(Exception):
    """Mensagem pronta para mostrar ao usuário."""


@dataclass(frozen=True)
class Dispositivo:
    nome: str
    indice: int
    taxa: int
    canais: int

    @property
    def bytes_por_segundo(self) -> int:
        return self.taxa * self.canais * BYTES_POR_AMOSTRA


class Backend(Protocol):
    def dispositivos(self) -> tuple[Dispositivo | None, Dispositivo | None]:
        """(saída padrão em loopback, microfone padrão); None quando não há."""

    def abrir(
        self, dispositivo: Dispositivo, ao_receber: Callable[[bytes, int], None]
    ) -> Callable[[], None]:
        """Começa a capturar e devolve a função que fecha o fluxo."""


class PyAudioWPatch:
    """Windows: WASAPI em loopback e microfone, pela biblioteca PyAudioWPatch."""

    @staticmethod
    def _dispositivo(info: dict | None) -> Dispositivo | None:
        if not info or int(info["maxInputChannels"]) < 1:
            return None
        taxa = int(info["defaultSampleRate"])
        return Dispositivo(
            str(info["name"]), int(info["index"]), taxa, int(info["maxInputChannels"])
        )

    def dispositivos(self) -> tuple[Dispositivo | None, Dispositivo | None]:
        import pyaudiowpatch as pa

        p = pa.PyAudio()
        try:
            try:
                # Pelo nome não serve: dois "Fones de ouvido" têm o mesmo começo.
                sistema = p.get_default_wasapi_loopback()
            except (OSError, LookupError):
                sistema = None
            try:
                indice = p.get_host_api_info_by_type(pa.paWASAPI)["defaultInputDevice"]
                microfone = p.get_device_info_by_index(indice) if indice >= 0 else None
            except (OSError, LookupError):
                microfone = None
        finally:
            p.terminate()
        return self._dispositivo(sistema), self._dispositivo(microfone)

    def abrir(
        self, dispositivo: Dispositivo, ao_receber: Callable[[bytes, int], None]
    ) -> Callable[[], None]:
        import pyaudiowpatch as pa

        def callback(dados, quadros, _tempo, _estado):
            ao_receber(bytes(dados), quadros)
            return None, pa.paContinue

        p = pa.PyAudio()
        try:
            fluxo = p.open(
                format=pa.paInt16,
                channels=dispositivo.canais,
                rate=dispositivo.taxa,
                frames_per_buffer=1024,
                input=True,
                input_device_index=dispositivo.indice,
                stream_callback=callback,
            )
        except Exception as erro:
            p.terminate()
            raise ErroDeGravacao(f"Não consegui abrir {dispositivo.nome}.") from erro

        def fechar() -> None:
            try:
                fluxo.stop_stream()
                fluxo.close()
            finally:
                p.terminate()

        return fechar


def _backend_real() -> Backend:
    return PyAudioWPatch()


def pasta() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    return Path(base) / "Orion" / "reunioes"


def formatar(segundos: float) -> str:
    total = int(segundos)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


@dataclass(frozen=True)
class Gravacao:
    pasta: Path
    duracao: float
    motivo: str  # "usuario", "limite", "disco" ou "erro"
    confidencial: bool
    titulo: str
    faixas: tuple[str, ...]


@dataclass(frozen=True)
class Estado:
    ativa: bool
    decorrido: float = 0.0
    pasta: Path | None = None
    confidencial: bool = True
    parada_sozinha: str = ""  # por que parou sem o usuário pedir, até reconhecer()


@dataclass
class _Faixa:
    dispositivo: Dispositivo
    arquivo: object  # arquivo binário aberto
    fechar: Callable[[], None] | None = None
    quadros: int = 0


_FIM = object()


class Gravador:
    """Uma gravação por vez. Vive tanto quanto a janela; as ações só mandam iniciar e parar."""

    def __init__(
        self,
        backend: Backend | None = None,
        relogio: Callable[[], float] = time.monotonic,
        agora: Callable[[], datetime] = datetime.now,
        ao_terminar: Callable[["Gravacao"], None] | None = None,
    ) -> None:
        self._ao_terminar = ao_terminar
        self._backend = backend
        self._relogio = relogio
        self._agora = agora
        self._trava = threading.Lock()
        self._fila: queue.SimpleQueue = queue.SimpleQueue()
        self._faixas: dict[str, _Faixa] = {}
        self._escritor: threading.Thread | None = None
        self._ativa = False
        self._pasta: Path | None = None
        self._inicio = 0.0
        self._iniciada_em: datetime | None = None
        self._maximo_s = 0.0
        self._confidencial = True
        self._titulo = ""
        self._motivo = ""
        self._pedida = False  # parar() foi chamado
        self._aviso = ""
        self._ultima: Gravacao | None = None

    def _backend_atual(self) -> Backend:
        if self._backend is None:
            self._backend = _backend_real()
        return self._backend

    def dispositivos(self) -> tuple[Dispositivo | None, Dispositivo | None]:
        try:
            return self._backend_atual().dispositivos()
        except ErroDeGravacao:
            raise
        except Exception as erro:
            log.warning("falha ao listar os dispositivos de áudio", exc_info=True)
            raise ErroDeGravacao("Não consegui consultar os dispositivos de áudio.") from erro

    @property
    def ativa(self) -> bool:
        return self._ativa

    def estado(self) -> Estado:
        if not self._ativa:
            return Estado(False, parada_sozinha=self._aviso)
        return Estado(
            True, self._relogio() - self._inicio, self._pasta, self._confidencial, self._aviso
        )

    def reconhecer(self) -> None:
        self._aviso = ""

    @property
    def ultima(self) -> Gravacao | None:
        return self._ultima

    # --- início ---

    def iniciar(self, titulo: str, confidencial: bool, duracao_maxima_min: int) -> Estado:
        with self._trava:
            if self._ativa:
                raise ErroDeGravacao("Já há uma gravação em andamento.")
            sistema, microfone = self.dispositivos()
            escolhidos = {SISTEMA: sistema, MICROFONE: microfone}
            if not any(escolhidos.values()):
                raise ErroDeGravacao("Não encontrei saída de som nem microfone para gravar.")
            base = pasta()
            self._conferir_espaco(base, escolhidos.values(), duracao_maxima_min)
            destino = self._nova_pasta(base)
            self._fila = queue.SimpleQueue()
            self._faixas = {}
            try:
                self._abrir_faixas(destino, escolhidos)
            except BaseException:
                self._fechar_fluxos()
                self._fechar_arquivos()
                shutil.rmtree(destino, ignore_errors=True)
                raise
            self._pasta, self._titulo, self._confidencial = destino, titulo, confidencial
            self._iniciada_em = self._agora()
            self._maximo_s = duracao_maxima_min * 60.0
            self._motivo, self._aviso, self._pedida = "", "", False
            self._ativa = True
            self._escrever_meta(final=None)
            self._escritor = threading.Thread(target=self._laco, name="gravador", daemon=True)
            self._escritor.start()
            return self.estado()

    @staticmethod
    def _conferir_espaco(base: Path, dispositivos, minutos: int) -> None:
        necessario = sum(d.bytes_por_segundo for d in dispositivos if d) * minutos * 60
        necessario += ESPACO_MINIMO
        try:
            base.mkdir(parents=True, exist_ok=True)
            livre = shutil.disk_usage(base).free
        except OSError as erro:
            raise ErroDeGravacao("Não consegui usar a pasta das gravações.") from erro
        if livre < necessario:
            gb = 1024**3
            raise ErroDeGravacao(
                f"Pouco espaço em disco: preciso de {necessario / gb:.1f} GB livres e há "
                f"{livre / gb:.1f} GB. Reduza a duração máxima em AJUSTES."
            )

    def _nova_pasta(self, base: Path) -> Path:
        nome = self._agora().strftime("%Y-%m-%d_%H%M%S")
        destino, numero = base / nome, 1
        while destino.exists():
            numero += 1
            destino = base / f"{nome}-{numero}"
        destino.mkdir(parents=True)
        return destino

    def _abrir_faixas(self, destino: Path, escolhidos: dict[str, Dispositivo | None]) -> None:
        self._inicio = self._relogio()
        for nome, dispositivo in escolhidos.items():
            if dispositivo is None:
                continue
            arquivo = (destino / f"{nome}.pcm").open("wb")
            faixa = self._faixas[nome] = _Faixa(dispositivo, arquivo)
            faixa.fechar = self._backend_atual().abrir(dispositivo, self._receptor(nome))

    def _receptor(self, nome: str) -> Callable[[bytes, int], None]:
        def receber(dados: bytes, quadros: int) -> None:
            # Só coloca na fila: este código roda na thread de áudio.
            self._fila.put((nome, self._relogio(), dados))

        return receber

    # --- escrita ---

    def _laco(self) -> None:
        """Qualquer falha encerra a gravação com o áudio guardado, nunca a deixa "ligada"."""
        try:
            motivo = self._repetir()
        except Exception:
            log.exception("falha inesperada na gravação")
            motivo = "erro"
        try:
            self._finalizar(motivo)
        except Exception:
            log.exception("falha ao encerrar a gravação")
            self._fechar_fluxos()
            self._fechar_arquivos()
            self._aviso = "" if self._pedida else "erro"
            self._ativa = False

    def _repetir(self) -> str:
        ultimo_disco = self._relogio()
        motivo = "usuario"
        while True:
            try:
                item = self._fila.get(timeout=ESPERA_DA_FILA_S)
            except queue.Empty:
                item = None
            if item is _FIM:
                break
            if item is not None:
                try:
                    self._gravar(*item)
                except OSError:
                    log.warning("falha ao gravar o áudio", exc_info=True)
                    motivo = "disco"
                    break
            agora = self._relogio()
            if agora - self._inicio >= self._maximo_s:
                motivo = "limite"
                break
            if agora - ultimo_disco >= VERIFICAR_DISCO_S:
                ultimo_disco = agora
                if self._disco_cheio():
                    motivo = "disco"
                    break
        return motivo

    def _disco_cheio(self) -> bool:
        try:
            return shutil.disk_usage(self._pasta).free < ESPACO_MINIMO
        except OSError:
            return True

    @staticmethod
    def _zeros(faixa: _Faixa, quadros: int) -> None:
        por_bloco = faixa.dispositivo.taxa  # um segundo
        while quadros > 0:
            n = min(quadros, por_bloco)
            faixa.arquivo.write(bytes(n * faixa.dispositivo.canais * BYTES_POR_AMOSTRA))
            faixa.quadros += n
            quadros -= n

    def _gravar(self, nome: str, quando: float, dados: bytes) -> None:
        faixa = self._faixas[nome]
        taxa = faixa.dispositivo.taxa
        quadros = len(dados) // (faixa.dispositivo.canais * BYTES_POR_AMOSTRA)
        # O bloco acaba no instante em que o PortAudio o entregou.
        falta = (quando - self._inicio) * taxa - quadros - faixa.quadros
        if falta > LACUNA_MINIMA_S * taxa:
            self._zeros(faixa, int(falta))
        faixa.arquivo.write(dados)
        faixa.quadros += quadros

    def _fechar_fluxos(self) -> None:
        for faixa in self._faixas.values():
            if faixa.fechar is not None:
                try:
                    faixa.fechar()
                except Exception:
                    log.warning("falha ao fechar o fluxo de áudio", exc_info=True)
                faixa.fechar = None

    def _fechar_arquivos(self) -> None:
        for faixa in self._faixas.values():
            try:
                faixa.arquivo.close()
            except OSError:
                log.warning("falha ao fechar o arquivo de áudio", exc_info=True)

    def _finalizar(self, motivo: str) -> None:
        """Só a thread de escrita chega aqui: fecha os fluxos, esvazia a fila e os arquivos."""
        self._fechar_fluxos()
        fim = self._relogio()
        try:
            while True:
                try:
                    item = self._fila.get_nowait()
                except queue.Empty:
                    break
                if item is not _FIM:
                    self._gravar(*item)
            for faixa in self._faixas.values():
                falta = (fim - self._inicio) * faixa.dispositivo.taxa - faixa.quadros
                if falta > 0.1 * faixa.dispositivo.taxa:
                    self._zeros(faixa, int(falta))
        except OSError:
            log.warning("falha ao fechar a gravação", exc_info=True)
            motivo = "disco"
        except Exception:
            log.exception("falha ao fechar a gravação")
            motivo = "erro"
        self._fechar_arquivos()
        duracao = max(0.0, fim - self._inicio)
        self._motivo = motivo
        self._escrever_meta(final=(duracao, motivo))
        self._ultima = Gravacao(
            self._pasta,
            duracao,
            motivo,
            self._confidencial,
            self._titulo,
            tuple(self._faixas),
        )
        if not self._pedida:
            self._aviso = motivo
        self._ativa = False
        log.info("gravação parada (%s) após %s", motivo, formatar(duracao))
        if self._ao_terminar is not None:
            try:
                self._ao_terminar(self._ultima)
            except Exception:
                log.exception("falha ao avisar o fim da gravação")

    def _escrever_meta(self, final: tuple[float, str] | None) -> None:
        meta = {
            "versao": VERSAO_DA_META,
            "inicio": self._iniciada_em.isoformat(timespec="seconds"),
            "titulo": self._titulo,
            "confidencial": self._confidencial,
            "faixas": {
                nome: {
                    "arquivo": f"{nome}.pcm",
                    "taxa": f.dispositivo.taxa,
                    "canais": f.dispositivo.canais,
                    "dispositivo": f.dispositivo.nome,
                    **({"quadros": f.quadros} if final else {}),
                }
                for nome, f in self._faixas.items()
            },
        }
        if final:
            meta["duracao_s"], meta["parada_por"] = round(final[0], 2), final[1]
        try:
            gravar_json(self._pasta / "meta.json", meta)
        except OSError:
            log.warning("falha ao gravar meta.json", exc_info=True)

    # --- parada ---

    def parar(self) -> Gravacao | None:
        """Para, guarda tudo o que foi capturado e devolve a gravação; None se não havia."""
        escritor = self._escritor
        if not self._ativa or escritor is None:
            return None
        self._pedida = True
        self._fila.put(_FIM)
        escritor.join(ESPERA_PELO_ESCRITOR_S)
        return self._ultima
