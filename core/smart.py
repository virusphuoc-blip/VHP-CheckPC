"""Đọc SMART ổ cứng qua PowerShell Get-StorageReliabilityCounter / Get-PhysicalDisk.

Không cần admin cho thông số cơ bản (sức khỏe, giờ chạy, nhiệt độ).
SMART attribute chi tiết (bad sector, lỗi đọc/ghi) cần admin -> trả NEED_ADMIN.
"""
from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

NEED_ADMIN = "NEED_ADMIN"
UNKNOWN = "Không đọc được"


def _ps(script: str, timeout: int = 30) -> str:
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


def is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_smart_summary() -> list[dict]:
    """Sức khỏe từng ổ + các chỉ số tin cậy cơ bản (không cần admin)."""
    disks: list[dict] = []
    script = r"""
$out = @()
$fail = @()
try { $fail = @(Get-CimInstance -Namespace root\wmi -ClassName MSStorageDriver_FailurePredictStatus -ErrorAction Stop) } catch {}
foreach ($d in Get-PhysicalDisk) {
  $rel = $null
  try { $rel = $d | Get-StorageReliabilityCounter -ErrorAction Stop } catch {}
  $wmi = $fail | Where-Object { $_.InstanceName -like "*$($d.DeviceId)*" } | Select-Object -First 1
  $out += [PSCustomObject]@{
    FriendlyName    = $d.FriendlyName
    MediaType       = "$($d.MediaType)"
    HealthStatus    = "$($d.HealthStatus)"
    Size            = $d.Size
    BusType         = "$($d.BusType)"
    Wear            = if ($rel) { $rel.Wear } else { $null }
    Temperature     = if ($rel) { $rel.Temperature } else { $null }
    PowerOnHours    = if ($rel) { $rel.PowerOnHours } else { $null }
    ReadErrors      = if ($rel) { $rel.ReadErrorsTotal } else { $null }
    WriteErrors     = if ($rel) { $rel.WriteErrorsTotal } else { $null }
    StartStopCycles = if ($rel) { $rel.StartStopCycleCount } else { $null }
    PowerCycleCount = if ($rel) { $rel.PowerCycleCount } else { $null }
    PredictFailure  = if ($wmi) { $wmi.PredictFailure } else { $null }
  }
}
$out | ConvertTo-Json -Depth 3 -Compress
"""
    raw = _ps(script)
    admin = is_admin()
    try:
        data = json.loads(raw) if raw else []
        if isinstance(data, dict):
            data = [data]
    except Exception:
        data = []
    for d in data:
        disks.append(_norm_disk(d, admin))
    if not disks:
        disks.append(
            {
                "ten": f"{UNKNOWN} (không truy vấn được Storage)",
                "loai": UNKNOWN,
                "suc_khoe": UNKNOWN,
                "suc_khoe_pct": None,
                "nhiet_do": UNKNOWN,
                "gio_chay": UNKNOWN,
                "lan_bat_tat": UNKNOWN,
                "loi_doc_ghi": UNKNOWN,
                "bad_sector": NEED_ADMIN,
                "canh_bao_smart": UNKNOWN,
            }
        )
    return disks


def _norm_disk(d: dict, admin: bool = False) -> dict:
    def _num(v: Any) -> float | None:
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    na = NEED_ADMIN if not admin else UNKNOWN  # counter bị chặn khi thiếu quyền
    wear = _num(d.get("Wear"))
    health = (d.get("HealthStatus") or "").strip()
    health_pct = None
    if wear is not None:
        health_pct = max(0.0, 100.0 - wear)
    elif health == "Healthy":
        health_pct = 100.0
    elif health in ("Warning", "Unhealthy"):
        health_pct = 50.0
    temp = _num(d.get("Temperature"))
    hours = _num(d.get("PowerOnHours"))
    cycles = _num(d.get("PowerCycleCount"))
    read_err = _num(d.get("ReadErrors"))
    write_err = _num(d.get("WriteErrors"))
    predict = d.get("PredictFailure")
    return {
        "ten": (d.get("FriendlyName") or UNKNOWN).strip(),
        "loai": (d.get("MediaType") or "").strip() or UNKNOWN,
        "suc_khoe": health or UNKNOWN,
        "suc_khoe_pct": health_pct,
        "nhiet_do": f"{temp:.0f}°C" if temp is not None else na,
        "gio_chay": f"{hours:.0f} giờ" if hours is not None else na,
        "lan_bat_tat": f"{cycles:.0f} lần" if cycles is not None else na,
        "loi_doc_ghi": f"đọc {read_err:.0f}, ghi {write_err:.0f}" if read_err is not None or write_err is not None else na,
        "bad_sector": NEED_ADMIN,
        "canh_bao_smart": ("CẢNH BÁO: ổ dự báo sắp hỏng!" if predict else ("OK" if predict is False else UNKNOWN)),
    }


def get_smart_detail_admin() -> list[dict]:
    """SMART attribute chi tiết (bad sector, giờ chạy chính xác) - cần admin."""
    if not is_admin():
        return []
    script = r"""
$out = @()
foreach ($d in Get-PhysicalDisk) {
  $pnp = "$($d.PNPDeviceID)"
  try {
    $attrs = Get-CimInstance -Namespace root\wmi -ClassName MSStorageDriver_FailurePredictData -ErrorAction Stop | Where-Object { $_.InstanceName -like "*$pnp*" } | Select-Object -First 1
    if ($attrs) {
      $bytes = $attrs.VendorSpecific
      $res = @()
      for ($i = 2; $i -lt 362; $i += 12) {
        $id = $bytes[$i]
        if ($id -eq 0) { continue }
        $raw = ($bytes[$i+5]) + ($bytes[$i+6] * 256) + ($bytes[$i+7] * 65536) + ($bytes[$i+8] * 16777216)
        if ($id -in 5, 187, 188, 197, 198, 9, 12, 194) {
          $res += [PSCustomObject]@{ Id = $id; Raw = $raw }
        }
      }
      $out += [PSCustomObject]@{ Disk = $d.FriendlyName; Attrs = $res }
    }
  } catch {}
}
$out | ConvertTo-Json -Depth 4 -Compress
"""
    raw = _ps(script, timeout=40)
    result = []
    try:
        data = json.loads(raw) if raw else []
        if isinstance(data, dict):
            data = [data]
    except Exception:
        data = []
    names = {5: "Reallocated sectors (bad sector)", 187: "Uncorrectable errors", 188: "Command timeout", 197: "Pending sectors", 198: "Offline uncorrectable", 9: "Giờ chạy", 12: "Số lần bật nguồn", 194: "Nhiệt độ"}
    for d in data:
        attrs = {}
        for a in d.get("Attrs") or []:
            label = names.get(int(a.get("Id", 0)))
            if label:
                attrs[label] = a.get("Raw")
        result.append({"ten": d.get("Disk"), "attrs": attrs})
    return result


def smart_verdict(disk: dict) -> tuple[str, str]:
    """Trả về (mức độ, giải thích tiếng Việt): tot / canh_bao / xau."""
    pct = disk.get("suc_khoe_pct")
    loai = (disk.get("loai") or "").upper()
    warn = (disk.get("canh_bao_smart") or "")
    if "CẢNH BÁO" in warn:
        return "xau", "SMART dự báo ổ sắp hỏng. Thay ổ ngay, tránh mất dữ liệu."
    if pct is None:
        return "canh_bao", "Không đọc được sức khỏe ổ. Nên kiểm tra thêm bằng CrystalDiskInfo."
    if "SSD" in loai and pct < 80:
        return "xau", f"SSD chỉ còn {pct:.0f}% sức khỏe. Ổ sắp hỏng, nên trừ tiền hoặc thay ổ."
    if "HDD" in loai and pct < 70:
        return "xau", f"HDD chỉ còn {pct:.0f}% sức khỏe. Nguy cơ hỏng cao."
    if pct < 90:
        return "canh_bao", f"Sức khỏe ổ {pct:.0f}%. Còn dùng được nhưng nên sao lưu dữ liệu."
    return "tot", f"Sức khỏe ổ tốt ({pct:.0f}%)."


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("Admin:", is_admin())
    for d in get_smart_summary():
        print(json.dumps(d, ensure_ascii=False, indent=1))
        print("->", smart_verdict(d))
    if is_admin():
        print(json.dumps(get_smart_detail_admin(), ensure_ascii=False, indent=1))
