"""Tokens visuais copiados de .docs/00-ORION-Indice.md, seção 8."""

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

QSS = f"""
QWidget {{ background: {BG_BASE}; color: {TEXTO}; font-family: "Segoe UI"; font-size: 13px; }}
QLabel#logo {{ color: {ACCENT}; font-size: 22px; font-weight: 700; letter-spacing: 3px; }}
QLabel#status {{ color: {TEXTO_SECUNDARIO}; font-size: 11px; letter-spacing: 2px; }}
QPlainTextEdit, QTextEdit {{
    background: rgba(8, 24, 38, 0.72);
    border: 1px solid rgba(40, 200, 255, 0.35);
    border-radius: 10px;
    padding: 8px;
}}
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {ACCENT}; }}
QPushButton {{
    background: rgba(8, 24, 38, 0.72);
    color: {ACCENT};
    border: 1px solid rgba(40, 200, 255, 0.35);
    border-radius: 8px;
    padding: 6px 18px;
    letter-spacing: 1px;
}}
QPushButton:hover {{ background: rgba(12, 36, 56, 0.82); border-color: {ACCENT}; }}
QPushButton:focus {{ border: 2px solid {ACCENT_FORTE}; }}
QPushButton:disabled {{ color: {ACCENT_FRACO}; }}
"""
