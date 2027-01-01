"""Đọc nhiệt độ CPU từ cảm biến DTS qua LibreHardwareMonitor (.NET).

Đây là cách các phần mềm như HWiNFO / Core Temp / HWMonitor đo được nhiệt độ
CPU: nạp driver hạt nhân (PawnIO) để đọc thanh ghi MSR của CPU. Windows không
có API user-mode nào khác cho việc này, nên cần quyền Admin để nạp driver.

Không có Admin (hoặc máy không hỗ trợ) thì trả None; core.sysinfo sẽ tự quay
về đường ACPI cũ.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time

_CACHE_SECONDS = 1.5

_lock = threading.Lock()
_state: dict = {
    "loaded": None,          # None = chưa thử, True/False = đã thử
    "computer": None,
    "cpu": None,
    "value": None,
    "at": 0.0,
    "reason": None,          # can_admin | khong_ho_tro | thieu_thu_vien | loi_thu_vien
}


def _lhm_dir() -> str:
    """Thư mục chứa các file .NET của LibreHardwareMonitor (chạy script hay trong .exe)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = os.path.join(base, "assets", "lhm")
        if os.path.isdir(p):
            return p
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "assets", "lhm")


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _load() -> bool:
    """Nạp assembly .NET + mở Computer (chỉ CPU). Chạy 1 lần cho cả phiên."""
    dll_dir = _lhm_dir()
    if not os.path.isdir(dll_dir):
        _state["reason"] = "thieu_thu_vien"
        _state["loaded"] = False
        return False
    try:
        os.environ.setdefault("PYTHONNET_RUNTIME", "netfx")  # .NET Framework có sẵn trên Windows
        import clr  # pythonnet

        if dll_dir not in sys.path:
            sys.path.append(dll_dir)
        clr.AddReference("LibreHardwareMonitorLib")
        from LibreHardwareMonitor.Hardware import Computer  # type: ignore

        c = Computer()
        c.IsCpuEnabled = True
        c.IsGpuEnabled = False
        c.IsMemoryEnabled = False
        c.IsMotherboardEnabled = False
        c.IsControllerEnabled = False
        c.IsStorageEnabled = False
        c.IsNetworkEnabled = False
        c.IsPSUEnabled = False
        c.Open()
        cpu = None
        for hw in c.Hardware:
            if str(hw.HardwareType) == "Cpu":
                cpu = hw
                break
        _state["computer"] = c
        _state["cpu"] = cpu
        _state["loaded"] = cpu is not None
        if cpu is None:
            _state["reason"] = "khong_ho_tro"
        else:
            import atexit

            atexit.register(_close)
    except Exception:
        _state["reason"] = "loi_thu_vien"
        _state["loaded"] = False
    return bool(_state["loaded"])


def _close() -> None:
    """Đóng Computer trước khi thoát để nhả driver/COM sạch."""
    c = _state.get("computer")
    _state["computer"] = None
    _state["cpu"] = None
    if c is not None:
        try:
            c.Close()
        except Exception:
            pass


def _read_locked() -> float | None:
    if not _load():
        return None
    cpu = _state["cpu"]
    try:
        cpu.Update()
        temps: dict[str, float] = {}
        for s in cpu.Sensors:
            if str(s.SensorType) == "Temperature" and s.Value is not None:
                temps[str(s.Name)] = float(s.Value)
        if not temps:
            _state["reason"] = "can_admin" if not _is_admin() else "khong_ho_tro"
            return None
        for name in ("CPU Package", "Core (Tctl/Tdie)", "Core Max", "Core Average"):
            if name in temps:
                return temps[name]
        return max(temps.values())
    except Exception:
        _state["reason"] = "loi_thu_vien"
        return None


def read_cpu_temp() -> float | None:
    """Nhiệt độ CPU (°C) hoặc None nếu không đọc được. Có cache ngắn để không Update liên tục."""
    with _lock:
        now = time.time()
        if now - _state["at"] < _CACHE_SECONDS:
            return _state["value"]
        _state["value"] = _read_locked()
        _state["at"] = now
        return _state["value"]


def last_reason() -> str | None:
    """Lý do gần nhất khi không đọc được: can_admin | khong_ho_tro | thieu_thu_vien | loi_thu_vien."""
    return _state["reason"]
