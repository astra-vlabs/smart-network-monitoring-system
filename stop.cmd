@echo off
setlocal EnableDelayedExpansion

:: ============================================================================
:: SwatchMonitor - Stop Services
:: ============================================================================

title SwatchMonitor - Stopping Services

set "LINE==============================================================================="

echo.
echo %LINE%
echo    SwatchMonitor - Stopping Services
echo %LINE%
echo.

:: Stop all SwatchMonitor services by wildcard
echo    Stopping all SwatchMonitor services...
taskkill /FI "WINDOWTITLE eq SwatchMonitor-*" /T /F >nul 2>&1

:: Also stop legacy service names (backwards compatibility)
taskkill /FI "WINDOWTITLE eq SNMP Poller*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Syslog Server*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq NetFlow Collector*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Anomaly Detection*" /T /F >nul 2>&1

echo.
echo %LINE%
echo    All SwatchMonitor services stopped
echo %LINE%
echo.
echo    Press any key to exit...
pause >nul
exit /b 0
