"""Tokens visuais de .docs/00-ORION-Indice.md, seção 8, fontes e folha de estilo."""

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

log = logging.getLogger(__name__)

BG_BASE = "#02060C"
BG_GRADIENTE_A = "#04101C"
BG_GRADIENTE_B = "#010409"
ACCENT = "#2DD9FF"
ACCENT_FORTE = "#7FEBFF"
ACCENT_FRACO = "#1A7F99"
TEXTO = "#E6FBFF"
TEXTO_SECUNDARIO = "#8FB8C4"
OK = "#3DFFB0"
WARN = "#FFC857"
DANGER = "#FF5C6C"
AZUL = "#4D8DFF"

FONTE_TEXTO = "Segoe UI"
FONTE_LOGO = FONTE_TEXTO
FONTE_TITULO = FONTE_TEXTO

_PASTA_FONTES = Path(__file__).resolve().parent / "fontes"
_fontes_carregadas = False


def _registrar(arquivo: str) -> str | None:
    identificador = QFontDatabase.addApplicationFont(str(_PASTA_FONTES / arquivo))
    if identificador == -1:
        log.warning("fonte não carregada: %s; usando %s", arquivo, FONTE_TEXTO)
        return None
    return QFontDatabase.applicationFontFamilies(identificador)[0]


def carregar_fontes() -> None:
    """Registra Orbitron e Rajdhani. Exige um QApplication já criado."""
    global FONTE_LOGO, FONTE_TITULO, _fontes_carregadas
    if _fontes_carregadas:
        return
    FONTE_LOGO = _registrar("Orbitron.ttf") or FONTE_TEXTO
    familias = [_registrar(f"Rajdhani-{peso}.ttf") for peso in ("Regular", "SemiBold", "Bold")]
    FONTE_TITULO = familias[0] or FONTE_TEXTO
    _fontes_carregadas = True


def folha_de_estilo() -> str:
    painel = "rgba(8, 24, 38, 0.72)"
    borda = "rgba(40, 200, 255, 0.35)"
    return f"""
QWidget {{ color: {TEXTO}; font-family: "{FONTE_TEXTO}"; font-size: 13px; }}
QDialog {{ background: {BG_BASE}; }}
QToolTip {{ background: {BG_BASE}; color: {TEXTO}; border: 1px solid {borda}; }}

QFrame#cabecalho {{ border: none; border-bottom: 1px solid {borda}; }}
QLabel#logo {{ color: {ACCENT}; font-family: "{FONTE_LOGO}"; font-size: 22px;
    font-weight: 700; letter-spacing: 3px; }}
QLabel#status, QLabel#tituloPainel {{ color: {TEXTO_SECUNDARIO};
    font-family: "{FONTE_TITULO}"; font-size: 12px; font-weight: 600; letter-spacing: 2px; }}

QFrame#painel {{ background: {painel}; border: 1px solid {borda}; border-radius: 10px; }}
QFrame#cartao {{ background: {painel}; border: 1px solid {WARN}; border-radius: 10px; }}
QFrame#desk {{ background: {painel}; border: 1px solid {ACCENT}; border-radius: 10px; }}
QFrame#linha {{ background: {ACCENT_FRACO}; border: none; }}
QLabel#valorGrande {{ color: {TEXTO}; font-family: "{FONTE_TITULO}"; font-size: 28px;
    font-weight: 600; }}
QLabel#apoio {{ color: {TEXTO_SECUNDARIO}; font-size: 11px; }}

QTextEdit, QPlainTextEdit {{ background: {painel}; border: 1px solid {borda};
    border-radius: 12px; padding: 8px; }}
QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit, QComboBox {{ background: {painel}; border: 1px solid {borda}; border-radius: 6px;
    padding: 6px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {BG_BASE}; color: {TEXTO}; }}
QGroupBox {{ border: 1px solid {borda}; border-radius: 10px; margin-top: 10px; padding-top: 8px;
    color: {ACCENT}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: {painel}; color: {ACCENT}; padding: 6px 18px;
    border: 1px solid {borda}; }}
QCheckBox:focus {{ color: {ACCENT_FORTE}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {ACCENT};
    border-radius: 3px; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}
QLabel#aviso {{ color: {WARN}; font-size: 11px; }}
QLabel#seta {{ color: {ACCENT}; font-size: 18px; }}

QListWidget {{ background: transparent; border: 1px solid transparent; }}
QListWidget:focus {{ border-color: {ACCENT}; }}
QListWidget::item {{ padding: 4px; }}
QListWidget::item:selected {{ background: rgba(12, 36, 56, 0.82); color: {TEXTO}; }}

QScrollArea, QWidget#passos {{ background: transparent; border: none; }}
QPushButton#passo {{ text-align: left; padding: 3px 6px; font-family: "{FONTE_TEXTO}";
    font-size: 11px; font-weight: 400; letter-spacing: 0; border-color: transparent; }}
QPushButton#passo:checked {{ background: rgba(12, 36, 56, 0.82); border-color: {borda}; }}
QPlainTextEdit#detalhe {{ font-size: 11px; border-radius: 6px; padding: 2px; }}
QSpinBox, QDateEdit {{ background: {painel}; border: 1px solid {borda}; border-radius: 6px;
    padding: 4px; }}
QSpinBox:focus, QDateEdit:focus {{ border-color: {ACCENT}; }}
QProgressBar {{ background: {painel}; border: 1px solid {borda}; border-radius: 6px;
    min-height: 10px; max-height: 10px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
QRadioButton::indicator {{ width: 12px; height: 12px; border: 1px solid {ACCENT};
    border-radius: 7px; }}
QRadioButton::indicator:checked {{ background: {ACCENT}; }}
QRadioButton:focus {{ color: {ACCENT_FORTE}; }}

QPushButton {{ background: {painel}; color: {ACCENT}; border: 1px solid {borda};
    border-radius: 8px; padding: 5px 14px; font-family: "{FONTE_TITULO}";
    font-weight: 600; letter-spacing: 1px; }}
QPushButton:hover {{ background: rgba(12, 36, 56, 0.82); border-color: {ACCENT}; }}
QPushButton:checked {{ color: {BG_BASE}; background: {ACCENT}; border-color: {ACCENT_FORTE}; }}
QPushButton#gravando {{ color: {DANGER}; border-color: {DANGER}; }}
QPushButton:focus {{ border: 2px solid {ACCENT_FORTE}; }}
QPushButton:disabled {{ color: {ACCENT_FRACO}; border-color: rgba(40, 200, 255, 0.15); }}
"""
