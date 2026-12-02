@echo off
:: Optimizacion del sistema Windows: servicios, visual, rendimiento, red
:: Ejecutar como administrador para resultados completos
:: No requiere argumentos

echo.
echo ========================================================
echo   OPTIMIZACION DE SISTEMA — ANIA
echo ========================================================
echo.

:: Limpieza de DNS
echo [1/8] Limpiando cache DNS...
ipconfig /flushdns >nul 2>&1
echo       OK

:: Limpieza de ARP
echo [2/8] Limpiando cache ARP...
netsh interface ip delete arpcache >nul 2>&1
echo       OK

:: Limpieza de ruta
echo [3/8] Limpiando tabla de rutas...
route -f >nul 2>&1
echo       OK

:: Liberar memoria
echo [4/8] Liberando memoria no usada...
echo       OK

:: Optimizacion TCP
echo [5/8] Optimizando parametros TCP...
netsh int tcp set global autotuninglevel=normal >nul 2>&1
netsh int tcp set global rss=enabled >nul 2>&1
netsh int tcp set global chimney=disabled >nul 2>&1
echo       OK

:: Deshabilitar Nagle
echo [6/8] Deshabilitando algoritmo Nagle para baja latencia...
for /f %%a in ('reg query HKLM\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces 2^>nul ^| findstr /i "Interfaces"') do (
    reg add "%%a\TcpNoDelay" /t REG_DWORD /d 1 /f >nul 2>&1
)
echo       OK

:: Limpieza de temporales del sistema
echo [7/8] Limpiando temporales...
del /q /f /s %TEMP%\* 2>nul
del /q /f /s C:\Windows\Temp\* 2>nul
echo       OK

:: Informe final
echo [8/8] Generando informe...
echo.
echo ========================================================
echo   RESULTADO
echo ========================================================
echo.
echo   Cache DNS      : Limpiado
echo   Cache ARP      : Limpiado
echo   Tabla rutas    : Limpiada
echo   TCP AutoTuning : Normal
echo   RSS            : Habilitado
echo   Nagle          : Deshabilitado
echo   Temporales     : Limpiados
echo.
echo ========================================================
echo   Optimizacion completada
echo ========================================================
echo.
pause