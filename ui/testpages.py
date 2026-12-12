"""Các bài test tay: màn hình, bàn phím, chuột/touchpad."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.widgets import Hint, SectionTitle

RESULTS = ["Đạt", "Không đạt", "Bỏ qua"]


class ResultButtons(QWidget):
    """Nút Đạt / Không đạt / Bỏ qua dùng chung mọi bài test."""

    chosen = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self._btns: dict[str, QPushButton] = {}
        for label, obj in (("Đạt", "success"), ("Không đạt", "danger"), ("Bỏ qua", "secondary")):
            b = QPushButton(label, self)
            b.setObjectName(obj)
            b.setMinimumWidth(130)
            b.clicked.connect(lambda _=False, t=label: self._pick(t))
            lay.addWidget(b)
            self._btns[label] = b
        lay.addStretch(1)

    def _pick(self, label: str) -> None:
        for name, b in self._btns.items():
            b.setStyleSheet("outline: 3px solid #0ea5e9;" if name == label else "")
        self.chosen.emit(label)

    def reset(self) -> None:
        for b in self._btns.values():
            b.setStyleSheet("")


# ------------------------------------------------------------------ màn hình
COLOR_SEQ = [
    ("Trắng", "#ffffff"),
    ("Đen", "#000000"),
    ("Đỏ", "#ff0000"),
    ("Xanh lá", "#00ff00"),
    ("Xanh dương", "#0000ff"),
    ("Xám", "#808080"),
    ("Vàng", "#ffff00"),
    ("Hồng (magenta)", "#ff00ff"),
]


class ScreenTestPage(QWidget):
    """Test màn hình: chế độ toàn màn hình (che cả taskbar) để soi điểm chết, hoặc xem nhúng."""

    finished = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._idx = 0
        self._fs: _FullscreenColorWindow | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.setContentsMargins(18, 10, 18, 0)
        self._fs_btn = QPushButton("Bật test TOÀN MÀN HÌNH")
        self._fs_btn.clicked.connect(self._start_fullscreen)
        top.addWidget(self._fs_btn)
        self._top_hint = QLabel("Toàn màn hình che cả taskbar - cách duy nhất để thấy hết điểm chết / hở sáng ở mép màn hình.")
        self._top_hint.setStyleSheet("color:#64748b; font-size:13.5px;")
        top.addWidget(self._top_hint, 1)
        lay.addLayout(top)
        self._canvas = _ColorCanvas(self)
        self._canvas.set_idx(0)
        self._canvas.color_changed.connect(self._on_color)
        lay.addWidget(self._canvas, 1)
        self._info = QLabel()
        self._info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._info.setStyleSheet("font-size:18px; font-weight:700; padding:8px;")
        lay.addWidget(self._info)
        title = QLabel("Bấm vào màn hình hoặc phím Space để chuyển màu, Backspace để lùi, Esc để thoát. Khuyên dùng nút TOÀN MÀN HÌNH phía trên.")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:#64748b; font-size:14px; padding-bottom:8px;")
        lay.addWidget(title)
        self._refresh_info()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _start_fullscreen(self) -> None:
        self._fs = _FullscreenColorWindow(self._idx)
        self._fs.closed.connect(self._on_fs_closed)
        self._fs.start()

    def _on_fs_closed(self, last_idx: int) -> None:
        self._canvas.set_idx(last_idx)
        self._on_color(last_idx)
        self._fs = None

    def _refresh_info(self) -> None:
        name, _ = COLOR_SEQ[self._idx]
        self._info.setText(f"Màu {self._idx + 1}/{len(COLOR_SEQ)}: {name} — bấm để đổi màu, theo dõi điểm chết / hở sáng / ám màu")

    def _on_color(self, idx: int) -> None:
        self._idx = idx
        self._refresh_info()

    def next_color(self) -> None:
        idx = min(self._idx + 1, len(COLOR_SEQ) - 1)
        self._canvas.set_idx(idx)
        self._on_color(idx)

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Right):
            self.next_color()
        elif e.key() == Qt.Key.Key_Backspace and self._idx > 0:
            self._canvas.set_idx(self._idx - 1)
            self._on_color(self._idx - 1)
        elif e.key() == Qt.Key.Key_Escape:
            self.finished.emit("Đạt")
        super().keyPressEvent(e)

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.next_color()
        super().mousePressEvent(e)


class _FullscreenColorWindow(QWidget):
    """Cửa sổ full màn hình không viền, che cả taskbar, để soi điểm chết."""

    closed = pyqtSignal(int)

    def __init__(self, start_idx: int = 0) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self._idx = max(0, min(start_idx, len(COLOR_SEQ) - 1))
        self.setCursor(Qt.CursorShape.BlankCursor)  # ẩn con trỏ để không che điểm chết
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background:black;")

    def start(self) -> None:
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def paintEvent(self, e) -> None:  # noqa: N802
        name, hexcolor = COLOR_SEQ[self._idx]
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(hexcolor))
        is_light = hexcolor in ("#ffffff", "#ffff00", "#00ff00", "#808080")
        p.setPen(QColor("#111111" if is_light else "#ffffff"))
        font = p.font()
        font.setPointSize(10)
        p.setFont(font)
        p.drawText(14, 24, f"{name} ({self._idx + 1}/{len(COLOR_SEQ)}) - click/Space: tiếp, Backspace: lùi, Esc: thoát")
        p.end()

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.close()
        elif e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Right):
            self._idx = (self._idx + 1) % len(COLOR_SEQ)
            self.update()
        elif e.key() == Qt.Key.Key_Left or e.key() == Qt.Key.Key_Backspace:
            self._idx = (self._idx - 1) % len(COLOR_SEQ)
            self.update()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._idx = (self._idx + 1) % len(COLOR_SEQ)
            self.update()
        elif e.button() == Qt.MouseButton.RightButton:
            self._idx = (self._idx - 1) % len(COLOR_SEQ)
            self.update()

    def closeEvent(self, e) -> None:  # noqa: N802
        self.closed.emit(self._idx)
        super().closeEvent(e)


class _ColorCanvas(QWidget):
    color_changed = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._idx = 0
        self.setMinimumSize(320, 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_idx(self, idx: int) -> None:
        self._idx = max(0, min(idx, len(COLOR_SEQ) - 1))
        self.update()
        self.color_changed.emit(self._idx)

    def paintEvent(self, e) -> None:  # noqa: N802
        name, hexcolor = COLOR_SEQ[self._idx]
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(hexcolor))
        is_light = hexcolor in ("#ffffff", "#ffff00", "#00ff00", "#808080")
        p.setPen(QColor("#111111" if is_light else "#ffffff"))
        font = p.font()
        font.setPointSize(11)
        p.setFont(font)
        p.drawText(18, 28, f"{name} ({self._idx + 1}/{len(COLOR_SEQ)})")
        p.end()

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            nxt = min(self._idx + 1, len(COLOR_SEQ) - 1)
            self.set_idx(nxt)
        super().mousePressEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Right):
            self.set_idx(min(self._idx + 1, len(COLOR_SEQ) - 1))
        elif e.key() == Qt.Key.Key_Backspace and self._idx > 0:
            self.set_idx(self._idx - 1)
        super().keyPressEvent(e)


# ------------------------------------------------------------------ bàn phím
KEY_ROWS = [
    ["Esc", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12"],
    ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "Backspace"],
    ["Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\"],
    ["Caps", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "Enter"],
    ["Shift", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "ShiftR"],
    ["Ctrl", "Win", "Alt", "Space", "AltR", "Fn", "Menu", "CtrlR"],
]
KEY_TO_QT = {
    "Esc": Qt.Key.Key_Escape, "F1": Qt.Key.Key_F1, "F2": Qt.Key.Key_F2, "F3": Qt.Key.Key_F3,
    "F4": Qt.Key.Key_F4, "F5": Qt.Key.Key_F5, "F6": Qt.Key.Key_F6, "F7": Qt.Key.Key_F7,
    "F8": Qt.Key.Key_F8, "F9": Qt.Key.Key_F9, "F10": Qt.Key.Key_F10, "F11": Qt.Key.Key_F11,
    "F12": Qt.Key.Key_F12, "`": Qt.Key.Key_QuoteLeft, "-": Qt.Key.Key_Minus, "=": Qt.Key.Key_Equal,
    "Backspace": Qt.Key.Key_Backspace, "Tab": Qt.Key.Key_Tab, "]": Qt.Key.Key_BracketRight,
    "[": Qt.Key.Key_BracketLeft, "\\": Qt.Key.Key_Backslash, "Caps": Qt.Key.Key_CapsLock,
    ";": Qt.Key.Key_Semicolon, "'": Qt.Key.Key_Apostrophe, "Enter": Qt.Key.Key_Return,
    "Shift": Qt.Key.Key_Shift, "ShiftR": Qt.Key.Key_Shift, "Ctrl": Qt.Key.Key_Control,
    "CtrlR": Qt.Key.Key_Control, "Alt": Qt.Key.Key_Alt, "AltR": Qt.Key.Key_Alt,
    "Space": Qt.Key.Key_Space, "Win": Qt.Key.Key_Meta, "Menu": Qt.Key.Key_Menu,
    ",": Qt.Key.Key_Comma, ".": Qt.Key.Key_Period, "/": Qt.Key.Key_Slash, "Fn": None,
}
for _d in "1234567890":
    KEY_TO_QT[_d] = getattr(Qt.Key, f"Key_{_d}")
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    KEY_TO_QT[_c] = getattr(Qt.Key, f"Key_{_c}")


class KeyboardTestPage(QWidget):
    """Bàn phím ảo: bấm phím vật lý nào, phím ảo sáng phím đó."""

    result = pyqtSignal(str)
    # QSS áp 1 lần cho cả trang; đổi trạng thái chỉ cần set property + repolish (nhanh hơn setStyleSheet nhiều)
    TESTED_QSS = 'QPushButton[tested="true"] { background:#16a34a; color:white; font-weight:700; }'

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test bàn phím"))
        lay.addWidget(Hint("Bấm lần lượt từng phím trên bàn phím laptop/PC của bạn. Phím ảo sẽ sáng xanh. Đếm phím còn tối = phím bị liệt. Bấm vào trang này trước để lấy focus. Lưu ý: phím Fn và phím Windows có thể không nhận được do hệ điều hành/bàn phím chặn."))
        # Quy tắc tô xanh phím đã bấm - PHẢI áp vào trang thì property tested mới có hiệu lực
        self.setStyleSheet(self.TESTED_QSS)
        self._keys: dict[str, QPushButton] = {}
        self._pressed: set[str] = set()
        for row_names in KEY_ROWS:
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(5)
            for name in row_names:
                b = QPushButton(name)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setMinimumHeight(46)
                if name == "Space":
                    b.setMinimumWidth(320)
                elif name in ("Backspace", "Enter", "Shift", "Tab", "Caps"):
                    b.setMinimumWidth(110)
                row.addWidget(b, 1 if name == "Space" else 0)
                self._keys[name] = b
                b.clicked.connect(lambda _=False, n=name: self._mark(n))
            lay.addWidget(row_widget)
        self._status = QLabel()
        self._status.setStyleSheet("font-size:17px; font-weight:700; padding-top:6px;")
        lay.addWidget(self._status)
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)
        lay.addStretch(1)
        self._refresh_status()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _mark(self, label: str) -> None:
        btn = self._keys.get(label)
        if btn is None or label in self._pressed:
            return
        self._pressed.add(label)
        btn.setProperty("tested", True)
        btn.style().unpolish(btn)
        btn.style().polish(btn)
        self._refresh_status()

    def _refresh_status(self) -> None:
        total = len(self._keys)
        done = len(self._pressed)
        self._status.setText(f"Đã bấm đúng {done}/{total} phím. Còn {total - done} phím chưa sáng.")
        if done >= total:
            self._status.setText(f"Đã bấm đủ {total}/{total} phím. Bàn phím hoạt động tốt!")

    def showEvent(self, e) -> None:  # noqa: N802
        # Mở tab là nhận focus luôn, tránh phím bấm bị thanh tab / widget khác nuốt mất
        super().showEvent(e)
        QTimer.singleShot(0, self.setFocus)

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self.setFocus()
        super().mousePressEvent(e)

    def event(self, e) -> bool:  # noqa: N802
        # Tab bị Qt dùng để chuyển focus trước khi tới keyPressEvent -> phải chặn ở đây
        from PyQt6.QtCore import QEvent

        if e.type() == QEvent.Type.KeyPress:
            if e.key() == Qt.Key.Key_Tab and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self._mark("Tab")
                return True  # nuốt phím, không chuyển focus
            if e.key() == Qt.Key.Key_Backtab:  # Shift+Tab
                self._mark("Tab")
                return True
            if e.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Return, Qt.Key.Key_Escape):
                name = {Qt.Key.Key_Backspace: "Backspace", Qt.Key.Key_Return: "Enter", Qt.Key.Key_Escape: "Esc"}[e.key()]
                self._mark(name)
                return True
        return super().event(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        code = e.key()
        for name in KEY_ROWS_flat():
            if KEY_TO_QT.get(name) == code and code is not None:
                self._mark(name)
                break
        super().keyPressEvent(e)

    def reset(self) -> None:
        self._pressed.clear()
        for b in self._keys.values():
            b.setProperty("tested", False)
            b.style().unpolish(b)
            b.style().polish(b)
        self._result.reset()
        self._refresh_status()

    def summary(self) -> tuple[str, str]:
        total = len(self._keys)
        done = len(self._pressed)
        missing = [n for n in self._keys if n not in self._pressed]
        note = f"Đã bấm {done}/{total} phím."
        if missing:
            note += f" Phím chưa sáng: {', '.join(missing[:12])}{'...' if len(missing) > 12 else ''}."
        return (("Đạt" if done == total else None) or "", note)


def KEY_ROWS_flat() -> list[str]:
    out: list[str] = []
    for r in KEY_ROWS:
        out.extend(r)
    return out


# ------------------------------------------------------------------ chuột
class MouseTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test chuột / touchpad"))
        lay.addWidget(Hint("Di chuột quanh vùng trắng bên dưới, bấm thử nút trái, nút phải, nút giữa và cuộn bánh xe. Thanh ghi lại từng thao tác đã nhận được."))
        self._pad = _MousePad(self)
        self._pad.log.connect(self._on_log)
        lay.addWidget(self._pad, 1)
        self._status = QLabel("Chưa nhận thao tác nào. Hãy di chuột + click trong vùng trên.")
        self._status.setStyleSheet("font-size:16px; font-weight:700;")
        lay.addWidget(self._status)
        self._seen: set[str] = set()
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)

    def _on_log(self, msg: str) -> None:
        self._pad.set_status(msg)
        kind = msg.split(":")[0].strip().lower()
        self._seen.add(kind)
        need = {"nút trái", "nút phải", "nút giữa", "cuộn"}
        got = need & self._seen
        self._status.setText(f"Đã nhận: {', '.join(sorted(got)) or '—'} ({len(got)}/{len(need)} thao tác cần thiết)")

    def reset(self) -> None:
        self._seen.clear()
        self._pad.reset()
        self._status.setText("Chưa nhận thao tác nào. Hãy di chuột + click trong vùng trên.")
        self._result.reset()

    def summary(self) -> tuple[str, str]:
        note = "Đã nhận các thao tác: " + (", ".join(sorted(self._seen)) or "chưa có")
        return ("", note)


class _MousePad(QWidget):
    log = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self._trail: list[tuple[int, int]] = []
        self._status_txt = "Di chuột vào đây để test"
        self._clicks: list[tuple[int, int, QColor]] = []
        self.setMinimumHeight(260)

    def reset(self) -> None:
        self._trail.clear()
        self._clicks.clear()
        self._status_txt = "Di chuột vào đây để test"
        self.update()

    def set_status(self, txt: str) -> None:
        self._status_txt = txt
        self.update()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self._trail.append((int(e.position().x()), int(e.position().y())))
        if len(self._trail) > 400:
            self._trail.pop(0)
        self.update()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        btn = e.button()
        if btn == Qt.MouseButton.LeftButton:
            label, color = "Nút trái", QColor("#16a34a")
        elif btn == Qt.MouseButton.RightButton:
            label, color = "Nút phải", QColor("#d97706")
        elif btn == Qt.MouseButton.MiddleButton:
            label, color = "Nút giữa", QColor("#7c3aed")
        else:
            label, color = "Nút khác", QColor("#64748b")
        self._clicks.append((int(e.position().x()), int(e.position().y()), color))
        self.log.emit(f"{label}: vị trí {e.position().x():.0f},{e.position().y():.0f}")
        super().mousePressEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        d = e.angleDelta().y()
        if d != 0:
            self.log.emit(f"Cuộn {'lên' if d > 0 else 'xuống'}")
        super().wheelEvent(e)

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#ffffff"))
        p.setPen(QPen(QColor("#cbd5e1"), 1))
        grid = 28
        for x in range(0, self.width(), grid):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), grid):
            p.drawLine(0, y, self.width(), y)
        p.setPen(QPen(QColor("#0ea5e9"), 2))
        for a, b in zip(self._trail, self._trail[1:]):
            p.drawLine(a[0], a[1], b[0], b[1])
        for x, y, c in self._clicks:
            p.setBrush(c)
            p.setPen(c)
            p.drawEllipse(x - 9, y - 9, 18, 18)
        p.setPen(QColor("#0f172a"))
        f = p.font()
        f.setPointSize(12)
        f.setBold(True)
        p.setFont(f)
        p.drawText(14, 24, self._status_txt)
        p.end()
