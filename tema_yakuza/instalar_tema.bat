@echo off
rem Instala o tema YAKUZA (saida\surfaces.pck + saida\interfaces.pck) no PW e reaplica o logo do cla.
rem Feche o jogo antes. Para instalar so um surfaces.pck: instalar_tema.bat --pacote caminho\surfaces.pck
chcp 65001 >nul
python -X utf8 "%~dp0tema_yakuza.py" instalar %*
pause
