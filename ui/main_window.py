"""Cửa sổ chính VHP CheckPC: sidebar điều hướng, quét tổng quan, sức khỏe, test, benchmark, báo cáo."""
from __future__ import annotations

import os
import sys

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.events import get_crash_history
from core.health import build_health
from core.report import FOOTER, build_short_summary, save_reports
from core.smart import get_smart_summary, is_admin
from core.sysinfo import collect_overview
from ui.bench_tab import BenchTab
from ui.hwtestpages import AudioTestPage, CameraTestPage, ChargingTestPage, NetworkTestPage, PortsTestPage, UsbTestPage
from ui.style import MUC_COLOR, logo_path
from ui.testpages import KeyboardTestPage, MouseTestPage, ScreenTestPage
from ui.widgets import Badge, Card, KeyValue, MutedLabel, SectionTitle, run_async

APP_TITLE = "VHP CheckPC — Kiểm tra máy tính cũ"

TEST_SEQUENCE_QUICK = ["screen", "keyboard", "mouse", "audio", "usb"]
TEST_SEQUENCE_FULL = ["screen", "keyboard", "mouse", "audio", "usb", "camera", "network", "charging", "ports"]

TEST_NAMES = {
    "screen": "Màn hình",
    "keyboard": "Bàn phím",
    "mouse": "Chuột / touchpad",
    "audio": "Loa + micro",
    "usb": "Cổng USB",
    "camera": "Camera",
    "network": "Wi-Fi + Bluetooth",
    "charging": "Sạc + pin",
    "ports": "Cổng hình ảnh / mạng",
}

# các phần chạy song song khi quét (hiện tiến trình ở trang Sức khỏe)
SCAN_PART_NAMES = {"overview": "thông tin máy", "smart": "SMART ổ cứng", "events": "lịch sử lỗi"}
SCAN_WATCHDOG_MS = 120_000


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 860)
        icon = logo_path()
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))

        self.overview: dict | None = None
        self.smart_disks: list[dict] = []
        self.crash_hist: dict = {}
        self.health: dict | None = None
        self.manual_tests: dict[str, dict] = {}
        self.benchmarks: dict[str, dict] = {}
        self._seq: list[str] = []
        self._seq_idx = -1
        self._seq_mode = ""
        self._scan_parts: dict[str, str] = {}
        self._scan_notes: dict[str, str] = {}
        self._scan_watchdog: QTimer | None = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 8)
        root.setSpacing(12)

        # ---------------- header
        header = QHBoxLayout()
        logo_lbl = QLabel()
        if os.path.exists(icon):
            pix = QPixmap(icon).scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            logo_lbl.setPixmap(pix)
        header.addWidget(logo_lbl)
        title_box = QVBoxLayout()
        t = QLabel("VHP CheckPC")
        t.setStyleSheet("font-size:26px; font-weight:800;")
        s = QLabel("Kiểm tra máy tính / laptop cũ trước khi mua • Không gửi dữ liệu đi đâu")
        s.setObjectName("subtitle")
        title_box.addWidget(t)
        title_box.addWidget(s)
        header.addLayout(title_box)
        header.addStretch(1)
        if not is_admin():
            self.admin_btn = QPushButton("Chạy lại với quyền Admin")
            self.admin_btn.setObjectName("secondary")
            self.admin_btn.setToolTip("Cần Admin để đọc SMART sâu (bad sector, giờ chạy), nhiệt độ CPU, sao lưu/khôi phục driver")
            self.admin_btn.clicked.connect(self._relaunch_admin)
            header.addWidget(self.admin_btn)
        root.addLayout(header)

        # ---------------- body: sidebar + stack
        body = QHBoxLayout()
        body.setSpacing(14)
        side = QVBoxLayout()
        side.setSpacing(6)
        self._nav_btns: list[QPushButton] = []
        nav_items = ["Tổng quan", "Sức khỏe", "Test chức năng", "Stress / Benchmark", "Báo cáo"]
        for i, label in enumerate(nav_items):
            b = QPushButton(label)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, idx=i: self._go(idx))
            side.addWidget(b)
            self._nav_btns.append(b)
        side.addStretch(1)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(230)
        body.addWidget(side_w)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_overview_page())
        self.stack.addWidget(self._build_health_page())
        self.stack.addWidget(self._build_tests_page())
        self.bench_tab = BenchTab()
        self.bench_tab.set_result_listener(self._bench_result)
        self.stack.addWidget(self.bench_tab)
        self.stack.addWidget(self._build_report_page())
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

        # ---------------- footer
        foot = QLabel(FOOTER)
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        foot.setStyleSheet("color:#64748b; font-size:13px;")
        root.addWidget(foot)

        # ---------------- auto scan ngay khi mở
        QTimer.singleShot(150, self.scan)

    # ================================================== admin
    def _relaunch_admin(self) -> None:
        try:
            if getattr(sys, "frozen", False):
                exe = sys.executable
                args = ""
            else:
                exe = sys.executable
                args = f'"{os.path.abspath(sys.argv[0])}"'
            import ctypes

            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, os.getcwd(), 1)
            if ret > 32:
                QApplication.quit()
        except Exception as e:
            QMessageBox.warning(self, "Không chạy lại được", f"Không mở được bằng quyền Admin: {e}")

    # ================================================== navigation
    def _go(self, idx: int) -> None:
        for i, b in enumerate(self._nav_btns):
            b.setChecked(i == idx)
        if idx == 4:
            self._refresh_report()
        self.stack.setCurrentIndex(idx)

    # ================================================== page: tổng quan
    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self._scan_status = QLabel("Đang quét thông tin máy...")
        self._scan_status.setStyleSheet("font-size:15px; font-weight:600; color:#0369a1;")
        lay.addWidget(self._scan_status)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self._ov_grid = QVBoxLayout(inner)
        self._ov_grid.setSpacing(10)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        return page

    def scan(self) -> None:
        self._scan_status.setText("Đang quét thông tin máy... (thường dưới 10 giây)")
        self._rescan_btn.setEnabled(False)
        self._scan_parts = {k: "running" for k in SCAN_PART_NAMES}
        self._scan_notes = {}
        self._health_note.hide()
        self._health_progress.show()
        self._health_progress_detail.show()
        self._update_scan_progress()
        if self._scan_watchdog is not None:
            self._scan_watchdog.stop()
        self._scan_watchdog = QTimer(self)
        self._scan_watchdog.setSingleShot(True)
        self._scan_watchdog.timeout.connect(self._scan_watchdog_fired)
        self._scan_watchdog.start(SCAN_WATCHDOG_MS)

        def done_overview(data: dict) -> None:
            self.overview = data
            self._render_overview(data)
            self._scan_part_done("overview")

        def done_smart(disks: list[dict]) -> None:
            self.smart_disks = disks
            self._scan_part_done("smart")

        def done_crash(hist: dict) -> None:
            self.crash_hist = hist
            self._scan_part_done("events")

        def fail(part: str):
            def _fail(err: str) -> None:
                self._scan_status.setText(f"Lỗi khi quét: {err}")
                self._scan_part_done(part, err)
            return _fail

        # 3 worker song song: overview, SMART, event log
        self._w1 = run_async(self, collect_overview, done_overview, fail("overview"))
        self._w2 = run_async(self, get_smart_summary, done_smart, fail("smart"))
        self._w3 = run_async(self, get_crash_history, done_crash, fail("events"))

    def _scan_part_done(self, part: str, err: str = "") -> None:
        if part in self._scan_parts:
            self._scan_parts[part] = "error" if err else "done"
        if err:
            self._scan_notes[part] = err
        else:
            self._scan_notes.pop(part, None)
        self._update_scan_progress()
        self._maybe_build_health()

    def _update_scan_progress(self) -> None:
        if not self._scan_parts:
            return
        total = len(self._scan_parts)
        done = sum(1 for v in self._scan_parts.values() if v != "running")
        self._health_progress.setMaximum(total)
        self._health_progress.setValue(done)
        running = [SCAN_PART_NAMES[k] for k, v in self._scan_parts.items() if v == "running"]
        if running:
            self._health_progress_detail.setText(f"Đang đọc: {', '.join(running)}...")
        else:
            self._health_progress_detail.setText("")

    def _scan_watchdog_fired(self) -> None:
        stuck = [k for k, v in self._scan_parts.items() if v == "running"]
        if not stuck:
            return
        for k in stuck:
            self._scan_parts[k] = "timeout"
            self._scan_notes[k] = "quá lâu, đã bỏ qua"
        self._update_scan_progress()
        self._maybe_build_health()

    def _render_overview(self, ov: dict) -> None:
        self._scan_status.setText("Đã quét xong.")
        self._scan_status.setStyleSheet("font-size:15px; font-weight:600; color:#16a34a;")
        while self._ov_grid.count():
            item = self._ov_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        may, win, cpu, ram = ov["may"], ov["windows"], ov["cpu"], ov["ram"]
        mon, pin, net, periph = ov["man_hinh"], ov["pin"], ov["mang"], ov["ngoai_vi"]

        grid = QGridLayout()
        grid.setSpacing(10)
        cards: list[tuple[str, list[tuple[str, str]]]] = [
            ("Máy tính", [
                ("Tên máy", may.get("ten_may")), ("Hãng / Model", f"{may.get('hang')} {may.get('model')}"),
                ("Loại máy", may.get("loai_may")), ("Serial", may.get("serial")),
                ("Mainboard", f"{may.get('hang_mainboard', '')} {may.get('model_mainboard', '')}"),
                ("Chipset", may.get("chipset")), ("BIOS", f"{may.get('bios_version')} ({may.get('bios_date')})"),
            ]),
            ("Windows", [
                ("Hệ điều hành", win.get("ten")), ("Build", win.get("build")), ("Kiến trúc", win.get("arch")),
                ("Bản quyền", win.get("kich_hoat")), ("Kênh bản quyền", win.get("kenh_ban_quyen")),
                ("Key (5 số cuối)", win.get("key_cuoi") or "Không đọc được"), ("Hạn kích hoạt", win.get("het_han_ban_quyen")),
                ("Đánh giá bản quyền", win.get("ket_luan_ban_quyen") or "Không đọc được"),
                ("Ngày cài", win.get("ngay_cai")), ("Uptime", win.get("uptime")),
            ]),
            ("CPU", [
                ("Tên", cpu.get("ten")), ("Nhân / Luồng", f"{cpu.get('nhan')} / {cpu.get('luong')}"),
                ("Xung cơ bản", cpu.get("xung_co_ban")), ("Xung tối đa", cpu.get("xung_toi_da")),
                ("Đang dùng", cpu.get("su_dung")), ("Nhiệt độ", cpu.get("nhiet_do")),
            ]),
            ("RAM", [
                ("Tổng", ram.get("tong")), ("Đang dùng", ram.get("da_dung")),
                ("Khe cắm", ram.get("khe_trong")), ("Kênh", ram.get("kenh")),
            ] + [(f"Thanh {i + 1}", f"{s.get('dung_luong')} {s.get('loai')} {s.get('bus')} {s.get('hang')}") for i, s in enumerate(ram.get("khe", []))]),
            ("GPU", [(g.get("ten", "?"), f"VRAM {g.get('vram')} • driver {g.get('driver')} ({g.get('driver_date')})") for g in ov["gpu"]]),
            ("Ổ cứng", [(d.get("ten", "?"), f"{d.get('loai')} • {d.get('dung_luong')}" + (f" • firmware {d.get('firmware')}" if d.get("firmware") else "")) for d in ov["o_cung"]]),
            ("Màn hình", [
                ("Độ phân giải", mon.get("do_phan_giai")), ("Tần số quét", mon.get("tan_so")),
                ("Kích thước", mon.get("kich_thuoc")), ("Số màn hình", mon.get("so_man_hinh")),
            ]),
            ("Pin", [
                ("Dung lượng thiết kế", pin.get("thiet_ke")), ("Tối đa hiện tại", pin.get("toi_da_hien_tai")),
                ("Chai pin", pin.get("chai")), ("Chu kỳ sạc", pin.get("chu_ky")),
                ("Trạng thái", pin.get("trang_thai")), ("Còn lại", pin.get("con_lai")),
            ]),
            ("Mạng", [
                ("Đang kết nối", net.get("ket_noi")), ("Tốc độ link", net.get("link_speed")),
            ] + [(c.get("ten", "?"), f"MAC {c.get('mac')} • {c.get('toc_do')} • {c.get('ket_noi')}") for c in net.get("cards", [])]),
        ]
        for i, (title, rows) in enumerate(cards):
            c = Card()
            c.layout().addWidget(SectionTitle(title))
            for k, v in rows:
                c.layout().addWidget(KeyValue(k, v))
            grid.addWidget(c, i // 3, i % 3)
        wrap = QWidget()
        wrap.setLayout(grid)
        self._ov_grid.addWidget(wrap)

        # ngoại vi + driver lỗi
        c = Card()
        c.layout().addWidget(SectionTitle("Thiết bị ngoại vi đang cắm"))
        for k, v in periph.items():
            c.layout().addWidget(KeyValue(k, ", ".join(v)))
        drivers = ov.get("driver_loi", [])
        if drivers:
            c.layout().addWidget(SectionTitle("Driver thiếu / lỗi"))
            for d in drivers:
                c.layout().addWidget(KeyValue(d.get("ten"), f"{d.get('giai_thich')} (mã {d.get('ma_loi')})"))
        else:
            c.layout().addWidget(KeyValue("Driver", "Không có thiết bị lỗi"))
        self._ov_grid.addWidget(c)
        self._ov_grid.addStretch(1)

    # ================================================== page: sức khỏe
    def _build_health_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self._health_score = QLabel("Đang phân tích sức khỏe máy...")
        self._health_score.setStyleSheet("font-size:42px; font-weight:800;")
        self._health_conclusion = QLabel("")
        self._health_conclusion.setWordWrap(True)
        self._health_conclusion.setStyleSheet("font-size:17px; font-weight:600;")
        self._health_note = QLabel("")
        self._health_note.setWordWrap(True)
        self._health_note.setStyleSheet("font-size:14px; font-weight:600; color:#d97706;")
        self._health_note.hide()
        self._health_progress = QProgressBar()
        self._health_progress.setRange(0, len(SCAN_PART_NAMES))
        self._health_progress.setValue(0)
        self._health_progress.setFixedWidth(420)
        self._health_progress.setFormat("%v/%m phần")
        self._health_progress_detail = QLabel("")
        self._health_progress_detail.setStyleSheet("font-size:14px; color:#475569;")
        self._rescan_btn = QPushButton("Quét lại thông tin máy")
        self._rescan_btn.setObjectName("secondary")
        self._rescan_btn.setToolTip("Đọc lại cấu hình, SMART ổ cứng và lịch sử lỗi nếu lần quét trước bị thiếu")
        self._rescan_btn.clicked.connect(self.scan)
        lay.addWidget(self._health_score)
        lay.addWidget(self._health_conclusion)
        lay.addWidget(self._health_note)
        lay.addWidget(self._health_progress)
        lay.addWidget(self._health_progress_detail)
        lay.addWidget(self._rescan_btn)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self._health_grid = QVBoxLayout(inner)
        self._health_grid.setSpacing(8)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        return page

    def _maybe_build_health(self) -> None:
        if any(v == "running" for v in self._scan_parts.values()):
            return
        if self._scan_watchdog is not None:
            self._scan_watchdog.stop()
        self._rescan_btn.setEnabled(True)
        self._health_progress.hide()
        self._health_progress_detail.hide()
        if self.overview is None:
            self._health_score.setText("Không đọc được sức khỏe")
            self._health_score.setStyleSheet("font-size:42px; font-weight:800; color:#dc2626;")
            why = "; ".join(f"{SCAN_PART_NAMES[k]}: {v}" for k, v in self._scan_notes.items())
            self._health_conclusion.setText("Không quét được thông tin máy." + (f" ({why})" if why else ""))
            return
        try:
            self.health = build_health(self.overview, self.smart_disks, self.crash_hist)
        except Exception as e:
            self._health_score.setText("Không đọc được sức khỏe")
            self._health_conclusion.setText(f"Lỗi: {type(e).__name__}")
            return
        if self._scan_notes:
            detail = "; ".join(f"{SCAN_PART_NAMES.get(k, k)}: {v}" for k, v in self._scan_notes.items())
            self._health_note.setText("Một số mục chưa đọc được đầy đủ -> " + detail)
            self._health_note.show()
        score = self.health.get("diem", 0)
        color = "#16a34a" if score >= 80 else "#d97706" if score >= 55 else "#dc2626"
        self._health_score.setText(f"{score}/100")
        self._health_score.setStyleSheet(f"font-size:52px; font-weight:800; color:{color};")
        self._health_conclusion.setText(self.health.get("ket_luan", ""))
        while self._health_grid.count():
            item = self._health_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for m in self.health.get("muc", []):
            row = QFrame()
            row.setObjectName("cardFlat")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 10, 14, 10)
            badge = Badge(m.get("muc_do", "khong_ro"))
            rl.addWidget(badge)
            txt = QVBoxLayout()
            t = QLabel(m.get("ten", ""))
            t.setStyleSheet("font-size:16px; font-weight:700;")
            g = QLabel(m.get("giai_thich", ""))
            g.setWordWrap(True)
            g.setStyleSheet("font-size:14px;")
            txt.addWidget(t)
            txt.addWidget(g)
            rl.addLayout(txt, 1)
            diem = m.get("diem")
            d = QLabel(f"{diem:.0f}" if isinstance(diem, (int, float)) else "–")
            d.setStyleSheet(f"font-size:22px; font-weight:800; color:{MUC_COLOR.get(m.get('muc_do', 'khong_ro'))};")
            rl.addWidget(d)
            self._health_grid.addWidget(row)
        # phân loại
        pl = self.health.get("phan_loai", {})
        c = Card()
        c.layout().addWidget(SectionTitle("Gợi ý giá trị & nhu cầu"))
        c.layout().addWidget(KeyValue("Nhóm máy", pl.get("nhom")))
        c.layout().addWidget(KeyValue("Phù hợp", pl.get("phu_hop")))
        c.layout().addWidget(KeyValue("Còn dùng tốt", pl.get("con_dung")))
        c.layout().addWidget(KeyValue("Giá tham khảo", pl.get("gia_tham_khao")))
        self._health_grid.addWidget(c)
        self._health_grid.addStretch(1)
        if self.stack.currentIndex() == 4:
            self._refresh_report()

    # ================================================== page: test chức năng
    def _build_tests_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self._seq_banner = QLabel("")
        self._seq_banner.setStyleSheet("font-size:16px; font-weight:700; color:#0369a1; padding:4px;")
        self._seq_banner.hide()
        lay.addWidget(self._seq_banner)
        row = QHBoxLayout()
        b1 = QPushButton("Test nhanh 5 phút")
        b1.clicked.connect(lambda: self._start_sequence("quick"))
        b2 = QPushButton("Test toàn diện")
        b2.setObjectName("secondary")
        b2.clicked.connect(lambda: self._start_sequence("full"))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        lay.addLayout(row)

        self._test_tabs = QTabWidget()
        self._test_pages: dict[str, QWidget] = {}
        specs = [
            ("screen", ScreenTestPage),
            ("keyboard", KeyboardTestPage),
            ("mouse", MouseTestPage),
            ("audio", AudioTestPage),
            ("camera", CameraTestPage),
            ("usb", UsbTestPage),
            ("network", NetworkTestPage),
            ("charging", ChargingTestPage),
            ("ports", PortsTestPage),
        ]
        for key, cls in specs:
            w = cls()
            self._test_pages[key] = w
            if hasattr(w, "result"):
                w.result.connect(lambda status, k=key: self._manual_result(k, status))
            self._test_tabs.addTab(w, TEST_NAMES[key])
        lay.addWidget(self._test_tabs, 1)
        return page

    def _manual_result(self, key: str, status: str) -> None:
        note = ""
        page = self._test_pages.get(key)
        if page is not None and hasattr(page, "summary"):
            try:
                res = page.summary()
                if isinstance(res, tuple):
                    _, note = res
                elif res:
                    note = res
            except Exception:
                note = ""
        self.manual_tests[TEST_NAMES.get(key, key)] = {"ket_qua": status, "ghi_chu": note}
        if self._seq and 0 <= self._seq_idx < len(self._seq):
            self._seq_next()

    def _start_sequence(self, mode: str) -> None:
        self._seq_mode = mode
        self._seq = list(TEST_SEQUENCE_QUICK if mode == "quick" else TEST_SEQUENCE_FULL)
        self._seq_idx = -1
        self._seq_banner.show()
        self._seq_next()

    def _seq_next(self) -> None:
        self._seq_idx += 1
        if self._seq_idx >= len(self._seq):
            self._seq_banner.setText("Đã hoàn thành chuỗi test! Xem kết quả ở trang Báo cáo.")
            self._seq = []
            QTimer.singleShot(1200, lambda: self._go(4))
            return
        key = self._seq[self._seq_idx]
        self._seq_banner.setText(f"Bài {self._seq_idx + 1}/{len(self._seq)}: {TEST_NAMES.get(key)} — làm bài test rồi bấm Đạt / Không đạt / Bỏ qua.")
        for i in range(self._test_tabs.count()):
            if self._test_tabs.widget(i) is self._test_pages.get(key):
                self._test_tabs.setCurrentIndex(i)
                break

    # ================================================== page: báo cáo
    def _build_report_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self._report_layout = QVBoxLayout(inner)
        self._report_layout.setSpacing(10)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        self._report_stale = QLabel("Kết quả sẽ hiện ở đây sau khi quét máy và chạy các bài test.")
        self._report_layout.addWidget(self._report_stale)
        self._report_layout.addStretch(1)
        return page

    def _refresh_report(self) -> None:
        if self.health is None:
            return
        while self._report_layout.count():
            item = self._report_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        score = self.health.get("diem", 0)
        color = "#16a34a" if score >= 80 else "#d97706" if score >= 55 else "#dc2626"
        head = QLabel(f"Điểm tổng kết: <span style='color:{color}'>{score}/100</span>")
        head.setStyleSheet("font-size:26px; font-weight:800;")
        self._report_layout.addWidget(head)
        concl = QLabel(self.health.get("ket_luan", ""))
        concl.setWordWrap(True)
        concl.setStyleSheet("font-size:17px; font-weight:600;")
        self._report_layout.addWidget(concl)

        c = Card()
        c.layout().addWidget(SectionTitle("Bảng hạng mục"))
        for m in self.health.get("muc", []):
            h = QHBoxLayout()
            badge = Badge(m.get("muc_do", "khong_ro"))
            h.addWidget(badge)
            lbl = QLabel(f"<b>{m.get('ten')}</b>")
            h.addWidget(lbl)
            g = QLabel(m.get("giai_thich", ""))
            g.setWordWrap(True)
            g.setStyleSheet("color:#475569; font-size:13.5px;")
            h.addWidget(g, 1)
            w = QWidget()
            w.setLayout(h)
            c.layout().addWidget(w)
        self._report_layout.addWidget(c)

        c2 = Card()
        c2.layout().addWidget(SectionTitle("Kết quả test chức năng"))
        if self.manual_tests:
            for name, res in self.manual_tests.items():
                c2.layout().addWidget(KeyValue(name, f"{res.get('ket_qua')} {('- ' + res.get('ghi_chu')) if res.get('ghi_chu') else ''}"))
        else:
            c2.layout().addWidget(MutedLabel("Chưa chạy bài test tay nào."))
        self._report_layout.addWidget(c2)

        c3 = Card()
        c3.layout().addWidget(SectionTitle("Benchmark"))
        if self.benchmarks:
            for name, res in self.benchmarks.items():
                c3.layout().addWidget(KeyValue(name, res.get("ket_luan", "")))
        else:
            c3.layout().addWidget(MutedLabel("Chưa chạy benchmark."))
        self._report_layout.addWidget(c3)

        row = QHBoxLayout()
        b_html = QPushButton("Xuất báo cáo HTML + TXT")
        b_html.clicked.connect(self._export_reports)
        b_copy = QPushButton("Sao chép tóm tắt cấu hình")
        b_copy.setObjectName("secondary")
        b_copy.clicked.connect(self._copy_summary)
        row.addWidget(b_html)
        row.addWidget(b_copy)
        row.addStretch(1)
        rw = QWidget()
        rw.setLayout(row)
        self._report_layout.addWidget(rw)
        self._report_layout.addStretch(1)

    def _bench_result(self, name: str, res: dict) -> None:
        self.benchmarks[name] = res
        if self.stack.currentIndex() == 4:
            self._refresh_report()

    def _export_reports(self) -> None:
        if self.overview is None or self.health is None:
            QMessageBox.information(self, "Chưa có dữ liệu", "Hãy đợi quét xong thông tin máy trước.")
            return
        default_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()
        out_dir = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu báo cáo", default_dir)
        if not out_dir:
            return
        try:
            paths = save_reports(out_dir, self.overview, self.health, self.smart_disks,
                                 self.crash_hist, self.manual_tests, self.benchmarks)
            msg = QMessageBox(self)
            msg.setWindowTitle("Đã xuất báo cáo")
            msg.setText("Đã lưu báo cáo:\n\n" + paths["html"] + "\n" + paths["txt"])
            open_btn = msg.addButton("Mở HTML", QMessageBox.ButtonRole.AcceptRole)
            msg.addButton("Đóng", QMessageBox.ButtonRole.RejectRole)
            msg.exec()
            if msg.clickedButton() is open_btn:
                os.startfile(paths["html"])  # type: ignore[attr-defined]
        except Exception as e:
            QMessageBox.warning(self, "Lỗi xuất báo cáo", f"{type(e).__name__}: {e}")

    def _copy_summary(self) -> None:
        if self.overview is None or self.health is None:
            QMessageBox.information(self, "Chưa có dữ liệu", "Hãy đợi quét xong thông tin máy trước.")
            return
        text = build_short_summary(self.overview, self.health)
        QApplication.clipboard().setText(text)
        QMessageBox.information(self, "Đã sao chép", "Tóm tắt cấu hình đã được sao chép vào clipboard.\nDán vào tin nhắn để gửi người bán / đăng tin mua bán.")

    def closeEvent(self, e) -> None:  # noqa: N802
        for p in self._test_pages.values():
            try:
                if hasattr(p, "cleanup"):
                    p.cleanup()
            except Exception:
                pass
        try:
            import shutil

            from ui.hwtestpages import TMP_DIR

            shutil.rmtree(TMP_DIR, ignore_errors=True)
        except Exception:
            pass
        super().closeEvent(e)
