"""Barra de abas do Configurador: rótulos "bônus" e "extensão" dentro da aba, em qualquer escala.

    python testar_abas.py

Compila a versão de teste do Configurador e roda o modo --abas (sem janela visível): a barra de abas é medida numa raiz
própria com o arredondamento de layout de 100%, 125%, 150%, 175% e 200%, sem e com uma aba de extensão. Confere:
- o rótulo fica dentro dos limites da aba, 12 acima do título, e nada no caminho dele é recortado pelo layout;
- as abas se alinham pela base (mesma linha vermelha) e os títulos ficam na mesma base (até 1 pixel do aparelho);
- a aba com rótulo cresce só para cima;
- a barra tem a mesma altura com e sem a aba de extensão.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.dirname(INST))  # yakuza-pw (projeto.py)
import montar as MT  # noqa: E402

ESCALAS = (1.0, 1.25, 1.5, 1.75, 2.0)
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def medir(exe, pasta, com_extensao):
    saida = os.path.join(pasta, "abas_ext.json" if com_extensao else "abas.json")
    args = [exe, "--abas", saida] + (["--com-extensao"] if com_extensao else [])
    subprocess.run(args, timeout=120, env=dict(os.environ, YAKUZA_SITE_TESTE="http://127.0.0.1:9/"))
    with open(saida, encoding="utf-8") as f:
        return {e["escala"]: e for e in json.load(f)["escalas"]}


def conferir(med, rotulo_esperado):
    eps = 0.01
    for s in ESCALAS:
        e = med.get(s)
        if not e:
            ok(False, f"{s:.0%}: sem medida")
            continue
        px = 1 / s + eps  # um pixel do aparelho, em unidades de layout
        abas = e["abas"]
        com = [a for a in abas if a["rotulo"]]
        sem = [a for a in abas if not a["rotulo"]]
        nomes = sorted(a["nome"] for a in com)
        ok(nomes == sorted(rotulo_esperado) and abs(e["dpi_aplicado"] - s) < eps,
           f"{s:.0%}: escala aplicada; abas com rótulo {nomes}")
        dentro = all(a["aba"][0] - eps <= a["rotulo"][0] and a["rotulo"][2] <= a["aba"][2] + eps
                     and a["aba"][1] - eps <= a["rotulo"][1] and a["rotulo"][3] <= a["titulo"][1] + eps for a in com)
        ok(dentro, f"{s:.0%}: rótulo dentro dos limites da aba e acima do título")
        ok(all(abs((a["titulo"][1] - a["rotulo"][1]) - 12) <= px for a in com), f"{s:.0%}: rótulo 12 acima do título")
        ok(all(not a["recortes"] for a in com), f"{s:.0%}: nada no caminho do rótulo é recortado pelo layout "
           + str([(a["nome"], a["recortes"]) for a in com if a["recortes"]] or ""))
        bases = [a["aba"][3] for a in abas]
        ok(max(bases) - min(bases) <= px, f"{s:.0%}: abas alinhadas pela base")
        titulos = [a["titulo"][3] for a in abas]
        ok(max(titulos) - min(titulos) <= px, f"{s:.0%}: títulos na mesma base (diferença {max(titulos) - min(titulos):.2f})")
        if sem:
            ok(all(a["aba"][1] <= min(b["aba"][1] for b in sem) - 12 + px for a in com)
               and all(abs((a["aba"][3] - a["aba"][1]) - (sem[0]["aba"][3] - sem[0]["aba"][1]) - 12) <= px for a in com),
               f"{s:.0%}: aba com rótulo cresce só para cima (12)")


def main():
    exe = os.path.join(MT.compilar_configurador("v0.0.0-teste", teste=True), "ConfiguradorYakuza.exe")
    with tempfile.TemporaryDirectory(prefix="yakuza_abas_") as pasta:
        print("1) Sem aba de extensão")
        sem = medir(exe, pasta, False)
        conferir(sem, ["Caça ao Tesouro (bônus)"])
        print("2) Com uma aba de extensão")
        com = medir(exe, pasta, True)
        conferir(com, ["Caça ao Tesouro (bônus)", "Aba de extensão"])
        print("3) Altura da barra")
        for s in ESCALAS:
            if s in sem and s in com:
                h = lambda e: max(a["aba"][3] for a in e["abas"]) - min(a["aba"][1] for a in e["abas"])
                ok(abs(h(sem[s]) - h(com[s])) <= 0.01, f"{s:.0%}: mesma altura com e sem a aba de extensão ({h(sem[s]):.2f})")
    print()
    if falhas:
        print(f"{len(falhas)} FALHA(S)")
        return 1
    print("TUDO CERTO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
