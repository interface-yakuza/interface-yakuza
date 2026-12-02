"""Testes do backup frio das entradas, com pastas pequenas feitas aqui mesmo.

    python ferramentas_repo/testar_backup.py
"""
import os
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import backup_entradas as BK  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def escrever(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(d)


def main():
    print("backup das entradas")
    reais = (BK.PJ.ENTRADAS, BK.PJ.DIST_PUBLICA)
    with tempfile.TemporaryDirectory() as t:
        ent, dist = os.path.join(t, "entradas"), os.path.join(t, "dist")
        escrever(os.path.join(ent, "base", "dados", "base.json"), b"{}")
        escrever(os.path.join(ent, "servidor", "elementos", "elements.data"), b"x" * 100)
        escrever(os.path.join(ent, "ferramentas", "python_embutido", "python.zip"), b"zip")
        escrever(os.path.join(ent, "ferramentas", "python_embutido", "conteudo", "python.exe"), b"exe")
        partida = os.path.join(dist, "v0.1.0")
        escrever(os.path.join(partida, "surfaces.pck"), b"pck")
        BK.PJ.ENTRADAS, BK.PJ.DIST_PUBLICA = ent, dist
        try:
            z = BK.criar(os.path.join(t, "bk"))
            nomes = set(zipfile.ZipFile(z).namelist())
            ok("entradas/base/dados/base.json" in nomes and "entradas/ferramentas/python_embutido/python.zip" in nomes,
               "entradas inteira, com o pacote de dados e o zip do Python embutido")
            ok(not any("conteudo/" in n for n in nomes), "sem a cópia extraída do Python embutido")
            ok(not any(n.startswith("distribuicao/") for n in nomes), "sem a versão de partida por padrão")
            z2 = BK.criar(os.path.join(t, "bk"), partida)
            ok("distribuicao/publica/v0.1.0/surfaces.pck" in zipfile.ZipFile(z2).namelist() and z2 != z,
               "--com-partida inclui a versão de partida, em outro arquivo")
            ok(BK.conferir(z2)["partida"] == "v0.1.0", "manifesto diz que tem a versão de partida")
            BK.PJ.ENTRADAS, BK.PJ.DIST_PUBLICA = os.path.join(t, "novo_ent"), os.path.join(t, "novo_dist")
            BK.restaurar(z2)
            ok(open(os.path.join(t, "novo_ent", "servidor", "elementos", "elements.data"), "rb").read() == b"x" * 100
               and os.path.isfile(os.path.join(t, "novo_dist", "v0.1.0", "surfaces.pck")),
               "restaurar devolve as entradas e a versão de partida")
            try:
                BK.restaurar(z2)
                ok(False, "restaurar não sobrescreve sem pedido")
            except SystemExit as ex:
                ok("sobrescrever" in str(ex), "restaurar não sobrescreve sem pedido")
        finally:
            BK.PJ.ENTRADAS, BK.PJ.DIST_PUBLICA = reais
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
