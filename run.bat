@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" py -m venv .venv
call ".venv\Scripts\activate.bat"
if exist ".venv\deps_v1.flag" goto run
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto fail
echo ok> ".venv\deps_v1.flag"
:run
python app.py
if errorlevel 1 pause
goto end
:fail
echo Dependency install failed. Check internet and run again.
pause
:end
