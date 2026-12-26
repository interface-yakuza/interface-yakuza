"""Placa de metal desenhada por código (tema.json -> texturas_derivadas -> placa), no estilo do quadro do personagem."""
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ESCALA = 8
CONTORNO, MIOLO_BORDA = (6, 6, 7, 255), (10, 10, 11, 255)


def _degrade(largura, altura, cima, baixo):
    faixa = Image.new("RGBA", (1, altura))
    for y in range(altura):
        t = y / max(1, altura - 1)
        faixa.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(cima, baixo)) + (255,))
    return faixa.resize((largura, altura))


def _encolher(mascara, px):
    """Tira px (na escala final) de toda a volta da máscara, inclusive nas bordas da imagem."""
    k = ESCALA
    folga = Image.new("L", (mascara.width + 2 * k, mascara.height + 2 * k), 0)
    folga.paste(mascara, (k, k))
    resta = int(px * k)
    while resta > 0:
        passo = min(resta, 4)
        folga = folga.filter(ImageFilter.MinFilter(2 * passo + 1))
        resta -= passo
    return folga.crop((k, k, k + mascara.width, k + mascara.height))


def desenhar(cfg):
    """cfg: tamanho [l, a], pontos do contorno, aro e miolo (cores de cima e de baixo), borda (px) e, opcional,
    vazado [x, y, raio]: círculo transparente onde a placa passa por trás de outra peça."""
    (largura, altura), k = cfg["tamanho"], ESCALA
    tam = (largura * k, altura * k)
    forma = Image.new("L", tam, 0)
    ImageDraw.Draw(forma).polygon([(x * k, y * k) for x, y in cfg["pontos"]], fill=255)
    borda = cfg.get("borda", 1.5)
    im = Image.new("RGBA", tam, (0, 0, 0, 0))
    im.paste(CONTORNO, (0, 0), forma)
    im.paste(_degrade(*tam, *cfg["aro"]), (0, 0), _encolher(forma, .8))
    im.paste(MIOLO_BORDA, (0, 0), _encolher(forma, .8 + borda))
    im.paste(_degrade(*tam, *cfg["miolo"]), (0, 0), _encolher(forma, 1.6 + borda))
    if cfg.get("vazado"):
        x, y, r = (v * k for v in cfg["vazado"])
        furo = Image.new("L", tam, 255)
        ImageDraw.Draw(furo).ellipse((x - r, y - r, x + r, y + r), fill=0)
        im.putalpha(ImageChops.multiply(im.getchannel("A"), furo))
    return im.convert("RGBa").resize((largura, altura), Image.LANCZOS).convert("RGBA")
