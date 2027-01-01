"""Hộp thoại sao lưu / khôi phục driver thiết bị.

Sao lưu: xuất toàn bộ driver OEM ra thư mục (qua DISM).
Khôi phục: cài lại driver từ thư mục đã sao lưu (qua pnputil).

Cả hai đều cần quyền Admin.
"""
from __future__ import annotations

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core import driverbackup as D
from ui.widgets import Card, Hint, run_async


class DriverDialog(QDialog):
    log_signal = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sao lưu / Khôi phục driver")
        self.setMinimumSize(900, 680)
        self._running = False
        self.log_signal.connect(self._append_log)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = QLabel("Sao lưu / Khôi phục driver")
        title.setStyleSheet("font-size:22px; font-weight:800;")
        lay.addWidget(title)

        admin = D.is_admin()
        hint_text = (
            "Sao lưu toàn bộ driver (OEM) ra thư mục để cài lại sau khi cài Windows mới.\n"
            "Khôi phục: chọn thư mục đã sao lưu để cài lại tất cả driver cùng lúc."
        )
        if not admin:
            hint_text += "\n\n⚠ Cần quyền Admin. Bấm nút \"Chạy lại với quyền Admin\" ở góc trên."
        hint = Hint(hint_text)
        hint.setWordWrap(True)
        lay.addWidget(hint)

        # ----- info card
        card_info = Card()
        ci = card_info.layout()
        self._lbl_count = QLabel("Đang đếm driver...")
        self._lbl_count.setStyleSheet("font-size:15px; font-weight:600;")
        ci.addWidget(self._lbl_count)
        self._driver_list = QTextEdit()
        self._driver_list.setReadOnly(True)
        self._driver_list.setMaximumHeight(180)
        self._driver_list.setStyleSheet("font-family:Consolas,monospace; font-size:12px;")
        ci.addWidget(self._driver_list)
        lay.addWidget(card_info)

        # ----- buttons
        card_btn = Card()
        cb = card_btn.layout()
        row = QHBoxLayout()
        self._backup_btn = QPushButton("📂 Sao lưu driver")
        self._backup_btn.clicked.connect(self._do_backup)
        self._restore_btn = QPushButton("♻ Khôi phục driver")
        self._restore_btn.clicked.connect(self._do_restore)
        self._refresh_btn = QPushButton("🔄 Làm mới danh sách")
        self._refresh_btn.setObjectName("secondary")
        self._refresh_btn.clicked.connect(self._load_drivers)
        for b in (self._backup_btn, self._restore_btn, self._refresh_btn):
            row.addWidget(b)
        row.addStretch(1)
        cb.addLayout(row)
        if not admin:
            for b in (self._backup_btn, self._restore_btn):
                b.setEnabled(False)
        self._progress = QProgressBar()
        self._progress.setVisible(False)
        cb.addWidget(self._progress)
        self._status = QLabel("")
        self._status.setStyleSheet("font-size:14px; font-weight:600;")
        cb.addWidget(self._status)
        lay.addWidget(card_btn)

        # ----- log
        lay.addWidget(QLabel("<b>Nhật ký:</b>"))
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setStyleSheet("font-family:Consolas,monospace; font-size:12px; background:#0f172a; color:#e2e8f0;")
        lay.addWidget(self._log, 1)

        self._load_drivers()

    def _append_log(self, text: str) -> None:
        self._log.append(text)

    def _set_running(self, on: bool) -> None:
        self._running = on
        for b in (self._backup_btn, self._restore_btn, self._refresh_btn):
            b.setEnabled(not on)
        self._progress.setVisible(on)
        if on:
            self._progress.setRange(0, 0)

    def _load_drivers(self) -> None:
        self._lbl_count.setText("Đang đếm driver...")
        self._driver_list.clear()

        def job():
            return D.list_drivers()

        def done(drivers):
            self._lbl_count.setText(f"Tìm thấy {len(drivers)} driver bên thứ 3 (OEM)")
            lines = []
            for d in drivers[:200]:
                name = d.get("published_name", "?")
                orig = d.get("original_name", "")
                prov = d.get("provider_name", "?")
                cls = d.get("class_name", "")
                lines.append(f"  {name:<20} {prov:<25} {cls}")
            if len(drivers) > 200:
                lines.append(f"  ... và {len(drivers) - 200} driver khác")
            self._driver_list.setPlainText("\n".join(lines) if lines else "(không có driver OEM)")

        def fail(err):
            self._lbl_count.setText(f"Lỗi đọc danh sách: {err}")

        run_async(self, job, done, fail)

    def _do_backup(self) -> None:
        if self._running:
            return
        default_dir = os.path.join(os.path.expanduser("~"), "Desktop", "VHP-DriverBackup")
        dest = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu driver", default_dir)
        if not dest:
            return
        self._set_running(True)
        self._log.clear()
        self._status.setText(f"Đang sao lưu driver ra: {dest}")
        self._append_log(f"=== Bắt đầu sao lưu driver ra: {dest} ===")

        def on_line(line: str):
            self.log_signal.emit(line)

        def job():
            return D.backup_drivers(dest, on_line=on_line)

        def done(res):
            self._set_running(False)
            if res["ok"]:
                self._status.setText(f"✅ Sao lưu xong: {res['count']} driver -> {dest}")
                self._append_log(f"\n=== Sao lưu xong: {res['count']} driver ===")
                QMessageBox.information(self, "Sao lưu xong",
                                        f"Đã sao lưu {res['count']} driver ra:\n{dest}")
            else:
                self._status.setText(f"❌ Lỗi: {res['error'][:100]}")
                self._append_log(f"\n=== Lỗi: {res['error']} ===")

        def fail(err):
            self._set_running(False)
            self._status.setText(f"Lỗi: {err}")

        run_async(self, job, done, fail)

    def _do_restore(self) -> None:
        if self._running:
            return
        src = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa driver đã sao lưu", "")
        if not src:
            return
        inf_count = sum(1 for _ in _walk_inf(src))
        if inf_count == 0:
            QMessageBox.warning(self, "Không có driver",
                                f"Không tìm thấy file .inf nào trong thư mục:\n{src}")
            return
        ok = QMessageBox.question(
            self, "Xác nhận khôi phục",
            f"Tìm thấy {inf_count} file driver (.inf) trong:\n{src}\n\n"
            "Windows sẽ cài tất cả driver này. Quá trình có thể mất vài phút.\n"
            "Có thể cần khởi động lại máy sau khi cài xong.\n\nTiếp tục?",
        )
        if ok != QMessageBox.StandardButton.Yes:
            return
        self._set_running(True)
        self._log.clear()
        self._status.setText(f"Đang khôi phục driver từ: {src}")
        self._append_log(f"=== Bắt đầu khôi phục driver từ: {src} ({inf_count} file .inf) ===")

        def on_line(line: str):
            self.log_signal.emit(line)

        def job():
            return D.restore_drivers(src, on_line=on_line)

        def done(res):
            self._set_running(False)
            if res["ok"]:
                self._status.setText(f"✅ Khôi phục xong: {res['installed']} driver")
                self._append_log(f"\n=== Khôi phục xong ===")
                QMessageBox.information(self, "Khôi phục xong",
                                        f"Đã cài driver từ:\n{src}\n\n"
                                        "Nên khởi động lại máy để hoàn tất.")
            else:
                self._status.setText(f"❌ Lỗi: {res['error'][:100]}")
                self._append_log(f"\n=== Lỗi: {res['error']} ===")

        def fail(err):
            self._set_running(False)
            self._status.setText(f"Lỗi: {err}")

        run_async(self, job, done, fail)


def _walk_inf(folder: str):
    """Generator: tìm tất cả file .inf trong folder và thư mục con."""
    import os

    for root, _dirs, files in os.walk(folder):
        for f in files:
            if f.lower().endswith(".inf"):
                yield f
