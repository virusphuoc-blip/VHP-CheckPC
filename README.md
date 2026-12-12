# VHP CheckPC

Phần mềm Windows kiểm tra máy tính / laptop cũ trước khi mua: quét cấu hình, chấm sức khỏe, test từng bộ phận, benchmark và xuất báo cáo.

- **Portable**: một file `.exe` duy nhất, chép vào USB, bấm là chạy, không cần cài đặt.
- **Không gửi dữ liệu đi đâu**, không cần internet (trừ bài test tốc độ mạng khi người dùng bấm).
- **Không cần quyền Admin** vẫn dùng được phần lớn chức năng; chức năng cần Admin (SMART sâu, nhiệt độ CPU) có nút "Chạy lại với quyền Admin".
- Giao diện tiếng Việt, chữ lớn, dễ đọc cho người không rành kỹ thuật.

## Ảnh chụp

| Tổng quan | Sức khỏe |
|---|---|
| ![Tổng quan](docs/screenshots/tong-quan.png) | ![Sức khỏe](docs/screenshots/suc-khoe.png) |

| Test chức năng | Báo cáo |
|---|---|
| ![Test](docs/screenshots/test-chuc-nang.png) | ![Báo cáo](docs/screenshots/bao-cao.png) |

## Tính năng chính

1. **Thông tin tổng quan** (tự quét khi mở, < 10 giây): CPU, RAM từng khe, GPU + driver, ổ cứng, màn hình, pin, mạng, thiết bị ngoại vi, driver lỗi.
2. **Sức khỏe + cảnh báo máy cũ**: SMART ổ cứng, pin, nhiệt độ, RAM, tuổi máy, lịch sử BSOD/tắt đột ngột 30 ngày, Windows bản quyền → điểm /100 + kết luận mua được hay không.
3. **Test từng bộ phận**: màn hình (điểm chết), bàn phím ảo, chuột/touchpad, loa + micro, camera, cổng USB, Wi-Fi + Bluetooth, HDMI/LAN, sạc + pin. Có chế độ "Test nhanh 5 phút" và "Test toàn diện".
4. **Stress test + Benchmark**: CPU 60s (biểu đồ nhiệt độ/xung, tự dừng ở 95°C, phát hiện throttling), RAM test, ổ cứng, GPU FPS, mạng.
5. **Báo cáo**: xuất HTML đẹp (in được) + TXT, sao chép tóm tắt cấu hình, gợi ý giá trị còn lại tham khảo.

## Yêu cầu hệ thống

- Windows 10/11 64-bit
- Không cần Python nếu dùng file `.exe` phát hành s���n

## Tự build

```bat
build.bat
```

Hoặc thủ công:

```bat
python -m pip install -r requirements.txt
pyinstaller --noconfirm --clean --onefile --windowed --name VHP-CheckPC ^
  --icon assets\logo.ico --add-data "assets;assets" ^
  --hidden-import wmi --hidden-import win32com --hidden-import win32com.client ^
  --hidden-import pythoncom --hidden-import pywintypes ^
  --hidden-import PyQt6.QtMultimedia --hidden-import PyQt6.QtMultimediaWidgets ^
  --collect-submodules wmi main.py
```

Kết quả: `dist\VHP-CheckPC.exe`.

Chạy bản Python trực tiếp: `python main.py`

## Tự kiểm tra (headless)

```bat
VHP-CheckPC.exe --selftest
```

Kết quả ghi vào `selftest_log.txt` cạnh file chạy (exit code 0 = đạt).

## Cấu trúc

```
main.py            # entry point (có --selftest)
core/              # sysinfo, smart, events, health, bench, report
ui/                # giao diện PyQt6: main_window, testpages, hwtestpages, bench_tab...
assets/            # logo + icon
docs/screenshots/  # ảnh chụp giao diện
build.bat          # script build .exe
```

## Ghi chú

- Windows Defender / SmartScreen có thể cảnh báo file chưa ký số: bấm **More info → Run anyway** (bình thường với exe PyInstaller chưa mua chứng chỉ ký số).
- Một số thông tin (SMART chi tiết, nhiệt độ CPU) chỉ đọc được khi chạy bằng quyền Admin.

---
Phiên bản 1.0.0/12/26 — lienhe@vhphuoc.io.vn
