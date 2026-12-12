"""Ferramenta abrir aplicativos. Só abre programas da lista permitida."""

import logging
import os
import subprocess
import unicodedata
import winreg
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

APLICATIVOS = {
    "bloco de notas": "notepad.exe",
    "calculadora": "calc.exe",
    "explorador de arquivos": "explorer.exe",
    "paint": "mspaint.exe",
    "chrome": "chrome.exe",
}

APELIDOS = {
    "notepad": "bloco de notas",
    "calc": "calculadora",
    "explorer": "explorador de arquivos",
    "explorador": "explorador de arquivos",
    "google chrome": "chrome",
}

ESQUEMA = {
    "type": "function",
    "function": {
        "name": "abrir_app",
        "description": "Abre um programa instalado no Windows. Use só quando o usuário "
        "pedir para abrir um programa.",
        "parameters": {
            "type": "object",
            "properties": {"nome": {"type": "string", "enum": list(APLICATIVOS)}},
            "required": ["nome"],
        },
    },
}

_CHAVE_APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"


def resolver_nome(nome: str) -> str | None:
    """Converte o texto do usuário ou do LLM em um nome da lista permitida."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    limpo = " ".join(sem_acento.lower().split()).strip(" .!?")
    for artigo in ("o ", "a "):
        limpo = limpo.removeprefix(artigo)
    limpo = APELIDOS.get(limpo, limpo)
    return limpo if limpo in APLICATIVOS else None


def localizar(executavel: str) -> Path | None:
    """Procura só em locais conhecidos; nunca no PATH nem na pasta atual."""
    for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            valor = winreg.QueryValue(raiz, rf"{_CHAVE_APP_PATHS}\{executavel}")
        except OSError:
            continue
        caminho = Path(os.path.expandvars(valor.strip('"')))
        if caminho.is_file():
            return caminho

    windows = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    pastas = [windows / "System32", windows]
    if local := os.environ.get("LOCALAPPDATA"):
        pastas.append(Path(local) / "Microsoft" / "WindowsApps")
    for pasta in pastas:
        caminho = pasta / executavel
        # Os atalhos de apps da Store não passam em is_file().
        if os.path.lexists(caminho):
            return caminho
    return None


def _iniciar(caminho: Path) -> None:
    subprocess.Popen([str(caminho)])


def abrir_app(nome: str, iniciar: Callable[[Path], None] = _iniciar) -> tuple[bool, str]:
    """Abre o programa e devolve (sucesso, mensagem)."""
    permitido = resolver_nome(nome)
    if permitido is None:
        log.info("abrir_app recusado: %r", nome)
        return False, f"Programa não permitido. Disponíveis: {', '.join(APLICATIVOS)}."

    caminho = localizar(APLICATIVOS[permitido])
    if caminho is None:
        log.info("abrir_app não encontrou: %s", permitido)
        return False, f"Não encontrei o programa '{permitido}' neste computador."

    try:
        iniciar(caminho)
    except OSError:
        log.exception("abrir_app falhou: %s", permitido)
        return False, f"Não consegui abrir '{permitido}'."

    log.info("abrir_app ok: %s", permitido)
    return True, f"Abri {permitido}."
