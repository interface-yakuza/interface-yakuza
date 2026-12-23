"""Acentos compartilhados. Aplicar uma vez à montagem nova, após cores_cla."""
import numpy as np
from PIL import Image


PECAS = {
    "botao": [r"0zig\bag\botao_vermelho_fosco.tga"],
    "faixa": [r"0zig\bag\titulo_inventory_expand_vermelho_fosco.tga",
              r"0zig\bag\titulo_b_vermelho_fosco.tga"],
    "fechar": [r"version02\按钮\图形按钮\关闭_" + s + ".tga" for s in ("普通", "高亮", "按下")],
}


def ajustar(imagem, ganhos):
    rgba = np.array(imagem.convert("RGBA"))
    rgb = rgba[..., :3].astype(float)
    r, g, b = rgb.transpose(2, 0, 1)
    # Atenua a mudança perto de cinzas, pretos e reflexos brancos.
    peso = np.clip((r - np.maximum(g, b) - 6) / 38, 0, 1)
    peso *= np.clip((255 - np.minimum(g, b)) / 150, 0, 1)
    peso[rgba[..., 3] == 0] = 0
    alvo = np.minimum(255, rgb * ganhos)
    rgba[..., :3] = np.rint(rgb + (alvo - rgb) * peso[..., None])
    return Image.fromarray(rgba)


def aplicar(surf, grupos, abrir, gravar):
    for grupo, ganhos in grupos.items():
        for peca in PECAS[grupo]:
            nome = "surfaces\\" + peca
            original = surf.read_name(nome)
            surf.definir(nome, gravar(ajustar(abrir(original), ganhos), original))
