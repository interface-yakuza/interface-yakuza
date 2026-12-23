"""Código do repositório, em camadas. Importar `codigo` põe as pastas das camadas no caminho de importação, então os
módulos se importam pelo nome (import projeto, import pck, import tema_yakuza) e rodam da raiz do repositório:

    python -m codigo.tema.tema_yakuza empacotar --origem <servidor>
    python -m codigo.instalador.montar --edicao publica --versao vX.Y.Z

Quem usa quem: tema lê conteudo\\ e entradas\\; instalador usa tema; publicacao e site usam instalador; motor não usa
nada do restante, porque roda sozinho no PC do jogador (a montagem copia o pck.py e o skins_armas.py para o lado dele).
"""
import os
import sys

_AQUI = os.path.dirname(os.path.abspath(__file__))
CAMADAS = ("comum", "tema", "tema/janelas", "tema/cores", "tema/mapa", "tema/efeito", "tema/itens", "motor",
           "instalador", "publicacao", "site")
for _p in [os.path.join(_AQUI, *c.split("/")) for c in CAMADAS] + [os.path.join(os.path.dirname(_AQUI), "ferramentas")]:
    if _p not in sys.path:
        sys.path.append(_p)
