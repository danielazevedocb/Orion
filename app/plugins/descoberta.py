"""Acha os plugins na pasta, calcula o hash deles e lê o que declaram SEM executá-los."""

import ast
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

from app.config import NOME_MCP

ARQUIVOS_MAXIMOS = 200
BYTES_MAXIMOS = 5_000_000  # de código num plugin
TEXTO_MAXIMO = 200
REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
_HOOKS = ("antes", "depois", "ao_ativar", "ao_desativar")


def pasta() -> Path:
    base = os.environ.get("APPDATA") or Path.home()
    return Path(base) / "Orion" / "plugins"


@dataclass(frozen=True)
class Candidato:
    id: str
    caminho: Path  # um .py ou uma pasta com __init__.py
    pacote: bool


@dataclass(frozen=True)
class Previa:
    """O que o código diz, lido da árvore sintática: um plugin pode fazer outra coisa ao rodar."""

    nome: str = ""
    descricao: str = ""
    acoes: tuple[tuple[str, str], ...] = ()  # (nome, nível), nível "?" se não for literal
    ganchos: tuple[str, ...] = ()
    lido: bool = False


def _solto(caminho: Path) -> bool:
    """Atalho e junção levariam para fora da pasta que o usuário vê."""
    if caminho.is_symlink():
        return True
    try:  # junção do Windows (também vale no 3.11, que não tem os.path.isjunction)
        return bool(os.lstat(caminho).st_file_attributes & REPARSE_POINT)
    except (OSError, AttributeError):
        return False


def descobrir(raiz: Path | None = None) -> dict[str, Candidato]:
    raiz = raiz or pasta()
    achados: dict[str, Candidato] = {}
    try:
        itens = sorted(raiz.iterdir())
    except OSError:
        return achados
    for item in itens:
        if _solto(item):
            continue
        if item.is_file() and item.suffix == ".py":
            id_, pacote = item.stem, False
        elif (
            item.is_dir() and (item / "__init__.py").is_file() and not _solto(item / "__init__.py")
        ):
            id_, pacote = item.name, True
        else:
            continue
        if NOME_MCP.fullmatch(id_) and id_ not in achados:
            achados[id_] = Candidato(id_, item, pacote)
    return achados


def _arquivos(c: Candidato) -> list[Path]:
    """Todo arquivo do plugin, não só os .py: um .pyd ou um dado trocado também muda o que roda."""
    if not c.pacote:
        return [c.caminho]
    achados = []
    for atual, pastas, nomes in os.walk(c.caminho):
        pastas[:] = sorted(p for p in pastas if p != "__pycache__" and not _solto(Path(atual, p)))
        achados += [Path(atual, n) for n in sorted(nomes)]
    return [a for a in achados if not _solto(a)]


def _ler(c: Candidato) -> list[tuple[str, bytes]]:
    arquivos = _arquivos(c)
    if len(arquivos) > ARQUIVOS_MAXIMOS:
        raise ValueError("plugin com arquivos demais")
    lidos, total = [], 0
    for arquivo in arquivos:
        dados = arquivo.read_bytes()
        total += len(dados)
        if total > BYTES_MAXIMOS:
            raise ValueError("plugin grande demais")
        relativo = arquivo.name if not c.pacote else arquivo.relative_to(c.caminho).as_posix()
        lidos.append((relativo, dados))
    return lidos


def _hash(lidos: list[tuple[str, bytes]]) -> str:
    resumo = hashlib.sha256()
    for relativo, dados in lidos:
        resumo.update(f"{relativo}\0{len(dados)}\0".encode())
        resumo.update(dados)
    return resumo.hexdigest()


def impressao(c: Candidato) -> str:
    """sha256 de tudo o que há no plugin: mudou um byte, mudou o hash. Lança OSError/ValueError."""
    return _hash(_ler(c))


def instantaneo(c: Candidato) -> tuple[str, Previa, bytes]:
    """(hash, prévia, código principal) lidos de uma vez, dos mesmos bytes.

    O cartão de ativação mostra a prévia e o usuário aprova o hash: os dois têm de vir da mesma
    leitura, ou ele aprovaria um código diferente do que viu.
    """
    lidos = _ler(c)
    entrada = "__init__.py" if c.pacote else c.caminho.name
    fonte = next((dados for relativo, dados in lidos if relativo == entrada), b"")
    return _hash(lidos), _previa_de(fonte), fonte


def _texto(valor: object) -> str:
    return " ".join(str(valor).split())[:TEXTO_MAXIMO] if isinstance(valor, str) else ""


def _nivel(no: ast.AST | None) -> str:
    if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id == "Nivel":
        return no.attr
    return "?"


def _acao(no: ast.Call) -> tuple[str, str] | None:
    chamada = no.func.id if isinstance(no.func, ast.Name) else getattr(no.func, "attr", "")
    if chamada != "Acao":
        return None
    palavras = {k.arg: k.value for k in no.keywords if k.arg}
    nome = palavras.get("nome") or (no.args[0] if no.args else None)
    nivel = palavras.get("nivel") or (no.args[2] if len(no.args) > 2 else None)
    texto = nome.value if isinstance(nome, ast.Constant) and isinstance(nome.value, str) else "?"
    return _texto(texto), _nivel(nivel)


def _previa_de(origem: bytes) -> Previa:
    try:
        arvore = ast.parse(origem)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return Previa()
    nome = descricao = ""
    ganchos = []
    for no in arvore.body:
        if isinstance(no, ast.Assign) and any(
            isinstance(a, ast.Name) and a.id == "PLUGIN" for a in no.targets
        ):
            try:
                info = ast.literal_eval(no.value)
            except (ValueError, SyntaxError, TypeError, RecursionError):
                info = {}
            if isinstance(info, dict):
                nome, descricao = _texto(info.get("nome")), _texto(info.get("descricao"))
        elif isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and no.name in _HOOKS:
            ganchos.append(no.name)
    acoes = tuple(a for no in ast.walk(arvore) if isinstance(no, ast.Call) and (a := _acao(no)))
    return Previa(nome, descricao, acoes, tuple(ganchos), True)


def previa(c: Candidato) -> Previa:
    """Nome, descrição, ações e ganchos que o código declara de forma literal."""
    try:
        return _previa_de((c.caminho / "__init__.py" if c.pacote else c.caminho).read_bytes())
    except OSError:
        return Previa()


@dataclass(frozen=True)
class Visao:
    """Um plugin como a tela de AJUSTES o mostra."""

    candidato: Candidato
    impressao: str  # "" se não deu para ler
    previa: Previa
    erro: str = ""
    ferramentas: tuple[tuple[str, str], ...] = field(default=())  # do que está carregado agora
