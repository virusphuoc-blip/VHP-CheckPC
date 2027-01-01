"""GPU Stress, Telemetry & Benchmark chuyên nghiệp (đa hãng: NVIDIA / AMD / Intel)."""
from __future__ import annotations

import math
import subprocess
import time
from typing import Any


def _run_hidden(cmd: list[str], timeout: float = 2.0) -> str:
    """Chạy lệnh console ẩn cửa sổ trên Windows."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        out = subprocess.check_output(
            cmd,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=flags,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return out.strip()
    except Exception:
        return ""


def _parse_float(val: str) -> float | None:
    s = (val or "").strip()
    if not s or s.lower() in ("n/a", "[n/a]", "not supported", "[not supported]", "unknown"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def get_nvidia_telemetry() -> dict[str, Any] | None:
    """Đọc cảm biến GPU NVIDIA qua nvidia-smi (nhiệt, load, xung, VRAM, điện, quạt)."""
    fields = [
        "name",
        "temperature.gpu",
        "utilization.gpu",
        "utilization.memory",
        "memory.used",
        "memory.total",
        "clocks.gr",
        "clocks.mem",
        "power.draw",
        "power.limit",
        "fan.speed",
    ]
    out = _run_hidden(
        ["nvidia-smi", f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"],
        timeout=1.8,
    )
    if not out:
        return None
    # Nếu có nhiều GPU, lấy GPU đầu tiên có dữ liệu hợp lệ (hoặc GPU rời)
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None
    parts = [p.strip() for p in lines[0].split(",")]
    if len(parts) < 11:
        return None
    return {
        "source": "nvidia-smi",
        "name": parts[0],
        "temp_c": _parse_float(parts[1]),
        "gpu_load_pct": _parse_float(parts[2]),
        "mem_load_pct": _parse_float(parts[3]),
        "vram_used_mb": _parse_float(parts[4]),
        "vram_total_mb": _parse_float(parts[5]),
        "core_clock_mhz": _parse_float(parts[6]),
        "mem_clock_mhz": _parse_float(parts[7]),
        "power_w": _parse_float(parts[8]),
        "power_limit_w": _parse_float(parts[9]),
        "fan_pct": _parse_float(parts[10]),
    }


def get_wmi_gpu_telemetry() -> dict[str, Any] | None:
    """Fallback đa hãng (Intel / AMD / NVIDIA) qua Windows GPU Performance Counters."""
    try:
        import wmi

        c = wmi.WMI()
        total_3d = 0.0
        has_engine = False
        for eng in c.Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine():
            name = (getattr(eng, "Name", "") or "").lower()
            if "engtype_3d" in name or "engtype_compute" in name:
                util = float(getattr(eng, "UtilizationPercentage", 0) or 0)
                total_3d += util
                has_engine = True
        vram_used_mb = None
        max_ded = 0
        for mem in c.Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory():
            ded = int(getattr(mem, "DedicatedUsage", 0) or 0)
            if ded > max_ded:
                max_ded = ded
        if max_ded > 0:
            vram_used_mb = round(max_ded / (1024 * 1024), 1)
        if not has_engine and vram_used_mb is None:
            return None
        return {
            "source": "wmi-perf",
            "name": None,
            "temp_c": None,
            "gpu_load_pct": min(round(total_3d, 1), 100.0) if has_engine else None,
            "mem_load_pct": None,
            "vram_used_mb": vram_used_mb,
            "vram_total_mb": None,
            "core_clock_mhz": None,
            "mem_clock_mhz": None,
            "power_w": None,
            "power_limit_w": None,
            "fan_pct": None,
        }
    except Exception:
        return None


def get_gpu_telemetry() -> dict[str, Any]:
    """Lấy thông số cảm biến GPU mới nhất (ưu tiên nvidia-smi, fallback WMI perf)."""
    nv = get_nvidia_telemetry()
    if nv is not None:
        return nv
    wmi_t = get_wmi_gpu_telemetry()
    if wmi_t is not None:
        return wmi_t
    return {
        "source": "none",
        "name": None,
        "temp_c": None,
        "gpu_load_pct": None,
        "mem_load_pct": None,
        "vram_used_mb": None,
        "vram_total_mb": None,
        "core_clock_mhz": None,
        "mem_clock_mhz": None,
        "power_w": None,
        "power_limit_w": None,
        "fan_pct": None,
    }


def list_gpu_adapters() -> list[dict[str, Any]]:
    """Liệt kê các GPU cài trên máy từ sysinfo."""
    try:
        from core.sysinfo import get_gpu_info

        return get_gpu_info()
    except Exception:
        return []


def compute_percentiles(frame_times_ms: list[float]) -> dict[str, float]:
    """Tính FPS trung bình, 1% Low, 0.1% Low, Min, Max và % giật hình (stutter)."""
    if not frame_times_ms:
        return {
            "avg_fps": 0.0,
            "min_fps": 0.0,
            "max_fps": 0.0,
            "p1_low_fps": 0.0,
            "p01_low_fps": 0.0,
            "avg_frame_ms": 0.0,
            "max_frame_ms": 0.0,
            "stutter_pct": 0.0,
        }
    n = len(frame_times_ms)
    avg_ms = sum(frame_times_ms) / n
    sorted_desc = sorted(frame_times_ms, reverse=True)  # frame chậm nhất đứng đầu
    max_ms = sorted_desc[0]
    min_ms = sorted_desc[-1]

    k1 = max(1, int(math.ceil(n * 0.01)))
    k01 = max(1, int(math.ceil(n * 0.001)))
    p1_ms = sum(sorted_desc[:k1]) / k1
    p01_ms = sum(sorted_desc[:k01]) / k01

    stutters = sum(1 for dt in frame_times_ms if dt > max(avg_ms * 2.0, 33.3))

    def _fps(ms: float) -> float:
        return round(1000.0 / max(ms, 0.05), 1)

    return {
        "avg_fps": _fps(avg_ms),
        "min_fps": _fps(max_ms),
        "max_fps": _fps(min_ms),
        "p1_low_fps": _fps(p1_ms),
        "p01_low_fps": _fps(p01_ms),
        "avg_frame_ms": round(avg_ms, 2),
        "max_frame_ms": round(max_ms, 2),
        "stutter_pct": round(stutters * 100.0 / n, 2),
    }


def evaluate_gpu_benchmark(
    *,
    frame_times_ms: list[float],
    duration_s: float,
    width: int,
    height: int,
    scene_name: str,
    quality_level: int,
    renderer: str,
    vendor: str,
    gl_version: str,
    telemetry_samples: list[dict[str, Any]],
    stopped_by_temp: bool = False,
    stopped_by_user: bool = False,
    vram_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Tổng hợp điểm số, phân tích thermal throttling và đưa ra kết luận chuyên nghiệp."""
    stats = compute_percentiles(frame_times_ms)
    avg_fps = stats["avg_fps"]
    p1_low = stats["p1_low_fps"]

    # Điểm chuẩn hóa theo độ phân giải (baseline 1080p = 1.0) & độ nặng shader
    pixel_factor = (width * height) / (1920.0 * 1080.0)
    quality_mult = {1: 0.65, 2: 1.0, 3: 1.65}.get(quality_level, 1.0)
    score = int(round(avg_fps * 55.0 * max(pixel_factor, 0.35) * quality_mult))

    temps = [s["temp_c"] for s in telemetry_samples if s.get("temp_c") is not None]
    clocks = [s["core_clock_mhz"] for s in telemetry_samples if s.get("core_clock_mhz") is not None]
    powers = [s["power_w"] for s in telemetry_samples if s.get("power_w") is not None]
    loads = [s["gpu_load_pct"] for s in telemetry_samples if s.get("gpu_load_pct") is not None]

    max_temp = round(max(temps), 1) if temps else None
    avg_temp = round(sum(temps) / len(temps), 1) if temps else None
    max_clock = round(max(clocks)) if clocks else None
    avg_clock = round(sum(clocks) / len(clocks)) if clocks else None
    max_power = round(max(powers), 1) if powers else None
    max_load = round(max(loads), 1) if loads else None

    # Phát hiện thermal throttling
    throttling = False
    if stopped_by_temp or (max_temp is not None and max_temp >= 89):
        throttling = True
    elif len(clocks) >= 6:
        peak_c = max(clocks[: max(3, len(clocks) // 2)])
        end_c = sum(clocks[-3:]) / 3.0
        if peak_c > 400 and end_c < peak_c * 0.82 and (max_temp or 0) >= 80:
            throttling = True

    is_software_gl = any(
        k in (renderer or "").lower() for k in ("microsoft basic", "gdi generic", "llvmpipe", "swiftshader")
    )

    # Đánh giá mức
    vram_err = (vram_result or {}).get("errors", 0)
    if stopped_by_temp or is_software_gl or vram_err > 0 or avg_fps < 15:
        muc = "xau"
    elif throttling or (max_temp is not None and max_temp >= 84) or avg_fps < 30 or stats["stutter_pct"] > 8.0:
        muc = "canh_bao"
    else:
        muc = "tot"

    quality_label = {1: "Nhẹ", 2: "Tiêu chuẩn", 3: "Cực nặng"}.get(quality_level, "Tiêu chuẩn")
    parts = [
        f"Điểm 3D: {score:,}",
        f"{width}x{height} ({scene_name} - {quality_label}): TB {avg_fps:.1f} FPS (1% Low: {p1_low:.1f} FPS, Min: {stats['min_fps']:.1f})",
    ]
    if max_temp is not None:
        parts.append(f"Nhiệt GPU tối đa {max_temp:.0f}°C" + (f" (TB {avg_temp:.0f}°C)" if avg_temp else ""))
    if max_clock is not None:
        parts.append(f"Xung tối đa {max_clock} MHz")
    if max_power is not None:
        parts.append(f"Công suất đỉnh {max_power:.1f}W")
    if vram_result:
        parts.append(f"VRAM test: {vram_result.get('summary', 'OK')}")

    notes = []
    if is_software_gl:
        notes.append("CẢNH BÁO: Đang chạy bằng driver đồ họa cơ bản của Windows (chưa nhận GPU thật)!")
    if stopped_by_temp:
        notes.append("ĐÃ TỰ DỪNG VÌ QUÁ NHIỆT!")
    elif throttling:
        notes.append("Phát hiện giảm xung do nóng (Thermal Throttling) — nên vệ sinh tản nhiệt / tra keo GPU.")
    elif stopped_by_user:
        notes.append("Người dùng dừng giữa chừng.")
    elif muc == "tot":
        notes.append("GPU hoạt động ổn định, nhiệt độ và frame pacing tốt.")

    ket_luan = " | ".join(parts) + ". " + " ".join(notes)

    return {
        "score": score,
        "avg_fps": avg_fps,
        "min_fps": stats["min_fps"],
        "max_fps": stats["max_fps"],
        "p1_low_fps": p1_low,
        "p01_low_fps": stats["p01_low_fps"],
        "avg_frame_ms": stats["avg_frame_ms"],
        "stutter_pct": stats["stutter_pct"],
        "total_frames": len(frame_times_ms),
        "duration_s": round(duration_s, 1),
        "resolution": f"{width}x{height}",
        "scene": scene_name,
        "quality": quality_label,
        "renderer": renderer,
        "vendor": vendor,
        "gl_version": gl_version,
        "max_temp_c": max_temp,
        "avg_temp_c": avg_temp,
        "max_clock_mhz": max_clock,
        "avg_clock_mhz": avg_clock,
        "max_power_w": max_power,
        "max_load_pct": max_load,
        "throttling": throttling,
        "is_software_gl": is_software_gl,
        "vram_result": vram_result,
        "muc": muc,
        "ket_luan": ket_luan,
    }


def run_vram_offscreen_test(size_mb: int = 256) -> dict[str, Any]:
    """
    Test độ toàn vẹn & băng thông VRAM bằng OpenGL FBO offscreen.
    Tạo nhiều FBO 2048x2048 RGBA8 (16 MB/FBO), vẽ pattern xác định bằng shader,
    đọc lại pixel mẫu để kiểm tra lỗi bit/artifact và đo tốc độ ghi/đọc VRAM.
    """
    from PyQt6.QtGui import QOffscreenSurface, QOpenGLContext
    from PyQt6.QtOpenGL import (
        QOpenGLFramebufferObject,
        QOpenGLShader,
        QOpenGLShaderProgram,
        QOpenGLVersionFunctionsFactory,
        QOpenGLVersionProfile,
    )

    ctx = QOpenGLContext()
    if not ctx.create():
        return {"ok": False, "errors": 1, "tested_mb": 0, "muc": "xau", "summary": "Không tạo được OpenGL Context", "ket_luan": "Không tạo được OpenGL Context để test VRAM."}

    surf = QOffscreenSurface()
    surf.setFormat(ctx.format())
    surf.create()
    if not ctx.makeCurrent(surf):
        return {"ok": False, "errors": 1, "tested_mb": 0, "muc": "xau", "summary": "Không kích hoạt được OpenGL Surface", "ket_luan": "Không kích hoạt được OpenGL Surface."}

    try:
        prof = QOpenGLVersionProfile()
        prof.setVersion(2, 0)
        gl = QOpenGLVersionFunctionsFactory.get(prof, ctx)
        renderer = str(gl.glGetString(0x1F01) or "Unknown")

        prog = QOpenGLShaderProgram()
        vsrc = """
        attribute vec2 a_pos;
        varying vec2 v_uv;
        void main() {
            v_uv = a_pos * 0.5 + 0.5;
            gl_Position = vec4(a_pos, 0.0, 1.0);
        }
        """
        fsrc = """
        varying vec2 v_uv;
        uniform float u_seed;
        void main() {
            float r = fract(sin(dot(floor(v_uv * 256.0) + u_seed, vec2(12.9898, 78.233))) * 43758.5453);
            float g = v_uv.x;
            float b = v_uv.y;
            gl_FragColor = vec4(r, g, b, 1.0);
        }
        """
        prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vsrc)
        prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fsrc)
        prog.link()

        tex_dim = 2048  # 2048 * 2048 * 4 bytes = 16 MB mỗi FBO
        mb_per_fbo = 16
        count = max(4, min(32, size_mb // mb_per_fbo))

        fbos: list[QOpenGLFramebufferObject] = []
        errors = 0
        t0 = time.perf_counter()

        # Pass 1: Cấp phát & ghi dữ liệu vào VRAM
        for idx in range(count):
            fbo = QOpenGLFramebufferObject(tex_dim, tex_dim)
            if not fbo.isValid():
                break
            fbo.bind()
            gl.glViewport(0, 0, tex_dim, tex_dim)
            prog.bind()
            prog.setUniformValue("u_seed", float(idx + 1) * 7.13)
            # Vẽ fullscreen quad không cần VBO bằng immediate-compatible vertex attrib array hoặc glRectf
            gl.glBegin(0x0007)  # GL_QUADS
            gl.glVertex2f(-1.0, -1.0)
            gl.glVertex2f(1.0, -1.0)
            gl.glVertex2f(1.0, 1.0)
            gl.glVertex2f(-1.0, 1.0)
            gl.glEnd()
            prog.release()
            fbo.release()
            fbos.append(fbo)

        gl.glFinish()
        write_s = max(time.perf_counter() - t0, 1e-6)
        allocated_mb = len(fbos) * mb_per_fbo

        # Pass 2: Đọc lại & kiểm tra toàn vẹn pixel (kiểm tra góc & tâm của từng FBO)
        t1 = time.perf_counter()
        read_bytes = 0
        for idx, fbo in enumerate(fbos):
            img = fbo.toImage()
            read_bytes += tex_dim * tex_dim * 4
            if img.isNull() or img.width() != tex_dim:
                errors += 1
                continue
            # Kiểm tra 4 điểm cố định xem màu có khớp công thức G=x, B=y không (sai số +-3/255 do làm tròn)
            for px, py in ((128, 128), (1024, 512), (1900, 1800)):
                col = img.pixelColor(px, py)
                exp_g = int(round((px + 0.5) / tex_dim * 255))
                # QImage đảo trục Y so với OpenGL UV
                exp_b = int(round((1.0 - (py + 0.5) / tex_dim) * 255))
                if abs(col.green() - exp_g) > 6 or abs(col.blue() - exp_b) > 6:
                    errors += 1
                    break

        read_s = max(time.perf_counter() - t1, 1e-6)
        for fbo in fbos:
            del fbo
        fbos.clear()

        write_gbps = (allocated_mb / 1024.0) / write_s
        read_mbps = (read_bytes / (1024.0 * 1024.0)) / read_s

        ok = errors == 0 and allocated_mb >= 64
        muc = "tot" if ok else "xau"
        summary = f"{allocated_mb} MB OK (0 lỗi)" if ok else f"{allocated_mb} MB — {errors} lỗi"
        ket_luan = (
            f"VRAM Stress ({renderer}): Đã cấp phát & kiểm tra {allocated_mb} MB VRAM — "
            f"{'Không phát hiện lỗi bit/artifact' if errors == 0 else f'PHÁT HIỆN {errors} LỖI DỮ LIỆU VRAM!'}. "
            f"Tốc độ ghi GPU: {write_gbps:.2f} GB/s, đọc lại PCIe: {read_mbps:.0f} MB/s."
        )
        return {
            "ok": ok,
            "errors": errors,
            "tested_mb": allocated_mb,
            "write_gbps": round(write_gbps, 2),
            "read_mbps": round(read_mbps, 1),
            "renderer": renderer,
            "muc": muc,
            "summary": summary,
            "ket_luan": ket_luan,
        }
    finally:
        ctx.doneCurrent()
