@echo off
REM Run app with debug disabled for a cleaner startup.
set FLASK_DEBUG=0
.venv\Scripts\python.exe app.py
