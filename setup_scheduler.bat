@echo off
REM ============================================================
REM setup_scheduler.bat - Configura la tarea diaria en Windows
REM Ejecutar UNA VEZ como Administrador
REM ============================================================

echo Configurando tarea programada de mantenimiento BIOSIDUS...

schtasks /create /tn "BIOSIDUS-Mantenimiento-Diario" ^
  /tr "python D:\biosidus-mant-programas\run_daily.py" ^
  /sc DAILY ^
  /st 08:00 ^
  /ru SYSTEM ^
  /f

if %errorlevel% == 0 (
    echo.
    echo [OK] Tarea programada creada correctamente.
    echo      Se ejecutara todos los dias a las 08:00 AM.
) else (
    echo.
    echo [ERROR] No se pudo crear la tarea. Ejecuta este archivo como Administrador.
)

pause
