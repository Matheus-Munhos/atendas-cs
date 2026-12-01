@echo off
chcp 65001 >nul
title Portal Atendas CS
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 goto usar_py
where python >nul 2>nul
if not errorlevel 1 goto usar_python

echo Python nao encontrado.
echo Instale o Python 3.8 ou mais novo em https://www.python.org/downloads/
echo Na instalacao, marque a opcao "Add Python to PATH".
pause
exit /b 1

:usar_py
set "PY=py -3"
goto iniciar

:usar_python
set "PY=python"

:iniciar
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8080"
%PY% servidor\app.py %*
pause
