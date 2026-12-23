"""Testes, espelhando as pastas de codigo\\. Rodar da raiz do repositório: python -m testes.tema.testar_mapas"""
import os
import sys

import codigo  # noqa: F401  (as camadas no caminho de importação)

# os testes se importam entre si pelo nome (ex.: testar_opcoes usa testar_motor)
for _g in ("ferramentas", "instalador", "site", "tema"):
    _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), _g)
    if _p not in sys.path:
        sys.path.append(_p)
