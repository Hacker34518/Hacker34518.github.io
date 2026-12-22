@echo off
title Desinstalador DualSense Windows Audio & Mic Mute Sync PS5 y PS4
color 0C

net session >nul 2>&1
if %errorLevel% neq 0 (
    powershell -Command "Start-Process '%~0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   ELIMINANDO AUTO-ARRANQUE Y CERRANDO PROCESOS (PS5 Y PS4)
echo ============================================================
echo.

echo [*] Eliminando Tarea Programada de Windows...
schtasks /Delete /TN "DualSense_Volume_Control_Task" /F >nul 2>&1

echo [*] Cerrando cualquier instancia en ejecucion en segundo plano...
taskkill /F /IM DualSense_Volume_Control.exe >nul 2>&1

echo.
echo ============================================================
echo   ¡PROCESO FINALIZADO Y LIBERADO!
echo ============================================================
echo.
pause
