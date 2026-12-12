"""Chấm sức khỏe máy cũ /100 dựa trên dữ liệu đã thu thập.

Mỗi mục: {id, ten, muc_do: tot|canh_bao|xau|khong_ro, diem: 0..100, giai_thich}
"""
from __future__ import annotations

import re


def _parse_gb(text: str) -> float | None:
    m = re.search(r"([\d.]+)\s*GB", str(text))
    return float(m.group(1)) if m else None


def _parse_temp(text: str) -> float | None:
    m = re.search(r"(-?[\d.]+)\s*°C", str(text))
    return float(m.group(1)) if m else None


def _parse_pct(text: str) -> float | None:
    m = re.search(r"(-?[\d.]+)\s*%", str(text))
    return float(m.group(1)) if m else None


def check_battery(pin: dict) -> dict:
    if not pin.get("co_pin"):
        return {"id": "pin", "ten": "Pin", "muc_do": "khong_ro", "diem": None,
                "giai_thich": "Không có pin (máy bàn) hoặc không đọc được pin."}
    chai = _parse_pct(pin.get("chai", ""))
    if chai is None:
        return {"id": "pin", "ten": "Pin", "muc_do": "canh_bao", "diem": 60,
                "giai_thich": "Có pin nhưng không đọc được % chai. Kiểm tra bằng cách dùng thử."}
    if chai > 40:
        return {"id": "pin", "ten": "Pin", "muc_do": "xau", "diem": 25,
                "giai_thich": f"Pin chai {chai:.0f}%. Pin yếu, thời gian dùng thực tế rất ngắn. Trừ tiền hoặc thay pin."}
    if chai > 20:
        return {"id": "pin", "ten": "Pin", "muc_do": "canh_bao", "diem": 55,
                "giai_thich": f"Pin chai {chai:.0f}%. Còn dùng được nhưng thời lượng pin đã giảm, trừ tiền khi mua."}
    status = pin.get("trang_thai", "")
    return {"id": "pin", "ten": "Pin", "muc_do": "tot", "diem": 100,
            "giai_thich": f"Pin tốt (chai {chai:.0f}%). {('Đang: ' + status) if status else ''}".strip()}


def check_ram(ram: dict) -> dict:
    gb = _parse_gb(ram.get("tong", ""))
    kenh = str(ram.get("kenh", ""))
    note = ""
    if "Single-channel" in kenh:
        note = " RAM chạy single-channel (1 thanh) -> hiệu năng thấp hơn."
    if gb is None:
        return {"id": "ram", "ten": "RAM", "muc_do": "canh_bao", "diem": 60,
                "giai_thich": "Không đọc được dung lượng RAM."}
    if gb < 8:
        return {"id": "ram", "ten": "RAM", "muc_do": "canh_bao", "diem": 45,
                "giai_thich": f"RAM {gb:.1f} GB dưới 8 GB: chật vật với Windows 11 và nhu cầu hiện đại.{note}"}
    if gb < 16:
        return {"id": "ram", "ten": "RAM", "muc_do": "tot", "diem": 80,
                "giai_thich": f"RAM {gb:.0f} GB đủ cho văn phòng, học tập, giải trí nhẹ.{note}"}
    return {"id": "ram", "ten": "RAM", "muc_do": "tot", "diem": 100,
            "giai_thich": f"RAM {gb:.0f} GB thoải mái cho đa số nhu cầu.{note}"}


def check_cpu_temp(cpu: dict) -> dict:
    t = _parse_temp(cpu.get("nhiet_do", ""))
    if t is None:
        return {"id": "nhiet_do", "ten": "Nhiệt độ CPU", "muc_do": "khong_ro", "diem": None,
                "giai_thich": "Không đọc được nhiệt độ (cần quyền Admin hoặc phần cứng không hỗ trợ). Chạy lại bằng quyền Admin để kiểm tra."}
    if t > 75:
        return {"id": "nhiet_do", "ten": "Nhiệt độ CPU", "muc_do": "xau", "diem": 25,
                "giai_thich": f"CPU {t:.0f}°C khi rảnh là quá nóng: keo tản nhiệt khô, bụi bẩn hoặc quạt hỏng. Nên bảo dưỡng ngay."}
    if t > 60:
        return {"id": "nhiet_do", "ten": "Nhiệt độ CPU", "muc_do": "canh_bao", "diem": 55,
                "giai_thich": f"CPU {t:.0f}°C khi rảnh hơi nóng: nên vệ sinh, tra keo tản nhiệt."}
    return {"id": "nhiet_do", "ten": "Nhiệt độ CPU", "muc_do": "tot", "diem": 100,
            "giai_thich": f"CPU {t:.0f}°C khi rảnh: tản nhiệt ổn."}


def check_windows(win: dict) -> dict:
    issues = []
    score = 100
    muc_bq = win.get("muc_ban_quyen", "khong_ro")
    ket_luan_bq = win.get("ket_luan_ban_quyen", "")
    if muc_bq == "xau":
        issues.append(ket_luan_bq or "Nghi vấn bản quyền Windows không hợp lệ")
        score -= 35
    elif muc_bq == "canh_bao":
        issues.append(ket_luan_bq or "Bản quyền Windows chưa rõ ràng")
        score -= 20
    elif "Chưa kích hoạt" in str(win.get("kich_hoat", "")):
        issues.append("Windows chưa kích hoạt bản quyền")
        score -= 25
    build = str(win.get("build", ""))
    ten = str(win.get("ten", ""))
    if "Windows 10" in ten or "Windows 8" in ten or "Windows 7" in ten:
        issues.append(f"Bản Windows cũ ({ten}) sắp/đã hết hỗ trợ")
        score -= 20
    try:
        if build.isdigit() and int(build) < 19045:
            issues.append(f"Build {build} quá cũ, nên cập nhật")
            score -= 10
    except Exception:
        pass
    if score >= 80:
        return {"id": "windows", "ten": "Windows", "muc_do": "tot", "diem": score,
                "giai_thich": f"{ten} - {ket_luan_bq or 'đã kích hoạt, còn hỗ trợ'}."}
    muc = "xau" if muc_bq == "xau" else "canh_bao"
    return {"id": "windows", "ten": "Windows", "muc_do": muc, "diem": max(score, 20),
            "giai_thich": "; ".join(issues) + ". Trừ giá khi mua."}


def check_disks(disks: list[dict]) -> dict:
    from core.smart import smart_verdict

    if not disks:
        return {"id": "o_cung", "ten": "Ổ cứng (SMART)", "muc_do": "khong_ro", "diem": None,
                "giai_thich": "Không đọc được thông tin ổ cứng."}
    worst = "tot"
    worst_score = 100
    notes = []
    order = {"tot": 0, "canh_bao": 1, "xau": 2, "khong_ro": 1}
    for d in disks:
        lvl, why = smart_verdict(d)
        notes.append(f"{d.get('ten', '?')}: {why}")
        if order.get(lvl, 0) > order.get(worst, 0):
            worst = lvl
        if d.get("suc_khoe_pct") is not None:
            worst_score = min(worst_score, d["suc_khoe_pct"])
    if worst == "xau":
        worst_score = min(worst_score, 30)
    elif worst == "canh_bao":
        worst_score = min(worst_score, 65)
    return {"id": "o_cung", "ten": "Ổ cứng (SMART)", "muc_do": worst, "diem": worst_score,
            "giai_thich": " | ".join(notes)}


def check_drivers(problem_devices: list[dict]) -> dict:
    real = [p for p in problem_devices if p.get("ma_loi", 0) > 0]
    if not real:
        return {"id": "driver", "ten": "Driver", "muc_do": "tot", "diem": 100,
                "giai_thich": "Không có thiết bị lỗi driver."}
    names = ", ".join(p["ten"] for p in real[:4])
    lvl = "canh_bao" if len(real) <= 3 else "xau"
    return {"id": "driver", "ten": "Driver", "muc_do": lvl, "diem": max(100 - len(real) * 12, 30),
            "giai_thich": f"{len(real)} thiết bị lỗi/thiếu driver: {names}{'...' if len(real) > 4 else ''}. Cài lại driver sau khi mua."}


def estimate_machine_class(cpu: dict, gpu: list[dict], ram: dict, disks: list[dict]) -> dict:
    """Phân loại máy + nhóm nhu cầu + gợi ý tham khảo."""
    cpu_name = str(cpu.get("ten", "")).lower()
    ram_gb = _parse_gb(ram.get("tong", "")) or 0
    has_dgpu = any(
        any(k in (g.get("ten", "") or "").lower() for k in ("nvidia", "radeon", "geforce", "rtx", "gtx", "rx "))
        and "virtual" not in (g.get("ten", "") or "").lower()
        for g in gpu
    )
    gpu_names = ", ".join(g.get("ten", "") for g in gpu) or "Không rõ"
    tier = 0
    if re.search(r"i3|ryzen 3|i5|ryzen 5|i7|ryzen 7|i9|ryzen 9", cpu_name):
        tier += 1
    if re.search(r"rtx|rx 6|rx 7|gtx 16|gtx 10|radeon rx", " ".join(g.get("ten", "") for g in gpu).lower()):
        tier += 2
    elif has_dgpu:
        tier += 1
    if ram_gb >= 16:
        tier += 1
    if tier >= 3:
        cls = "Game / Đồ họa"
        use = "Chơi game, dựng hình, render video, đa nhiệm nặng"
    elif tier == 2:
        cls = "Đồ họa nhẹ / Game nhẹ"
        use = "Thiết kế 2D, Photoshop, game online nhẹ"
    elif tier == 1:
        cls = "Văn phòng / Học tập"
        use = "Word, Excel, Chrome, Zoom, học online"
    else:
        cls = "Cơ bản"
        use = "Văn phòng nhẹ, lướt web"
    years = {3: "4-6 năm", 2: "3-5 năm", 1: "2-4 năm", 0: "1-3 năm"}[min(tier, 3)]
    return {
        "nhom": cls,
        "phu_hop": use,
        "con_dung": f"Còn dùng tốt khoảng {years} cho nhu cầu {use.lower()}",
        "gpu": gpu_names,
        "gia_tham_khao": "Chỉ tham khảo: giá còn lại phụ thuộc thị trường địa phương. Với cấu hình này thường ở mức trung bình (vài triệu đồng), trừ mạnh nếu pin chai/ổ yếu.",
    }


def build_health(overview: dict, smart_disks: list[dict], crash_hist: dict) -> dict:
    checks: list[dict] = []
    checks.append(check_disks(smart_disks))
    checks.append(check_battery(overview.get("pin", {})))
    checks.append(check_cpu_temp(overview.get("cpu", {})))
    checks.append(check_ram(overview.get("ram", {})))
    checks.append(check_windows(overview.get("windows", {})))
    checks.append(check_drivers(overview.get("driver_loi", [])))
    from core.events import crash_verdict

    lvl, why = crash_verdict(crash_hist)
    checks.append({"id": "lich_su_loi", "ten": "Lịch sử lỗi (30 ngày)", "muc_do": lvl,
                   "diem": {"tot": 100, "canh_bao": 60, "xau": 25}.get(lvl, 60), "giai_thich": why})
    # tuổi máy
    tuoi = overview.get("tuoi_may", {})
    used = str(tuoi.get("da_dung", ""))
    m = re.search(r"(\d+)", used)
    yrs = int(m.group(1)) if m else 0
    if yrs >= 8:
        checks.append({"id": "tuoi_may", "ten": "Tuổi máy", "muc_do": "canh_bao", "diem": 50,
                       "giai_thich": f"Máy đã dùng ~{yrs} năm ({tuoi.get('chi_tiet')}). Máy già, linh kiện dễ hỏng."})
    else:
        checks.append({"id": "tuoi_may", "ten": "Tuổi máy", "muc_do": "tot", "diem": 100,
                       "giai_thich": f"Máy khoảng {used} tuổi. {', '.join(tuoi.get('chi_tiet', [])[:2])}"})
    scored = [c for c in checks if c.get("diem") is not None]
    total = round(sum(c["diem"] for c in scored) / len(scored)) if scored else 0
    reds = [c for c in checks if c["muc_do"] == "xau"]
    yellows = [c for c in checks if c["muc_do"] == "canh_bao"]
    if reds:
        conclusion = "Không nên mua vì: " + "; ".join(c["ten"] for c in reds[:3])
        if yellows:
            conclusion += f" (và lưu ý: {', '.join(c['ten'] for c in yellows[:2])})"
    elif yellows:
        conclusion = "Mua được nhưng trừ giá vì: " + "; ".join(c["ten"] for c in yellows[:3])
    elif total >= 80:
        conclusion = "Máy tốt, mua được."
    else:
        conclusion = "Máy khá, mua được nếu giá hợp lý."
    cls = estimate_machine_class(overview.get("cpu", {}), overview.get("gpu", []), overview.get("ram", {}), overview.get("o_cung", []))
    return {"diem": total, "ket_luan": conclusion, "muc": checks, "phan_loai": cls}
