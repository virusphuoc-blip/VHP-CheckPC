"""Hộp thoại Test RAM nâng cao.

Hai phần:
1. Test RAM đang dùng (trong Windows): ghi/đọc nhiều mẫu trên vùng RAM trống,
   chạy nền nên không đơ giao diện, dừng được bất cứ lúc nào.
2. Test RAM lỗi ngoài Windows: Windows Memory Diagnostic (mdsched) hoặc
   MemTest86 ghi ra USB/thẻ nhớ - kiểm tra được toàn bộ RAM kể cả vùng
   Windows đang chiếm.
"""
from __future__ import annotations

import threading
import webbrowser

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core import ramtest as R
from ui.widgets import Card, Hint, SectionTitle, run_async

MUC_COLOR = {"tot": "#16a34a", "canh_bao": "#d97706", "xau": "#dc2626", "khong_ro": "#64748b"}


def _gb(n: float) -> str:
    return f"{n / 1024 ** 3:.1f} GB"


class RamTestDialog(QDialog):
    progress = pyqtSignal(int, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Test RAM nâng cao")
        self.setMinimumSize(940, 760)
        self.final_result: dict | None = None
        self._stop = threading.Event()
        self._running = False
        self._worker = None
        self.progress.connect(self._on_progress)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(12)
        lay.addWidget(SectionTitle("Test RAM nâng cao"))

        # ------------------------------------------------ 1) test RAM đang dùng
        card = Card()
        c = card.layout()
        c.addWidget(QLabel("<b>Test RAM đang dùng (ngay trong Windows)</b>"))
        info = R.available_ram()
        self._ram_info = QLabel(
            f"Tổng RAM: {_gb(info['tong'])} • Đang dùng: {_gb(info['da_dung'])} ({info['pct_da_dung']:.0f}%) "
            f"• Còn trống: {_gb(info['trong'])}"
        )
        self._ram_info.setStyleSheet("font-size:15px; color:#0369a1; font-weight:600;")
        c.addWidget(self._ram_info)
        c.addWidget(Hint(
            "Ghi/đọc nhiều mẫu dữ liệu trên vùng RAM trống rồi so khớp từng byte: mẫu hằng, checkerboard, "
            "walking-1, địa chỉ, ngẫu nhiên. Lỗi bit sẽ hiện đúng địa chỉ. Nên đóng bớt ứng dụng nặng trước khi test."
        ))
        row = QHBoxLayout()
        self._size_combo = QComboBox()
        for label, mb in (("256 MB", 256), ("512 MB", 512), ("1 GB", 1024), ("2 GB", 2048),
                          ("4 GB", 4096), ("8 GB", 8192), ("Tối đa (90% RAM trống)", None)):
            self._size_combo.addItem(label, mb)
        self._passes_combo = QComboBox()
        for label, n in (("1 lượt", 1), ("2 lượt", 2), ("3 lượt", 3), ("5 lượt", 5)):
            self._passes_combo.addItem(label, n)
        self._start_btn = QPushButton("Bắt đầu test")
        self._start_btn.clicked.connect(self._start)
        self._stop_btn = QPushButton("Dừng")
        self._stop_btn.setObjectName("danger")
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(self._stop_test)
        row.addWidget(QLabel("Dung lượng:"))
        row.addWidget(self._size_combo)
        row.addWidget(QLabel("Số lượt:"))
        row.addWidget(self._passes_combo)
        row.addWidget(self._start_btn)
        row.addWidget(self._stop_btn)
        row.addStretch(1)
        c.addLayout(row)
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        c.addWidget(self._progress)
        self._status = QLabel("Chưa chạy.")
        self._status.setStyleSheet("font-size:14px; color:#475569;")
        self._status.setWordWrap(True)
        c.addWidget(self._status)
        self._result_lbl = QLabel("")
        self._result_lbl.setWordWrap(True)
        self._result_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        c.addWidget(self._result_lbl)
        self._errors = QListWidget()
        self._errors.setMinimumHeight(110)
        c.addWidget(self._errors)
        lay.addWidget(card)

        # ------------------------------------------------ 2) test lỗi ngoài Windows
        card2 = Card()
        c2 = card2.layout()
        c2.addWidget(QLabel("<b>Test RAM lỗi thông qua công cụ ngoài (USB / thẻ nhớ boot)</b>"))
        c2.addWidget(Hint(
            "Test trong Windows không chạm tới được vùng RAM mà Windows đang dùng. Muốn kiểm tra TOÀN BỘ RAM "
            "(chẩn đoán chắc chắn thanh RAM hỏng) hãy chạy một công cụ khởi động ngoài Windows:"
        ))
        row2 = QHBoxLayout()
        self._mdsched_btn = QPushButton("Mở Windows Memory Diagnostic")
        self._mdsched_btn.clicked.connect(self._open_mdsched)
        self._read_btn = QPushButton("Đọc kết quả đã chạy")
        self._read_btn.setObjectName("secondary")
        self._read_btn.clicked.connect(self._read_memdiag)
        row2.addWidget(self._mdsched_btn)
        row2.addWidget(self._read_btn)
        row2.addStretch(1)
        c2.addLayout(row2)
        self._mdsched_note = QLabel("")
        self._mdsched_note.setWordWrap(True)
        self._mdsched_note.setStyleSheet("font-size:13.5px; color:#475569;")
        c2.addWidget(self._mdsched_note)
        self._memdiag_list = QListWidget()
        self._memdiag_list.setMinimumHeight(90)
        c2.addWidget(self._memdiag_list)

        c2.addWidget(QLabel("<b>MemTest86 từ USB / thẻ nhớ (khuyến nghị khi nghi RAM hỏng):</b>"))
        usb_row = QHBoxLayout()
        self._usb_btn = QPushButton("Quét USB / thẻ nhớ")
        self._usb_btn.setObjectName("secondary")
        self._usb_btn.clicked.connect(self._scan_usb)
        self._site_btn = QPushButton("Mở trang tải MemTest86")
        self._site_btn.setObjectName("secondary")
        self._site_btn.clicked.connect(lambda: webbrowser.open("https://www.memtest86.com/download.htm"))
        usb_row.addWidget(self._usb_btn)
        usb_row.addWidget(self._site_btn)
        usb_row.addStretch(1)
        c2.addLayout(usb_row)
        self._usb_list = QListWidget()
        self._usb_list.setMinimumHeight(60)
        c2.addWidget(self._usb_list)
        c2.addWidget(Hint(
            "Cách làm: 1) Tải MemTest86 (bản Free) ở trang trên.  2) Cắm USB/thẻ nhớ (dữ liệu sẽ bị xóa).  "
            "3) Chạy imageUSB đi kèm để ghi ra USB.  4) Khởi động máy từ USB (phím F12/F11/Esc khi bật máy) "
            "và để MemTest86 chạy ít nhất 2 vòng - nó test toàn bộ RAM kể cả vùng Windows đang dùng."
        ))
        lay.addWidget(card2)
        lay.addStretch(1)
        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton("Đóng")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        lay.addLayout(close_row)

        self._scan_usb()

    # ================================================ test trong Windows
    def _start(self) -> None:
        if self._running:
            return
        size_mb = self._size_combo.currentData()
        if size_mb is None:
            size_mb = int(R.available_ram()["trong"] * 0.9 / 1024 / 1024)
        passes = self._passes_combo.currentData() or 2
        self._stop.clear()
        self._running = True
        self._start_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._size_combo.setEnabled(False)
        self._passes_combo.setEnabled(False)
        self._progress.setValue(0)
        self._errors.clear()
        self._result_lbl.setText("")
        self._status.setText(f"Đang test {size_mb} MB × {passes} lượt... máy có thể hơi chậm.")

        def job() -> dict:
            return R.ram_test_advanced(size_mb, passes, stop=self._stop,
                                       on_progress=lambda pct, label: self.progress.emit(pct, label))

        self._worker = run_async(self, job, self._done, self._fail)

    def _stop_test(self) -> None:
        self._stop.set()
        self._stop_btn.setEnabled(False)
        self._status.setText("Đang dừng...")

    def _on_progress(self, pct: int, label: str) -> None:
        self._progress.setValue(pct)
        self._progress.setFormat(f"{pct}% - {label}")

    def _done(self, res: dict) -> None:
        self._running = False
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._size_combo.setEnabled(True)
        self._passes_combo.setEnabled(True)
        if res.get("muc") != "khong_ro":
            self._progress.setValue(100)
            self._progress.setFormat("100% - xong")
        self._status.setText(f"Đã test {res.get('mb', 0)} MB × {res.get('passes')} lượt.")
        self._result_lbl.setText(res.get("ket_luan", ""))
        self._result_lbl.setStyleSheet(
            f"font-size:15px; font-weight:700; color:{MUC_COLOR.get(res.get('muc'), '#0f172a')};"
        )
        for e in res.get("chi_tiet_loi", []):
            self._errors.addItem(
                f"✗ {e['thuat_toan']} (lượt {e['luot']}) tại {e['dia_chi']}: "
                f"mong đợi {e['mong_doi']}, đọc được {e['doc_duoc']}"
            )
        self.final_result = res

    def _fail(self, err: str) -> None:
        self._running = False
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._size_combo.setEnabled(True)
        self._passes_combo.setEnabled(True)
        self._status.setText(f"Lỗi khi chạy test: {err}")

    # ================================================ công cụ ngoài
    def _open_mdsched(self) -> None:
        self._mdsched_note.setText(R.launch_windows_memory_diagnostic())

    def _read_memdiag(self) -> None:
        self._memdiag_list.clear()
        self._memdiag_list.addItem("Đang đọc Event Log...")
        self._read_btn.setEnabled(False)

        def done(rows: list[dict]) -> None:
            self._read_btn.setEnabled(True)
            self._memdiag_list.clear()
            if not rows:
                self._memdiag_list.addItem(
                    "Chưa có kết quả Memory Diagnostic. Chạy nó trước, máy sẽ test RAM khi khởi động lại, "
                    "rồi mở lại ứng dụng này để đọc kết quả."
                )
                return
            for r in rows:
                self._memdiag_list.addItem(
                    f"[{r.get('ThoiGian', '?')}] mã {r.get('MaSuKien', '?')}: {r.get('KetQua', '')}"
                )

        def fail(err: str) -> None:
            self._read_btn.setEnabled(True)
            self._memdiag_list.clear()
            self._memdiag_list.addItem(f"Không đọc được kết quả: {err}")

        run_async(self, R.read_memory_diagnostic_results, done, fail)

    def _scan_usb(self) -> None:
        self._usb_list.clear()
        drives = R.list_removable_drives()
        if not drives:
            self._usb_list.addItem("Không thấy USB / thẻ nhớ nào đang cắm.")
            return
        for d in drives:
            self._usb_list.addItem(
                f"• {d['o']} ({d['he']}) - {_gb(d['dung_luong'])}, còn trống {_gb(d['trong'])}"
            )

    # ================================================ đóng
    def _stop_and_wait(self) -> None:
        if self._running:
            self._stop.set()
            if self._worker is not None:
                self._worker.wait(5000)

    def accept(self) -> None:
        self._stop_and_wait()
        super().accept()

    def reject(self) -> None:
        self._stop_and_wait()
        super().reject()

    def closeEvent(self, e) -> None:  # noqa: N802
        self._stop_and_wait()
        super().closeEvent(e)
