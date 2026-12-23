"""Teste da recoloração para o vermelho do clã (cores_cla.py), sem janela e sem os pacotes do jogo.

    python testar_cores_cla.py

Confere com imagens sintéticas:
- dourado, verde e azul viram vermelho com o mesmo valor (brilho);
- preto, cinza, branco, vermelho e magenta (cor-chave dos BMP) ficam intactos;
- alfa e dimensões iguais; mesma entrada -> mesmos bytes;
- uma faixa fora da peça não é trocada (peça só dourada não mexe no azul);
- gravação no formato original: TGA 32 bits (origem topo e base), DDS DXT3 com mipmaps, DDS sem compressão, BMP;
- impressão digital: muda com a origem e com os parâmetros; peça não aprovada ou com origem mudada é recusada;
  peça listada que não existe aborta;
- cores de texto: dourado do layout vira vermelho; controle inexistente aborta; '*' troca todos;
- janelas preservadas inteiras e só algumas imagens de uma janela (preservar_layouts.imagens);
- remendo de colunas das texturas derivadas, com e sem casar_bordas.
"""
import colorsys
import io
import os
import struct
import sys

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import cores_cla as CC  # noqa: E402

B = chr(92)
falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


CFG = {
    "faixas": {"dourado": [25, 68], "verde": [70, 170], "azul": [180, 262]},
    "rampa_graus": 8, "saturacao_min": 0.22, "textos_alvo": "detalhes",
    "alvo": {"detalhes": {"matiz": 3.3, "saturacao": 0.71, "ganho_saturacao": 1.0},
             "botoes": {"matiz": 6.2, "saturacao": 0.75, "ganho_saturacao": 1.0}},
}
TODAS = {"grupo": "detalhes", "faixas": ["dourado", "verde", "azul"]}


def hsv(c):
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c[:3]))
    return h * 360, s, v


def cor_de(im, x=0, y=0):
    return im.getpixel((x, y))


class Pacote:
    """Imitação mínima de um Pck (names/read_name/definir)."""

    def __init__(self, itens):
        self.itens = dict(itens)

    def names(self):
        return list(self.itens)

    def read_name(self, n):
        return self.itens[n]

    def definir(self, n, d):
        self.itens[n] = d


def tga(im, topo=True):
    return CC.gravar_tga(im, bytes(16) + bytes([32, 0x28 if topo else 0x08]))


def amostras():
    cores = {"dourado": (212, 170, 60, 255), "verde": (60, 170, 80, 200), "azul": (60, 110, 210, 255),
             "preto": (0, 0, 0, 255), "cinza": (128, 128, 128, 255), "branco": (255, 255, 255, 255),
             "vermelho": (200, 30, 25, 255), "magenta": (255, 0, 255, 255), "dourado_palido": (200, 195, 185, 255)}
    im = Image.new("RGBA", (len(cores), 1))
    for i, c in enumerate(cores.values()):
        im.putpixel((i, 0), c)
    return list(cores), im


print("== troca de matiz")
nomes, im = amostras()
p = CC.parametros(CFG, TODAS)
out = CC.recolorir(im, p)
conferir(out.size == im.size and out.mode == "RGBA", "dimensões e modo iguais")
for i, n in enumerate(nomes):
    a, b = cor_de(im, i), cor_de(out, i)
    if n in ("dourado", "verde", "azul"):
        ha, sa, va = hsv(a)
        hb, sb, vb = hsv(b)
        conferir((hb < 12 or hb > 352) and abs(va - vb) < 0.01 and abs(sa - sb) < 0.02 and a[3] == b[3],
                 f"{n} {a[:3]} -> vermelho {b[:3]} (V {va:.2f}={vb:.2f}, alfa {b[3]})")
    else:
        conferir(a == b, f"{n} intacto ({a[:3]})")
conferir(CC.recolorir(im, p).tobytes() == out.tobytes(), "mesma entrada -> mesmos bytes")
so_dourado = CC.parametros(CFG, {"grupo": "detalhes", "faixas": ["dourado"]})
o2 = CC.recolorir(im, so_dourado)
conferir(cor_de(o2, nomes.index("azul")) == cor_de(im, nomes.index("azul")), "peça só dourada não mexe no azul")
conferir(cor_de(o2, nomes.index("dourado")) != cor_de(im, nomes.index("dourado")), "peça só dourada troca o dourado")
ganho = CC.parametros(CFG, dict(TODAS, ganho_saturacao=1.3))
conferir(hsv(cor_de(CC.recolorir(im, ganho), 0))[1] > hsv(cor_de(out, 0))[1], "ganho de saturação aumenta a saturação")
# rampa: matiz logo fora da faixa troca só em parte
borda = Image.new("RGBA", (1, 1), tuple(int(x * 255) for x in colorsys.hsv_to_rgb(72 / 360, 0.8, 0.8)) + (255,))
rampa = CC.parametros(CFG, {"grupo": "detalhes", "faixas": ["dourado"]})
hb = hsv(cor_de(CC.recolorir(borda, rampa)))[0]
conferir(4 < hb < 71, f"matiz na rampa da borda troca em parte (72° -> {hb:.0f}°)")
s_baixa = Image.new("RGBA", (1, 1), tuple(int(x * 255) for x in colorsys.hsv_to_rgb(45 / 360, 0.08, 0.8)) + (255,))
conferir(cor_de(CC.recolorir(s_baixa, p)) == cor_de(s_baixa), "saturação abaixo do limiar fica intacta")

print("== formatos")
grande = Image.new("RGBA", (16, 8), (212, 170, 60, 255))
for topo in (True, False):
    orig = tga(grande, topo)
    nova = CC.gravar_como(CC.recolorir(CC.abrir(orig), p), orig)
    conferir(len(nova) == len(orig) and nova[16] == 32 and (nova[17] & 0x20) == (orig[17] & 0x20)
             and CC.abrir(nova).size == (16, 8) and hsv(CC.abrir(nova).convert("RGBA").getpixel((0, 0)))[0] < 12,
             f"TGA 32 bits origem {'topo' if topo else 'base'}: tamanho, origem e cor")
buf = io.BytesIO()
grande.save(buf, "DDS", pixel_format="DXT3")
dxt = bytearray(buf.getvalue())
# acrescenta mipmaps ao original para conferir que são refeitos
mips = [dxt[128:]]
for i in range(1, 4):
    b2 = io.BytesIO()
    grande.resize((max(1, 16 >> i), max(1, 8 >> i))).save(b2, "DDS", pixel_format="DXT3")
    mips.append(b2.getvalue()[128:])
struct.pack_into("<I", dxt, 28, 4)
dxt_m = bytes(dxt[:128]) + b"".join(mips)
nova = CC.gravar_como(CC.recolorir(CC.abrir(dxt_m), p), dxt_m)
w, h, nm, four, _ = CC._dds_info(nova)
conferir((w, h, nm, four) == (16, 8, 4, b"DXT3") and len(nova) == len(dxt_m),
         f"DDS DXT3 com 4 mipmaps: {w}x{h}, {nm} níveis, {four!r}, mesmo tamanho de arquivo")
conferir(hsv(CC.abrir(nova).convert("RGBA").getpixel((0, 0)))[0] < 12, "DDS DXT3 recolorido")
cru = io.BytesIO()
grande.save(cru, "DDS")
cru = cru.getvalue()
nova = CC.gravar_como(CC.recolorir(CC.abrir(cru), p), cru)
conferir(CC.abrir(nova).size == (16, 8) and len(nova) == 128 + 16 * 8 * 4, "DDS sem compressão")
bmp = io.BytesIO()
Image.new("RGB", (4, 4), (255, 0, 255)).save(bmp, "BMP")
bmp = bmp.getvalue()
nova = CC.gravar_como(CC.recolorir(CC.abrir(bmp), p), bmp)
conferir(nova[:2] == b"BM" and CC.abrir(nova).convert("RGB").getpixel((0, 0)) == (255, 0, 255),
         "BMP: formato mantido e magenta (cor-chave) intacto")

print("== impressão digital e aplicação")
caminho = "surfaces" + B + "teste" + B + "botao.tga"
orig = tga(grande)
surf = Pacote({caminho: orig})
inter = Pacote({"interfaces" + B + "janela.xml":
                ('<DIALOG Name="Win_X">\n<LABEL Name="Titulo">\n<Text String="t" Color="255,203,74,255"/>\n</LABEL>\n'
                 '<LABEL Name="Outro">\n<Text String="u" Color="255,203,74,255" FileName="teste/botao.tga"/>\n'
                 '</LABEL>\n</DIALOG>').encode("utf-16")})
cfg = dict(CFG, pecas=[{"caminho": caminho, "elemento": "Botão", "grupo": "botoes", "faixas": ["dourado"]}],
           textos=[{"layout": "interfaces" + B + "janela.xml", "controle": "Titulo", "atributo": "Color"}],
           aprovadas={})
rel = CC.aplicar(Pacote(surf.itens), Pacote(inter.itens), cfg)
conferir(not rel["pecas"] and rel["recusadas"][0]["motivo"] == "não aprovada", "peça não aprovada é recusada")
conferir(not rel["textos"] and rel["recusadas"][-1]["caminho"] == "textos", "cores de texto não aprovadas ficam como estão")
conferir(CC.aprovar(surf, cfg) == 2, "aprovar grava a impressão digital (peça e textos)")
s2, i2 = Pacote(surf.itens), Pacote(inter.itens)
rel = CC.aplicar(s2, i2, cfg)
conferir(len(rel["pecas"]) == 1 and s2.itens[caminho] != orig and not rel["recusadas"], "peça aprovada é recolorida")
conferir(rel["pecas"][0]["janelas"] == ["janela"], "relatório traz as janelas onde a peça aparece")
xml = i2.itens["interfaces" + B + "janela.xml"].decode("utf-16")
conferir(xml.count("255,203,74,255") == 1 and rel["textos"][0]["cores_trocadas"] == 1,
         "cor de texto trocada só no controle listado")
s3 = Pacote({caminho: tga(Image.new("RGBA", (16, 8), (200, 160, 50, 255)))})
rel = CC.aplicar(s3, Pacote(inter.itens), cfg)
conferir(not rel["pecas"] and rel["recusadas"][0]["motivo"] == "origem ou parâmetros mudaram",
         "origem mudada (servidor atualizou) é recusada")
cfg_g = dict(cfg, pecas=[dict(cfg["pecas"][0], ganho_saturacao=1.2)])
rel = CC.aplicar(Pacote(surf.itens), Pacote(inter.itens), cfg_g)
conferir(rel["recusadas"] and rel["recusadas"][0]["motivo"] == "origem ou parâmetros mudaram",
         "parâmetro mudado é recusado até nova aprovação")
try:
    CC.aplicar(Pacote(surf.itens), Pacote(inter.itens),
               dict(cfg, pecas=cfg["pecas"] + [{"caminho": "surfaces" + B + "nao.tga", "elemento": "x", "faixas": ["azul"]}]))
    conferir(False, "peça inexistente aborta")
except CC.CoresErro as e:
    conferir("nao.tga" in str(e), "peça inexistente aborta")
try:
    CC.aplicar(Pacote(surf.itens), Pacote(inter.itens),
               dict(cfg, textos=[{"layout": "interfaces" + B + "janela.xml", "controle": "Nada", "atributo": "Color"}]))
    conferir(False, "controle inexistente aborta")
except CC.CoresErro:
    conferir(True, "controle inexistente aborta")
rel = CC.aplicar(Pacote(surf.itens), Pacote(inter.itens),
                 dict(cfg, textos=cfg["textos"] + [{"layout": "interfaces" + B + "janela.xml", "controle": "Outro",
                                                    "atributo": "Color"}]))
conferir(not rel["textos"] and any(r["motivo"] == "lista ou alvo mudaram" for r in rel["recusadas"]),
         "lista de textos mudada pede nova aprovação")
i4 = Pacote(inter.itens)
CC.aplicar_textos(i4, dict(cfg, textos=[{"layout": "interfaces" + B + "janela.xml", "controle": "*", "atributo": "Color"}]))
conferir("255,203,74,255" not in i4.itens["interfaces" + B + "janela.xml"].decode("utf-16"), "'*' troca todos os controles")
conferir(CC.recolorir_cor("255,203,74,255", CFG) != "255,203,74,255" and
         hsv(tuple(int(x) for x in CC.recolorir_cor("255,203,74,255", CFG).split(",")))[0] < 12,
         f"dourado de texto vira vermelho ({CC.recolorir_cor('255,203,74,255', CFG)})")

print("== janelas preservadas (cores originais)")
X = '<DIALOG Name="W">\n<IMAGEPICTURE Name="I">\n<Resource>\n<FrameImage FileName="{}"/>\n</Resource>\n</IMAGEPICTURE>\n</DIALOG>'
inter_p = Pacote({"interfaces" + B + "janela.xml": inter.itens["interfaces" + B + "janela.xml"],
                  "interfaces" + B + "login.xml": X.format("Teste/Botao.tga").encode("utf-16"),
                  "interfaces" + B + "version01" + B + "login.xml": X.format("teste\\botao.tga").encode("utf-16"),
                  "interfaces" + B + "mark.xml": X.format("outra\\coisa.tga").encode("utf-16")})
cfg_p = dict(cfg, preservar_layouts={"layouts": ["login", "mark"]})
CC.aprovar(surf, cfg_p)
s6, i6 = Pacote(surf.itens), Pacote(inter_p.itens)
rel = CC.aplicar(s6, i6, cfg_p)
copia = "surfaces" + B + "0zig" + B + "original" + B + "teste" + B + "botao.tga"
conferir(s6.itens[caminho] != orig and s6.itens.get(copia) == orig,
         "peça compartilhada: recolorida no jogo e cópia original para as janelas preservadas")
lg = i6.itens["interfaces" + B + "login.xml"].decode("utf-16")
lg1 = i6.itens["interfaces" + B + "version01" + B + "login.xml"].decode("utf-16")
conferir('FileName="0ZiG\\original\\Teste\\Botao.tga"' in lg and 'FileName="0ZiG\\original\\teste\\botao.tga"' in lg1,
         "janela preservada (nas duas pastas) aponta para a cópia original")
conferir(i6.itens["interfaces" + B + "mark.xml"] == inter_p.itens["interfaces" + B + "mark.xml"]
         and "0ZiG" not in i6.itens["interfaces" + B + "janela.xml"].decode("utf-16"),
         "janela sem peça recolorida e janela do jogo ficam como estavam")
conferir(rel["preservadas"] == [{"textura": "teste" + B + "botao.tga",
                                 "copia": "surfaces" + B + "0ZiG" + B + "original" + B + "teste" + B + "botao.tga",
                                 "janelas": ["login"]}] and len(rel["layouts_preservados"]) == 2,
         "relatório traz as cópias e as janelas alteradas")
s7 = Pacote(surf.itens)
rel_copia = CC.aplicar(s7, i6, cfg_p)
conferir(s7.itens.get(copia) == orig and not rel_copia["layouts_preservados"]
         and i6.itens["interfaces" + B + "login.xml"].decode("utf-16") == lg,
         "desenho que já aponta para a cópia original gera a textura sem duplicar o prefixo")
so_login = dict(cfg_p, preservar_layouts={"layouts": ["login", "janela"]})
try:
    CC.aplicar(Pacote(surf.itens), Pacote(inter_p.itens), so_login)
    conferir(False, "peça só das janelas preservadas aborta")
except CC.CoresErro as e:
    conferir("botao.tga" in str(e) and "tire da lista" in str(e), "peça só das janelas preservadas aborta")
try:
    CC.aplicar(Pacote(surf.itens), Pacote(inter_p.itens),
               dict(cfg_p, pecas=[], preservar_layouts={"layouts": ["janela"]}))
    conferir(False, "cor de texto em janela preservada aborta")
except CC.CoresErro as e:
    conferir("janela.xml" in str(e), "cor de texto em janela preservada aborta")
try:
    CC.aplicar(Pacote(surf.itens), Pacote(inter_p.itens), dict(cfg_p, preservar_layouts={"layouts": ["naoexiste"]}))
    conferir(False, "janela preservada inexistente aborta")
except CC.CoresErro as e:
    conferir("naoexiste" in str(e), "janela preservada inexistente aborta")
rel = CC.aplicar(Pacote(surf.itens), Pacote(inter_p.itens), cfg)
conferir(rel["preservadas"] == [] and rel["layouts_preservados"] == [], "sem a lista, nada é preservado")

print("== preservação só de algumas imagens (janela vermelha, botões originais)")
caminho2 = "surfaces" + B + "teste" + B + "fundo.tga"
surf_i = Pacote({caminho: orig, caminho2: orig})
X2 = ('<DIALOG Name="W">\n<IMAGEPICTURE Name="I">\n<Resource>\n<FrameImage FileName="teste\\fundo.tga"/>\n'
      '</Resource>\n</IMAGEPICTURE>\n<STILLIMAGEBUTTON Name="Btn">\n<Resource>\n<FrameUpImage FileName="teste\\botao.tga"/>\n'
      '</Resource>\n</STILLIMAGEBUTTON>\n</DIALOG>')
inter_i = Pacote({"interfaces" + B + "janela.xml": inter.itens["interfaces" + B + "janela.xml"],
                  "interfaces" + B + "mark.xml": X2.encode("utf-16")})
pecas_i = cfg["pecas"] + [{"caminho": caminho2, "elemento": "Fundo", "grupo": "botoes", "faixas": ["dourado"]}]
cfg_i = dict(cfg, pecas=pecas_i, aprovadas={},
             preservar_layouts={"layouts": [], "imagens": [{"layouts": ["mark"], "texturas": ["teste\\botao.tga"]}]})
CC.aprovar(surf_i, cfg_i)
s7, i7 = Pacote(surf_i.itens), Pacote(inter_i.itens)
rel = CC.aplicar(s7, i7, cfg_i)
mk = i7.itens["interfaces" + B + "mark.xml"].decode("utf-16")
conferir('FileName="0ZiG\\original\\teste\\botao.tga"' in mk and 'FileName="teste\\fundo.tga"' in mk,
         "na janela listada, só a imagem listada aponta para a cópia original")
conferir(s7.itens[caminho2] != orig and s7.itens[caminho] != orig and s7.itens.get(copia) == orig,
         "o fundo da janela fica vermelho; o botão segue vermelho no resto do jogo e tem a cópia original")
try:
    CC.aplicar(Pacote(surf_i.itens), Pacote(inter_i.itens),
               dict(cfg_i, preservar_layouts={"imagens": [{"layouts": ["mark"], "texturas": ["teste\\nada.tga"]}]}))
    conferir(False, "imagem fora da lista de peças aborta")
except CC.CoresErro as e:
    conferir("nada.tga" in str(e), "imagem fora da lista de peças aborta")
try:
    CC.aplicar(Pacote(surf_i.itens), Pacote(inter_i.itens),
               dict(cfg_i, pecas=cfg["pecas"], preservar_layouts={"layouts": ["mark"],
                                              "imagens": [{"layouts": ["mark"], "texturas": ["teste\\botao.tga"]}]}))
    conferir(False, "janela inteira e por imagem ao mesmo tempo aborta")
except CC.CoresErro as e:
    conferir("mark" in str(e), "janela inteira e por imagem ao mesmo tempo aborta")

print("== remendo de colunas (selo apagado da barra de carregamento)")
import tema_yakuza as TY  # noqa: E402
# barra com gradiente horizontal suave (sem degrau) e um "selo" no meio; trecho de origem mais claro
largura = 120
barra = np.zeros((6, largura, 4), np.uint8)
barra[..., 0] = np.linspace(60, 180, largura).astype(np.uint8)[None, :]
barra[..., 3] = 255
barra[:, 50:70, :3] = (20, 40, 230)  # selo
bim = Image.fromarray(barra, "RGBA")
sem = np.asarray(TY.remendar_colunas(bim, {"colunas": [48, 72], "de": 4}, "t")).astype(int)
com = np.asarray(TY.remendar_colunas(bim, {"colunas": [48, 72], "de": 4, "casar_bordas": 2}, "t")).astype(int)
conferir(not (com[:, 48:72, 2] > 100).any() and not (sem[:, 48:72, 2] > 100).any(), "o selo some")
degrau = lambda a: max(abs(a[0, 48, 0] - a[0, 47, 0]), abs(a[0, 72, 0] - a[0, 71, 0]))  # noqa: E731
conferir(degrau(sem) > 30 and degrau(com) <= 4, f"casar_bordas tira o degrau das emendas ({degrau(sem)} -> {degrau(com)})")
conferir((com[:, :48] == barra[:, :48]).all() and (com[:, 72:] == barra[:, 72:]).all() and com[..., 3].min() == 255,
         "fora do remendo nada muda; alfa intacto")

print("== origens guardadas, prancha e aprovação")
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    pasta = os.path.join(tmp, "origens")
    cfg5 = dict(cfg, aprovadas={})
    CC.guardar_origens(surf, cfg5, pasta, {"teste" + B + "botao.tga": ["janela"]})
    o = CC.Origens(pasta)
    conferir(o.read_name(caminho) == orig and o.janelas[caminho.lower()] == ["janela"],
             "origem guardada igual à do pacote, com as janelas")
    destino = os.path.join(tmp, "prancha.png")
    conferir(CC.prancha(o, cfg5, destino, ["botoes"]) == 1 and Image.open(destino).width > 0, "prancha desenhada")
    conferir(CC.prancha(o, cfg5, destino, ["entrada"]) == 0, "prancha por grupo (login à parte)")
    conferir(CC.aprovar(o, cfg5, [caminho]) == 1 and CC.CHAVE_TEXTOS not in cfg5["aprovadas"],
             "aprovar só o caminho pedido")
    rel = CC.aplicar(Pacote(surf.itens), Pacote(inter.itens), cfg5)
    conferir(len(rel["pecas"]) == 1, "aprovação feita pelas origens guardadas vale na montagem")
    CC.guardar_origens(Pacote({}), cfg5, pasta)
    conferir(CC.Origens(pasta).find(caminho) is None, "origens trocadas a cada montagem (sem sobras)")
    try:
        CC.Origens(os.path.join(tmp, "nada"))
        conferir(False, "sem origens: erro claro")
    except CC.CoresErro:
        conferir(True, "sem origens: erro claro")

print()
print("FALHAS:" if falhas else "tudo certo", len(falhas) or "")
sys.exit(1 if falhas else 0)
