"""Níveis das ações e a regra de confirmação de cada modo (RF-10)."""

from dataclasses import dataclass
from enum import Enum, StrEnum


class Nivel(Enum):
    LEITURA = "Leitura"
    ALTERA = "Altera"
    IRREVERSIVEL = "Irreversível ou externo"


class Modo(StrEnum):
    RIGOROSO = "rigoroso"
    EQUILIBRADO = "equilibrado"
    MINIMO = "minimo"


# modo: (rótulo, explicação mostrada nas configurações)
MODOS = {
    Modo.RIGOROSO: ("Rigoroso", "Confirma tudo o que não for só leitura, toda vez."),
    Modo.EQUILIBRADO: (
        "Equilibrado",
        "Confirma o que altera algo, com a opção de lembrar até o Orion ser fechado.",
    ),
    Modo.MINIMO: (
        "Mínimo",
        "Só confirma o irreversível ou externo. Atenção: uma página ou arquivo malicioso pode "
        "levar o Orion a criar arquivos sem perguntar.",
    ),
}


@dataclass(frozen=True)
class Opcao:
    """Caixa extra do cartão de confirmação, escolhida junto com o clique."""

    texto: str
    padrao: bool


@dataclass(frozen=True)
class Pergunta:
    """O que o cartão de confirmação mostra."""

    resumo: str
    detalhe: str
    nivel: Nivel
    modo: Modo
    pode_lembrar: bool
    opcao: Opcao | None = None


def precisa_confirmar(modo: Modo, nivel: Nivel, lembrada: bool) -> bool:
    if nivel is Nivel.LEITURA:
        return False
    if nivel is Nivel.IRREVERSIVEL or modo is Modo.RIGOROSO:
        return True
    return modo is Modo.EQUILIBRADO and not lembrada


def pode_lembrar(modo: Modo, nivel: Nivel) -> bool:
    """Irreversível nunca é lembrado."""
    return modo is Modo.EQUILIBRADO and nivel is Nivel.ALTERA
