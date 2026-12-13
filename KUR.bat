@echo off
chcp 65001 >nul
title Sesli Kitap Yap kurulumu
rem PDF / EPUB / TXT dosyasini internetsiz Turkce sesli kitaba cevirir: tek tikla kurulum. Ayrinti: README.md
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\kur.ps1" %*
pause
