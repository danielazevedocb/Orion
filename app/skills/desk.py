"""Habilidade: o Desk, o resumo do dia ("bom dia").

Cada bloco só aparece se a fonte estiver conectada. Hoje: clima, pela cidade escolhida em
AJUSTES, e agenda e e-mails, pelo Outlook. Tarefas e lembretes entram quando tiverem fonte.
Não usa o LLM.
"""

import re
from collections.abc import Callable

from app import config as configuracao
from app.skills import Acao, Contexto, Habilidade, Nivel
from app.skills.email import _cabecalho, _numero
from app.tools import ErroDeFerramenta, clima, outlook

EMAILS_NO_DESK = 5


def _clima() -> str:
    ajustes = configuracao.carregar()
    tempo = clima.agora(ajustes.cidade_latitude, ajustes.cidade_longitude)
    return f"Clima em {ajustes.cidade}:\n{clima.resumo(tempo)}"


def _agenda() -> str:
    itens = outlook.agenda()
    if not itens:
        return "Agenda: nenhum compromisso hoje."
    linhas = []
    for c in itens:
        hora = "dia inteiro" if c.dia_inteiro else f"{c.inicio:%H:%M}–{c.fim:%H:%M}"
        local = f" ({c.local})" if c.local else ""
        linhas.append(f"• {hora} {c.assunto}{local}")
    return "Agenda:\n" + "\n".join(linhas)


def _emails(contexto: Contexto) -> str:
    nao_lidos = [e for e in outlook.listar("hoje") if e.nao_lido]
    if not nao_lidos:
        return "E-mails: nenhum não lido hoje."
    mostrados = nao_lidos[:EMAILS_NO_DESK]
    linhas = [_cabecalho(e, _numero(e, contexto)).replace("\n", " · ") for e in mostrados]
    resto = len(nao_lidos) - len(mostrados)
    mais = f"\n… e mais {resto}. Diga 'listar e-mails' para ver todos." if resto else ""
    return f"E-mails não lidos hoje ({len(nao_lidos)}):\n" + "\n".join(linhas) + mais


def _bom_dia(args: dict, contexto: Contexto) -> tuple[bool, str]:
    ajustes = configuracao.carregar()
    blocos: list[Callable[[], str]] = []
    if ajustes.cidade and ajustes.cidade_latitude is not None:
        blocos.append(_clima)
    if ajustes.contas_liberadas:
        blocos += [_agenda, lambda: _emails(contexto)]
    if not blocos:
        return True, (
            "Bom dia! Ainda não há fonte conectada para o resumo. Escolha uma cidade em AJUSTES, "
            "aba Aparência, para ver o clima, e libere uma conta de e-mail na aba Segurança para "
            "ver agenda e e-mails."
        )
    partes, erros = [], []
    for bloco in blocos:
        try:
            partes.append(bloco())
        except ErroDeFerramenta as erro:
            erros.append(str(erro))
            partes.append(str(erro))
    if len(erros) == len(blocos):  # nada foi lido: não é um resumo
        return False, erros[0]
    return True, "Bom dia! Seu resumo de hoje.\n\n" + "\n\n".join(partes)


HABILIDADE = Habilidade(
    "Desk",
    "Resumo do dia: clima, agenda e e-mails",
    (
        Acao(
            nome="bom_dia",
            descricao="Mostra o resumo do dia: clima da cidade escolhida e, nas contas liberadas "
            "do Outlook, agenda e e-mails não lidos de hoje. Use quando o usuário cumprimentar "
            "com bom dia ou pedir o resumo do dia. Não envia nada.",
            nivel=Nivel.LEITURA,
            executar=_bom_dia,
            comandos=(
                re.compile(
                    r"(?:bom\s+dia|resumo\s+do\s+dia|meu\s+dia)(?:,?\s+orion)?\s*[.!]*$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="bom dia",
            externo=True,  # assunto, remetente e local vêm de terceiros
            ordem=45,
        ),
    ),
)
