"""Isola os testes: nada toca o Gerenciador de Credenciais nem o %APPDATA% reais."""

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError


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
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    yield falso
    keyring.set_keyring(original)
