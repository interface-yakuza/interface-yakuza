@echo off
rem Verifica o servidor e, se for preciso, monta a proxima versao (tema, instalador e, com a pasta extras, a extensao).
rem Nunca envia nada. Ver ferramentas_repo\atualizar_versao.py.
python "%~dp0ferramentas_repo\atualizar_versao.py" %*
pause
