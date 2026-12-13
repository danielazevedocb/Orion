import sys

from PySide6.QtWidgets import QApplication

from app import config, registros
from app.janela import Janela
from app.llm import carregar_env


def main() -> int:
    carregar_env()
    registros.configurar(config.carregar().retencao_dias)
    app = QApplication(sys.argv)
    janela = Janela()
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
