@echo off
title Compilador DualSense Windows Audio & Mic Mute Sync PS5 y PS4 v36
color 0A

echo ============================================================
echo   COMPILANDO DUALSENSE WINDOWS AUDIO & MIC MUTE SYNC (v36)
echo ============================================================
echo.

echo [*] Instalando librerias necesarias...
pip install hidapi pycaw comtypes pyinstaller

echo.
echo [*] Creando ejecutable .EXE...
pyinstaller --onefile --noconsole --name "DualSense_Volume_Control" DualSense_Volume_Control_GUI.py

echo.
echo ============================================================
echo   ¡PROCESO FINALIZADO CON EXITO!
echo   Tu ejecutable .exe esta en la carpeta "dist".
echo ============================================================
echo.
pause
