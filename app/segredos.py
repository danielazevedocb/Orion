"""Chaves da API no Gerenciador de Credenciais do Windows (keyring).

A entrada é ligada ao perfil e ao host: mudar a URL não envia a chave antiga a outro provedor.
"""

import logging
import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from app.config import Perfil, eh_nvidia, host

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


def mascarar(chave: str) -> str:
    return f"{chave[:6]}****{chave[-4:]}" if len(chave) >= 14 else "****"
