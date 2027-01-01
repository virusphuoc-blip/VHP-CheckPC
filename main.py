"""VHP CheckPC - phần mềm kiểm tra máy tính/laptop cũ. Chạy: python main.py

Chạy kèm --selftest để tự kiểm tra headless (dùng khi test file .exe):
    VHP-CheckPC.exe --selftest
Kết quả ghi vào selftest_log.txt cạnh file chạy, exit code 0 = đạt.
"""
from __future__ import annotations

import os
import sys
import tempfile


def _setup_multiprocessing() -> None:
    """PyInstaller --onefile --windowed: multiprocessing cần freeze_support + temp dir ghi được."""
    import multiprocessing

    multiprocessing.freeze_support()


def _run_selftest() -> int:
    """Kiểm tra E2E không cần màn hình: mở app, quét, chấm điểm, xuất báo cáo."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:  # console Windows có thể là cp1252, không in được tiếng Việt
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception:
        pass
    import time

    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow
    from ui.style import QSS

    log: list[str] = []
    ok = True

    def note(msg: str, passed: bool = True) -> None:
        nonlocal ok
        ok = ok and passed
        log.append(("PASS " if passed else "FAIL ") + msg)

    app = QApplication(sys.argv[:1])
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    t0 = time.time()
    while time.time() - t0 < 40 and win.health is None:
        app.processEvents()
        time.sleep(0.05)
    elapsed = time.time() - t0
    note(f"Quét thông tin trong {elapsed:.1f}s (< 10s lý tưởng, < 40s giới hạn)", elapsed < 40)
    note(f"Thông tin tổng quan đọc được ({len(win.overview or {})} nhóm)", win.overview is not None)
    note(f"SMART đọc được {len(win.smart_disks)} ổ", len(win.smart_disks) > 0)
    note(f"Event log đọc được: {win.crash_hist}", bool(win.crash_hist))
    note(f"Điểm sức khỏe: {win.health.get('diem') if win.health else None}/100", win.health is not None)
    try:  # thông tin chẩn đoán: nguồn nhiệt độ CPU đang dùng (driver DTS hay ACPI)
        from core import cputemp
        from core.sysinfo import read_cpu_temp

        log.append(f"INFO Nhiệt độ CPU: {read_cpu_temp()} (driver cảm biến: {cputemp.last_reason() or 'ok'})")
    except Exception as e:
        log.append(f"INFO Nhiệt độ CPU lỗi: {type(e).__name__}: {e}")
    # test các trang UI đều dựng được
    for idx in range(5):
        win._go(idx)
        app.processEvents()
    note("5 trang giao diện (Tổng quan/Sức khỏe/Test/Benchmark/Báo cáo) hiển thị được")
    # xuất báo cáo
    try:
        from core.report import save_reports

        out_dir = os.path.join(os.getcwd(), "selftest_output")
        if win.overview is not None and win.health is not None:
            paths = save_reports(out_dir, win.overview, win.health, win.smart_disks,
                                 win.crash_hist, {}, {})
            html_ok = os.path.exists(paths["html"]) and os.path.getsize(paths["html"]) > 5000
            txt_ok = os.path.exists(paths["txt"]) and os.path.getsize(paths["txt"]) > 500
            note(f"Xuất HTML ({os.path.getsize(paths['html']) if os.path.exists(paths['html']) else 0} bytes): {paths['html']}", html_ok)
            note(f"Xuất TXT ({os.path.getsize(paths['txt']) if os.path.exists(paths['txt']) else 0} bytes)", txt_ok)
        else:
            note("Xuất báo cáo", False)
    except Exception as e:
        note(f"Xuất báo cáo lỗi: {type(e).__name__}: {e}", False)
    # sao chép tóm tắt
    try:
        from core.report import build_short_summary

        summary = build_short_summary(win.overview, win.health)  # type: ignore[arg-type]
        app.clipboard().setText(summary)
        note("Tạo + sao chép tóm tắt cấu hình vào clipboard", len(summary) > 50)
    except Exception as e:
        note(f"Tóm tắt lỗi: {type(e).__name__}", False)

    win.close()
    log.append("")
    log.append("KẾT QUẢ: " + ("ĐẠT TOÀN BỘ" if ok else "CÓ LỖI"))
    out = "\n".join(log)
    try:
        with open(os.path.join(os.getcwd(), "selftest_log.txt"), "w", encoding="utf-8") as f:
            f.write(out + "\n")
    except Exception:
        pass
    try:  # --windowed: có thể không có stdout
        print(out)
    except Exception:
        pass
    return 0 if ok else 1


def main() -> int:
    _setup_multiprocessing()
    if "--selftest" in sys.argv:
        return _run_selftest()
    if not os.access(tempfile.gettempdir(), os.W_OK):
        tempfile.tempdir = os.environ.get("TEMP") or os.environ.get("TMP") or "."

    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow
    from ui.style import QSS, app_icon_path

    app = QApplication(sys.argv)
    app.setApplicationName("VHP CheckPC")
    app.setOrganizationName("VHP")
    app.setStyleSheet(QSS)
    ico = app_icon_path()
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
