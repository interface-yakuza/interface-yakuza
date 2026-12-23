"""O desenho do tema vem de entradas\\desenho\\, sem nenhuma versão anterior em distribuicao\\.

Uso: python testar_desenho.py
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
import tema_yakuza as T  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def erro(f):
    try:
        f()
    except SystemExit as ex:
        return str(ex)
    return ""


def main():
    cfg = T.TEMA["personalizacoes"]
    ok("desenho" not in cfg, "o tema.json não aponta para nenhuma versão anterior")
    desenho = T.Desenho(T.PJ.DESENHO)
    nomes = [f"interfaces\\{j['janela']}.xml".lower() for j in cfg["janelas"]]
    faltam = [n for n in nomes if not desenho.find(n)]
    ok(not faltam, f"as {len(nomes)} janelas do tema.json têm desenho no repositório {faltam[:3]}")
    ok(desenho.find("interfaces\\nao_existe.xml") is None, "janela ausente: find devolve None")
    ok("nao_existe.xml" in erro(lambda: desenho.read_name("interfaces\\nao_existe.xml")), "ler janela ausente diz qual falta")
    with tempfile.TemporaryDirectory() as vazio:
        msg = erro(lambda: T.Desenho(vazio))
        ok(vazio in msg and "entradas\\desenho" in msg, "sem a entrada: a montagem para e diz onde ela deve estar")


if __name__ == "__main__":
    main()
    print("TUDO CERTO" if not falhas else f"{len(falhas)} FALHAS")
    sys.exit(1 if falhas else 0)
