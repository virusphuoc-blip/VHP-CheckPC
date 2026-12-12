"""Đọc bản quyền Windows: đã kích hoạt chưa, kênh bản quyền (OEM/Retail/MAK/KMS),
có dấu hiệu crack/KMS lậu hay không.

Không cần admin cho phần lớn kiểm tra (slmgr /dli chạy được với user thường).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

UNKNOWN = "Không đọc được"


def _no_window() -> int:
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _run(cmd: list[str], timeout: int = 30) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=_no_window(), errors="replace")
        return ((r.stdout or "") + (r.stderr or "")).strip()
    except Exception:
        return ""


def _slmgr(flag: str) -> str:
    return _run(["cscript", "//nologo", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                                   "System32", "slmgr.vbs"), flag], timeout=40)


def _parse_slmgr_dli(text: str) -> dict:
    out: dict = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k.startswith("name"):
            out["ten"] = v
        elif k.startswith("description"):
            out["mo_ta"] = v
        elif k.startswith("partial product key"):
            out["key_cuoi"] = v
        elif k.startswith("license status"):
            out["trang_thai_raw"] = v
    return out


def _channel_vi(raw: str) -> str:
    t = raw.lower()
    if "retail" in t:
        return "Retail (bán lẻ)"
    if "oem_slp" in t or "oem:slp" in t:
        return "OEM SLP (theo BIOS hãng)"
    if "oem_dm" in t or "oem:dm" in t:
        return "OEM DM (key nhúng BIOS)"
    if "oem" in t:
        return "OEM"
    if "kmsclient" in t or "volume_kms" in t:
        return "Volume KMS (kích hoạt qua máy chủ KMS)"
    if "mak" in t:
        return "Volume MAK (key doanh nghiệp)"
    if "volume" in t:
        return "Volume"
    return raw or UNKNOWN


def _activation_expiry() -> str:
    text = _slmgr("/xpr")
    if re.search(r"permanent", text, re.I):
        return "Vĩnh viễn (không hết hạn)"
    m = re.search(r"(\d{1,2}/\d{1,2}/\d{4}[\s\d:]*)", text)
    if m:
        return f"Hết hạn: {m.group(1).strip()}"
    if text:
        return text.splitlines()[-1].strip()[:80]
    return UNKNOWN


def _kms_from_wmi() -> dict:
    res = {"kms_server": "", "kms_port": "", "key_oem_bios": ""}
    try:
        import wmi

        c = wmi.WMI()
        svc = c.SoftwareLicensingService()
        if svc:
            s = svc[0]
            res["kms_server"] = (getattr(s, "KeyManagementServiceMachine", "") or "").strip()
            res["kms_port"] = str(getattr(s, "KeyManagementServicePort", "") or "").strip()
            oem = (getattr(s, "OA3xOriginalProductKey", "") or "").strip()
            if oem:
                res["key_oem_bios"] = "Có key OEM nhúng trong BIOS" + (f" (đuôi {oem[-5:]})" if len(oem) >= 5 else "")
    except Exception:
        pass
    return res


def _crack_checks() -> list[dict]:
    """Dấu hiệu crack/KMS lậu phổ biến (KMSpico, KMSAuto, HWID/KMS38...)."""
    signs: list[dict] = []

    def add(dau_hieu: str, muc: str, giai_thich: str) -> None:
        signs.append({"dau_hieu": dau_hieu, "muc": muc, "giai_thich": giai_thich})

    # 1) hosts file chặn máy chủ kích hoạt của Microsoft
    try:
        hosts = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
        with open(hosts, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                low = s.lower()
                if any(d in low for d in ("activation.sls.microsoft.com", "activation-v2", "msftncsi.com", "sls.microsoft.com", "validation.sls")):
                    add("File hosts chặn máy chủ kích hoạt Microsoft",
                        "xau", f"Dòng: '{s[:90]}' - dấu hiệu công cụ crack chặn xác thực bản quyền.")
                    break
    except Exception:
        pass

    # 2) tác vụ hẹn giờ / service / file của công cụ crack phổ biến
    try:
        text = _run(["schtasks", "/query", "/fo", "csv", "/nh"], timeout=30).lower()
        for kw in ("autokms", "kmsauto", "kms_vl_all", "kmspico", "sppextcomobj"):
            if kw in text:
                add(f"Tác vụ hẹn giờ chứa '{kw}'", "xau",
                    "Công cụ kích hoạt lậu (KMS emulator) thường cài tác vụ tự chạy.")
                break
    except Exception:
        pass
    try:
        svc = _run(["powershell", "-NoProfile", "-Command",
                    "Get-Service | Where-Object {$_.Name -match 'KMS|SppExtComObjPatcher|AutoKMS'} | Select-Object -ExpandProperty Name"],
                   timeout=30).lower()
        for name in ("kmse", "autokms", "sppextcomobjpatcher", "kmspico"):
            if name in svc:
                add(f"Service lạ: {name}", "xau", "Service của công cụ kích hoạt lậu đang cài trên máy.")
                break
    except Exception:
        pass
    for path, label in [
        (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "SppExtComObjHook.dll"), "SppExtComObjHook.dll"),
        (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "AutoKMS"), "C:\\Windows\\AutoKMS"),
        (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "KMSAuto"), "C:\\Windows\\KMSAuto"),
        (r"C:\Program Files\KMSpico", "C:\\Program Files\\KMSpico"),
    ]:
        try:
            if os.path.exists(path):
                add(f"File/thư mục crack: {label}", "xau", "Đây là thành phần của công cụ kích hoạt lậu.")
        except Exception:
            pass
    return signs


def get_license_info() -> dict:
    info: dict = {
        "trang_thai": UNKNOWN,
        "kenh": UNKNOWN,
        "key_cuoi": "",
        "het_han": UNKNOWN,
        "kms_server": "",
        "key_oem_bios": "",
        "nghi_van": [],
        "ket_luan": "",
        "muc": "khong_ro",
    }
    dli = _parse_slmgr_dli(_slmgr("/dli"))
    raw_status = dli.get("trang_thai_raw", "")
    if raw_status:
        info["trang_thai"] = "Đã kích hoạt" if raw_status.lower().startswith("licensed") else f"Chưa kích hoạt ({raw_status})"
    info["kenh"] = _channel_vi(dli.get("mo_ta", "")) if dli.get("mo_ta") else UNKNOWN
    info["key_cuoi"] = dli.get("key_cuoi", "")
    if raw_status:
        info["het_han"] = _activation_expiry()
    kms = _kms_from_wmi()
    info["kms_server"] = f"{kms['kms_server']}:{kms['kms_port']}" if kms["kms_server"] else ""
    info["key_oem_bios"] = kms["key_oem_bios"]
    signs = _crack_checks()
    info["nghi_van"] = signs

    licensed = raw_status.lower().startswith("licensed")
    kenh = info["kenh"]
    kms_local = bool(re.match(r"(127\.|localhost|0\.0\.0\.0)", kms["kms_server"].lower()))
    has_crack = any(s["muc"] == "xau" for s in signs)
    if has_crack or kms_local:
        info["muc"] = "xau"
        why = "phát hiện dấu hiệu kích hoạt lậu/crack" if has_crack else "KMS trỏ về máy cục bộ (KMS emulator)"
        info["ket_luan"] = f"NGHI VẤN: {why}. Bản quyền không đáng tin cậy."
    elif licensed and ("Retail" in kenh or "OEM" in kenh):
        info["muc"] = "tot"
        info["ket_luan"] = f"Bản quyền hợp lệ ({kenh}), đã kích hoạt chính thức."
    elif licensed and "MAK" in kenh:
        info["muc"] = "tot"
        info["ket_luan"] = "Đã kích hoạt bằng key doanh nghiệp (MAK) - hợp lệ nếu key chính hãng."
    elif licensed and "KMS" in kenh:
        info["muc"] = "canh_bao"
        server = info["kms_server"] or "không rõ máy chủ"
        info["ket_luan"] = f"Kích hoạt qua KMS ({server}). Bản quyền KMS thường hết hạn sau ~180 ngày - cần xác minh key chính hãng khi mua."
    elif licensed:
        info["muc"] = "canh_bao"
        info["ket_luan"] = f"Đã kích hoạt nhưng kênh bản quyền chưa rõ ({kenh})."
    else:
        info["muc"] = "canh_bao" if not raw_status else "xau"
        info["ket_luan"] = "Windows chưa kích hoạt" + (f" ({raw_status})" if raw_status else " hoặc không đọc được trạng thái") + ". Trừ giá khi mua."
    return info


if __name__ == "__main__":
    import json

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(get_license_info(), ensure_ascii=False, indent=1))
