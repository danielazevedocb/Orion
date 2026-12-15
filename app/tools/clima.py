"""Ferramenta clima: busca de cidade e tempo agora, pela Open-Meteo (sem chave).

Só duas URLs fixas; o que sai do computador é o nome digitado e, depois, as coordenadas da cidade
escolhida em AJUSTES. Nunca um endereço vindo do modelo.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

URL_BUSCA = "https://geocoding-api.open-meteo.com/v1/search"
URL_TEMPO = "https://api.open-meteo.com/v1/forecast"
PRAZO_S = 10
TAMANHO_MAXIMO = 200_000  # bytes; as respostas reais têm poucos KB
NOME_MAXIMO = 80
RESULTADOS = 5
_SEM_REDE = "Não consegui falar com o serviço de clima. Confira a conexão."

# Códigos WMO da Open-Meteo, em português.
CONDICOES = {
    0: "Céu limpo",
    1: "Quase limpo",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Neblina",
    48: "Neblina com geada",
    51: "Garoa fraca",
    53: "Garoa",
    55: "Garoa forte",
    56: "Garoa congelante fraca",
    57: "Garoa congelante forte",
    61: "Chuva fraca",
    63: "Chuva",
    65: "Chuva forte",
    66: "Chuva congelante fraca",
    67: "Chuva congelante forte",
    71: "Neve fraca",
    73: "Neve",
    75: "Neve forte",
    77: "Grãos de neve",
    80: "Pancadas de chuva fracas",
    81: "Pancadas de chuva",
    82: "Pancadas de chuva fortes",
    85: "Pancadas de neve fracas",
    86: "Pancadas de neve fortes",
    95: "Tempestade",
    96: "Tempestade com granizo fraco",
    97: "Tempestade forte",
    99: "Tempestade com granizo forte",
}


@dataclass(frozen=True)
class Cidade:
    nome: str  # "Curitiba, Paraná, Brasil"
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Clima:
    temperatura: float
    condicao: str
    minima: float
    maxima: float


def coordenadas_validas(latitude: object, longitude: object) -> bool:
    return (
        all(type(v) in (int, float) for v in (latitude, longitude))
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    )


def _obter(url: str, parametros: dict) -> dict:
    """GET em HTTPS, com prazo e tamanho limitados; devolve o JSON ou ErroDeFerramenta."""
    endereco = f"{url}?{urllib.parse.urlencode(parametros)}"
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "Orion"})
    try:
        with urllib.request.urlopen(pedido, timeout=PRAZO_S) as resposta:  # noqa: S310 (URL fixa)
            bruto = resposta.read(TAMANHO_MAXIMO + 1)
        if len(bruto) > TAMANHO_MAXIMO:
            raise ErroDeFerramenta("O serviço de clima respondeu demais. Tente de novo.")
        dados = json.loads(bruto)
    except ErroDeFerramenta:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        log.warning("falha ao consultar o clima: %s", type(erro).__name__)
        raise ErroDeFerramenta(_SEM_REDE) from erro
    except ValueError as erro:  # JSON inválido
        raise ErroDeFerramenta("O serviço de clima respondeu algo ilegível.") from erro
    if not isinstance(dados, dict) or dados.get("error"):
        raise ErroDeFerramenta("O serviço de clima recusou o pedido.")
    return dados


def _nome(item: dict) -> str:
    partes = [item.get("name"), item.get("admin1"), item.get("country")]
    texto = ", ".join(p for p in partes if isinstance(p, str) and p.strip())
    return " ".join(texto.split())[:NOME_MAXIMO]


def buscar_cidades(nome: str) -> list[Cidade]:
    nome = " ".join(nome.split())
    if len(nome) < 2:
        raise ErroDeFerramenta("Digite pelo menos 2 letras da cidade.")
    if len(nome) > NOME_MAXIMO:
        raise ErroDeFerramenta("O nome da cidade está longo demais.")
    dados = _obter(
        URL_BUSCA, {"name": nome, "count": RESULTADOS, "language": "pt", "format": "json"}
    )
    cidades = []
    for item in dados.get("results") or []:  # sem resultado, a chave nem vem
        if isinstance(item, dict) and coordenadas_validas(
            item.get("latitude"), item.get("longitude")
        ):
            if rotulo := _nome(item):
                cidades.append(Cidade(rotulo, float(item["latitude"]), float(item["longitude"])))
    return cidades


def agora(latitude: float, longitude: float) -> Clima:
    if not coordenadas_validas(latitude, longitude):
        raise ErroDeFerramenta(
            "As coordenadas da cidade são inválidas. Escolha de novo em AJUSTES."
        )
    dados = _obter(
        URL_TEMPO,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min",
            "timezone": "auto",
            "forecast_days": 1,
        },
    )
    try:
        atual, dia = dados["current"], dados["daily"]
        return Clima(
            temperatura=float(atual["temperature_2m"]),
            condicao=CONDICOES.get(int(atual["weather_code"]), "Condição desconhecida"),
            minima=float(dia["temperature_2m_min"][0]),
            maxima=float(dia["temperature_2m_max"][0]),
        )
    except (KeyError, IndexError, TypeError, ValueError) as erro:
        raise ErroDeFerramenta("O serviço de clima respondeu algo inesperado.") from erro


def resumo(clima: Clima) -> str:
    return (
        f"{clima.temperatura:.0f} °C · {clima.condicao}\n"
        f"Mín {clima.minima:.0f} °C · Máx {clima.maxima:.0f} °C"
    )
