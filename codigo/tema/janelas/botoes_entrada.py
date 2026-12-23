"""Botões exclusivos de identificação e seleção de personagem."""
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw


JANELAS = {
    "login": ("Btn_Game", "Btn_Quit", "Lbl_Server"),
    "manage": ("Btn_Game", "Btn_Create", "Btn_Return"),
    "manage2": ("Btn_Delete", "Btn_Restore", "Btn_Modify"),
}
ESTADOS = {"FrameUpImage": "normal", "FrameOnHoverImage": "foco", "FrameDownImage": "clique"}


def desenhar(w, h, principal, estado):
    """Laca com cantos chanfrados. Desenhar no tamanho real para evitar distorção."""
    foco = estado == "foco"
    baixo = estado == "clique"
    topo, fundo = ((167, 22, 34), (86, 4, 15)) if principal else ((48, 27, 31), (15, 12, 16))
    realce = "#ffb499" if foco else "#fa7163" if principal else "#bf4144"
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)

    def moldura(i, cor):
        x, y = w - i - 1, h - i - 1
        c = 5 - i
        d.polygon([(i+c, i), (x-c, i), (x, i+c), (x, y-c),
                   (x-c, y), (i+c, y), (i, y-c), (i, i+c)], fill=cor)

    moldura(0, "#10080b")
    moldura(1, "#942a34" if baixo else realce)
    moldura(2, "#330b14" if principal else "#10090c")
    for y in range(3, h-3):
        t = (y-3) / (h-7)
        if baixo:
            t = 1 - t * .48
        cor = tuple(round(a*(1-t) + b*t + brilho) for a, b, brilho in
                    zip(topo, fundo, (44, 10, 8) if foco else (0, 0, 0)))
        margem = max(3, 5-min(y-3, h-4-y))
        d.line((margem, y, w-1-margem, y), fill=cor)
    if not baixo:
        d.line((6, 3, w-7, 3), fill="#d83a42" if principal else "#643039")
    # Losangos e filetes apenas nos botões largos, longe dos rótulos do cliente.
    if w >= 140:
        for sentido in (1, -1):
            x, y = (13 if sentido == 1 else w-14), h//2
            d.line((x+sentido*6, y, x+sentido*28, y), fill="#8e3138" if not principal else "#d24a47")
            d.polygon([(x-3, y), (x, y-3), (x+3, y), (x, y+3)], fill=realce)
            d.point((x, y), fill="#360912")
    return im


def gerar(T, ler):
    """{caminho: dados} das texturas e das janelas; T é o módulo tema_yakuza e ler dá o conteúdo atual do pacote."""
    arquivos = {}
    modelo = ler(r"surfaces\0zig\bag\botao_vermelho_fosco.tga")
    for janela, nomes in JANELAS.items():
        caminho = f"interfaces\\{janela}.xml"
        texto, enc, bom = T.decodificar_xml(ler(caminho))
        raiz = ET.fromstring(texto.lstrip("\ufeff"))
        if janela == "manage":
            fonte = raiz.find("./STILLIMAGEBUTTON[@Name='Btn_Create']/Text").get("FontName")
        for nome in nomes:
            ctl = raiz.find(f"./STILLIMAGEBUTTON[@Name='{nome}']")
            w, h = int(ctl.get("Width")), int(ctl.get("Height"))
            principal = nome == "Btn_Game"
            tipo = "entrar" if principal else "acao"
            imagens = {}
            for tag, estado in ESTADOS.items():
                rel = f"0zig\\entrada\\{tipo}_{w}x{h}_{estado}.tga"
                imagens[tag] = rel
                arquivos["surfaces\\" + rel] = T.gravar_tga(desenhar(w, h, principal, estado), modelo)
            texto = T.trocar_imagens_controle(texto, caminho, nome, imagens)
            if janela == "manage" and principal:
                texto = T.ajustar_texto_controle(texto, caminho, nome, {"FontName": fonte, "Bold": "true"})
            if janela == "manage2":
                texto = T.ajustar_texto_controle(texto, caminho, nome, {"FontSize": 11, "Bold": "true"})
        arquivos[caminho] = bom + texto.encode(enc)
    return arquivos
