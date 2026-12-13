"""Listar, ler e criar arquivos de texto somente dentro de Documentos\\Orion."""

import os
import winreg
from pathlib import Path, PureWindowsPath

from app.tools import ErroDeFerramenta

_CHAVE_PASTAS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefixo}{numero}" for prefixo in ("COM", "LPT") for numero in "0123456789¹²³"
}
EXTENSOES_DE_CRIACAO = (".txt", ".md", ".csv", ".json", ".log")
LIMITE_DE_ITENS = 200
LIMITE_DE_LEITURA = 20_000
LIMITE_DE_ESCRITA = 100_000


def _documentos() -> Path:
    """A pasta Documentos pode estar redirecionada (OneDrive); o registro diz onde."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CHAVE_PASTAS) as chave:
            valor = winreg.QueryValueEx(chave, "Personal")[0]
    except OSError:
        return Path.home() / "Documents"
    return Path(os.path.expandvars(valor))


def raiz() -> Path:
    return _documentos() / "Orion"


def resolver(relativo: str) -> Path:
    """Converte um caminho relativo em absoluto, sem permitir sair da pasta do Orion."""
    pedido = PureWindowsPath(relativo.strip().strip('"'))
    recusa = ErroDeFerramenta(f"Caminho não permitido. Use um nome dentro de {raiz()}.")
    if pedido.drive or pedido.root:
        raise recusa
    for parte in pedido.parts:
        if (
            parte == ".."
            or any(letra in '<>:"|?*' or ord(letra) < 32 for letra in parte)
            or parte != parte.rstrip(" .")
            or parte.split(".")[0].rstrip().upper() in _RESERVADOS
        ):
            raise recusa
    base = raiz().resolve()
    destino = (base / pedido).resolve()  # resolve atalhos e junções antes de comparar
    if not destino.is_relative_to(base):
        raise recusa
    return destino


def listar(pasta: str = "") -> str:
    raiz().mkdir(parents=True, exist_ok=True)
    destino = resolver(pasta)
    if not destino.is_dir():
        raise ErroDeFerramenta("Essa pasta não existe.")
    itens = sorted(destino.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    if not itens:
        return f"A pasta {destino} está vazia."
    nomes = [f"{item.name}\\" if item.is_dir() else item.name for item in itens[:LIMITE_DE_ITENS]]
    if len(itens) > LIMITE_DE_ITENS:
        nomes.append(f"(mais {len(itens) - LIMITE_DE_ITENS} itens)")
    return f"Arquivos em {destino}:\n" + "\n".join(nomes)


def ler(caminho: str) -> str:
    destino = resolver(caminho)
    if not destino.is_file():
        raise ErroDeFerramenta("Esse arquivo não existe na pasta do Orion.")
    with destino.open("rb") as arquivo:
        dados = arquivo.read(LIMITE_DE_LEITURA * 4 + 1)
    if b"\x00" in dados:
        raise ErroDeFerramenta("Só consigo ler arquivos de texto.")
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252", errors="replace")
    if len(texto) > LIMITE_DE_LEITURA:
        texto = texto[:LIMITE_DE_LEITURA] + "\n(arquivo cortado)"
    return texto or "(arquivo vazio)"


def destino_de_criacao(caminho: str, conteudo: str) -> Path:
    """Valida antes de pedir confirmação, para não perguntar sobre algo impossível."""
    destino = resolver(caminho)
    if destino.suffix.lower() not in EXTENSOES_DE_CRIACAO:
        raise ErroDeFerramenta(f"Só crio arquivos {', '.join(EXTENSOES_DE_CRIACAO)}.")
    if destino.exists():
        raise ErroDeFerramenta("Já existe um arquivo com esse nome; não sobrescrevo.")
    if len(conteudo) > LIMITE_DE_ESCRITA:
        raise ErroDeFerramenta("Conteúdo grande demais.")
    return destino


def criar(caminho: str, conteudo: str) -> str:
    destino = destino_de_criacao(caminho, conteudo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("x", encoding="utf-8") as arquivo:
        arquivo.write(conteudo)
    return f"Criei {destino}."
