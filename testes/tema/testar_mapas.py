"""Teste dos mapas da v1.0.0: base do servidor, coberturas por IA, tiers e legenda.

    python testar_mapas.py [--origem "C:\\The Classic Games - Default\\The Classic PW 1.2.6"]

Só lê: o surfaces.pck da origem do servidor e o saida\\tema\\surfaces.pck (montado pelo empacotar). Confere:
- world.dds, journeymap.dds e journeymap_new.dds de saida\\ têm o tamanho do servidor e, fora das áreas
  configuradas (coberturas, selo, legenda e bosses), são iguais pixel a pixel aos do servidor;
- uma cobertura por IA com recorte de outro hash não é colada (aviso, logo descoberto);
- um boss sem tier aborta, e cada boss é desenhado com o marcador do seu tier;
- a legenda não cobre nomes de bosses.
"""
import argparse
import contextlib
import copy
import io
import json
import os
import re
import sys

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import tema_yakuza as TY  # noqa: E402
import mapas as MP  # noqa: E402
from pck import Pck  # noqa: E402
import projeto as PJ  # noqa: E402

B = chr(92)
falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def areas_do_alvo(alvo, im_srv):
    """Retângulos que a montagem pode mudar num mapa: coberturas (com a transição) e o selo."""
    areas = []
    for c in alvo.get("cobrir", []):
        x0, y0, x1, y1 = c["ret"]
        t = c.get("transicao", TY.TEMA["selo"]["transicao_px"])
        areas.append((x0 - t, y0 - t, x1 + t, y1 + t))
    if alvo.get("selo"):
        emblema = Image.open(TY.arte_do_slot(TY.SLOT["selo"]))
        camada = TY.desenhar_selo(emblema, alvo["selo"].get("escala", 1.0))
        cx, cy = alvo["selo"]["centro"]
        px, py = round(cx - camada.width / 2), round(cy - camada.height / 2)
        areas.append((px, py, px + camada.width, py + camada.height))
    return areas


def mascara_fora(tam, areas):
    W, H = tam
    fora = np.ones((H, W), bool)
    for a0, b0, a1, b1 in areas:
        fora[max(0, b0):max(0, b1), max(0, a0):max(0, a1)] = False
    return fora


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origem", default=r"C:\The Classic Games - Default\The Classic PW 1.2.6")
    a = ap.parse_args()
    selo = TY.SLOT["selo"]
    cfg = TY.TEMA["mapas"]
    cb = cfg["bosses"]
    bosses = json.load(open(os.path.join(PJ.RECEITAS, cb["arquivo"]), encoding="utf-8"))

    with Pck(os.path.join(a.origem, "surfaces.pck")) as srv, Pck(os.path.join(PJ.SAIDA_TEMA, "surfaces.pck")) as sai:
        def detalhado(pacote):
            return {n for n in pacote.names() if re.fullmatch(r"surfaces\\maps\\[0-9]{3}\.dds", n)}

        tiles = detalhado(srv)
        conferir(bool(tiles) and tiles == detalhado(sai) and
                 all(srv.read_name(n) == sai.read_name(n) for n in tiles),
                 f"mapa detalhado: {len(tiles)} partes originais sem materiais gravados pelo tema")
        print("1) Mapas a partir do servidor, intactos fora das áreas configuradas")
        for alvo in selo["alvos"]:
            nome = alvo["caminho"]
            if "guildmap" in nome:
                continue
            im_srv = MP.abrir(srv.read_name(nome)).convert("RGBA")
            im_sai = MP.abrir(sai.read_name(nome)).convert("RGBA")
            conferir(im_srv.size == im_sai.size, f"{nome}: tamanho {im_sai.size} igual ao do servidor")
            areas = areas_do_alvo(alvo, im_srv)
            if nome.lower() == cb["alvo"].lower():
                # mapa M: legenda e bosses também mudam
                mk = {t: Image.new("RGBA", (cb["marcador_px"],) * 2) for t in MP.TIERS}
                tmp = im_srv.copy()
                areas.append(MP.desenhar_legenda(tmp, cfg["legenda"], mk, cb))
                _im, regs, _av, _e = MP.desenhar_bosses(tmp, bosses, cb, mk)
                areas += [tuple(r) for r in regs]
            fora = mascara_fora(im_srv.size, areas)
            iguais = np.array_equal(np.asarray(im_srv)[fora], np.asarray(im_sai)[fora])
            conferir(iguais, f"{nome}: fora das áreas, pixels iguais aos do servidor")

        print("2) Cobertura por IA com recorte de outro hash não é colada")
        alvo_w = next(x for x in selo["alvos"] if x["caminho"].lower() == cb["alvo"].lower())
        c_ia = next(c for c in alvo_w["cobrir"] if "ia" in c)
        im_srv = MP.abrir(srv.read_name(alvo_w["caminho"])).convert("RGBA")
        alterado = im_srv.copy()
        x0, y0 = c_ia["ia"]["recorte"][:2]
        alterado.putpixel((x0 + 5, y0 + 5), (1, 2, 3, 255))
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            r = TY.fonte_cobertura_ia(alterado, c_ia["ia"], alvo_w["caminho"])
        conferir(r is None and "mudou" in saida.getvalue(), "recorte diferente → aviso e nada colado")

    print("3) Tiers")
    ruim = copy.deepcopy(bosses)
    del ruim["bosses"][0]["tier"]
    mk = {t: Image.new("RGBA", (18, 18), (i * 40, 0, 0, 255)) for i, t in enumerate(MP.TIERS)}
    try:
        MP.desenhar_bosses(Image.new("RGBA", (1024, 1024)), ruim, cb, mk)
        conferir(False, "boss sem tier aborta")
    except ValueError as ex:
        conferir(ruim["bosses"][0]["nome"] in str(ex), "boss sem tier aborta e diz qual é")
    # cada boss com a cor do seu tier: marcadores de cor sólida diferente por tier
    cores = {1: (255, 0, 0, 255), 2: (0, 255, 0, 255), 3: (0, 0, 255, 255), "rainha": (255, 200, 0, 255)}
    mk = {t: Image.new("RGBA", (18, 18), c) for t, c in cores.items()}
    so_marcas = {**bosses, "bosses": [{**b, "nome": " "} for b in bosses["bosses"]]}
    im, _r, _a, _e = MP.desenhar_bosses(Image.new("RGBA", (1024, 1024)), so_marcas, cb, mk)
    M, _ = MP.ajuste_afim([p["v4"] for p in bosses["pontos_ref"]], [p["nos"] for p in bosses["pontos_ref"]])
    certos = 0
    for b in bosses["bosses"]:
        x, y = M @ np.array([b["x_v4"], b["y_v4"], 1.0])
        certos += im.getpixel((int(round(x)), int(round(y)))) == cores[b["tier"]]
    conferir(certos == len(bosses["bosses"]), f"marcador do tier certo em {certos}/{len(bosses['bosses'])} bosses")
    from collections import Counter
    cont = Counter(str(b["tier"]) for b in bosses["bosses"])
    conferir(cont == Counter({"1": 7, "2": 6, "3": 3, "rainha": 1}), f"7 T1, 6 T2, 3 T3 e a Rainha ({dict(cont)})")

    print("4) Legenda não cobre nomes")
    tmp = Image.new("RGBA", (1024, 1024))
    leg = MP.desenhar_legenda(tmp, cfg["legenda"], mk, cb)
    saida = io.StringIO()
    _im, _r, avisos, _e = MP.desenhar_bosses(tmp, bosses, cb, mk, [leg])
    conferir(not [x for x in avisos if "sobrepõe" in x], "nenhum nome sobre a legenda")

    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
