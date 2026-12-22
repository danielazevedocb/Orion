"""Habilidade: o Cérebro, notas em Markdown com busca por texto."""

import re

from app import cerebro
from app.permissoes import Opcao
from app.skills import Acao, Contexto, Habilidade, Nivel, sempre_pelo_agente

PRIVADA = Opcao("Privada: o Orion nunca a lê de volta nem a manda ao modelo", False)


def _preparar_nota(args: dict, contexto: Contexto) -> tuple[str, str]:
    texto = args["texto"].strip()
    titulo = " ".join(args.get("titulo", "").split())[: cerebro.TITULO_MAXIMO]
    return (
        f"GUARDAR uma nota no Cérebro{f': {titulo}' if titulo else ''}",
        f"{texto}\n\nVai para {cerebro.pasta()}, como arquivo Markdown.",
    )


def _anotar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    privada = contexto.escolhas.get("anotar", False)
    arquivo = cerebro.Cerebro().criar(
        args.get("titulo", ""), args["texto"], origem="orion", privada=privada
    )
    relativo = arquivo.relative_to(cerebro.pasta()).as_posix()
    return True, f"Nota guardada em '{relativo}'" + (" (privada)." if privada else ".")


def _buscar(args: dict, contexto: Contexto) -> tuple[bool, str]:
    achados = cerebro.Cerebro().buscar(
        args["consulta"],
        limite=5,
        tipo=args.get("tipo"),
        origem=args.get("origem"),
        desde=args.get("desde"),
        ate=args.get("ate"),
    )
    if not achados:
        return True, "Nenhuma nota encontrada para essa busca."
    linhas = []
    for r in achados:
        quando = f", {r.criada[:10]}" if r.criada else ""
        por = "ligada a uma nota achada" if r.via == "link" else f"por {r.via}"
        linhas.append(f"[{r.caminho}] {r.titulo} ({por}{quando}): {r.trecho}")
    return True, "Notas encontradas (cite o título e o arquivo ao responder):\n" + "\n".join(linhas)


def _ler(args: dict, contexto: Contexto) -> tuple[bool, str]:
    obj = cerebro.Cerebro()
    nota = obj.ler(args["caminho"])
    texto = f"[{nota.caminho}] {nota.titulo}\n\n{nota.texto[:6000]}"
    vizinhas = obj.vizinhas(nota.caminho)
    if vizinhas.saidas:
        texto += "\n\nLiga para: " + "; ".join(f"[{c}] {t}" for c, t in vizinhas.saidas)
    if vizinhas.entradas:
        texto += "\n\nCitada por: " + "; ".join(f"[{c}] {t}" for c, t in vizinhas.entradas)
    return True, texto


HABILIDADE = Habilidade(
    "Cérebro",
    "Guardar notas e buscar nelas",
    (
        Acao(
            nome="anotar",
            descricao="Guarda uma nota de texto no Cérebro do usuário (arquivo Markdown). Só use "
            "quando o usuário pedir para anotar ou lembrar algo. Nunca guarde senhas, chaves ou "
            "documentos pessoais. O usuário confirma antes.",
            nivel=Nivel.ALTERA,
            executar=_anotar,
            preparar=_preparar_nota,
            opcao=PRIVADA,
            parametros={
                "texto": {
                    "type": "string",
                    "description": "O que anotar, com as palavras do usuário.",
                },
                "titulo": {"type": "string", "description": "Título curto, opcional."},
            },
            obrigatorios=("texto",),
            comandos=(
                re.compile(
                    r"(?:anota|anotar|anote)(?:\s+isso)?\s*[:,\-]?\s+(?!isso\s*$)(?P<texto>.+)$",
                    re.IGNORECASE | re.DOTALL,
                ),
            ),
            exemplo="anota isso: a reunião com a Ana é na quinta",
            ordem=60,
            direto=sempre_pelo_agente,
        ),
        Acao(
            nome="buscar_notas",
            descricao="Busca nas notas do usuário (Cérebro) por texto e por significado, e devolve "
            "trechos com o arquivo de origem e notas ligadas às achadas. Use para perguntas sobre "
            "o que o usuário anotou, decidiu ou resumiu. Ao responder, cite o título e o arquivo "
            "da nota usada. Notas privadas não aparecem.",
            nivel=Nivel.LEITURA,
            executar=_buscar,
            parametros={
                "consulta": {"type": "string", "description": "Palavras-chave ou a pergunta."},
                "tipo": {"type": "string", "description": "Opcional: nota ou reuniao."},
                "origem": {
                    "type": "string",
                    "description": "Opcional: orion, reuniao ou importada.",
                },
                "desde": {"type": "string", "description": "Opcional: data inicial, AAAA-MM-DD."},
                "ate": {"type": "string", "description": "Opcional: data final, AAAA-MM-DD."},
            },
            obrigatorios=("consulta",),
            comandos=(
                re.compile(
                    r"(?:busca|buscar|busque|procura|procurar|procure)\s+(?:nas?\s+)?(?:minhas\s+)?"
                    r"notas\s+(?:sobre\s+|por\s+)?(?P<consulta>.+)$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="buscar nas notas reunião com a Ana",
            externo=True,  # nota pode trazer texto de terceiros (resumos de reunião, importadas)
            ordem=25,  # antes da web: "busca nas notas" é daqui
            direto=sempre_pelo_agente,
        ),
        Acao(
            nome="ler_nota",
            descricao="Lê uma nota do Cérebro pelo caminho que a busca devolveu, com as notas para "
            "onde ela aponta e as que a citam.",
            nivel=Nivel.LEITURA,
            executar=_ler,
            parametros={
                "caminho": {"type": "string", "description": "Caminho devolvido pela busca."}
            },
            obrigatorios=("caminho",),
            comandos=(
                re.compile(
                    r"(?:ler|leia|lê)\s+(?:a\s+)?nota\s+(?P<caminho>\"[^\"]+\"|.+)$", re.IGNORECASE
                ),
            ),
            externo=True,
            ordem=62,
        ),
    ),
)
