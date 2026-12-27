"""Textos em português desenhados em imagens do jogo e a lista de nomes do leilão.

O que escrever fica em conteudo\\traducoes\\janelas.json, em 'imagens': a entrada com 'escrita' é desenhada na montagem.
    escrita: texto, letra (tamanho máximo; diminui até caber), cor, e um destes fundos:
        area [x0, y0, x1, y1]   cobre o texto do servidor nessa área da imagem dele e escreve no lugar; fundo = as cores
                                de cima e de baixo do degradê que cobre
        copia arquivo           sem texto: usa outra imagem do servidor, no tamanho desta
        tela [largura, altura]  fundo transparente, letra com contorno preto, como os avisos de combate
"""
import io

from PIL import Image, ImageChops, ImageDraw, ImageFont

LEILAO = "surfaces\\ingame\\auctionid.txt"


def _apagar(im, area, fundo):
    """Cobre a área com o degradê da própria plaquinha."""
    x0, y0, x1, y1 = area
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - 1 - y0)
        im.paste(tuple(round(a * (1 - t) + b * t) for a, b in zip(*fundo)) + (255,), (x0, y, x1, y + 1))


def desenhar(escrita, original=None):
    """Imagem RGBA com o texto. ValueError se ele não couber nem na menor letra."""
    if escrita.get("area"):
        im, area = original.convert("RGBA"), tuple(escrita["area"])
        _apagar(im, area, escrita["fundo"])
        contorno = 1 if escrita.get("contorno") else 0
    else:
        im = Image.new("RGBA", tuple(escrita["tela"]), (0, 0, 0, 0))
        area, contorno = (0, 0, *im.size), 1
    larg, alt = area[2] - area[0], area[3] - area[1]
    for tamanho in range(escrita["letra"], 6, -1):
        f = ImageFont.truetype(escrita.get("fonte", "arialbd.ttf"), tamanho)
        x0, y0, x1, y1 = f.getbbox(escrita["texto"], stroke_width=contorno)
        if x1 - x0 <= larg and y1 - y0 <= alt:
            break
    else:
        raise ValueError(f"o texto {escrita['texto']!r} não cabe em {larg}x{alt}")
    camada = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(camada).text((area[0] + (larg - x1 + x0) // 2 - x0, area[1] + (alt - y1 + y0) // 2 - y0), escrita["texto"], font=f,
                                fill=tuple(escrita["cor"]) + (255,), stroke_width=contorno, stroke_fill=(0, 0, 0, 255))
    alfa = im.getchannel("A")
    im.alpha_composite(camada)
    if escrita.get("area"):
        im.putalpha(ImageChops.lighter(alfa, camada.getchannel("A")))
    return im


def _linhas(dados):
    return [x.split("\t", 2) for x in dados.decode("utf-16").splitlines() if x.count("\t") >= 2]


def lista_do_leilao(servidor, tema):
    """A lista do servidor, inteira e na ordem dele, com o nome em português de cada item que o tema já tem."""
    nossos = {x[0]: x[2] for x in _linhas(tema)}
    linhas = _linhas(servidor)
    texto = "\n".join("\t".join((i, j, nossos.get(i, nome))) for i, j, nome in linhas)
    return b"\xff\xfe" + texto.encode("utf-16-le"), sum(i not in nossos for i, _j, _n in linhas)


def aplicar(surf, servidor, registro, abrir_imagem, gravar_tga):
    """Desenha as imagens do registro e completa a lista do leilão. Devolve quantas imagens."""
    n = 0
    for i in registro.get("imagens", []):
        if not i.get("escrita") or i.get("decisao"):
            continue
        escrita = i["escrita"]
        original = None if escrita.get("tela") else abrir_imagem(servidor.read_name(i["arquivo"])).convert("RGBA")
        if escrita.get("copia"):
            outra = abrir_imagem(servidor.read_name(escrita["copia"])).convert("RGBA")
            im = Image.new("RGBA", original.size, (0, 0, 0, 0))
            im.paste(outra, ((im.width - outra.width) // 2, (im.height - outra.height) // 2))
        else:
            im = desenhar(escrita, original)
        if i["arquivo"].endswith(".png"):
            b = io.BytesIO()
            im.save(b, "PNG")
            dados = b.getvalue()
        else:
            dados = gravar_tga(im, servidor.read_name(i["arquivo"]))
        surf.definir(i["arquivo"], dados)
        n += 1
    if servidor.find(LEILAO) is not None and surf.find(LEILAO) is not None:
        dados, sem = lista_do_leilao(servidor.read_name(LEILAO), surf.read_name(LEILAO))
        surf.definir(LEILAO, dados)
        print(f"  lista do leilão: {len(_linhas(dados))} nomes, {sem} ainda só em inglês")
    return n
