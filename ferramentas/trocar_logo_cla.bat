@echo off
rem Troca o logo do clã (ID 513) no PW. As logos ficam em entradas\servidor\logo (padrão: 24_oni).
rem   Duplo clique         -> aplica o logo 24_oni (LOGO do script) no jogo
rem   Arrastar uma imagem  -> usa essa imagem
rem   trocar_logo_cla.bat 5          -> usa o logo 05_... dessa pasta
rem   trocar_logo_cla.bat imagem.png --cla 1234   -> outro clã
rem   trocar_logo_cla.bat --restaurar             -> volta o original
chcp 65001 >nul
cd /d "%~dp0.."
python -m codigo.tema.trocar_logo_cla %*
pause
