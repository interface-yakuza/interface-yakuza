"""Testes do comando extrair-mapa do motor (Caça ao Tesouro), com um surfaces.pck pequeno feito aqui mesmo.

    python instalador/testes/testar_tesouro.py

Cobre: extração dos tiles RRC.dds (e só deles), reaproveitamento do cache, cache refeito quando o .pck muda, .pck sem
tiles, .pck ausente e a pasta do jogo intacta.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import zlib
from contextlib import redirect_stdout

AQUI = os.path.dirname(os.path.abspath(__file__))
INSTALADOR = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(INSTALADOR, "motor"))
sys.path.insert(0, os.path.join(os.path.dirname(INSTALADOR), "tema_yakuza"))
import motor as MO  # noqa: E402
import base as BS  # noqa: E402  (tema_yakuza: modelo de cabeçalho e rodapé para gravar o .pck de teste)
from pck import _gravar  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def rodape():
    import struct
    from pck import GUARD1, GUARD2, K1
    r = bytearray(280)
    struct.pack_into("<III", r, 0, GUARD1, 2, 0 ^ K1)
    struct.pack_into("<III", r, 268, GUARD2, 0, 2)
    return bytes(r)


def pck(path, itens):
    def blocos():
        for n, d in itens:
            c = zlib.compress(d, 9)
            yield n.encode("gbk"), len(d), (c if len(c) < len(d) else d), None
    _gravar(path, BS._Modelo(b"\xef\x23\xca\x4d" + bytes(8), rodape()), blocos())


def rodar(*args):
    out = io.StringIO()
    buf = io.BytesIO()

    class Saida:
        buffer = buf

        def write(self, s):
            out.write(s)

        def flush(self):
            pass

    antigo = sys.stdout
    sys.stdout = Saida()
    try:
        codigo = MO.main(list(args))
    finally:
        sys.stdout = antigo
    linhas = [json.loads(x) for x in buf.getvalue().decode("utf-8").splitlines() if x.strip()]
    return codigo, linhas[-1], linhas[:-1]


def retrato(pasta):
    r = {}
    for raiz, _d, fs in os.walk(pasta):
        for n in fs:
            p = os.path.join(raiz, n)
            st = os.stat(p)
            r[p] = (st.st_size, st.st_mtime_ns)
    return r


def main():
    print("caça ao tesouro: extrair-mapa")
    with tempfile.TemporaryDirectory() as t:
        jogo, cache = os.path.join(t, "jogo"), os.path.join(t, "cache")
        os.makedirs(jogo)
        itens = [("surfaces\\maps\\000.dds", b"DDS tile 0 0"), ("surfaces\\maps\\017.dds", b"DDS tile 1 7"),
                 ("surfaces\\maps\\107.dds", b"DDS tile 10 7"), ("surfaces\\maps\\a28.dds", b"outro mapa"),
                 ("surfaces\\maps\\118.dds", b"fora da grade"), ("surfaces\\ingame\\x.dds", b"nada a ver")]
        pck(os.path.join(jogo, "surfaces.pck"), itens)
        antes = retrato(jogo)
        cod, r, prog = rodar("extrair-mapa", "--jogo", jogo, "--destino", cache)
        ok(cod == 0 and r["ok"] and not r["reaproveitado"], "extrai os tiles")
        ok(sorted(x["arquivo"] for x in r["tiles"]) == ["000.dds", "017.dds", "107.dds"],
           "só os tiles RRC.dds da grade 8×11 (fora: a28, linha 11, outras pastas)")
        ok(open(os.path.join(cache, "017.dds"), "rb").read() == b"DDS tile 1 7", "conteúdo de cada tile como no pacote")
        t17 = next(x for x in r["tiles"] if x["arquivo"] == "017.dds")
        ok(t17["linha"] == 1 and t17["coluna"] == 7 and r["grade"] == {"colunas": 8, "linhas": 11, "lado": 1024},
           "linha, coluna e grade no resultado")
        ok(prog and prog[-1]["feito"] == prog[-1]["total"] == 3, "progresso da extração")
        ok(retrato(jogo) == antes, "a pasta do jogo não muda")
        cod, r, _ = rodar("extrair-mapa", "--jogo", jogo, "--destino", cache)
        ok(cod == 0 and r["reaproveitado"], "reaproveita o cache enquanto o .pck não muda")
        time.sleep(0.05)
        pck(os.path.join(jogo, "surfaces.pck"), [("surfaces\\maps\\000.dds", b"DDS tile novo")])
        cod, r, _ = rodar("extrair-mapa", "--jogo", jogo, "--destino", cache)
        ok(cod == 0 and not r["reaproveitado"] and open(os.path.join(cache, "000.dds"), "rb").read() == b"DDS tile novo",
           "refaz o cache quando o .pck muda")
        pck(os.path.join(jogo, "surfaces.pck"), [("surfaces\\ingame\\x.dds", b"sem mapa"), ("surfaces\\a.dds", b"y")])
        cod, r, _ = rodar("extrair-mapa", "--jogo", jogo, "--destino", os.path.join(t, "c2"))
        ok(cod == 1 and r["codigo"] == "sem_mapa" and "tiles" in r["mensagem"], ".pck sem tiles: erro claro")
        os.remove(os.path.join(jogo, "surfaces.pck"))
        cod, r, _ = rodar("extrair-mapa", "--jogo", jogo, "--destino", os.path.join(t, "c3"))
        ok(cod == 1 and r["codigo"] == "sem_mapa" and "surfaces.pck" in r["mensagem"], ".pck ausente: erro claro")
        cod, r, _ = rodar("extrair-mapa", "--jogo", jogo)
        ok(cod == 1 and r["codigo"] == "sem_mapa", "sem a pasta do cache: erro claro")
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
