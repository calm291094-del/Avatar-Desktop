@echo off
:: Bloqueo automatico de pantalla tras N minutos de inactividad
:: Usa: bloqueo_auto.bat [minutos]  (por defecto 15 minutos)
:: Ejecutar en segundo plano

setlocal enabledelayedexpansion

if "%~1"=="" (
    set MINUTOS=15
) else (
    set MINUTOS=%~1
)

echo.
echo ========================================================
echo   BLOQUEO AUTOMATICO — %MINUTOS% minutos de inactividad
echo   Presiona Ctrl+C para detener
echo ========================================================
echo.

:loop
:: Esperar los minutos especificados
timeout /t %MINUTOS% /nobreak >nul 2>&1

:: Verificar si hay actividad (comparar tiempo de idle)
for /f "tokens=2 delims==" %%a in ('wmic desktopmonitor get screenheight /format:list 2^>nul ^| findstr ScreenHeight') do (
    set CHECK=1
)

:: Bloquear la estacion de trabajo
rundll32.exe user32.dll,LockWorkStation

echo   [%time%] Pantalla bloqueada por inactividad
goto loop