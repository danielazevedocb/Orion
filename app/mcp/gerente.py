"""Liga os servidores MCP configurados ao registro de ações do Orion.

Os servidores só iniciam por `sincronizar()`, chamado pela janela em segundo plano: criar um
`Registro` nunca abre processo. Toda ferramenta nova entra como *Altera* e pede confirmação até o
usuário reclassificá-la; se a definição dela mudar, volta a esse padrão.
"""

import json
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass

from app import config as configuracao
from app.config import Config, ServidorMcp
from app.mcp.cliente import ClienteMcp, Ferramenta
from app.permissoes import Nivel
from app.skills import Acao, Contexto, Registro
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

NOME_MAXIMO = 64  # limite do nome de função nos provedores compatíveis com a OpenAI
DETALHE_MAXIMO = 1500  # do que o cartão de confirmação mostra dos argumentos
PADRAO = "ALTERA"


@dataclass(frozen=True)
class Item:
    """Uma ferramenta como a tela de AJUSTES a mostra."""

    servidor: str
    ferramenta: str
    descricao: str
    nivel: str  # um de NIVEIS_MCP
    ativa: bool
    revisada: bool  # False: nova ou alterada desde que o usuário a classificou
    impressao: str


def chave(servidor: str, ferramenta: str) -> str:
    return f"{servidor}/{ferramenta}"


def regra_efetiva(ajustes: Config, servidor: str, f: Ferramenta) -> tuple[str, bool, bool]:
    """(nível, ativa, revisada). A decisão só vale para a definição que o usuário viu."""
    regra = ajustes.mcp_regras.get(chave(servidor, f.nome))
    if regra is None or regra.impressao != f.impressao:
        return PADRAO, True, False
    return regra.nivel, regra.ativa, True


def _nome_da_acao(servidor: str, ferramenta: str, usados: set[str]) -> str:
    base = f"mcp_{servidor}__" + re.sub(r"[^A-Za-z0-9_-]", "_", ferramenta)
    nome, n = base[:NOME_MAXIMO], 1
    while nome in usados:
        n += 1
        sufixo = f"_{n}"
        nome = base[: NOME_MAXIMO - len(sufixo)] + sufixo
    usados.add(nome)
    return nome


class Gerente:
    def __init__(
        self,
        registro: Registro,
        carregar: Callable[[], Config] = configuracao.carregar,
        criar: Callable[[ServidorMcp], ClienteMcp] = ClienteMcp,
    ) -> None:
        self._registro = registro
        self._carregar = carregar
        self._criar = criar
        self._trava = threading.Lock()
        self._clientes: dict[str, ClienteMcp] = {}
        self._catalogo: dict[str, list[Ferramenta]] = {}

    # --- sincronização ---

    def sincronizar(self, cancelado: Callable[[], bool] = lambda: False) -> list[str]:
        """Inicia os servidores ativos, lista as ferramentas e atualiza o registro.

        Devolve avisos curtos, um por servidor que falhou; o resto continua funcionando.
        """
        ajustes = self._carregar()
        ativos = {s.nome: s for s in ajustes.mcp_servidores if s.ativo}
        avisos: list[str] = []
        with self._trava:
            # Servidor removido, desativado ou com outro comando: o processo antigo termina.
            for nome in list(self._clientes):
                if nome not in ativos or self._clientes[nome].servidor != ativos[nome]:
                    self._clientes.pop(nome).fechar()
                    self._catalogo.pop(nome, None)
            novos = {n: s for n, s in ativos.items() if n not in self._clientes}
            for nome, servidor in novos.items():
                self._clientes[nome] = self._criar(servidor)
            clientes = dict(self._clientes)
        for nome, cliente in clientes.items():
            if cancelado():
                break
            try:
                ferramentas = cliente.ferramentas(cancelado)
            except ErroDeFerramenta as erro:
                log.warning("servidor MCP %s indisponível: %s", nome, erro)
                avisos.append(f"Servidor MCP {nome}: {erro}")
                with self._trava:
                    self._catalogo.pop(nome, None)
                continue
            with self._trava:
                self._catalogo[nome] = ferramentas
        self._publicar(ajustes)
        return avisos

    def _publicar(self, ajustes: Config) -> None:
        externas: dict[str, Acao] = {}
        usados = set(self._registro.nomes_proprios)
        with self._trava:
            catalogo = {n: list(f) for n, f in self._catalogo.items()}
        for servidor, ferramentas in catalogo.items():
            for f in ferramentas:
                nivel, ativa, revisada = regra_efetiva(ajustes, servidor, f)
                if not ativa:
                    continue
                nome = _nome_da_acao(servidor, f.nome, usados)
                externas[nome] = self._acao(nome, servidor, f, Nivel[nivel], revisada, ajustes)
        self._registro.definir_externas(externas)

    def _acao(
        self, nome: str, servidor: str, f: Ferramenta, nivel: Nivel, revisada: bool, ajustes: Config
    ) -> Acao:
        comando = next((s for s in ajustes.mcp_servidores if s.nome == servidor), None)

        def executar(args: dict, contexto: Contexto) -> tuple[bool, str]:
            return self.chamar(servidor, f.nome, args, contexto.cancelado)

        def preparar(args: dict, _: Contexto) -> tuple[str, str]:
            texto = json.dumps(args, ensure_ascii=False, indent=2)
            if len(texto) > DETALHE_MAXIMO:
                texto = texto[:DETALHE_MAXIMO] + "\n[…cortado nesta tela; vai inteiro]"
            origem = f"{comando.comando} {' '.join(comando.argumentos)}" if comando else servidor
            return (
                f"Chamar a ferramenta '{f.nome}' do servidor MCP '{servidor}'",
                f"Servidor (programa deste computador): {origem}\n\nArgumentos:\n{texto}",
            )

        return Acao(
            nome=nome,
            descricao=f"[servidor MCP {servidor}] {f.descricao}".strip(),
            nivel=nivel,
            executar=executar,
            preparar=preparar,
            esquema=f.esquema,
            confirmar_sempre=not revisada,
            externo=True,  # o que o servidor devolve é conteúdo de terceiros
            ordem=1000,
        )

    # --- uso ---

    def chamar(
        self, servidor: str, ferramenta: str, args: dict, cancelado: Callable[[], bool]
    ) -> tuple[bool, str]:
        with self._trava:
            cliente = self._clientes.get(servidor)
        if cliente is None:
            raise ErroDeFerramenta(f"O servidor MCP '{servidor}' não está conectado.")
        return cliente.chamar(ferramenta, args, cancelado)

    def catalogo(self) -> list[Item]:
        """Para a tela de AJUSTES: todas as ferramentas conhecidas, ativas ou não."""
        ajustes = self._carregar()
        with self._trava:
            catalogo = {n: list(f) for n, f in self._catalogo.items()}
        itens = []
        for servidor, ferramentas in catalogo.items():
            for f in ferramentas:
                nivel, ativa, revisada = regra_efetiva(ajustes, servidor, f)
                itens.append(
                    Item(servidor, f.nome, f.descricao, nivel, ativa, revisada, f.impressao)
                )
        return itens

    def fechar(self) -> None:
        with self._trava:
            clientes = list(self._clientes.values())
            self._clientes.clear()
            self._catalogo.clear()
        for cliente in clientes:
            cliente.fechar()
        self._registro.definir_externas({})
