"""Plugins (RF-15): código Python do usuário, na pasta de plugins do AppData, dentro do Orion.

Não há isolamento: um plugin ativo tem o mesmo acesso que o Orion, inclusive à chave do provedor.
Por isso cada plugin começa desligado, a ativação fica presa ao hash dos arquivos e só o usuário a
faz, em AJUSTES.
"""

import os
from pathlib import Path

API = 1  # versão do formato do plugin; um plugin com outra é recusado


def pasta_do_cache() -> Path:
    """Onde o Python guarda o bytecode dos plugins: nunca ao lado deles, onde alguém poderia plantar
    um .pyc que valesse no lugar do código aprovado."""
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    return Path(base) / "Orion" / "cache" / "plugins"
