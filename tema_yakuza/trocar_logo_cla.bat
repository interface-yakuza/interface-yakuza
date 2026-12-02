@echo off
rem Troca o logo do clã (ID 513) no PW. Fica em tema_yakuza; a pasta logo tem só o 24_oni (padrão).
rem   Duplo clique         -> aplica o logo 24_oni (LOGO do script) no jogo
rem   Arrastar uma imagem  -> usa essa imagem
rem   trocar_logo_cla.bat 5          -> usa o logo 05_... da pasta logo\
rem   trocar_logo_cla.bat imagem.png --cla 1234   -> outro clã
rem   trocar_logo_cla.bat --restaurar             -> volta o original
chcp 65001 >nul
python "%~dp0trocar_logo_cla.py" %*
pause
