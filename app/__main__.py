import logging
import sys

from PySide6.QtWidgets import QApplication

from app.janela import Janela
from app.llm import carregar_env


def main() -> int:
    carregar_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    app = QApplication(sys.argv)
    janela = Janela()
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
