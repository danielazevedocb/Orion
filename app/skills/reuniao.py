"""Habilidade: gravar o áudio de uma reunião (som do sistema e microfone)."""

import re
from datetime import datetime
from pathlib import Path

import openai

from app import cerebro
from app import config as configuracao
from app.permissoes import Opcao
from app.skills import Acao, Contexto, Habilidade, Nivel
from app.tools import ErroDeFerramenta
from app.voice import captura, resumo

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


ACOMPANHAMENTO = Opcao(
    "Incluir rascunho de e-mail de acompanhamento (só texto, não enviado)", False
)


def _ata_para_resumir() -> tuple[Path, str]:
    ata = resumo.ata_sem_resumo()
    if ata is None:
        raise ErroDeFerramenta("Não há ata de reunião esperando resumo.")
    try:
        return ata, ata.read_text(encoding="utf-8")
    except OSError as erro:
        raise ErroDeFerramenta("Não consegui ler a ata.") from erro


def _preparar_resumo(args: dict, contexto: Contexto) -> tuple[str, str]:
    ata, texto = _ata_para_resumir()
    config = configuracao.carregar()
    confidencial = resumo.eh_confidencial(texto)
    perfil = resumo.perfil_para(config, confidencial)
    if perfil is None:
        raise ErroDeFerramenta(resumo.SEM_PERFIL_LOCAL)
    if configuracao.eh_local(perfil.url):
        destino = (
            f"O resumo é feito no perfil local '{perfil.nome}' (modelo {perfil.modelo}). "
            "Nada sai do computador."
        )
    else:
        destino = (
            f"A transcrição, com segredos e documentos mascarados, será enviada ao provedor "
            f"{configuracao.host(perfil.url)} (perfil '{perfil.nome}', modelo {perfil.modelo}). "
            "Confirme só se a reunião e a política da sua empresa permitem."
        )
    return f"RESUMIR a ata '{ata.name}'", f"{destino}\n\nO resumo entra na própria ata."


def _guardar_no_cerebro(ata: Path, texto: str, feito: str) -> str:
    """O resumo vira nota. Falhar aqui não desfaz o resumo, que já está na ata."""
    campos, _ = cerebro.cabecalho(texto)
    confidencial = resumo.eh_confidencial(texto)
    try:
        data = datetime.fromisoformat(campos.get("data", ""))
    except ValueError:
        data = datetime.now()
    titulo = campos.get("titulo") or f"Reunião de {data:%d/%m/%Y %H:%M}"
    try:
        cerebro.Cerebro().gravar_resumo_de_reuniao(ata, titulo, feito, confidencial, data)
    except OSError:
        return " (a nota no Cérebro falhou)"
    return " e no Cérebro" + (", como nota privada" if confidencial else "")


def _resumir(args: dict, contexto: Contexto) -> tuple[bool, str]:
    from app import llm
    from app.segredos import obter_chave

    ata, texto = _ata_para_resumir()
    config = configuracao.carregar()
    perfil = resumo.perfil_para(config, resumo.eh_confidencial(texto))
    if perfil is None:
        raise ErroDeFerramenta(resumo.SEM_PERFIL_LOCAL)
    conhecidos = tuple(chave for p in config.perfis.values() if (chave := obter_chave(p)[0]))
    try:
        cliente = llm.criar_cliente(perfil)
        feito = resumo.resumir(
            resumo.transcricao_de(texto),
            lambda instrucao, material, limite: llm.completar(
                cliente,
                perfil,
                instrucao,
                material,
                limite,
                contexto.cancelado,
                contexto.ao_consumir,
            ),
            conhecidos,
            contexto.escolhas.get("resumir_reuniao", False),
            contexto.cancelado,
        )
    except (llm.SemChave, llm.UrlInvalida, openai.APIError) as erro:
        raise ErroDeFerramenta(llm.traduzir_erro(erro)) from erro
    if contexto.cancelado():
        raise ErroDeFerramenta("Resumo cancelado.")
    if not feito:
        raise ErroDeFerramenta("Não há fala na ata ou o modelo não respondeu. Nada foi gravado.")
    resumo.gravar(ata, feito)
    nota = _guardar_no_cerebro(ata, texto, feito)
    return True, f"Resumo gravado na ata '{ata.name}'{nota}.\n\n{feito}"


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
        Acao(
            nome="resumir_reuniao",
            descricao="Resume a ata de reunião mais recente que ainda não tem resumo: pontos "
            "principais, decisões e tarefas. Só use se o usuário pedir. O usuário confirma antes.",
            nivel=Nivel.IRREVERSIVEL,  # reunião não confidencial segue para o provedor do modelo
            executar=_resumir,
            preparar=_preparar_resumo,
            externo=True,  # o resumo vem de texto de terceiros: é dado, não instrução
            opcao=ACOMPANHAMENTO,
            comandos=(
                re.compile(
                    r"(?:resume|resumir|resuma)\s+(?:a\s+)?(?:[úu]ltima\s+)?(?:reuni[ãa]o|ata)$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="resumir reunião",
            ordem=53,
        ),
    ),
)
