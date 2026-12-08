@echo off
cd /d "%~dp0"
for /L %%i in (1,1,10) do (
    python local_metrics.py --once
    timeout /t 2 /nobreak >nul
)
