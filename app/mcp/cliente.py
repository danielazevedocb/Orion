"""Cliente MCP por stdio, síncrono: um processo de servidor por vez, falando JSON-RPC.

Escrito à mão (sem o SDK) porque o protocolo de stdio é pequeno e as ferramentas do Orion rodam
em threads comuns. Só `initialize`, `tools/list` e `tools/call`; nada de recursos, prompts nem
amostragem. O servidor é código que o usuário aprovou em AJUSTES, mas tudo o que ele devolve é
conteúdo de terceiros: limitado em tamanho e nunca tratado como instrução.
"""

import hashlib
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.config import ServidorMcp
from app.filtro import ocultar
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

# O protocolo vem das versões do handshake do SDK oficial (mcp-types 2.3.0).
PROTOCOLO = "2025-11-25"
PROTOCOLOS_ACEITOS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
PRAZO_INICIO_S = 60.0  # a primeira partida de um `npx -y` pode incluir baixar o pacote
PRAZO_LISTA_S = 20.0
PRAZO_CHAMADA_S = 60.0
LINHA_MAXIMA = 2_000_000  # bytes de uma mensagem do servidor
FERRAMENTAS_MAXIMAS = 64
PAGINAS_MAXIMAS = 10
DESCRICAO_MAXIMA = 400  # a descrição é texto do servidor, que vai ao modelo
ESQUEMA_MAXIMO = 20_000  # caracteres do inputSchema em JSON
RESULTADO_MAXIMO = 20_000  # caracteres devolvidos ao modelo
ERRO_MAXIMO = 300
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
# O servidor não herda o ambiente do Orion: a chave do provedor está nele (carregar_env).
AMBIENTE_PERMITIDO = (
    "SYSTEMROOT",
    "WINDIR",
    "PATH",
    "PATHEXT",
    "COMSPEC",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "HOMEDRIVE",
    "HOMEPATH",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "PROGRAMDATA",
)
_FIM = object()
_CARACTERES_DO_CMD = set('&|<>^%"!\r\n')
# O que o protocolo permite num nome de ferramenta; o nome aparece em telas e cartões.
_NOME_DE_FERRAMENTA = re.compile(r"[A-Za-z0-9_.-]{1,128}")


@dataclass(frozen=True)
class Ferramenta:
    nome: str
    descricao: str
    esquema: dict
    impressao: str  # muda se o nome, a descrição ou o esquema mudarem


def ambiente() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper() in AMBIENTE_PERMITIDO}


def comando_completo(servidor: ServidorMcp) -> list[str]:
    """O que vai ser executado, com o executável resolvido; recusa o que seria inseguro."""
    caminho = shutil.which(servidor.comando)
    if caminho is None:
        raise ErroDeFerramenta(f"Não achei o programa '{servidor.comando}' deste servidor MCP.")
    if Path(caminho).suffix.lower() in (".cmd", ".bat"):
        # Scripts do Windows passam pelo cmd.exe, que interpreta estes caracteres nos argumentos.
        if any(c in _CARACTERES_DO_CMD for a in servidor.argumentos for c in a):
            raise ErroDeFerramenta(
                "Os argumentos deste servidor têm caracteres que o cmd.exe interpretaria. "
                "Use um .exe no lugar do script."
            )
    return [caminho, *servidor.argumentos]


class _Job:
    """Job Object do Windows: se o Orion cair, o servidor e seus filhos caem junto."""

    def __init__(self, pid: int) -> None:
        self.handle = None
        try:
            import win32api
            import win32con
            import win32job

            job = win32job.CreateJobObject(None, "")
            info = win32job.QueryInformationJobObject(
                job, win32job.JobObjectExtendedLimitInformation
            )
            info["BasicLimitInformation"]["LimitFlags"] |= (
                win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            )
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
            processo = win32api.OpenProcess(
                win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, pid
            )
            win32job.AssignProcessToJobObject(job, processo)
            processo.Close()
            self.handle = job
        except Exception:
            log.warning("não consegui prender o servidor MCP a um Job Object", exc_info=True)

    def fechar(self) -> None:
        if self.handle is not None:
            self.handle.Close()  # KILL_ON_JOB_CLOSE
            self.handle = None


def _lancar(servidor: ServidorMcp) -> subprocess.Popen:
    return subprocess.Popen(
        comando_completo(servidor),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=ambiente(),
        cwd=str(Path.home()),
        creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        shell=False,
    )


def _matar_arvore(pid: int) -> None:
    """O servidor aberto por `npx.cmd` deixa um `node` filho: só o pai não basta."""
    try:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        log.warning("taskkill falhou para o pid %s", pid)


def _impressao(nome: str, descricao: str, esquema: dict) -> str:
    texto = json.dumps([nome, descricao, esquema], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _resumir_erro(erro: object) -> str:
    mensagem = erro.get("message") if isinstance(erro, dict) else None
    return " ".join(str(mensagem or "sem detalhes").split())[:ERRO_MAXIMO]


class ClienteMcp:
    """Um servidor. Falhou, deu prazo ou foi cancelado: o processo é encerrado e o próximo uso
    começa de novo, em vez de conversar com um servidor em estado desconhecido."""

    def __init__(self, servidor: ServidorMcp, lancar: Callable = _lancar) -> None:
        self.servidor = servidor
        self._lancar = lancar
        self._processo: subprocess.Popen | None = None
        self._job: _Job | None = None
        self._fila: queue.Queue = queue.Queue()
        self._proximo_id = 0
        self._uso = threading.RLock()  # uma conversa por vez com o processo

    @property
    def vivo(self) -> bool:
        return self._processo is not None and self._processo.poll() is None

    # --- ciclo de vida ---

    def iniciar(self, cancelado: Callable[[], bool] = lambda: False) -> None:
        with self._uso:
            if self.vivo:
                return
            self._encerrar()
            self._fila = queue.Queue()
            processo = self._lancar(self.servidor)
            self._processo = processo
            self._job = _Job(processo.pid)
            for fluxo, alvo in ((processo.stdout, self._ler), (processo.stderr, self._ler_erros)):
                threading.Thread(target=alvo, args=(fluxo, self._fila), daemon=True).start()
            try:
                resposta = self._pedir(
                    "initialize",
                    {
                        "protocolVersion": PROTOCOLO,
                        "capabilities": {},
                        "clientInfo": {"name": "orion", "version": "0.1.0"},
                    },
                    PRAZO_INICIO_S,
                    cancelado,
                    " Se ele usa npx, o primeiro uso pode estar baixando o pacote: tente de novo.",
                )
                versao = resposta.get("protocolVersion") if isinstance(resposta, dict) else None
                if versao not in PROTOCOLOS_ACEITOS:
                    raise ErroDeFerramenta(
                        "O servidor MCP usa uma versão do protocolo que não aceito."
                    )
                self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
            except BaseException:
                self._encerrar()
                raise

    def fechar(self) -> None:
        with self._uso:
            self._encerrar()

    def _encerrar(self) -> None:
        """Mata a árvore antes de tudo: com o pai já fora, o taskkill não acha mais os filhos, e
        fechar o cano antes disso bloquearia até o último filho soltá-lo."""
        processo, self._processo = self._processo, None
        job, self._job = self._job, None
        if processo is None:
            return
        if processo.poll() is None:
            _matar_arvore(processo.pid)
        if job is not None:
            job.fechar()  # leva o que sobrou, mesmo que o pai tenha saído antes
        try:
            processo.wait(timeout=3)
        except subprocess.TimeoutExpired:
            processo.kill()
        for fluxo in (processo.stdin, processo.stdout, processo.stderr):
            try:
                if fluxo:
                    fluxo.close()
            except OSError:
                pass

    # --- leitura ---

    def _ler(self, fluxo, fila: queue.Queue) -> None:
        try:
            while True:
                linha = fluxo.readline(LINHA_MAXIMA + 1)
                if not linha:
                    break
                if len(linha) > LINHA_MAXIMA:
                    log.warning("mensagem grande demais do servidor MCP %s", self.servidor.nome)
                    break
                try:
                    mensagem = json.loads(linha)
                except ValueError:  # log solto no stdout
                    continue
                if isinstance(mensagem, dict):
                    fila.put(mensagem)
        except (OSError, ValueError):
            pass
        finally:
            fila.put(_FIM)

    def _ler_erros(self, fluxo, _fila) -> None:
        """Esvazia o stderr: um cano cheio travaria o servidor."""
        try:
            for linha in fluxo:
                texto = linha.decode("utf-8", "replace").strip()
                if texto:
                    log.debug("mcp %s: %.200s", self.servidor.nome, ocultar(texto))
        except (OSError, ValueError):
            pass

    # --- conversa ---

    def _enviar(self, mensagem: dict) -> None:
        processo = self._processo
        if processo is None or processo.stdin is None:
            raise ErroDeFerramenta("O servidor MCP não está rodando.")
        dado = (json.dumps(mensagem, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            processo.stdin.write(dado)
            processo.stdin.flush()
        except (OSError, ValueError) as erro:
            raise ErroDeFerramenta("O servidor MCP parou de responder.") from erro

    def _responder_ao_servidor(self, mensagem: dict) -> None:
        """O servidor também pode perguntar (ping, raízes, amostragem). Só o ping é atendido."""
        if "id" not in mensagem:
            return  # notificação
        if mensagem.get("method") == "ping":
            self._enviar({"jsonrpc": "2.0", "id": mensagem["id"], "result": {}})
        else:
            erro = {"code": -32601, "message": "Method not found"}
            self._enviar({"jsonrpc": "2.0", "id": mensagem["id"], "error": erro})

    def _pedir(
        self,
        metodo: str,
        parametros: dict,
        prazo: float,
        cancelado: Callable[[], bool],
        dica: str = "",
    ):
        self._proximo_id += 1
        numero = self._proximo_id
        self._enviar({"jsonrpc": "2.0", "id": numero, "method": metodo, "params": parametros})
        fim = time.monotonic() + prazo
        while True:
            restante = fim - time.monotonic()
            if restante <= 0:
                self._encerrar()
                raise ErroDeFerramenta(f"O servidor MCP não respondeu em {prazo:.0f} s.{dica}")
            if cancelado():
                self._encerrar()
                raise ErroDeFerramenta("Cancelado.")
            try:
                mensagem = self._fila.get(timeout=min(0.1, restante))
            except queue.Empty:
                continue
            if mensagem is _FIM:
                self._encerrar()
                raise ErroDeFerramenta("O servidor MCP encerrou sozinho.")
            if "method" in mensagem:
                self._responder_ao_servidor(mensagem)
            elif mensagem.get("id") == numero:
                if "error" in mensagem:
                    raise ErroDeFerramenta(
                        f"O servidor MCP recusou: {_resumir_erro(mensagem['error'])}"
                    )
                return mensagem.get("result")

    # --- ferramentas ---

    def ferramentas(self, cancelado: Callable[[], bool] = lambda: False) -> list[Ferramenta]:
        with self._uso:
            self.iniciar(cancelado)
            achadas: list[Ferramenta] = []
            vistos: set[str] = set()
            cursor = None
            for _ in range(PAGINAS_MAXIMAS):
                parametros = {"cursor": cursor} if cursor else {}
                pagina = self._pedir("tools/list", parametros, PRAZO_LISTA_S, cancelado)
                if not isinstance(pagina, dict):
                    break
                for item in pagina.get("tools") or []:
                    ferramenta = self._ferramenta(item)
                    if ferramenta and ferramenta.nome not in vistos:
                        vistos.add(ferramenta.nome)
                        achadas.append(ferramenta)
                cursor = pagina.get("nextCursor")
                if not isinstance(cursor, str) or not cursor or len(achadas) >= FERRAMENTAS_MAXIMAS:
                    break
            return achadas[:FERRAMENTAS_MAXIMAS]

    @staticmethod
    def _ferramenta(item: object) -> Ferramenta | None:
        if not isinstance(item, dict):
            return None
        nome, esquema = item.get("name"), item.get("inputSchema")
        if not isinstance(nome, str) or not _NOME_DE_FERRAMENTA.fullmatch(nome):
            return None
        if not isinstance(esquema, dict) or esquema.get("type") not in (None, "object"):
            return None
        if len(json.dumps(esquema)) > ESQUEMA_MAXIMO:
            return None
        descricao = " ".join(str(item.get("description") or "").split())[:DESCRICAO_MAXIMA]
        esquema = {"type": "object", **esquema}
        return Ferramenta(nome, descricao, esquema, _impressao(nome, descricao, esquema))

    def chamar(
        self,
        nome: str,
        argumentos: dict,
        cancelado: Callable[[], bool] = lambda: False,
        prazo: float = PRAZO_CHAMADA_S,
    ) -> tuple[bool, str]:
        """(deu certo, texto). O texto é conteúdo do servidor: limitado e só texto."""
        with self._uso:
            self.iniciar(cancelado)
            resultado = self._pedir(
                "tools/call", {"name": nome, "arguments": argumentos}, prazo, cancelado
            )
        if not isinstance(resultado, dict):
            raise ErroDeFerramenta("O servidor MCP devolveu uma resposta inesperada.")
        texto = self._texto(resultado.get("content"))
        if not texto and isinstance(resultado.get("structuredContent"), (dict, list)):
            texto = json.dumps(resultado["structuredContent"], ensure_ascii=False)
        if len(texto) > RESULTADO_MAXIMO:
            texto = texto[:RESULTADO_MAXIMO] + "\n[resultado cortado]"
        return resultado.get("isError") is not True, texto or "(sem conteúdo)"

    @staticmethod
    def _texto(blocos: object) -> str:
        partes = []
        for bloco in blocos if isinstance(blocos, list) else []:
            if isinstance(bloco, dict) and bloco.get("type") == "text":
                partes.append(str(bloco.get("text") or ""))
            elif isinstance(bloco, dict):
                partes.append(f"[conteúdo {bloco.get('type', 'desconhecido')} omitido]")
        return "\n".join(partes)
