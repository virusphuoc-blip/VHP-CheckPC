"""Xuất báo cáo HTML (in được) + TXT. Nhúng logo dạng base64 để file HTML tự chứa."""
from __future__ import annotations

import base64
import datetime as dt
import html
import os
import sys
from typing import Any

APP_VERSION = "1.3"
FOOTER = f"Phiên bản {APP_VERSION}/01/27 — lienhe@vhphuoc.io.vn"

MUC_COLORS = {
    "tot": ("#16a34a", "Tốt", "#dcfce7"),
    "canh_bao": ("#d97706", "Cần lưu ý", "#fef3c7"),
    "xau": ("#dc2626", "Xấu", "#fee2e2"),
    "khong_ro": ("#64748b", "Không đọc được", "#f1f5f9"),
}


def _logo_b64() -> str:
    """Tìm logo.png: PyInstaller _MEIPASS hoặc thư mục assets."""
    candidates = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(os.path.join(base, "assets", "logo.png"))
        candidates.append(os.path.join(base, "logo.png"))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "..", "assets", "logo.png"))
    candidates.append(os.path.join(os.path.dirname(sys.executable), "assets", "logo.png"))
    for p in candidates:
        try:
            p = os.path.abspath(p)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return "data:image/png;base64," + base64.b64encode(f.read()).decode()
        except Exception:
            continue
    return ""


def _e(s: Any) -> str:
    return html.escape(str(s if s is not None else "Không đọc được"))


def _row(label: str, value: Any) -> str:
    return f"<tr><th>{_e(label)}</th><td>{_e(value)}</td></tr>"


def _kv_table(pairs: list[tuple[str, Any]]) -> str:
    return "<table class='kv'>" + "".join(_row(k, v) for k, v in pairs) + "</table>"


def build_html(overview: dict, health: dict, smart: list[dict], crash: dict,
               manual_tests: dict, benchmarks: dict, output_path: str) -> str:
    now = dt.datetime.now()
    logo = _logo_b64()
    may = overview.get("may", {})
    win = overview.get("windows", {})
    cpu = overview.get("cpu", {})
    ram = overview.get("ram", {})
    gpus = overview.get("gpu", [])
    disks = overview.get("o_cung", [])
    mon = overview.get("man_hinh", {})
    pin = overview.get("pin", {})
    net = overview.get("mang", {})
    periph = overview.get("ngoai_vi", {})
    drivers = overview.get("driver_loi", [])
    tuoi = overview.get("tuoi_may", {})
    phan_loai = health.get("phan_loai", {})
    score = health.get("diem", 0)
    score_color = "#16a34a" if score >= 80 else "#d97706" if score >= 55 else "#dc2626"

    # bảng sức khỏe
    health_rows = []
    for m in health.get("muc", []):
        color, label, bg = MUC_COLORS.get(m.get("muc_do", "khong_ro"), MUC_COLORS["khong_ro"])
        diem = m.get("diem")
        diem_txt = f"{diem:.0f}" if isinstance(diem, (int, float)) else "-"
        health_rows.append(
            f"<tr style='background:{bg}'><td><b>{_e(m.get('ten'))}</b></td>"
            f"<td style='color:{color};font-weight:700;white-space:nowrap'>{_e(label)}</td>"
            f"<td style='text-align:center'>{diem_txt}</td>"
            f"<td>{_e(m.get('giai_thich'))}</td></tr>"
        )

    # SMART
    smart_rows = []
    for d in smart:
        smart_rows.append(
            "<tr>"
            + "".join(f"<td>{_e(d.get(k))}</td>" for k in ("ten", "loai", "suc_khoe", "nhiet_do", "gio_chay", "lan_bat_tat", "loi_doc_ghi"))
            + f"<td>{_e(d.get('canh_bao_smart'))}</td></tr>"
        )

    # test tay
    manual_rows = []
    for name, res in manual_tests.items():
        status = res.get("ket_qua", "Chưa test") if isinstance(res, dict) else str(res)
        color = {"Đạt": "#16a34a", "Không đạt": "#dc2626", "Bỏ qua": "#64748b"}.get(status, "#64748b")
        note = res.get("ghi_chu", "") if isinstance(res, dict) else ""
        manual_rows.append(f"<tr><td>{_e(name)}</td><td style='color:{color};font-weight:700'>{_e(status)}</td><td>{_e(note)}</td></tr>")

    # benchmark
    bench_rows = []
    for name, b in benchmarks.items():
        if not isinstance(b, dict):
            continue
        bench_rows.append(f"<tr><td>{_e(name)}</td><td>{_e(b.get('ket_luan', ''))}</td></tr>")

    # GPU block
    gpu_html = "".join(
        f"<li><b>{_e(g.get('ten'))}</b> — VRAM: {_e(g.get('vram'))}, driver {_e(g.get('driver'))} ({_e(g.get('driver_date'))})</li>"
        for g in gpus
    )
    # RAM sticks
    ram_html = "".join(
        f"<li>{_e(s.get('dung_luong'))} {_e(s.get('loai'))} bus {_e(s.get('bus'))} — {_e(s.get('hang'))}</li>"
        for s in ram.get("khe", [])
    )
    # disks
    disk_html = "".join(
        f"<li><b>{_e(d.get('ten'))}</b> — {_e(d.get('loai'))}, {_e(d.get('dung_luong'))}"
        + (f", firmware {_e(d.get('firmware'))}" if d.get("firmware") else "")
        + "</li>"
        for d in disks
    )
    # ngoại vi
    periph_html = "".join(f"<tr><th>{_e(k)}</th><td>{_e(', '.join(v))}</td></tr>" for k, v in periph.items())
    driver_html = "".join(f"<li>{_e(d.get('ten'))} — {_e(d.get('giai_thich'))} (mã {d.get('ma_loi')})</li>" for d in drivers) or "<li>Không có thiết bị lỗi.</li>"
    net_cards = "".join(
        f"<li><b>{_e(c.get('ten'))}</b> ({_e(c.get('loai'))}) — MAC {_e(c.get('mac'))}, {_e(c.get('toc_do'))}, {_e(c.get('ket_noi'))}</li>"
        for c in net.get("cards", [])
    )

    pin_block = ""
    if pin.get("co_pin"):
        pin_block = _kv_table([
            ("Dung lượng thiết kế", pin.get("thiet_ke")),
            ("Dung lượng tối đa hiện tại", pin.get("toi_da_hien_tai")),
            ("Chai pin", pin.get("chai")),
            ("Số chu kỳ sạc", pin.get("chu_ky")),
            ("Trạng thái", pin.get("trang_thai")),
            ("Còn lại", pin.get("con_lai")),
        ])
    else:
        pin_block = "<p class='muted'>Không có pin (máy bàn) hoặc không đọc được.</p>"

    doc = f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8">
<title>Báo cáo kiểm tra máy — {_e(may.get('ten_may'))}</title>
<style>
  *{{box-sizing:border-box}}
  body{{font-family:'Segoe UI',Roboto,Arial,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:0;line-height:1.55}}
  .wrap{{max-width:1000px;margin:0 auto;padding:32px 24px 64px}}
  header{{display:flex;align-items:center;gap:20px;background:#fff;border-radius:16px;padding:24px 28px;box-shadow:0 2px 12px rgba(15,23,42,.08);margin-bottom:24px}}
  header img{{height:84px;width:auto;object-fit:contain}}
  h1{{margin:0 0 4px;font-size:26px}}
  h2{{font-size:20px;margin:34px 0 12px;padding-bottom:8px;border-bottom:2px solid #e2e8f0}}
  h3{{font-size:16px;margin:18px 0 8px}}
  .muted{{color:#64748b;font-size:14px}}
  .score-card{{display:flex;align-items:center;gap:28px;background:#fff;border-radius:16px;padding:24px 28px;box-shadow:0 2px 12px rgba(15,23,42,.08);margin-bottom:8px}}
  .score-num{{font-size:64px;font-weight:800;color:{score_color};line-height:1}}
  .score-num span{{font-size:22px;color:#94a3b8;font-weight:600}}
  .verdict{{font-size:18px;font-weight:600}}
  .card{{background:#fff;border-radius:14px;padding:20px 24px;box-shadow:0 2px 10px rgba(15,23,42,.06);margin-bottom:20px}}
  table{{width:100%;border-collapse:collapse;font-size:14.5px}}
  table.kv th{{text-align:left;width:38%;color:#475569;font-weight:600;padding:7px 10px;border-bottom:1px solid #f1f5f9;vertical-align:top}}
  table.kv td{{padding:7px 10px;border-bottom:1px solid #f1f5f9}}
  table.grid th{{text-align:left;background:#f1f5f9;font-size:13.5px;padding:10px;border:1px solid #e2e8f0}}
  table.grid td{{padding:10px;border:1px solid #e2e8f0;vertical-align:top}}
  ul{{margin:8px 0;padding-left:22px}}
  li{{margin:4px 0}}
  .footer{{margin-top:44px;padding-top:18px;border-top:1px solid #e2e8f0;text-align:center;color:#64748b;font-size:13.5px}}
  .tag{{display:inline-block;background:#e0f2fe;color:#0369a1;border-radius:999px;padding:3px 12px;font-size:13px;font-weight:600}}
  @media print{{body{{background:#fff}} .card,.score-card,header{{box-shadow:none;border:1px solid #e2e8f0}} .wrap{{max-width:100%}}}}
</style></head><body><div class="wrap">
<header>
  {f'<img src="{logo}" alt="VHP">' if logo else ''}
  <div>
    <h1>BÁO CÁO KIỂM TRA MÁY TÍNH</h1>
    <div class="muted">{_e(may.get('hang'))} {_e(may.get('model'))} &nbsp;•&nbsp; Máy: <b>{_e(may.get('ten_may'))}</b> &nbsp;•&nbsp; {now.strftime('%H:%M — %d/%m/%Y')}</div>
  </div>
</header>

<div class="score-card">
  <div class="score-num">{score:.0f}<span>/100</span></div>
  <div>
    <div class="verdict">{_e(health.get('ket_luan'))}</div>
    <div class="muted">Phân loại: <b>{_e(phan_loai.get('nhom'))}</b> — {_e(phan_loai.get('phu_hop'))}</div>
    <div class="muted">{_e(phan_loai.get('con_dung'))}</div>
  </div>
</div>

<h2>1. Tổng quan cấu hình</h2>
<div class="card">
<h3>Máy &amp; bo mạch</h3>
{_kv_table([("Tên máy", may.get("ten_may")), ("Hãng / Model", f"{may.get('hang')} {may.get('model')}"), ("Loại máy", may.get("loai_may")), ("Serial", may.get("serial")), ("Mainboard", f"{may.get('hang_mainboard','')} {may.get('model_mainboard','')}"), ("Chipset", may.get("chipset")), ("BIOS", f"{may.get('bios_version')} — {may.get('bios_date')}")])}
<h3>Windows</h3>
{_kv_table([("Hệ điều hành", win.get("ten")), ("Phiên bản", win.get("version")), ("Build", win.get("build")), ("Kiến trúc", win.get("arch")), ("Bản quyền", win.get("kich_hoat")), ("Kênh bản quyền", win.get("kenh_ban_quyen")), ("Key (5 số cuối)", win.get("key_cuoi") or "Không đọc được"), ("Hạn kích hoạt", win.get("het_han_ban_quyen")), ("Đánh giá bản quyền", win.get("ket_luan_ban_quyen") or "Không đọc được"), ("Ngày cài", win.get("ngay_cai")), ("Uptime", win.get("uptime"))])}
<h3>CPU</h3>
{_kv_table([("Tên", cpu.get("ten")), ("Nhân / Luồng", f"{cpu.get('nhan')} nhân / {cpu.get('luong')} luồng"), ("Xung cơ bản", cpu.get("xung_co_ban")), ("Xung tối đa", cpu.get("xung_toi_da")), ("Sử dụng hiện tại", cpu.get("su_dung")), ("Nhiệt độ", cpu.get("nhiet_do"))])}
<h3>RAM</h3>
{_kv_table([("Tổng dung lượng", ram.get("tong")), ("Đang dùng", ram.get("da_dung")), ("Khe cắm", ram.get("khe_trong")), ("Kênh", ram.get("kenh"))])}
<ul>{ram_html or '<li>Không đọc được chi tiết thanh RAM.</li>'}</ul>
<h3>GPU</h3>
<ul>{gpu_html or '<li>Không đọc được GPU.</li>'}</ul>
<h3>Ổ cứng</h3>
<ul>{disk_html or '<li>Không đọc được ổ cứng.</li>'}</ul>
<h3>Màn hình</h3>
{_kv_table([("Độ phân giải", mon.get("do_phan_giai")), ("Tần số quét", mon.get("tan_so")), ("Kích thước", mon.get("kich_thuoc")), ("Số màn hình", mon.get("so_man_hinh"))])}
<h3>Pin</h3>
{pin_block}
<h3>Mạng</h3>
{_kv_table([("Đang kết nối", net.get("ket_noi")), ("Tốc độ link", net.get("link_speed"))])}
<ul>{net_cards or '<li>Không đọc được card mạng.</li>'}</ul>
</div>

<h2>2. Sức khỏe &amp; cảnh báo máy cũ</h2>
<div class="card">
<table class="grid">
<tr><th>Hạng mục</th><th>Đánh giá</th><th style="text-align:center">Điểm</th><th>Giải thích</th></tr>
{''.join(health_rows)}
</table>
</div>

<h2>3. Chi tiết SMART ổ cứng</h2>
<div class="card">
<table class="grid">
<tr><th>Ổ</th><th>Loại</th><th>Sức khỏe</th><th>Nhiệt độ</th><th>Giờ chạy</th><th>Số lần bật/tắt</th><th>Lỗi đọc/ghi</th><th>SMART</th></tr>
{''.join(smart_rows) or '<tr><td colspan="8">Không đọc được SMART.</td></tr>'}
</table>
<p class="muted">Giá trị "Cần quyền Admin" nghĩa là chỉ đọc được khi chạy phần mềm bằng quyền Admin; "Không đọc được" là phần cứng không cung cấp thông số đó.</p>
<h3>Lịch sử lỗi 30 ngày</h3>
{_kv_table([("Màn hình xanh (BSOD)", crash.get("bsod_30_ngay")), ("Tắt đột ngột", crash.get("tat_dot_ngot_30_ngay")), ("Lỗi ổ cứng trong log", crash.get("loi_o_cung_30_ngay"))])}
</div>

<h2>4. Kết quả test chức năng</h2>
<div class="card">
<table class="grid">
<tr><th>Bài test</th><th>Kết quả</th><th>Ghi chú</th></tr>
{''.join(manual_rows) or '<tr><td colspan="3">Chưa chạy bài test tay nào.</td></tr>'}
</table>
</div>

<h2>5. Stress test &amp; Benchmark</h2>
<div class="card">
<table class="grid">
<tr><th>Hạng mục</th><th>Kết quả</th></tr>
{''.join(bench_rows) or '<tr><td colspan="2">Chưa chạy benchmark.</td></tr>'}
</table>
</div>

<h2>6. Thiết bị ngoại vi &amp; Driver</h2>
<div class="card">
<table class="kv">{periph_html}</table>
<h3>Driver thiếu / lỗi</h3>
<ul>{driver_html}</ul>
</div>

<h2>7. Gợi ý giá trị &amp; tuổi máy</h2>
<div class="card">
{_kv_table([("Năm sản xuất ước lượng", tuoi.get("nam_san_xuat")), ("Đã dùng", tuoi.get("da_dung")), ("Chi tiết", "; ".join(tuoi.get("chi_tiet", []))), ("Nhóm máy", phan_loai.get("nhom")), ("Phù hợp", phan_loai.get("phu_hop")), ("Còn dùng tốt", phan_loai.get("con_dung")), ("Giá tham khảo", phan_loai.get("gia_tham_khao"))])}
</div>

<div class="footer">
  {FOOTER}<br>
  Báo cáo tạo lúc {now.strftime('%H:%M:%S %d/%m/%Y')} • Phần mềm không gửi dữ liệu đi đâu.
</div>
</div></body></html>"""
    return doc


def build_txt(overview: dict, health: dict, smart: list[dict], crash: dict,
              manual_tests: dict, benchmarks: dict) -> str:
    now = dt.datetime.now()
    may = overview.get("may", {})
    win = overview.get("windows", {})
    cpu = overview.get("cpu", {})
    ram = overview.get("ram", {})
    gpus = overview.get("gpu", [])
    disks = overview.get("o_cung", [])
    mon = overview.get("man_hinh", {})
    pin = overview.get("pin", {})
    net = overview.get("mang", {})
    pl = health.get("phan_loai", {})
    L: list[str] = []
    L.append("=" * 66)
    L.append("            BÁO CÁO KIỂM TRA MÁY TÍNH — VHP CheckPC")
    L.append("=" * 66)
    L.append(f"Thời gian: {now.strftime('%H:%M:%S %d/%m/%Y')}")
    L.append(f"Máy: {may.get('ten_may')} — {may.get('hang')} {may.get('model')}")
    L.append(f"Serial: {may.get('serial')}  |  BIOS: {may.get('bios_version')} ({may.get('bios_date')})")
    L.append("")
    L.append(f"ĐIỂM TỔNG KẾT: {health.get('diem')}/100")
    L.append(f"KẾT LUẬN: {health.get('ket_luan')}")
    L.append("")
    L.append("--- SỨC KHỎE TỪNG HẠNG MỤC ---")
    for m in health.get("muc", []):
        label = MUC_COLORS.get(m.get("muc_do", "khong_ro"), ("", "?", ""))[1]
        L.append(f"  [{label}] {m.get('ten')}: {m.get('giai_thich')}")
    L.append("")
    L.append("--- CẤU HÌNH ---")
    L.append(f"Windows : {win.get('ten')} build {win.get('build')} ({win.get('arch')}), {win.get('kich_hoat')}, cài {win.get('ngay_cai')}, uptime {win.get('uptime')}")
    L.append(f"Bản quyền: kênh {win.get('kenh_ban_quyen')} | key ...{win.get('key_cuoi') or '?'} | {win.get('het_han_ban_quyen')}")
    L.append(f"          {win.get('ket_luan_ban_quyen') or ''}")
    L.append(f"CPU     : {cpu.get('ten')} — {cpu.get('nhan')} nhân / {cpu.get('luong')} luồng, max {cpu.get('xung_toi_da')}, nhiệt độ {cpu.get('nhiet_do')}")
    L.append(f"RAM     : {ram.get('tong')} — {ram.get('khe_trong')}, {ram.get('kenh')}")
    for s in ram.get("khe", []):
        L.append(f"          + {s.get('dung_luong')} {s.get('loai')} {s.get('bus')} {s.get('hang')}")
    for g in gpus:
        L.append(f"GPU     : {g.get('ten')} — VRAM {g.get('vram')}, driver {g.get('driver')} ({g.get('driver_date')})")
    for d in disks:
        L.append(f"Ổ cứng  : {d.get('ten')} — {d.get('loai')}, {d.get('dung_luong')}")
    L.append(f"Màn hình: {mon.get('do_phan_giai')} @ {mon.get('tan_so')}, {mon.get('kich_thuoc')}, {mon.get('so_man_hinh')} màn hình")
    L.append(f"Pin     : " + (f"thiết kế {pin.get('thiet_ke')}, hiện {pin.get('toi_da_hien_tai')}, chai {pin.get('chai')}, {pin.get('trang_thai')}" if pin.get("co_pin") else "Không có pin / không đọc được"))
    L.append(f"Mạng    : {net.get('ket_noi')}")
    L.append("")
    L.append("--- SMART Ổ CỨNG ---")
    for d in smart:
        L.append(f"  {d.get('ten')}: {d.get('suc_khoe')} | nhiệt độ {d.get('nhiet_do')} | giờ chạy {d.get('gio_chay')} | SMART {d.get('canh_bao_smart')}")
    L.append("")
    L.append("--- LỊCH SỬ LỖI 30 NGÀY ---")
    L.append(f"  BSOD: {crash.get('bsod_30_ngay')} | Tắt đột ngột: {crash.get('tat_dot_ngot_30_ngay')} | Lỗi ổ: {crash.get('loi_o_cung_30_ngay')}")
    L.append("")
    L.append("--- TEST CHỨC NĂNG ---")
    for name, res in manual_tests.items():
        st = res.get("ket_qua", "?") if isinstance(res, dict) else str(res)
        note = res.get("ghi_chu", "") if isinstance(res, dict) else ""
        L.append(f"  {name}: {st}" + (f" — {note}" if note else ""))
    L.append("")
    L.append("--- BENCHMARK ---")
    for name, b in benchmarks.items():
        if isinstance(b, dict):
            L.append(f"  {name}: {b.get('ket_luan', '')}")
    L.append("")
    L.append("--- PHÂN LOẠI & GIÁ TRỊ ---")
    L.append(f"  Nhóm: {pl.get('nhom')} — {pl.get('phu_hop')}")
    L.append(f"  {pl.get('con_dung')}")
    L.append(f"  {pl.get('gia_tham_khao')}")
    L.append("")
    L.append("=" * 66)
    L.append(f"  {FOOTER}")
    L.append("=" * 66)
    return "\r\n".join(L)


def build_short_summary(overview: dict, health: dict) -> str:
    may = overview.get("may", {})
    cpu = overview.get("cpu", {})
    ram = overview.get("ram", {})
    gpus = overview.get("gpu", [])
    disks = overview.get("o_cung", [])
    mon = overview.get("man_hinh", {})
    pin = overview.get("pin", {})
    pl = health.get("phan_loai", {})
    lines = [
        f"💻 {may.get('hang')} {may.get('model')} — {may.get('loai_may')}",
        f"CPU: {cpu.get('ten')} ({cpu.get('nhan')}C/{cpu.get('luong')}T)",
        f"RAM: {ram.get('tong')} {ram.get('kenh', '')}".strip(),
        "GPU: " + ", ".join(g.get("ten", "") for g in gpus[:2]),
        "Ổ cứng: " + "; ".join(f"{d.get('ten')} ({d.get('dung_luong')})" for d in disks[:3]),
        f"Màn hình: {mon.get('do_phan_giai')} @ {mon.get('tan_so')}",
    ]
    if pin.get("co_pin"):
        lines.append(f"Pin: chai {pin.get('chai')}, {pin.get('trang_thai')}")
    lines.append(f"Điểm máy: {health.get('diem')}/100 — {health.get('ket_luan')}")
    lines.append(f"Nhóm: {pl.get('nhom')} ({pl.get('phu_hop')})")
    lines.append(f"Ngày kiểm tra: {dt.datetime.now().strftime('%d/%m/%Y %H:%M')}")
    return "\n".join(lines)


def save_reports(output_dir: str, overview: dict, health: dict, smart: list[dict],
                 crash: dict, manual_tests: dict, benchmarks: dict) -> dict:
    """Ghi HTML + TXT. Trả về {'html': path, 'txt': path}."""
    os.makedirs(output_dir, exist_ok=True)
    may = str(overview.get("may", {}).get("ten_may", "may")).replace(" ", "_")
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"VHP_CheckPC_{may}_{stamp}"
    html_path = os.path.join(output_dir, base + ".html")
    txt_path = os.path.join(output_dir, base + ".txt")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(build_html(overview, health, smart, crash, manual_tests, benchmarks, html_path))
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(build_txt(overview, health, smart, crash, manual_tests, benchmarks))
    return {"html": html_path, "txt": txt_path}
