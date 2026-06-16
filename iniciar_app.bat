@echo off
REM ============================================================
REM iniciar_app.bat - Inicia la interfaz web
REM Doble click para abrir la app en el navegador
REM ============================================================
cd /d D:\biosidus-mant-programas
echo Iniciando Sistema de Mantenimiento BIOSIDUS...
echo Abri el navegador en: http://localhost:5000
echo.
echo Presiona Ctrl+C para detener el servidor.
echo.
python app.py
pause
