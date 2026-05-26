# MediMind — Healthcare Assistant

Quick start:

1. Create and activate a virtual environment (optional but recommended):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies:

```powershell
pip install -r requirements.txt
```

3. Run the app:

```powershell
python app.py
```

Or on Windows use the provided `run.bat`:

```powershell
.\run.bat
```

For production-style startup with debug mode off:

```powershell
.\run-production.bat
```

Environment variables:

- `FLASK_DEBUG` — set to `0` or `1` to control debug mode (default: `1`)
- `FLASK_HOST` — host to bind (default: `127.0.0.1`)
- `FLASK_PORT` — port to listen on (default: `5000`)
