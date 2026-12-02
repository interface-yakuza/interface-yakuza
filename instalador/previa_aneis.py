"""Ilustrações dos anéis das torres para a tela de opções: nenhum, só o de 30 m, só o de 35 m e os dois, na torre de nível 1.

Usa as texturas e as cores reais dos anéis (receita do tema) em um chão e uma torre desenhados aqui, sem arte do jogo.
"""
import math
import os
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(AQUI)
TEMA = os.path.join(PROJETO, "tema_yakuza")

TAMANHO = (1288, 430)      # o dobro do que aparece na tela
ESCALA = 2                 # desenha maior e reduz, para as bordas ficarem lisas
COR = (0xFF, 0x3A, 0x2A)   # torre vermelha
ALFA = 0.85
# anéis de cada escolha (valor da opção "aneis"): com um anel só, ele é linha contínua; com os dois, o de 35 m é tracejado
ESCOLHAS = {0: (), 30: ((30.0, "anel_fino.tga"),), 35: ((35.0, "anel_fino.tga"),),
            2: ((30.0, "anel_fino.tga"), (35.0, "anel_tracejado.tga"))}
CAMERA = (0.0, 36.0, -67.0)   # direita, altura, para trás (metros); a torre fica na origem
INCLINACAO = math.radians(29.0)
FOCO = 1.34                # distância focal, em alturas da imagem
CREME, BRANCO, PRETO = (0xF3, 0xE3, 0xB8), (255, 255, 255), (5, 4, 4)


class Cena:
    def __init__(self, largura, altura):
        self.l, self.a = largura, altura
        self.f = FOCO * altura
        self.cx, self.cy = largura / 2, altura * 0.5
        self.cos, self.sen = math.cos(INCLINACAO), math.sin(INCLINACAO)

    def projetar(self, x, y, z):
        """Ponto do mundo (direita, altura, frente) -> pixel."""
        dx, dy, dz = x - CAMERA[0], y - CAMERA[1], z - CAMERA[2]
        frente = dz * self.cos - dy * self.sen
        cima = dz * self.sen + dy * self.cos
        return self.cx + self.f * dx / frente, self.cy - self.f * cima / frente

    def chao(self):
        """(x, z, máscara) do chão em cada pixel."""
        import numpy as np
        u, v = np.meshgrid((np.arange(self.l) + 0.5 - self.cx) / self.f, (self.cy - np.arange(self.a) - 0.5) / self.f)
        dy, dz = v * self.cos - self.sen, v * self.sen + self.cos
        visivel = dy < -1e-3
        t = np.where(visivel, -CAMERA[1] / np.where(visivel, dy, -1), 0)
        return CAMERA[0] + u * t, CAMERA[2] + dz * t, visivel


def _ruido(x, z, semente):
    """Manchas suaves de grama, sempre iguais."""
    import numpy as np
    r = np.zeros_like(x)
    for i in range(1, 7):
        k = 0.06 * 1.7 ** i
        a = semente * 1.3 + i * 2.1
        r += np.sin(x * k * math.cos(a) + z * k * math.sin(a) + a * 3) * np.sin(z * k * math.cos(a) - x * k * math.sin(a) + a) / i
    return r


def _amostrar(tex, x, z, raio, raio_linha):
    """Alfa da textura do anel em cada ponto do chão. A linha fica em 'raio_linha' da meia largura da textura."""
    import numpy as np
    n = tex.shape[0]
    esc = raio / raio_linha
    px, pz = (x / esc + 1) / 2 * (n - 1), (z / esc + 1) / 2 * (n - 1)
    dentro = (px >= 0) & (px < n - 1) & (pz >= 0) & (pz < n - 1)
    i, j = np.clip(px.astype(int), 0, n - 2), np.clip(pz.astype(int), 0, n - 2)
    fx, fz = px - i, pz - j
    v = (tex[j, i] * (1 - fx) + tex[j, i + 1] * fx) * (1 - fz) + (tex[j + 1, i] * (1 - fx) + tex[j + 1, i + 1] * fx) * fz
    return np.where(dentro, v, 0)


def _torre(d, c, s):
    """Torre de madeira de nível 1, simples: pernas, plataforma, guarita e telhado."""
    def pol(pontos, cor, contorno=(24, 15, 10)):
        p = [c.projetar(*(v * 1.25 for v in q)) for q in pontos]
        d.polygon(p, fill=cor)
        d.line(p + [p[0]], fill=contorno, width=max(1, s), joint="curve")

    def face(x, z, y0, y1, cor):
        pol([(-x, y0, -z), (x, y0, -z), (x, y1, -z), (-x, y1, -z)], cor)

    for px in (-2.4, 2.4):
        for pz in (2.4, -2.4):
            pol([(px - 0.35, 0, pz), (px + 0.35, 0, pz), (px * 0.85 + 0.3, 9, pz * 0.85), (px * 0.85 - 0.3, 9, pz * 0.85)], (74, 48, 32))
    for y in (2.2, 5.6):
        pol([(-2.5, y, -2.4), (2.5, y, -2.4), (2.5, y + 0.6, -2.4), (-2.5, y + 0.6, -2.4)], (88, 58, 38))
    pol([(-1.5, 3.0, -2.6), (1.5, 3.0, -2.6), (1.6, 8.4, -2.6), (-1.6, 8.4, -2.6)], (168, 30, 26))
    face(3.1, 3.1, 8.6, 9.4, (96, 64, 42))
    face(2.4, 2.4, 9.4, 14.0, (112, 76, 50))
    pol([(-0.8, 10.8, -2.45), (0.8, 10.8, -2.45), (0.8, 12.6, -2.45), (-0.8, 12.6, -2.45)], (30, 20, 14))
    pol([(-3.3, 13.8, -3.3), (3.3, 13.8, -3.3), (0, 17.6, 0)], (96, 64, 46))


def _rotulo(d, fonte, fonte2, ponto, caixa, titulo, texto, s):
    """Etiqueta com um fio até o anel. caixa: canto superior esquerdo."""
    m = 12 * s
    lt, lx = d.textlength(titulo, font=fonte), d.textlength(texto, font=fonte2)
    x0, y0 = caixa
    x1, y1 = x0 + max(lt, lx) + 2 * m, y0 + 86 * s
    meio = (y0 + y1) / 2
    fio = (x1, meio) if ponto[0] > x1 else (x0, meio) if ponto[0] < x0 else (max(ponto[0], x0 + 40 * s), y1)
    d.line([fio, ponto], fill=CREME, width=2 * s)
    d.ellipse([ponto[0] - 5 * s, ponto[1] - 5 * s, ponto[0] + 5 * s, ponto[1] + 5 * s], fill=CREME, outline=PRETO, width=s)
    d.rectangle([x0, y0, x1, y1], fill=(16, 10, 10), outline=(0x7A, 0x1C, 0x1C), width=s)
    d.text((x0 + m, y0 + 6 * s), titulo, font=fonte, fill=BRANCO)
    d.text((x0 + m, y0 + 44 * s), texto, font=fonte2, fill=CREME)


def gerar(destino):
    """aneis_0.jpg, aneis_30.jpg, aneis_35.jpg e aneis_2.jpg na pasta destino."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, TEMA)
    import torres as TR
    r = TR.ler_receita()
    raio_linha = r["efeito"]["raio_linha"] / 4.875
    os.makedirs(destino, exist_ok=True)
    s = ESCALA
    c = Cena(TAMANHO[0] * s, TAMANHO[1] * s)
    x, z, chao = c.chao()
    man = _ruido(x, z, 1.0)
    base = np.stack([62 + 9 * man, 78 + 10 * man, 42 + 6 * man], -1)
    dist = np.hypot(x, z - CAMERA[2])
    nevoa = np.clip((dist - 70) / 160, 0, 1)[..., None]
    base = base * (1 - nevoa) + np.array([96, 108, 100]) * nevoa
    base = np.where(chao[..., None], base, np.array([104, 122, 130]))
    sombra = np.exp(-((x - 1.5) ** 2 + (z + 0.5) ** 2) / 14.0)[..., None] * 0.55
    base = base * (1 - np.where(chao[..., None], sombra, 0))
    fontes = [ImageFont.truetype(os.path.join(os.environ["SystemRoot"], "Fonts", n), t * s) for n, t in (("segoeuib.ttf", 29), ("segoeui.ttf", 26))]
    for n, aneis in ESCOLHAS.items():
        im = base.copy()
        for raio, nome in aneis:
            tex = np.asarray(Image.open(os.path.join(TEMA, "torres", nome)).convert("RGBA"))[..., 3] / 255.0
            a = (_amostrar(tex, x, z, raio, raio_linha) * chao * ALFA)[..., None]
            im = im * (1 - a) + np.array(COR) * a
        img = Image.fromarray(np.clip(im, 0, 255).astype("uint8"))
        d = ImageDraw.Draw(img)
        _torre(d, c, s)

        def no_anel(raio, graus):
            g = math.radians(graus)
            return c.projetar(raio * math.cos(g), 0, raio * math.sin(g))
        if n in (30, 2):
            _rotulo(d, *fontes, no_anel(30, 188 if n == 2 else 200), (28 * s, 40 * s), "30 m", "a torre começa a atirar", s)
        if n in (35, 2):
            larg = d.textlength("até aqui ela continua atirando", font=fontes[1]) + 24 * s
            _rotulo(d, *fontes, no_anel(35, -8), (TAMANHO[0] * s - 28 * s - larg, 40 * s), "35 m", "até aqui ela continua atirando", s)
        img.resize(TAMANHO, Image.LANCZOS).save(os.path.join(destino, f"aneis_{n}.jpg"), quality=90)


if __name__ == "__main__":
    gerar(sys.argv[1])
