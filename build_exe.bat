@echo off
rem Builds BatchMouse.exe (folder dist\BatchMouse) and, if Inno Setup is installed, an installer.
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" py -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-build.txt
if errorlevel 1 goto fail
pyinstaller BatchMouse.spec --noconfirm --clean
if errorlevel 1 goto fail
echo.
echo Built: dist\BatchMouse\BatchMouse.exe
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if "%ISCC%"=="" goto noinno
"%ISCC%" installer.iss
if errorlevel 1 goto fail
echo Installer: installer\BatchMouse-Setup.exe
goto end
:noinno
echo Inno Setup not found - installer skipped. You can zip dist\BatchMouse and share it.
goto end
:fail
echo Build failed. See messages above.
:end
pause
