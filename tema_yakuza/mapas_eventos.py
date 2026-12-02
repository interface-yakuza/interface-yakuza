"""Desenha as marcações próprias dos mapas de eventos sobre os mapas originais do servidor.

    python mapas_eventos.py [--origem PASTA] [--aplicar]

Grava em mapas\\comparacao\\ um PNG por mapa (*_3_novo.png), para comparar antes de aplicar.
Com --aplicar, grava também os DDS em mapas\\instancias\\, no formato do original do servidor.
Não altera nenhum pacote.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

import mapas as MP
import tema_yakuza as T
from pck import Pck
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(T.MATERIAL, "mapas", "comparacao")
FONTES = r"C:\Windows\Fonts"
CREME = (245, 232, 200)
FUNDO = (14, 10, 10)
VERMELHO = (225, 20, 30)
OURO = (232, 178, 60)
AZUL = (120, 190, 235)
VERDE = (120, 215, 120)
ESCALA = 3  # desenha ampliado e reduz, para os traços ficarem suaves


def fonte(tamanho, negrito=True):
    nome = "segoeuib.ttf" if negrito else "segoeui.ttf"
    return ImageFont.truetype(os.path.join(FONTES, nome), tamanho * ESCALA)


class Tela:
    def __init__(self, im):
        self.im = im.convert("RGBA").resize((im.width * ESCALA, im.height * ESCALA), Image.LANCZOS)
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def medir(self, texto, f):
        c = self.d.multiline_textbbox((0, 0), texto, font=f, spacing=2 * ESCALA, align="center")
        return c[2] - c[0], c[3] - c[1], c[0], c[1]

    def etiqueta(self, x, y, texto, cor=VERMELHO, tamanho=15, negrito=True, alinhar="center"):
        """Etiqueta escura e arredondada, centrada em (x, y)."""
        f = fonte(tamanho, negrito)
        w, h, ox, oy = self.medir(texto, f)
        mx, my = 6 * ESCALA, 3 * ESCALA
        cx, cy = x * ESCALA, y * ESCALA
        caixa = (cx - w / 2 - mx, cy - h / 2 - my, cx + w / 2 + mx, cy + h / 2 + my)
        self.d.rounded_rectangle(caixa, radius=5 * ESCALA, fill=FUNDO + (235,), outline=cor, width=2 * ESCALA)
        self.d.multiline_text((cx - w / 2 - ox, cy - h / 2 - oy), texto, font=f, fill=CREME,
                              spacing=2 * ESCALA, align=alinhar)

    def numero(self, x, y, texto):
        r = 10 * ESCALA
        cx, cy = x * ESCALA, y * ESCALA
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=FUNDO + (240,), outline=AZUL, width=2 * ESCALA)
        f = fonte(12)
        w, h, ox, oy = self.medir(texto, f)
        self.d.text((cx - w / 2 - ox, cy - h / 2 - oy), texto, font=f, fill=CREME)

    def losango(self, x, y, cor=OURO, r=8):
        cx, cy, r = x * ESCALA, y * ESCALA, r * ESCALA
        self.d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=cor,
                       outline=FUNDO, width=2 * ESCALA)

    def ponto(self, x, y, cor=AZUL, r=4):
        cx, cy, r = x * ESCALA, y * ESCALA, r * ESCALA
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=cor, outline=FUNDO, width=ESCALA)

    def anel(self, x, y, r, cor=VERMELHO):
        cx, cy, r = x * ESCALA, y * ESCALA, r * ESCALA
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=cor, width=3 * ESCALA)

    def linha(self, pontos, cor=CREME, largura=2, tracejada=False):
        pts = [(x * ESCALA, y * ESCALA) for x, y in pontos]
        if not tracejada:
            self.d.line(pts, fill=cor, width=largura * ESCALA, joint="curve")
            return
        tam, vao = 9 * ESCALA, 6 * ESCALA
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dist = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            t = 0
            while t < dist:
                a, b = t / dist, min(t + tam, dist) / dist
                self.d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)],
                            fill=cor, width=largura * ESCALA)
                t += tam + vao

    def seta(self, de, para, cor=CREME):
        self.linha([de, para], cor)
        dx, dy = para[0] - de[0], para[1] - de[1]
        n = (dx * dx + dy * dy) ** 0.5
        ux, uy = dx / n, dy / n
        t = 9
        p1 = (para[0] - ux * t - uy * t * .55, para[1] - uy * t + ux * t * .55)
        p2 = (para[0] - ux * t + uy * t * .55, para[1] - uy * t - ux * t * .55)
        self.d.polygon([(a * ESCALA, b * ESCALA) for a, b in (para, p1, p2)], fill=cor)

    def legenda(self, x, y, itens, titulo="Legenda", largura=176):
        alt = 34 + 24 * len(itens)
        self.d.rounded_rectangle(tuple(v * ESCALA for v in (x, y, x + largura, y + alt)), radius=8 * ESCALA,
                                 fill=FUNDO + (225,), outline=CREME + (120,), width=ESCALA)
        self.d.text(((x + 12) * ESCALA, (y + 6) * ESCALA), titulo, font=fonte(15), fill=CREME)
        for i, (tipo, cor, texto) in enumerate(itens):
            yy = y + 42 + 24 * i
            if tipo == "losango":
                self.losango(x + 20, yy, cor, 7)
            elif tipo == "ponto":
                self.ponto(x + 20, yy, cor, 5)
            elif tipo == "numero":
                self.numero(x + 20, yy, "1")
            elif tipo == "traco":
                self.linha([(x + 9, yy), (x + 31, yy)], cor, 3, True)
            else:
                caixa = (x + 11, yy - 7, x + 29, yy + 7)
                self.d.rounded_rectangle(tuple(v * ESCALA for v in caixa), radius=3 * ESCALA,
                                         fill=FUNDO, outline=cor, width=2 * ESCALA)
            self.d.text(((x + 40) * ESCALA, (yy - 10) * ESCALA), texto, font=fonte(13, False), fill=CREME)

    def imagem(self):
        return self.im.resize((self.im.width // ESCALA, self.im.height // ESCALA), Image.LANCZOS).convert("RGB")


def cidade_feras(t):
    for x, y, nome in ((404, 226, "Formiga"), (155, 471, "Lobo"), (832, 334, "Gelo"), (678, 463, "Fogo"),
                       (867, 577, "Gêmeos"), (888, 682, "General"), (496, 684, "Rei"), (373, 713, "Escorpião")):
        t.etiqueta(x, y, nome)
    for x, y, nome in ((532, 308, "Atendente"), (494, 516, "Soldado"), (355, 650, "Cavaleiro")):
        t.etiqueta(x, y, nome, AZUL, 12)
    for x, y, nome in ((165, 222, "Portal da\ncidade"), (152, 715, "Troca"), (870, 786, "Entrada\ne troca")):
        t.etiqueta(x, y, nome, OURO, 13)
    t.legenda(640, 285, [("caixa", VERMELHO, "Boss"), ("caixa", AZUL, "NPC"), ("caixa", OURO, "Local")], largura=104)


def palacio_dragoes(t):
    comuns = [(782, 234), (791, 243), (779, 245), (754, 267), (773, 272), (768, 280), (582, 383), (608, 404),
              (388, 430), (400, 431), (406, 441), (385, 445), (307, 470), (301, 476), (593, 476), (308, 480),
              (299, 485), (419, 504), (289, 543), (281, 548), (289, 553), (676, 571), (670, 577), (596, 606),
              (307, 611), (479, 679), (279, 688), (290, 691), (281, 697), (290, 702), (624, 732), (624, 742),
              (635, 742)]
    for x, y in comuns:
        t.ponto(x, y)
    for x, y in ((794, 284), (355, 541), (307, 727), (677, 778), (422, 804)):
        t.losango(x, y)
    t.anel(452, 601, 37)
    t.etiqueta(452, 552, "Spawn", VERMELHO, 13)
    t.etiqueta(355, 514, "Boss", VERMELHO, 14)
    t.etiqueta(789, 205, "Fim do Mundo", OURO, 13)
    t.etiqueta(262, 744, "Telhado", OURO, 13)
    t.etiqueta(708, 794, "Barco", OURO, 13)
    t.etiqueta(423, 829, "Baú isolado", OURO, 13)
    t.legenda(50, 232, [("losango", OURO, "Baú raro"), ("ponto", AZUL, "Baú comum"), ("caixa", VERMELHO, "Boss / Spawn")])


def palacio_congelado(t):
    t.linha([(478, 484), (478, 447), (557, 447), (557, 618), (490, 618)], VERDE, 3, True)
    t.linha([(520, 555), (483, 607)], VERDE, 3, True)
    for x, y, nome in ((465, 220, "Mandala"), (657, 220, "Lobo"), (793, 170, "Blasfêmea"), (400, 402, "Ciclope"),
                       (656, 445, "Fênix"), (656, 540, "Helan"), (654, 623, "Flor"), (737, 590, "Dragão"),
                       (515, 533, "Emissário"), (210, 552, "Demônio")):
        t.etiqueta(x, y, nome)
    for x, y, n in ((666, 734, "1"), (647, 800, "2"), (574, 800, "3"), (738, 686, "4"), (447, 734, "5"),
                    (345, 734, "6"), (243, 646, "7"), (344, 296, "8"), (517, 298, "9"), (795, 297, "10")):
        t.numero(x, y, n)
    t.etiqueta(600, 352, "Boss derrotado? Entregue a quest\nAjuda Congelada para seguir até o fim.",
               CREME, 13, False)
    t.seta((482, 352), (420, 385))
    t.etiqueta(100, 618, "Grupo fraco: o WB\nleva o boss até a\nrampa, e o grupo\nmata lá embaixo.", CREME, 12, False)
    t.seta((166, 646), (232, 650))
    t.etiqueta(868, 800, "Início: não saia sem a\nquest Ajuda Congelada!", CREME, 13, False)
    t.seta((800, 778), (768, 745))
    t.legenda(796, 345, [("caixa", VERMELHO, "Boss"), ("numero", AZUL, "Fúria (guarda)"),
                         ("traco", VERDE, "Mobada grande"), ("caixa", CREME, "Dica")], largura=186)


MAPAS = {"a01": ("cidade_feras_sombrias", cidade_feras),
         "a18": ("palacio_dragoes", palacio_dragoes),
         "a29": ("palacio_congelado", palacio_congelado)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origem", default=T.TEMA["caminhos"]["origem_servidor"])
    ap.add_argument("--aplicar", action="store_true", help="grava também os DDS em mapas\\instancias, usados pelo empacotar")
    args = ap.parse_args()
    os.makedirs(SAIDA, exist_ok=True)
    with Pck(os.path.join(args.origem, "surfaces.pck")) as srv:
        for nome, (titulo, desenhar) in MAPAS.items():
            original = T.abrir_imagem(srv.read_name("surfaces\\ingame\\" + nome + ".dds")).convert("RGB")
            tela = Tela(original)
            desenhar(tela)
            destino = os.path.join(SAIDA, f"{nome}_{titulo}_3_novo.png")
            nova = tela.imagem()
            nova.save(destino)
            print(destino)
            if args.aplicar:
                dados = srv.read_name("surfaces\\ingame\\" + nome + ".dds")
                rgba = nova.convert("RGBA")
                rgba.putalpha(T.abrir_imagem(dados).convert("RGBA").getchannel("A"))
                dds, _ = MP.editar_dds(dados, rgba, [(0, 0, nova.width, nova.height)])
                pasta = PJ.INSTANCIAS
                os.makedirs(pasta, exist_ok=True)
                with open(os.path.join(pasta, nome + ".dds"), "wb") as f:
                    f.write(dds)
                print(f"  aplicado: {os.path.join(pasta, nome)}.dds")


if __name__ == "__main__":
    main()
