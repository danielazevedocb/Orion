"""Cérebro (v2, fase 9): notas em Markdown e um índice SQLite que se reconstrói dos arquivos.

Os arquivos em `Documentos\\Orion\\Cerebro\\` são a fonte da verdade; `memoria.db` só guarda o
índice (texto, vetores de significado e links) e pode ser apagado. Nota privada (`privado: sim` no
cabeçalho, ou dentro de uma pasta `Privado`) nunca sai daqui para o modelo: a busca a esconde.

A busca é híbrida: texto (FTS5) e significado (embeddings) se fundem por posição (RRF), e as notas
ligadas às melhores por `[[links]]` entram como contexto.
"""

import logging
import os
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from app import embeddings
from app.filtro import ocultar
from app.tools import ErroDeFerramenta, arquivos

log = logging.getLogger(__name__)

TITULO_MAXIMO = 80
TEXTO_MAXIMO = 20_000  # caracteres de uma nota feita pelo Orion
ARQUIVO_MAXIMO = 1_000_000  # bytes; um arquivo maior não entra no índice
NOTAS_MAXIMAS = 5_000
RESULTADOS_MAXIMOS = 8
VIZINHAS_MAXIMAS = 2  # notas ligadas que entram como contexto
CANDIDATAS = 30  # de cada busca, antes de fundir
TRECHO_CARACTERES = 700
TRECHOS_POR_NOTA = 12
VETORES_POR_BUSCA = 64  # vetores novos calculados a cada sincronização: o resto fica para a próxima
# Medido com o e5 em português: o melhor trecho de uma pergunta com resposta fica em 0,84 a 0,89 e
# o de uma sem resposta em 0,80 a 0,83. O e5 comprime os cossenos, então o piso é apertado.
PISO_DE_SIGNIFICADO = 0.84
RRF = 60
VERSAO_DO_INDICE = 2
PASTA_PRIVADA = "privado"
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_PALAVRA = re.compile(r"\w{3,}", re.UNICODE)
_LINK = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|[^\]\n]*)?\]\]")
_ROTULO = re.compile(r"[a-z0-9_-]{1,30}")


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
    tipo: str = "nota"
    criada: str = ""
    links: tuple[str, ...] = ()  # o que está entre [[ ]], sem apelido nem seção


@dataclass(frozen=True)
class Resultado:
    caminho: str
    titulo: str
    trecho: str
    origem: str
    via: str = "texto"  # "texto", "significado", "texto e significado" ou "link"
    criada: str = ""
    privada: bool = False


@dataclass(frozen=True)
class Vizinhas:
    saidas: tuple[tuple[str, str], ...]  # (caminho, título) das notas para onde esta aponta
    entradas: tuple[tuple[str, str], ...]  # e das que apontam para ela (backlinks)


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
    criada = campos.get("criada") or datetime.fromtimestamp(arquivo.stat().st_mtime).isoformat(
        timespec="seconds"
    )
    links = tuple(dict.fromkeys(m.strip() for m in _LINK.findall(corpo) if m.strip()))
    return Nota(
        relativo,
        titulo,
        corpo.strip(),
        privada,
        campos.get("origem", "importada"),
        campos.get("tipo", "nota").lower(),
        criada,
        links,
    )


def trechos_de(titulo: str, texto: str) -> list[str]:
    """Pedaços de até ~700 caracteres, cortados nos parágrafos, cada um com o título na frente."""
    pedacos, atual = [], ""
    primeiro = re.match(r"\s*#\s+(.+)\n?", texto)
    if primeiro and primeiro.group(1).strip() == titulo:
        texto = texto[primeiro.end() :]  # o título já vai na frente de cada trecho
    for paragrafo in re.split(r"\n\s*\n", texto):
        paragrafo = " ".join(paragrafo.split())
        while len(paragrafo) > TRECHO_CARACTERES:
            corte = paragrafo.rfind(" ", 0, TRECHO_CARACTERES) or TRECHO_CARACTERES
            if atual:
                pedacos.append(atual)
                atual = ""
            pedacos.append(paragrafo[:corte])
            paragrafo = paragrafo[corte:].strip()
        if atual and len(atual) + len(paragrafo) + 1 > TRECHO_CARACTERES:
            pedacos.append(atual)
            atual = ""
        atual = f"{atual} {paragrafo}".strip()
    if atual:
        pedacos.append(atual)
    return [f"{titulo}\n{p}" for p in pedacos[:TRECHOS_POR_NOTA]] or [titulo]


def _inicio(trecho: str | None) -> str:
    """O começo do texto de um trecho, sem o título que foi colado na frente."""
    corpo = (trecho or "").split("\n", 1)[-1]
    return " ".join(re.sub(r"[*_`#>]+", "", corpo).split())[:160]


def _nome_seguro(titulo: str) -> str:
    limpo = re.sub(r"[^\w -]", "", titulo, flags=re.UNICODE).strip()[:50]
    return re.sub(r"\s+", " ", limpo)


def montar_nota(
    titulo: str, texto: str, origem: str, privada: bool, criada: datetime, extra: str = ""
) -> str:
    linhas = [
        "---",
        "tipo: reuniao" if origem == "reuniao" else "tipo: nota",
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


def _data(texto: str, campo: str) -> date:
    try:
        return date.fromisoformat(texto.strip())
    except ValueError:
        raise ErroDeFerramenta(f"'{campo}' precisa ser uma data no formato AAAA-MM-DD.") from None


class Cerebro:
    def __init__(
        self,
        notas: Path | None = None,
        banco: Path | None = None,
        incorporador: Callable[[], embeddings.Incorporador | None] = embeddings.compartilhado,
    ) -> None:
        self._notas = notas
        self._banco = banco
        self._incorporador = incorporador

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
        # O índice se refaz dos arquivos: uma versão antiga é descartada, não migrada.
        if con.execute("PRAGMA user_version").fetchone()[0] != VERSAO_DO_INDICE:
            for tabela in ("notas", "busca", "trechos", "links"):
                con.execute(f"DROP TABLE IF EXISTS {tabela}")
            con.execute(f"PRAGMA user_version = {VERSAO_DO_INDICE}")
        con.execute(
            "CREATE TABLE IF NOT EXISTS notas (caminho TEXT PRIMARY KEY, titulo TEXT, tipo TEXT, "
            "origem TEXT, privada INTEGER, criada TEXT, mtime INTEGER, tamanho INTEGER)"
        )
        con.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS busca USING fts5(caminho UNINDEXED, titulo, texto, "
            "tokenize='unicode61 remove_diacritics 2')"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS trechos (caminho TEXT, ordem INTEGER, texto TEXT, "
            "vetor BLOB, PRIMARY KEY (caminho, ordem))"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS links (origem TEXT, alvo TEXT, destino TEXT, "
            "PRIMARY KEY (origem, alvo))"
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
                self._esquecer(con, caminho)
                mudou += 1
            for caminho, (mtime, tamanho) in existentes.items():
                if no_indice.get(caminho) == (mtime, tamanho):
                    continue
                try:
                    nota = _ler(base / caminho, base)
                except OSError:
                    continue
                self._esquecer(con, caminho)
                con.execute(
                    "INSERT INTO notas VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        caminho,
                        nota.titulo,
                        nota.tipo,
                        nota.origem,
                        int(nota.privada),
                        nota.criada,
                        mtime,
                        tamanho,
                    ),
                )
                con.execute(
                    "INSERT INTO busca (caminho, titulo, texto) VALUES (?, ?, ?)",
                    (caminho, nota.titulo, nota.texto),
                )
                con.executemany(
                    "INSERT INTO trechos (caminho, ordem, texto) VALUES (?, ?, ?)",
                    [(caminho, i, t) for i, t in enumerate(trechos_de(nota.titulo, nota.texto))],
                )
                con.executemany(
                    "INSERT OR IGNORE INTO links (origem, alvo) VALUES (?, ?)",
                    [(caminho, alvo) for alvo in nota.links],
                )
                mudou += 1
            if mudou:
                self._ligar(con)
            self._incorporar(con, VETORES_POR_BUSCA)
            con.commit()
        finally:
            con.close()
        return mudou

    @staticmethod
    def _esquecer(con: sqlite3.Connection, caminho: str) -> None:
        for tabela, coluna in (
            ("notas", "caminho"),
            ("busca", "caminho"),
            ("trechos", "caminho"),
            ("links", "origem"),
        ):
            con.execute(f"DELETE FROM {tabela} WHERE {coluna} = ?", (caminho,))

    @staticmethod
    def _ligar(con: sqlite3.Connection) -> None:
        """Descobre para qual nota cada [[link]] aponta, como o Obsidian: pelo nome do arquivo."""
        notas = con.execute("SELECT caminho, titulo FROM notas").fetchall()
        por_nome: dict[str, str] = {}
        # Num empate de nome, a nota de caminho mais curto vence.
        for caminho, _ in sorted(notas, key=lambda n: (-len(n[0]), n[0])):
            por_nome[Path(caminho).stem.lower()] = caminho
            por_nome[caminho.lower().removesuffix(".md")] = caminho
        titulos = {titulo.lower(): caminho for caminho, titulo in notas}
        for origem, alvo in con.execute("SELECT origem, alvo FROM links").fetchall():
            chave = alvo.lower().strip().removesuffix(".md")
            destino = por_nome.get(chave) or titulos.get(chave)
            con.execute(
                "UPDATE links SET destino = ? WHERE origem = ? AND alvo = ?",
                (destino if destino != origem else None, origem, alvo),
            )

    def _incorporar(self, con: sqlite3.Connection, limite: int) -> int:
        """Calcula os vetores que faltam, alguns por vez. Sem o modelo, nada acontece."""
        incorporador = self._incorporador()
        if incorporador is None:
            return 0
        pendentes = con.execute(
            "SELECT caminho, ordem, texto FROM trechos WHERE vetor IS NULL LIMIT ?", (limite,)
        ).fetchall()
        if not pendentes:
            return 0
        try:
            vetores = incorporador.vetores([t for _, _, t in pendentes], "passage")
        except embeddings.ErroDeModelo:
            return 0
        con.executemany(
            "UPDATE trechos SET vetor = ? WHERE caminho = ? AND ordem = ?",
            [(v.tobytes(), c, o) for (c, o, _), v in zip(pendentes, vetores, strict=True)],
        )
        return len(pendentes)

    def reindexar(self) -> int:
        """Descarta o índice e refaz tudo dos arquivos, vetores inclusive."""
        self.banco.unlink(missing_ok=True)
        mudou = self.sincronizar()
        while self.pendentes():
            con = self._conectar()
            try:
                if not self._incorporar(con, VETORES_POR_BUSCA * 4):
                    break
                con.commit()
            finally:
                con.close()
        return mudou

    def pendentes(self) -> int:
        """Trechos ainda sem vetor (só conta se o modelo existe)."""
        if self._incorporador() is None:
            return 0
        con = self._conectar()
        try:
            return con.execute("SELECT COUNT(*) FROM trechos WHERE vetor IS NULL").fetchone()[0]
        finally:
            con.close()

    # --- o usuário, pela interface: vê tudo, inclusive o que é privado ---

    def abrir(self, caminho: str) -> Nota:
        """Para o painel: lê qualquer nota, privada ou não."""
        arquivo = self.resolver(caminho)
        if arquivo.stat().st_size > ARQUIVO_MAXIMO:
            raise ErroDeFerramenta("Essa nota é grande demais para abrir aqui.")
        return _ler(arquivo, self.notas.resolve())

    def listar(
        self,
        limite: int = 50,
        tipo: str | None = None,
        origem: str | None = None,
        desde: str | None = None,
        ate: str | None = None,
    ) -> list[Resultado]:
        """As notas mais novas primeiro, privadas incluídas (é o painel do próprio usuário)."""
        filtro, parametros = self._filtros(True, tipo, origem, desde, ate)
        self.sincronizar()
        con = self._conectar()
        try:
            linhas = con.execute(
                "SELECT n.caminho, n.titulo, n.origem, n.criada, n.privada, "
                "(SELECT texto FROM trechos t WHERE t.caminho = n.caminho ORDER BY ordem LIMIT 1) "
                f"FROM notas n WHERE 1 = 1 {filtro} ORDER BY n.criada DESC, n.caminho LIMIT ?",
                (*parametros, max(1, min(limite, 500))),
            ).fetchall()
        finally:
            con.close()
        return [Resultado(c, t, _inicio(x), o, "", cr, bool(p)) for c, t, o, cr, p, x in linhas]

    def links_da_nota(self, caminho: str) -> list[tuple[str, str | None]]:
        """(texto do [[link]], nota para onde aponta ou None se ainda não existe)."""
        self.sincronizar()
        con = self._conectar()
        try:
            return con.execute(
                "SELECT alvo, destino FROM links WHERE origem = ? ORDER BY alvo", (caminho,)
            ).fetchall()
        finally:
            con.close()

    def definir_privada(self, caminho: str, privada: bool) -> str:
        """Marca ou desmarca a nota como privada e a leva para (ou tira de) `Privado/`.

        Devolve o caminho novo. Links por nome continuam valendo; só o caminho muda.
        """
        arquivo = self.resolver(caminho)
        base = self.notas.resolve()
        relativo = Path(arquivo.relative_to(base))
        partes = list(relativo.parts)
        na_pasta = [i for i, p in enumerate(partes[:-1]) if p.lower() == PASTA_PRIVADA]
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
        campos, corpo = cabecalho(texto)
        # O cabeçalho passa a dizer a verdade, e uma nota sem cabeçalho ganha um mínimo.
        campos["privado"] = "sim" if privada else "nao"
        novo = "---\n" + "\n".join(f"{k}: {v}" for k, v in campos.items()) + "\n---\n" + corpo
        if privada and not na_pasta:
            partes.insert(0, "Privado")
        elif not privada and na_pasta:
            partes = [p for i, p in enumerate(partes) if i not in na_pasta]
        destino = base.joinpath(*partes)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino != arquivo:
            destino = self._livre(destino)
        destino.write_text(novo, encoding="utf-8")
        if destino != arquivo:
            arquivo.unlink()
        self._limpar_pastas_vazias(arquivo.parent, base)
        self.sincronizar()
        return destino.relative_to(base).as_posix()

    @staticmethod
    def _livre(destino: Path) -> Path:
        numero, atual = 1, destino
        while atual.exists():
            numero += 1
            atual = destino.with_name(f"{destino.stem} ({numero}){destino.suffix}")
        return atual

    @staticmethod
    def _limpar_pastas_vazias(pasta_: Path, base: Path) -> None:
        while pasta_ != base and pasta_.is_relative_to(base):
            try:
                pasta_.rmdir()  # só funciona se estiver vazia
            except OSError:
                return
            pasta_ = pasta_.parent

    def salvar_corpo(self, caminho: str, texto: str) -> None:
        """Troca o texto da nota e mantém o cabeçalho. Senha e chave não entram."""
        arquivo = self.resolver(caminho)
        texto = texto.strip("\n")
        if len(texto.encode("utf-8")) > ARQUIVO_MAXIMO:
            raise ErroDeFerramenta("O texto é grande demais para uma nota.")
        if (mascarado := ocultar(texto)) != texto:
            raise ErroDeFerramenta(
                "O texto parece ter senha, chave ou documento pessoal, e isso não fica no "
                f"Cérebro. Trecho mascarado: {mascarado[:80]!r}"
            )
        antigo = arquivo.read_text(encoding="utf-8", errors="replace")
        achado = _FRONT.match(antigo)
        cabecalho_antigo = antigo[: achado.end()] if achado else ""
        arquivo.write_text(f"{cabecalho_antigo}{texto}\n", encoding="utf-8")
        self.sincronizar()

    def apagar(self, caminho: str) -> None:
        arquivo = self.resolver(caminho)
        base = self.notas.resolve()
        arquivo.unlink()
        self._limpar_pastas_vazias(arquivo.parent, base)
        self.sincronizar()

    def incorporar_tudo(self, progresso: Callable[[int, int], None] = lambda feitos, total: None):
        """Calcula os vetores que faltam, avisando o andamento. Sem o modelo, não faz nada."""
        self.sincronizar()
        total = self.pendentes()
        feitos = 0
        progresso(0, total)
        while feitos < total:
            con = self._conectar()
            try:
                dado = self._incorporar(con, VETORES_POR_BUSCA)
                con.commit()
            finally:
                con.close()
            if not dado:
                break
            feitos += dado
            progresso(min(feitos, total), total)

    # --- busca ---

    @staticmethod
    def _consulta(texto: str) -> str:
        palavras = list(dict.fromkeys(p.lower() for p in _PALAVRA.findall(texto)))
        # Aspas fecham a sintaxe do FTS5: nada do que o modelo escreve vira operador.
        return " OR ".join(f'"{p}"*' for p in palavras[:12])

    @staticmethod
    def _filtros(
        incluir_privadas: bool,
        tipo: str | None,
        origem: str | None,
        desde: str | None,
        ate: str | None,
    ) -> tuple[str, list]:
        condicoes, parametros = [], []
        if not incluir_privadas:
            condicoes.append("n.privada = 0")
        for coluna, valor in (("tipo", tipo), ("origem", origem)):
            if valor:
                if not _ROTULO.fullmatch(valor.strip().lower()):
                    raise ErroDeFerramenta(f"'{coluna}' tem caracteres que não aceito.")
                condicoes.append(f"n.{coluna} = ?")
                parametros.append(valor.strip().lower())
        if desde:
            condicoes.append("n.criada >= ?")
            parametros.append(_data(desde, "desde").isoformat())
        if ate:
            condicoes.append("n.criada < ?")  # o dia inteiro de "ate" conta
            parametros.append((_data(ate, "ate") + timedelta(days=1)).isoformat())
        return "".join(f" AND {c}" for c in condicoes), parametros

    def buscar(
        self,
        consulta: str,
        limite: int = 5,
        incluir_privadas: bool = False,
        tipo: str | None = None,
        origem: str | None = None,
        desde: str | None = None,
        ate: str | None = None,
    ) -> list[Resultado]:
        limite = max(1, min(limite, RESULTADOS_MAXIMOS))
        filtro, parametros = self._filtros(incluir_privadas, tipo, origem, desde, ate)
        match = self._consulta(consulta)
        if not match and len(consulta.strip()) < 4:
            return []
        self.sincronizar()
        con = self._conectar()
        try:
            texto = self._por_texto(con, match, filtro, parametros) if match else []
            significado = self._por_significado(con, consulta, filtro, parametros)
            fundidos = self._fundir(texto, significado)[:limite]
            achados = self._com_vizinhas(con, fundidos, incluir_privadas)
            if incluir_privadas and achados:  # o painel mostra o cadeado
                marcas = ",".join("?" * len(achados))
                privadas = {
                    c
                    for (c,) in con.execute(
                        f"SELECT caminho FROM notas WHERE privada = 1 AND caminho IN ({marcas})",
                        [r.caminho for r in achados],
                    )
                }
                achados = [replace(r, privada=r.caminho in privadas) for r in achados]
            return achados
        finally:
            con.close()

    @staticmethod
    def _por_texto(con, match, filtro, parametros) -> list[Resultado]:
        try:
            linhas = con.execute(
                "SELECT b.caminho, n.titulo, snippet(busca, 2, '', '', '…', 24), n.origem, "
                "n.criada FROM busca b JOIN notas n ON n.caminho = b.caminho "
                f"WHERE busca MATCH ? {filtro} ORDER BY bm25(busca, 0.0, 4.0, 1.0) LIMIT ?",
                (match, *parametros, CANDIDATAS),
            ).fetchall()
        except sqlite3.OperationalError:
            log.warning("falha na busca de texto do Cérebro", exc_info=True)
            return []
        return [Resultado(c, t, " ".join(s.split()), o, "texto", cr) for c, t, s, o, cr in linhas]

    def _por_significado(self, con, consulta, filtro, parametros) -> list[Resultado]:
        incorporador = self._incorporador()
        if incorporador is None or len(consulta.strip()) < 4:
            return []
        linhas = con.execute(
            "SELECT t.caminho, n.titulo, t.texto, t.vetor, n.origem, n.criada "
            "FROM trechos t JOIN notas n ON n.caminho = t.caminho "
            f"WHERE t.vetor IS NOT NULL {filtro}",
            parametros,
        ).fetchall()
        if not linhas:
            return []
        try:
            pergunta = incorporador.vetores([consulta], "query")[0]
        except embeddings.ErroDeModelo:
            return []
        matriz = np.stack([np.frombuffer(linha[3], dtype=np.float32) for linha in linhas])
        proximidades = matriz @ pergunta
        melhores: dict[str, tuple[float, int]] = {}
        for indice, linha in enumerate(linhas):
            atual = melhores.get(linha[0])
            if atual is None or proximidades[indice] > atual[0]:
                melhores[linha[0]] = (float(proximidades[indice]), indice)
        resultado = []
        for proximidade, indice in sorted(melhores.values(), reverse=True)[:CANDIDATAS]:
            if proximidade < PISO_DE_SIGNIFICADO:
                break
            caminho, titulo, trecho, _, origem, criada = linhas[indice]
            corpo = trecho.split("\n", 1)[-1]  # sem o título que foi colado na frente
            resumo = " ".join(corpo.split())[:200]
            resultado.append(Resultado(caminho, titulo, resumo, origem, "significado", criada))
        return resultado

    @staticmethod
    def _fundir(texto: list[Resultado], significado: list[Resultado]) -> list[Resultado]:
        """Reciprocal rank fusion: uma nota bem colocada nas duas listas sobe."""
        pontos: dict[str, float] = {}
        melhor: dict[str, Resultado] = {}
        vias: dict[str, set[str]] = {}
        for lista in (texto, significado):
            for posicao, r in enumerate(lista):
                pontos[r.caminho] = pontos.get(r.caminho, 0.0) + 1 / (RRF + posicao + 1)
                melhor.setdefault(r.caminho, r)  # o trecho do texto, que traz o termo achado
                vias.setdefault(r.caminho, set()).add(r.via)
        ordenadas = sorted(pontos, key=lambda c: -pontos[c])
        return [
            Resultado(
                c,
                melhor[c].titulo,
                melhor[c].trecho,
                melhor[c].origem,
                " e ".join(v for v in ("texto", "significado") if v in vias[c]),
                melhor[c].criada,
            )
            for c in ordenadas
        ]

    def _com_vizinhas(
        self, con, achados: list[Resultado], incluir_privadas: bool
    ) -> list[Resultado]:
        """As notas ligadas às melhores entram no fim, como contexto."""
        ja = {r.caminho for r in achados}
        extras: list[Resultado] = []
        for achado in achados[:3]:
            for caminho, titulo, origem, criada in self._ligadas(
                con, achado.caminho, incluir_privadas
            ):
                if caminho in ja or len(extras) >= VIZINHAS_MAXIMAS:
                    continue
                ja.add(caminho)
                trecho = con.execute(
                    "SELECT texto FROM trechos WHERE caminho = ? ORDER BY ordem LIMIT 1", (caminho,)
                ).fetchone()
                corpo = (trecho[0].split("\n", 1)[-1] if trecho else "")[:200]
                resumo = " ".join(corpo.split())
                extras.append(Resultado(caminho, titulo, resumo, origem, "link", criada))
        return [*achados, *extras]

    @staticmethod
    def _ligadas(con, caminho: str, incluir_privadas: bool) -> list[tuple[str, str, str, str]]:
        privada = "" if incluir_privadas else "AND n.privada = 0"
        return con.execute(
            "SELECT n.caminho, n.titulo, n.origem, n.criada FROM notas n WHERE n.caminho IN "
            "(SELECT destino FROM links WHERE origem = ? AND destino IS NOT NULL "
            " UNION SELECT origem FROM links WHERE destino = ?) "
            f"{privada} ORDER BY n.caminho",
            (caminho, caminho),
        ).fetchall()

    def vizinhas(self, caminho: str, incluir_privadas: bool = False) -> Vizinhas:
        """Para onde a nota aponta e quem aponta para ela (backlinks), sem as privadas."""
        self.sincronizar()
        privada = "" if incluir_privadas else "AND n.privada = 0"
        con = self._conectar()
        try:
            saidas = con.execute(
                "SELECT DISTINCT n.caminho, n.titulo FROM links l "
                "JOIN notas n ON n.caminho = l.destino "
                f"WHERE l.origem = ? {privada} ORDER BY n.titulo",
                (caminho,),
            ).fetchall()
            entradas = con.execute(
                "SELECT DISTINCT n.caminho, n.titulo FROM links l "
                "JOIN notas n ON n.caminho = l.origem "
                f"WHERE l.destino = ? {privada} ORDER BY n.titulo",
                (caminho,),
            ).fetchall()
        finally:
            con.close()
        return Vizinhas(tuple(map(tuple, saidas)), tuple(map(tuple, entradas)))
