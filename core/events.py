"""Đọc Event Log: đếm BSOD, tắt máy đột ngột, lỗi ổ cứng 30 ngày gần nhất."""
from __future__ import annotations

import json
import subprocess
import sys

UNKNOWN = "Không đọc được"


def _ps(script: str, timeout: int = 60) -> str:
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=flags,
            errors="replace",
        )
        return (r.stdout or "").strip()
    except Exception:
        return ""


def get_crash_history() -> dict:
    """Đếm trong 30 ngày: BSOD (Event 1001 BugCheck + Event 41 Kernel-Power), lỗi ổ (Event 7/11 disk, 153) ."""
    script = r"""
$since = (Get-Date).AddDays(-30)
$bsod = 0
$kernelPower = 0
$diskErr = 0
try {
  $bsod = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=1001; StartTime=$since} -ErrorAction SilentlyContinue |
    Where-Object { $_.ProviderName -like '*BugCheck*' -or $_.Message -like '*bugcheck*' -or $_.Message -like '*BlueScreen*' }).Count
} catch {}
try {
  $kernelPower = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=41; StartTime=$since} -ErrorAction SilentlyContinue).Count
} catch {}
try {
  $diskErr = @(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='disk'; StartTime=$since} -ErrorAction SilentlyContinue).Count
} catch {}
try {
  $diskErr += @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=153; StartTime=$since} -ErrorAction SilentlyContinue).Count
} catch {}
[PSCustomObject]@{ BSOD = $bsod; KernelPower = $kernelPower; DiskErrors = $diskErr } | ConvertTo-Json -Compress
"""
    raw = _ps(script, timeout=90)
    result = {"bsod_30_ngay": UNKNOWN, "tat_dot_ngot_30_ngay": UNKNOWN, "loi_o_cung_30_ngay": UNKNOWN, "chi_tiet": ""}
    try:
        data = json.loads(raw)
        result["bsod_30_ngay"] = int(data.get("BSOD") or 0)
        result["tat_dot_ngot_30_ngay"] = int(data.get("KernelPower") or 0)
        result["loi_o_cung_30_ngay"] = int(data.get("DiskErrors") or 0)
    except Exception:
        result["chi_tiet"] = f"{UNKNOWN} (Event Log bị chặn hoặc rỗng)"
    return result


def crash_verdict(hist: dict) -> tuple[str, str]:
    def _n(key: str) -> int:
        v = hist.get(key)
        return v if isinstance(v, int) else -1

    bsod = _n("bsod_30_ngay")
    power = _n("tat_dot_ngot_30_ngay")
    disk = _n("loi_o_cung_30_ngay")
    if bsod < 0 and power < 0:
        return "canh_bao", "Không đọc được lịch sử lỗi. Có thể Event Log bị tắt."
    if bsod >= 5 or power >= 10 or disk >= 5:
        return "xau", f"Nhiều lỗi 30 ngày qua: {bsod} BSOD, {power} lần tắt đột ngột, {disk} lỗi ổ. Máy có vấn đề phần cứng/driver."
    if bsod >= 1 or power >= 3 or disk >= 1:
        return "canh_bao", f"30 ngày qua: {bsod} BSOD, {power} lần tắt đột ngột, {disk} lỗi ổ. Nên theo dõi thêm."
    return "tot", "30 ngày qua không có BSOD, tắt đột ngột hay lỗi ổ nào. Máy ổn định."


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    h = get_crash_history()
    print(json.dumps(h, ensure_ascii=False, indent=1))
    print("->", crash_verdict(h))
