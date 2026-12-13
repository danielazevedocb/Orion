"""Ferramentas: funções simples que agem. Quem as expõe ao modelo são as habilidades."""


class ErroDeFerramenta(Exception):
    """Falha prevista; a mensagem pode ser mostrada ao usuário e ao modelo."""


class ForaDaPasta(ErroDeFerramenta):
    """O caminho pedido não está em nenhuma pasta liberada pelo usuário."""
