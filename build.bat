@echo off
setlocal
REM Build VHP CheckPC thanh 1 file .exe portable, ten kem phien ban.
REM Dung: build.bat [phien ban]
REM   build.bat 1.3   -> dist\VHP-CheckPC-v1.3.exe
REM   build.bat       -> lay APP_VERSION trong core\report.py
cd /d "%~dp0"
set VER=%~1
if "%VER%"=="" for /f %%v in ('python -c "from core.report import APP_VERSION; print(APP_VERSION)"') do set VER=%%v
if "%VER%"=="" set VER=dev
python -m pip install -r requirements.txt || goto :err
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name VHP-CheckPC-v%VER% ^
  --icon assets\logo.ico ^
  --add-data "assets;assets" ^
  --hidden-import wmi ^
  --hidden-import win32com ^
  --hidden-import win32com.client ^
  --hidden-import pythoncom ^
  --hidden-import pywintypes ^
  --hidden-import PyQt6.QtMultimedia ^
  --hidden-import PyQt6.QtMultimediaWidgets ^
  --hidden-import clr ^
  --hidden-import clr_loader ^
  --hidden-import pythonnet ^
  --collect-submodules wmi ^
  main.py || goto :err
echo.
echo === Build xong: dist\VHP-CheckPC-v%VER%.exe ===
exit /b 0
:err
echo === BUILD LOI ===
exit /b 1
