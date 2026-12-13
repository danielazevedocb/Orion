"""Chaves da API no Gerenciador de Credenciais do Windows (keyring).

A entrada é ligada ao perfil e ao host: mudar a URL não envia a chave antiga a outro provedor.
"""

import logging
import os
from collections.abc import Iterable

import keyring
from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import KeyringError, PasswordDeleteError

from app.config import NOMES_DE_PERFIL, Perfil, eh_nvidia, host

log = logging.getLogger(__name__)

SERVICO = "Orion"
ORIGEM_COFRE = "Gerenciador de Credenciais"
ORIGEM_AMBIENTE = "arquivo .env ou terminal"


def _usuario(perfil: Perfil) -> str:
    return f"perfil:{perfil.nome}@{host(perfil.url)}"


def obter_chave(perfil: Perfil) -> tuple[str | None, str]:
    """Devolve (chave, origem). O .env é só reserva de desenvolvimento para a NVIDIA."""
    try:
        if chave := keyring.get_password(SERVICO, _usuario(perfil)):
            return chave, ORIGEM_COFRE
    except KeyringError:
        log.warning("não foi possível ler o Gerenciador de Credenciais", exc_info=True)
    if eh_nvidia(perfil.url) and (chave := os.environ.get("NVIDIA_API_KEY")):
        return chave, ORIGEM_AMBIENTE
    return None, ""


def salvar_chave(perfil: Perfil, chave: str) -> None:
    keyring.set_password(SERVICO, _usuario(perfil), chave)


def remover_chave(perfil: Perfil) -> bool:
    """Devolve False quando não havia chave salva."""
    try:
        keyring.delete_password(SERVICO, _usuario(perfil))
    except PasswordDeleteError:
        return False
    return True


def _usuarios_no_cofre(servico: str) -> set[str]:
    """Todas as entradas de perfil do Orion, inclusive as de URLs já trocadas.

    O keyring não lista entradas; no Gerenciador de Credenciais isso é feito pelo win32cred.
    """
    if not isinstance(keyring.get_keyring(), WinVaultKeyring):
        return set()
    from win32ctypes.pywin32 import pywintypes, win32cred

    try:
        credenciais = win32cred.CredEnumerate(None, 0)
    except pywintypes.error as erro:
        if erro.winerror == 1168:  # não há nenhuma credencial
            return set()
        raise KeyringError("não foi possível listar as credenciais") from erro
    # O keyring grava o alvo "Orion" para a primeira entrada e "usuario@Orion" para as demais.
    return {
        c["UserName"]
        for c in credenciais
        if c["TargetName"] in (servico, f"{c['UserName']}@{servico}")
        and str(c["UserName"]).startswith("perfil:")
    }


def apagar_todas(perfis: Iterable[Perfil]) -> None:
    """Remove as chaves dos perfis informados, dos padrões e as que sobraram de outras URLs."""
    conhecidos = [*perfis, *(Perfil(nome) for nome in NOMES_DE_PERFIL)]
    usuarios = {_usuario(perfil) for perfil in conhecidos} | _usuarios_no_cofre(SERVICO)
    for usuario in usuarios:
        try:
            keyring.delete_password(SERVICO, usuario)
        except PasswordDeleteError:
            if keyring.get_password(SERVICO, usuario) is not None:
                raise


def mascarar(chave: str) -> str:
    return f"{chave[:6]}****{chave[-4:]}" if len(chave) >= 14 else "****"
