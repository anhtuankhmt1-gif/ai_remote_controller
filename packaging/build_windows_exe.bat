@echo off
cd /d "%~dp0..\host-agent"
pyinstaller --onefile --noconsole --name AIRemoteHost agent.py
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "..\packaging\setup_windows.iss"
)
echo Done Windows build.
