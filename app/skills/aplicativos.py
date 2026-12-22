"""Habilidade: abrir programas."""

import re

from app.skills import Acao, Habilidade, Nivel
from app.tools.abrir_app import APLICATIVOS, abrir_app, nomes, resolver_nome


def _parametros() -> dict[str, dict]:
    return {"nome": {"type": "string", "enum": nomes()}}


HABILIDADE = Habilidade(
    "Aplicativos",
    "Abrir programas permitidos",
    (
        Acao(
            nome="abrir_app",
            descricao="Abre um programa instalado no Windows. Use só quando o usuário pedir "
            "para abrir um programa.",
            nivel=Nivel.LEITURA,
            executar=lambda args, _: abrir_app(args["nome"]),
            parametros={"nome": {"type": "string", "enum": list(APLICATIVOS)}},
            obrigatorios=("nome",),
            comandos=(re.compile(r"(?:abrir|abre|abra)\s+(?P<nome>.+)$", re.IGNORECASE),),
            exemplo="abrir calculadora",
            ordem=10,
            parametros_atuais=_parametros,
            direto=lambda args: resolver_nome(args["nome"]) is not None,
        ),
    ),
)
