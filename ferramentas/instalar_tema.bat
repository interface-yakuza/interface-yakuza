@echo off
rem Instala o tema YAKUZA (saida\tema\surfaces.pck e interfaces.pck) no PW e reaplica o logo do cla.
rem Feche o jogo antes. Para instalar so um surfaces.pck: instalar_tema.bat --pacote caminho\surfaces.pck
chcp 65001 >nul
cd /d "%~dp0.."
python -X utf8 -m codigo.tema.tema_yakuza instalar %*
pause
