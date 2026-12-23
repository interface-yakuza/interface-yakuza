"""Texturas e rótulos usados pelo prompt e pelos três botões de grupo."""
import re

from PIL import Image, ImageDraw


HOVER = r"0ZiG\bag\confirmacao_realce.tga"
HOVER_CLIENTE = r"surfaces\Button\ButtonHover.tga"
GRUPO = r"0ZiG\grupo"
ROTULOS = {6: "Sim", 7: "Não"}
CONFIRMACOES = {
    r"interfaces\tmpl_msgbox.xml": ("Btn_Tmpl",),
    r"interfaces\messagebox.xml": ("Btn_Yes", "Btn_No"),
}


def icone(tipo):
    im = Image.new("RGBA", (72, 72))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((3, 3, 68, 68), radius=13, fill="#130D10", outline="#B93D46", width=4)
    cor = "#FFF6EE"
    if tipo == "fechar_painel":
        d.rounded_rectangle((17, 33, 54, 39), radius=2, fill=cor)
    elif tipo == "ocultar_lider":
        d.polygon([(23, 15), (53, 39), (39, 40), (46, 55), (38, 59), (30, 43), (22, 53)], fill=cor)
    else:
        d.polygon([(32, 15), (38, 30), (53, 36), (38, 41), (32, 56), (27, 41), (12, 36), (27, 30)],
                  fill=cor)
        d.line((54, 15, 54, 29), fill=cor, width=4)
        d.line((47, 22, 61, 22), fill=cor, width=4)
    return im.resize((18, 18), Image.Resampling.LANCZOS)


def aplicar_confirmacoes(inter, surf, botao_padrao):
    from tema_yakuza import (
        abrir_imagem, aplicar_regra_layout, decodificar_xml, gravar_tga, trocar_imagens_controle,
    )

    arquivo = r"interfaces\msgbox.stf"
    texto, enc, bom = decodificar_xml(inter.read_name(arquivo))
    for indice, rotulo in ROTULOS.items():
        texto, total = re.subn(rf'(?m)^({indice}[ \t]+)"[^"\r\n]*"(?=\r?$)',
                              lambda m: f'{m[1]}"{rotulo}"', texto)
        if total != 1:
            raise ValueError(f"{arquivo}: esperada uma entrada {indice}, encontradas {total}")
    inter.definir(arquivo, bom + texto.encode(enc))

    for arquivo, botoes in CONFIRMACOES.items():
        texto, enc, bom = decodificar_xml(inter.read_name(arquivo))
        if botoes == ("Btn_Tmpl",):
            texto, _ = aplicar_regra_layout(texto, {"ajustar_controles": {
                "Btn_Tmpl": {"x": 112, "y": 65, "Width": 75, "Height": 24},
            }}, arquivo)
        for nome in botoes:
            estados = {
                "FrameUpImage": botao_padrao, "FrameDownImage": botao_padrao,
                "FrameOnHoverImage": HOVER,
            }
            texto = trocar_imagens_controle(texto, arquivo, nome, estados)
        inter.definir(arquivo, bom + texto.encode(enc))

    base = surf.read_name("surfaces\\" + botao_padrao)
    im = abrir_imagem(base).convert("RGBA")
    alfa = im.getchannel("A")
    sobreposto = Image.new("RGBA", im.size, (255, 106, 114, 52))
    im = Image.alpha_composite(im, sobreposto)
    im.putalpha(alfa)
    realce = gravar_tga(im, base)
    surf.definir("surfaces\\" + HOVER, realce)
    # O cliente também procura este recurso diretamente ao criar os botões.
    # A base antiga traz um TGA com alfa zero em toda a superfície.
    surf.definir(HOVER_CLIENTE, realce)


def aplicar_grupo(inter, surf):
    from tema_yakuza import aplicar_regra_layout, decodificar_xml, gravar_tga

    arquivo = r"interfaces\teammain.xml"
    texto, enc, bom = decodificar_xml(inter.read_name(arquivo))
    botoes = {
        nome: {"Width": 16, "Height": 16, "y": 4}
        for nome in ("Chk_Mini", "Btn_Arrow", "Chk_Buff")
    }
    texto, _ = aplicar_regra_layout(texto, {"ajustar_controles": botoes}, arquivo)
    inter.definir(arquivo, bom + texto.encode(enc))

    for tipo in ("fechar_painel", "ocultar_lider", "buffs"):
        nome = rf"surfaces\{GRUPO}\{tipo}_realce.tga"
        surf.definir(nome, gravar_tga(icone(tipo), surf.read_name(nome)))
