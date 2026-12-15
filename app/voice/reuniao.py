"""Da gravação ao texto: transcreve as duas faixas e escreve a ata em Markdown.

Roda numa thread própria, uma gravação por vez, sem Qt: a janela só consulta o estado.
"""

import json
import logging
import queue
import re
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app import config as configuracao
from app.config import gravar_json
from app.tools import arquivos
from app.voice import captura, pcm, stt

log = logging.getLogger(__name__)

ROTULOS = {captura.SISTEMA: "Participantes", captura.MICROFONE: "Você"}
JUNTAR_ATE_S = 2.0  # falas seguidas da mesma faixa, com pausa menor que isto, viram uma só
SEM_MODELO = "O modelo de voz não foi baixado. Baixe em AJUSTES, aba Segurança, em Reuniões."


class _Cancelado(Exception):
    pass


@dataclass(frozen=True)
class Estado:
    fase: str = "ocioso"  # ocioso, preparando, transcrevendo
    progresso: float = 0.0
    pasta: Path | None = None
    na_fila: int = 0
    resultado: str = ""  # "pronta" ou "erro", até reconhecer()
    mensagem: str = ""
    ata: Path | None = None


def pasta_das_atas() -> Path:
    return arquivos.raiz() / "Reunioes"


def formatar(segundos: float) -> str:
    return captura.formatar(max(0.0, segundos))


def _nome_seguro(titulo: str) -> str:
    limpo = re.sub(r"[^\w -]", "", titulo, flags=re.UNICODE).strip()[:50]
    return re.sub(r"\s+", " ", limpo)


def montar_ata(meta: dict, trechos: dict[str, list[stt.Trecho]], duracao: float) -> str:
    """Markdown compatível com o Obsidian; o título entra como texto entre aspas no cabeçalho."""
    inicio = datetime.fromisoformat(meta["inicio"])
    titulo = meta.get("titulo") or f"Reunião de {inicio:%d/%m/%Y %H:%M}"
    falas = sorted(
        (t.inicio, t.fim, faixa, t.texto) for faixa, lista in trechos.items() for t in lista
    )
    juntas: list[list] = []
    for inicio_t, fim_t, faixa, texto in falas:
        ultima = juntas[-1] if juntas else None
        if ultima and ultima[2] == faixa and inicio_t - ultima[1] < JUNTAR_ATE_S:
            ultima[1], ultima[3] = fim_t, f"{ultima[3]} {texto}"
        else:
            juntas.append([inicio_t, fim_t, faixa, texto])
    linhas = [f"**[{formatar(t)}] {ROTULOS.get(f, f)}:** {texto}" for t, _, f, texto in juntas]
    cabecalho = [
        "---",
        "tipo: reuniao",
        f"data: {inicio.isoformat(timespec='seconds')}",
        f"duracao: {formatar(duracao)}",
        f"confidencial: {'sim' if meta.get('confidencial', True) else 'nao'}",
        f"titulo: {json.dumps(titulo, ensure_ascii=False)}",
        "---",
        "",
        f"# {' '.join(titulo.split())}",
        "",
        "## Transcrição",
    ]
    corpo = "\n\n".join(linhas) if linhas else "(nenhuma fala detectada)"
    return "\n".join(cabecalho) + "\n\n" + corpo + "\n"


class Processador:
    def __init__(
        self,
        transcritor: Callable[[], stt.Transcritor] = stt.Transcritor,
        modelo_presente: Callable[[], bool] = stt.modelo_baixado,
        destino: Callable[[], Path] = pasta_das_atas,
    ) -> None:
        self._novo_transcritor = transcritor
        self._modelo_presente = modelo_presente
        self._destino = destino
        self._fila: queue.SimpleQueue = queue.SimpleQueue()
        self._trava = threading.Lock()
        self._estado = Estado()
        self._cancelar = threading.Event()
        self._thread: threading.Thread | None = None
        self._pendentes = 0
        self._em_curso: set[Path] = set()  # na fila ou rodando: não entram duas vezes
        self._fechado = False

    # --- consulta ---

    def estado(self) -> Estado:
        with self._trava:
            return self._estado

    def reconhecer(self) -> None:
        self._mudar(resultado="", mensagem="")

    def _mudar(self, **campos) -> None:
        with self._trava:
            antigo = self._estado
            self._estado = Estado(
                **{
                    "fase": antigo.fase,
                    "progresso": antigo.progresso,
                    "pasta": antigo.pasta,
                    "na_fila": self._pendentes,
                    "resultado": antigo.resultado,
                    "mensagem": antigo.mensagem,
                    "ata": antigo.ata,
                    **campos,
                }
            )

    def pendentes(self) -> list[Path]:
        """Gravações paradas que ainda não viraram ata e ninguém está transcrevendo."""
        with self._trava:
            ocupadas = set(self._em_curso)
        achadas = []
        for meta in sorted(captura.pasta().glob("*/meta.json")):
            if meta.parent in ocupadas:
                continue
            try:
                dados = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if "parada_por" in dados and not dados.get("ata"):
                achadas.append(meta.parent)
        return achadas

    # --- trabalho ---

    def enfileirar(self, pasta: Path) -> None:
        with self._trava:
            if self._fechado or pasta in self._em_curso:
                return
            self._em_curso.add(pasta)
            self._pendentes += 1
        self._cancelar.clear()
        self._fila.put(pasta)
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._laco, name="transcricao", daemon=True)
            self._thread.start()
        self._mudar()

    def cancelar(self, esperar_s: float = 10.0) -> None:
        """O que já foi gravado fica guardado; só a transcrição em curso é interrompida."""
        self._cancelar.set()
        if self._thread is not None:
            self._thread.join(esperar_s)

    def fechar(self, esperar_s: float = 10.0) -> None:
        """Fim da sessão: nada novo entra, o que roda é interrompido e os arquivos ficam pendentes.

        Antes de parar uma gravação ao fechar o Orion ou apagar os dados, para a parada não
        disparar uma transcrição.
        """
        with self._trava:
            self._fechado = True
        self.cancelar(esperar_s)

    def _laco(self) -> None:
        while True:
            try:
                pasta = self._fila.get(timeout=1.0)
            except queue.Empty:
                with self._trava:
                    if self._pendentes == 0:
                        self._thread = None
                        return
                continue
            try:
                ata = self._processar(pasta)
                self._mudar(fase="ocioso", progresso=0.0, resultado="pronta", ata=ata, mensagem="")
            except _Cancelado:
                self._mudar(fase="ocioso", progresso=0.0, mensagem="")
            except (stt.ErroDeVoz, OSError, ValueError, KeyError) as erro:
                log.warning("falha ao transcrever", exc_info=True)
                texto = str(erro) if isinstance(erro, stt.ErroDeVoz) else "Falha ao transcrever."
                self._mudar(fase="ocioso", progresso=0.0, resultado="erro", mensagem=texto)
            except Exception:
                log.exception("falha inesperada na transcrição")
                self._mudar(
                    fase="ocioso", progresso=0.0, resultado="erro", mensagem="Falha ao transcrever."
                )
            finally:
                with self._trava:
                    self._pendentes -= 1
                    self._em_curso.discard(pasta)

    def _processar(self, pasta: Path) -> Path:
        meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
        self._mudar(fase="preparando", progresso=0.0, pasta=pasta, resultado="", ata=None)
        if not self._modelo_presente():
            raise stt.ErroDeVoz(SEM_MODELO)
        config = configuracao.carregar()
        faixas = {
            nome: dados
            for nome, dados in meta["faixas"].items()
            if (pasta / dados["arquivo"]).exists()
        }
        pesos = {
            nome: pcm.quadros_de(pasta / d["arquivo"], d["canais"]) / d["taxa"]
            for nome, d in faixas.items()
        }
        total = sum(pesos.values()) or 1.0
        transcritor = self._novo_transcritor()
        trechos: dict[str, list[stt.Trecho]] = {}
        try:
            transcritor.carregar()
            feito = 0.0
            for nome, dados in faixas.items():
                if self._cancelar.is_set():
                    raise _Cancelado
                audio = pcm.ler_mono_16k(
                    pasta / dados["arquivo"], dados["taxa"], dados["canais"], self._cancelar.is_set
                )
                self._mudar(fase="transcrevendo")
                trechos[nome] = transcritor.transcrever(
                    audio,
                    config.reuniao_idioma,
                    lambda p, feito=feito, peso=pesos[nome]: self._mudar(
                        progresso=(feito + p * peso) / total
                    ),
                    self._cancelar.is_set,
                )
                if self._cancelar.is_set():
                    raise _Cancelado
                feito += pesos[nome]
        finally:
            transcritor.liberar()
        ata = self._gravar_ata(pasta, meta, trechos, meta.get("duracao_s", total))
        meta["ata"] = ata.name
        gravar_json(pasta / "meta.json", meta)
        if not config.reuniao_manter_audio:
            shutil.rmtree(pasta, ignore_errors=True)  # só depois de a ata estar no disco
        return ata

    def _gravar_ata(self, pasta: Path, meta: dict, trechos, duracao: float) -> Path:
        destino = self._destino()
        destino.mkdir(parents=True, exist_ok=True)
        inicio = datetime.fromisoformat(meta["inicio"])
        base = f"{inicio:%Y-%m-%d_%H%M}"
        if nome := _nome_seguro(meta.get("titulo", "")):
            base += f" {nome}"
        ata, numero = destino / f"{base}.md", 1
        while ata.exists():
            numero += 1
            ata = destino / f"{base} ({numero}).md"
        ata.write_text(montar_ata(meta, trechos, duracao), encoding="utf-8")
        return ata
