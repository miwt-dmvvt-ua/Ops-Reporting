@echo off
REM Одноразовий парсинг вкладень з Outlook (PDF/DOCX) -> Supabase
cd /d "%~dp0"
python ops_outlook_sync.py --once
if errorlevel 1 (
  echo Помилка. Див. sync.log
  exit /b 1
)
echo Готово. Лог: %~dp0sync.log
