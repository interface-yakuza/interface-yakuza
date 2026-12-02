@echo off
rem Aplica as skins de armas de skins_armas.json no data\elements.data do jogo.
rem Mostra as trocas e pede confirmacao antes de gravar. Feche o jogo antes.
rem So ver o que mudaria: skins_armas_aplicar.bat --simular
chcp 65001 >nul
python -X utf8 "%~dp0skins_armas.py" aplicar --perguntar %*
pause
