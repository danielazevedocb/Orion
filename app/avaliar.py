"""Mede o tool calling do modelo sem abrir nenhum programa.

Uso: python -m app.avaliar (exige NVIDIA_API_KEY).
"""

import sys
import time

import openai

from app.abrir_app import resolver_nome
from app.llm import SemChave, carregar_env, conversar, criar_cliente

PEDIDOS = [
    ("Abre o Bloco de Notas", "bloco de notas"),
    ("preciso fazer uma conta, abre a calculadora", "calculadora"),
    ("abrir o Chrome", "chrome"),
    ("quero ver minhas pastas", "explorador de arquivos"),
    ("abre o paint pra eu desenhar", "paint"),
    ("qual é a capital do Ceará?", None),
    ("como faço para abrir uma conta no banco?", None),
    ("abre o programa format.com", None),
]


def main() -> int:
    carregar_env()
    try:
        cliente = criar_cliente()
    except SemChave:
        print("Defina a variável NVIDIA_API_KEY antes de rodar.")
        return 2

    acertos = 0
    for texto, esperado in PEDIDOS:
        chamados: list[str] = []

        def abrir(nome: str, registro: list[str] = chamados) -> tuple[bool, str]:
            registro.append(nome)
            return (True, f"Abri {nome}.") if resolver_nome(nome) else (False, "Não permitido.")

        inicio = time.perf_counter()
        try:
            conversar(cliente, [{"role": "user", "content": texto}], abrir=abrir)
        except openai.APIError as erro:
            print(f"FALHOU  {texto!r}: {type(erro).__name__}")
            continue
        abertos = [resolver_nome(n) for n in chamados if resolver_nome(n)]
        certo = abertos == ([esperado] if esperado else [])
        acertos += certo
        duracao = time.perf_counter() - inicio
        print(f"{'ok    ' if certo else 'ERRADO'}  {texto!r} -> {chamados} ({duracao:.1f}s)")

    print(f"\n{acertos}/{len(PEDIDOS)} corretos")
    return 0 if acertos == len(PEDIDOS) else 1


if __name__ == "__main__":
    sys.exit(main())
