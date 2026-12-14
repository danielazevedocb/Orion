"""Ferramenta e-mails: lê o Outlook clássico por COM. Nada é enviado, movido ou apagado.

Só as contas liberadas em AJUSTES aparecem. Os objetos COM vivem dentro de uma única chamada:
cada pedido roda numa thread nova.
"""

import gc
import logging
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from app import config as configuracao
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

CAIXA_DE_ENTRADA = 6  # olFolderInbox
ITEM_DE_EMAIL = 43  # olMail; convites e recibos têm outra classe
PERIODOS = ("hoje", "semana", "recentes")
MAXIMO_POR_CONTA = 25
TRECHO = 200  # caracteres do começo do corpo mostrados na lista
CORPO_MAXIMO = 8_000
LINHA_MAXIMA = 200  # assunto, remetente e nome de anexo
_SEM_OUTLOOK = "Não consegui falar com o Outlook. Abra o Outlook clássico e tente de novo."
_SEM_CONTA = "Nenhuma conta de e-mail liberada. Libere em AJUSTES, aba Segurança."


@dataclass(frozen=True)
class Email:
    conta: str
    id: str  # EntryID do Outlook; não vai ao modelo
    quando: datetime
    remetente: str
    assunto: str
    nao_lido: bool
    anexos: tuple[str, ...]
    corpo: str
    para: str = ""


@contextmanager
def _sessao():
    """Namespace MAPI do Outlook. Os testes trocam esta função por um Outlook falso."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        yield win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    finally:
        gc.collect()  # solta os objetos COM antes de encerrar o COM desta thread
        pythoncom.CoUninitialize()


def _no_outlook(tarefa: Callable):
    try:
        with _sessao() as outlook:
            return tarefa(outlook)
    except ErroDeFerramenta:
        raise
    except Exception as erro:  # o COM lança com_error e o que mais o Outlook quiser
        log.warning("falha no Outlook", exc_info=True)
        raise ErroDeFerramenta(_SEM_OUTLOOK) from erro


def _contas_do_outlook(outlook) -> dict:
    return {str(c.SmtpAddress).lower(): c for c in outlook.Accounts if c.SmtpAddress}


def _liberadas(outlook) -> dict:
    """Conta liberada → a conta no Outlook. A lista é relida: AJUSTES pode ter mudado."""
    permitidas = configuracao.carregar().contas_liberadas
    if not permitidas:
        raise ErroDeFerramenta(_SEM_CONTA)
    existentes = _contas_do_outlook(outlook)
    achadas = {nome: existentes[nome] for nome in permitidas if nome in existentes}
    if not achadas:
        raise ErroDeFerramenta("As contas liberadas não estão neste Outlook. Confira em AJUSTES.")
    return achadas


def contas() -> tuple[str, ...]:
    """Endereços de todas as contas, para o usuário escolher em AJUSTES; nunca vai ao modelo."""
    return _no_outlook(lambda outlook: tuple(_contas_do_outlook(outlook)))


def _linha(texto: object) -> str:
    return " ".join(str(texto or "").split())[:LINHA_MAXIMA]


def _remetente(item) -> str:
    endereco = item.SenderEmailAddress or ""
    if item.SenderEmailType == "EX":  # Exchange devolve um caminho X.500 no lugar do endereço
        try:
            endereco = item.Sender.GetExchangeUser().PrimarySmtpAddress
        except Exception:
            endereco = ""
    nome = _linha(item.SenderName)
    return f"{nome} <{_linha(endereco)}>" if endereco else nome


def _quando(item) -> datetime:
    """O pywin32 devolve a hora local marcada como UTC: o fuso é descartado."""
    return item.ReceivedTime.replace(tzinfo=None)


def _email(conta: str, item, limite_do_corpo: int) -> Email:
    anexos = item.Attachments
    return Email(
        conta=conta,
        id=item.EntryID,
        quando=_quando(item),
        remetente=_remetente(item),
        assunto=_linha(item.Subject) or "(sem assunto)",
        nao_lido=bool(item.UnRead),
        anexos=tuple(_linha(anexos.Item(n).FileName) for n in range(1, anexos.Count + 1)),
        corpo=str(item.Body or "")[:limite_do_corpo],  # só texto puro, nunca o HTML
        para=_linha(item.To),
    )


def _inicio(periodo: str, agora: datetime) -> datetime | None:
    hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == "hoje":
        return hoje
    return hoje - timedelta(days=6) if periodo == "semana" else None


def listar(periodo: str = "hoje", agora: datetime | None = None) -> list[Email]:
    """Do mais novo ao mais antigo, até MAXIMO_POR_CONTA de cada conta liberada."""
    if periodo not in PERIODOS:
        raise ErroDeFerramenta(f"Período inválido. Use: {', '.join(PERIODOS)}.")
    desde = _inicio(periodo, agora or datetime.now())

    def tarefa(outlook) -> list[Email]:
        achados = []
        for conta, dados in _liberadas(outlook).items():
            itens = dados.DeliveryStore.GetDefaultFolder(CAIXA_DE_ENTRADA).Items
            # Ordenar e parar no primeiro antigo: o filtro do Outlook depende do idioma do Windows.
            itens.Sort("[ReceivedTime]", True)
            da_conta, item = 0, itens.GetFirst()
            while item is not None and da_conta < MAXIMO_POR_CONTA:
                if item.Class == ITEM_DE_EMAIL:
                    if desde and _quando(item) < desde:
                        break
                    achados.append(_email(conta, item, TRECHO))
                    da_conta += 1
                item = itens.GetNext()
        return sorted(achados, key=lambda e: e.quando, reverse=True)

    return _no_outlook(tarefa)


def ler(conta: str, id_do_item: str) -> Email:
    def tarefa(outlook) -> Email:
        dados = _liberadas(outlook).get(conta)
        if dados is None:
            raise ErroDeFerramenta("A conta deste e-mail não está mais liberada.")
        item = outlook.GetItemFromID(id_do_item, dados.DeliveryStore.StoreID)
        return _email(conta, item, CORPO_MAXIMO)

    return _no_outlook(tarefa)
