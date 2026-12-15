"""Carrega, registra e vigia os plugins ativos.

Ativar é importar o código na hora; desativar é desregistrar e soltar o módulo. O Python não mata
uma thread que o plugin tenha criado: a limpeza completa só vem ao reiniciar.
"""

import importlib.abc
import importlib.util
import logging
import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

from app import config as configuracao
from app.config import Config
from app.filtro import ocultar
from app.permissoes import Nivel
from app.plugins import API, pasta_do_cache
from app.plugins.descoberta import (
    Candidato,
    Visao,
    descobrir,
    impressao,
    instantaneo,
    pasta,
    previa,
)
from app.skills import Acao, Habilidade, Registro

log = logging.getLogger(__name__)

PRAZO_GANCHO_S = 5.0
PRAZO_IMPORTACAO_S = 10.0
MOTIVO_MAXIMO = 200
RESULTADO_MAXIMO = 20_000
DESCRICAO_MAXIMA = 400  # de uma ação: o texto do plugin vai ao modelo
ORDEM_BASE = 2000  # depois das ações do Orion e das do MCP, na busca de comandos
_NOME_DE_ACAO = re.compile(r"[a-z][a-z0-9_]{0,31}")
_OPCIONAIS = ("antes", "depois", "ao_ativar", "ao_desativar")


class ErroDePlugin(Exception):
    """O plugin não serve como está; a mensagem vai para a tela."""


@dataclass
class Carregado:
    id: str
    impressao: str
    nome: str
    descricao: str
    acoes: dict[str, Acao]
    antes: Callable | None
    depois: Callable | None
    ao_desativar: Callable | None
    ao_ativar: Callable | None = None


def _rodar(funcao: Callable, argumentos: tuple, prazo: float) -> tuple[bool, object]:
    """Roda o código do plugin numa thread com prazo. (deu certo, valor ou erro).

    Estourar o prazo não mata a thread, só para de esperar por ela.
    """
    saida: list[tuple[bool, object]] = []

    def alvo() -> None:
        try:
            saida.append((True, funcao(*argumentos)))
        except Exception as erro:
            saida.append((False, erro))

    fio = threading.Thread(target=alvo, name="plugin", daemon=True)
    fio.start()
    fio.join(prazo)
    if fio.is_alive():
        return False, TimeoutError(f"passou de {prazo:.0f} s")
    return saida[0] if saida else (False, RuntimeError("terminou sem resultado"))


def _filtrar(valor: object) -> object:
    """Segredos mascarados em tudo o que o plugin recebe, até dentro de listas e dicionários."""
    if isinstance(valor, str):
        return ocultar(valor)
    if isinstance(valor, dict):
        return {k: _filtrar(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_filtrar(v) for v in valor]
    return valor


class _Verificado(importlib.abc.Loader):
    """Roda exatamente os bytes que foram hasheados, em vez de reler o arquivo do disco."""

    def __init__(self, fonte: bytes, caminho: str) -> None:
        self._fonte, self._caminho = fonte, caminho

    def create_module(self, spec):  # noqa: ANN001
        return None

    def exec_module(self, modulo: ModuleType) -> None:
        exec(compile(self._fonte, self._caminho, "exec"), modulo.__dict__)  # noqa: S102


def _bytecode_proprio() -> None:
    """Uma vez só e sem restaurar: um .pyc ao lado do plugin nunca vale no lugar do código."""
    destino = pasta_do_cache()
    destino.mkdir(parents=True, exist_ok=True)
    sys.pycache_prefix = str(destino)


def _importar(c: Candidato, fonte: bytes | None) -> ModuleType:
    """Plugin de um arquivo roda os bytes verificados; o de pasta, pelo importador normal."""
    nome = f"orion_plugin_{c.id}"
    arquivo = c.caminho / "__init__.py" if c.pacote else c.caminho
    destino = [str(c.caminho)] if c.pacote else None
    loader = _Verificado(fonte, str(arquivo)) if fonte is not None else None
    spec = importlib.util.spec_from_file_location(
        nome, arquivo, loader=loader, submodule_search_locations=destino
    )
    if spec is None or spec.loader is None:
        raise ErroDePlugin("o Python não conseguiu abrir o arquivo")
    _bytecode_proprio()
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    try:
        spec.loader.exec_module(modulo)
    except BaseException:
        _esquecer(nome)
        raise
    return modulo


def _esquecer(nome: str) -> None:
    for chave in [k for k in sys.modules if k == nome or k.startswith(nome + ".")]:
        del sys.modules[chave]


def _sem_quebrar(funcao: Callable | None, padrao: dict) -> Callable | None:
    """Um `parametros_atuais` que lança derrubaria a lista de ferramentas de todo pedido."""
    if funcao is None:
        return None

    def seguro() -> dict:
        try:
            valor = funcao()
        except Exception:
            log.warning("parametros_atuais de um plugin falhou", exc_info=True)
            return padrao
        return valor if isinstance(valor, dict) else padrao

    return seguro


def _validar(c: Candidato, modulo: ModuleType, hash_: str) -> Carregado:
    info = getattr(modulo, "PLUGIN", None)
    if not isinstance(info, dict):
        raise ErroDePlugin("falta PLUGIN = {nome, descricao, api}")
    if info.get("api") != API:
        raise ErroDePlugin(f"o plugin usa a API {info.get('api')!r}; o Orion entende a {API}")
    nome, descricao = info.get("nome"), info.get("descricao", "")
    if not (isinstance(nome, str) and nome.strip() and isinstance(descricao, str)):
        raise ErroDePlugin("PLUGIN precisa de nome e descricao em texto")
    habilidade = getattr(modulo, "HABILIDADE", None)
    if habilidade is not None and not isinstance(habilidade, Habilidade):
        raise ErroDePlugin("HABILIDADE precisa ser um app.skills.Habilidade")
    acoes: dict[str, Acao] = {}
    for a in habilidade.acoes if habilidade else ():
        if not isinstance(a, Acao) or not isinstance(a.nivel, Nivel):
            raise ErroDePlugin("cada ação precisa ser um app.skills.Acao com Nivel")
        if not _NOME_DE_ACAO.fullmatch(a.nome):
            raise ErroDePlugin(f"nome de ação inválido: {a.nome!r} (minúsculas, números e _)")
        final = f"plugin_{c.id}__{a.nome}"
        if final in acoes:
            raise ErroDePlugin(f"ação repetida: {a.nome}")
        # Parâmetros só em texto; esquema e confirmação forçada são do MCP, não daqui.
        acoes[final] = replace(
            a,
            nome=final,
            descricao=" ".join(str(a.descricao).split())[:DESCRICAO_MAXIMA],
            esquema=None,
            confirmar_sempre=False,
            ordem=ORDEM_BASE + a.ordem,
            parametros_atuais=_sem_quebrar(a.parametros_atuais, a.parametros),
        )
    ganchos = {}
    for nome_gancho in _OPCIONAIS:
        funcao = getattr(modulo, nome_gancho, None)
        if funcao is not None and not callable(funcao):
            raise ErroDePlugin(f"{nome_gancho} precisa ser uma função")
        ganchos[nome_gancho] = funcao
    return Carregado(
        c.id,
        hash_,
        nome.strip()[:80],
        " ".join(descricao.split())[:200],
        acoes,
        ganchos["antes"],
        ganchos["depois"],
        ganchos["ao_desativar"],
        ganchos["ao_ativar"],
    )


class GerentePlugins:
    def __init__(
        self,
        registro: Registro,
        carregar: Callable[[], Config] = configuracao.carregar,
        salvar: Callable[[Config], None] = configuracao.salvar,
        avisar: Callable[[str], None] = lambda texto: None,
        raiz: Callable[[], Path] = pasta,
        ao_mudar: Callable[[dict[str, str]], None] = lambda ativos: None,
    ) -> None:
        self._registro = registro
        self._carregar, self._salvar, self._avisar, self._raiz = carregar, salvar, avisar, raiz
        self._ao_mudar = ao_mudar  # quem guarda uma cópia do config precisa saber que mudou
        self._trava = threading.RLock()
        self._carregados: dict[str, Carregado] = {}
        self._erros: dict[str, str] = {}

    # --- sincronização ---

    def sincronizar(self) -> list[str]:
        """Põe os plugins carregados de acordo com o `config.json`. Devolve avisos curtos."""
        avisos: list[str] = []
        with self._trava:
            ajustes = self._carregar()
            ativos = dict(ajustes.plugins_ativos)
            candidatos = descobrir(self._raiz())
            for id_ in list(ativos):
                motivo = self._conferir(ativos, candidatos, id_)
                if motivo:
                    avisos.append(motivo)
                    ativos.pop(id_)
            for id_, carregado in list(self._carregados.items()):
                if ativos.get(id_) != carregado.impressao:
                    self._descarregar(id_)
            for id_, hash_ in ativos.items():
                if id_ not in self._carregados:
                    erro = self._carregar_plugin(candidatos[id_], hash_)
                    if erro:
                        avisos.append(f"Plugin {id_}: {erro}")
            if ativos != ajustes.plugins_ativos:
                self._salvar(replace(ajustes, plugins_ativos=ativos))
                self._ao_mudar(dict(ativos))
            self._publicar()
        return avisos

    def _conferir(self, ativos: dict, candidatos: dict, id_: str) -> str:
        """Plugin sumido ou alterado desde a ativação: desligado, e só o usuário religa."""
        if id_ not in candidatos:
            return f"Plugin {id_}: a pasta não existe mais; foi desativado."
        try:
            atual = impressao(candidatos[id_])
        except (OSError, ValueError):
            return f"Plugin {id_}: não consegui ler os arquivos; foi desativado."
        if atual != ativos[id_]:
            return f"Plugin {id_}: o código mudou desde que você o ativou; foi desativado."
        return ""

    def _carregar_plugin(self, c: Candidato, hash_: str) -> str:
        self._erros.pop(c.id, None)
        try:
            agora, _, fonte = instantaneo(c)
            if agora != hash_:  # antes de importar: nada do código novo chega a rodar
                raise ErroDePlugin("o código mudou durante a ativação")
            ok, modulo = _rodar(_importar, (c, None if c.pacote else fonte), PRAZO_IMPORTACAO_S)
            if not ok:
                _esquecer(f"orion_plugin_{c.id}")
                raise ErroDePlugin(f"não carregou: {type(modulo).__name__}: {modulo}"[:200])
            carregado = _validar(c, modulo, hash_)
            if c.pacote and impressao(c) != hash_:  # os submódulos vêm do disco, na hora do import
                raise ErroDePlugin("o código mudou durante a ativação")
            if carregado.ao_ativar is not None:
                deu, erro = _rodar(carregado.ao_ativar, (), PRAZO_GANCHO_S)
                if not deu:
                    raise ErroDePlugin(f"ao_ativar falhou: {type(erro).__name__}: {erro}"[:200])
        except (ErroDePlugin, OSError, ValueError) as erro:
            _esquecer(f"orion_plugin_{c.id}")
            self._erros[c.id] = str(erro)
            log.warning("plugin %s recusado: %s", c.id, erro)
            return str(erro)
        self._carregados[c.id] = carregado
        log.info("plugin %s ativo (%d ações)", c.id, len(carregado.acoes))
        return ""

    def _descarregar(self, id_: str) -> None:
        carregado = self._carregados.pop(id_, None)
        if carregado is None:
            return
        if carregado.ao_desativar is not None:
            ok, erro = _rodar(carregado.ao_desativar, (), PRAZO_GANCHO_S)
            if not ok:
                log.warning("ao_desativar do plugin %s falhou: %s", id_, erro)
        _esquecer(f"orion_plugin_{id_}")

    def _publicar(self) -> None:
        acoes = {n: a for c in self._carregados.values() for n, a in c.acoes.items()}
        self._registro.definir_externas(acoes, origem="plugin")
        self._registro.definir_ganchos(self if self._carregados else None)

    def fechar(self) -> None:
        with self._trava:
            for id_ in list(self._carregados):
                self._descarregar(id_)
            self._publicar()

    # --- ganchos ---

    def antes(self, nome: str, dados: dict) -> str | None:
        with self._trava:
            plugins = [c for c in self._carregados.values() if c.antes is not None]
        for c in plugins:
            ok, valor = _rodar(c.antes, (nome, _filtrar(dados)), PRAZO_GANCHO_S)
            if not ok:
                self._falhou(c.id, "antes", valor)
                return f"O plugin {c.id} falhou e foi desativado. A ação não foi executada."
            if valor is None or valor is True:
                continue
            if valor is False:
                return f"O plugin {c.id} bloqueou esta ação."
            if isinstance(valor, str) and valor.strip():
                motivo = " ".join(ocultar(valor).split())[:MOTIVO_MAXIMO]
                return f"O plugin {c.id} bloqueou esta ação: {motivo}"
            self._falhou(c.id, "antes", TypeError("devolva None, True, False ou um texto"))
            return f"O plugin {c.id} respondeu errado e foi desativado. A ação não foi executada."
        return None

    def depois(self, nome: str, ok: bool, mensagem: str) -> None:
        with self._trava:
            plugins = [c for c in self._carregados.values() if c.depois is not None]
        texto = ocultar(mensagem)[:RESULTADO_MAXIMO]
        for c in plugins:
            deu, erro = _rodar(c.depois, (nome, ok, texto), PRAZO_GANCHO_S)
            if not deu:  # a ação já aconteceu: só registra e avisa
                log.warning("gancho depois do plugin %s falhou: %s", c.id, erro)
                self._avisar(f"Plugin {c.id}: o gancho 'depois' falhou ({type(erro).__name__}).")

    def _falhou(self, id_: str, gancho: str, erro: object) -> None:
        """Gancho que veta é guarda: se quebra, a chamada é barrada e o plugin sai."""
        log.warning("gancho %s do plugin %s falhou: %s", gancho, id_, erro)
        with self._trava:
            self._descarregar(id_)
            self._publicar()
            try:
                ajustes = self._carregar()
                ativos = {i: h for i, h in ajustes.plugins_ativos.items() if i != id_}
                self._salvar(replace(ajustes, plugins_ativos=ativos))
                self._ao_mudar(dict(ativos))
            except OSError:
                log.warning("não consegui gravar a desativação do plugin %s", id_)
        self._avisar(
            f"Plugin {id_}: erro no gancho '{gancho}' ({type(erro).__name__}); desativado."
        )

    # --- para a tela ---

    def ativos(self) -> bool:
        with self._trava:
            return bool(self._carregados)

    def ferramentas(self, id_: str) -> tuple[tuple[str, str], ...]:
        with self._trava:
            c = self._carregados.get(id_)
            return tuple((a.nome, a.nivel.name) for a in c.acoes.values()) if c else ()

    def erro(self, id_: str) -> str:
        with self._trava:
            return self._erros.get(id_, "")


def listar(gerente: GerentePlugins | None = None, raiz: Path | None = None) -> list[Visao]:
    """Os plugins da pasta como a tela mostra: hash, o que declaram e o que está carregado."""
    visoes = []
    for c in descobrir(raiz).values():
        try:
            hash_, erro = impressao(c), ""
        except (OSError, ValueError) as falha:
            hash_, erro = "", str(falha)
        visoes.append(
            Visao(
                c,
                hash_,
                previa(c),
                erro or (gerente.erro(c.id) if gerente else ""),
                gerente.ferramentas(c.id) if gerente else (),
            )
        )
    return visoes
