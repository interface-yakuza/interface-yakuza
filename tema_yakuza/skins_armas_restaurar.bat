@echo off
rem Devolve o data\elements.data original (desfaz as skins de armas). Feche o jogo antes.
chcp 65001 >nul
python -X utf8 "%~dp0skins_armas.py" restaurar %*
pause
