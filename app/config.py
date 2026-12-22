"""Perfis do LLM em %APPDATA%\\Orion\\config.json. As chaves nunca ficam neste arquivo."""

import json
import logging
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field, fields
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


# Servidores MCP (RF-16): código que roda neste computador, só o usuário cadastra em AJUSTES.
PLUGINS_MAXIMOS = 20
SERVIDORES_MCP_MAXIMOS = 10
ARGUMENTOS_MCP_MAXIMOS = 32
TEXTO_MCP_MAXIMO = 500
NOME_MCP = re.compile(r"[a-z][a-z0-9_]{0,23}")
_IMPRESSAO = re.compile(r"[0-9a-f]{64}")
NIVEIS_MCP = ("LEITURA", "ALTERA", "IRREVERSIVEL")


@dataclass(frozen=True)
class ServidorMcp:
    nome: str  # curto, vira parte do nome da ferramenta
    comando: str
    argumentos: tuple[str, ...] = ()
    ativo: bool = True


@dataclass(frozen=True)
class RegraMcp:
    """O que o usuário decidiu sobre uma ferramenta, valendo só para esta definição dela."""

    nivel: str = "ALTERA"
    ativa: bool = True
    impressao: str = ""


def _texto_mcp(valor: object, minimo: int = 0) -> bool:
    return (
        isinstance(valor, str) and minimo <= len(valor) <= TEXTO_MCP_MAXIMO and valor.isprintable()
    )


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
    sugerir_pesado: bool = True  # perguntar se repete com o Pesado; nunca troca sozinho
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
    mcp_servidores: tuple[ServidorMcp, ...] = ()
    mcp_regras: dict[str, RegraMcp] = field(default_factory=dict)  # "servidor/ferramenta"
    # Plugins ativos (RF-15): id → hash dos arquivos no momento em que o usuário ativou.
    plugins_ativos: dict[str, str] = field(default_factory=dict)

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
    if type(dados.get("sugerir_pesado")) is bool:
        config.sugerir_pesado = dados["sugerir_pesado"]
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
    config.mcp_servidores = _servidores_mcp(dados.get("mcp_servidores"))
    config.mcp_regras = _regras_mcp(dados.get("mcp_regras"), config.mcp_servidores)
    config.plugins_ativos = _plugins_ativos(dados.get("plugins_ativos"))
    if isinstance(dados.get("contas_liberadas"), list):
        config.contas_liberadas = tuple(
            c.lower() for c in dados["contas_liberadas"] if isinstance(c, str) and "@" in c
        )[:CONTAS_MAXIMAS]
    return config


def _servidores_mcp(bruto: object) -> tuple[ServidorMcp, ...]:
    servidores: list[ServidorMcp] = []
    for item in bruto if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        nome, comando, argumentos = item.get("nome"), item.get("comando"), item.get("argumentos")
        if (
            isinstance(nome, str)
            and NOME_MCP.fullmatch(nome)
            and all(s.nome != nome for s in servidores)
            and _texto_mcp(comando, 1)
            and isinstance(argumentos, list)
            and len(argumentos) <= ARGUMENTOS_MCP_MAXIMOS
            and all(_texto_mcp(a) for a in argumentos)
            and type(item.get("ativo")) is bool
        ):
            servidores.append(ServidorMcp(nome, comando, tuple(argumentos), item["ativo"]))
    return tuple(servidores[:SERVIDORES_MCP_MAXIMOS])


def _plugins_ativos(bruto: object) -> dict[str, str]:
    ativos = {
        i: h
        for i, h in (bruto if isinstance(bruto, dict) else {}).items()
        if isinstance(i, str)
        and NOME_MCP.fullmatch(i)
        and isinstance(h, str)
        and _IMPRESSAO.fullmatch(h)
    }
    return dict(list(ativos.items())[:PLUGINS_MAXIMOS])


def _regras_mcp(bruto: object, servidores: tuple[ServidorMcp, ...]) -> dict[str, RegraMcp]:
    nomes = {s.nome for s in servidores}
    regras: dict[str, RegraMcp] = {}
    for chave, item in (bruto if isinstance(bruto, dict) else {}).items():
        servidor, _, _ferramenta = str(chave).partition("/")
        if (
            servidor in nomes
            and _ferramenta
            and len(chave) <= 200
            and isinstance(item, dict)
            and item.get("nivel") in NIVEIS_MCP
            and type(item.get("ativa")) is bool
            and isinstance(item.get("impressao"), str)
            and _IMPRESSAO.fullmatch(item["impressao"])
        ):
            regras[chave] = RegraMcp(item["nivel"], item["ativa"], item["impressao"])
    return regras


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
        "mcp_servidores": [asdict(s) for s in config.mcp_servidores],
        "mcp_regras": {chave: asdict(r) for chave, r in config.mcp_regras.items()},
        "plugins_ativos": dict(config.plugins_ativos),
        "troca_automatica": config.troca_automatica,
        "sugerir_pesado": config.sugerir_pesado,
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
