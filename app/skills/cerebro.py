"""Habilidade: o Cérebro, notas em Markdown com busca por texto."""

import re

from app import cerebro
from app.permissoes import Opcao
from app.skills import Acao, Contexto, Habilidade, Nivel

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
    achados = cerebro.Cerebro().buscar(args["consulta"], limite=5)
    if not achados:
        return True, "Nenhuma nota encontrada para essa busca."
    linhas = [f"[{r.caminho}] {r.titulo}: {r.trecho}" for r in achados]
    return True, "Notas encontradas (cite o título e o arquivo ao responder):\n" + "\n".join(linhas)


def _ler(args: dict, contexto: Contexto) -> tuple[bool, str]:
    nota = cerebro.Cerebro().ler(args["caminho"])
    return True, f"[{nota.caminho}] {nota.titulo}\n\n{nota.texto[:6000]}"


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
        ),
        Acao(
            nome="buscar_notas",
            descricao="Busca nas notas do usuário (Cérebro) por palavras-chave e devolve trechos "
            "com o arquivo de origem. Use para perguntas sobre o que o usuário anotou, decidiu "
            "ou resumiu. Ao responder, cite o título e o arquivo da nota usada. Notas privadas "
            "não aparecem.",
            nivel=Nivel.LEITURA,
            executar=_buscar,
            parametros={"consulta": {"type": "string", "description": "Palavras-chave da busca."}},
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
        ),
        Acao(
            nome="ler_nota",
            descricao="Lê uma nota do Cérebro pelo caminho que a busca devolveu.",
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
