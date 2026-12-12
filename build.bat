@echo off
REM Build VHP CheckPC thanh 1 file .exe portable (dist\VHP-CheckPC.exe)
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :err
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name VHP-CheckPC ^
  --icon assets\logo.ico ^
  --add-data "assets;assets" ^
  --hidden-import wmi ^
  --hidden-import win32com ^
  --hidden-import win32com.client ^
  --hidden-import pythoncom ^
  --hidden-import pywintypes ^
  --hidden-import PyQt6.QtMultimedia ^
  --hidden-import PyQt6.QtMultimediaWidgets ^
  --collect-submodules wmi ^
  main.py || goto :err
echo.
echo === Build xong: dist\VHP-CheckPC.exe ===
exit /b 0
:err
echo === BUILD LOI ===
exit /b 1
