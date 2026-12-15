"""Ferramenta e-mails: lê, grava rascunhos e envia, pelo Outlook clássico (COM).

Só as contas liberadas em AJUSTES aparecem. Os objetos COM vivem dentro de uma única chamada:
cada pedido roda numa thread nova.
"""

import gc
import hashlib
import html
import logging
import re
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from app import config as configuracao
from app.tools import ErroDeFerramenta

log = logging.getLogger(__name__)

CAIXA_DE_ENTRADA = 6  # olFolderInbox
PASTA_DE_RASCUNHOS = 16  # olFolderDrafts
PASTA_DA_AGENDA = 9  # olFolderCalendar
NOVO_EMAIL = 0  # olMailItem
TEXTO_PURO = 1  # olFormatPlain
_SMTP = "http://schemas.microsoft.com/mapi/proptag/0x39FE001E"  # PR_SMTP_ADDRESS
PARA, COPIA, OCULTA = 1, 2, 3  # olTo, olCC, olBCC
_DEFINIR_CONTA = 64209  # dispid de SendUsingAccount; a atribuição comum é ignorada
ITEM_DE_EMAIL = 43  # olMail; convites e recibos têm outra classe
PERIODOS = ("hoje", "semana", "recentes")
MAXIMO_POR_CONTA = 25
TRECHO = 200  # caracteres do começo do corpo mostrados na lista
CORPO_MAXIMO = 8_000
LINHA_MAXIMA = 200  # assunto, remetente e nome de anexo
DESTINATARIOS_MAXIMOS = 20
_ENDERECO = re.compile(r"[^@\s<>,;\"']+@[^@\s<>,;\"']+\.[^@\s<>,;\"']+")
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


@dataclass(frozen=True)
class Compromisso:
    conta: str
    inicio: datetime
    fim: datetime
    assunto: str
    local: str
    dia_inteiro: bool


def agenda(dia: datetime | None = None) -> list[Compromisso]:
    """Compromissos do dia nas contas liberadas, em ordem de início; sem corpo nem convidados."""
    inicio = (dia or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    fim = inicio + timedelta(days=1)

    def tarefa(outlook) -> list[Compromisso]:
        achados = []
        for conta, dados in _liberadas(outlook).items():
            itens = dados.DeliveryStore.GetDefaultFolder(PASTA_DA_AGENDA).Items
            itens.Sort("[Start]")
            itens.IncludeRecurrences = True  # só depois de ordenar; sem isso, repetições somem
            # Formato americano: o Restrict do Outlook o aceita em qualquer idioma do Windows.
            filtro = f"[Start] < '{fim:%m/%d/%Y %I:%M %p}' AND [End] > '{inicio:%m/%d/%Y %I:%M %p}'"
            for item in itens.Restrict(filtro):
                achados.append(
                    Compromisso(
                        conta,
                        item.Start.replace(tzinfo=None),
                        item.End.replace(tzinfo=None),
                        _linha(item.Subject) or "(sem título)",
                        _linha(item.Location),
                        bool(item.AllDayEvent),
                    )
                )
                if len(achados) >= MAXIMO_POR_CONTA * 2:
                    break
        return sorted(achados, key=lambda c: (not c.dia_inteiro, c.inicio))

    return _no_outlook(tarefa)


def ler(conta: str, id_do_item: str) -> Email:
    def tarefa(outlook) -> Email:
        dados = _liberadas(outlook).get(conta)
        if dados is None:
            raise ErroDeFerramenta("A conta deste e-mail não está mais liberada.")
        item = outlook.GetItemFromID(id_do_item, dados.DeliveryStore.StoreID)
        return _email(conta, item, CORPO_MAXIMO)

    return _no_outlook(tarefa)


@dataclass(frozen=True)
class Rascunho:
    conta: str
    para: str
    copia: str
    assunto: str
    id: str = ""  # no Outlook; não vai ao modelo


def validar_texto(corpo: str) -> str:
    if not corpo.strip():
        raise ErroDeFerramenta("O texto do e-mail está vazio.")
    if len(corpo) > CORPO_MAXIMO:
        raise ErroDeFerramenta(f"O texto passa de {CORPO_MAXIMO} caracteres.")
    return corpo


def validar_novo(para: str, assunto: str, corpo: str) -> tuple[str, str]:
    """(destinatários, assunto) prontos para o Outlook."""
    enderecos = [e.strip() for e in re.split(r"[;,]", para) if e.strip()]
    if not enderecos or len(enderecos) > DESTINATARIOS_MAXIMOS:
        raise ErroDeFerramenta(f"Informe de 1 a {DESTINATARIOS_MAXIMOS} destinatários.")
    if not all(_ENDERECO.fullmatch(e) for e in enderecos):
        raise ErroDeFerramenta("Use só endereços de e-mail, separados por ponto e vírgula.")
    validar_texto(corpo)
    return "; ".join(enderecos), _linha(assunto)


def escolher_conta(conta: str = "") -> str:
    """A conta pedida, se liberada; sem pedido, só há escolha quando existe uma."""
    liberadas = configuracao.carregar().contas_liberadas
    if not liberadas:
        raise ErroDeFerramenta(_SEM_CONTA)
    conta = conta.strip().lower()
    if conta in liberadas:
        return conta
    if not conta and len(liberadas) == 1:
        return liberadas[0]
    raise ErroDeFerramenta(f"Diga de qual conta liberada: {', '.join(liberadas)}.")


def _usar_conta(mensagem, conta) -> None:
    mensagem._oleobj_.Invoke(_DEFINIR_CONTA, 0, 8, 0, conta)


def _guardar(mensagem, conta) -> str:
    """Salva nos Rascunhos da própria conta (o Outlook usa os da conta padrão); devolve o id."""
    rascunhos = conta.DeliveryStore.GetDefaultFolder(PASTA_DE_RASCUNHOS)
    _usar_conta(mensagem, conta)
    mensagem.Save()
    if mensagem.Parent.EntryID != rascunhos.EntryID:
        mensagem = mensagem.Move(rascunhos)  # o item movido tem outro id
    return mensagem.EntryID


def _resumo(conta: str, mensagem, id: str) -> Rascunho:
    return Rascunho(conta, _linha(mensagem.To), _linha(mensagem.CC), _linha(mensagem.Subject), id)


def criar_rascunho(conta: str, para: str, assunto: str, corpo: str) -> Rascunho:
    conta = escolher_conta(conta)
    para, assunto = validar_novo(para, assunto, corpo)

    def tarefa(outlook) -> Rascunho:
        dados = _liberadas(outlook).get(conta)
        if dados is None:
            raise ErroDeFerramenta("Essa conta não está neste Outlook. Confira em AJUSTES.")
        pasta = dados.DeliveryStore.GetDefaultFolder(PASTA_DE_RASCUNHOS)
        mensagem = pasta.Items.Add(NOVO_EMAIL)
        mensagem.To, mensagem.Subject, mensagem.Body = para, assunto, corpo
        antes = _resumo(conta, mensagem, "")
        return replace(antes, id=_guardar(mensagem, dados))

    return _no_outlook(tarefa)


def _escrever_acima(resposta, corpo: str) -> None:
    """Põe o texto antes da conversa citada sem perder a formatação dela."""
    if resposta.BodyFormat == TEXTO_PURO:
        resposta.Body = f"{corpo}\n\n{resposta.Body}"
        return
    bloco = f"<div>{html.escape(corpo).replace(chr(10), '<br>')}</div><br>"
    original = resposta.HTMLBody
    abertura = re.search(r"<body[^>]*>", original, re.IGNORECASE)
    corte = abertura.end() if abertura else 0
    resposta.HTMLBody = original[:corte] + bloco + original[corte:]


def responder(conta: str, id_do_item: str, corpo: str, todos: bool = False) -> Rascunho:
    """Rascunho de resposta, na conta que recebeu o e-mail."""
    validar_texto(corpo)

    def tarefa(outlook) -> Rascunho:
        dados = _liberadas(outlook).get(conta)
        if dados is None:
            raise ErroDeFerramenta("A conta deste e-mail não está mais liberada.")
        item = outlook.GetItemFromID(id_do_item, dados.DeliveryStore.StoreID)
        resposta = item.ReplyAll() if todos else item.Reply()
        _escrever_acima(resposta, corpo)
        antes = _resumo(conta, resposta, "")
        return replace(antes, id=_guardar(resposta, dados))

    return _no_outlook(tarefa)


@dataclass(frozen=True)
class Envio:
    """O que vai sair, lido do próprio Outlook: o cartão mostra isto, nunca o pedido do modelo."""

    conta: str
    para: tuple[str, ...]
    copia: tuple[str, ...]
    oculta: tuple[str, ...]
    assunto: str
    corpo: str
    anexos: tuple[str, ...]
    impressao: str  # muda se qualquer parte mudar, inclusive o HTML que o cartão não mostra

    def texto(self) -> str:
        def linha(rotulo: str, itens: tuple[str, ...]) -> str:
            return f"{rotulo}: {'; '.join(itens)}\n" if itens else ""

        corpo = self.corpo[:CORPO_MAXIMO]
        corte = "\n[…texto cortado nesta tela; o e-mail vai inteiro]" if corpo != self.corpo else ""
        return (
            f"De: {self.conta}\n{linha('Para', self.para)}{linha('Cc', self.copia)}"
            f"{linha('Cco', self.oculta)}Assunto: {self.assunto}\n"
            f"{linha('Anexos', self.anexos)}\n{corpo}{corte}"
        )


def _endereco(destinatario) -> str:
    """O endereço SMTP de verdade, não o nome de exibição, que qualquer um pode escolher."""
    try:
        endereco = str(destinatario.PropertyAccessor.GetProperty(_SMTP))
    except Exception:
        endereco = str(destinatario.Address or "")
    nome = _linha(destinatario.Name)
    endereco = _linha(endereco).lower()
    if not endereco:
        raise ErroDeFerramenta("Há destinatário sem endereço de e-mail. Corrija no Outlook.")
    return endereco if not nome or nome.lower() == endereco else f"{nome} <{endereco}>"


def _lido(conta: str, rascunho) -> Envio:
    # Resolve antes de ler: um destinatário ainda não resolvido não tem endereço, e o que o
    # cartão mostra tem de ser o que o Outlook vai usar ao enviar.
    if not rascunho.Recipients.ResolveAll():
        raise ErroDeFerramenta("O Outlook não reconheceu um destinatário. Corrija no Outlook.")
    grupos: dict[int, list[str]] = {PARA: [], COPIA: [], OCULTA: []}
    destinatarios = rascunho.Recipients
    for n in range(1, destinatarios.Count + 1):
        item = destinatarios.Item(n)
        grupos.setdefault(item.Type, []).append(_endereco(item))
    anexos = rascunho.Attachments
    nomes = tuple(
        f"{_linha(anexos.Item(n).FileName)} ({anexos.Item(n).Size} bytes)"
        for n in range(1, anexos.Count + 1)
    )
    corpo, assunto = str(rascunho.Body or ""), _linha(rascunho.Subject)
    partes = [conta, assunto, corpo, str(rascunho.HTMLBody or ""), *nomes]
    partes += [f"{tipo}:{'|'.join(itens)}" for tipo, itens in sorted(grupos.items())]
    impressao = hashlib.sha256("\0".join(partes).encode("utf-8", "surrogatepass")).hexdigest()
    return Envio(
        conta,
        tuple(grupos[PARA]),
        tuple(grupos[COPIA]),
        tuple(grupos[OCULTA]),
        assunto,
        corpo,
        nomes,
        impressao,
    )


def _rascunho_da_conta(outlook, conta: str, id_do_item: str):
    """O rascunho, desde que ainda esteja nos Rascunhos da conta liberada e não enviado."""
    dados = _liberadas(outlook).get(conta)
    if dados is None:
        raise ErroDeFerramenta("A conta deste rascunho não está mais liberada.")
    try:
        item = outlook.GetItemFromID(id_do_item, dados.DeliveryStore.StoreID)
        pasta = dados.DeliveryStore.GetDefaultFolder(PASTA_DE_RASCUNHOS)
        valido = item.Parent.EntryID == pasta.EntryID and not item.Sent
    except ErroDeFerramenta:
        raise
    except Exception:
        valido = False
    if not valido:
        raise ErroDeFerramenta("O rascunho não está mais nos Rascunhos. Nada foi enviado.")
    return dados, item


def ler_rascunho(conta: str, id_do_item: str) -> Envio:
    def tarefa(outlook) -> Envio:
        _, item = _rascunho_da_conta(outlook, conta, id_do_item)
        return _lido(conta, item)

    return _no_outlook(tarefa)


def enviar(conta: str, id_do_item: str, aprovada: str | None) -> Envio:
    """Envia só se o rascunho continua igual ao que o usuário viu e confirmou."""
    if not aprovada:
        raise ErroDeFerramenta("Este envio não foi confirmado. Nada foi enviado.")

    def tarefa(outlook) -> Envio:
        dados, item = _rascunho_da_conta(outlook, conta, id_do_item)
        envio = _lido(conta, item)
        if envio.impressao != aprovada:
            raise ErroDeFerramenta("O rascunho mudou depois da confirmação. Nada foi enviado.")
        _usar_conta(item, dados)
        usada = item.SendUsingAccount
        if not usada or str(usada.SmtpAddress).lower() != conta:
            raise ErroDeFerramenta("Não consegui definir a conta de envio. Nada foi enviado.")
        item.Send()
        return envio

    return _no_outlook(tarefa)
