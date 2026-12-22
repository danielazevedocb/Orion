"""Habilidade: arquivos de texto nas pastas liberadas."""

import re

from app.skills import Acao, Habilidade, Nivel, sempre_pelo_agente
from app.tools import arquivos

_PASTA = {
    "type": "string",
    "description": "Subpasta da pasta do Orion ou caminho completo de uma pasta "
    "liberada; vazio para a principal.",
}
_CAMINHO = {
    "type": "string",
    "description": "Caminho relativo à pasta do Orion (ex.: notas.txt) ou caminho "
    "completo dentro de uma pasta liberada.",
}


def _preparar_criacao(args: dict, _) -> tuple[str, str]:
    conteudo = args.get("conteudo", "")
    destino = arquivos.destino_de_criacao(args["caminho"], conteudo)
    return f"Criar o arquivo {destino}", conteudo


HABILIDADE = Habilidade(
    "Arquivos",
    "Listar, ler e criar arquivos",
    (
        Acao(
            nome="listar_arquivos",
            descricao="Lista os arquivos da pasta do Orion (Documentos\\Orion) ou de outra "
            "pasta liberada. Para o usuário ver as pastas dele, abra o explorador de arquivos.",
            nivel=Nivel.LEITURA,
            executar=lambda args, _: (True, arquivos.listar(args.get("pasta", ""))),
            parametros={"pasta": _PASTA},
            comandos=(
                re.compile(
                    r"(?:listar|liste|lista|mostrar|mostre)\s+(?:os\s+)?(?:meus\s+)?arquivos"
                    r"(?:\s+(?:em|de|da pasta|na pasta)\s+(?P<pasta>.+))?$",
                    re.IGNORECASE,
                ),
            ),
            exemplo="listar arquivos",
            externo=True,
            ordem=20,
        ),
        Acao(
            nome="ler_arquivo",
            descricao="Lê um arquivo de texto de uma pasta liberada.",
            nivel=Nivel.LEITURA,
            executar=lambda args, _: (True, arquivos.ler(args["caminho"])),
            parametros={"caminho": _CAMINHO},
            obrigatorios=("caminho",),
            comandos=(
                re.compile(r"(?:ler|leia|lê)\s+(?:o\s+)?arquivo\s+(?P<caminho>.+)$", re.IGNORECASE),
            ),
            exemplo="ler arquivo notas.txt",
            externo=True,
            ordem=21,
        ),
        Acao(
            nome="criar_arquivo",
            descricao="Cria um arquivo de texto novo em uma pasta liberada. Não sobrescreve. "
            "O usuário confirma antes.",
            nivel=Nivel.ALTERA,
            executar=lambda args, _: (
                True,
                arquivos.criar(args["caminho"], args.get("conteudo", "")),
            ),
            preparar=_preparar_criacao,
            parametros={"caminho": _CAMINHO, "conteudo": {"type": "string"}},
            obrigatorios=("caminho",),
            comandos=(
                re.compile(
                    r"(?:criar|crie|cria)\s+(?:o\s+|um\s+)?arquivo\s+(?P<caminho>\"[^\"]+\"|\S+)"
                    r"(?:\s+com\s+(?P<conteudo>.+))?$",
                    re.IGNORECASE | re.DOTALL,
                ),
            ),
            exemplo="criar arquivo notas.txt com comprar café",
            ordem=22,
            direto=sempre_pelo_agente,
        ),
    ),
)
