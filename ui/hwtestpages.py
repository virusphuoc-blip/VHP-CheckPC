"""Các bài test phần cứng: loa/micro, camera, USB, Wi-Fi/BT, cổng, sạc pin."""
from __future__ import annotations

import math
import os
import subprocess
import sys
import time
import wave

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.testpages import ResultButtons
from ui.widgets import Hint, SectionTitle

TMP_DIR = os.path.join(os.environ.get("TEMP", "."), "vhp_checkpc")
os.makedirs(TMP_DIR, exist_ok=True)


def _no_window() -> int:
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


# ------------------------------------------------------------------ loa + micro
class AudioTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test loa + micro"))
        lay.addWidget(Hint("1) Bấm phát âm thanh trái/phải để kiểm tra từng bên loa. 2) Bấm ghi âm 5 giây, nói vào micro, rồi nghe lại."))

        row = QHBoxLayout()
        self._btn_left = QPushButton("Phát loa TRÁI")
        self._btn_right = QPushButton("Phát loa PHẢI")
        self._btn_left.clicked.connect(lambda: self._play_tone("left"))
        self._btn_right.clicked.connect(lambda: self._play_tone("right"))
        row.addWidget(self._btn_left)
        row.addWidget(self._btn_right)
        row.addStretch(1)
        lay.addLayout(row)

        self._rec_btn = QPushButton("Ghi âm 5 giây")
        self._rec_btn.setObjectName("warn")
        self._rec_btn.clicked.connect(self._toggle_record)
        self._play_btn = QPushButton("Nghe lại bản ghi")
        self._play_btn.setObjectName("secondary")
        self._play_btn.setEnabled(False)
        self._play_btn.clicked.connect(self._play_recording)
        row2 = QHBoxLayout()
        row2.addWidget(self._rec_btn)
        row2.addWidget(self._play_btn)
        row2.addStretch(1)
        lay.addLayout(row2)

        self._level = _LevelMeter(self)
        lay.addWidget(self._level)
        self._status = QLabel("Sẵn sàng.")
        self._status.setStyleSheet("font-size:15px; font-weight:600;")
        lay.addWidget(self._status)

        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)
        lay.addStretch(1)

        self._audio_src = None
        self._audio_io = None
        self._rec_buf = bytearray()
        self._rec_timer = QTimer(self)
        self._rec_timer.timeout.connect(self._rec_tick)
        self._rec_seconds = 0
        self._player = None
        self._audio_out = None
        self._wav_path: str | None = None
        self._fmt = None

    # ---------- loa: phát tone chỉ ở kênh trái hoặc phải
    def _play_tone(self, channel: str) -> None:
        try:
            import struct

            rate = 44100
            secs = 1.5
            freq = 440
            frames = bytearray()
            for i in range(int(rate * secs)):
                v = int(10000 * math.sin(2 * math.pi * freq * i / rate))
                env = min(1.0, i / 2000, (rate * secs - i) / 2000)
                v = int(v * max(env, 0.0))
                l = v if channel == "left" else 0
                r = v if channel == "right" else 0
                frames += struct.pack("<hh", l, r)
            path = os.path.join(TMP_DIR, f"tone_{channel}.wav")
            with wave.open(path, "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                wf.writeframes(bytes(frames))
            from PyQt6.QtCore import QUrl
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

            if self._player is None:
                self._player = QMediaPlayer(self)
                self._audio_out = QAudioOutput(self)
                self._player.setAudioOutput(self._audio_out)
            self._player.setSource(QUrl.fromLocalFile(path))
            self._player.play()
            self._status.setText(f"Đang phát tone ở loa {'TRÁI' if channel == 'left' else 'PHẢI'}...")
        except Exception as e:
            self._status.setText(f"Không phát được âm thanh: {type(e).__name__}")

    # ---------- ghi âm bằng QAudioSource
    def _toggle_record(self) -> None:
        if self._audio_src is not None:
            self._stop_record()
            return
        try:
            from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

            fmt = QAudioFormat()
            fmt.setSampleRate(44100)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            dev = QMediaDevices.defaultAudioInput()
            if dev is None or dev.isNull():
                self._status.setText("Không tìm thấy micro.")
                return
            if not dev.isFormatSupported(fmt):
                fmt = dev.preferredFormat()
            self._fmt = fmt
            self._audio_src = QAudioSource(dev, fmt, self)
            self._audio_io = self._audio_src.start()
            if self._audio_io is None:
                self._audio_src = None
                self._status.setText("Không mở được micro.")
                return
            self._audio_io.readyRead.connect(self._read_mic)
            self._rec_buf = bytearray()
            self._rec_seconds = 0
            self._rec_btn.setText("Dừng ghi âm")
            self._status.setText("Đang ghi âm... nói vào micro. Tự dừng sau 5 giây.")
            self._rec_timer.start(1000)
        except Exception as e:
            self._audio_src = None
            self._status.setText(f"Không ghi âm được: {type(e).__name__}")

    def _read_mic(self) -> None:
        if self._audio_io is None:
            return
        data = bytes(self._audio_io.readAll())
        if not data:
            return
        self._rec_buf.extend(data)
        try:
            peak = 0
            for i in range(0, min(len(data), 4000) - 1, 2):
                peak = max(peak, abs(int.from_bytes(data[i:i + 2], "little", signed=True)))
            self._level.set_value(min(1.0, peak / 32768 * 3))
        except Exception:
            pass

    def _rec_tick(self) -> None:
        self._rec_seconds += 1
        remain = 5 - self._rec_seconds
        if remain > 0:
            self._status.setText(f"Đang ghi âm... còn {remain}s. Nói vào micro.")
        else:
            self._stop_record()

    def _stop_record(self) -> None:
        self._rec_timer.stop()
        try:
            if self._audio_src is not None:
                self._audio_src.stop()
                self._audio_src = None
                self._audio_io = None
        except Exception:
            pass
        self._rec_btn.setText("Ghi âm 5 giây")
        if self._rec_buf:
            self._wav_path = os.path.join(TMP_DIR, f"rec_{int(time.time())}.wav")
            try:
                fmt = self._fmt
                with wave.open(self._wav_path, "wb") as wf:
                    wf.setnchannels(fmt.channelCount() if fmt else 1)
                    wf.setsampwidth(2)
                    wf.setframerate(fmt.sampleRate() if fmt else 44100)
                    wf.writeframes(bytes(self._rec_buf))
                self._play_btn.setEnabled(True)
                self._status.setText(f"Đã ghi {len(self._rec_buf)} bytes. Bấm 'Nghe lại' để kiểm tra micro.")
            except Exception as e:
                self._status.setText(f"Không lưu được bản ghi: {type(e).__name__}")
        else:
            self._status.setText("Không nhận được âm thanh nào từ micro.")

    def _play_recording(self) -> None:
        if not self._wav_path or not os.path.exists(self._wav_path):
            return
        try:
            from PyQt6.QtCore import QUrl
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

            if self._player is None:
                self._player = QMediaPlayer(self)
                self._audio_out = QAudioOutput(self)
                self._player.setAudioOutput(self._audio_out)
            self._player.setSource(QUrl.fromLocalFile(self._wav_path))
            self._player.play()
            self._status.setText("Đang phát lại bản ghi...")
        except Exception as e:
            self._status.setText(f"Không phát được bản ghi: {type(e).__name__}")

    def summary(self) -> str:
        return ""

    def cleanup(self) -> None:
        try:
            if self._audio_src is not None:
                self._audio_src.stop()
        except Exception:
            pass


class _LevelMeter(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self.setMinimumHeight(46)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._decay)
        self._timer.start(80)

    def set_value(self, v: float) -> None:
        self._value = max(self._value, v)
        self.update()

    def _decay(self) -> None:
        self._value *= 0.82
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        from PyQt6.QtGui import QColor, QPainter

        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#e2e8f0"))
        v = max(0.0, min(1.0, self._value))
        color = QColor("#16a34a") if v < 0.7 else QColor("#d97706") if v < 0.9 else QColor("#dc2626")
        p.fillRect(2, 2, int((w - 4) * v), h - 4, color)
        p.setPen(QColor("#334155"))
        p.drawText(10, h // 2 + 5, "Mức âm lượng micro")
        p.end()


# ------------------------------------------------------------------ camera
class CameraTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test camera"))
        lay.addWidget(Hint("Chọn camera rồi bấm 'Bật camera'. Nếu hình hiện ra rõ nét là camera hoạt động."))
        row = QHBoxLayout()
        self._combo = QComboBox()
        try:
            from PyQt6.QtMultimedia import QMediaDevices

            cams = QMediaDevices.videoInputs()
            if cams:
                for i, c in enumerate(cams):
                    self._combo.addItem(c.description(), i)
            else:
                self._combo.addItem("Không tìm thấy camera nào", -1)
        except Exception:
            self._combo.addItem("Không đọc được danh sách camera", -1)
        self._btn = QPushButton("Bật camera")
        self._btn.clicked.connect(self._toggle)
        row.addWidget(self._combo)
        row.addWidget(self._btn)
        row.addStretch(1)
        lay.addLayout(row)
        try:
            from PyQt6.QtMultimediaWidgets import QVideoWidget

            self._view = QVideoWidget()
            self._view.setMinimumHeight(320)
        except Exception:
            self._view = QLabel("QtMultimediaWidgets không khả dụng")
        lay.addWidget(self._view, 1)
        self._status = QLabel("")
        self._status.setStyleSheet("font-size:14px; color:#64748b;")
        lay.addWidget(self._status)
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)
        self._camera = None
        self._session = None

    def _toggle(self) -> None:
        if self._camera is not None:
            self._stop()
            return
        try:
            from PyQt6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices

            cams = QMediaDevices.videoInputs()
            idx = self._combo.currentData()
            if not cams or idx is None or idx < 0 or idx >= len(cams):
                self._status.setText("Không có camera để bật.")
                return
            self._camera = QCamera(cams[idx], self)
            self._session = QMediaCaptureSession(self)
            self._session.setCamera(self._camera)
            self._session.setVideoOutput(self._view)
            self._camera.errorOccurred.connect(lambda err, msg: self._status.setText(f"Lỗi camera: {msg}"))
            self._camera.start()
            self._btn.setText("Tắt camera")
            self._status.setText("Camera đang chạy.")
        except Exception as e:
            self._camera = None
            self._status.setText(f"Không bật được camera: {type(e).__name__}")

    def _stop(self) -> None:
        try:
            if self._camera is not None:
                self._camera.stop()
        except Exception:
            pass
        self._camera = None
        self._session = None
        self._btn.setText("Bật camera")
        self._status.setText("Camera đã tắt.")

    def cleanup(self) -> None:
        self._stop()


# ------------------------------------------------------------------ USB
class UsbTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test cổng USB"))
        lay.addWidget(Hint("Cắm USB chuột / bàn phím / flash USB vào TỪNG cổng một (rút ra rồi cắm cổng khác). Mỗi lần cắm thiết bị mới, nó sẽ hiện trong danh sách bên dưới và cổng đó được đánh dấu đạt."))
        self._list = QListWidget()
        lay.addWidget(self._list, 1)
        self._count = QLabel("0 thiết bị USB mới được phát hiện.")
        self._count.setStyleSheet("font-size:16px; font-weight:700;")
        lay.addWidget(self._count)
        self._seen: set[str] = set()
        self._devices: list[dict] = []
        self._scan_busy = False
        self._worker = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._scan)
        self._timer.start(2500)
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)
        QTimer.singleShot(400, self._scan)  # lần quét đầu, không chặn khởi động

    def _scan(self) -> None:
        # WMI chạy trong thread riêng - giao diện không bị đơ
        if self._scan_busy:
            return
        self._scan_busy = True
        from ui.widgets import run_async

        def job() -> list[tuple[str, str]]:
            from core.sysinfo import _wmi

            found = []
            for d in _wmi().Win32_PnPEntity():
                cls = (getattr(d, "PNPClass", "") or "")
                name = (getattr(d, "Name", "") or "").strip()
                dev_id = (getattr(d, "DeviceID", "") or "").strip()
                if cls not in ("USB", "HIDClass", "Mouse", "Keyboard", "DiskDrive", "PortableDevice"):
                    continue
                if "ROOT" in dev_id.upper() or "HUB" in name.upper():
                    continue
                if name:
                    found.append((name, dev_id))
            return found

        def done(items: list[tuple[str, str]]) -> None:
            self._scan_busy = False
            for name, dev_id in items:
                if dev_id in self._seen:
                    continue
                self._seen.add(dev_id)
                self._devices.append({"ten": name, "id": dev_id})
                self._list.addItem(f"✓ {name}")
                self._count.setText(f"{len(self._devices)} thiết bị USB mới được phát hiện.")

        def fail(err: str) -> None:
            self._scan_busy = False

        self._worker = run_async(self, job, done, fail)

    def summary(self) -> str:
        return f"{len(self._devices)} thiết bị USB phát hiện: " + "; ".join(d["ten"] for d in self._devices[:6])

    def showEvent(self, e) -> None:  # noqa: N802
        self._timer.start(2500)
        super().showEvent(e)

    def hideEvent(self, e) -> None:  # noqa: N802
        self._timer.stop()  # ẩn tab -> không quét nữa, đỡ tốn máy
        super().hideEvent(e)

    def cleanup(self) -> None:
        self._timer.stop()


# ------------------------------------------------------------------ Wi-Fi + Bluetooth
class NetworkTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test Wi-Fi + Bluetooth"))
        self._btn_wifi = QPushButton("Quét Wi-Fi xung quanh")
        self._btn_wifi.clicked.connect(self._scan_wifi)
        self._list_wifi = QListWidget()
        self._btn_bt = QPushButton("Kiểm tra Bluetooth")
        self._btn_bt.clicked.connect(self._check_bt)
        self._bt_status = QLabel("Chưa kiểm tra Bluetooth.")
        self._bt_status.setStyleSheet("font-size:15px;")
        self._bt_list = QListWidget()
        row = QHBoxLayout()
        row.addWidget(self._btn_wifi)
        row.addWidget(self._btn_bt)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(QLabel("Mạng Wi-Fi xung quanh:"))
        lay.addWidget(self._list_wifi, 1)
        lay.addWidget(self._bt_status)
        lay.addWidget(self._bt_list, 2)
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)

    def _scan_wifi(self) -> None:
        self._list_wifi.clear()
        self._list_wifi.addItem("Đang quét...")
        try:
            r = subprocess.run(["netsh", "wlan", "show", "networks", "mode=Bssid"],
                               capture_output=True, text=True, timeout=15,
                               creationflags=_no_window(), errors="replace")
            text = r.stdout or ""
        except Exception as e:
            text = ""
            self._list_wifi.addItem(f"Lỗi: {type(e).__name__}")
        self._list_wifi.clear()
        ssid = None
        count = 0
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("SSID ") and ":" in line:
                ssid = line.split(":", 1)[1].strip()
                if ssid:
                    count += 1
                    self._list_wifi.addItem(f"Mạng: {ssid}")
            elif line.lower().startswith("signal") and ssid:
                self._list_wifi.addItem(f"    cường độ {line.split(':', 1)[1].strip()}")
        if count == 0:
            self._list_wifi.addItem("Không thấy mạng nào (Wi-Fi tắt hoặc không có card Wi-Fi).")

    def _check_bt(self) -> None:
        self._bt_status.setText("Đang kiểm tra Bluetooth...")
        self._bt_list.clear()
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | Where-Object {$_.Status -eq 'OK'} | Select-Object -ExpandProperty FriendlyName"],
                capture_output=True, text=True, timeout=20, creationflags=_no_window(), errors="replace")
            names = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
        except Exception:
            names = []
        if names:
            self._bt_status.setText(f"Bluetooth hoạt động ({len(names)} thiết bị).")
            for n in names:
                self._bt_list.addItem(f"• {n}")
        else:
            self._bt_status.setText("Không phát hiện Bluetooth hoạt động (không có card hoặc đang tắt).")


# ------------------------------------------------------------------ cổng hình ảnh / LAN
class PortsTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test cổng hình ảnh / mạng"))
        lay.addWidget(Hint("Danh sách cổng theo thông tin hệ thống. Cắm thử HDMI / DisplayPort / cáp mạng LAN rồi bấm 'Quét lại'."))
        self._btn = QPushButton("Quét lại cổng")
        self._btn.setObjectName("secondary")
        self._btn.clicked.connect(self._scan)
        lay.addWidget(self._btn)
        self._grid = QGridLayout()
        wrap = QWidget()
        wrap.setLayout(self._grid)
        lay.addWidget(wrap, 1)
        self._scan_busy = False
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)
        QTimer.singleShot(600, self._scan)  # quét sau khi cửa sổ mở, chạy nền

    def _scan(self) -> None:
        if self._scan_busy:
            return
        self._scan_busy = True
        self._btn.setEnabled(False)
        self._btn.setText("Đang quét...")
        from ui.widgets import run_async

        def ps(cmd: str) -> str:
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                                   capture_output=True, text=True, timeout=20,
                                   creationflags=_no_window(), errors="replace")
                return (r.stdout or "").strip()
            except Exception:
                return ""

        def job() -> list[tuple[str, str]]:
            rows = []
            kvm = ps("Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name")
            rows.append(("Card hiển thị", kvm.replace("\r\n", ", ") or "Không đọc được"))
            mons = ps("Get-CimInstance Win32_DesktopMonitor | Select-Object -ExpandProperty Name")
            rows.append(("Màn hình", mons.replace("\r\n", ", ") or "Không đọc được"))
            net = ps("Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Select-Object Name, LinkSpeed | Format-Table -HideTableHeaders")
            rows.append(("Cổng mạng (LAN)", " ".join(net.split()) or "Không đọc được"))
            conn = ps("Get-PnpDevice -Class Monitor -ErrorAction SilentlyContinue | Where-Object {$_.Status -eq 'OK'} | Select-Object -ExpandProperty FriendlyName")
            rows.append(("Cổng hình ảnh đang cắm", conn.replace("\r\n", ", ") or "Chưa cắm thiết bị"))
            return rows

        def done(rows: list[tuple[str, str]]) -> None:
            self._scan_busy = False
            self._btn.setEnabled(True)
            self._btn.setText("Quét lại cổng")
            while self._grid.count():
                item = self._grid.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for i, (k, v) in enumerate(rows):
                kl = QLabel(f"<b>{k}:</b>")
                vl = QLabel(str(v))
                vl.setWordWrap(True)
                self._grid.addWidget(kl, i, 0, Qt.AlignmentFlag.AlignTop)
                self._grid.addWidget(vl, i, 1)
            self._grid.setColumnStretch(1, 1)

        def fail(err: str) -> None:
            self._scan_busy = False
            self._btn.setEnabled(True)
            self._btn.setText("Quét lại cổng")

        run_async(self, job, done, fail)


# ------------------------------------------------------------------ sạc + pin
class ChargingTestPage(QWidget):
    result = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(SectionTitle("Test sạc + pin"))
        lay.addWidget(Hint("Cắm/rút sạc để thấy trạng thái thay đổi. Bấm 'Bắt đầu đo tốc độ sạc' rồi giữ sạc cắm 2 phút để đo %/phút."))
        self._status = QLabel()
        self._status.setStyleSheet("font-size:20px; font-weight:700;")
        lay.addWidget(self._status)
        self._detail = QLabel()
        lay.addWidget(self._detail)
        self._btn = QPushButton("Bắt đầu đo tốc độ sạc (2 phút)")
        self._btn.setObjectName("warn")
        self._btn.clicked.connect(self._toggle_measure)
        lay.addWidget(self._btn)
        self._measure_lbl = QLabel("")
        self._measure_lbl.setStyleSheet("font-size:16px;")
        lay.addWidget(self._measure_lbl)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update)
        self._timer.start(1000)
        self._history: list[tuple[float, float]] = []
        self._measure_timer = QTimer(self)
        self._measure_timer.timeout.connect(self._record)
        self._update()
        self._result = ResultButtons(self)
        self._result.chosen.connect(lambda t: self.result.emit(t))
        lay.addWidget(self._result)

    def _update(self) -> None:
        try:
            import psutil

            b = psutil.sensors_battery()
        except Exception:
            b = None
        if b is None:
            self._status.setText("Không có pin (máy bàn) hoặc không đọc được trạng thái pin.")
            self._detail.setText("")
            return
        icon = "Đang sạc" if b.power_plugged else "Dùng pin"
        self._status.setText(f"{icon} — {b.percent:.0f}%")
        eta = ""
        try:
            import psutil as ps

            if b.secsleft not in (ps.POWER_TIME_UNKNOWN, ps.POWER_TIME_UNLIMITED):
                eta = f" | còn ~{b.secsleft // 3600}h{(b.secsleft % 3600) // 60:02d} phút"
        except Exception:
            pass
        self._detail.setText(f"Trạng thái thay đổi khi cắm/rút sạc{eta}.")

    def _toggle_measure(self) -> None:
        if self._measure_timer.isActive():
            self._measure_timer.stop()
            self._btn.setText("Bắt đầu đo tốc độ sạc (2 phút)")
            self._finish_measure()
            return
        self._history = []
        self._measure_timer.start(10000)
        self._btn.setText("Dừng đo")
        self._record()
        self._measure_lbl.setText("Đang đo... giữ sạc cắm trong 2 phút.")

    def _record(self) -> None:
        try:
            import psutil

            b = psutil.sensors_battery()
            if b:
                self._history.append((time.time(), b.percent))
                if not b.power_plugged:
                    self._measure_lbl.setText("Chưa cắm sạc, hãy cắm sạc để đo tốc độ sạc.")
                else:
                    self._measure_lbl.setText(f"Đã ghi {len(self._history)} điểm... {b.percent:.0f}%")
        except Exception:
            pass

    def _finish_measure(self) -> None:
        if len(self._history) >= 2:
            t0, p0 = self._history[0]
            t1, p1 = self._history[-1]
            mins = (t1 - t0) / 60
            if mins > 0:
                rate = (p1 - p0) / mins
                self._measure_lbl.setText(f"Kết quả: {rate:+.2f}%/phút ({p0:.0f}% → {p1:.0f}% trong {mins:.1f} phút).")
        else:
            self._measure_lbl.setText("Chưa đủ dữ liệu đo.")
