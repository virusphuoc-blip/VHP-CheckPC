"""Tab Stress test + Benchmark với biểu đồ nhiệt độ/xung nhịp và nút dừng khẩn cấp."""
from __future__ import annotations

import threading

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core import bench as B
from ui.widgets import Card, Hint, SectionTitle, run_async


class _Chart(QWidget):
    """Biểu đồ đơn giản: nhiệt độ (°C) + xung nhịp (GHz) theo giây."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._temps: list[float] = []
        self._freqs: list[float] = []
        self.setMinimumHeight(180)

    def add_point(self, temp: float | None, freq: float | None) -> None:
        if temp is not None:
            self._temps.append(temp)
        if freq is not None:
            self._freqs.append(freq)
        self.update()

    def reset(self) -> None:
        self._temps.clear()
        self._freqs.clear()
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#ffffff"))
        p.setPen(QPen(QColor("#e2e8f0"), 1))
        for i in range(1, 5):
            p.drawLine(0, h * i // 5, w, h * i // 5)
        max_t = max(self._temps) if self._temps else 100
        max_f = max(self._freqs) if self._freqs else 5
        if len(self._temps) > 1:
            p.setPen(QPen(QColor("#dc2626"), 2))
            pts = []
            for i, t in enumerate(self._temps):
                x = int(i / max(len(self._temps) - 1, 1) * (w - 20)) + 10
                y = int(h - 20 - (t / max(max_t * 1.2, 100)) * (h - 40))
                pts.append((x, y))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(*a, *b)
            p.setPen(QColor("#dc2626"))
            p.drawText(8, 16, f"Nhiệt độ tối đa {max_t:.0f}°C (đỏ)")
        if len(self._freqs) > 1:
            p.setPen(QPen(QColor("#0ea5e9"), 2))
            pts = []
            for i, f in enumerate(self._freqs):
                x = int(i / max(len(self._freqs) - 1, 1) * (w - 20)) + 10
                y = int(h - 20 - (f / max(max_f * 1.2, 1)) * (h - 40))
                pts.append((x, y))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(*a, *b)
            p.setPen(QColor("#0369a1"))
            p.drawText(8, 34, f"Xung nhịp tối đa {max_f:.2f} GHz (xanh)")
        if not self._temps and not self._freqs:
            p.setPen(QColor("#94a3b8"))
            p.drawText(12, h // 2, "Biểu đồ sẽ hiện khi chạy CPU stress...")
        p.end()


class BenchTab(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stop = threading.Event()
        self._running = False
        self.results: dict[str, dict] = {}
        self._on_result = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(SectionTitle("Stress test + Benchmark"))
        lay.addWidget(Hint("Trước khi test: cắm sạc, kê máy thoáng mát, đóng bớt ứng dụng nặng. Máy nóng lên và quạt kêu to là bình thường. CPU stress tự dừng nếu quá 95°C."))

        # ----- CPU
        card = Card()
        c_lay = card.layout()
        c_lay.addWidget(QLabel("<b>CPU stress (60 giây, full nhân)</b>"))
        row = QHBoxLayout()
        self._cpu_btn = QPushButton("Chạy CPU stress")
        self._cpu_btn.clicked.connect(self._run_cpu)
        self._stop_btn = QPushButton("Dừng khẩn cấp")
        self._stop_btn.setObjectName("danger")
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(self._emergency_stop)
        row.addWidget(self._cpu_btn)
        row.addWidget(self._stop_btn)
        row.addStretch(1)
        c_lay.addLayout(row)
        self._chart = _Chart()
        c_lay.addWidget(self._chart)
        self._cpu_status = QLabel("Chưa chạy.")
        self._cpu_status.setStyleSheet("font-size:14px; font-weight:600;")
        self._cpu_status.setWordWrap(True)
        c_lay.addWidget(self._cpu_status)
        lay.addWidget(card)

        # ----- các test khác
        card2 = Card()
        c2 = card2.layout()
        c2.addWidget(QLabel("<b>Các bài benchmark khác</b>"))
        row2 = QHBoxLayout()
        self._ram_btn = QPushButton("Test RAM nâng cao")
        self._ram_btn.clicked.connect(self._open_ram_dialog)
        self._disk_btn = QPushButton("Ổ cứng benchmark")
        self._disk_btn.clicked.connect(self._run_disk)
        self._gpu_btn = QPushButton("GPU Stress & Benchmark")
        self._gpu_btn.clicked.connect(self._open_gpu_studio)
        self._net_btn = QPushButton("Mạng (ping + tốc độ)")
        self._net_btn.setObjectName("secondary")
        self._net_btn.clicked.connect(self._run_net)
        self._driver_btn = QPushButton("Sao lưu driver")
        self._driver_btn.setObjectName("secondary")
        self._driver_btn.clicked.connect(self._open_driver_dialog)
        for b in (self._ram_btn, self._disk_btn, self._gpu_btn, self._net_btn, self._driver_btn):
            row2.addWidget(b)
        row2.addStretch(1)
        c2.addLayout(row2)
        self._other_status = QLabel("Chưa chạy.")
        self._other_status.setStyleSheet("font-size:14px;")
        self._other_status.setWordWrap(True)
        c2.addWidget(self._other_status)
        lay.addWidget(card2)
        lay.addStretch(1)

    # ---------- helpers
    def set_result_listener(self, fn) -> None:
        self._on_result = fn

    def _busy(self, on: bool) -> None:
        self._running = on
        for b in (self._cpu_btn, self._ram_btn, self._disk_btn, self._gpu_btn, self._net_btn, self._driver_btn):
            b.setEnabled(not on)
        self._stop_btn.setEnabled(on)

    def _emergency_stop(self) -> None:
        self._stop.set()
        self._cpu_status.setText("Đã bấm dừng khẩn cấp, đang dừng...")

    def _record(self, name: str, res: dict) -> None:
        self.results[name] = res
        if self._on_result:
            self._on_result(name, res)

    # ---------- CPU stress
    def _run_cpu(self) -> None:
        if self._running:
            return
        ok = QMessageBox.question(
            self, "Cảnh báo an toàn",
            "CPU stress sẽ chạy 100% tất cả nhân trong 60 giây làm máy nóng lên.\n\n"
            "- Cắm sạc trước khi test\n- Để máy thoáng mát\n- Quạt kêu to là bình thường\n\n"
            "Tiếp tục?",
        )
        if ok != QMessageBox.StandardButton.Yes:
            return
        self._stop.clear()
        self._chart.reset()
        self._busy(True)
        self._cpu_status.setText("Đang chạy CPU stress...")

        def sample(s: dict) -> None:
            QTimer.singleShot(0, lambda: self._chart.add_point(s.get("nhiet_do"), s.get("xung_ghz")))

        def job() -> dict:
            return B.cpu_stress(seconds=60, on_sample=sample, stop=self._stop)

        def done(res: dict) -> None:
            self._busy(False)
            self._cpu_status.setText(res.get("ket_luan", ""))
            self._record("CPU stress", res)

        def fail(err: str) -> None:
            self._busy(False)
            self._cpu_status.setText(f"Lỗi: {err}")

        run_async(self, job, done, fail)

    # ---------- RAM
    def _open_ram_dialog(self) -> None:
        if self._running:
            return
        from ui.ram_test_dialog import RamTestDialog

        dlg = RamTestDialog(self)
        dlg.exec()
        if dlg.final_result:
            res = dlg.final_result
            self._other_status.setText(res.get("ket_luan", ""))
            self._record("RAM nâng cao", res)

    # ---------- disk
    def _run_disk(self) -> None:
        if self._running:
            return
        self._stop.clear()
        self._busy(True)
        self._other_status.setText("Đang benchmark ổ cứng (128 MB, file tạm tự xóa)...")
        run_async(
            self,
            lambda: B.disk_bench(size_mb=128, stop=self._stop),
            lambda res: (self._busy(False), self._other_status.setText(res["ket_luan"]), self._record("Ổ cứng benchmark", res)),
            lambda err: (self._busy(False), self._other_status.setText(f"Lỗi: {err}")),
        )

    # ---------- GPU
    def _open_gpu_studio(self) -> None:
        if self._running:
            return
        from ui.gpu_test_dialog import GpuTestDialog

        dlg = GpuTestDialog(self)
        dlg.exec()
        if dlg.final_result:
            res = dlg.final_result
            res.setdefault("ket_luan", res.get("summary", ""))
            self._other_status.setText(res["ket_luan"])
            self._record("GPU Stress / Benchmark", res)

    # ---------- network
    def _run_net(self) -> None:
        if self._running:
            return
        ok = QMessageBox.question(self, "Cần internet", "Bài test mạng cần kết nối internet để đo tốc độ tải xuống. Tiếp tục?")
        if ok != QMessageBox.StandardButton.Yes:
            return
        self._busy(True)
        self._other_status.setText("Đang đo ping + tốc độ mạng...")
        run_async(
            self,
            lambda: B.network_test(),
            lambda res: (self._busy(False), self._other_status.setText(res["ket_luan"]), self._record("Mạng", res)),
            lambda err: (self._busy(False), self._other_status.setText(f"Lỗi: {err}")),
        )

    # ---------- driver backup
    def _open_driver_dialog(self) -> None:
        if self._running:
            return
        from ui.driver_dialog import DriverDialog

        dlg = DriverDialog(self)
        dlg.exec()
