@echo off
chcp 65001 >nul
title BotLibri
cd /d "%~dp0"

if not exist config.py (
    copy config.example.py config.py >nul
    echo.
    echo  Ho creato config.py: scrivi fra le virgolette il token del bot e gli ID,
    echo  salva, chiudi il Blocco note e avvia di nuovo questo file.
    echo  config.py was created: fill it in, save it and run this file again.
    echo.
    start "" notepad config.py
    pause
    exit /b 0
)

if not exist .venv\Scripts\python.exe (
    echo  Preparo l'ambiente Python, solo la prima volta...
    py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
    echo.
    echo  [ERRORE] Python non trovato. Installa Python 3.10 o superiore da
    echo  https://www.python.org/downloads/ e spunta "Add python.exe to PATH".
    pause
    exit /b 1
)

if not exist .venv\pronto.txt (
    echo  Installo le dipendenze...
    .venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 (
        echo.
        echo  [ERRORE] Installazione non riuscita. Controlla la connessione e riprova.
        pause
        exit /b 1
    )
    echo ok>.venv\pronto.txt
)

echo.
echo  Avvio il bot. Per fermarlo: Ctrl+C oppure chiudi questa finestra.
echo.
.venv\Scripts\python.exe Start.py
pause
