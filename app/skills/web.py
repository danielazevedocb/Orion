"""Habilidade: pesquisar na web e ler páginas."""

import re

from app.skills import Acao, Contexto, Habilidade, Nivel, sempre_pelo_agente
from app.tools import ErroDeFerramenta, web


def _buscar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    achados = web.buscar(args["consulta"])
    if not achados:
        return True, "A busca não trouxe resultados."
    contexto.urls.update(contexto.normalizar(a["url"]) for a in achados)
    return True, "\n\n".join(
        f"{n}. {a['titulo']}\n{a['url']}\n{a['resumo']}" for n, a in enumerate(achados, 1)
    )


def _ler_pagina(args: dict, contexto: Contexto) -> tuple[bool, str]:
    # Sem esta trava, um texto malicioso faria o modelo enviar dados dentro de um endereço.
    if not contexto.permitida(args["url"]):
        raise ErroDeFerramenta(
            "Só abro endereços que vieram de uma busca ou que o usuário digitou."
        )
    return True, web.ler_pagina(args["url"])


HABILIDADE = Habilidade(
    "Web",
    "Pesquisar e resumir páginas",
    (
        Acao(
            nome="buscar_web",
            descricao="Pesquisa na web. Use para fatos atuais ou quando pedirem para pesquisar.",
            nivel=Nivel.LEITURA,
            executar=_buscar,
            parametros={"consulta": {"type": "string"}},
            obrigatorios=("consulta",),
            comandos=(
                re.compile(
                    r"(?:pesquisar|pesquise|pesquisa|buscar|busque|busca|procurar|procure)\s+"
                    r"(?!(?:nas?\s+)?(?:minhas\s+)?notas\b)(?:na\s+(?:web|internet)\s+)?(?:por\s+|sobre\s+)?(?P<consulta>.+)$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="pesquisar previsão do tempo em Fortaleza",
            externo=True,
            ordem=30,
            direto=sempre_pelo_agente,
        ),
        Acao(
            nome="ler_pagina",
            descricao="Lê o texto de uma página. Só aceita endereços vindos de buscar_web ou "
            "digitados pelo usuário.",
            nivel=Nivel.LEITURA,
            executar=_ler_pagina,
            parametros={"url": {"type": "string"}},
            obrigatorios=("url",),
            comandos=(
                re.compile(r"(?:ler|leia|lê)\s+(?:a\s+)?p[aá]gina\s+(?P<url>\S+)$", re.IGNORECASE),
            ),
            exemplo="ler página https://exemplo.com",
            externo=True,
            ordem=31,
            direto=sempre_pelo_agente,
        ),
    ),
)
