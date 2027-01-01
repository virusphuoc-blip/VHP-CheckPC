"""Test RAM nâng cao: nhiều thuật toán, nhiều lượt, báo lỗi tới từng byte.

Hai phạm vi test:
1. TRONG Windows (ram_test_advanced): chỉ với tới vùng RAM còn trống nên không
   đụng vùng hệ điều hành đang dùng - vẫn đủ phát hiện thanh RAM lỗi.
2. NGOÀI Windows (Windows Memory Diagnostic / MemTest86 chạy từ USB): kiểm tra
   TOÀN BỘ RAM kể cả vùng Windows đang chiếm - kết quả chắc chắn nhất.

Thuật toán (mỗi khối 64 KB):
- solid:   mẫu hằng 00/FF/AA/55/33/CC/0F/F0 - bắt lỗi kẹt bit (stuck-at).
- checker: checkerboard 55/AA và đảo - bắt lỗi dính bit lân cận.
- walking: walking-1 xoay vòng qua mọi vị trí bit - bắt lỗi địa chỉ bit.
- address: mỗi khối ghi chính địa chỉ của nó - bắt lỗi chập địa chỉ (alias).
- random:  dữ liệu ngẫu nhiên khác nhau từng khối - bắt lỗi dữ liệu phụ thuộc mẫu.
"""
from __future__ import annotations

import random
import struct
import subprocess
import sys
import threading
import time
from typing import Callable

UNIT = 64 * 1024  # 64 KB

TEST_LABELS = {
    "solid": "Mẫu hằng (00/FF/AA/55...)",
    "checker": "Checkerboard + đảo",
    "walking": "Walking-1 (từng bit)",
    "address": "Địa chỉ trong dữ liệu",
    "random": "Mẫu ngẫu nhiên",
}
DEFAULT_TESTS = ("solid", "checker", "walking", "address", "random")

_SOLID_VALUES = (0x00, 0xFF, 0xAA, 0x55, 0x33, 0xCC, 0x0F, 0xF0)
_CHECKER_A = (b"\x55\xAA" * (UNIT // 2))
_CHECKER_B = (b"\xAA\x55" * (UNIT // 2))
_WALK_BASE = bytes(1 << (i % 8) for i in range(UNIT))
_ADDR_WORDS = UNIT // 8


def _expected_block(test: str, unit: int, seed: int) -> bytes:
    """Khối 64 KB kỳ vọng - tất cả phép dựng đều chạy ở tốc độ C của Python."""
    if test == "solid":
        return bytes([_SOLID_VALUES[unit % len(_SOLID_VALUES)]]) * UNIT
    if test == "checker":
        return _CHECKER_A if unit % 2 == 0 else _CHECKER_B
    if test == "walking":
        r = unit % 8
        return _WALK_BASE[r:] + _WALK_BASE[:r]
    if test == "address":
        return struct.pack("<Q", unit * UNIT) * _ADDR_WORDS
    # random
    return random.Random(seed ^ (unit * 2654435761)).randbytes(UNIT)


def _first_diff(a: bytes | bytearray, b: bytes, n: int) -> int:
    """Vị trí byte lệch đầu tiên (chia đôi bằng so sánh slice - luôn C speed)."""
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if a[lo:mid + 1] == b[lo:mid + 1]:
            lo = mid + 1
        else:
            hi = mid
    return lo


def available_ram() -> dict:
    """Dung lượng RAM thật của máy + phần còn trống (test được ngay trong Windows)."""
    import psutil

    vm = psutil.virtual_memory()
    return {"tong": vm.total, "trong": vm.available, "da_dung": vm.used, "pct_da_dung": vm.percent}


def ram_test_advanced(
    size_mb: int = 256,
    passes: int = 2,
    tests: tuple[str, ...] | list[str] | None = None,
    stop: threading.Event | None = None,
    on_progress: Callable[[int, str], None] | None = None,
) -> dict:
    """Ghi/đọc nhiều mẫu trên vùng RAM trống, so khớp để tìm lỗi bit.

    on_progress(phần_trăm, mô_tả) được gọi từ thread chạy test.
    """
    stop = stop or threading.Event()
    tests = tuple(tests or DEFAULT_TESTS)
    tests = tuple(t for t in tests if t in TEST_LABELS) or DEFAULT_TESTS
    passes = max(1, min(int(passes), 10))

    # Không bao giờ lấy quá RAM đang trống (chừa 10% cho Windows + trình duyệt)
    info = available_ram()
    max_bytes = max(int(info["trong"] * 0.9), UNIT)
    size = max(int(size_mb), 4) * 1024 * 1024
    clamped = False
    if size > max_bytes:
        size = max_bytes
        clamped = True
    size -= size % UNIT
    n_units = max(size // UNIT, 1)
    seed = random.randrange(1 << 30)
    t0 = time.time()

    try:
        buf = bytearray(n_units * UNIT)
    except MemoryError:
        return {"muc": "canh_bao", "ket_luan": "Không đủ RAM trống để test. Hãy đóng bớt ứng dụng rồi thử lại.",
                "loi": -1, "chi_tiet_loi": [], "giay": round(time.time() - t0, 1), "mb": 0,
                "passes": passes, "tests": list(tests)}

    total_steps = n_units * len(tests) * passes * 2  # 2 pha: ghi + đọc lại
    step = 0
    errors: list[dict] = []
    total_errors = 0
    stopped = False

    def progress(label: str) -> None:
        if on_progress:
            on_progress(min(99, int(step / total_steps * 100)), label)

    try:
        for p in range(1, passes + 1):
            if stop.is_set():
                stopped = True
                break
            for test in tests:
                if stop.is_set():
                    stopped = True
                    break
                # pha ghi
                for u in range(n_units):
                    if stop.is_set():
                        stopped = True
                        break
                    off = u * UNIT
                    buf[off:off + UNIT] = _expected_block(test, u, seed)
                    step += 1
                    if u & 15 == 0:
                        progress(f"Lượt {p}/{passes} - {TEST_LABELS[test]}: đang ghi")
                if stopped:
                    break
                # pha đọc lại + so khớp (dữ liệu đã nằm khắp RAM, không chỉ cache)
                for u in range(n_units):
                    if stop.is_set():
                        stopped = True
                        break
                    off = u * UNIT
                    exp = _expected_block(test, u, seed)
                    if buf[off:off + UNIT] != exp:
                        bad = off + _first_diff(buf[off:off + UNIT], exp, UNIT)
                        total_errors += 1
                        if len(errors) < 20:
                            errors.append({
                                "thuat_toan": TEST_LABELS[test],
                                "luot": p,
                                "dia_chi": f"0x{bad:08X} ({(bad / 1024 / 1024):.1f} MB)",
                                "mong_doi": f"0x{exp[bad - off]:02X}",
                                "doc_duoc": f"0x{buf[bad]:02X}",
                            })
                    step += 1
                    if u & 15 == 0:
                        progress(f"Lượt {p}/{passes} - {TEST_LABELS[test]}: đang kiểm tra")
    finally:
        del buf

    mb = n_units * UNIT / 1024 / 1024
    secs = round(time.time() - t0, 1)
    note = " (đã dừng sớm)" if stopped else ""
    if clamped:
        note += f" (giới hạn {mb:.0f} MB theo RAM trống)"
    if total_errors:
        res = {
            "muc": "xau",
            "ket_luan": f"PHÁT HIỆN {total_errors} khối lỗi bộ nhớ{note}! RAM có vấn đề, nên thay thanh RAM "
                        f"(thử từng thanh một để biết thanh nào hỏng). {secs}s.",
        }
    elif stopped:
        res = {"muc": "khong_ro", "ket_luan": f"Đã dừng trước khi test xong{note}. Kết quả chưa đầy đủ, nên chạy lại.", }
    else:
        res = {"muc": "tot", "ket_luan": f"RAM ổn định: {mb:.0f} MB × {passes} lượt × {len(tests)} thuật toán, "
                                        f"không lỗi ({secs}s).{note}"}
    res.update({"loi": total_errors, "chi_tiet_loi": errors, "giay": secs, "mb": round(mb),
                "passes": passes, "tests": list(tests)})
    return res


# ------------------------------------------------------------------ công cụ ngoài Windows
def launch_windows_memory_diagnostic() -> str:
    """Mở Windows Memory Diagnostic - test TOÀN BỘ RAM khi khởi động lại máy."""
    if sys.platform != "win32":
        return "Chỉ hỗ trợ Windows."
    try:
        subprocess.Popen(["mdsched.exe"])
        return ("Đã mở Windows Memory Diagnostic. Chọn 'Restart now and check for problems' để máy "
                "khởi động lại và test toàn bộ RAM (mất khoảng 10-30 phút). Kết quả xem lại trong "
                "ứng dụng này sau khi vào lại Windows.")
    except Exception as e:
        return f"Không mở được mdsched.exe: {type(e).__name__}: {e}"


def read_memory_diagnostic_results() -> list[dict]:
    """Đọc kết quả các lần chạy Windows Memory Diagnostic từ Event Log."""
    script = r"""
$out = @()
try {
  $ev = Get-WinEvent -FilterHashtable @{ LogName='System'; ProviderName='Microsoft-Windows-MemoryDiagnostics-Results' } -MaxEvents 5 -ErrorAction Stop
  foreach ($e in $ev) {
    $props = @()
    foreach ($p in $e.Properties) { if ($null -ne $p.Value) { $props += "$($p.Value)" } }
    $out += [PSCustomObject]@{
      ThoiGian = $e.TimeCreated.ToString('dd/MM/yyyy HH:mm')
      MaSuKien = $e.Id
      KetQua   = ($e.Message -replace "`r`n", ' ')
      ChiTiet  = ($props -join '; ')
    }
  }
} catch {}
$out | ConvertTo-Json -Depth 3 -Compress
"""
    from core.smart import _as_list, _parse_json_lenient, _ps

    return _as_list(_parse_json_lenient(_ps(script, timeout=25)))


def list_removable_drives() -> list[dict]:
    """USB / thẻ nhớ đang cắm - nơi ghi MemTest86 để test RAM ngoài Windows."""
    import psutil

    out: list[dict] = []
    try:
        parts = psutil.disk_partitions(all=False)
    except Exception:
        return out
    for p in parts:
        opts = (p.opts or "").lower()
        if "removable" not in opts and p.fstype.upper() not in ("FAT", "FAT32", "EXFAT"):
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
            out.append({"o": p.device.rstrip("\\"), "dung_luong": u.total, "trong": u.free, "he": p.fstype})
        except Exception:
            continue
    return out


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("RAM:", available_ram())
    print(ram_test_advanced(size_mb=64, passes=1)["ket_luan"])
