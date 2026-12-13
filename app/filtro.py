"""Mascara segredos antes de o texto ir ao LLM, ao log ou à linha do tempo.

É uma rede de proteção por padrões: reduz o risco, mas não reconhece todo segredo.
"""

import os
import re
from collections import Counter
from collections.abc import Iterable

Achados = set[tuple[str, str]]  # (categoria, valor); fica só na memória

# Sem "pwd": PWD e OLDPWD guardam só a pasta atual.
_NOME_SENSIVEL = re.compile(r"(?i)key|token|secret|passw|senha|segredo|credential")

_BLOCO_DE_CHAVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL
)
_CHAVE = re.compile(
    r"\b(?:nvapi-[\w-]{10,}|sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}"
    r"|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{8,2000}\.[\w-]{8,4000}\.[\w-]{5,1000})"
)
_BEARER = re.compile(r"(?i)\b(bearer\s+)([\w.~+/-]{16,}=*)")
_URL_COM_SENHA = re.compile(
    r"(\b[a-z][a-z0-9+.-]{0,30}://[^\s/:@]{1,200}:)([^\s/@]{1,500})(?=@)", re.IGNORECASE
)
_ATRIBUICAO = re.compile(
    # Um só ponto de partida por palavra e sem retrocesso: texto longo não trava a janela.
    r"(?<![\w-])(?=[\w-]*?(?:senha|password|passwd|pwd|secret|segredo|token|api[_-]?key"
    r"|access[_-]?key|private[_-]?key|chave))"
    r"(?P<antes>(?P<nome>[\w-]++)"
    r"(?:\s+d[oae]s?\s+[\w-]+){0,2}"
    r"(?:[\"']?\s*[:=]\s*|\s+(?:é|eh)\s+))"
    r"(?P<valor>\"[^\"\n]+\"|'[^'\n]+'|[^\s\"',;\[]+)",
    re.IGNORECASE,
)
_CNPJ = re.compile(r"(?<![\w.])[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}(?!\d)")
_CPF = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_CARTAO = re.compile(r"(?<![\w.])[3-6](?:[ -]?\d){12,18}(?![\w-]|\.\d)")
_CNPJ_SEM_PONTOS = re.compile(r"(?<![\w.])\d{14}(?![\w-]|\.\d)")
_CPF_SEM_PONTOS = re.compile(r"(?<![\w.])\d{11}(?![\w-]|\.\d)")


def _digito(valores: list[int], pesos: list[int]) -> int:
    resto = sum(v * p for v, p in zip(valores, pesos, strict=True)) % 11
    return 0 if resto < 2 else 11 - resto


def _cpf_valido(numero: str) -> bool:
    if len(set(numero)) == 1:
        return False
    digitos = [int(c) for c in numero]
    return all(_digito(digitos[:n], list(range(n + 1, 1, -1))) == digitos[n] for n in (9, 10))


def _cnpj_valido(numero: str) -> bool:
    if len(set(numero)) == 1:
        return False
    digitos = [int(c) for c in numero]
    pesos = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    return all(_digito(digitos[:n], pesos[-n:]) == digitos[n] for n in (12, 13))


def _cartao_valido(trecho: str) -> bool:
    digitos = [int(c) for c in trecho if c.isdigit()]
    if not 13 <= len(digitos) <= 19:
        return False
    soma = sum(digitos[-1::-2]) + sum(sum(divmod(2 * d, 10)) for d in digitos[-2::-2])
    return soma % 10 == 0


def _parece_segredo(nome: str, valor: str) -> bool:
    """'chave' e 'token' são palavras comuns: só mascara o que tem cara de segredo."""
    if re.search(r"(?i)senha|password|passwd|pwd|secret|segredo", nome):
        return True
    if nome.isupper():  # variável de ambiente
        return not valor.isdigit()
    return len(valor) >= 8 and any(c.isdigit() for c in valor)


def _do_ambiente() -> list[str]:
    return [v for n, v in os.environ.items() if _NOME_SENSIVEL.search(n) and len(v) >= 8]


def ocultar(texto: str, achados: Achados | None = None, conhecidos: Iterable[str] = ()) -> str:
    """Troca cada segredo por uma marca como [CPF oculto] e anota o que encontrou."""
    achados = set() if achados is None else achados

    def marca(categoria: str, valor: str) -> str:
        achados.add((categoria, valor))
        genero = "a" if categoria in ("chave", "senha") else "o"
        return f"[{categoria} ocult{genero}]"

    def trocar(padrao: re.Pattern, categoria: str, valido=None) -> None:
        nonlocal texto
        texto = padrao.sub(
            lambda m: marca(categoria, m[0]) if valido is None or valido(m[0]) else m[0], texto
        )

    for valor in sorted({*conhecidos, *_do_ambiente()}, key=len, reverse=True):
        if valor and len(valor) >= 8 and valor in texto:
            texto = texto.replace(valor, marca("chave", valor))
    trocar(_BLOCO_DE_CHAVE, "chave")
    trocar(_CHAVE, "chave")
    texto = _BEARER.sub(lambda m: m[1] + marca("chave", m[2]), texto)
    texto = _URL_COM_SENHA.sub(lambda m: m[1] + marca("senha", m[2]), texto)

    def atribuicao(m: re.Match) -> str:
        nome, valor = m["nome"], m["valor"].strip("\"'")
        if not _parece_segredo(nome, valor):
            return m[0]
        categoria = "senha" if re.search(r"(?i)senha|passw|pwd", nome) else "chave"
        return m["antes"] + marca(categoria, valor)

    texto = _ATRIBUICAO.sub(atribuicao, texto)
    trocar(_CNPJ, "CNPJ")
    trocar(_CPF, "CPF")
    trocar(_CARTAO, "cartão", _cartao_valido)
    trocar(_CNPJ_SEM_PONTOS, "CNPJ", _cnpj_valido)
    trocar(_CPF_SEM_PONTOS, "CPF", _cpf_valido)
    return texto


def resumir(achados: Achados) -> str:
    """Só categorias e quantidades, nunca os valores."""
    contagem = Counter(categoria for categoria, _ in achados)
    return ", ".join(f"{n} × {categoria}" for categoria, n in sorted(contagem.items()))


def frase(total: int) -> str:
    return "🔒 1 segredo ocultado" if total == 1 else f"🔒 {total} segredos ocultados"
