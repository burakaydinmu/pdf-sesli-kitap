@echo off
rem Kitap dosyasini (PDF, EPUB, TXT) bu simgenin ustune surukle-birak ya da cift tikla.
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo Once KUR.bat ile kurulum yap.
  pause
  exit /b 1
)
cd /d "%~dp0"
start "" "%~dp0.venv\Scripts\pythonw.exe" -m sesli_kitap.uygulama %*
