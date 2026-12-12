"""Giao diện: QSS chung, màu sắc, font lớn dễ đọc cho người không rành kỹ thuật."""
from __future__ import annotations

import os
import sys

# Bảng màu
PRIMARY = "#0ea5e9"
PRIMARY_DARK = "#0369a1"
BG = "#f1f5f9"
CARD = "#ffffff"
TEXT = "#0f172a"
MUTED = "#64748b"
GREEN = "#16a34a"
YELLOW = "#d97706"
RED = "#dc2626"
GRAY = "#64748b"

MUC_COLOR = {"tot": GREEN, "canh_bao": YELLOW, "xau": RED, "khong_ro": GRAY}
MUC_LABEL = {"tot": "Tốt", "canh_bao": "Cần lưu ý", "xau": "Xấu", "khong_ro": "Không đọc được"}

FONT_FAMILY = "'Segoe UI', 'Arial', sans-serif"

QSS = f"""
* {{ font-family: {FONT_FAMILY}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-size: 15px; }}

QLabel#title {{ font-size: 26px; font-weight: 800; }}
QLabel#subtitle {{ font-size: 14px; color: {MUTED}; }}
QLabel#section {{ font-size: 19px; font-weight: 700; padding: 4px 0; }}
QLabel#hint {{ font-size: 13.5px; color: {MUTED}; }}
QLabel#big {{ font-size: 20px; font-weight: 700; }}

QFrame#card {{
  background: {CARD}; border-radius: 14px; border: 1px solid #e2e8f0;
}}
QFrame#cardFlat {{
  background: {CARD}; border-radius: 12px; border: 1px solid #e2e8f0;
}}

QPushButton {{
  background: {PRIMARY}; color: white; border: none; border-radius: 10px;
  padding: 10px 20px; font-size: 15px; font-weight: 600;
}}
QPushButton:hover {{ background: {PRIMARY_DARK}; }}
QPushButton:pressed {{ background: #075985; }}
QPushButton:disabled {{ background: #cbd5e1; color: #f8fafc; }}

QPushButton#secondary {{
  background: #e2e8f0; color: {TEXT};
}}
QPushButton#secondary:hover {{ background: #cbd5e1; }}

QPushButton#danger {{ background: {RED}; }}
QPushButton#danger:hover {{ background: #b91c1c; }}

QPushButton#success {{ background: {GREEN}; }}
QPushButton#success:hover {{ background: #15803d; }}

QPushButton#warn {{ background: {YELLOW}; }}
QPushButton#warn:hover {{ background: #b45309; }}

QPushButton#nav {{
  background: transparent; color: {TEXT}; text-align: left; padding: 13px 18px;
  border-radius: 10px; font-size: 16px; font-weight: 600;
}}
QPushButton#nav:hover {{ background: #e2e8f0; }}
QPushButton#nav:checked {{ background: {PRIMARY}; color: white; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{
  background: #e2e8f0; color: {TEXT}; padding: 10px 20px; border-radius: 8px;
  margin-right: 6px; font-size: 15px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {PRIMARY}; color: white; }}
QTabBar::tab:hover:!selected {{ background: #cbd5e1; }}

QTableWidget {{
  background: {CARD}; border: 1px solid #e2e8f0; border-radius: 10px;
  gridline-color: #e2e8f0; font-size: 14.5px;
}}
QTableWidget::item {{ padding: 6px; }}
QHeaderView::section {{
  background: #f8fafc; border: none; border-bottom: 2px solid #e2e8f0;
  padding: 8px; font-weight: 700; font-size: 14px;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cbd5e1; border-radius: 5px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: #94a3b8; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #cbd5e1; border-radius: 5px; min-width: 40px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QProgressBar {{
  background: #e2e8f0; border-radius: 8px; height: 16px; text-align: center;
  font-size: 12px; font-weight: 700; color: {TEXT};
}}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 8px; }}

QComboBox {{
  background: white; border: 1px solid #cbd5e1; border-radius: 8px;
  padding: 8px 12px; font-size: 15px; min-height: 22px;
}}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{
  background: white; border: 1px solid #cbd5e1; selection-background-color: {PRIMARY};
  selection-color: white; font-size: 15px; padding: 4px;
}}

QCheckBox {{ font-size: 15px; spacing: 8px; }}
QCheckBox::indicator {{ width: 20px; height: 20px; border-radius: 5px; border: 2px solid #94a3b8; background: white; }}
QCheckBox::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY}; }}

QLineEdit, QTextEdit, QPlainTextEdit {{
  background: white; border: 1px solid #cbd5e1; border-radius: 8px;
  padding: 8px 10px; font-size: 15px; selection-background-color: {PRIMARY};
}}

QToolTip {{
  background: #1e293b; color: white; border: none; padding: 6px 10px; font-size: 13px;
}}

QMessageBox {{ background: {CARD}; }}
QSplitter::handle {{ background: transparent; }}
"""


def resource_path(*parts: str) -> str:
    """Đường dẫn tài nguyên khi chạy script hoặc trong .exe PyInstaller."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = os.path.join(base, *parts)
        if os.path.exists(p):
            return p
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", *parts))


def logo_path() -> str:
    return resource_path("assets", "logo.png")


def app_icon_path() -> str:
    return resource_path("assets", "logo.ico")
