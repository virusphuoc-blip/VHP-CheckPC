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
4. **Stress test + Benchmark**: CPU 60s (biểu đồ nhiệt độ/xung, tự dừng ở 95°C, phát hiện throttling), ổ cứng, mạng, **Test RAM nâng cao** và **GPU Stress & Benchmark Studio** chuyên nghiệp:
   - Test RAM nâng cao ngay trong Windows: ghi/đọc 5 thuật toán (mẫu hằng, checkerboard, walking-1, địa chỉ, ngẫu nhiên) × nhiều lượt trên vùng RAM trống, báo lỗi tới từng byte kèm địa chỉ; chọn dung lượng theo RAM trống, dừng bất cứ lúc nào.
   - Test RAM lỗi bằng công cụ ngoài: mở Windows Memory Diagnostic (test toàn bộ RAM khi khởi động lại) + đọc kết quả từ Event Log, và hướng dẫn MemTest86 ghi ra USB/thẻ nhớ để test RAM ngoài Windows.
   - 4 bài test 3D bằng OpenGL shader: FurMark stress (volumetric torus), Mandelbulb fractal, 3D wave/game-like, artifact & tearing scanner.
   - Đo FPS trung bình, 1% Low, 0.1% Low, Min/Max, stutter %, điểm 3D chuẩn hóa theo độ phân giải.
   - Cảm biến realtime: nhiệt độ, tải GPU/Mem, VRAM, xung core/mem, công suất, quạt (NVIDIA qua nvidia-smi; Intel/AMD qua Windows GPU Performance Counters).
   - Test toàn vẹn VRAM (ghi/đọc pattern bằng shader, phát hiện lỗi bit/artifact) và đo băng thông.
   - Tự dừng khi quá nhiệt (85-95°C tùy chọn), phát hiện thermal throttling, cảnh báo khi đang chạy bằng driver đồ họa cơ bản hoặc iGPU thay vì card rời.
5. **Báo cáo**: xuất HTML đẹp (in được) + TXT, sao chép tóm tắt cấu hình, gợi ý giá trị còn lại tham khảo.
6. **Sao lưu / Khôi phục driver** (cần Admin): xuất toàn bộ driver thiết bị (OEM) ra thư mục bằng DISM, cài lại hàng loạt bằng pnputil — hữu ích khi cài Windows mới không cần tải lại từng driver.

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
core/              # sysinfo, smart, events, health, bench, gpu_bench, report
ui/                # giao diện PyQt6: main_window, testpages, hwtestpages, bench_tab, gpu_test_dialog...
assets/            # logo + icon
docs/screenshots/  # ảnh chụp giao diện
build.bat          # script build .exe
```

## Ghi chú

- Windows Defender / SmartScreen có thể cảnh báo file chưa ký số: bấm **More info → Run anyway** (bình thường với exe PyInstaller chưa mua chứng chỉ ký số).
- Một số thông tin (SMART chi tiết, nhiệt độ CPU) chỉ đọc được khi chạy bằng quyền Admin.
- Nhiệt độ CPU đọc từ cảm biến DTS qua **LibreHardwareMonitor** (giấy phép MPL-2.0, cách HWiNFO/Core Temp/HWMonitor vẫn đo): cần quyền Admin để nạp driver đọc MSR. Không có Admin thì app thử vùng nhiệt ACPI (nhiều laptop có, nhiều máy bàn không có cảm biến CPU ở đó).

---
Phiên bản 1.3/01/27 — lienhe@vhphuoc.io.vn
