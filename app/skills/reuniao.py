"""Habilidade: gravar o áudio de uma reunião (som do sistema e microfone)."""

import re

from app import config as configuracao
from app.permissoes import Opcao
from app.skills import Acao, Contexto, Habilidade, Nivel
from app.tools import ErroDeFerramenta
from app.voice import captura

TITULO_MAXIMO = 80
AVISO = (
    "Avise todos os participantes antes de gravar. Gravar uma conversa sem o conhecimento de quem "
    "participa pode violar a LGPD e a política da sua empresa."
)
CONFIDENCIAL = Opcao("Confidencial: só um modelo local resume", True)


def _gravador(contexto: Contexto) -> captura.Gravador:
    if contexto.gravador is None:
        raise ErroDeFerramenta("A gravação não está disponível aqui.")
    return contexto.gravador


def _titulo(texto: str) -> str:
    limpo = " ".join(texto.split())[:TITULO_MAXIMO]
    return limpo if limpo.isprintable() else ""


def _preparar_inicio(args: dict, contexto: Contexto) -> tuple[str, str]:
    gravador = _gravador(contexto)
    if gravador.ativa:
        raise ErroDeFerramenta("Já há uma gravação em andamento.")
    try:
        sistema, microfone = gravador.dispositivos()
    except captura.ErroDeGravacao as erro:
        raise ErroDeFerramenta(str(erro)) from erro
    minutos = configuracao.carregar().reuniao_duracao_maxima_min
    detalhe = (
        f"{AVISO}\n\n"
        f"Som do sistema: {sistema.nome if sistema else 'nenhum (só o microfone)'}\n"
        f"Microfone: {microfone.nome if microfone else 'nenhum (só o som do sistema)'}\n"
        f"Duração máxima: {minutos} min\n\n"
        "O áudio fica só neste computador. Nada é transcrito nem enviado agora. "
        "Com fone de ouvido, a gravação fica melhor: nas caixas de som, o microfone também "
        "capta a voz dos outros."
    )
    return "GRAVAR o som do computador e o microfone", detalhe


def _iniciar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    gravador = _gravador(contexto)
    confidencial = contexto.escolhas.get("iniciar_gravacao", True)
    minutos = configuracao.carregar().reuniao_duracao_maxima_min
    try:
        gravador.iniciar(_titulo(args.get("titulo", "")), confidencial, minutos)
    except captura.ErroDeGravacao as erro:
        raise ErroDeFerramenta(str(erro)) from erro
    return True, (
        f"Gravando, com limite de {minutos} min. Para parar, peça 'parar a gravação' ou clique "
        "em GRAVANDO."
    )


def _parar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    gravacao = _gravador(contexto).parar()
    if gravacao is None:
        raise ErroDeFerramenta("Não há gravação em andamento.")
    # Só o nome da pasta: o caminho completo traz o nome de usuário do Windows.
    return True, (
        f"Gravação parada: {captura.formatar(gravacao.duracao)}, guardada em "
        f"'{gravacao.pasta.name}'. A transcrição começa sozinha, em segundo plano; o aviso "
        "aparece em Notificações quando a ata estiver pronta."
    )


def _transcrever(args: dict, contexto: Contexto) -> tuple[bool, str]:
    """Para gravações que ficaram sem ata: o Orion foi fechado ou o modelo faltava."""
    processador = contexto.processador
    if processador is None:
        raise ErroDeFerramenta("A transcrição não está disponível aqui.")
    if contexto.gravador is not None and contexto.gravador.ativa:
        raise ErroDeFerramenta("Há uma gravação em andamento. Pare-a antes.")
    fila = processador.pendentes()
    if not fila:
        raise ErroDeFerramenta("Não há gravação esperando transcrição.")
    processador.enfileirar(fila[-1])
    resto = f" Ainda há {len(fila) - 1} mais antiga(s) sem transcrever." if len(fila) > 1 else ""
    return True, f"Transcrevendo a gravação mais recente, em segundo plano.{resto}"


_COMECAR = r"(?:começa|começar|comece|inicia|iniciar|inicie)"
_PARAR = r"(?:para|parar|pare|encerra|encerrar|encerre)"

HABILIDADE = Habilidade(
    "Reuniões",
    "Gravar e transcrever o áudio de uma reunião",
    (
        Acao(
            nome="iniciar_gravacao",
            descricao="Começa a gravar o som do computador e o microfone, para uma reunião. Só "
            "use quando o usuário pedir para gravar. O usuário confirma antes.",
            nivel=Nivel.IRREVERSIVEL,
            executar=_iniciar,
            preparar=_preparar_inicio,
            opcao=CONFIDENCIAL,
            parametros={"titulo": {"type": "string", "description": "Nome curto, opcional."}},
            comandos=(
                re.compile(
                    rf"(?:{_COMECAR}\s+(?:a\s+)?(?:gravação|gravacao|gravar)"
                    r"(?:\s+(?:da|de|a)\s+reuni[ãa]o)?|grav(?:a|ar|e)\s+(?:a\s+)?reuni[ãa]o)$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="gravar reunião",
            ordem=50,
        ),
        Acao(
            nome="parar_gravacao",
            descricao="Para a gravação da reunião e guarda o áudio.",
            nivel=Nivel.LEITURA,  # parar nunca pode exigir clique: só encerra o que foi iniciado
            executar=_parar,
            comandos=(
                re.compile(
                    rf"(?:{_PARAR}\s+(?:a\s+)?grava[çc][ãa]o(?:\s+(?:da\s+reuni[ãa]o|e\s+resum[eai]r?))?"
                    r"|(?:para|pare|parar)\s+e\s+resum[eai]r?)$",
                    re.IGNORECASE,
                ),
            ),
            ordem=51,
        ),
        Acao(
            nome="transcrever_reuniao",
            descricao="Transcreve a gravação de reunião mais recente que ficou sem transcrição. "
            "Acontece sozinho ao parar; use só se o usuário pedir.",
            nivel=Nivel.LEITURA,  # tudo local: nada sai do computador
            executar=_transcrever,
            comandos=(
                re.compile(
                    r"(?:transcreve|transcrever|transcreva)\s+(?:a\s+)?(?:reuni[ãa]o|grava[çc][ãa]o)$",
                    re.IGNORECASE,
                ),
            ),
            ordem=52,
        ),
    ),
)
