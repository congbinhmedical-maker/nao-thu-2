@echo off
rem Cài phần Kết nối AI cho Não thứ 2, hoàn toàn không cần mạng, mọi thứ nằm trong thư mục cài (ổ F).
rem Dùng: cai-dat-ai.cmd "F:\NaoThu2"
setlocal
chcp 65001 >nul
set "GOC=%~1"
set "HT=%GOC%\HeThong"
set "LOG=%HT%\cai-dat-ai.log"
set "UV_CACHE_DIR=%HT%\uv-cache"
set "UV_PYTHON_INSTALL_DIR=%HT%\uv-python"
set "UV_NO_CONFIG=1"
set "UV_PYTHON_DOWNLOADS=never"
set "BASIC_MEMORY_CONFIG_DIR=%HT%\basic-memory"
set "HF_HUB_OFFLINE=1"
set "HF_HOME=%HT%\hf"
set "PYTHONUTF8=1"
set "TEMP=%HT%\tam"
set "TMP=%HT%\tam"
if not exist "%TEMP%" mkdir "%TEMP%"

echo [%date% %time%] Bat dau cai Ket noi AI > "%LOG%"

echo Tao moi truong Python... >> "%LOG%"
"%HT%\uv\uv.exe" venv --clear --python "%GOC%\PhanMem\python\python.exe" "%HT%\moi-truong" >> "%LOG%" 2>&1 || goto loi

echo Cai Basic Memory + MarkItDown tu goi co san (offline)... >> "%LOG%"
"%HT%\uv\uv.exe" pip install --offline --no-index --find-links "%HT%\goi" --python "%HT%\moi-truong\Scripts\python.exe" --link-mode copy -r "%HT%\goi\requirements.txt" >> "%LOG%" 2>&1 || goto loi

echo Ghi cau hinh... >> "%LOG%"
"%HT%\moi-truong\Scripts\python.exe" "%GOC%\PhanMem\cai-dat\cau_hinh_ai.py" "%GOC%" >> "%LOG%" 2>&1 || goto loi

echo Lap chi muc tim kiem... >> "%LOG%"
"%HT%\moi-truong\Scripts\basic-memory.exe" reindex --project nao-thu-2 >> "%LOG%" 2>&1

rem Dọn gói cài và bộ nhớ đệm để tiết kiệm dung lượng
rmdir /s /q "%HT%\goi" 2>nul
rmdir /s /q "%HT%\uv-cache" 2>nul
echo [%date% %time%] Xong >> "%LOG%"
exit /b 0

:loi
echo [%date% %time%] LOI - xem chi tiet o tren >> "%LOG%"
exit /b 1
