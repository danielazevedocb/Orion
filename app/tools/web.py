"""Busca na web e leitura de páginas. Tudo o que vem daqui é conteúdo de terceiros."""

import http.client
import ipaddress
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from app.tools import ErroDeFerramenta

LIMITE_DE_RESULTADOS = 5
LIMITE_DE_BYTES = 1_000_000
LIMITE_DE_TEXTO = 8_000
LIMITE_DE_REDIRECIONAMENTOS = 3
PRAZO = 15.0


def buscar(consulta: str) -> list[dict[str, str]]:
    if not consulta.strip():
        raise ErroDeFerramenta("Informe o que pesquisar.")
    try:
        achados = DDGS(timeout=10).text(
            consulta.strip()[:300], region="br-pt", max_results=LIMITE_DE_RESULTADOS
        )
    except DDGSException as erro:  # inclui limite de pedidos e tempo esgotado
        raise ErroDeFerramenta("A busca falhou. Tente de novo em instantes.") from erro
    return [
        {"titulo": a.get("title", ""), "url": a.get("href", ""), "resumo": a.get("body", "")}
        for a in achados
        if _resultado_util(a.get("href", ""))
    ]


def _resultado_util(url: str) -> bool:
    """Alguns buscadores devolvem anúncios e caminhos relativos no lugar de páginas."""
    partes = urlsplit(url)
    anuncio = partes.path.startswith("/aclick")
    return partes.scheme in ("http", "https") and bool(partes.hostname) and not anuncio


def _conectar(host: str, porta: int, prazo: float) -> socket.socket:
    """Só conecta a endereços públicos, e exatamente ao endereço que foi conferido."""
    try:
        enderecos = [i[4][0] for i in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError) as erro:
        raise ErroDeFerramenta("Não encontrei o site.") from erro
    for endereco in enderecos:
        ip = ipaddress.ip_address(endereco.split("%")[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global:
            raise ErroDeFerramenta("Não acesso endereços deste computador nem da rede local.")
    falha = None
    for endereco in enderecos:
        try:
            return socket.create_connection((endereco, porta), prazo)
        except OSError as erro:
            falha = erro
    raise ErroDeFerramenta("Não consegui conectar ao site.") from falha


class _Http(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _conectar(self.host, self.port, self.timeout)


class _Https(http.client.HTTPConnection):
    default_port = 443

    def connect(self) -> None:
        soquete = _conectar(self.host, self.port, self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(soquete, server_hostname=self.host)


def _baixar(url: str) -> tuple[str, str]:
    """Devolve (tipo de conteúdo, texto). Cada redirecionamento é conferido de novo."""
    fim = time.monotonic() + PRAZO
    for _ in range(LIMITE_DE_REDIRECIONAMENTOS + 1):
        partes = urlsplit(url)
        classe = {"http": _Http, "https": _Https}.get(partes.scheme)
        if classe is None or not partes.hostname or partes.username or partes.password:
            raise ErroDeFerramenta("Só abro endereços http ou https simples.")
        if partes.port not in (None, classe.default_port):
            raise ErroDeFerramenta("Porta não permitida.")
        conexao = classe(partes.hostname, classe.default_port, timeout=10)
        caminho = quote(partes.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if partes.query:
            caminho += "?" + quote(partes.query, safe="/%:@!$&'()*+,;=-._~?")
        try:
            conexao.request(
                "GET", caminho, headers={"User-Agent": "Orion/1.0", "Accept-Encoding": "identity"}
            )
            resposta = conexao.getresponse()
            if resposta.status in (301, 302, 303, 307, 308):
                url = urljoin(url, resposta.getheader("Location", ""))
                continue
            if resposta.status != 200:
                raise ErroDeFerramenta(f"O site respondeu com erro {resposta.status}.")
            tipo = resposta.headers.get_content_type()
            if tipo not in ("text/html", "text/plain", "application/xhtml+xml"):
                raise ErroDeFerramenta("A página não é de texto.")
            dados = bytearray()
            while len(dados) < LIMITE_DE_BYTES and time.monotonic() < fim:
                pedaco = resposta.read1(65_536)
                if not pedaco:
                    break
                dados += pedaco
            codificacao = resposta.headers.get_content_charset() or "utf-8"
            try:
                return tipo, dados.decode(codificacao, errors="replace")
            except LookupError:
                return tipo, dados.decode("utf-8", errors="replace")
        except (OSError, http.client.HTTPException, ValueError) as erro:
            raise ErroDeFerramenta("Não consegui ler a página.") from erro
        finally:
            conexao.close()
    raise ErroDeFerramenta("A página redireciona vezes demais.")


class _Texto(HTMLParser):
    _IGNORAR = {"script", "style", "noscript", "template", "svg", "nav", "footer"}

    def __init__(self) -> None:
        super().__init__()
        self.pedacos: list[str] = []
        self._ignorando = 0

    def handle_starttag(self, tag, _):
        self._ignorando += tag in self._IGNORAR

    def handle_endtag(self, tag):
        if tag in self._IGNORAR and self._ignorando:
            self._ignorando -= 1

    def handle_data(self, dados):
        if not self._ignorando and dados.strip():
            self.pedacos.append(" ".join(dados.split()))


def ler_pagina(url: str) -> str:
    tipo, texto = _baixar(url.strip())
    if tipo != "text/plain":
        leitor = _Texto()
        leitor.feed(texto)
        texto = "\n".join(leitor.pedacos)
    if len(texto) > LIMITE_DE_TEXTO:
        texto = texto[:LIMITE_DE_TEXTO] + "\n(página cortada)"
    return texto or "(página sem texto)"
