"""Colours and the Qt style sheet for the dark dashboard."""

BG = "#0f1419"
PANEL = "#171d24"
PANEL_2 = "#1e252e"
BORDER = "#2a323c"
TEXT = "#e6edf3"
MUTED = "#8b98a5"
ACCENT = "#3fa7ff"
GREEN = "#2fbf71"
YELLOW = "#f2b33d"
RED = "#ef4b4b"
PURPLE = "#a77bff"
TEAL = "#2cc6c6"

STYLE = f"""
QMainWindow {{ background: {BG}; }}
QToolTip {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {BORDER}; }}
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI", "Inter", "Arial";
    font-size: 10pt;
}}
QFrame#Panel {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#Card {{
    background: {PANEL_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QLabel {{ background: transparent; }}
QFrame#Placeholder {{
    background: #11161c;
    border: 1px dashed {BORDER};
    border-radius: 8px;
}}
QLabel#PanelTitle {{
    color: {MUTED};
    font-size: 9pt;
    font-weight: 600;
    letter-spacing: 1px;
}}
QLabel#CardTitle {{ color: {MUTED}; font-size: 9pt; }}
QLabel#BigValue {{ font-size: 22pt; font-weight: 600; }}
QLabel#Unit {{ color: {MUTED}; font-size: 11pt; }}
QLabel#AppTitle {{ font-size: 14pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#Muted {{ color: {MUTED}; }}

QPushButton {{
    background: {PANEL_2};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 12px;
    color: {TEXT};
}}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: #0b1016; font-weight: 600; }}

QPushButton#DPad {{
    font-size: 18pt;
    min-width: 50px; min-height: 46px;
    max-width: 64px; max-height: 58px;
    border-radius: 10px;
}}
QPushButton#DPad[active="true"] {{
    background: {ACCENT}; border-color: {ACCENT}; color: #0b1016;
}}
QPushButton#Speed {{
    min-width: 26px; max-width: 26px;
    min-height: 26px; max-height: 26px;
    padding: 0px; border-radius: 13px; font-weight: 600;
}}
QPushButton#Stop {{
    background: {RED}; border: 1px solid {RED}; color: white;
    font-weight: 700; padding: 8px 18px; letter-spacing: 1px;
}}
QPushButton#Stop:hover {{ background: #ff6262; }}
QPushButton#Record[recording="true"] {{
    background: {RED}; border-color: {RED}; color: white; font-weight: 600;
}}

QListWidget {{
    background: {PANEL};
    border: none;
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 9pt;
}}
QListWidget::item {{ padding: 2px 4px; }}
QScrollBar:vertical {{ background: {PANEL}; width: 8px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 4px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
"""
