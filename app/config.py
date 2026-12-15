"""Perfis do LLM em %APPDATA%\\Orion\\config.json. As chaves nunca ficam neste arquivo."""

import json
import logging
import os
import re
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit

from app.permissoes import Modo

log = logging.getLogger(__name__)

URL_NVIDIA = "https://integrate.api.nvidia.com/v1"
MODELO_RAPIDO = "nvidia/nemotron-3.5-lightning-30b-a3b"
SUGESTOES_DE_MODELO = (
    MODELO_RAPIDO,
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3-ultra-550b-a55b",
)
NOMES_DE_PERFIL = {"rapido": "Rápido", "pesado": "Pesado"}
_HOSTS_LOCAIS = {"localhost", "127.0.0.1", "::1"}
RETENCAO_PADRAO = 30  # dias de log
RETENCAO_MAXIMA = 365
ESCALAS = (90, 100, 110, 125)  # % do tamanho da interface
QUADROS = (60, 30)  # por segundo, com a janela em primeiro plano
ORCAMENTO_MAXIMO = 2_000_000_000  # tokens por mês; cabe no campo numérico da tela
CONTAS_MAXIMAS = 20  # de e-mail
CIDADE_MAXIMA = 80  # caracteres do nome
REUNIAO_MINUTOS = (10, 480)  # limite de duração de uma gravação
REUNIAO_PADRAO_MIN = 180
IDIOMAS_DA_REUNIAO = ("pt", "en", "es", "auto")


@dataclass(frozen=True)
class Perfil:
    nome: str
    url: str = URL_NVIDIA
    modelo: str = MODELO_RAPIDO
    suporta_ferramentas: bool = True


@dataclass
class Config:
    perfis: dict[str, Perfil]
    ativo: str = "rapido"
    modo_confirmacao: Modo = Modo.EQUILIBRADO
    retencao_dias: int = RETENCAO_PADRAO
    reduzir_animacoes: bool = False
    fps: int = 60
    escala: int = 100
    ocultar_gpu: bool = False
    pastas_extras: tuple[str, ...] = ()  # liberadas além de Documentos\Orion
    programas_extras: tuple[tuple[str, str], ...] = ()  # (nome, caminho do .exe)
    troca_automatica: bool = False  # provedor fora do ar: o outro perfil responde o pedido
    orcamento_mensal: int = 0  # tokens por mês; 0 = sem orçamento
    bloquear_no_orcamento: bool = False
    contas_liberadas: tuple[str, ...] = ()  # e-mail; nenhuma até o usuário marcar
    reuniao_duracao_maxima_min: int = REUNIAO_PADRAO_MIN  # a gravação para sozinha ao chegar
    reuniao_idioma: str = "pt"
    reuniao_manter_audio: bool = False  # o áudio bruto some depois de transcrito
    # Microfone aberto, com a voz ligada, até ouvir "Orion". Nunca vem de um arquivo importado.
    voz_palavra_de_ativacao: bool = False
    desk_ultimo_dia: str = ""  # AAAA-MM-DD do último Desk aberto sozinho
    # Cidade do clima, escolhida em AJUSTES; as coordenadas vêm da busca, nunca do modelo.
    cidade: str = ""
    cidade_latitude: float | None = None
    cidade_longitude: float | None = None

    @property
    def perfil_ativo(self) -> Perfil:
        return self.perfis[self.ativo]


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def eh_local(url: str) -> bool:
    return host(url) in _HOSTS_LOCAIS


def eh_nvidia(url: str) -> bool:
    return host(url) == host(URL_NVIDIA)


def erro_na_url(url: str) -> str | None:
    """A chave só pode viajar por HTTPS; HTTP fica restrito a este computador."""
    try:
        partes = urlsplit(url)
        partes.port  # noqa: B018 (porta inválida lança ValueError)
    except ValueError:
        return "A URL não é válida."
    if not partes.hostname or partes.scheme not in ("http", "https"):
        return "Informe uma URL completa, começando com https://."
    if partes.username or partes.password:
        return "Não coloque usuário nem senha na URL; a chave tem campo próprio."
    if partes.scheme == "http" and not eh_local(url):
        return "Use https://. HTTP só é aceito para um provedor neste computador."
    return None


def padrao() -> Config:
    return Config({nome: Perfil(nome) for nome in NOMES_DE_PERFIL})


def caminho() -> Path:
    base = os.environ.get("APPDATA") or Path.home()
    return Path(base) / "Orion" / "config.json"


def _pasta_local(valor: object) -> bool:
    """Caminho completo num disco local; rede (UNC) e dispositivos ficam de fora."""
    if not isinstance(valor, str):
        return False
    pasta = PureWindowsPath(valor)
    return pasta.is_absolute() and len(pasta.drive) == 2 and pasta.drive.endswith(":")


def de_dados(dados: dict) -> Config:
    """Valida o conteúdo de um arquivo; lança KeyError, TypeError ou ValueError."""
    config = padrao()
    for nome in NOMES_DE_PERFIL:
        salvo = dados["perfis"][nome]
        url, modelo = salvo["url"], salvo["modelo"]
        ferramentas = salvo["suporta_ferramentas"]
        if not (isinstance(url, str) and isinstance(modelo, str) and isinstance(ferramentas, bool)):
            raise TypeError(f"perfil {nome} com tipo inválido")
        config.perfis[nome] = Perfil(nome, url, modelo, ferramentas)
    if dados["ativo"] in NOMES_DE_PERFIL:
        config.ativo = dados["ativo"]
    # Campos novos são opcionais: um arquivo antigo não pode perder os perfis.
    if dados.get("modo_confirmacao") in list(Modo):
        config.modo_confirmacao = Modo(dados["modo_confirmacao"])
    dias = dados.get("retencao_dias")
    if type(dias) is int and 1 <= dias <= RETENCAO_MAXIMA:
        config.retencao_dias = dias
    if type(dados.get("reduzir_animacoes")) is bool:
        config.reduzir_animacoes = dados["reduzir_animacoes"]
    if type(dados.get("escala")) is int and dados["escala"] in ESCALAS:
        config.escala = dados["escala"]
    if type(dados.get("fps")) is int and dados["fps"] in QUADROS:
        config.fps = dados["fps"]
    if type(dados.get("ocultar_gpu")) is bool:
        config.ocultar_gpu = dados["ocultar_gpu"]
    if type(dados.get("troca_automatica")) is bool:
        config.troca_automatica = dados["troca_automatica"]
    orcamento = dados.get("orcamento_mensal")
    if type(orcamento) is int and 0 <= orcamento <= ORCAMENTO_MAXIMO:
        config.orcamento_mensal = orcamento
    if type(dados.get("bloquear_no_orcamento")) is bool:
        config.bloquear_no_orcamento = dados["bloquear_no_orcamento"]
    if isinstance(dados.get("pastas_extras"), list):
        config.pastas_extras = tuple(p for p in dados["pastas_extras"] if _pasta_local(p))
    if isinstance(dados.get("programas_extras"), dict):
        config.programas_extras = tuple(
            (nome, caminho)
            for nome, caminho in dados["programas_extras"].items()
            if isinstance(caminho, str) and _pasta_local(caminho)
        )
    minutos = dados.get("reuniao_duracao_maxima_min")
    if type(minutos) is int and REUNIAO_MINUTOS[0] <= minutos <= REUNIAO_MINUTOS[1]:
        config.reuniao_duracao_maxima_min = minutos
    if dados.get("reuniao_idioma") in IDIOMAS_DA_REUNIAO:
        config.reuniao_idioma = dados["reuniao_idioma"]
    if type(dados.get("reuniao_manter_audio")) is bool:
        config.reuniao_manter_audio = dados["reuniao_manter_audio"]
    if type(dados.get("voz_palavra_de_ativacao")) is bool:
        config.voz_palavra_de_ativacao = dados["voz_palavra_de_ativacao"]
    ultimo = dados.get("desk_ultimo_dia")
    if isinstance(ultimo, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", ultimo):
        config.desk_ultimo_dia = ultimo
    nome = dados.get("cidade")
    lat, lon = dados.get("cidade_latitude"), dados.get("cidade_longitude")
    if (
        isinstance(nome, str)
        and nome.strip()
        and len(nome) <= CIDADE_MAXIMA
        and type(lat) in (int, float)
        and type(lon) in (int, float)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    ):
        config.cidade, config.cidade_latitude, config.cidade_longitude = (
            nome,
            float(lat),
            float(lon),
        )
    if isinstance(dados.get("contas_liberadas"), list):
        config.contas_liberadas = tuple(
            c.lower() for c in dados["contas_liberadas"] if isinstance(c, str) and "@" in c
        )[:CONTAS_MAXIMAS]
    return config


def para_dados(config: Config) -> dict:
    return {
        "ativo": config.ativo,
        "modo_confirmacao": config.modo_confirmacao.value,
        "retencao_dias": config.retencao_dias,
        "reduzir_animacoes": config.reduzir_animacoes,
        "escala": config.escala,
        "fps": config.fps,
        "ocultar_gpu": config.ocultar_gpu,
        "pastas_extras": list(config.pastas_extras),
        "programas_extras": dict(config.programas_extras),
        "contas_liberadas": list(config.contas_liberadas),
        "reuniao_duracao_maxima_min": config.reuniao_duracao_maxima_min,
        "reuniao_idioma": config.reuniao_idioma,
        "reuniao_manter_audio": config.reuniao_manter_audio,
        "voz_palavra_de_ativacao": config.voz_palavra_de_ativacao,
        "desk_ultimo_dia": config.desk_ultimo_dia,
        "cidade": config.cidade,
        "cidade_latitude": config.cidade_latitude,
        "cidade_longitude": config.cidade_longitude,
        "troca_automatica": config.troca_automatica,
        "orcamento_mensal": config.orcamento_mensal,
        "bloquear_no_orcamento": config.bloquear_no_orcamento,
        "perfis": {nome: asdict(perfil) for nome, perfil in config.perfis.items()},
    }


def aplicar(destino: Config, origem: Config) -> None:
    """Copia tudo para o objeto que a janela já está usando."""
    for campo in fields(Config):
        setattr(destino, campo.name, getattr(origem, campo.name))


def gravar_json(destino: Path, dados: dict) -> None:
    """Escrita atômica: o arquivo antigo só é trocado quando o novo está completo."""
    descritor, temporario = tempfile.mkstemp(dir=destino.parent, suffix=".tmp")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, destino)
    finally:
        Path(temporario).unlink(missing_ok=True)


def carregar() -> Config:
    try:
        return de_dados(json.loads(caminho().read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError):
        log.warning("config.json ilegível; usando os valores padrão", exc_info=True)
    return padrao()


def salvar(config: Config) -> None:
    destino = caminho()
    destino.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(destino, para_dados(config))
