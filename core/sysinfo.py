"""Thu thập thông tin hệ thống trên Windows.

Mọi hàm ở đây KHÔNG BAO GIỜ ném exception: lỗi được trả về dưới dạng
"Không đọc được (lý do)" để giao diện luôn hiển thị được.
"""
from __future__ import annotations

import datetime as _dt
import glob
import os
import platform
import re
import socket
import subprocess
import sys
import time
from typing import Any

UNKNOWN = "Không đọc được"

# ---------------------------------------------------------------- helpers
def _safe(default: Any, fn, *args, **kwargs) -> Any:
    try:
        return fn(*args, **kwargs)
    except Exception:
        return default


def _run(cmd: list[str] | str, timeout: int = 20) -> str:
    """Chạy lệnh PowerShell / cmd và trả về stdout (rỗng nếu lỗi)."""
    try:
        if isinstance(cmd, str):
            shell_cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd]
        else:
            shell_cmd = cmd
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        out = subprocess.run(
            shell_cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=flags,
            errors="replace",
        )
        return (out.stdout or "").strip()
    except Exception:
        return ""


def _wmi() -> Any:
    """Kết nối WMI dùng chung mỗi thread (tạo mới rất tốn ~0.4s/lần)."""
    import threading

    import wmi  # noqa: F401  (import trễ để app không chết nếu thiếu pywin32)

    tl = getattr(_wmi, "_tl", None)
    if tl is None:
        tl = threading.local()
        _wmi._tl = tl  # type: ignore[attr-defined]
    conn = getattr(tl, "conn", None)
    if conn is None:
        conn = wmi.WMI()
        tl.conn = conn
    return conn


def bytes_to_human(n: float | None) -> str:
    if n is None:
        return UNKNOWN
    try:
        n = float(n)
    except Exception:
        return UNKNOWN
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


def _date_from_wmi(d: str | None) -> str:
    """'20220715000000.000000+420' -> '15/07/2022'."""
    if not d:
        return UNKNOWN
    m = re.match(r"(\d{4})(\d{2})(\d{2})", str(d))
    if not m:
        return str(d)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"


# ---------------------------------------------------------------- overview
def get_machine_info() -> dict:
    """Tên máy, hãng, model, serial, BIOS."""
    info: dict = {
        "ten_may": _safe(UNKNOWN, socket.gethostname),
        "hang": UNKNOWN,
        "model": UNKNOWN,
        "serial": UNKNOWN,
        "bios_version": UNKNOWN,
        "bios_date": UNKNOWN,
        "loai_may": UNKNOWN,
    }
    try:
        c = _wmi()
        cs = c.Win32_ComputerSystem()[0]
        info["hang"] = (cs.Manufacturer or "").strip() or UNKNOWN
        info["model"] = (cs.Model or "").strip() or UNKNOWN
        info["loai_may"] = "Laptop" if int(getattr(cs, "PCSystemType", 2) or 2) == 2 else "Máy bàn (PC)"
        # serial + bios
        bb = c.Win32_BaseBoard()[0]
        product = c.Win32_ComputerSystemProduct()[0]
        info["serial"] = (product.IdentifyingNumber or "").strip() or UNKNOWN
        bios = c.Win32_BIOS()[0]
        info["bios_version"] = (bios.SMBIOSBIOSVersion or "").strip() or UNKNOWN
        info["bios_date"] = _date_from_wmi(getattr(bios, "ReleaseDate", None))
        info["hang_mainboard"] = (bb.Manufacturer or "").strip() or UNKNOWN
        info["model_mainboard"] = (bb.Product or "").strip() or UNKNOWN
        info["chipset"] = _get_chipset(c)
    except Exception as e:
        info.setdefault("hang_mainboard", UNKNOWN)
        info.setdefault("model_mainboard", UNKNOWN)
        info.setdefault("chipset", f"{UNKNOWN} ({type(e).__name__})")
    return info


def _get_chipset(c: Any) -> str:
    try:
        boards = c.Win32_BaseBoard()
        if boards:
            p = getattr(boards[0], "Product", "") or ""
            m = re.search(r"(B\d{3}|Z\d{3}|X\d{3}|H\d{3}[A-Z]?|A\d{3}|Q\d{3}|HM\d{3}|UM\d{3}|H\d10|WM\d{3})", p)
            if m:
                return m.group(1)
        cpus = c.Win32_Processor()
        if cpus and cpus[0].Name:
            return "Theo CPU: " + cpus[0].Name.strip()
    except Exception:
        pass
    return UNKNOWN


def get_windows_info() -> dict:
    info: dict = {
        "ten": UNKNOWN,
        "version": UNKNOWN,
        "build": UNKNOWN,
        "arch": "64-bit" if sys.maxsize > 2**32 else "32-bit",
        "kich_hoat": UNKNOWN,
        "ngay_cai": UNKNOWN,
        "uptime": UNKNOWN,
        "kenh_ban_quyen": UNKNOWN,
        "key_cuoi": "",
        "het_han_ban_quyen": UNKNOWN,
        "kms_server": "",
        "nghi_van_ban_quyen": [],
        "ket_luan_ban_quyen": "",
        "muc_ban_quyen": "khong_ro",
    }
    try:
        c = _wmi()
        oses = c.Win32_OperatingSystem()
        if oses:
            o = oses[0]
            info["ten"] = (o.Caption or "").strip() or UNKNOWN
            info["version"] = (o.Version or "").strip() or UNKNOWN
            info["build"] = (o.BuildNumber or "").strip() or UNKNOWN
            info["arch"] = (o.OSArchitecture or info["arch"]).strip()
            try:
                info["ngay_cai"] = _dt.datetime.strptime(o.InstallDate[:8], "%Y%m%d").strftime("%d/%m/%Y")
            except Exception:
                info["ngay_cai"] = UNKNOWN
            try:
                up = int(o.LastBootUpTime.split(".")[0])
                boot = _dt.datetime.strptime(str(up), "%Y%m%d%H%M%S")
                delta = _dt.datetime.now() - boot
                h, rem = divmod(int(delta.total_seconds()), 3600)
                m = rem // 60
                info["uptime"] = f"{h} giờ {m} phút"
            except Exception:
                info["uptime"] = UNKNOWN
    except Exception as e:
        info["uptime"] = info["uptime"] if info["uptime"] != UNKNOWN else f"{UNKNOWN} ({type(e).__name__})"
    # Bản quyền: slmgr /dli chạy được không cần admin và chính xác hơn WMI
    try:
        from .license import get_license_info

        lic = get_license_info()
        info["kich_hoat"] = lic.get("trang_thai", UNKNOWN)
        info["kenh_ban_quyen"] = lic.get("kenh", UNKNOWN)
        info["key_cuoi"] = lic.get("key_cuoi", "")
        info["het_han_ban_quyen"] = lic.get("het_han", UNKNOWN)
        info["kms_server"] = lic.get("kms_server", "")
        info["nghi_van_ban_quyen"] = lic.get("nghi_van", [])
        info["ket_luan_ban_quyen"] = lic.get("ket_luan", "")
        info["muc_ban_quyen"] = lic.get("muc", "khong_ro")
    except Exception as e:
        info["kich_hoat"] = f"{UNKNOWN} (lỗi đọc bản quyền: {type(e).__name__})"
    return info


def get_cpu_info() -> dict:
    import psutil

    info: dict = {
        "ten": UNKNOWN,
        "nhan": UNKNOWN,
        "luong": UNKNOWN,
        "xung_co_ban": UNKNOWN,
        "xung_toi_da": UNKNOWN,
        "su_dung": UNKNOWN,
        "nhiet_do": UNKNOWN,
    }
    try:
        info["ten"] = platform.processor() or UNKNOWN
        info["nhan"] = psutil.cpu_count(logical=False)
        info["luong"] = psutil.cpu_count(logical=True)
        freq = psutil.cpu_freq()
        if freq:
            info["xung_co_ban"] = f"{freq.min / 1000:.2f} GHz" if freq.min else UNKNOWN
            info["xung_toi_da"] = f"{freq.max / 1000:.2f} GHz" if freq.max else UNKNOWN
        info["su_dung"] = f"{psutil.cpu_percent(interval=0.3):.0f}%"
        try:
            c = _wmi()
            cpus = c.Win32_Processor()
            if cpus:
                p = cpus[0]
                info["ten"] = (p.Name or info["ten"]).strip()
                if p.MaxClockSpeed:
                    info["xung_toi_da"] = f"{int(p.MaxClockSpeed) / 1000:.2f} GHz"
        except Exception:
            pass
        info["nhiet_do"] = read_cpu_temp()
    except Exception:
        pass
    return info


_ACPI_TEMP: dict = {"checked": 0.0, "value": None, "disabled": False}


def _acpi_cpu_temp(seconds: float = 2.5) -> float | None:
    """Nhiệt độ qua ACPI WMI. Truy vấn này có thể TREO rất lâu khi chạy bằng quyền
    Admin (Windows đánh giá từng thermal zone), nên chạy trong thread riêng và bỏ
    qua nếu quá hạn. Kết quả được cache 60 giây (kể cả rỗng) để không treo lặp lại
    (vd lúc benchmark gọi mỗi giây) và tắt hẳn nếu đã xác định bị treo."""
    import threading
    import time as _time

    st = _ACPI_TEMP
    if st["disabled"]:
        return None
    if st["checked"] and _time.time() - st["checked"] < 60:
        return st["value"]
    box: dict = {}

    def runner() -> None:
        try:
            # Lớp MSAcpi_ThermalZoneTemperature nằm ở namespace root\WMI,
            # KHÔNG phải root\cimv2 như kết nối WMI dùng chung (_wmi()).
            import wmi as _wmi_mod

            ns = _wmi_mod.WMI(namespace="root\\WMI")
            vals = []
            for z in ns.MSAcpi_ThermalZoneTemperature():
                try:
                    vals.append((int(z.CurrentTemperature) / 10.0) - 273.15)
                except Exception:
                    continue
            box["v"] = max(vals) if vals else None
        except Exception:
            box["v"] = None

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    t.join(seconds)
    st["checked"] = _time.time()
    if "v" not in box:  # quá hạn -> ACPI treo: tắt hẳn cho phiên này
        st["disabled"] = True
        return None
    st["value"] = box["v"]
    return box["v"]


def read_cpu_temp() -> str:
    """Nhiệt độ CPU theo thứ tự: driver cảm biến DTS (LibreHardwareMonitor, cần
    Admin, giống HWiNFO) -> psutil sensors (Linux) -> ACPI WMI (dự phòng)."""
    try:
        from core.cputemp import read_cpu_temp as _dts_temp

        t = _dts_temp()
        if t is not None:
            return f"{t:.0f}°C"
    except Exception:
        pass
    try:
        import psutil

        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures(fahrenheit=False) or {}
            for key in ("coretemp", "k10temp", "acpitz", "cpu_thermal"):
                if key in temps and temps[key]:
                    cur = temps[key][0].current
                    if cur:
                        return f"{cur:.0f}°C"
    except Exception:
        pass
    t = _acpi_cpu_temp()
    if t is not None:
        return f"{t:.0f}°C"
    if _ACPI_TEMP["disabled"]:
        return f"{UNKNOWN} (cảm biến ACPI không phản hồi kịp)"
    return f"{UNKNOWN} (cần quyền Admin hoặc phần cứng không hỗ trợ)"


def get_ram_info() -> dict:
    import psutil

    info: dict = {
        "tong": UNKNOWN,
        "da_dung": UNKNOWN,
        "khe": [],
        "khe_trong": UNKNOWN,
        "kenh": UNKNOWN,
    }
    try:
        vm = psutil.virtual_memory()
        info["tong"] = bytes_to_human(vm.total)
        info["da_dung"] = f"{bytes_to_human(vm.used)} ({vm.percent:.0f}%)"
    except Exception:
        pass
    try:
        c = _wmi()
        sticks = []
        for m in c.Win32_PhysicalMemory():
            sticks.append(
                {
                    "dung_luong": bytes_to_human(getattr(m, "Capacity", None)),
                    "bus": f"{getattr(m, 'Speed', '?')} MHz" if getattr(m, "Speed", None) else UNKNOWN,
                    "hang": (getattr(m, "Manufacturer", "") or "").strip() or UNKNOWN,
                    "loai": _ddr_type(getattr(m, "SMBIOSMemoryType", 0)),
                    "part": (getattr(m, "PartNumber", "") or "").strip() or "",
                }
            )
        info["khe"] = sticks
        total_slots = UNKNOWN
        try:
            arr = c.Win32_PhysicalMemoryArray()
            if arr:
                total_slots = int(arr[0].MemoryDevices)
                used = len(sticks)
                info["khe_trong"] = f"{max(0, total_slots - used)} khe trống / {total_slots} khe"
        except Exception:
            info["khe_trong"] = UNKNOWN
        if len(sticks) == 1:
            info["kenh"] = "Single-channel (1 thanh RAM)"
        elif len(sticks) >= 2:
            info["kenh"] = f"Đa kênh ({len(sticks)} thanh) - kiểm tra BIOS nếu muốn chắc dual-channel"
    except Exception:
        pass
    return info


def _ddr_type(code: int) -> str:
    return {
        20: "DDR", 21: "DDR2", 22: "DDR2 FB-DIMM", 24: "DDR3", 26: "DDR4", 34: "DDR5",
    }.get(int(code or 0), f"Không rõ (code {code})")


def get_gpu_info() -> list[dict]:
    gpus: list[dict] = []
    try:
        c = _wmi()
        for g in c.Win32_VideoController():
            w, h = getattr(g, "CurrentHorizontalResolution", None), getattr(g, "CurrentVerticalResolution", None)
            raw_ram = getattr(g, "AdapterRAM", None)
            try:
                raw_ram = int(raw_ram) if raw_ram is not None else None
            except Exception:
                raw_ram = None
            if raw_ram is not None and raw_ram <= 0:  # 32-bit overflow -> bỏ
                raw_ram = None
            item = {
                "ten": (g.Name or "").strip() or UNKNOWN,
                "vram": bytes_to_human(raw_ram) if raw_ram else UNKNOWN,
                "driver": (getattr(g, "DriverVersion", "") or "").strip() or UNKNOWN,
                "driver_date": _date_from_wmi(getattr(g, "DriverDate", None)),
                "do_phan_giai": f"{w}x{h}" if w and h else UNKNOWN,
            }
            gpus.append(item)
        # VRAM thật của card rời đọc qua registry (AdapterRAM bị giới hạn 4GB)
        for item in gpus:
            try:
                vram = _vram_from_registry(item["ten"])
                if vram:
                    item["vram"] = bytes_to_human(vram)
            except Exception:
                pass
    except Exception:
        gpus.append({"ten": f"{UNKNOWN} (WMI lỗi)", "vram": UNKNOWN, "driver": UNKNOWN, "driver_date": UNKNOWN, "do_phan_giai": UNKNOWN})
    return gpus


def _vram_from_registry(name: str) -> int | None:
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\VIDEO")
        best = None
        i = 0
        while True:
            try:
                val_name, val_data, _ = winreg.EnumValue(key, i)
            except OSError:
                break
            i += 1
            if isinstance(val_data, str) and val_data.startswith("\\Registry\\Machine"):
                sub = val_data.replace("\\Registry\\Machine\\", "")
                try:
                    subkey = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub + r"\Video")
                    j = 0
                    while True:
                        try:
                            n2, v2, _ = winreg.EnumValue(subkey, j)
                        except OSError:
                            break
                        j += 1
                        if n2 in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            raw = v2 if isinstance(v2, bytes) else int(v2).to_bytes(8, "little", signed=False)
                            best = max(best or 0, int.from_bytes(raw, "little", signed=False))
                except OSError:
                    continue
        return best
    except Exception:
        return None


def get_disk_info() -> list[dict]:
    import psutil

    disks: list[dict] = []
    try:
        c = _wmi()
        physical = c.Win32_DiskDrive()
        for d in physical:
            item = {
                "ten": (d.Model or "").strip() or UNKNOWN,
                "hang": ((d.Model or "").split(" ")[0] if d.Model else UNKNOWN),
                "firmware": (getattr(d, "FirmwareRevision", "") or "").strip() or UNKNOWN,
                "dung_luong": bytes_to_human(getattr(d, "Size", None)),
                "loai": _disk_kind(d),
                "serial": (getattr(d, "SerialNumber", "") or "").strip() or "",
            }
            disks.append(item)
    except Exception:
        pass
    # gắn ổ logic (C:, D:) + dung lượng trống
    try:
        parts = psutil.disk_partitions()
        for p in parts:
            try:
                usage = psutil.disk_usage(p.mountpoint)
                entry = {
                    "ten": f"{p.device} ({p.fstype})",
                    "hang": "",
                    "firmware": "",
                    "dung_luong": f"{bytes_to_human(usage.total)} (còn trống {bytes_to_human(usage.free)})",
                    "loai": "Ổ logic",
                    "serial": "",
                }
                disks.append(entry)
            except Exception:
                continue
    except Exception:
        pass
    if not disks:
        disks.append({"ten": f"{UNKNOWN} (không có ổ nào đọc được)", "hang": "", "firmware": "", "dung_luong": UNKNOWN, "loai": UNKNOWN, "serial": ""})
    return disks


def _disk_kind(d: Any) -> str:
    try:
        media = (getattr(d, "MediaType", "") or "").lower()
        iface = (getattr(d, "InterfaceType", "") or "").lower()
        if "nvme" in iface or "nvme" in (getattr(d, "PNPDeviceID", "") or "").lower():
            return "NVMe SSD"
        if "ssd" in media or "solid" in media:
            return "SSD"
        if "fixed" in media or "hard" in media:
            return "HDD / ổ cứng"
        if "removable" in media:
            return "USB / tháo rời"
        return (getattr(d, "MediaType", "") or "Không rõ").strip()
    except Exception:
        return "Không rõ"


def get_monitor_info() -> dict:
    info: dict = {"do_phan_giai": UNKNOWN, "tan_so": UNKNOWN, "kich_thuoc": UNKNOWN, "so_man_hinh": UNKNOWN}
    # Dùng Win32 API qua ctypes (an toàn từ mọi thread, không cần Qt)
    try:
        import ctypes

        user32 = ctypes.windll.user32
        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
        monitors = user32.GetSystemMetrics(80)  # SM_CMONITORS
        if w and h:
            info["do_phan_giai"] = f"{w} x {h}"
            info["so_man_hinh"] = monitors or 1
    except Exception:
        pass
    try:
        import ctypes

        class DEVMODE(ctypes.Structure):
            _fields_ = [
                ("dmDeviceName", ctypes.c_wchar * 32),
                ("dmSpecVersion", ctypes.c_ushort),
                ("dmDriverVersion", ctypes.c_ushort),
                ("dmSize", ctypes.c_ushort),
                ("dmDriverExtra", ctypes.c_ushort),
                ("dmFields", ctypes.c_ulong),
                ("dmPositionX", ctypes.c_long),
                ("dmPositionY", ctypes.c_long),
                ("dmDisplayOrientation", ctypes.c_ulong),
                ("dmDisplayFixedOutput", ctypes.c_ulong),
                ("dmColor", ctypes.c_short),
                ("dmDuplex", ctypes.c_short),
                ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short),
                ("dmCollate", ctypes.c_short),
                ("dmFormName", ctypes.c_wchar * 32),
                ("dmLogPixels", ctypes.c_ushort),
                ("dmBitsPerPel", ctypes.c_ulong),
                ("dmPelsWidth", ctypes.c_ulong),
                ("dmPelsHeight", ctypes.c_ulong),
                ("dmDisplayFlags", ctypes.c_ulong),
                ("dmDisplayFrequency", ctypes.c_ulong),
                ("dmICMMethod", ctypes.c_ulong),
                ("dmICMIntent", ctypes.c_ulong),
                ("dmMediaType", ctypes.c_ulong),
                ("dmDitherType", ctypes.c_ulong),
                ("dmReserved1", ctypes.c_ulong),
                ("dmReserved2", ctypes.c_ulong),
                ("dmPanningWidth", ctypes.c_ulong),
                ("dmPanningHeight", ctypes.c_ulong),
            ]

        dm = DEVMODE()
        dm.dmSize = ctypes.sizeof(DEVMODE)
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):  # ENUM_CURRENT_SETTINGS
            info["tan_so"] = f"{dm.dmDisplayFrequency} Hz"
            try:
                dpi = ctypes.windll.user32.GetDpiForSystem() if hasattr(ctypes.windll.user32, "GetDpiForSystem") else 96
            except Exception:
                dpi = 96
            diag = ((dm.dmPelsWidth ** 2 + dm.dmPelsHeight ** 2) ** 0.5) / max(dpi or 96, 1)
            info["kich_thuoc"] = f"~{diag:.1f} inch (ước lượng)"
    except Exception:
        pass
    if info["do_phan_giai"] == UNKNOWN:
        try:
            c = _wmi()
            mons = c.Win32_DesktopMonitor()
            if mons:
                m = mons[0]
                w, h = getattr(m, "ScreenWidth", None), getattr(m, "ScreenHeight", None)
                info["do_phan_giai"] = f"{w} x {h}" if w and h else UNKNOWN
                info["so_man_hinh"] = len(mons)
        except Exception as e:
            info["do_phan_giai"] = f"{UNKNOWN} ({type(e).__name__})"
    return info


def get_battery_info() -> dict:
    import psutil

    info: dict = {
        "co_pin": False,
        "thiet_ke": UNKNOWN,
        "toi_da_hien_tai": UNKNOWN,
        "chai": UNKNOWN,
        "chu_ky": UNKNOWN,
        "trang_thai": UNKNOWN,
        "con_lai": UNKNOWN,
    }
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            info["co_pin"] = True
            info["con_lai"] = f"{bat.percent:.0f}%"
            info["trang_thai"] = "Đang sạc" if bat.power_plugged else "Đang dùng pin"
            if bat.secsleft not in (psutil.POWER_TIME_UNKNOWN, psutil.POWER_TIME_UNLIMITED):
                info["con_lai"] += f" (~{bat.secsleft // 3600}h{(bat.secsleft % 3600) // 60:02d} phút)"
    except Exception:
        pass
    try:
        c = _wmi()
        static = getattr(c, "BatteryStaticData", None)
        full = getattr(c, "BatteryFullChargedCapacity", None)
        status = getattr(c, "BatteryStatus", None)
        design = None
        if static and static():
            s0 = static()[0]
            design = int(getattr(s0, "DesignedCapacity", 0) or 0)
            info["co_pin"] = True
        if full and full():
            f0 = full()[0]
            mx = int(getattr(f0, "FullChargedCapacity", 0) or 0)
            if mx:
                info["toi_da_hien_tai"] = f"{mx} mWh"
                if design:
                    info["thiet_ke"] = f"{design} mWh"
                    wear = max(0.0, (1 - mx / design) * 100)
                    info["chai"] = f"{wear:.0f}%"
        if status and status():
            st = status()[0]
            cycles = getattr(st, "CycleCount", None)
            if cycles is not None:
                info["chu_ky"] = f"{int(cycles)} chu kỳ"
            charge = getattr(st, "ChargeRate", None)
            if charge:
                info["trang_thai"] = (info["trang_thai"] + f" (nạp {int(charge)} mW)").strip() if info["trang_thai"] != UNKNOWN else f"Nạp {int(charge)} mW"
    except Exception:
        pass
    return info


def get_network_info() -> dict:
    import psutil

    info: dict = {"cards": [], "ket_noi": UNKNOWN, "link_speed": UNKNOWN}
    try:
        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        for name, st in stats.items():
            if re.search(r"loopback|pseudo", name, re.I):
                continue
            mac = ""
            for a in addrs.get(name, []):
                if getattr(a, "family", None) == psutil.AF_LINK:
                    mac = a.address or ""
            kind = "Wi-Fi" if re.search(r"wi-?fi|wlan|wireless", name, re.I) else ("LAN" if re.search(r"ethernet|lan", name, re.I) else "")
            info["cards"].append(
                {
                    "ten": name,
                    "mac": mac or UNKNOWN,
                    "loai": kind or "Mạng",
                    "toc_do": f"{st.speed} Mbps" if getattr(st, "speed", 0) else UNKNOWN,
                    "ket_noi": "Đang kết nối" if st.isup else "Không kết nối",
                }
            )
        active = [c for c in info["cards"] if c["ket_noi"] == "Đang kết nối"]
        if active:
            info["link_speed"] = active[0]["toc_do"]
            info["ket_noi"] = f"{active[0]['ten']} ({active[0]['toc_do']})"
    except Exception:
        pass
    try:
        import urllib.request

        # chỉ đọc tên mạng đang nối: dùng netsh, không phát sinh traffic quốc tế
        out = _run("netsh wlan show interfaces", timeout=10)
        m = re.search(r"SSID\s*:\s*(.+)", out)
        if m:
            info["ket_noi"] = f"Wi-Fi: {m.group(1).strip()}"
    except Exception:
        pass
    return info


PERIPHERAL_LABELS = ["USB", "Bluetooth", "Camera", "Micro", "Loa/Tai nghe", "Máy in"]


def get_peripherals(entities: list | None = None) -> dict:
    result: dict = {k: [] for k in PERIPHERAL_LABELS}
    try:
        c = _wmi()
        # Nhận sẵn danh sách PnPEntity đã query (tránh query lại - mỗi lần ~3s)
        if entities is None:
            entities = c.Win32_PnPEntity()
        for e in entities:
            name = (getattr(e, "Name", "") or "").strip()
            if not name:
                continue
            cls = (getattr(e, "PNPClass", "") or "").lower()
            low = name.lower()
            status = (getattr(e, "Status", "") or "").lower()
            if status not in ("ok", ""):
                continue
            if "usb" in low and ("hub" not in low and "root" not in low) and "usb" in low:
                _append_unique(result["USB"], name)
            if "bluetooth" in low or cls == "bluetooth":
                _append_unique(result["Bluetooth"], name)
            if cls in ("camera", "image") and ("cam" in low or "webcam" in low):
                _append_unique(result["Camera"], name)
            if cls == "audioendpoint":
                if "micro" in low:
                    _append_unique(result["Micro"], name)
                elif "speaker" in low or "loa" in low or "headphone" in low:
                    _append_unique(result["Loa/Tai nghe"], name)
        for snd in c.Win32_SoundDevice():
            nm = (getattr(snd, "Name", "") or "").strip()
            if nm:
                _append_unique(result["Loa/Tai nghe"], nm)
        for pr in c.Win32_Printer():
            nm = (getattr(pr, "Name", "") or "").strip()
            if nm and "microsoft" not in nm.lower() and "pdf" not in nm.lower():
                _append_unique(result["Máy in"], nm)
    except Exception:
        return {k: [f"{UNKNOWN} (WMI lỗi)"] for k in PERIPHERAL_LABELS}
    for k in result:
        result[k] = result[k][:8] or ["(Không phát hiện thiết bị)"]
    return result


def _append_unique(lst: list, item: str) -> None:
    if item not in lst:
        lst.append(item)


def get_problem_devices(entities: list | None = None) -> list[dict]:
    """Thiết bị Device Manager đang lỗi / thiếu driver (dấu chấm than vàng)."""
    problems: list[dict] = []
    try:
        c = _wmi()
        if entities is None:
            entities = c.Win32_PnPEntity()
        for dev in entities:
            code = getattr(dev, "ConfigManagerErrorCode", 0)
            if code and int(code) not in (0,):
                problems.append(
                    {
                        "ten": (dev.Name or dev.Caption or "Thiết bị không tên").strip(),
                        "ma_loi": int(code),
                        "giai_thich": _error_code_vi(int(code)),
                    }
                )
    except Exception:
        problems.append({"ten": f"{UNKNOWN} (không truy vấn được Device Manager)", "ma_loi": -1, "giai_thich": ""})
    return problems


def _error_code_vi(code: int) -> str:
    return {
        1: "Thiết bị chưa được cấu hình đúng",
        3: "Driver bị lỗi hoặc hỏng",
        10: "Không khởi động được (thiếu driver)",
        12: "Thiếu tài nguyên",
        14: "Cần khởi động lại máy",
        18: "Cần cài lại driver",
        19: "Registry bị hỏng",
        22: "Thiết bị đã bị vô hiệu",
        24: "Thiết bị không có mặt / driver lỗi",
        28: "Chưa cài driver",
        31: "Windows không nạp được driver",
        43: "Thiết bị đã dừng (driver báo lỗi)",
        45: "Thiết bị chưa được kết nối",
    }.get(code, "Lỗi driver / thiết bị")


def get_estimated_age() -> dict:
    """Ước lượng tuổi máy: theo CPU đời nào, ngày BIOS, giờ chạy ổ cứng."""
    result = {"nam_san_xuat": UNKNOWN, "da_dung": UNKNOWN, "chi_tiet": []}
    years: list[int] = []
    try:
        c = _wmi()
        bios = c.Win32_BIOS()
        if bios and getattr(bios[0], "ReleaseDate", None):
            y = int(str(bios[0].ReleaseDate)[:4])
            if 2000 <= y <= _dt.date.today().year:
                years.append(y)
                result["chi_tiet"].append(f"Ngày BIOS: {y}")
    except Exception:
        pass
    try:
        cpu = platform.processor() or ""
        m = re.search(r"i[3579]-(\d{4,5})", cpu)
        if m:
            gen = int(str(m.group(1))[:2]) if len(m.group(1)) >= 5 else int(str(m.group(1))[0:1])
            # i5-14400F: "14" -> gen 14; i7-7700HQ: "7700" -> gen 7
            series = int(m.group(1))
            gen = series // 1000 if series >= 1000 else series // 100
            if 2 <= gen <= 30:
                launch = {2: 2011, 3: 2012, 4: 2013, 5: 2014, 6: 2015, 7: 2016, 8: 2017, 9: 2018, 10: 2019, 11: 2020, 12: 2021, 13: 2022, 14: 2023, 15: 2024}.get(gen)
                if launch:
                    years.append(launch)
                    result["chi_tiet"].append(f"CPU Intel thế hệ {gen} (~{launch})")
        elif re.search(r"Ryzen", cpu, re.I):
            m2 = re.search(r"Ryzen\s+\d\s+(\d{4})", cpu)
            if m2:
                series = m2.group(1)
                gen = int(series[0])
                launch = {1: 2017, 2: 2018, 3: 2019, 4: 2020, 5: 2021, 6: 2022, 7: 2023, 8: 2024, 9: 2024}.get(gen)
                if launch:
                    years.append(launch)
                    result["chi_tiet"].append(f"CPU AMD Ryzen {gen}xxx (~{launch})")
    except Exception:
        pass
    try:
        c = _wmi()
        for d in c.Win32_DiskDrive() or []:
            pw = int(getattr(d, "PowerOnHours", 0) or 0)
            if pw > 0:
                years.append(_dt.date.today().year - max(1, pw // 2500))
                result["chi_tiet"].append(f"Ổ {d.Model}: {pw} giờ chạy")
                break
    except Exception:
        pass
    if years:
        est = int(sum(years) / len(years))
        est = min(est, _dt.date.today().year)
        result["nam_san_xuat"] = f"~{est}"
        used = _dt.date.today().year - est
        result["da_dung"] = f"~{max(used, 0)} năm" if used > 0 else "máy còn mới (< 1 năm)"
    return result


def collect_overview() -> dict:
    """Gói toàn bộ thông tin tổng quan (chạy trong thread)."""
    # Query PnPEntity đúng 1 lần (~3s) rồi chia sẻ cho ngoại vi + driver lỗi
    entities: list = []
    try:
        entities = _wmi().Win32_PnPEntity()
    except Exception:
        entities = []
    result = {
        "may": get_machine_info(),
        "windows": get_windows_info(),
        "cpu": get_cpu_info(),
        "ram": get_ram_info(),
        "gpu": get_gpu_info(),
        "o_cung": get_disk_info(),
        "man_hinh": get_monitor_info(),
        "pin": get_battery_info(),
        "mang": get_network_info(),
        "ngoai_vi": get_peripherals(entities),
        "driver_loi": get_problem_devices(entities),
        "tuoi_may": get_estimated_age(),
    }
    return result


if __name__ == "__main__":
    import json
    import time as _t

    try:  # console Windows mặc định cp1252 -> ép utf-8 để in tiếng Việt
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    t0 = _t.time()
    data = collect_overview()
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    print(f"\n=== Quét xong trong {_t.time() - t0:.1f}s ===")
