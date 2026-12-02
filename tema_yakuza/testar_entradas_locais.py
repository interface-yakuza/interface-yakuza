"""Testes da conferência das entradas locais (arquivos fora do repositório) do tema e do instalador.

    python testar_entradas_locais.py
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(PROJETO, "instalador"))
sys.path.insert(0, os.path.join(PROJETO, "instalador", "motor"))
import tema_yakuza as TY  # noqa: E402
import montar as MT  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def aborta(f):
    try:
        f()
    except SystemExit as ex:
        return str(ex)
    return None


def main():
    print("entradas locais")
    ok(aborta(TY.conferir_entradas_locais) is None, "tema: com todas as entradas, segue")
    dados_real, base_real = TY.PJ.BASE_DADOS, TY.TEMA.get("versao_base")
    with tempfile.TemporaryDirectory() as t:
        TY.PJ.BASE_DADOS = os.path.join(t, "dados")
        TY.TEMA.pop("versao_base", None)
        try:
            msg = aborta(TY.conferir_entradas_locais)
        finally:
            TY.PJ.BASE_DADOS = dados_real
            if base_real:
                TY.TEMA["versao_base"] = base_real
    esperado = os.path.join(t, "dados", "base.json")
    ok(msg is not None and "pacote de dados da base" in msg and esperado in msg,
       "tema: sem o pacote de dados da base, diz qual falta e o caminho")
    ok(aborta(lambda: MT.conferir_entradas_locais(com_exe=False)) is None, "instalador: com as ferramentas, segue")
    real = MT.EMBUTIDO
    MT.EMBUTIDO = os.path.join(PROJETO, "nao_existe")
    try:
        msg = aborta(lambda: MT.conferir_entradas_locais(com_exe=False))
    finally:
        MT.EMBUTIDO = real
    ok(msg is not None and "Python embutido" in msg and "nao_existe" in msg, "instalador: sem o Python embutido, diz o caminho")
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
