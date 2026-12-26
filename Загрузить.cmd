@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 1. Загрузить котировки и открыть проект Power BI
echo 2. Только обновить данные для уже открытого отчёта
echo 3. Прочитать сохранённые страницы из папки input
choice /c 123 /n /m "Выберите 1, 2 или 3: "
if errorlevel 3 goto saved
if errorlevel 2 goto update
py -3 -X utf8 update.py --open
goto done
:update
py -3 -X utf8 update.py
goto done
:saved
py -3 -X utf8 update.py --html --open
:done
pause
