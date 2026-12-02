"""Prancha dos estilos dos painéis e da imagem do grupo (tarefas 1.1 e 1.2).

    python prancha_visual.py fundos     ->  prancha_visual_fundos.jpg
    python prancha_visual.py grupo      ->  prancha_visual_grupo.jpg

Cada linha mostra a textura no tamanho real em que vai para o jogo: Original (o .png que ficou na base),
Yakuza (a de hoje, distribuicao\\v1.2.0) e cada versão gerada do slot clean (ou da imagem nova do grupo), recortada pelo
mesmo ajuste do empacotamento. Só lê; não muda pacotes nem artes aprovadas.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import tema_yakuza as T  # noqa: E402
from pck import Pck  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
DIST = PJ.DIST_PUBLICA
DESCARTADAS = {"canto", "lanterna"}  # recusadas pelo usuário em 26/11/2026
PAINEIS = (("equipe_fundo", "Equipe (T)"), ("inventario", "Inventário (B)"), ("personagem", "Personagem (C)"),
           ("habilidades", "Habilidades (E)"))


def fonte(t):
    for nome in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(nome, t)
        except OSError:
            pass
    return ImageFont.load_default()


def textura(pacote, caminho):
    with Pck(pacote) as p:
        return T.abrir_imagem(p.read_name(caminho)).convert("RGBA")


def original(caminho):
    """Arte da base: o tema trocou o .tga, mas o .png de mesmo nome ficou na base (base recriada)."""
    return textura(T.caminho("base_pck"), caminho[:-4] + ".png")


def gerada(slot_id, v, alvo_slot):
    """Versão gerada recortada para o alvo, como o empacotamento faria (sobre a base do tema)."""
    arte = Image.open(os.path.join(T.GERADA, f"{slot_id}_v{v}.png"))
    arte.load()
    with Pck(T.caminho("base_pck")) as base:
        _dados, imagens = T.montar_alvos(alvo_slot, arte, base)
    return next(iter(imagens.values())).convert("RGBA")


def variante(slot_id, v):
    p = os.path.join(T.GERADA, f"{slot_id}_v{v}.json")
    return json.load(open(p, encoding="utf-8")).get("variante") if os.path.isfile(p) else None


def sobre_fundo(im, cor=(40, 40, 40)):
    """Imagem com alfa sobre um xadrez (para ver o que é transparente)."""
    xa = Image.new("RGBA", im.size, cor + (255,))
    d = ImageDraw.Draw(xa)
    for i in range(0, im.width, 12):
        for j in range(0, im.height, 12):
            if (i // 12 + j // 12) % 2:
                d.rectangle((i, j, i + 11, j + 11), fill=(70, 70, 70, 255))
    xa.alpha_composite(im)
    return xa


def montar(linhas, destino, titulo, escala=1.0, xadrez=False):
    """linhas: [(rótulo da linha, [(rótulo da célula, imagem)])]."""
    pad, cab, rot = 16, 54, 26
    f_t, f_r, f_c = fonte(26), fonte(20), fonte(16)
    cels = [[(r, im.resize((int(im.width * escala), int(im.height * escala)), Image.LANCZOS)) for r, im in cs]
            for _, cs in linhas]
    larg = max(sum(im.width for _, im in cs) + pad * (len(cs) + 1) for cs in cels) + 190
    alt = cab + sum(max(im.height for _, im in cs) + rot + pad for cs in cels) + pad
    folha = Image.new("RGB", (larg, alt), (18, 14, 14))
    d = ImageDraw.Draw(folha)
    d.text((pad, 12), titulo, font=f_t, fill=(245, 232, 200))
    y = cab
    for (rotulo_linha, _), cs in zip(linhas, cels):
        h = max(im.height for _, im in cs)
        d.text((pad, y + rot + h // 2 - 12), rotulo_linha, font=f_r, fill=(255, 255, 255))
        x = 190
        for r, im in cs:
            d.text((x, y), r, font=f_c, fill=(230, 60, 60) if r.startswith("Yakuza") else (220, 210, 190))
            folha.paste((sobre_fundo(im) if xadrez else im).convert("RGB"), (x, y + rot))
            x += im.width + pad
        y += h + rot + pad
    folha.save(destino, quality=90)
    print("Prancha:", destino)


def fundos():
    linhas = []
    for sid, nome in PAINEIS:
        caminho = T.SLOT[sid]["alvos"][0]["caminho"]
        cs = [("Yakuza: Original (hoje)", textura(os.path.join(DIST, "v1.2.0", "surfaces.pck"), caminho))]
        clean = sid + "_clean"
        for v in T.versoes(clean):
            var = variante(clean, v) or ""
            if var in DESCARTADAS:
                continue
            cs.append((f"{var.capitalize()} (v{v})", gerada(clean, v, T.SLOT[clean])))
        linhas.append((nome, cs))
    montar(linhas, os.path.join(T.PRANCHAS, "prancha_visual_fundos.jpg"),
           "Fundos dos painéis: Original (Yakuza de hoje), Tinta e Marca (tamanho real da textura)", escala=0.8)


def grupo():
    caminho = T.SLOT["grupo_mascote"]["alvos"][0]["caminho"]
    cs = [("Torii (hoje)", textura(os.path.join(DIST, "v1.2.0", "surfaces.pck"), caminho))]
    for v in T.versoes("grupo_nova"):
        var = variante("grupo_nova", v) or ""
        if var not in DESCARTADAS:
            cs.append((f"{var.capitalize()} (v{v})", gerada("grupo_nova", v, T.SLOT["grupo_nova"])))
    montar([("Imagem do grupo", cs)],
           os.path.join(T.PRANCHAS, "prancha_visual_grupo.jpg"),
           "Imagem do grupo (tamanho real 2x; o \"Nenhuma\" vem depois, gerado da Torii com máscara)", escala=2.0, xadrez=True)


if __name__ == "__main__":
    {"fundos": fundos, "grupo": grupo}[sys.argv[1] if len(sys.argv) > 1 else "fundos"]()
