"""O que o jogador recebe sem escolher nada e é desenhado por cima das janelas: os botões de identificação e seleção de
personagem e o visual padrão (PADRAO: fundos dos painéis, imagem do grupo e imagem do HP e MP). A montagem grava tudo
nos pacotes, de onde saem os arquivos avulsos e o instalador. As outras opções (visual.py) usam as texturas guardadas
em visual_base, de antes desta camada.

As funções recebem o módulo tema_yakuza (T) em vez de importá-lo, porque a montagem roda como programa principal.
"""
import hashlib
import os
import shutil

from PIL import Image

import botoes_entrada
import projeto as PJ

GRUPO_XML = "interfaces\\teammain.xml"
GRUPO_FRAME = "surfaces\\0zig\\grupo\\layout_grupo_titulo.tga"
GRUPO_CABECALHO = 24  # início da arte em texturas_derivadas do tema
GRUPO_RESPIRO = {"torii": 0, "katanas": 6, "dragao": 4, "nenhuma": 3}
# painel de slots_visual.json -> estilo que já vem nos pacotes. "original" é o que o tema desenha antes desta camada.
PADRAO = {"equipe_fundo": "tinta", "inventario": "tinta", "personagem": "tinta", "cla": "tinta",
          "habilidades": "original",  # a textura só é usada pela janela newskill_main, que o cliente não abre
          "grupo_mascote": "dragao", "quadro_alvo": "yakuza", "icone_chi": "original"}
GRUPO_PADRAO = PADRAO["grupo_mascote"]
# texturas anteriores à camada, guardadas com a montagem e com a versão publicada
PASTA_BASE = "visual_base"


def guardada(caminho):
    """Arquivo, dentro da montagem ou da versão, da textura de antes da camada."""
    return os.path.join(PASTA_BASE, caminho.rsplit("\\", 1)[1].lower())


ARTE_GRUPO = guardada(GRUPO_FRAME)


def grupo_montado(T, estilo, arte_do_estilo, frame, xml):
    """{caminho: dados} da janela de grupo no estilo pedido, a partir da arte anterior à camada (frame). Conserva o
    cabeçalho do Torii e a linha de controles que inclui o microfone do servidor."""
    modelo = T.abrir_imagem(frame).convert("RGBA")
    texto, enc, bom = T.decodificar_xml(xml)
    if GRUPO_FRAME.split("\\", 1)[1] not in texto.lower():
        raise SystemExit("Confira o FrameImage de Edit_01 em teammain.xml antes de montar o grupo.")
    y = GRUPO_CABECALHO + GRUPO_RESPIRO[estilo]
    arte = None
    if estilo == "torii":
        arte = modelo.crop((0, y, modelo.width, modelo.height))
    elif estilo != "nenhuma":
        arte = T.abrir_imagem(arte_do_estilo).convert("RGBA")
        caixa = arte.getchannel("A").getbbox()
        if not caixa:
            raise SystemExit(f"Imagem vazia do grupo: {estilo}")
        arte = arte.crop(caixa)
        arte.thumbnail((modelo.width, modelo.height - y), Image.LANCZOS)
    bases = {"torii": (5, 6), "dragao": (21, 6), "katanas": (15, 6)}
    if estilo in bases:
        antes, depois = bases[estilo]
        corte = arte.height - antes
        base = arte.crop((0, corte, arte.width, arte.height))
        figura = arte.crop((0, 0, arte.width, corte))
        if estilo == "torii":
            # Encurtar os pilares mantendo o telhado, os pés e a largura do portal.
            figura = Image.new("RGBA", (arte.width, corte - 12))
            figura.paste(arte.crop((0, 0, arte.width, 44)))
            figura.paste(arte.crop((0, 44, arte.width, 80)).resize((arte.width, 24), Image.LANCZOS), (0, 44))
            figura.paste(arte.crop((0, 80, arte.width, corte)), (0, 68))
            corte = figura.height
        ajustada = Image.new("RGBA", (arte.width, corte + depois))
        ajustada.paste(figura)
        ajustada.paste(base.resize((arte.width, depois), Image.LANCZOS), (0, corte))
        # A base do portal já tem margens transparentes. Suavizar dentro da largura visível.
        alfa = ajustada.getchannel("A")
        margem, faixa = (base.getchannel("A").getbbox()[0] - 1, 22) if estilo == "torii" else (12, 28)
        for linha in range(corte - 4, ajustada.height):
            inicio = margem + max(0, linha - corte)
            for x in range(arte.width):
                t = min(1, max(0, (min(x, arte.width - 1 - x) - inicio) / faixa))
                a = alfa.getpixel((x, linha))
                alfa.putpixel((x, linha), round(a * t * t * (3 - 2 * t)))
        ajustada.putalpha(alfa)
        arte = ajustada
    altura = y + (arte.height if arte else 0)
    tela = Image.new("RGBA", (modelo.width, altura))
    tela.paste(modelo.crop((0, 0, modelo.width, GRUPO_CABECALHO)), (-5, 0))
    if arte:
        tela.paste(arte, ((modelo.width - arte.width) // 2, y))
    # Só muda o fim da janela, onde começa a lista dos jogadores.
    for nome, h in (("Win_TeamMain", altura + 1), ("Edit_01", altura)):
        texto, n = T.ajustar_controle(texto, nome, {"Height": h})
        if n != 1:
            raise SystemExit(f"{GRUPO_XML}: esperado um controle {nome}, encontrados {n}.")
    return {GRUPO_FRAME: T.gravar_tga(tela, frame), GRUPO_XML: bom + texto.encode(enc)}


OPCOES = os.path.join(PJ.ARTE, "opcoes")  # artes aprovadas das opções (no repositório)


def arte_aprovada(T, info):
    """Arte aprovada da opção, de arte\\opcoes; se ela acabou de ser aprovada e só existe nas variantes geradas,
    é copiada para arte\\opcoes depois de conferido o SHA-256."""
    nome = f"{info['slot']}_v{info['versao']}"
    p = os.path.join(OPCOES, nome + ".png")
    if not os.path.isfile(p):
        g = os.path.join(T.GERADA, nome + ".png")
        if not os.path.isfile(g):
            raise SystemExit(f"Falta a arte aprovada {nome}.png em {OPCOES}. Nada foi gerado.")
        with open(g, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != info["sha256"]:
                raise SystemExit(f"{g} mudou depois da aprovação (SHA-256 diferente). Nada foi gerado.")
        os.makedirs(OPCOES, exist_ok=True)
        for ext in (".png", ".json"):
            if os.path.isfile(os.path.join(T.GERADA, nome + ext)):
                shutil.copy2(os.path.join(T.GERADA, nome + ext), os.path.join(OPCOES, nome + ext))
    with open(p, "rb") as f:
        dados = f.read()
    if hashlib.sha256(dados).hexdigest() != info["sha256"]:
        raise SystemExit(f"{p} mudou depois da aprovação (SHA-256 diferente). Nada foi gerado.")
    im = Image.open(p)
    im.load()
    return ajustar_arte(im, info)


def base_na_viga(T, dados, alvo, orig):
    """A última linha larga (pelo menos metade da largura desenhada) é a viga: o que fica abaixo dela é cortado e a
    imagem desce até a viga encostar na base da textura."""
    im = T.abrir_imagem(dados).convert("RGBA")
    a = im.getchannel("A").point(lambda v: 255 if v > 20 else 0)
    x0, _y0, x1, _y1 = a.getbbox()
    larg = [sum(1 for x in range(im.width) if a.getpixel((x, y))) for y in range(im.height)]
    viga = max(y for y in range(im.height) if larg[y] >= (x1 - x0) / 2)
    novo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    novo.paste(im.crop((0, 0, im.width, viga + 1)), (0, im.height - viga - 1))
    return T.gravar(novo, alvo, orig)


def ajustar_arte(im, info):
    """Ajustes por código pedidos em 'aprovadas' (clarear, afastar); sem eles, a arte como foi aprovada."""
    if "clarear" in info:
        gama, ganho = info["clarear"]
        lut = [min(255, int(round(255 * ((i / 255) ** gama) * ganho))) for i in range(256)]
        modo = im.mode
        rgb = im.convert("RGB")
        novo = Image.merge("RGB", [c.point(lut) for c in rgb.split()])
        if modo == "RGBA":
            novo = novo.convert("RGBA")
            novo.putalpha(im.getchannel("A"))
        im = novo
    if "niveis" in info:
        preto, branco, gama = info["niveis"]
        lut = [min(255, max(0, int(round(255 * (max(0, i - preto) / (branco - preto)) ** gama)))) for i in range(256)]
        modo = im.mode
        novo = Image.merge("RGB", [c.point(lut) for c in im.convert("RGB").split()])
        if modo == "RGBA":
            novo = novo.convert("RGBA")
            novo.putalpha(im.getchannel("A"))
        im = novo
    if "afastar" in info:
        zoom, cx, cy = (list(info["afastar"]) + [0.5])[:3]
        rgb = im.convert("RGB")
        tela = Image.new("RGB", (int(rgb.width * zoom), int(rgb.height * zoom)), (0, 0, 0))
        tela.paste(rgb, (int(tela.width * cx - rgb.width / 2), int(tela.height * cy - rgb.height / 2)))
        im = tela
    return im


def estilo_montado(T, info, base):
    """{caminho: dados} das texturas de um estilo aprovado (slots_visual.json), sobre a base do tema."""
    slot = T.SLOT[info["slot"]]
    dados, _imgs = T.montar_alvos(slot, arte_aprovada(T, info), base)
    if info.get("base_na_viga"):
        alvo = slot["alvos"][0]
        c = alvo["caminho"].lower()
        dados[c] = base_na_viga(T, dados[c], alvo, base.read_name(alvo["caminho"]))
    return dados


def aplicar(T, inter, surf, base):
    """Grava a camada nos pacotes em montagem (mesclas de interfaces.pck e surfaces.pck) e devolve {caminho: dados}
    das texturas de antes dela, para as outras opções."""
    def pacote(caminho):
        return surf if caminho.lower().startswith("surfaces\\") else inter

    def ler(caminho):
        return pacote(caminho).read_name(caminho)

    aprovadas = T.carregar_json("slots_visual.json")["aprovadas"]
    frame = ler(GRUPO_FRAME)
    antes = {GRUPO_FRAME: frame}
    novos = botoes_entrada.gerar(T, ler)
    for painel, estilo in PADRAO.items():
        if estilo == "original" or painel == "grupo_mascote":
            continue
        for caminho, dados in estilo_montado(T, aprovadas[painel][estilo], base).items():
            antes[caminho] = ler(caminho)
            novos[caminho] = dados
    arte = next(iter(estilo_montado(T, aprovadas["grupo_mascote"][GRUPO_PADRAO], base).values()))
    novos.update(grupo_montado(T, GRUPO_PADRAO, arte, frame, ler(GRUPO_XML)))
    for caminho, dados in novos.items():
        pacote(caminho).definir(caminho, dados)
    return antes


def gravar_base(saida, antes):
    """Regrava saida\\visual_base com as texturas de antes da camada (sem a camada, a pasta não existe)."""
    pasta = os.path.join(saida, PASTA_BASE)
    if os.path.isdir(pasta):
        shutil.rmtree(pasta)
    if not antes:
        return
    os.makedirs(pasta)
    for caminho, dados in antes.items():
        with open(os.path.join(saida, guardada(caminho)), "wb") as f:
            f.write(dados)
