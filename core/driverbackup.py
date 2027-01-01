"""Sao lưu / khôi phục driver thiết bị trên Windows.

Sao lưu: DISM /online /export-driver — xuất toàn bộ driver bên thứ 3 (OEM).
Khôi phục: pnputil /add-driver ... /subdirs /install — cài lại tất cả .inf trong thư mục.

Cả hai đều cần quyền Admin.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

NEED_ADMIN = "Cần quyền Admin"
UNKNOWN = "Không đọc được"


def is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _run(cmd: list[str], timeout: int = 300) -> tuple[int, str]:
    """Chạy lệnh, trả (returncode, stdout+stderr). Không bao giờ ném exception."""
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        r = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            creationflags=flags,
            errors="replace",
        )
        out = (r.stdout or "") + (r.stderr or "")
        return r.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return -1, "Quá thời gian chờ"
    except Exception as e:
        return -1, f"{type(e).__name__}: {e}"


def list_drivers() -> list[dict]:
    """Liệt kê driver bên thứ 3 (OEM) qua pnputil /enum-drivers."""
    rc, out = _run(["pnputil", "/enum-drivers"], timeout=30)
    if rc != 0:
        return []
    drivers: list[dict] = []
    cur: dict = {}
    for line in out.splitlines():
        line = line.strip()
        if not line:
            if cur:
                drivers.append(cur)
                cur = {}
            continue
        m = re.match(r"(.+?):\s*(.*)", line)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            val = m.group(2).strip()
            cur[key] = val
    if cur:
        drivers.append(cur)
    return drivers


def backup_drivers(dest: str, on_line=None) -> dict:
    """Xuất toàn bộ driver OEM ra thư mục dest. Cần Admin.

    on_line(str): callback nhận từng dòng output (cho UI hiển thị tiến trình).
    Trả: {ok: bool, count: int, dest: str, error: str}
    """
    result = {"ok": False, "count": 0, "dest": dest, "error": ""}
    if not is_admin():
        result["error"] = NEED_ADMIN
        return result
    os.makedirs(dest, exist_ok=True)
    cmd = ["dism", "/online", "/export-driver", f"/destination:{dest}"]
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=flags,
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            lines.append(line)
            if on_line:
                on_line(line)
        proc.wait(timeout=600)
        out = "\n".join(lines)
        m = re.search(r"(\d+)\s*(?:của|of)\s*(?:1\s*)?(?:driver|trình điều khiển)", out, re.I)
        if m:
            result["count"] = int(m.group(1))
        else:
            result["count"] = sum(1 for f in os.listdir(dest) if f.endswith(".inf")) if os.path.isdir(dest) else 0
        result["ok"] = proc.returncode == 0
        if not result["ok"]:
            result["error"] = out[-500:] if out else f"dism trả mã {proc.returncode}"
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
    return result


def restore_drivers(src: str, on_line=None) -> dict:
    """Cài lại tất cả driver .inf trong thư mục src (và thư mục con). Cần Admin.

    Trả: {ok: bool, installed: int, src: str, error: str}
    """
    result = {"ok": False, "installed": 0, "src": src, "error": ""}
    if not is_admin():
        result["error"] = NEED_ADMIN
        return result
    pattern = os.path.join(src, "*.inf")
    cmd = ["pnputil", "/add-driver", pattern, "/subdirs", "/install"]
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=flags,
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            lines.append(line)
            if on_line:
                on_line(line)
        proc.wait(timeout=600)
        out = "\n".join(lines)
        counts = re.findall(r"(\d+)", out)
        result["ok"] = proc.returncode == 0 or "đã cài đặt" in out.lower() or "installed" in out.lower()
        m = re.search(r"(\d+)\s*(?:driver|trình điều khiển).*(?:cài|install)", out, re.I)
        result["installed"] = int(m.group(1)) if m else len(counts)
        if not result["ok"]:
            result["error"] = out[-500:] if out else f"pnputil trả mã {proc.returncode}"
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
    return result


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("Admin:", is_admin())
    print(f"Số driver OEM: {len(list_drivers())}")
    for d in list_drivers()[:5]:
        print(f"  {d.get('published_name','?')} | {d.get('original_name','?')} | {d.get('provider_name','?')}")
