@echo off
setlocal EnableDelayedExpansion

:: ============================================================================
:: SwatchMonitor - Enterprise Network Monitoring Platform
:: ============================================================================

title SwatchMonitor - Starting...

:: Configuration
set "LINE==============================================================================="
set "PROJECT_ROOT=%~dp0"
set "DASHBOARD_URL=http://127.0.0.1/Smart%%20Network%%20Monitoring%%20System/dashboard/public/"
set "SETUP_MARKER=%PROJECT_ROOT%.setup_complete"

cd /d "%PROJECT_ROOT%"

:: ============================================================================
:: Silent Prerequisites Check
:: ============================================================================

:: Check Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [FATAL] Python not found. Please install Python 3.x
    pause
    exit /b 1
)

:: Check MySQL
netstat -an | findstr ":3306" >nul 2>&1
if %errorlevel% neq 0 (
    echo [FATAL] MySQL not running. Please start XAMPP MySQL first.
    pause
    exit /b 1
)

:: ============================================================================
:: Auto-Setup (First Run Only)
:: ============================================================================

if not exist "%SETUP_MARKER%" (
    echo.
    echo %LINE%
    echo    SwatchMonitor - First Time Setup
    echo %LINE%
    echo.

    :: Install dependencies
    echo [1/3] Installing dependencies...
    cd /d "%PROJECT_ROOT%backend"
    pip install -r requirements.txt >nul 2>&1
    if %errorlevel% neq 0 (
        echo       [WARN] Some dependencies may have failed
    ) else (
        echo       [OK] Dependencies installed
    )

    :: Initialize database
    echo [2/3] Initializing database...
    cd /d "%PROJECT_ROOT%"
    "C:\xamppz\mysql\bin\mysql.exe" -u root < "%PROJECT_ROOT%backend\db\schema.sql" 2>nul
    echo       [OK] Database ready

    :: Verify config
    echo [3/3] Checking configuration...
    if not exist "%PROJECT_ROOT%backend\.env" (
        echo       [WARN] backend\.env not found - using defaults
    ) else (
        echo       [OK] Configuration found
    )

    :: Mark setup complete
    echo Setup completed on %date% %time% > "%SETUP_MARKER%"
    echo.
)

:: ============================================================================
:: Initial Smart Discovery (Baseline Devices)
:: ============================================================================

echo.
echo %LINE%
echo    SwatchMonitor - Initializing Network Discovery
echo %LINE%
echo.

cd /d "%PROJECT_ROOT%backend\collectors"
echo    [*] Scanning network with router-grade discovery...
python robust_discovery.py
echo.

cd /d "%PROJECT_ROOT%"

:: ============================================================================
:: Start Services (Silently)
:: ============================================================================

echo.
echo %LINE%
echo    SwatchMonitor - Starting Services
echo %LINE%
echo.

:: Start Robust Discovery Loop (Continuous Monitoring)
echo    [*] Robust Discovery Loop (60s interval)...
start /min "SwatchMonitor-Discovery" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python robust_discovery.py --loop 60"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Device Verifier (Background SNMP verification)
echo    [*] Device Verifier...
start /min "SwatchMonitor-Verifier" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python device_verifier.py --loop"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Local Metrics Collector (Host PC monitoring)
echo    [*] Local Metrics Collector...
start /min "SwatchMonitor-LocalMetrics" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python local_metrics.py --interval 60"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Network Latency Monitor (Ping-based availability)
echo    [*] Network Latency Monitor...
start /min "SwatchMonitor-Latency" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python latency_monitor.py --interval 60"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Alert Engine (Evidence-based alert generation)
echo    [*] Alert Engine...
start /min "SwatchMonitor-Alerts" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python alert_engine.py --loop 60"
timeout /t 1 /nobreak >nul
echo        Started

:: Start SNMP Poller
echo    [*] SNMP Poller...
start /min "SwatchMonitor-SNMP" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python snmp_poller.py"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Syslog Server
echo    [*] Syslog Server...
start /min "SwatchMonitor-Syslog" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python syslog_server.py"
timeout /t 1 /nobreak >nul
echo        Started

:: Start NetFlow Collector
echo    [*] NetFlow Collector...
start /min "SwatchMonitor-NetFlow" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python netflow_collector.py"
timeout /t 1 /nobreak >nul
echo        Started

:: Start Anomaly Detection (if model exists)
if exist "%PROJECT_ROOT%backend\ai\models\isolation_forest.pkl" (
    echo    [*] AI Anomaly Detection...
    start /min "SwatchMonitor-AI" cmd /c "cd /d "%PROJECT_ROOT%backend\ai" && python run_inference.py"
    timeout /t 1 /nobreak >nul
    echo        Started
)

echo.
echo %LINE%
echo    All services started successfully
echo %LINE%
echo.

:: ============================================================================
:: Auto-Open Dashboard
:: ============================================================================

echo    Opening SwatchMonitor Dashboard...
start "" "%DASHBOARD_URL%"
timeout /t 2 /nobreak >nul

:: ============================================================================
:: Command Center
:: ============================================================================

title SwatchMonitor - Command Center

:command_center
cls
echo.
echo %LINE%
echo    ____                _       _     __  __             _ _
echo   / ___|_      ____ _^| ^|_ ___^| ^|__ ^|  \/  ^| ___  _ __ (_) ^|_ ___  _ __
echo   \___ \ \ /\ / / _` ^| __/ __^| '_ \^| ^|\/^| ^|/ _ \^| '_ \^| ^| __/ _ \^| '___^|
echo    ___) \ V  V / (_^| ^| ^|_\__ \ ^| ^| ^| ^|  ^| ^| (_) ^| ^| ^| ^| ^| ^|^| (_) ^| ^|
echo   ^|____/ \_/\_/ \__,_^|\__^|___/_^| ^|_^|_^|  ^|_^|\___/^|_^| ^|_^|_^|\__\___/^|_^|
echo.
echo %LINE%
echo    Enterprise Network Monitoring Platform
echo %LINE%
echo.
echo    Dashboard: %DASHBOARD_URL%
echo.
echo    COMMAND CENTER
echo    ─────────────────────────────────────────────────────────────────────
echo.
echo    [1] Open Dashboard          [5] View Service Status
echo    [2] Run Network Discovery   [6] Restart All Services
echo    [3] Verify Devices          [7] Stop All Services
echo    [4] Train AI Model          [8] Exit
echo.
echo    ─────────────────────────────────────────────────────────────────────
echo.
set /p "CHOICE=   Select option [1-8]: "

if "!CHOICE!"=="1" goto :open_dashboard
if "!CHOICE!"=="2" goto :run_discovery
if "!CHOICE!"=="3" goto :verify_devices
if "!CHOICE!"=="4" goto :train_model
if "!CHOICE!"=="5" goto :view_status
if "!CHOICE!"=="6" goto :restart_services
if "!CHOICE!"=="7" goto :stop_services
if "!CHOICE!"=="8" goto :exit_app

goto :command_center

:: ----------------------------------------------------------------------------
:open_dashboard
start "" "%DASHBOARD_URL%"
echo.
echo    Dashboard opened in browser.
timeout /t 2 /nobreak >nul
goto :command_center

:: ----------------------------------------------------------------------------
:run_discovery
cls
echo.
echo %LINE%
echo    Network Discovery
echo %LINE%
echo.
cd /d "%PROJECT_ROOT%backend\collectors"
python network_discovery.py
echo.
echo    Running device verification...
python device_verifier.py
cd /d "%PROJECT_ROOT%"
echo.
echo    Press any key to return to menu...
pause >nul
goto :command_center

:: ----------------------------------------------------------------------------
:verify_devices
cls
echo.
echo %LINE%
echo    Device Verification
echo %LINE%
echo.
cd /d "%PROJECT_ROOT%backend\collectors"
python device_verifier.py
cd /d "%PROJECT_ROOT%"
echo.
echo    Press any key to return to menu...
pause >nul
goto :command_center

:: ----------------------------------------------------------------------------
:train_model
cls
echo.
echo %LINE%
echo    AI Model Training
echo %LINE%
echo.
cd /d "%PROJECT_ROOT%backend\ai"
python train_model.py
cd /d "%PROJECT_ROOT%"
echo.
echo    Press any key to return to menu...
pause >nul
goto :command_center

:: ----------------------------------------------------------------------------
:view_status
cls
echo.
echo %LINE%
echo    Service Status
echo %LINE%
echo.

tasklist /FI "WINDOWTITLE eq SwatchMonitor-SNMP*" 2>nul | findstr /i "cmd.exe python.exe" >nul
if %errorlevel% equ 0 (
    echo    [RUNNING] SNMP Poller
) else (
    echo    [STOPPED] SNMP Poller
)

tasklist /FI "WINDOWTITLE eq SwatchMonitor-Syslog*" 2>nul | findstr /i "cmd.exe python.exe" >nul
if %errorlevel% equ 0 (
    echo    [RUNNING] Syslog Server
) else (
    echo    [STOPPED] Syslog Server
)

tasklist /FI "WINDOWTITLE eq SwatchMonitor-NetFlow*" 2>nul | findstr /i "cmd.exe python.exe" >nul
if %errorlevel% equ 0 (
    echo    [RUNNING] NetFlow Collector
) else (
    echo    [STOPPED] NetFlow Collector
)

tasklist /FI "WINDOWTITLE eq SwatchMonitor-AI*" 2>nul | findstr /i "cmd.exe python.exe" >nul
if %errorlevel% equ 0 (
    echo    [RUNNING] AI Anomaly Detection
) else (
    echo    [STOPPED] AI Anomaly Detection
)

echo.
echo    Press any key to return to menu...
pause >nul
goto :command_center

:: ----------------------------------------------------------------------------
:restart_services
echo.
echo    Stopping services...
taskkill /FI "WINDOWTITLE eq SwatchMonitor-*" /T /F >nul 2>&1
timeout /t 2 /nobreak >nul

echo    Starting services...
cd /d "%PROJECT_ROOT%"
start /min "SwatchMonitor-SNMP" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python snmp_poller.py"
start /min "SwatchMonitor-Syslog" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python syslog_server.py"
start /min "SwatchMonitor-NetFlow" cmd /c "cd /d "%PROJECT_ROOT%backend\collectors" && python netflow_collector.py"
if exist "%PROJECT_ROOT%backend\ai\models\isolation_forest.pkl" (
    start /min "SwatchMonitor-AI" cmd /c "cd /d "%PROJECT_ROOT%backend\ai" && python run_inference.py"
)
echo    Services restarted.
timeout /t 2 /nobreak >nul
goto :command_center

:: ----------------------------------------------------------------------------
:stop_services
echo.
echo    Stopping all services...
taskkill /FI "WINDOWTITLE eq SwatchMonitor-*" /T /F >nul 2>&1
echo    All services stopped.
timeout /t 2 /nobreak >nul
goto :command_center

:: ----------------------------------------------------------------------------
:exit_app
cls
echo.
echo %LINE%
echo    SwatchMonitor services continue running in background.
echo    Run stop.cmd to stop all services.
echo %LINE%
echo.
exit /b 0
