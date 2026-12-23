@echo off
rem Sincroniza a interface YAKUZA com o servidor (emblemas de clas, mapa de Territorios,
rem icones e arquivos novos), a partir da instalacao ORIGINAL do jogo (somente leitura).
rem Se o servidor mudou: empacota, instala e publica a proxima versao em distribuicao.
rem Se nao mudou: so instala a versao mais recente.
rem Feche o jogo antes. Outra pasta original: sincronizar_servidor.bat --origem "D:\PW\The Classic PW 1.2.6"
chcp 65001 >nul
cd /d "%~dp0.."
python -X utf8 -m codigo.tema.tema_yakuza sincronizar %*
pause
