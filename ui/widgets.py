"""Widget dùng chung + worker thread để không đơ giao diện."""
from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ui.style import MUC_COLOR, MUC_LABEL, MUTED


class Worker(QThread):
    """Chạy 1 hàm nặng trong thread, phát kết quả / lỗi."""

    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # noqa: D401
        # WMI / win32com cần COM init riêng cho từng thread
        try:
            import pythoncom

            pythoncom.CoInitialize()
        except Exception:
            pass
        try:
            self.done.emit(self._fn())
        except Exception as e:  # không bao giờ để app crash
            self.failed.emit(f"{type(e).__name__}: {e}")
        finally:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass


def run_async(parent: QObject, fn: Callable[[], Any], on_done: Callable[[Any], None],
              on_fail: Callable[[str], None] | None = None) -> Worker:
    w = Worker(fn, parent)
    w.done.connect(on_done)
    if on_fail:
        w.failed.connect(on_fail)
    w.finished.connect(w.deleteLater)
    w.start()
    return w


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(18, 16, 18, 16)
        self._lay.setSpacing(8)

    def add(self, w: QWidget) -> QWidget:
        self._lay.addWidget(w)
        return w

    def layout(self) -> QVBoxLayout:  # type: ignore[override]
        return self._lay


class SectionTitle(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("section")


class Hint(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("hint")
        self.setWordWrap(True)


class Badge(QLabel):
    """Nhãn trạng thái màu: Tốt / Cần lưu ý / Xấu."""

    def __init__(self, muc: str = "khong_ro", text: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.set_muc(muc, text)

    def set_muc(self, muc: str, text: str | None = None) -> None:
        color = MUC_COLOR.get(muc, MUC_COLOR["khong_ro"])
        label = text if text is not None else MUC_LABEL.get(muc, muc)
        self.setText(f"  {label}  ")
        self.setStyleSheet(
            f"background:{color}22; color:{color}; border:1px solid {color}55;"
            "border-radius:9px; padding:2px 8px; font-weight:700; font-size:13px;"
        )
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class KeyValue(QLabel):
    """Dòng 'Nhãn: giá trị' với nhãn đậm."""

    def __init__(self, key: str, value: Any = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.set_key_value(key, value)

    def set_key_value(self, key: str, value: Any) -> None:
        v = str(value) if value not in (None, "") else "Không đọc được"
        self.setText(f"<b>{key}:</b> <span>{v}</span>")


def hbox(*widgets: QWidget, spacing: int = 10) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for x in widgets:
        lay.addWidget(x)
    lay.addStretch(1)
    return w


def big_font(size: int = 20, bold: bool = True) -> QFont:
    f = QFont()
    f.setPointSize(size)
    f.setBold(bold)
    return f


class MutedLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setStyleSheet(f"color:{MUTED}; font-size:13.5px;")
        self.setWordWrap(True)
