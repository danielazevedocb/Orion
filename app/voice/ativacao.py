"""Palavra de ativação "Orion", achada no texto que o Whisper escreveu de uma fala."""

import difflib
import re
import unicodedata

PALAVRA = "orion"
ANTES = {"ei", "ok", "oi", "hey", "ola", "e", "o"}  # "Ei, Orion", "OK Orion", "Ó Orion"
SEMELHANCA_DE_ECO = 0.75
PARECIDAS = {"onion"}  # a uma letra de distância, mas é outra palavra
VARIANTES = {"oriao"}  # o que o Whisper escreve para o nome dito em português, sem a dica
_PONTUACAO = " \t\n,.:;!?…-–—"


def _normal(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _perto(palavra: str) -> bool:
    """A palavra certa ou uma só letra trocada, faltando ou sobrando: 'oryon', 'orian', 'orio'."""
    if palavra == PALAVRA:
        return True
    if palavra in VARIANTES:
        return True
    if palavra in PARECIDAS:
        return False
    if abs(len(palavra) - len(PALAVRA)) > 1 or len(palavra) < 4:
        return False
    # distância de edição de no máximo 1
    a, b = palavra, PALAVRA
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) <= 1
    curta, longa = sorted((a, b), key=len)
    return any(longa[:i] + longa[i + 1 :] == curta for i in range(len(longa)))


def procurar(texto: str) -> tuple[bool, str]:
    """(achou, o que veio depois). A palavra precisa abrir a fala, com no máximo um "ei" antes."""
    palavras = list(re.finditer(r"\w+", texto))
    normais = [_normal(p.group()) for p in palavras]
    for inicio in (0, 1):
        if inicio == 1 and not (len(normais) > 1 and normais[0] in ANTES):
            break
        sozinha = normais[inicio : inicio + 1]
        # "O Rion", "Ori on": o Whisper às vezes parte o nome em dois.
        juntas = ["".join(normais[inicio : inicio + 2])] if len(normais) > inicio + 1 else []
        if sozinha and _perto(sozinha[0]):
            fim = palavras[inicio].end()
        elif juntas and _perto(juntas[0]):
            fim = palavras[inicio + 1].end()
        else:
            continue
        return True, texto[fim:].lstrip(_PONTUACAO)
    return False, ""


def _palavras(texto: str) -> str:
    return " ".join(re.findall(r"\w+", _normal(texto)))


def eh_eco(texto: str, ditas: tuple[str, ...]) -> bool:
    """O texto é o próprio Orion ouvido de volta: palavras de uma frase dele, ou quase iguais."""
    ouvido = _palavras(texto)
    if not ouvido:
        return False
    for frase in ditas:
        dita = _palavras(frase)
        semelhanca = difflib.SequenceMatcher(None, ouvido, dita).ratio()
        if f" {ouvido} " in f" {dita} " or semelhanca >= SEMELHANCA_DE_ECO:
            return True
    return False
