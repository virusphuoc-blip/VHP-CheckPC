"""Stress test + benchmark: CPU, RAM, ổ cứng, GPU (2D), mạng.

Mọi hàm nặng đều nhận callback để UI cập nhật realtime và stop flag để dừng khẩn cấp.
"""
from __future__ import annotations

import math
import os
import random
import socket
import tempfile
import threading
import time
from typing import Callable


# ---------------------------------------------------------------- CPU stress
def cpu_stress(
    seconds: int = 60,
    on_sample: Callable[[dict], None] | None = None,
    stop: threading.Event | None = None,
    max_temp: float = 95.0,
) -> dict:
    """Chạy full nhân, đo nhiệt độ + xung nhịp mỗi giây. Trả về kết luận."""
    import multiprocessing as mp
    import re

    import psutil

    stop = stop or threading.Event()

    def burn(stop_ev: "mp.Event") -> None:
        x = 1.000001
        while not stop_ev.is_set():
            x = math.sqrt(x * 1.0000001 + 1.0)
            if x > 1e6:
                x = 1.000001

    n = max(1, psutil.cpu_count(logical=True) or 1)
    mp_stop = mp.Event()
    procs = [mp.Process(target=burn, args=(mp_stop,), daemon=True) for _ in range(n)]
    for p in procs:
        p.start()

    from core.sysinfo import read_cpu_temp

    samples: list[dict] = []
    t0 = time.time()
    max_seen = 0.0
    throttled_seconds = 0
    max_freq_seen = 0.0
    try:
        while time.time() - t0 < seconds and not stop.is_set():
            time.sleep(1)
            temp_txt = read_cpu_temp()
            m = re.search(r"([\d.]+)\s*°C", temp_txt)
            temp = float(m.group(1)) if m else None
            try:
                freq = psutil.cpu_freq()
                cur_ghz = freq.current / 1000 if freq else None
                max_ghz = freq.max / 1000 if freq and freq.max else None
            except Exception:
                cur_ghz = max_ghz = None
            sample = {
                "giay": round(time.time() - t0),
                "nhiet_do": temp,
                "xung_ghz": round(cur_ghz, 2) if cur_ghz else None,
                "cpu_pct": psutil.cpu_percent(interval=None),
            }
            samples.append(sample)
            if on_sample:
                on_sample(sample)
            if temp is not None:
                max_seen = max(max_seen, temp)
                if max_ghz and cur_ghz and cur_ghz < max_ghz * 0.75:
                    throttled_seconds += 1
                if temp > max_temp:
                    break
            if cur_ghz:
                max_freq_seen = max(max_freq_seen, cur_ghz)
    finally:
        mp_stop.set()
        for p in procs:
            p.join(timeout=3)
            if p.is_alive():
                p.terminate()

    temps = [s["nhiet_do"] for s in samples if s["nhiet_do"] is not None]
    if temps:
        mx = max(temps)
        if mx > max_temp:
            ket_luan, muc = f"Nhiệt độ vượt {max_temp:.0f}°C ({mx:.0f}°C): tản nhiệt yếu nguy hiểm, đã tự dừng.", "xau"
        elif mx > 85:
            ket_luan, muc = f"Nhiệt độ cao nhất {mx:.0f}°C: tản nhiệt kém, máy nóng khi tải nặng.", "canh_bao"
        elif throttled_seconds >= 10:
            ket_luan, muc = f"Nhiệt độ {mx:.0f}°C nhưng bị giảm xung {throttled_seconds}s: tản nhiệt chưa đủ tốt.", "canh_bao"
        else:
            ket_luan, muc = f"Nhiệt độ cao nhất {mx:.0f}°C, giữ xung ổn định: tản nhiệt tốt.", "tot"
    else:
        ket_luan, muc = "Không đọc được nhiệt độ trong lúc stress (cần Admin). Xung nhịp vẫn được đo.", "khong_ro"
    return {
        "samples": samples,
        "ket_luan": ket_luan,
        "muc": muc,
        "nhiet_toi_da": max(temps) if temps else None,
        "xung_toi_da_thuc": max_freq_seen or None,
        "bi_giam_xung_giay": throttled_seconds,
    }


# ---------------------------------------------------------------- RAM test
def ram_test(size_mb: int = 256, stop: threading.Event | None = None,
             on_progress: Callable[[int], None] | None = None) -> dict:
    """Ghi pattern ngẫu nhiên rồi đọc lại so khớp. Phát hiện lỗi bộ nhớ."""
    stop = stop or threading.Event()
    size = size_mb * 1024 * 1024
    chunk = 4 * 1024 * 1024
    pattern_seed = random.randrange(1 << 30)
    errors = 0
    t0 = time.time()
    try:
        block = bytearray(size)
        pos = 0
        while pos < size and not stop.is_set():
            n = min(chunk, size - pos)
            rnd = random.Random(pattern_seed + pos)
            data = bytes(rnd.getrandbits(8) for _ in range(min(n, 65536))) * (n // 65536 + 1)
            block[pos:pos + n] = data[:n]
            pos += n
            if on_progress:
                on_progress(int(pos / size * 50))
        pos = 0
        while pos < size and not stop.is_set():
            n = min(chunk, size - pos)
            rnd = random.Random(pattern_seed + pos)
            expect = bytes(rnd.getrandbits(8) for _ in range(min(n, 65536))) * (n // 65536 + 1)
            if block[pos:pos + n] != expect[:n]:
                errors += 1
            pos += n
            if on_progress:
                on_progress(50 + int(pos / size * 50))
        del block
    except Exception as e:
        return {"muc": "canh_bao", "ket_luan": f"Không chạy được RAM test: {type(e).__name__}", "loi": -1,
                "giay": round(time.time() - t0, 1)}
    if errors:
        return {"muc": "xau", "ket_luan": f"PHÁT HIỆN {errors} vùng lỗi bộ nhớ! RAM có vấn đề, nên thay.", "loi": errors,
                "giay": round(time.time() - t0, 1)}
    return {"muc": "tot", "ket_luan": f"RAM ổn định: ghi/đọc {size_mb} MB không lỗi ({time.time() - t0:.1f}s).", "loi": 0,
            "giay": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- Disk benchmark
def disk_bench(target_dir: str | None = None, size_mb: int = 128, stop: threading.Event | None = None) -> dict:
    """Đọc/ghi tuần tự + ngẫu nhiên 4K. File tạm tự xóa."""
    stop = stop or threading.Event()
    tmpdir = target_dir or tempfile.gettempdir()
    path = os.path.join(tmpdir, f"vhp_bench_{os.getpid()}_{int(time.time())}.bin")
    size = size_mb * 1024 * 1024
    chunk = 1024 * 1024
    result = {"doc_tuan_tu_mbps": 0.0, "ghi_tuan_tu_mbps": 0.0, "doc_ngau_nhien_iops": 0.0,
              "ghi_ngau_nhien_iops": 0.0, "diem": 0, "muc": "khong_ro", "ket_luan": "", "loai": ""}
    try:
        data = os.urandom(chunk)
        t0 = time.time()
        written = 0
        with open(path, "wb") as f:
            while written < size and not stop.is_set():
                f.write(data)
                written += chunk
                f.flush()
            os.fsync(f.fileno())
        wsec = max(time.time() - t0, 1e-6)
        result["ghi_tuan_tu_mbps"] = round(written / 1e6 / wsec, 1)
        t0 = time.time()
        read = 0
        with open(path, "rb") as f:
            while not stop.is_set():
                b = f.read(chunk)
                if not b:
                    break
                read += len(b)
        rsec = max(time.time() - t0, 1e-6)
        result["doc_tuan_tu_mbps"] = round(read / 1e6 / rsec, 1)
        n_ops = 2000
        with open(path, "r+b") as f:
            t0 = time.time()
            for i in range(n_ops):
                f.seek(random.randrange(0, max(1, size - 4096), 4096))
                f.read(4096)
            r4k = time.time() - t0
            t0 = time.time()
            for i in range(n_ops):
                f.seek(random.randrange(0, max(1, size - 4096), 4096))
                f.write(os.urandom(4096))
            w4k = time.time() - t0
            os.fsync(f.fileno())
        result["doc_ngau_nhien_iops"] = round(n_ops / max(r4k, 1e-6))
        result["ghi_ngau_nhien_iops"] = round(n_ops / max(w4k, 1e-6))
    except Exception as e:
        result["muc"] = "canh_bao"
        result["ket_luan"] = f"Không benchmark được ổ: {type(e).__name__}"
        return result
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    seq = result["doc_tuan_tu_mbps"]
    score = min(100, int(seq / 5))  # 500 MB/s -> 100 điểm
    result["diem"] = score
    if seq >= 400:
        result["loai"] = "Rất nhanh (NVMe SSD)"
        result["muc"] = "tot"
    elif seq >= 150:
        result["loai"] = "Nhanh (SSD SATA)"
        result["muc"] = "tot"
    elif seq >= 60:
        result["loai"] = "Trung bình (HDD nhanh / SSD chậm)"
        result["muc"] = "canh_bao"
    else:
        result["loai"] = "Chậm (HDD cũ)"
        result["muc"] = "canh_bao" if seq > 20 else "xau"
    result["ket_luan"] = (
        f"Đọc {result['doc_tuan_tu_mbps']} MB/s, ghi {result['ghi_tuan_tu_mbps']} MB/s "
        f"(4K: {result['doc_ngau_nhien_iops']} IOPS đọc). Xếp loại: {result['loai']}."
    )
    return result


# ---------------------------------------------------------------- Network
def network_test(on_line: Callable[[str], None] | None = None) -> dict:
    """Ping + tốc độ tải xuống cơ bản. Chỉ chạy khi người dùng bấm (cần internet)."""
    out = {"ping_ms": None, "goi_mat": None, "toc_do_mbps": None, "muc": "khong_ro", "ket_luan": ""}
    host = "8.8.8.8"
    try:
        pings = []
        lost = 0
        for _ in range(4):
            t0 = time.time()
            try:
                s = socket.create_connection((host, 53), timeout=2)
                s.close()
                pings.append((time.time() - t0) * 1000)
            except OSError:
                lost += 1
        if pings:
            out["ping_ms"] = round(sum(pings) / len(pings))
        out["goi_mat"] = f"{lost}/4"
    except Exception:
        pass
    if on_line:
        on_line("Đang đo tốc độ tải xuống (10 MB)...")
    try:
        import urllib.request

        url = "https://speed.cloudflare.com/__down?bytes=10000000"
        t0 = time.time()
        got = 0
        with urllib.request.urlopen(url, timeout=15) as r:
            while True:
                b = r.read(65536)
                if not b:
                    break
                got += len(b)
        sec = max(time.time() - t0, 1e-6)
        out["toc_do_mbps"] = round(got * 8 / 1e6 / sec, 1)
    except Exception:
        out["toc_do_mbps"] = None
    ping = out["ping_ms"]
    speed = out["toc_do_mbps"]
    parts = []
    if ping is not None:
        parts.append(f"Ping {ping} ms" + (" (tốt)" if ping < 60 else " (hơi cao)" if ping < 150 else " (cao)"))
    if speed is not None:
        parts.append(f"Tải xuống ~{speed} Mbps")
    if not parts:
        out["muc"] = "canh_bao"
        out["ket_luan"] = "Không kết nối được mạng. Kiểm tra Wi-Fi/LAN rồi thử lại."
    else:
        out["muc"] = "tot" if (ping or 999) < 150 and (speed or 0) > 5 else "canh_bao"
        out["ket_luan"] = ", ".join(parts) + "."
    return out


# ---------------------------------------------------------------- GPU (2D FPS)
def gpu_2d_fps(width: int = 640, height: int = 360, seconds: float = 3.0) -> dict:
    """Benchmark vẽ 2D bằng QPainter: đo FPS thực tế trên card đang xuất hình."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QColor, QImage, QPainter, QPen

    img = QImage(width, height, QImage.Format.Format_ARGB32)
    frames = 0
    t0 = time.time()
    shapes: list[tuple[float, float, float, int]] = []
    rnd = random.Random(42)
    for i in range(300):
        shapes.append((rnd.uniform(0, width), rnd.uniform(0, height), rnd.uniform(5, 40), rnd.randrange(6)))
    while time.time() - t0 < seconds:
        p = QPainter(img)
        p.fillRect(0, 0, width, height, QColor(10, 10, 20))
        for x, y, r, c in shapes:
            p.setPen(QPen(QColor((c * 40) % 255, 120, 200), 2))
            p.drawEllipse(QPointF(x, y), r, r)
        p.end()
        frames += 1
    fps = frames / max(time.time() - t0, 1e-6)
    muc = "tot" if fps > 100 else "canh_bao" if fps > 30 else "xau"
    return {"fps": round(fps), "muc": muc, "ket_luan": f"{fps:.0f} FPS vẽ 2D {width}x{height}. " + (
        "Card xử lý nhẹ nhàng." if fps > 100 else "Hơi chậm cho nhu cầu đồ họa." if fps > 30 else "Rất chậm, kiểm tra driver/card.")}
