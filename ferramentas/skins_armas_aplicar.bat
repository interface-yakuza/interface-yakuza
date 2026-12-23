@echo off
rem Aplica as skins de armas de conteudo\receitas\skins_armas.json no data\elements.data do jogo.
rem Mostra as trocas e pede confirmacao antes de gravar. Feche o jogo antes.
rem So ver o que mudaria: skins_armas_aplicar.bat --simular
chcp 65001 >nul
cd /d "%~dp0.."
python -X utf8 -m codigo.tema.itens.skins_armas aplicar --perguntar %*
pause
