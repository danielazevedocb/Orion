"""Cérebro (v2, fase 9a): notas em Markdown e um índice SQLite que se reconstrói dos arquivos.

Os arquivos em `Documentos\\Orion\\Cerebro\\` são a fonte da verdade; `memoria.db` só guarda o
índice (busca de texto) e pode ser apagado. Nota privada (`privado: sim` no cabeçalho, ou dentro
de uma pasta `Privado`) nunca sai daqui para o modelo: a busca a esconde por padrão.
"""

import logging
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.filtro import ocultar
from app.tools import ErroDeFerramenta, arquivos

log = logging.getLogger(__name__)

TITULO_MAXIMO = 80
TEXTO_MAXIMO = 20_000  # caracteres de uma nota feita pelo Orion
ARQUIVO_MAXIMO = 1_000_000  # bytes; um arquivo maior não entra no índice
NOTAS_MAXIMAS = 5_000
RESULTADOS_MAXIMOS = 8
PASTA_PRIVADA = "privado"
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_PALAVRA = re.compile(r"\w{3,}", re.UNICODE)


def pasta() -> Path:
    return arquivos.raiz() / "Cerebro"


def caminho_do_indice() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    return Path(base) / "Orion" / "memoria.db"


@dataclass(frozen=True)
class Nota:
    caminho: str  # relativo à pasta do Cérebro, com "/": é a citação
    titulo: str
    texto: str
    privada: bool
    origem: str


@dataclass(frozen=True)
class Resultado:
    caminho: str
    titulo: str
    trecho: str
    origem: str


def cabecalho(texto: str) -> tuple[dict[str, str], str]:
    achado = _FRONT.match(texto)
    if not achado:
        return {}, texto
    campos = {}
    for linha in achado.group(1).splitlines():
        chave, separador, valor = linha.partition(":")
        if separador:
            campos[chave.strip().lower()] = valor.strip().strip('"')
    return campos, texto[achado.end() :]


def _ler(arquivo: Path, base: Path) -> Nota:
    bruto = arquivo.read_text(encoding="utf-8", errors="replace")
    campos, corpo = cabecalho(bruto)
    relativo = arquivo.relative_to(base).as_posix()
    titulo = campos.get("titulo", "")
    if not titulo:
        primeiro = re.search(r"(?m)^#\s+(.+)$", corpo)
        titulo = primeiro.group(1).strip() if primeiro else arquivo.stem
    na_pasta_privada = any(p.lower() == PASTA_PRIVADA for p in Path(relativo).parts[:-1])
    privada = na_pasta_privada or campos.get("privado", "").lower() in ("sim", "true", "yes")
    return Nota(relativo, titulo, corpo.strip(), privada, campos.get("origem", "importada"))


def _nome_seguro(titulo: str) -> str:
    limpo = re.sub(r"[^\w -]", "", titulo, flags=re.UNICODE).strip()[:50]
    return re.sub(r"\s+", " ", limpo)


def montar_nota(
    titulo: str, texto: str, origem: str, privada: bool, criada: datetime, extra: str = ""
) -> str:
    linhas = [
        "---",
        "tipo: nota",
        f"criada: {criada.isoformat(timespec='seconds')}",
        f"origem: {origem}",
        f"privado: {'sim' if privada else 'nao'}",
        *([extra] if extra else []),
        "---",
        "",
        f"# {' '.join(titulo.split())}",
        "",
        texto.strip(),
    ]
    return "\n".join(linhas) + "\n"


class Cerebro:
    def __init__(self, notas: Path | None = None, banco: Path | None = None) -> None:
        self._notas = notas
        self._banco = banco

    @property
    def notas(self) -> Path:
        return self._notas or pasta()

    @property
    def banco(self) -> Path:
        return self._banco or caminho_do_indice()

    # --- arquivos ---

    def criar(
        self,
        titulo: str,
        texto: str,
        origem: str = "orion",
        privada: bool = False,
        agora: datetime | None = None,
    ) -> Path:
        """Grava uma nota nova, sem sobrescrever. O caminho nunca vem de quem pede."""
        titulo = " ".join(titulo.split())[:TITULO_MAXIMO]
        texto = texto.strip()
        if not texto:
            raise ErroDeFerramenta("A nota está vazia.")
        if len(texto) > TEXTO_MAXIMO:
            raise ErroDeFerramenta(f"A nota passa de {TEXTO_MAXIMO} caracteres.")
        if (achados := ocultar(f"{titulo}\n{texto}")) != f"{titulo}\n{texto}":
            raise ErroDeFerramenta(
                "O texto parece ter senha, chave ou documento pessoal, e isso não vai para o "
                f"Cérebro. Trecho mascarado: {achados[:80]!r}"
            )
        agora = agora or datetime.now()
        titulo = titulo or " ".join(texto.split())[:TITULO_MAXIMO]
        destino = self.notas / ("Privado" if privada else "")
        destino.mkdir(parents=True, exist_ok=True)
        base = f"{agora:%Y-%m-%d_%H%M}"
        if nome := _nome_seguro(titulo):
            base += f" {nome}"
        arquivo, numero = destino / f"{base}.md", 1
        while arquivo.exists():
            numero += 1
            arquivo = destino / f"{base} ({numero}).md"
        arquivo.write_text(montar_nota(titulo, texto, origem, privada, agora), encoding="utf-8")
        return arquivo

    def gravar_resumo_de_reuniao(
        self, ata: Path, titulo: str, resumo: str, confidencial: bool, data: datetime
    ) -> Path:
        """O resumo vira uma nota ligada à ata. Refazer o resumo troca a nota, sem duplicar."""
        destino = self.notas / ("Privado/Reunioes" if confidencial else "Reunioes")
        destino.mkdir(parents=True, exist_ok=True)
        arquivo = destino / f"{_nome_seguro(ata.stem) or 'reuniao'}.md"
        extra = f'ata: "{ata.name}"'
        arquivo.write_text(
            montar_nota(titulo, f"{resumo.strip()}\n", "reuniao", confidencial, data, extra),
            encoding="utf-8",
        )
        return arquivo

    def resolver(self, caminho: str) -> Path:
        """O arquivo de uma citação, sem sair da pasta do Cérebro."""
        base = self.notas.resolve()
        pedido = Path(caminho.strip().strip('"').replace("\\", "/"))
        if pedido.is_absolute() or ".." in pedido.parts or pedido.suffix.lower() != ".md":
            raise ErroDeFerramenta("Nota não encontrada. Use o caminho que a busca devolveu.")
        arquivo = (base / pedido).resolve()
        if not arquivo.is_relative_to(base) or not arquivo.is_file():
            raise ErroDeFerramenta("Nota não encontrada. Use o caminho que a busca devolveu.")
        return arquivo

    def ler(self, caminho: str) -> Nota:
        """Para o modelo: nota privada não se lê."""
        arquivo = self.resolver(caminho)
        if arquivo.stat().st_size > ARQUIVO_MAXIMO:
            raise ErroDeFerramenta("Essa nota é grande demais para ler aqui.")
        nota = _ler(arquivo, self.notas.resolve())
        if nota.privada:
            raise ErroDeFerramenta("Essa nota é privada: o Orion não a lê. Abra-a você mesmo.")
        return nota

    # --- índice ---

    def _conectar(self) -> sqlite3.Connection:
        self.banco.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.banco)
        con.execute(
            "CREATE TABLE IF NOT EXISTS notas (caminho TEXT PRIMARY KEY, titulo TEXT, "
            "origem TEXT, privada INTEGER, mtime INTEGER, tamanho INTEGER)"
        )
        con.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS busca USING fts5(caminho UNINDEXED, titulo, texto, "
            "tokenize='unicode61 remove_diacritics 2')"
        )
        return con

    def sincronizar(self) -> int:
        """Põe o índice em dia com os arquivos. Devolve quantas notas mudaram."""
        base = self.notas.resolve()
        existentes: dict[str, tuple[int, int]] = {}
        if base.is_dir():
            for arquivo in base.rglob("*.md"):
                if len(existentes) >= NOTAS_MAXIMAS:
                    log.warning("mais de %d notas: o resto fica fora do índice", NOTAS_MAXIMAS)
                    break
                try:
                    estado = arquivo.stat()
                except OSError:
                    continue
                if estado.st_size <= ARQUIVO_MAXIMO:
                    existentes[arquivo.relative_to(base).as_posix()] = (
                        estado.st_mtime_ns,
                        estado.st_size,
                    )
        mudou = 0
        con = self._conectar()
        try:
            no_indice = {
                c: (m, t) for c, m, t in con.execute("SELECT caminho, mtime, tamanho FROM notas")
            }
            for caminho in no_indice.keys() - existentes.keys():
                con.execute("DELETE FROM notas WHERE caminho = ?", (caminho,))
                con.execute("DELETE FROM busca WHERE caminho = ?", (caminho,))
                mudou += 1
            for caminho, (mtime, tamanho) in existentes.items():
                if no_indice.get(caminho) == (mtime, tamanho):
                    continue
                try:
                    nota = _ler(base / caminho, base)
                except OSError:
                    continue
                con.execute("DELETE FROM busca WHERE caminho = ?", (caminho,))
                con.execute(
                    "INSERT OR REPLACE INTO notas VALUES (?, ?, ?, ?, ?, ?)",
                    (caminho, nota.titulo, nota.origem, int(nota.privada), mtime, tamanho),
                )
                con.execute(
                    "INSERT INTO busca (caminho, titulo, texto) VALUES (?, ?, ?)",
                    (caminho, nota.titulo, nota.texto),
                )
                mudou += 1
            con.commit()
        finally:
            con.close()
        return mudou

    def reindexar(self) -> int:
        """Descarta o índice e refaz tudo dos arquivos."""
        self.banco.unlink(missing_ok=True)
        return self.sincronizar()

    @staticmethod
    def _consulta(texto: str) -> str:
        palavras = list(dict.fromkeys(p.lower() for p in _PALAVRA.findall(texto)))
        # Aspas fecham a sintaxe do FTS5: nada do que o modelo escreve vira operador.
        return " OR ".join(f'"{p}"*' for p in palavras[:12])

    def buscar(
        self, consulta: str, limite: int = 5, incluir_privadas: bool = False
    ) -> list[Resultado]:
        match = self._consulta(consulta)
        if not match:
            return []
        self.sincronizar()
        filtro = "" if incluir_privadas else "AND n.privada = 0"
        con = self._conectar()
        try:
            linhas = con.execute(
                "SELECT b.caminho, n.titulo, snippet(busca, 2, '', '', '…', 24), n.origem "
                "FROM busca b JOIN notas n ON n.caminho = b.caminho "
                f"WHERE busca MATCH ? {filtro} ORDER BY bm25(busca, 0.0, 4.0, 1.0) LIMIT ?",
                (match, max(1, min(limite, RESULTADOS_MAXIMOS))),
            ).fetchall()
        except sqlite3.OperationalError:
            log.warning("falha na busca do Cérebro", exc_info=True)
            return []
        finally:
            con.close()
        return [Resultado(c, t, " ".join(s.split()), o) for c, t, s, o in linhas]
