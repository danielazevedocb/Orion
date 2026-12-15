"""Validação mínima dos argumentos de uma ferramenta MCP contra o `inputSchema` dela.

O servidor valida de novo; isto só barra o que o modelo inventa antes de pedir confirmação ao
usuário: campo que não existe, campo que falta e tipo errado no nível de cima.
"""

_TIPOS = {
    "string": str,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}


def _tem_tipo(valor: object, tipo: str) -> bool:
    if tipo == "integer":
        return type(valor) is int
    if tipo == "number":
        return type(valor) in (int, float)
    esperado = _TIPOS.get(tipo)
    return True if esperado is None else isinstance(valor, esperado)  # tipo desconhecido passa


def validar(esquema: dict, dados: object) -> str | None:
    """Devolve o problema, ou None se os argumentos servem."""
    if not isinstance(dados, dict):
        return "Os argumentos precisam ser um objeto."
    propriedades = esquema.get("properties")
    propriedades = propriedades if isinstance(propriedades, dict) else {}
    if propriedades:
        desconhecidos = sorted(set(dados) - set(propriedades))
        if desconhecidos:
            return f"Campos que a ferramenta não tem: {', '.join(desconhecidos)}."
    obrigatorios = esquema.get("required")
    faltam = [c for c in obrigatorios if c not in dados] if isinstance(obrigatorios, list) else []
    if faltam:
        return f"Faltam campos: {', '.join(str(c) for c in faltam)}."
    for campo, valor in dados.items():
        regra = propriedades.get(campo)
        if not isinstance(regra, dict):
            continue
        tipos = regra.get("type")
        tipos = [tipos] if isinstance(tipos, str) else tipos if isinstance(tipos, list) else []
        if tipos and not any(_tem_tipo(valor, str(t)) for t in tipos):
            return f"O campo {campo} tem o tipo errado (esperado: {', '.join(map(str, tipos))})."
        opcoes = regra.get("enum")
        if isinstance(opcoes, list) and valor not in opcoes:
            return f"O campo {campo} aceita só: {', '.join(map(str, opcoes))}."
    return None
