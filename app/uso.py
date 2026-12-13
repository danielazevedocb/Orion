"""Contagem de pedidos e tokens por perfil (RF-12) em %LOCALAPPDATA%\\Orion\\uso.json.

Guarda só números. A gravação é feita pela thread da janela.
"""

import json
import logging
from dataclasses import asdict, dataclass, fields
from datetime import date, timedelta
from pathlib import Path

from app import registros
from app.config import gravar_json

log = logging.getLogger(__name__)

ARQUIVO = "uso.json"
DIAS_GUARDADOS = 62
MESES_GUARDADOS = 24
FRACAO_DE_AVISO = 0.8


def estimar_tokens(texto: str) -> int:
    """Aproximação por excesso: cada modelo conta de um jeito, e o português rende menos."""
    return len(texto) // 3 + 4  # 4 pela moldura da mensagem


@dataclass
class Contagem:
    pedidos: int = 0
    entrada: int = 0  # tokens enviados
    saida: int = 0  # tokens recebidos
    estimados: int = 0  # pedidos em que o provedor não informou os tokens
    cobraveis: int = 0  # tokens que contam no orçamento: os de provedor fora deste computador

    @property
    def tokens(self) -> int:
        return self.entrada + self.saida


def caminho() -> Path:
    return registros.pasta().parent / ARQUIVO


def _ler() -> dict:
    try:
        dados = json.loads(caminho().read_text(encoding="utf-8"))
    except FileNotFoundError:
        dados = {}
    except (OSError, ValueError, RecursionError):
        log.warning("uso.json ilegível; a contagem recomeça", exc_info=True)
        dados = {}
    if not isinstance(dados, dict):
        dados = {}
    for chave in ("dias", "meses", "avisado"):
        if not isinstance(dados.get(chave), dict):
            dados[chave] = {}
    return dados


def _contagem(periodo: object, perfil: str) -> Contagem:
    salvo = periodo.get(perfil) if isinstance(periodo, dict) else None
    if not isinstance(salvo, dict):
        return Contagem()
    return Contagem(
        **{
            f.name: salvo[f.name]
            for f in fields(Contagem)
            if type(salvo.get(f.name)) is int and salvo[f.name] >= 0
        }
    )


def _gravar(dados: dict) -> None:
    destino = caminho()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(destino, dados)
    except OSError:
        log.warning("não foi possível gravar o uso", exc_info=True)


def registrar(
    perfil: str, entrada: int, saida: int, estimado: bool, local: bool, hoje: date | None = None
) -> None:
    """Soma um pedido ao dia e ao mês, e descarta os períodos antigos."""
    hoje = hoje or date.today()
    dados = _ler()
    for grupo, periodo in (("dias", hoje.isoformat()), ("meses", hoje.isoformat()[:7])):
        perfis = dados[grupo].get(periodo)
        perfis = perfis if isinstance(perfis, dict) else {}
        atual = _contagem(perfis, perfil)
        atual.pedidos += 1
        atual.entrada += entrada
        atual.saida += saida
        atual.estimados += estimado
        atual.cobraveis += 0 if local else entrada + saida
        perfis[perfil] = asdict(atual)
        dados[grupo][periodo] = perfis
    limite = (hoje - timedelta(days=DIAS_GUARDADOS)).isoformat()
    dados["dias"] = {d: v for d, v in dados["dias"].items() if d >= limite}
    recentes = sorted(dados["meses"])[-MESES_GUARDADOS:]
    dados["meses"] = {m: dados["meses"][m] for m in recentes}
    _gravar(dados)


def do_dia(perfil: str, hoje: date | None = None) -> Contagem:
    return _contagem(_ler()["dias"].get((hoje or date.today()).isoformat()), perfil)


def do_mes(perfil: str, hoje: date | None = None) -> Contagem:
    return _contagem(_ler()["meses"].get((hoje or date.today()).isoformat()[:7]), perfil)


def gasto_do_mes(hoje: date | None = None) -> int:
    """Tokens do mês que contam no orçamento, somando os perfis."""
    periodo = _ler()["meses"].get((hoje or date.today()).isoformat()[:7])
    if not isinstance(periodo, dict):
        return 0
    return sum(_contagem(periodo, perfil).cobraveis for perfil in periodo)


def nivel(gasto: int, orcamento: int) -> int:
    """0 abaixo de 80% (ou sem orçamento), 1 a partir de 80% e 2 a partir de 100%."""
    if not orcamento or gasto < orcamento * FRACAO_DE_AVISO:
        return 0
    return 2 if gasto >= orcamento else 1


def novo_aviso(orcamento: int, hoje: date | None = None) -> int:
    """Nível atingido agora e ainda não avisado neste mês com este orçamento; senão, 0."""
    hoje = hoje or date.today()
    atual = nivel(gasto_do_mes(hoje), orcamento)
    if not atual:
        return 0
    dados = _ler()
    avisado = dados["avisado"]
    chave = {"mes": hoje.isoformat()[:7], "orcamento": orcamento}
    anterior = avisado.get("nivel")
    mesmo = all(avisado.get(k) == v for k, v in chave.items())
    if mesmo and type(anterior) is int and anterior >= atual:
        return 0
    dados["avisado"] = {**chave, "nivel": atual}
    _gravar(dados)
    return atual
