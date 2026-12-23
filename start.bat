@echo off
rem First run installs and configures lohvizor, next runs just start it.
cd /d "%~dp0"
if exist .venv\Scripts\lohvizor.exe goto run
where py >nul 2>nul
if %errorlevel%==0 (py -3 install.py) else (python install.py)
if errorlevel 1 goto end
:run
.venv\Scripts\python.exe -m lohvizor launch %*
if not errorlevel 1 exit /b 0
:end
pause
