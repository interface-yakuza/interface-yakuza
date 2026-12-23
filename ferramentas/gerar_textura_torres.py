"""Gera as texturas do anel de alcance das torres. Todas brancas, 1024x1024, com o desenho no alfa (a cor vem
do .gfx), e byte a byte reproduzíveis. A borda de todas fica a 0,90 da meia largura (o raio_linha da receita).

    python ferramentas/gerar_textura_torres.py          regrava todas em conteudo\\arte\\torres

- anel_fino.tga      (variante linha, aprovada na rodada 14 de 07/11/2026): linha gaussiana com cerca de 0,6 m
                     de espessura a 35 m e um brilho interno fraco (alfa 0,10) ao longo de 1,5 m. NÃO MUDAR.
- area_borda.tga     (variante area, papel agressao): área fraca até a borda, que sobe para uma borda mais forte
                     nos últimos metros e cai logo depois do raio. Medidas para a borda em 30 m.
- area_franja.tga    (variante area, papel ataque): zero até a fração 30/35 da borda e, dali, uma faixa fraca que
                     some até a borda (35 m). Só serve para modelos com raios 30 e 35 (RAZAO_FRANJA).
- anel_tracejado.tga (variante tracejada_perto, papel ataque): a linha do anel_fino, sem brilho interno, em traços
                     de ~2 m com intervalos de ~1,5 m a 35 m.
"""
import math
import os

import numpy as np
from PIL import Image

AQUI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "conteudo", "arte", "torres")
DESTINO = os.path.join(AQUI, "anel_fino.tga")
TAMANHO = 1024
POS_LINHA = 0.90          # linha em fração da meia largura (o raio da linha na receita depende disto)
RAIO_REFERENCIA = 35.0    # metros: espessuras abaixo valem para a linha neste raio
ESPESSURA_M = 0.6         # largura a meia altura da linha
BRILHO_M, BRILHO_ALFA = 1.5, 0.10

# area_borda (borda em 30 m)
AREA_REF_M = 30.0
AREA_ALFA = 0.22          # preenchimento
AREA_BORDA_ALFA = 0.30    # pico da borda, no raio (pouco acima do preenchimento: borda forte risca a união)
AREA_SUBIDA_M = 0.8       # do preenchimento ao pico, por dentro
AREA_QUEDA_M = 0.4        # largura a meia altura da queda, por fora

# area_franja (borda em 35 m, começa em 30 m)
RAZAO_FRANJA = 30.0 / 35.0
FRANJA_ALFA = 0.12
FRANJA_ENTRADA_M = 0.4    # subida suave no começo, para não marcar uma linha em 30 m

# anel_tracejado (35 m)
TRACO_M, INTERVALO_M = 2.0, 1.5
PONTA_M = 0.25            # suavização das pontas de cada traço


def gerar():
    meia_m = RAIO_REFERENCIA / POS_LINHA
    sigma = (ESPESSURA_M / meia_m) / 2.3548
    faixa = BRILHO_M / meia_m
    img = Image.new("RGBA", (TAMANHO, TAMANHO), (255, 255, 255, 0))
    px = img.load()
    c = (TAMANHO - 1) / 2
    for y in range(TAMANHO):
        for x in range(TAMANHO):
            r = math.hypot(x - c, y - c) / (TAMANHO / 2)
            a = math.exp(-0.5 * ((r - POS_LINHA) / sigma) ** 2)
            if POS_LINHA - faixa < r < POS_LINHA:
                a = max(a, BRILHO_ALFA * (1 - (POS_LINHA - r) / faixa))
            if a > 0.004:
                px[x, y] = (255, 255, 255, int(round(a * 255)))
    return img


# ---------------------------------------------------------------- texturas das variantes novas

def _grade():
    c = (TAMANHO - 1) / 2
    y, x = np.mgrid[0:TAMANHO, 0:TAMANHO].astype(np.float64)
    r = np.hypot(x - c, y - c) / (TAMANHO / 2)
    ang = np.arctan2(y - c, x - c)
    return r, ang


def _imagem(alfa):
    a = np.clip(alfa, 0.0, 1.0)
    rgba = np.full((TAMANHO, TAMANHO, 4), 255, np.uint8)
    rgba[..., 3] = np.where(a > 0.004, np.rint(a * 255), 0).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def _suave(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def gerar_area_borda():
    r, _ = _grade()
    meia_m = AREA_REF_M / POS_LINHA
    subida = AREA_SUBIDA_M / meia_m
    sigma = (AREA_QUEDA_M / meia_m) / 2.3548
    dentro = AREA_ALFA + (AREA_BORDA_ALFA - AREA_ALFA) * _suave((r - (POS_LINHA - subida)) / subida) ** 2
    fora = AREA_BORDA_ALFA * np.exp(-0.5 * ((r - POS_LINHA) / sigma) ** 2)
    return _imagem(np.where(r <= POS_LINHA, dentro, fora))


def gerar_area_franja():
    r, _ = _grade()
    meia_m = RAIO_REFERENCIA / POS_LINHA
    ini = POS_LINHA * RAZAO_FRANJA
    entrada = FRANJA_ENTRADA_M / meia_m
    t = (r - ini) / (POS_LINHA - ini)
    a = FRANJA_ALFA * (1 - t) * _suave((r - ini) / entrada)
    return _imagem(np.where((r > ini) & (r < POS_LINHA), a, 0.0))


def gerar_tracejado():
    r, ang = _grade()
    meia_m = RAIO_REFERENCIA / POS_LINHA
    sigma = (ESPESSURA_M / meia_m) / 2.3548
    linha = np.exp(-0.5 * ((r - POS_LINHA) / sigma) ** 2)
    periodo_m = TRACO_M + INTERVALO_M
    n = round(2 * math.pi * RAIO_REFERENCIA / periodo_m)
    fase = ((ang + math.pi) / (2 * math.pi) * n) % 1.0            # 0..1 dentro de cada período
    pos_m = fase * periodo_m                                     # metros ao longo do período (a 35 m)
    traco = _suave(pos_m / PONTA_M) * _suave((TRACO_M - pos_m) / PONTA_M)
    return _imagem(linha * traco)


TEXTURAS = {
    "anel_fino.tga": gerar,
    "area_borda.tga": gerar_area_borda,
    "area_franja.tga": gerar_area_franja,
    "anel_tracejado.tga": gerar_tracejado,
}


if __name__ == "__main__":
    for nome, f in TEXTURAS.items():
        destino = os.path.join(AQUI, nome)
        f().save(destino)
        print("gravado:", destino)
