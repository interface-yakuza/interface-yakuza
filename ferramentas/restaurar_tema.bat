@echo off
rem Volta o jogo para uma versao publicada em distribuicao (padrao: a ultima publicada)
rem e reaplica o logo do cla. Feche o jogo antes.
rem Outra versao: restaurar_tema.bat --versao v0.1.1
chcp 65001 >nul
cd /d "%~dp0.."
python -X utf8 -m codigo.tema.tema_yakuza restaurar %*
pause
