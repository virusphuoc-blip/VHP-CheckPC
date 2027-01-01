"""Đọc SMART ổ cứng qua PowerShell Get-StorageReliabilityCounter / Get-PhysicalDisk.

Không cần admin cho thông số cơ bản (sức khỏe, giờ chạy, nhiệt độ).
SMART attribute chi tiết (bad sector, lỗi đọc/ghi) cần admin -> trả NEED_ADMIN.

Vì sao trước đây "lúc chạy lúc không": cả ổ lẫn counter chi tiết nằm chung một
script PowerShell duy nhất. Chỉ cần MỘT truy vấn con treo vài chục giây (ổ HDD
ngủ đông, USB, antivirus quét powershell.exe, Storage service chậm...) là cả
script vượt thời gian chờ, stdout rỗng và mất trắng kết quả. Thêm nữa, JSON
được parse "được ăn cả, ngã về không": một dòng rác lẫn vào stdout là hỏng hết.
Ở đây:
- tách truy vấn NHANH (danh sách ổ) khỏi truy vấn CHẬM (counter) để phần chậm
  hỏng không kéo phần nhanh theo;
- thử lại 1 lần khi lỗi nhanh, có fallback Win32_DiskDrive (không phụ thuộc
  Storage module);
- ép UTF-8 để tên ổ tiếng Việt không bị lỗi font;
- parse JSON chịu rác (bỏ qua cảnh báo đứng trước JSON).
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from typing import Any

NEED_ADMIN = "Cần quyền Admin"
UNKNOWN = "Không đọc được"

# Tiền tố bắt buộc: UTF-8 cho stdout + không dừng vì lỗi không nghiêm trọng
_PS_PREFIX = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
    "$ProgressPreference = 'SilentlyContinue'; "
    "$ErrorActionPreference = 'SilentlyContinue'; "
)


def _ps(script: str, timeout: int = 60) -> str:
    """Chạy PowerShell, trả stdout (rỗng nếu lỗi/timeout). Không bao giờ ném exception."""
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        r = subprocess.run(
            ["powershell", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _PS_PREFIX + script],
            capture_output=True,
            timeout=timeout,
            creationflags=flags,
        )
        return (r.stdout or b"").decode("utf-8", errors="replace").strip()
    except Exception:
        return ""


def _parse_json_lenient(raw: str) -> Any:
    """Parse JSON kể cả khi có rác/cảnh báo đứng trước (bỏ qua phần đầu)."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        pass
    dec = json.JSONDecoder()
    for i, ch in enumerate(raw):
        if ch in "[{":
            try:
                obj, _ = dec.raw_decode(raw[i:])
                return obj
            except ValueError:
                continue
    return None


def _ps_json(script: str, timeout: int) -> Any:
    """Chạy script trả JSON (parse chịu rác)."""
    return _parse_json_lenient(_ps(script, timeout))


def is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ------------------------------------------------------------------ truy vấn nhanh: danh sách ổ
_WIN32_DISKS_SCRIPT = r"""
$out = @()
foreach ($d in Get-CimInstance -ClassName Win32_DiskDrive -ErrorAction SilentlyContinue) {
  $out += [PSCustomObject]@{
    DeviceId     = "$($d.Index)"
    FriendlyName = $d.Model
    MediaType    = "$($d.MediaType)"
    HealthStatus = ""
    Size         = $d.Size
    BusType      = "$($d.InterfaceType)"
  }
}
$out | ConvertTo-Json -Depth 3 -Compress
"""


_DISKS_SCRIPT = r"""
$out = @()
try {
  foreach ($d in Get-PhysicalDisk -ErrorAction Stop) {
    $out += [PSCustomObject]@{
      DeviceId     = "$($d.DeviceId)"
      FriendlyName = $d.FriendlyName
      MediaType    = "$($d.MediaType)"
      HealthStatus = "$($d.HealthStatus)"
      Size         = $d.Size
      BusType      = "$($d.BusType)"
    }
  }
} catch {}
if ($out.Count -eq 0) {
  # Storage module hỏng/không có -> đọc thẳng qua WMI cũ (vẫn được tên ổ)
  foreach ($d in Get-CimInstance -ClassName Win32_DiskDrive) {
    $out += [PSCustomObject]@{
      DeviceId     = "$($d.Index)"
      FriendlyName = $d.Model
      MediaType    = "$($d.MediaType)"
      HealthStatus = ""
      Size         = $d.Size
      BusType      = "$($d.InterfaceType)"
    }
  }
}
$out | ConvertTo-Json -Depth 3 -Compress
"""


# ------------------------------------------------------------------ truy vấn chậm: counter chi tiết
_COUNTERS_SCRIPT = r"""
$fail = @()
try {
  $fail = @(Get-CimInstance -Namespace root\wmi -ClassName MSStorageDriver_FailurePredictStatus -OperationTimeoutSec 5 -ErrorAction Stop)
} catch {}
$out = @()
foreach ($d in Get-PhysicalDisk) {
  $rel = $null
  try { $rel = $d | Get-StorageReliabilityCounter -ErrorAction Stop } catch {}
  $wmi = $fail | Where-Object { $_.InstanceName -like "*$($d.PNPDeviceID)*" } | Select-Object -First 1
  if (-not $wmi) { $wmi = $fail | Where-Object { $_.InstanceName -like "*Disk$($d.DeviceId)*" } | Select-Object -First 1 }
  $out += [PSCustomObject]@{
    DeviceId        = "$($d.DeviceId)"
    Wear            = if ($rel) { $rel.Wear } else { $null }
    Temperature     = if ($rel) { $rel.Temperature } else { $null }
    PowerOnHours    = if ($rel) { $rel.PowerOnHours } else { $null }
    ReadErrors      = if ($rel) { $rel.ReadErrorsTotal } else { $null }
    WriteErrors     = if ($rel) { $rel.WriteErrorsTotal } else { $null }
    StartStopCycles = if ($rel) { $rel.StartStopCycleCount } else { $null }
    PowerCycleCount = if ($rel) { $rel.PowerCycleCount } else { $null }
    PredictFailure  = if ($wmi) { [bool]$wmi.PredictFailure } else { $null }
  }
}
$out | ConvertTo-Json -Depth 3 -Compress
"""


def _as_list(data: Any) -> list[dict]:
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def _query_disks() -> list[dict]:
    """Danh sách ổ bền bỉ với ngân sách thời gian có hạn (tổng tối đa ~70s).

    Get-PhysicalDisk có thể TREO vài chục giây khi ổ HDD đang ngủ đông hoặc ổ
    sắp hỏng (hay gặp khi chạy Admin vì truy vấn sức khỏe thật sự chạm vào ổ).
    Vì vậy: Storage trước -> fallback Win32_DiskDrive nhanh -> thử lại Storage.
    """
    disks = _as_list(_ps_json(_DISKS_SCRIPT, timeout=25))
    if disks:
        return disks
    disks = _as_list(_ps_json(_WIN32_DISKS_SCRIPT, timeout=15))
    if disks:
        return disks
    return _as_list(_ps_json(_DISKS_SCRIPT, timeout=30))


def _query_counters() -> dict[str, dict]:
    counters = _as_list(_ps_json(_COUNTERS_SCRIPT, timeout=30))
    return {str(c.get("DeviceId", "")): c for c in counters}


def get_smart_summary() -> list[dict]:
    """Sức khỏe từng ổ + các chỉ số tin cậy cơ bản (không cần admin)."""
    admin = is_admin()
    box: dict = {}

    def _counters_job() -> None:
        try:
            box["counters"] = _query_counters()
        except Exception:
            box["counters"] = {}

    # Counter chạy SONG SONG với danh sách ổ để tổng thời gian = max, không phải tổng
    # (mỗi script PowerShell đều có timeout riêng nên không vượt watchdog 120s).
    th = threading.Thread(target=_counters_job, daemon=True)
    th.start()
    raw_disks = _query_disks()
    th.join()
    counters = (box.get("counters") or {}) if raw_disks else {}
    disks = [_norm_disk(d, counters.get(str(d.get("DeviceId", ""))), admin) for d in raw_disks]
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


def _norm_disk(d: dict, counter: dict | None, admin: bool = False) -> dict:
    def _num(v: Any) -> float | None:
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    na = NEED_ADMIN if not admin else UNKNOWN  # counter bị chặn khi thiếu quyền
    c = counter or {}
    wear = _num(c.get("Wear"))
    health = (d.get("HealthStatus") or "").strip()
    health_pct = None
    if wear is not None:
        health_pct = max(0.0, min(100.0, 100.0 - wear))
    elif health == "Healthy":
        health_pct = 100.0
    elif health in ("Warning", "Unhealthy"):
        health_pct = 50.0
    temp = _num(c.get("Temperature"))
    if temp is not None and temp <= 0:  # 0 = ổ không hỗ trợ cảm biến
        temp = None
    hours = _num(c.get("PowerOnHours"))
    cycles = _num(c.get("PowerCycleCount"))
    read_err = _num(c.get("ReadErrors"))
    write_err = _num(c.get("WriteErrors"))
    predict = c.get("PredictFailure")
    if predict is True:
        smart_warn = "CẢNH BÁO: ổ dự báo sắp hỏng!"
    elif predict is False:
        smart_warn = "OK"
    else:
        smart_warn = UNKNOWN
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
        "canh_bao_smart": smart_warn,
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
      if ($bytes.Length -lt 362) { continue }
      $res = @()
      for ($i = 2; $i -lt 362; $i += 12) {
        $id = $bytes[$i]
        if ($id -eq 0) { continue }
        # raw 6 byte little-endian (48-bit)
        $raw = 0
        for ($k = 5; $k -ge 0; $k--) { $raw = $raw * 256 + $bytes[$i + $k] }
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
    data = _as_list(_ps_json(script, timeout=50))
    result = []
    names = {5: "Reallocated sectors (bad sector)", 187: "Uncorrectable errors", 188: "Command timeout",
             197: "Pending sectors", 198: "Offline uncorrectable", 9: "Giờ chạy", 12: "Số lần bật nguồn",
             194: "Nhiệt độ"}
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
