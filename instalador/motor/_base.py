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


# Nomes de dispositivo do Windows: um arquivo com esse nome (com ou sem extensão) não é um arquivo comum.
NOMES_RESERVADOS = ({"con", "prn", "aux", "nul", "conin$", "conout$"}
                    | {f"{p}{i}" for p in ("com", "lpt") for i in list(range(10)) + ["\u00b9", "\u00b2", "\u00b3"]})


def nome_reservado(parte):
    """True se a parte de um caminho é um nome de dispositivo do Windows (CON, NUL, COM1, LPT1.txt...)."""
    return parte.split(".")[0].strip().lower() in NOMES_RESERVADOS


def descomprimir_limitado(dados, limite):
    """zlib com teto: None se o resultado passar de limite bytes ou se os dados estiverem corrompidos."""
    import zlib
    try:
        d = zlib.decompressobj()
        r = d.decompress(dados, limite + 1)
        if len(r) > limite or d.unconsumed_tail:
            return None
        return r + d.flush()
    except zlib.error:
        return None


class ErroMotor(Exception):
    """Erro com mensagem para o jogador. codigo identifica o caso para a tela."""

    def __init__(self, codigo, mensagem):
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
