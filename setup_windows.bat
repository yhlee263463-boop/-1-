@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo ===== SlideCut 자동 설치 =====
echo 필요한 프로그램이 없으면 자동으로 설치해요. 중간에 "변경을 허용할까요?" 창이 뜨면 [예]를 눌러 주세요.
echo.

set "WG=1"
where winget >nul 2>nul
if errorlevel 1 set "WG=0"
if "%WG%"=="0" echo [주의] winget이 없어 자동 설치를 못 해요. Microsoft Store에서 '앱 설치 관리자'를 업데이트하세요.

set "WGOPT=--silent --accept-package-agreements --accept-source-agreements"

rem ---------- 1. Python ----------
echo [1/5] Python 3.10 이상 확인
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto py_ok
for %%V in (313 312 311 310) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if defined PY goto py_ok
if "%WG%"=="0" goto py_fail
echo       Python이 없어 설치해요...
winget install -e --id Python.Python.3.12 --scope user %WGOPT%
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto py_ok
:py_fail
echo [문제] Python을 설치하지 못했어요. python.org 에서 직접 설치한 뒤 이 파일을 다시 실행하세요.
pause
exit /b 1
:py_ok
echo       사용할 Python: %PY%

rem ---------- 2. Tesseract ----------
echo [2/5] Tesseract 확인
where tesseract >nul 2>nul
if not errorlevel 1 goto tess_ok
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" goto tess_ok
if "%WG%"=="0" goto tess_skip
echo       Tesseract가 없어 설치해요...
winget install -e --id UB-Mannheim.TesseractOCR %WGOPT%
goto tess_ok
:tess_skip
echo [문제] Tesseract를 자동 설치하지 못했어요. HANDOFF.md 의 수동 설치 방법을 참고하세요.
:tess_ok

rem ---------- 3. FFmpeg ----------
echo [3/5] FFmpeg 확인
where ffmpeg >nul 2>nul
if not errorlevel 1 goto ff_ok
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" goto ff_ok
if "%WG%"=="0" goto ff_ok
echo       FFmpeg가 없어 설치해요...
winget install -e --id Gyan.FFmpeg %WGOPT%
:ff_ok

rem ---------- 4. 파이썬 패키지 ----------
echo [4/5] 가상환경 만들고 패키지 설치 - 몇 분 걸려요
if not exist venv "%PY%" -m venv venv
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto pip_fail

rem ---------- 5. 한국어 글자 데이터 + 음성 인식 모델 ----------
echo [5/5] 한국어 글자 데이터 받기
python install_extras.py
echo.
choice /c YN /m "음성 인식 모델 small, 약 0.5GB 도 지금 받을까요"
if errorlevel 2 goto check
python install_extras.py --stt-model small

:check
echo.
python check_setup.py
echo.
pause
exit /b 0

:pip_fail
echo [문제] 패키지 설치에 실패했어요. 위 오류 메시지를 복사해 두세요.
pause
exit /b 1
