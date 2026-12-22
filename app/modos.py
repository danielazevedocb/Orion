"""Decisões do modo AUTO e da sugestão do perfil Pesado (RF-14). Sem rede e sem tela."""

import re
import unicodedata

from app.skills import Registro

LONGO = 400  # caracteres; um pedido maior que isto costuma ter várias partes
_COMPLEXO = re.compile(
    r"\b(?:organiz(?:a|e|ar)|planej(?:a|e|ar)|analis(?:a|e|ar)|compar(?:a|e|ar)"
    r"|passo a passo|estrategia|cronograma|pros e contras)\b"
)
# Um valor só, ou entre aspas. "notas.txt e me diga o que tem" é pedido para o agente.
_VALOR_SIMPLES = re.compile(r'"[^"]+"|\S+')


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^\w\s]", " ", sem_acento.casefold()).split())


def comando_direto(registro: Registro, texto: str) -> tuple[str, dict] | None:
    """O comando a executar sem IA, ou None quando o pedido é para o agente.

    Mais exigente que o modo COMANDO: na dúvida, o agente entende o pedido inteiro.
    """
    comando = registro.interpretar(texto)
    if comando is None:
        return None
    nome, argumentos = comando
    direto = registro.acoes[nome].direto
    if direto is None:
        serve = all(_VALOR_SIMPLES.fullmatch(valor.strip()) for valor in argumentos.values())
    else:
        serve = direto(argumentos)
    return comando if serve else None


def parece_complexo(texto: str) -> bool:
    return len(texto) >= LONGO or _COMPLEXO.search(_normalizar(texto)) is not None


def mesmo_pedido(texto: str, anterior: str) -> bool:
    """Igual, sem contar maiúsculas, acentos e pontuação."""
    limpo = _normalizar(texto)
    return bool(limpo) and limpo == _normalizar(anterior)
