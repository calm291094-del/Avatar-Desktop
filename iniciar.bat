@echo off
title Ania Server Pro
color 0B
echo.
echo  ========================================
echo    ANIA v4.1 PRO - Servidor Offline
echo    Creado por Carlos Lorenzo Marro
echo  ========================================
echo.

cd /d "%~dp0"

:: 1. Buscar Python del sistema (el que ya tiene las librerías)
set PYTHON_CMD=
where py >nul 2>nul && set PYTHON_CMD=py && goto :found
where python >nul 2>nul && set PYTHON_CMD=python && goto :found

:: 2. Si no hay Python del sistema, usar el embebido
if exist "python\python.exe" (
    set PYTHON_CMD=python\python.exe
    goto :found
)

echo [ERROR] No se encontro Python en el sistema ni en la carpeta 'python'
pause
exit /b 1

:found
echo [OK] Python detectado: %PYTHON_CMD%
echo.
echo  ========================================
echo    Iniciando Servidor Ania...
echo    Abre EXACTAMENTE: http://localhost:8080
echo    Ctrl+C para detener
echo  ========================================
echo.

%PYTHON_CMD% ania_server.py

echo.
echo [INFO] El servidor se ha detenido.
pause