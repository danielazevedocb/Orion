"""Ferramenta abrir aplicativos. Só abre os programas padrão e os que o usuário liberou."""

import logging
import os
import subprocess
import unicodedata
import winreg
from collections.abc import Callable
from pathlib import Path, PureWindowsPath

from app import config as configuracao
from app.filtro import ocultar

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

_CHAVE_APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"


PROGRAMAS_MAXIMOS = 20  # liberados pelo usuário, além dos padrão
NOME_MAXIMO = 40
# Interpretadores e ferramentas de sistema: abrir_app não pede confirmação.
BLOQUEADOS = frozenset(
    "bash bitsadmin certutil cmd conhost mshta msiexec powershell powershell_ise pwsh reg "
    "regedit regsvr32 rundll32 schtasks wmic wscript cscript wsl wt "
    "python pythonw py pyw node java javaw perl ruby php bcdedit diskpart netsh sc vssadmin".split()
)


def normalizar(nome: str) -> str:
    """Sem acentos, maiúsculas, artigo inicial nem pontuação nas pontas."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    limpo = " ".join(sem_acento.lower().split()).strip(" .!?")
    for artigo in ("o ", "a "):
        limpo = limpo.removeprefix(artigo)
    return limpo


def problema_no_programa(nome: str, caminho: str) -> str | None:
    """Por que o programa não pode ser liberado; None quando pode."""
    limpo = normalizar(nome)
    if not limpo or len(limpo) > NOME_MAXIMO or not nome.isprintable():
        return f"Dê ao programa um nome de até {NOME_MAXIMO} letras ou números."
    if any(sinal in limpo for sinal in "\\/:"):
        return "O nome não pode ter barras nem dois-pontos."
    if limpo in APLICATIVOS or limpo in APELIDOS:
        return f"O nome '{limpo}' já é de um programa padrão."
    if ocultar(nome) != nome:
        return "O nome parece conter um segredo; ele é enviado ao modelo."
    pedido = PureWindowsPath(caminho)
    # Só disco local: caminho de rede nem chega a ser consultado.
    if not (pedido.is_absolute() and len(pedido.drive) == 2 and pedido.drive.endswith(":")):
        return "Escolha um programa instalado neste computador."
    try:
        real = Path(caminho).resolve()
        existe = real.is_file()
    except (OSError, ValueError):
        existe = False
    if not existe:
        return "Não encontrei esse arquivo."
    if real.suffix.lower() != ".exe" or pedido.suffix.lower() != ".exe":
        return "Só programas .exe podem ser liberados."
    if real.stem.lower() in BLOQUEADOS or pedido.stem.lower() in BLOQUEADOS:
        return "Terminais, interpretadores e ferramentas de sistema não podem ser liberados."
    return None


def extras() -> dict[str, str]:
    """Relidos e revalidados a cada uso: o config.json pode ter sido editado à mão."""
    salvos = configuracao.carregar().programas_extras
    return {
        normalizar(nome): caminho
        for nome, caminho in salvos[:PROGRAMAS_MAXIMOS]
        if problema_no_programa(nome, caminho) is None
    }


def nomes(liberados: dict[str, str] | None = None) -> list[str]:
    return [*APLICATIVOS, *(extras() if liberados is None else liberados)]


def resolver_nome(nome: str, liberados: dict[str, str] | None = None) -> str | None:
    """Converte o texto do usuário ou do LLM em um nome permitido.

    `liberados` troca os programas do usuário; None relê os salvos.
    """
    limpo = normalizar(nome)
    limpo = APELIDOS.get(limpo, limpo)
    return limpo if limpo in nomes(liberados) else None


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
    subprocess.Popen([str(caminho)], cwd=caminho.parent)


def abrir_app(nome: str, iniciar: Callable[[Path], None] = _iniciar) -> tuple[bool, str]:
    """Abre o programa e devolve (sucesso, mensagem)."""
    liberados = extras()
    permitido = resolver_nome(nome, liberados)
    if permitido is None:
        log.info("abrir_app recusado: %r", nome)
        return False, f"Programa não permitido. Disponíveis: {', '.join(nomes(liberados))}."

    if permitido in liberados:
        caminho = Path(liberados[permitido])
    else:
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
