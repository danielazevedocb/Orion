"""Exportar, importar e apagar os dados do usuário (índice, seção 7). Sem chaves na cópia."""

import json
import logging
import shutil
from dataclasses import replace
from pathlib import Path

from app import cerebro, registros, segredos, uso
from app import config as configuracao
from app.config import NOMES_DE_PERFIL, Config, erro_na_url, host
from app.filtro import ocultar
from app.permissoes import MODOS
from app.plugins import pasta_do_cache
from app.tools import abrir_app, arquivos
from app.voice import captura

log = logging.getLogger(__name__)

FORMATO = "orion-configuracoes"
VERSAO = 1
TAMANHO_MAXIMO = 100_000  # bytes; uma exportação real tem poucos KB
PASTAS_MAXIMAS = 20
TEXTO_MAXIMO = 260  # caracteres de uma URL, modelo ou pasta


class ErroDeDados(Exception):
    """Mensagem pronta para mostrar ao usuário."""


def _cabe_no_resumo(texto: str) -> bool:
    """Sem quebras de linha nem textos enormes, que falsificariam ou esconderiam o resumo."""
    return texto.isprintable() and len(texto) <= TEXTO_MAXIMO


def exportar(config: Config, destino: Path) -> None:
    """A chave pode ter sido colada por engano na URL ou no modelo: isso não sai daqui."""
    chaves = [chave for p in config.perfis.values() if (chave := segredos.obter_chave(p)[0])]
    for perfil in config.perfis.values():
        suspeito = any(ocultar(v, conhecidos=chaves) != v for v in (perfil.url, perfil.modelo))
        if suspeito or erro_na_url(perfil.url):
            raise ErroDeDados(
                f"Confira a URL e o modelo do perfil {NOMES_DE_PERFIL[perfil.nome]}: "
                "são inválidos ou parecem conter um segredo."
            )
    conteudo = {"formato": FORMATO, "versao": VERSAO, **configuracao.para_dados(config)}
    # Servidores MCP são programas deste computador: não viajam em arquivo de configuração.
    conteudo.pop("mcp_servidores", None)
    conteudo.pop("mcp_regras", None)
    conteudo.pop("plugins_ativos", None)  # plugin é código: só o usuário o liga, neste computador
    try:
        configuracao.gravar_json(destino, conteudo)
    except OSError as erro:
        log.warning("falha ao exportar", exc_info=True)
        raise ErroDeDados("Não consegui gravar o arquivo.") from erro


def ler_exportacao(origem: Path) -> tuple[Config, list[str]]:
    """(configuração, pastas e programas recusados).

    O arquivo é entrada externa: na dúvida, nada muda.
    """
    try:
        with origem.open("rb") as arquivo:
            bruto = arquivo.read(TAMANHO_MAXIMO + 1)
    except OSError as erro:
        raise ErroDeDados("Não consegui ler o arquivo.") from erro
    invalido = ErroDeDados("Este arquivo não é uma exportação válida do Orion.")
    if len(bruto) > TAMANHO_MAXIMO:
        raise invalido
    try:
        conteudo = json.loads(bruto.decode("utf-8-sig"))
        if conteudo["formato"] != FORMATO or conteudo["versao"] != VERSAO:
            raise invalido
        novo = configuracao.de_dados(conteudo)
        pastas = conteudo.get("pastas_extras", [])
        if not isinstance(pastas, list):
            raise invalido
        pedidas = [str(pasta) for pasta in pastas]
        programas = conteudo.get("programas_extras", {})
        if not isinstance(programas, dict):
            raise invalido
        textos = [*pedidas, *(v for p in novo.perfis.values() for v in (p.url, p.modelo))]
        textos += [str(texto) for par in programas.items() for texto in par]
        textos += novo.contas_liberadas
        if (
            len(pedidas) > PASTAS_MAXIMAS
            or len(programas) > abrir_app.PROGRAMAS_MAXIMOS
            or not all(map(_cabe_no_resumo, textos))
        ):
            raise invalido
        for perfil in novo.perfis.values():
            if erro_na_url(perfil.url) or not perfil.modelo.strip():
                raise invalido
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as erro:
        raise invalido from erro
    # As pastas valem para o outro computador: aqui passam pela mesma regra de liberação.
    aceitas = tuple(p for p in novo.pastas_extras if not arquivos.problema_na_pasta(p))
    recusadas = [p for p in pedidas if p not in aceitas]
    liberados = tuple(
        (nome, caminho)
        for nome, caminho in novo.programas_extras
        if abrir_app.problema_no_programa(nome, caminho) is None
    )
    aceitos = dict(liberados)
    recusadas += [nome for nome in programas if nome not in aceitos]
    # Um arquivo de fora nunca liga o microfone nem inicia programa: quem decide é o usuário, em
    # AJUSTES. Os servidores MCP daqui ficam como estão; o arquivo não os traz nem os apaga.
    atual = configuracao.carregar()
    return (
        replace(
            novo,
            pastas_extras=aceitas,
            programas_extras=liberados,
            voz_palavra_de_ativacao=False,
            mcp_servidores=atual.mcp_servidores,
            mcp_regras=atual.mcp_regras,
            plugins_ativos=atual.plugins_ativos,
        ),
        recusadas,
    )


def resumir(novo: Config, recusadas: list[str]) -> str:
    """O que muda onde importa para a segurança: destino das conversas, confirmação e pastas."""
    linhas = [
        f"{NOMES_DE_PERFIL[nome]}: {host(perfil.url)} ({perfil.modelo})"
        for nome, perfil in novo.perfis.items()
    ]
    if novo.troca_automatica:
        linhas.append("Troca automática: ligada (um perfil responde pelo outro se ele falhar)")
    linhas.append(f"Confirmação: {MODOS[novo.modo_confirmacao][0]}")
    if novo.orcamento_mensal:
        tokens = f"{novo.orcamento_mensal:,}".replace(",", ".")
        bloqueio = "com bloqueio" if novo.bloquear_no_orcamento else "só aviso"
        linhas.append(f"Orçamento mensal: {tokens} tokens ({bloqueio})")
    else:
        linhas.append("Orçamento mensal: nenhum")
    linhas.append(f"Pastas liberadas: {', '.join(novo.pastas_extras) or 'nenhuma'}")
    programas = [f"{nome} ({caminho})" for nome, caminho in novo.programas_extras]
    linhas.append(f"Programas liberados: {', '.join(programas) or 'só os padrão'}")
    linhas.append(f"Contas de e-mail liberadas: {', '.join(novo.contas_liberadas) or 'nenhuma'}")
    linhas.append("Servidores MCP e plugins: não são importados; os daqui continuam como estão")
    if recusadas:
        linhas.append(f"Ignorados (não podem ser liberados aqui): {', '.join(recusadas)}")
    return "\n".join(linhas)


def apagar_tudo(config: Config) -> list[str]:
    """Devolve o que não pôde ser apagado. Os arquivos do usuário em Documentos ficam."""
    falhas = []
    try:
        segredos.apagar_todas(config.perfis.values())
    except Exception:  # o cofre do Windows também lança erros fora de KeyringError
        log.warning("falha ao apagar as chaves", exc_info=True)
        falhas.append("chaves do Gerenciador de Credenciais")

    registros.encerrar()
    pasta_dos_ajustes = configuracao.caminho().parent
    alvos = {
        "logs": list(registros.pasta().glob(f"{registros.ARQUIVO}*")),
        "configurações": [configuracao.caminho(), *pasta_dos_ajustes.glob("*.tmp")],
        "contagem de uso": [uso.caminho(), *uso.caminho().parent.glob("*.tmp")],
        # O índice guarda o texto das notas, inclusive das privadas; as notas em si ficam.
        "índice do Cérebro": [
            cerebro.caminho_do_indice(),
            cerebro.caminho_do_indice().with_suffix(".db-journal"),
            cerebro.caminho_do_indice().with_suffix(".db-wal"),
        ],
    }
    for nome, caminhos in alvos.items():
        try:
            for caminho in caminhos:
                caminho.unlink(missing_ok=True)
        except OSError:
            log.warning("falha ao apagar: %s", nome, exc_info=True)
            falhas.append(nome)

    try:  # o áudio das reuniões é dado de terceiros: não fica para trás
        shutil.rmtree(captura.pasta(), ignore_errors=False)
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("falha ao apagar: áudio das reuniões", exc_info=True)
        falhas.append("áudio das reuniões")

    # O bytecode dos plugins é cache; o código deles é do usuário e fica onde está.
    shutil.rmtree(pasta_do_cache(), ignore_errors=True)

    # Só pastas que ficaram vazias; o que o usuário guardou nelas permanece.
    for pasta in (registros.pasta(), registros.pasta().parent, pasta_dos_ajustes):
        try:
            pasta.rmdir()
        except OSError:
            pass
    return falhas
