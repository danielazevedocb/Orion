"""Importar para o Cérebro: uma pasta de notas Markdown (um vault do Obsidian, por exemplo) ou
arquivos soltos. Os arquivos são copiados, nunca movidos nem lidos de onde estão depois disso.
"""

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app import cerebro
from app.filtro import ocultar
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

SUBPASTA = "Importadas"
EXTENSOES_DE_TEXTO = (".txt",)
MOTIVOS = {
    "oculto": "pasta ou arquivo oculto (.obsidian, .git…)",
    "link": "atalho ou junção, que não é seguido",
    "grande": "arquivo maior que 1 MB",
    "nao_md": "não é Markdown",
    "limite": "passou do limite de notas",
    "ilegivel": "não consegui ler",
    "dentro": "já está no Cérebro",
}


@dataclass(frozen=True)
class Previa:
    origem: Path
    arquivos: tuple[str, ...]  # caminhos relativos à pasta de origem, com "/"
    ignorados: dict[str, int]  # motivo (chave de MOTIVOS) -> quantidade
    tamanho: int  # bytes
    com_links: int  # notas que têm [[ ]]
    privadas_declaradas: int  # já dizem privado: sim
    com_segredo: int  # parecem ter senha, chave ou documento pessoal
    destino: str  # onde ficam, dentro do Cérebro, sem o Privado/


@dataclass(frozen=True)
class Relatorio:
    copiados: int
    pasta: str  # relativa ao Cérebro, onde as notas ficaram
    ignorados: dict[str, int] = field(default_factory=dict)


def _eh_atalho(caminho: Path) -> bool:
    return caminho.is_symlink() or os.path.isjunction(caminho)


def _dentro(a: Path, b: Path) -> bool:
    return a == b or a.is_relative_to(b)


def _varrer(origem: Path) -> tuple[list[Path], dict[str, int]]:
    achados: list[Path] = []
    ignorados: dict[str, int] = {}

    def ignorar(motivo: str) -> None:
        ignorados[motivo] = ignorados.get(motivo, 0) + 1

    for raiz, pastas, nomes in os.walk(origem, followlinks=False):
        atual = Path(raiz)
        for nome in list(pastas):
            if nome.startswith("."):
                ignorar("oculto")
                pastas.remove(nome)
            elif _eh_atalho(atual / nome):
                ignorar("link")
                pastas.remove(nome)
        pastas.sort()
        for nome in sorted(nomes):
            arquivo = atual / nome
            if nome.startswith("."):
                ignorar("oculto")
            elif _eh_atalho(arquivo):
                ignorar("link")
            elif arquivo.suffix.lower() != ".md":
                ignorar("nao_md")
            elif len(achados) >= cerebro.NOTAS_MAXIMAS:
                ignorar("limite")
            else:
                try:
                    tamanho = arquivo.stat().st_size
                except OSError:
                    ignorar("ilegivel")
                    continue
                if tamanho > cerebro.ARQUIVO_MAXIMO:
                    ignorar("grande")
                else:
                    achados.append(arquivo)
    return achados, ignorados


def _validar(origem: Path) -> Path:
    origem = origem.resolve()
    if not origem.is_dir():
        raise ErroDeFerramenta("Essa pasta não existe.")
    destino = cerebro.pasta().resolve()
    if _dentro(origem, destino) or _dentro(destino, origem):
        raise ErroDeFerramenta(
            "Escolha uma pasta fora do Cérebro, e que não o contenha: ele já é onde as notas ficam."
        )
    return origem


def prever(origem: Path) -> Previa:
    """Conta o que seria importado, sem copiar nada."""
    origem = _validar(origem)
    achados, ignorados = _varrer(origem)
    tamanho = com_links = privadas = segredos = 0
    for arquivo in achados:
        try:
            texto = arquivo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            ignorados["ilegivel"] = ignorados.get("ilegivel", 0) + 1
            continue
        tamanho += len(texto.encode("utf-8"))
        campos, corpo = cerebro.cabecalho(texto)
        com_links += "[[" in corpo
        privadas += campos.get("privado", "").lower() in ("sim", "true", "yes")
        segredos += ocultar(texto) != texto
    nomes = tuple(a.relative_to(origem).as_posix() for a in achados)
    return Previa(origem, nomes, ignorados, tamanho, com_links, privadas, segredos, origem.name)


def _raiz_livre(base: Path, nome: str) -> Path:
    nome = cerebro._nome_seguro(nome) or "pasta"
    atual, numero = base / nome, 1
    while atual.exists():
        numero += 1
        atual = base / f"{nome} ({numero})"
    return atual


def importar(
    origem: Path,
    privadas: bool = False,
    notas: cerebro.Cerebro | None = None,
    progresso: Callable[[int, int], None] = lambda feitos, total: None,
) -> Relatorio:
    """Copia as notas para `Cerebro/Importadas/<pasta>` (ou `Cerebro/Privado/Importadas/…`)."""
    origem = _validar(origem)
    notas = notas or cerebro.Cerebro()
    achados, ignorados = _varrer(origem)
    base = notas.notas.resolve()
    destino = _raiz_livre(base / ("Privado" if privadas else "") / SUBPASTA, origem.name)
    total = len(achados)
    copiados = 0
    progresso(0, total)
    for arquivo in achados:
        alvo = (destino / arquivo.relative_to(origem)).resolve()
        if not alvo.is_relative_to(destino.resolve()):  # um nome torto nunca sai da pasta
            continue
        try:
            conteudo = arquivo.read_bytes()
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(conteudo)
        except OSError:
            log.warning("falha ao copiar uma nota importada", exc_info=True)
            ignorados["ilegivel"] = ignorados.get("ilegivel", 0) + 1
            continue
        copiados += 1
        progresso(copiados, total)
    return Relatorio(copiados, destino.relative_to(base).as_posix(), ignorados)


def importar_arquivos(
    caminhos: list[Path], privadas: bool = False, notas: cerebro.Cerebro | None = None
) -> Relatorio:
    """Arquivos soltos (arrastados para o painel): .md entra como está, .txt vira nota."""
    notas = notas or cerebro.Cerebro()
    base = notas.notas.resolve()
    destino = base / ("Privado" if privadas else "") / SUBPASTA
    ignorados: dict[str, int] = {}
    copiados = 0
    for caminho in caminhos:
        sufixo = caminho.suffix.lower()
        try:
            if caminho.resolve().is_relative_to(base):
                ignorados["dentro"] = ignorados.get("dentro", 0) + 1
            elif _eh_atalho(caminho) or not caminho.is_file():
                ignorados["link"] = ignorados.get("link", 0) + 1
            elif caminho.name.startswith("."):
                ignorados["oculto"] = ignorados.get("oculto", 0) + 1
            elif sufixo != ".md" and sufixo not in EXTENSOES_DE_TEXTO:
                ignorados["nao_md"] = ignorados.get("nao_md", 0) + 1
            elif caminho.stat().st_size > cerebro.ARQUIVO_MAXIMO:
                ignorados["grande"] = ignorados.get("grande", 0) + 1
            else:
                destino.mkdir(parents=True, exist_ok=True)
                alvo = notas._livre(destino / f"{cerebro._nome_seguro(caminho.stem) or 'nota'}.md")
                texto = caminho.read_text(encoding="utf-8", errors="replace")
                if sufixo == ".txt":
                    agora = datetime.fromtimestamp(caminho.stat().st_mtime)
                    texto = cerebro.montar_nota(caminho.stem, texto, "importada", privadas, agora)
                alvo.write_text(texto, encoding="utf-8")
                copiados += 1
        except OSError:
            log.warning("falha ao importar um arquivo", exc_info=True)
            ignorados["ilegivel"] = ignorados.get("ilegivel", 0) + 1
    return Relatorio(copiados, destino.relative_to(base).as_posix(), ignorados)


def resumo_dos_ignorados(ignorados: dict[str, int]) -> str:
    return "; ".join(f"{n} ({MOTIVOS[m]})" for m, n in ignorados.items() if n)
