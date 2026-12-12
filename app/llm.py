"""Loop de tool calling contra um provedor compatível com a API da OpenAI."""

import json
import os
import re
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from app.abrir_app import ESQUEMA, abrir_app

URL_PADRAO = "https://integrate.api.nvidia.com/v1"
MODELO_PADRAO = "nvidia/nemotron-3.5-lightning-30b-a3b"
LIMITE_PASSOS = 4

INSTRUCOES = (
    "Você é o Orion, um assistente de desktop para Windows. Responda em português, "
    "de forma curta. Use a ferramenta abrir_app somente quando pedirem para abrir um "
    "programa. Nunca diga que abriu algo sem ter usado a ferramenta."
)


def carregar_env() -> None:
    """Lê o .env da raiz do projeto; variáveis já definidas no terminal prevalecem."""
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", interpolate=False)


class SemChave(Exception):
    """A variável de ambiente NVIDIA_API_KEY não foi definida."""


def criar_cliente() -> OpenAI:
    chave = os.environ.get("NVIDIA_API_KEY")
    if not chave:
        raise SemChave
    return OpenAI(base_url=URL_PADRAO, api_key=chave, timeout=30.0, max_retries=0)


def _sem_raciocinio(texto: str | None) -> str:
    return re.sub(r"<think>.*?</think>", "", texto or "", flags=re.DOTALL).strip()


def _executar(nome: str, argumentos: str, abrir: Callable[[str], tuple[bool, str]]) -> str:
    if nome != ESQUEMA["function"]["name"]:
        return f"Erro: a ferramenta '{nome}' não existe."
    try:
        app = json.loads(argumentos)["nome"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return "Erro: argumentos inválidos. Informe o campo 'nome'."
    if not isinstance(app, str):
        return "Erro: o campo 'nome' deve ser um texto."
    ok, mensagem = abrir(app)
    return mensagem if ok else f"Erro: {mensagem}"


def conversar(
    cliente: OpenAI,
    historico: list[dict],
    abrir: Callable[[str], tuple[bool, str]] = abrir_app,
    ao_usar_ferramenta: Callable[[str, str], None] | None = None,
    cancelado: Callable[[], bool] = lambda: False,
) -> str:
    """Devolve a resposta final do modelo, executando as ferramentas pedidas."""
    mensagens = [{"role": "system", "content": INSTRUCOES}, *historico]

    for _ in range(LIMITE_PASSOS):
        resposta = cliente.chat.completions.create(
            model=os.environ.get("ORION_MODELO", MODELO_PADRAO),
            messages=mensagens,
            tools=[ESQUEMA],
            temperature=0.2,
            max_tokens=1024,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        mensagem = resposta.choices[0].message
        if cancelado():
            return ""
        if not mensagem.tool_calls:
            return _sem_raciocinio(mensagem.content) or "O modelo não respondeu."

        mensagens.append(
            {
                "role": "assistant",
                "content": mensagem.content or "",
                "tool_calls": [
                    {
                        "id": chamada.id,
                        "type": "function",
                        "function": {
                            "name": chamada.function.name,
                            "arguments": chamada.function.arguments,
                        },
                    }
                    for chamada in mensagem.tool_calls
                ],
            }
        )
        for chamada in mensagem.tool_calls:
            nome, argumentos = chamada.function.name, chamada.function.arguments
            if ao_usar_ferramenta:
                ao_usar_ferramenta(nome, argumentos)
            mensagens.append(
                {
                    "role": "tool",
                    "tool_call_id": chamada.id,
                    "content": _executar(nome, argumentos, abrir),
                }
            )

    return "Parei: o pedido passou do limite de passos."
