@echo off
REM Activate virtual environment and run the app in Chrome
if exist ".venv\Scripts\activate" (
  call .venv\Scripts\activate
)
set FLASK_DEBUG=1
.venv\Scripts\python.exe app.py
