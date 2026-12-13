import os
import sys

from PySide6.QtWidgets import QApplication

from app import config, registros
from app.janela import Janela
from app.llm import carregar_env


def aplicar_escala(escala: int) -> bool:
    """O Qt só lê o fator na criação do QApplication; um valor já definido é respeitado.

    Devolve True quando a variável foi criada aqui e precisa ser removida depois.
    """
    if escala == 100 or "QT_SCALE_FACTOR" in os.environ:
        return False
    os.environ["QT_SCALE_FACTOR"] = str(escala / 100)
    return True


def main() -> int:
    carregar_env()
    ajustes = config.carregar()
    registros.configurar(ajustes.retencao_dias)
    escala_nossa = aplicar_escala(ajustes.escala)
    app = QApplication(sys.argv)
    if escala_nossa:  # os programas abertos pelo Orion não devem herdar a escala
        del os.environ["QT_SCALE_FACTOR"]
    janela = Janela()
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
