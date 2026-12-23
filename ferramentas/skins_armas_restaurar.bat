@echo off
rem Devolve o data\elements.data original (desfaz as skins de armas). Feche o jogo antes.
chcp 65001 >nul
cd /d "%~dp0.."
python -X utf8 -m codigo.tema.itens.skins_armas restaurar %*
pause
