"""Validação dos argumentos de ferramenta MCP contra o inputSchema."""

import pytest

from app.mcp.esquema import validar

ESQUEMA = {
    "type": "object",
    "properties": {
        "nome": {"type": "string"},
        "idade": {"type": "integer"},
        "nota": {"type": "number"},
        "ativo": {"type": "boolean"},
        "tags": {"type": "array"},
        "extra": {"type": "object"},
        "modo": {"type": "string", "enum": ["a", "b"]},
        "opcional": {"type": ["string", "null"]},
        "livre": {},
    },
    "required": ["nome"],
}


@pytest.mark.parametrize(
    "dados",
    [
        {"nome": "x"},
        {"nome": "x", "idade": 3, "nota": 2.5, "ativo": False, "tags": [], "extra": {}},
        {"nome": "x", "nota": 2},  # inteiro serve como número
        {"nome": "x", "modo": "a", "opcional": None, "livre": [1, "qualquer"]},
    ],
)
def test_argumentos_validos(dados):
    assert validar(ESQUEMA, dados) is None


@pytest.mark.parametrize(
    ("dados", "trecho"),
    [
        ({}, "Faltam campos: nome"),
        ({"nome": 1}, "tipo errado"),
        ({"nome": "x", "idade": 3.5}, "tipo errado"),
        ({"nome": "x", "idade": True}, "tipo errado"),  # bool não é inteiro
        ({"nome": "x", "nota": "2"}, "tipo errado"),
        ({"nome": "x", "ativo": "sim"}, "tipo errado"),
        ({"nome": "x", "tags": "a"}, "tipo errado"),
        ({"nome": "x", "modo": "c"}, "aceita só: a, b"),
        ({"nome": "x", "opcional": 1}, "tipo errado"),
        ({"nome": "x", "inventado": 1}, "não tem: inventado"),
    ],
)
def test_argumentos_invalidos(dados, trecho):
    assert trecho in validar(ESQUEMA, dados)


def test_nao_objeto_e_recusado():
    assert validar(ESQUEMA, [1]) == "Os argumentos precisam ser um objeto."
    assert validar(ESQUEMA, "texto") == "Os argumentos precisam ser um objeto."


def test_esquema_sem_propriedades_aceita_qualquer_campo():
    assert validar({"type": "object"}, {"qualquer": 1}) is None


def test_tipo_desconhecido_passa():
    assert validar({"properties": {"a": {"type": "coisa"}}}, {"a": 1}) is None
