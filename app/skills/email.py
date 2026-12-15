"""Habilidade: ler os e-mails das contas liberadas, rascunhar e enviar."""

import re

from app import config as configuracao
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


def _conhecido(args: dict, contexto: Contexto) -> tuple[str, str]:
    numero = args["numero"].strip()
    if numero not in contexto.emails:
        raise ErroDeFerramenta("Não conheço esse número. Liste os e-mails antes.")
    return contexto.emails[numero]


def _ler(args: dict, contexto: Contexto) -> tuple[bool, str]:
    email = outlook.ler(*_conhecido(args, contexto))
    numero = args["numero"].strip()
    anexos = f"\nAnexos (não abertos): {', '.join(email.anexos)}" if email.anexos else ""
    return True, f"{_cabecalho(email, numero)}\nPara: {email.para}{anexos}\n\n{email.corpo}"


def _salvo(rascunho: outlook.Rascunho, contexto: Contexto) -> tuple[bool, str]:
    contexto.rascunhos_salvos += 1
    numero = str(contexto.rascunhos_salvos)
    contexto.rascunhos[numero] = (rascunho.conta, rascunho.id)
    copia = f"\nCc: {rascunho.copia}" if rascunho.copia else ""
    return True, (
        f"Rascunho {numero} salvo, não enviado. O usuário revisa e envia pelo Outlook, ou "
        "pede para você enviar.\n"
        f"Conta: {rascunho.conta}\nPara: {rascunho.para}{copia}\nAssunto: {rascunho.assunto}"
    )


def _preparar_rascunho(args: dict, _: Contexto) -> tuple[str, str]:
    conta = outlook.escolher_conta(args.get("conta", ""))
    para, assunto = outlook.validar_novo(args["para"], args.get("assunto", ""), args["corpo"])
    detalhe = f"Para: {para}\nAssunto: {assunto}\n\n{args['corpo']}"
    return f"Salvar um rascunho na conta {conta} (nada é enviado)", detalhe


def _criar_rascunho(args: dict, contexto: Contexto) -> tuple[bool, str]:
    rascunho = outlook.criar_rascunho(
        args.get("conta", ""), args["para"], args.get("assunto", ""), args["corpo"]
    )
    return _salvo(rascunho, contexto)


def _a_todos(args: dict) -> bool:
    return args.get("todos", "").strip().lower() == "sim"


def _preparar_resposta(args: dict, contexto: Contexto) -> tuple[str, str]:
    email = outlook.ler(*_conhecido(args, contexto))
    corpo = outlook.validar_texto(args["corpo"])
    quem = "a todos" if _a_todos(args) else "só ao remetente"
    detalhe = f"De: {email.remetente}\nAssunto: {email.assunto}\nResponder {quem}\n\n{corpo}"
    return f"Salvar um rascunho de resposta na conta {email.conta} (nada é enviado)", detalhe


def _responder(args: dict, contexto: Contexto) -> tuple[bool, str]:
    conhecido = _conhecido(args, contexto)
    return _salvo(outlook.responder(*conhecido, args["corpo"], _a_todos(args)), contexto)


def _do_rascunho(args: dict, contexto: Contexto) -> tuple[str, tuple[str, str]]:
    numero = args["numero"].strip()
    if numero not in contexto.rascunhos:
        raise ErroDeFerramenta("Só envio rascunhos salvos por mim nesta conversa.")
    return numero, contexto.rascunhos[numero]


def _preparar_envio(args: dict, contexto: Contexto) -> tuple[str, str]:
    numero, (conta, id_do_item) = _do_rascunho(args, contexto)
    envio = outlook.ler_rascunho(conta, id_do_item)
    if not envio.para and not envio.copia and not envio.oculta:
        raise ErroDeFerramenta("O rascunho não tem destinatário.")
    todos = (*envio.para, *envio.copia, *envio.oculta)
    if any("@" not in endereco for endereco in todos):
        raise ErroDeFerramenta("Há destinatário sem endereço de e-mail. Corrija no Outlook.")
    contexto.aprovados[numero] = envio.impressao
    quem = ", ".join(envio.para or envio.copia or envio.oculta)
    return f"ENVIAR este e-mail agora, pela conta {conta}, para {quem}", envio.texto()


def _enviar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    numero, (conta, id_do_item) = _do_rascunho(args, contexto)
    # Vale para uma confirmação só: um segundo pedido tem de passar pelo cartão de novo.
    envio = outlook.enviar(conta, id_do_item, contexto.aprovados.pop(numero, None))
    del contexto.rascunhos[numero]
    return True, (
        f"E-mail entregue ao Outlook, conta {conta}, para {'; '.join(envio.para) or 'Cc/Cco'}. "
        "O Outlook faz o envio; se estiver offline, ele sai ao reconectar."
    )


_PARAMETROS_DO_RASCUNHO = {
    "para": {"type": "string", "description": "Endereços separados por ;"},
    "assunto": {"type": "string"},
    "corpo": {"type": "string"},
    "conta": {"type": "string", "description": "Conta de origem, se houver mais de uma."},
}


def _parametros_do_rascunho() -> dict[str, dict]:
    """O modelo precisa saber quais contas existem para escolher uma delas."""
    contas = list(configuracao.carregar().contas_liberadas)
    if not contas:
        return _PARAMETROS_DO_RASCUNHO
    return {
        **_PARAMETROS_DO_RASCUNHO,
        "conta": {**_PARAMETROS_DO_RASCUNHO["conta"], "enum": contas},
    }


HABILIDADE = Habilidade(
    "E-mails",
    "Ler, rascunhar e enviar e-mails no Outlook",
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
        Acao(
            nome="criar_rascunho",
            descricao="Salva um e-mail novo nos Rascunhos do Outlook. Não envia. O usuário "
            "confirma antes. Não invente endereços.",
            nivel=Nivel.ALTERA,
            executar=_criar_rascunho,
            preparar=_preparar_rascunho,
            parametros=_PARAMETROS_DO_RASCUNHO,
            parametros_atuais=_parametros_do_rascunho,
            obrigatorios=("para", "corpo"),
            ordem=42,
        ),
        Acao(
            nome="responder_email",
            descricao="Salva nos Rascunhos uma resposta a um e-mail já listado. Não envia. O "
            "usuário confirma antes.",
            nivel=Nivel.ALTERA,
            executar=_responder,
            preparar=_preparar_resposta,
            parametros={
                "numero": {"type": "string"},
                "corpo": {"type": "string", "description": "Só o texto novo da resposta."},
                "todos": {"type": "string", "enum": ["nao", "sim"]},
            },
            obrigatorios=("numero", "corpo"),
            externo=True,
            ordem=43,
        ),
        Acao(
            nome="enviar_email",
            descricao="Envia um rascunho salvo por criar_rascunho ou responder_email, pelo número "
            "dele. Use só quando o usuário pedir para enviar. O usuário confirma o conteúdo exato.",
            nivel=Nivel.IRREVERSIVEL,
            executar=_enviar,
            preparar=_preparar_envio,
            parametros={"numero": {"type": "string", "description": "Número do rascunho."}},
            obrigatorios=("numero",),
            exemplo="",
            ordem=44,
        ),
    ),
)
