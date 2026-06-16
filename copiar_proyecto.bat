@echo off
set ORIGEN=%~dp0
set DESTINO=D:\biosidus-mant-programas

echo Copiando archivos a %DESTINO%...

xcopy "%ORIGEN%*.py" "%DESTINO%\" /Y
xcopy "%ORIGEN%*.txt" "%DESTINO%\" /Y
xcopy "%ORIGEN%*.bat" "%DESTINO%\" /Y /EXCLUDE:%ORIGEN%copiar_proyecto.bat
xcopy "%ORIGEN%templates\*" "%DESTINO%\templates\" /Y /I

echo.
echo Listo! Archivos copiados a %DESTINO%
pause
