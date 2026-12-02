"""Gerador de prints sintéticos da Caça ao Tesouro, feitos na hora a partir dos tiles do mapa da máquina.

Imita o mapa da quest: recorte do mapa detalhado tingido de sépia (cor calibrada com os quatro prints reais, ver
DOCUMENTACAO.md 14.9), reduzido pela escala da interface, com um X vermelho, a moldura da janela, ruído e uma faixa da
tela em volta. Nenhuma imagem do jogo fica no repositório: as imagens são gravadas numa pasta temporária.
"""
import json
import os
import random

from PIL import Image, ImageDraw, ImageFilter

LADO = 1024
MARGEM = 22               # moldura da janela da quest, em px do print (a mesma do Configurador)
SEPIA = ((0.556, 95.1), (0.554, 65.7), (0.551, 25.8))  # canal = a * cinza + b (ajuste com os prints reais)
COR_X = (222, 48, 28)


def pixel(x, y):
    """Coordenada do jogo -> pixel do mapa detalhado."""
    return x * 10 + 96, 11132 - y * 10


class Tiles:
    def __init__(self, pasta):
        self.pasta = pasta
        idx = json.load(open(os.path.join(pasta, "tiles.json"), encoding="utf-8"))
        self.tiles = {(t["linha"], t["coluna"]): t["arquivo"] for t in idx["tiles"]}
        self._cache = {}

    def tile(self, linha, coluna):
        k = (linha, coluna)
        if k not in self.tiles:
            return None
        if k not in self._cache:
            self._cache[k] = Image.open(os.path.join(self.pasta, self.tiles[k])).convert("RGB")
        return self._cache[k]

    def regiao(self, x0, y0, x1, y1):
        out = Image.new("RGB", (x1 - x0, y1 - y0), (0, 0, 0))
        for linha in range(max(0, y0 // LADO), (y1 - 1) // LADO + 1):
            for coluna in range(max(0, x0 // LADO), (x1 - 1) // LADO + 1):
                t = self.tile(linha, coluna)
                if t is not None:
                    out.paste(t, (coluna * LADO - x0, linha * LADO - y0))
        return out


def sepia(im):
    g = im.convert("L")
    canais = [g.point(lambda v, a=a, b=b: max(0, min(255, int(a * v + b)))) for a, b in SEPIA]
    return Image.merge("RGB", canais)


def desenhar_x(d, cx, cy, tam=11, larg=4):
    d.line([(cx - tam, cy - tam), (cx + tam, cy + tam)], fill=COR_X, width=larg)
    d.line([(cx - tam, cy + tam), (cx + tam, cy - tam)], fill=COR_X, width=larg)


def ruido(im, rnd, amp=6):
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b = px[x, y]
            n = rnd.randint(-amp, amp)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    return im


def gerar(tiles, ponto, escala, lado=380, semente=0, tela=None):
    """Print sintético: (imagem, (px, py) do X no print). ponto = coordenada do jogo onde o X fica.
    tela: px de tela do jogo em volta da moldura (padrão: 2 a 16, como nos prints reais; maior = recorte folgado)."""
    rnd = random.Random(semente)
    X, Y = pixel(*ponto)
    fx, fy = rnd.uniform(0.3, 0.7), rnd.uniform(0.3, 0.7)    # onde o X cai dentro do recorte
    lado_mapa = round(lado * escala)
    x0, y0 = round(X - fx * lado_mapa), round(Y - fy * lado_mapa)
    reg = tiles.regiao(x0, y0, x0 + lado_mapa, y0 + lado_mapa)
    mapa = sepia(reg).resize((lado, lado), Image.BOX).filter(ImageFilter.GaussianBlur(0.5))
    mapa = ruido(mapa, rnd)
    px_x, px_y = (X - x0) / escala, (Y - y0) / escala
    d = ImageDraw.Draw(mapa)
    desenhar_x(d, px_x, px_y)
    # moldura fina (3 px, como a da janela da quest) e um pedaço da tela do jogo em volta
    faixa = [rnd.randint(2, 16) for _ in range(4)] if tela is None else [tela] * 4   # esquerda, cima, direita, baixo
    mold = 3
    W = lado + faixa[0] + faixa[2] + 2 * mold
    H = lado + faixa[1] + faixa[3] + 2 * mold
    im = Image.new("RGB", (W, H), (34, 38, 30))
    dt = ImageDraw.Draw(im)
    for _ in range(40):                                      # "tela do jogo"
        c = tuple(rnd.randint(20, 120) for _ in range(3))
        x, y = rnd.randint(0, W), rnd.randint(0, H)
        dt.rectangle([x, y, x + rnd.randint(5, 40), y + rnd.randint(3, 12)], fill=c)
    dt.text((4, H - 12), "[Geral] Fulano: alguém viu o baú?", fill=(235, 235, 200))
    dt.rectangle((faixa[0], faixa[1], W - faixa[2] - 1, H - faixa[3] - 1), fill=(100, 66, 34))
    x0p, y0p = faixa[0] + mold, faixa[1] + mold
    im.paste(mapa, (x0p, y0p))
    return im, (px_x + x0p, px_y + y0p)


def nao_mapa(semente=0, lado=420):
    """Imagem que não é o mapa (tela de inventário imitada)."""
    rnd = random.Random(semente)
    im = Image.new("RGB", (lado, lado), (30, 22, 18))
    d = ImageDraw.Draw(im)
    for yy in range(40, lado - 20, 46):
        for xx in range(20, lado - 20, 46):
            d.rectangle([xx, yy, xx + 40, yy + 40], fill=tuple(rnd.randint(40, 200) for _ in range(3)),
                        outline=(120, 100, 60))
    d.text((20, 10), "Inventário", fill=(230, 210, 160))
    return im
