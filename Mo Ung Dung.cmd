@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Giong Minh
set PYTHONUTF8=1
set UV_CACHE_DIR=%CD%\.cache\uv
echo Dang mo Giong Minh...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "from importlib.util import find_spec; import sys; sys.exit(not all(find_spec(x) for x in 'fastapi uvicorn vieneu imageio_ffmpeg soundfile onnxruntime sea_g2p mcp'.split()))" >nul 2>&1
    if not errorlevel 1 goto models
)
echo Dang cai dat thu vien cho lan chay dau tien...
where uv.exe >nul 2>&1
if errorlevel 1 goto pip
if not exist ".venv\Scripts\python.exe" uv venv --python 3.13 .venv
if errorlevel 1 goto error
uv pip install --python ".venv\Scripts\python.exe" --only-binary :all: -r requirements.txt
if errorlevel 1 goto error
goto models
:pip
python -m venv .venv
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install --only-binary :all: -r requirements.txt
if errorlevel 1 goto error
:models
".venv\Scripts\python.exe" setup_models.py
if errorlevel 1 goto error
".venv\Scripts\python.exe" -u launch.py
if not errorlevel 1 exit /b 0
:error
echo Khong mo duoc ung dung. Xem thong bao phia tren.
pause
exit /b 1
