"""Caminhos e tipos comuns do motor. Só biblioteca padrão (roda no Python embutido do instalador)."""
import os
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
# No instalador o pck.py vem ao lado do motor; no projeto, fica em tema_yakuza.
if not os.path.isfile(os.path.join(AQUI, "pck.py")):
    _tema = os.path.join(os.path.dirname(os.path.dirname(AQUI)), "tema_yakuza")
    if _tema not in sys.path:
        sys.path.insert(0, _tema)


class ErroMotor(Exception):
    """Erro com mensagem para o jogador. codigo identifica o caso para a tela."""

    def __init__(self, codigo, mensagem):
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
