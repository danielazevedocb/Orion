"""Listar, ler e criar arquivos de texto nas pastas liberadas.

Documentos\\Orion é a principal (caminhos relativos); as outras o usuário libera nas configurações.
"""

import os
import re
import winreg
from pathlib import Path, PureWindowsPath

from app import config as configuracao
from app.tools import ErroDeFerramenta, ForaDaPasta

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


def _protegidas() -> list[Path]:
    """Sistema, programas e dados de aplicativos (onde ficam o config.json e os logs)."""
    variaveis = ("WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA")
    variaveis += ("APPDATA", "LOCALAPPDATA")
    pastas = [Path(valor) for nome in variaveis if (valor := os.environ.get(nome))]
    return [pasta.resolve() for pasta in [*pastas, Path.home() / "AppData"]]


def _das_reunioes(destino: Path) -> bool:
    """As atas de reunião têm dados de terceiros: o modelo não as lê, nem na nuvem nem aqui."""
    return destino.is_relative_to((raiz() / "Reunioes").resolve())


def _do_cerebro(destino: Path) -> bool:
    """As notas têm a busca própria, que esconde as privadas: esta ferramenta não as abre."""
    return destino.is_relative_to((raiz() / "Cerebro").resolve())


def _oculto(partes: tuple[str, ...]) -> bool:
    return any(parte.startswith(".") for parte in partes)


def problema_na_pasta(caminho: str) -> str | None:
    """Por que a pasta não pode ser liberada; None quando pode."""
    pedida = PureWindowsPath(caminho)
    if not (pedida.is_absolute() and re.fullmatch("[A-Za-z]:", pedida.drive)):
        return "Escolha uma pasta de um disco deste computador."
    pasta = Path(caminho).resolve()
    if not pasta.is_dir():
        return "Essa pasta não existe."
    if not re.fullmatch("[A-Za-z]:", pasta.drive):  # unidade mapeada para a rede
        return "Escolha uma pasta de um disco deste computador."
    if pasta.parent == pasta:
        return "Um disco inteiro não pode ser liberado."
    if Path.home().resolve().is_relative_to(pasta):
        return "A pasta do usuário inteira não pode ser liberada. Escolha uma dentro dela."
    if any(pasta.is_relative_to(p) or p.is_relative_to(pasta) for p in _protegidas()):
        return "Pastas do sistema, de programas e de dados de aplicativos não podem ser liberadas."
    if _oculto(pasta.parts[1:]):
        return "Pastas começadas por ponto guardam dados sensíveis e não podem ser liberadas."
    return None


def extras() -> list[Path]:
    """Relidas e revalidadas a cada uso: o config.json pode ter sido editado à mão."""
    salvas = configuracao.carregar().pastas_extras
    return [Path(p).resolve() for p in salvas if problema_na_pasta(p) is None]


def resolver(caminho: str) -> Path:
    """Converte em caminho absoluto, sem permitir sair das pastas liberadas."""
    pedido = PureWindowsPath(caminho.strip().strip('"'))
    recusa = f"Caminho não permitido. Use um nome dentro de {raiz()} ou de uma pasta liberada."
    absoluto = bool(pedido.drive or pedido.root)
    # Rede (\\\\servidor), dispositivos e caminhos pela metade (C:x, \\x) nem são consultados.
    if absoluto and not (pedido.is_absolute() and re.fullmatch("[A-Za-z]:", pedido.drive)):
        raise ErroDeFerramenta(recusa)
    for parte in pedido.parts[1:] if absoluto else pedido.parts:
        if (
            parte == ".."
            or any(letra in '<>:"|?*' or ord(letra) < 32 for letra in parte)
            or parte != parte.rstrip(" .")
            or parte.split(".")[0].rstrip().upper() in _RESERVADOS
        ):
            raise ErroDeFerramenta(recusa)
    principal = raiz().resolve()
    # resolve() segue atalhos, junções e nomes curtos antes de comparar.
    destino = Path(pedido).resolve() if absoluto else (principal / pedido).resolve()
    if _das_reunioes(destino):
        raise ErroDeFerramenta("As atas de reunião ficam fora do meu alcance. Abra-as você mesmo.")
    if _do_cerebro(destino):
        raise ErroDeFerramenta(
            "As notas do Cérebro não se abrem por aqui: use a busca nas notas ou abra-as você."
        )
    if destino.is_relative_to(principal):
        return destino
    for base in extras() if absoluto else ():
        if destino.is_relative_to(base):
            if _oculto(destino.relative_to(base).parts):
                raise ErroDeFerramenta("Não acesso arquivos ocultos, como .env e .git.")
            return destino
    raise ForaDaPasta(recusa)


def listar(pasta: str = "") -> str:
    raiz().mkdir(parents=True, exist_ok=True)
    destino = resolver(pasta)
    if not destino.is_dir():
        raise ErroDeFerramenta("Essa pasta não existe.")
    na_principal = destino.is_relative_to(raiz().resolve())
    itens = sorted(
        (
            p
            for p in destino.iterdir()
            if (na_principal or not p.name.startswith("."))
            and not _das_reunioes(p.resolve())
            and not _do_cerebro(p.resolve())
        ),
        key=lambda p: (not p.is_dir(), p.name.lower()),
    )
    nomes = [f"{item.name}\\" if item.is_dir() else item.name for item in itens[:LIMITE_DE_ITENS]]
    if len(itens) > LIMITE_DE_ITENS:
        nomes.append(f"(mais {len(itens) - LIMITE_DE_ITENS} itens)")
    if itens:
        texto = f"Arquivos em {destino}:\n" + "\n".join(nomes)
    else:
        texto = f"A pasta {destino} está vazia."
    if not pasta and (outras := extras()):
        texto += "\nOutras pastas liberadas: " + "; ".join(str(p) for p in outras)
    return texto


def ler(caminho: str) -> str:
    destino = resolver(caminho)
    if not destino.is_file():
        raise ErroDeFerramenta("Esse arquivo não existe nas pastas liberadas.")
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
