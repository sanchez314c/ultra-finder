@echo off
REM UltraFinder - Windows Source Runner

setlocal enabledelayedexpansion

echo === Running UltraFinder from source (Windows) ===

if exist "pyproject.toml" (
    if not exist "venv" python -m venv venv
    call venv\Scripts\activate
    pip install -r requirements.txt -q 2>/dev/null
    python src\main.py
) else if exist "requirements.txt" (
    if not exist "venv" python -m venv venv
    call venv\Scripts\activate
    pip install -r requirements.txt -q 2>/dev/null
    python src\main.py
)

endlocal
