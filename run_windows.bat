@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist venv (
  echo 먼저 setup_windows.bat 을 실행하세요.
  pause
  exit /b 1
)
call venv\Scripts\activate.bat
echo SlideCut 을 켜는 중이에요. 잠시 뒤 브라우저가 열려요.
echo 끝내려면 이 창에서 Ctrl + C 를 누르거나 창을 닫으세요.
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8000"
python app.py
pause
