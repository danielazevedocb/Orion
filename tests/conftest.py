"""Isola os testes: nada toca o Gerenciador de Credenciais nem o %APPDATA% reais."""

import os

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from app import janela, rede
from app.metricas import Gpu, Metricas
from app.tools import arquivos, outlook
from app.voice import captura

# No nível do módulo: há testes que criam o QApplication já na importação.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class MonitorFalso:
    def ler(self):
        return Metricas(12.5, 33.0, 5 * 1024**3, 16 * 1024**3, Gpu(5, 1024**3, 8 * 1024**3, 40))

    def fechar(self):
        pass


def _sem_outlook():
    """Nenhum teste abre o Outlook real."""
    raise OSError("Outlook desligado nos testes")


def _sem_audio():
    """Nenhum teste abre o áudio real."""
    raise OSError("Áudio desligado nos testes")


class CofreEmMemoria(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        super().__init__()
        self.senhas: dict[tuple[str, str], str] = {}

    def get_password(self, servico, usuario):
        return self.senhas.get((servico, usuario))

    def set_password(self, servico, usuario, senha):
        self.senhas[servico, usuario] = senha

    def delete_password(self, servico, usuario):
        if self.senhas.pop((servico, usuario), None) is None:
            raise PasswordDeleteError("não existe")


@pytest.fixture(autouse=True)
def cofre(monkeypatch, tmp_path):
    original = keyring.get_keyring()
    falso = CofreEmMemoria()
    keyring.set_keyring(falso)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setattr(janela, "Monitor", MonitorFalso)
    monkeypatch.setattr(rede, "informacao", lambda: None)
    monkeypatch.setattr(arquivos, "_documentos", lambda: tmp_path / "Documentos")
    monkeypatch.setattr(outlook, "_sessao", _sem_outlook)
    monkeypatch.setattr(captura, "_backend_real", _sem_audio)
    yield falso
    keyring.set_keyring(original)


@pytest.fixture
def pasta_orion(tmp_path):
    return tmp_path / "Documentos" / "Orion"
