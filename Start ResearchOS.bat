@echo off
cd /d "%~dp0"
if not exist ".venv\researchos-ready" (
    echo Setting up ResearchOS. The first run downloads about 1.3 GB of AI models.
    py -3.12 scripts\setup.py
    if errorlevel 1 goto failed
)
echo Open http://127.0.0.1:8090 in your browser. Leave this window open.
".venv\Scripts\python.exe" start.py
if not errorlevel 1 exit /b
:failed
echo Check that 64-bit Python 3.12 and the Microsoft Visual C++ runtime are installed.
pause
