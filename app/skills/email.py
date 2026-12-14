"""Habilidade: ler os e-mails das contas liberadas."""

import re

from app.skills import Acao, Contexto, Habilidade, Nivel
from app.tools import ErroDeFerramenta, outlook


def _numero(email: outlook.Email, contexto: Contexto) -> str:
    """Número curto do e-mail nesta sessão: o identificador do Outlook não vai ao modelo."""
    chave = (email.conta, email.id)
    for numero, conhecido in contexto.emails.items():
        if conhecido == chave:
            return numero
    numero = str(len(contexto.emails) + 1)
    contexto.emails[numero] = chave
    return numero


def _cabecalho(email: outlook.Email, numero: str) -> str:
    marca = " (não lido)" if email.nao_lido else ""
    return (
        f"E-mail {numero}{marca} · {email.quando:%d/%m %H:%M} · conta {email.conta}\n"
        f"De: {email.remetente}\nAssunto: {email.assunto}"
    )


def _listar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    periodo = (args.get("periodo") or "hoje").strip().lower()
    achados = outlook.listar(periodo)
    if not achados:
        return True, "Nenhum e-mail no período."
    blocos = []
    for email in achados:
        trecho = " ".join(email.corpo.split())
        anexos = f"\nAnexos: {len(email.anexos)}" if email.anexos else ""
        blocos.append(f"{_cabecalho(email, _numero(email, contexto))}{anexos}\nInício: {trecho}")
    return True, "\n\n".join(blocos)


def _ler(args: dict, contexto: Contexto) -> tuple[bool, str]:
    numero = args["numero"].strip()
    if numero not in contexto.emails:
        raise ErroDeFerramenta("Não conheço esse número. Liste os e-mails antes.")
    email = outlook.ler(*contexto.emails[numero])
    anexos = f"\nAnexos (não abertos): {', '.join(email.anexos)}" if email.anexos else ""
    return True, f"{_cabecalho(email, numero)}\nPara: {email.para}{anexos}\n\n{email.corpo}"


HABILIDADE = Habilidade(
    "E-mails",
    "Listar e ler e-mails do Outlook",
    (
        Acao(
            nome="listar_emails",
            descricao="Lista os e-mails recebidos nas contas liberadas do Outlook, com o começo "
            "de cada um. Use para resumir ou procurar e-mails. Não envia nada.",
            nivel=Nivel.LEITURA,
            executar=_listar,
            parametros={"periodo": {"type": "string", "enum": list(outlook.PERIODOS)}},
            comandos=(
                re.compile(
                    r"(?:listar|liste|lista|mostrar|mostre)\s+(?:os\s+)?(?:meus\s+)?e-?mails"
                    r"(?:\s+(?:de\s+|da\s+)?(?P<periodo>hoje|semana|recentes))?$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="listar e-mails",
            externo=True,
            ordem=40,
        ),
        Acao(
            nome="ler_email",
            descricao="Lê um e-mail inteiro pelo número mostrado em listar_emails.",
            nivel=Nivel.LEITURA,
            executar=_ler,
            parametros={"numero": {"type": "string"}},
            obrigatorios=("numero",),
            comandos=(
                re.compile(r"(?:ler|leia|lê)\s+(?:o\s+)?e-?mail\s+(?P<numero>\d+)$", re.IGNORECASE),
            ),
            exemplo="ler e-mail 1",
            externo=True,
            ordem=41,
        ),
    ),
)
