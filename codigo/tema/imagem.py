"""Imagens: recorte e ajuste da arte ao tamanho do jogo, faixa do cupom, selo do clã, coberturas e gravação em TGA."""
import datetime
import hashlib
import io
import json
import os
import struct
import sys
from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import projeto as PJ
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from tema_config import SLOT, SLOTS, TEMA, abrir_imagem, aprovada, info_tga

FUNDO_BUILDS = r"surfaces\tc126\builds\fundo.tga"


def fundo_preto_builds(dados):
    """Painel preto compartilhado pelo editor, escolha e confirmação de builds."""
    mascara = abrir_imagem(dados).convert("RGBA").getchannel("A")
    painel = Image.new("RGBA", mascara.size, "black")
    painel.putalpha(mascara)
    return gravar_tga(painel, dados)


# ================================================================ imagem: ajustes

def cobrir(im, w, h):
    """Escala para cobrir w x h e recorta centralizado."""
    s = max(w / im.width, h / im.height)
    nw, nh = max(w, round(im.width * s)), max(h, round(im.height * s))
    im = im.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


def remover_chroma(im):
    """Remove fundo verde #00FF00 (o tema não usa verde) e tira o reflexo verde das bordas."""
    rgba = np.asarray(im.convert("RGBA")).astype(float)
    r, g, b = rgba[..., 0], rgba[..., 1], rgba[..., 2]
    verde = g - np.maximum(r, b)          # quão "verde" é o pixel
    alpha = np.clip(1 - (verde - 40) / 80, 0, 1)  # >120 = fundo, <40 = sujeito
    alpha = alpha * (rgba[..., 3] / 255)
    g2 = np.minimum(g, np.maximum(r, b))  # despill
    out = np.dstack([r, g2, b, alpha * 255]).astype("uint8")
    img = Image.fromarray(out, "RGBA")
    # limpa respingos isolados no alpha
    a = img.getchannel("A").filter(ImageFilter.MedianFilter(3))
    img.putalpha(a)
    return img


def remover_fundo_claro(im):
    """Alternativa (do trocar_logo_cla.py): remove fundo branco/cinza claro."""
    px = np.asarray(im.convert("RGBA")).astype(int)
    if (px[..., 3] < 250).any():
        return im.convert("RGBA")
    rgb = px[..., :3]
    sat = rgb.max(2) - rgb.min(2)
    bg = (sat < 28) & (rgb.min(2) > 150)
    mask = Image.fromarray(((~bg) * 255).astype("uint8")).filter(ImageFilter.MedianFilter(5))
    alpha = (np.asarray(mask) > 127) * 255
    return Image.fromarray(np.dstack([rgb, alpha]).astype("uint8"), "RGBA")


def recortar_sujeito(im):
    bbox = im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    if not bbox:
        raise ValueError("a arte ficou vazia depois de remover o fundo")
    return im.crop(bbox)


def reduzir_premultiplicado(im, size):
    """Redimensiona RGBA sem o fundo transparente 'vazar' nas bordas."""
    p = np.asarray(im.convert("RGBA")).astype(float)
    a = p[..., 3:] / 255
    pre = Image.fromarray(np.dstack([p[..., :3] * a, p[..., 3:]]).astype("uint8"), "RGBA")
    r = np.asarray(pre.resize(size, Image.LANCZOS)).astype(float)
    A = r[..., 3:] / 255
    rgb = np.where(A > 0, r[..., :3] / np.maximum(A, 1e-6), 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), r[..., 3:]]).astype("uint8"), "RGBA")


def conter_em(sujeito, w, h, alinhar="centro"):
    s = min(w / sujeito.width, h / sujeito.height)
    nw, nh = max(1, round(sujeito.width * s)), max(1, round(sujeito.height * s))
    pequeno = reduzir_premultiplicado(sujeito, (nw, nh))
    tela = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = h - nh if alinhar == "base" else (h - nh) // 2
    tela.alpha_composite(pequeno, ((w - nw) // 2, y))
    return tela


def cinza(im):
    rgb = ImageOps.grayscale(im.convert("RGB")).point(lambda v: int(40 + v * 0.6))
    out = Image.merge("RGBA", (rgb, rgb, rgb, im.getchannel("A")))
    return out


def brilho(im, fator, raio):
    """Halo vermelho em volta do ícone (animação do chi)."""
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(raio))
    a = a.point(lambda v: int(min(255, v * fator)))
    halo = Image.new("RGBA", im.size, (255, 40, 20, 0))
    halo.putalpha(a)
    halo.alpha_composite(im)
    return halo


def mascara_janela(orig, regiao):
    """Máscara da 'janela' de um quadro: pixels não neutros/escuros dentro da região,
    preenchidos linha a linha entre o primeiro e o último pixel da janela."""
    x0, y0, x1, y1 = regiao
    px = np.asarray(orig.convert("RGBA")).astype(int)
    rgb = px[..., :3]
    sat = rgb.max(2) - rgb.min(2)
    lum = rgb.mean(2)
    janela = ((sat > 30) | (lum > 110)) & (px[..., 3] > 200)
    m = np.zeros(janela.shape, bool)
    for y in range(y0, y1):
        xs = np.nonzero(janela[y, x0:x1])[0]
        if len(xs) >= 2:
            m[y, x0 + xs[0]:x0 + xs[-1] + 1] = True
    img = Image.fromarray((m * 255).astype("uint8")).filter(ImageFilter.MaxFilter(3))
    return img.filter(ImageFilter.GaussianBlur(0.8))


def preparar_fonte(arte, slot):
    """RGBA da arte aprovada, com fundo removido quando o slot é 'chroma'."""
    im = arte.convert("RGBA")
    if slot.get("fundo") == "chroma":
        im = remover_chroma(im)
    elif slot.get("fundo") == "claro":
        im = remover_fundo_claro(im)
    return im


def ajustar(arte, slot, alvo, original, base=None):
    """Devolve a imagem RGBA final no tamanho exato do alvo."""
    w, h = alvo["largura"], alvo["altura"]
    modo = alvo["ajuste"]
    if modo == "editar":  # a arte é só o emblema; a base é a textura original
        out = editar_original(original, alvo, arte, base)
        if out.size != (w, h):
            raise ValueError(f"tamanho final {out.size} diferente de {w}x{h}")
        return out
    fonte = preparar_fonte(arte, slot)
    if alvo.get("recorte"):  # [x0, y0, x1, y1] em fração da arte, aplicado antes do ajuste
        fx0, fy0, fx1, fy1 = alvo["recorte"]
        W0, H0 = fonte.size
        fonte = fonte.crop((round(fx0 * W0), round(fy0 * H0), round(fx1 * W0), round(fy1 * H0)))
    if modo == "cobrir":
        out = cobrir(fonte.convert("RGB"), w, h).convert("RGBA")
    elif modo == "mascara":
        out = cobrir(fonte, w, h)
        a = np.minimum(np.asarray(out.getchannel("A")), np.asarray(original.convert("RGBA").getchannel("A")))
        out.putalpha(Image.fromarray(a.astype("uint8")))
    elif modo == "conter":
        reg = alvo.get("regiao", "tudo")
        if reg == "auto":
            reg = original.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
        elif reg == "tudo":
            reg = (0, 0, w, h)
        rx0, ry0, rx1, ry1 = reg
        if alvo.get("cinza"):
            fonte = cinza(fonte)
        peca = conter_em(recortar_sujeito(fonte), rx1 - rx0, ry1 - ry0, alvo.get("alinhar", "centro"))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(peca, (rx0, ry0))
    elif modo == "quadros":
        n, margem = alvo["quadros"], alvo.get("margem", 4)
        lado = w  # quadros quadrados empilhados na vertical
        util = max(4, round((lado - 2 * margem) * alvo.get("escala_desenho", 1.0)))
        sujeito = recortar_sujeito(fonte)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for i in range(n):
            base = conter_em(sujeito, util, util)
            q = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
            q.alpha_composite(base, ((lado - util) // 2, (lado - util) // 2))
            fase = float(0.5 - 0.5 * np.cos(2 * np.pi * i / n))  # pulso do halo
            q = brilho(q, 1.0 + 1.5 * fase, 2 + 2 * fase)
            out.alpha_composite(q, (0, i * lado))
    elif modo == "janela":
        orig = original.convert("RGBA")
        m = mascara_janela(orig, alvo["regiao"])
        if alvo.get("fundo_preto"):  # a arte antiga da janela não aparece nas bordas suaves da máscara
            preto = Image.new("RGBA", orig.size, (0, 0, 0, 255))
            preto.putalpha(orig.getchannel("A"))
            orig = Image.composite(preto, orig, m.point(lambda v: 255 if v > 180 else 0))
        # encaixa a arte na área realmente visível da janela, não na região declarada
        x0, y0, x1, y1 = m.point(lambda v: 255 if v > 128 else 0).getbbox() or alvo["regiao"]
        pedaco = cobrir(fonte.convert("RGB"), x1 - x0, y1 - y0)
        camada = Image.new("RGB", (w, h))
        camada.paste(pedaco, (x0, y0))
        rgb = Image.composite(camada, orig.convert("RGB"), m)
        out = rgb.convert("RGBA")
        out.putalpha(orig.getchannel("A"))
    else:
        raise ValueError(f"ajuste desconhecido: {modo}")
    if out.size != (w, h):
        raise ValueError(f"tamanho final {out.size} diferente de {w}x{h}")
    if not alvo["alpha"]:
        out.putalpha(255)
    return out


# ================================================================ faixa do cupom

def aplicar_cupom(im, cfg=None):
    cfg = cfg or TEMA["cupom"]
    im = im.convert("RGBA")
    w, h = im.size
    fh = max(16, round(h * cfg["altura_rel"]))
    base_rel = cfg.get("base_rel_por_tamanho", {}).get(f"{w}x{h}", cfg["base_rel"])
    y1 = h - round(h * base_rel)
    y0 = y1 - fh
    linha = max(2, round(h * cfg["linha_px_rel"]))
    camada = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    d.rectangle((0, y0, w, y1), fill=tuple(cfg["cor_fundo"]) + (cfg["opacidade_fundo"],))
    d.rectangle((0, y0 - linha, w, y0 - 1), fill=tuple(cfg["cor_linha"]) + (255,))
    im = Image.alpha_composite(im, camada)
    d = ImageDraw.Draw(im)
    tam = round(fh * cfg["texto_rel"])
    try:
        fonte = ImageFont.truetype(cfg["fonte"], tam)
    except OSError:
        fonte = ImageFont.truetype("arialbd.ttf", tam)
    contorno = max(2, tam // 14)
    d.text((w / 2, (y0 + y1) / 2), cfg["texto"], font=fonte, anchor="mm",
           fill=tuple(cfg["cor_texto"]), stroke_width=contorno, stroke_fill=tuple(cfg["cor_contorno"]))
    return im


# ================================================================ selo do clã (mapas)

def _fonte_ttf(caminho_fonte, tam):
    try:
        return ImageFont.truetype(caminho_fonte, tam)
    except OSError:
        return ImageFont.truetype("arialbd.ttf", tam)


def desenhar_selo(emblema, escala=1.0, cfg=None):
    """Camada RGBA justa com o emblema à esquerda e as linhas de texto à direita (texto exato do tema.json)."""
    cfg = cfg or TEMA["selo"]
    ep = max(8, round(cfg["emblema_px"] * escala))
    esp = max(2, round(cfg["espaco_px"] * escala))
    cont_cor = tuple(cfg["cor_contorno"])
    # mede as linhas
    blocos = []
    for ln in cfg["linhas"]:
        if ln.get("traco"):
            blocos.append(("traco", ln, max(1, round(ln.get("espessura", 1) * escala)), 0))
            continue
        f = _fonte_ttf(ln["fonte"], max(6, round(ln["tamanho"] * escala)))
        sw = round(ln.get("contorno", 0) * max(escala, 0.5))
        x0, y0, x1, y1 = f.getbbox(ln["texto"], stroke_width=sw)
        blocos.append(("texto", ln, (f, sw, x0, y0, x1, y1), x1 - x0))
    larg_txt = max(b[3] for b in blocos)
    gap = max(1, round(3 * escala))
    alturas = [b[2] if b[0] == "traco" else (b[2][5] - b[2][3]) for b in blocos]
    alt_txt = sum(alturas) + gap * (len(blocos) - 1)
    W = ep + esp + larg_txt + 2
    H = max(ep, alt_txt) + 2
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    em = conter_em(recortar_sujeito(remover_chroma(emblema)), ep, ep)
    camada.alpha_composite(em, (0, (H - ep) // 2))
    d = ImageDraw.Draw(camada)
    x = ep + esp
    y = (H - alt_txt) // 2
    for (tipo, ln, info, larg), h in zip(blocos, alturas):
        if tipo == "traco":
            d.rectangle((x, y, x + larg_txt - 1, y + info - 1), fill=tuple(ln["cor"]) + (255,))
        else:
            f, sw, bx0, by0, _bx1, _by1 = info
            d.text((x - bx0, y - by0), ln["texto"], font=f, fill=tuple(ln["cor"]),
                   stroke_width=sw, stroke_fill=cont_cor)
        y += h + gap
    return camada


def cobrir_area(im, ret, fonte_img, cfg=None, transicao=None):
    """Cobre o retângulo com o mesmo trecho de uma textura irmã (sem logo), com o brilho ajustado
    pela vizinhança e transição suave só por FORA do retângulo (o núcleo fica 100% coberto)."""
    cfg = cfg or TEMA["selo"]
    t = cfg["transicao_px"] if transicao is None else transicao
    anel = cfg["anel_cor_px"]
    W, H = im.size
    x0, y0, x1, y1 = ret
    X0, Y0 = max(0, x0 - t), max(0, y0 - t)
    X1, Y1 = min(W, x1 + t, fonte_img.width), min(H, y1 + t, fonte_img.height)
    alvo = np.asarray(im.convert("RGB")).astype(float)
    fonte = np.asarray(fonte_img.convert("RGB")).astype(float)
    # ajuste de cor: média do anel em volta da área de transição (destino vs fonte)
    m_ext = np.zeros((H, W), bool)
    m_ext[max(0, Y0 - anel):min(H, Y1 + anel), max(0, X0 - anel):min(W, X1 + anel)] = True
    m_ext[Y0:Y1, X0:X1] = False
    m_ext[:, min(W, fonte.shape[1]):] = False
    m_ext[min(H, fonte.shape[0]):, :] = False
    hh, ww = min(H, fonte.shape[0]), min(W, fonte.shape[1])
    delta = (alvo[:hh, :ww][m_ext[:hh, :ww]].mean(0) - fonte[:hh, :ww][m_ext[:hh, :ww]].mean(0)) \
        if m_ext.any() else np.zeros(3)
    remendo = np.clip(fonte[Y0:Y1, X0:X1] + delta, 0, 255).astype("uint8")
    mascara = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mascara).rectangle((x0 - t // 2, y0 - t // 2, x1 + t // 2 - 1, y1 + t // 2 - 1), fill=255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(max(1, t / 3)))
    ImageDraw.Draw(mascara).rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)  # núcleo opaco
    limite = Image.new("L", (W, H), 0)
    ImageDraw.Draw(limite).rectangle((X0, Y0, X1 - 1, Y1 - 1), fill=255)
    mascara = Image.fromarray(np.minimum(np.asarray(mascara), np.asarray(limite)))  # nada muda fora da área
    camada = im.convert("RGB").copy()
    camada.paste(Image.fromarray(remendo, "RGB"), (X0, Y0))
    rgb = Image.composite(camada, im.convert("RGB"), mascara)
    out = rgb.convert("RGBA")
    out.putalpha(im.convert("RGBA").getchannel("A"))
    return out, (X0, Y0, X1, Y1)


PASTA_COBERTURAS = os.path.join(PJ.RECEITAS, "coberturas")


def _sha_recorte(im, recorte):
    return hashlib.sha256(im.convert("RGBA").crop(tuple(recorte)).tobytes()).hexdigest()


def fonte_cobertura_ia(original, cfg_ia, caminho_alvo, ret=None, faixa=24):
    """Textura do tamanho do original com a arte aprovada do slot de cobertura colada no recorte, ou None
    (com aviso) quando a arte não foi aprovada ou o recorte do servidor mudou desde a extração.
    Com ret, o brilho/cor do remendo é igualado ao do original numa faixa em volta de ret (dentro do recorte),
    onde a IA só repetiu o mapa: assim a borda da cobertura não aparece."""
    slot, recorte = cfg_ia["slot"], cfg_ia["recorte"]
    reg = os.path.join(PASTA_COBERTURAS, f"{slot}_origem.json")
    if not os.path.isfile(reg):
        print(f"  aviso: {caminho_alvo}: cobertura {slot} sem recorte extraído "
              f"(rode: python -m codigo.tema.tema_yakuza mapas recorte-cobertura {slot}); logo não coberto")
        return None
    with open(reg, encoding="utf-8") as f:
        esperado = json.load(f)["alvos"].get(caminho_alvo.lower())
    if esperado != _sha_recorte(original, recorte):
        print(f"  aviso: {caminho_alvo}: o mapa do servidor mudou no recorte da cobertura {slot}; extraia o recorte, "
              "gere e aprove a cobertura de novo. Logo não coberto")
        return None
    arte = arte_do_slot(SLOT[slot]) if slot in SLOT else None
    if not arte:
        print(f"  aviso: {caminho_alvo}: cobertura {slot} sem arte aprovada; logo não coberto (pendente)")
        return None
    x0, y0, x1, y1 = recorte
    remendo = Image.open(arte).convert("RGBA").resize((x1 - x0, y1 - y0), Image.LANCZOS)
    if ret is not None:
        o = np.asarray(original.convert("RGB").crop(tuple(recorte))).astype(float)
        r = np.asarray(remendo.convert("RGB")).astype(float)
        banda = np.zeros(o.shape[:2], bool)
        a0, b0, a1, b1 = ret[0] - x0, ret[1] - y0, ret[2] - x0, ret[3] - y0
        banda[max(0, b0 - faixa):b1 + faixa, max(0, a0 - faixa):a1 + faixa] = True
        banda[max(0, b0):b1, max(0, a0):a1] = False
        if banda.any():
            delta = o[banda].mean(0) - r[banda].mean(0)
            r = np.clip(r + delta, 0, 255).astype("uint8")
            remendo = Image.fromarray(r, "RGB").convert("RGBA")
    cheia = original.convert("RGBA").copy()
    cheia.paste(remendo, (x0, y0))
    return cheia


def coberturas_ia():
    """{slot: [(caminho do alvo, recorte)]} das coberturas por IA declaradas nos alvos 'editar'."""
    res = {}
    for s in SLOTS:
        for a in s["alvos"]:
            for c in a.get("cobrir", []):
                if "ia" in c:
                    res.setdefault(c["ia"]["slot"], []).append((a["caminho"], c["ia"]["recorte"]))
    return res


def extrair_recorte_cobertura(slot, origem):
    """Salva o recorte do mapa do servidor (ampliado ao tamanho de geração) como referência da cobertura
    e registra o hash do recorte de cada alvo. A origem só é lida."""
    alvos = coberturas_ia().get(slot)
    if not alvos:
        sys.exit(f"Nenhum alvo usa a cobertura '{slot}' no slots.json")
    os.makedirs(PASTA_COBERTURAS, exist_ok=True)
    w, h = (int(v) for v in SLOT[slot]["tamanho_geracao"].split("x"))
    hashes = {}
    with Pck(os.path.join(origem, "surfaces.pck")) as srv:
        for i, (cam, recorte) in enumerate(alvos):
            im = abrir_imagem(srv.read_name(cam)).convert("RGBA")
            hashes[cam.lower()] = _sha_recorte(im, recorte)
            if i == 0:
                ref = im.crop(tuple(recorte)).convert("RGB").resize((w, h), Image.LANCZOS)
                os.makedirs(PJ.COBERTURAS, exist_ok=True)
                ref.save(os.path.join(PJ.COBERTURAS, f"{slot}_origem.png"))
    with open(os.path.join(PASTA_COBERTURAS, f"{slot}_origem.json"), "w", encoding="utf-8") as f:
        json.dump({"slot": slot, "origem": origem, "alvos": hashes,
                   "extraido_em": datetime.datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False, indent=1)
    print(f"Recorte de {slot}: mapas\\coberturas\\{slot}_origem.png ({len(hashes)} alvo(s))")


def editar_original(original, alvo, emblema, base):
    """Modo 'editar': parte da textura original, cobre os retângulos e desenha o selo.
    Confere que nada fora das áreas editadas mudou."""
    im = original.convert("RGBA")
    areas = []
    for c in alvo.get("cobrir", []):
        if "ia" in c:
            fonte_img = fonte_cobertura_ia(original, c["ia"], alvo["caminho"], c["ret"])
            if fonte_img is None:
                continue
        else:
            # "fonte_pacote": "base" lê a textura irmã do pacote base, não da mescla com o servidor
            pk = base.base if c.get("fonte_pacote") == "base" and hasattr(base, "base") else base
            fonte_img = abrir_imagem(pk.read_name(c["fonte"])).convert("RGBA")
        im, area = cobrir_area(im, c["ret"], fonte_img, transicao=c.get("transicao"))
        areas.append(area)
    if alvo.get("selo"):
        s = alvo["selo"]
        camada = desenhar_selo(emblema, s.get("escala", 1.0))
        cx, cy = s["centro"]
        px, py = round(cx - camada.width / 2), round(cy - camada.height / 2)
        if px < 0 or py < 0 or px + camada.width > im.width or py + camada.height > im.height:
            raise ValueError(f"{alvo['caminho']}: selo sai da imagem")
        im.alpha_composite(camada, (px, py))
        areas.append((px, py, px + camada.width, py + camada.height))
    # "mapa intacto": fora das áreas, pixels idênticos ao original
    fora = np.ones((im.height, im.width), bool)
    for (a0, b0, a1, b1) in areas:
        fora[b0:b1, a0:a1] = False
    if not np.array_equal(np.asarray(im)[fora], np.asarray(original.convert("RGBA"))[fora]):
        raise ValueError(f"{alvo['caminho']}: pixels fora das áreas editadas mudaram")
    return im


# ================================================================ gravação

def gravar_tga(im, original_data):
    """TGA sem RLE com a mesma profundidade (24/32 bits) e origem do original."""
    _tipo, bpp, topo = info_tga(original_data)
    w, h = im.size
    if bpp == 32:
        raw_mode, desc = "BGRA", 8
        im = im.convert("RGBA")
    else:
        raw_mode, desc, bpp = "BGR", 0, 24
        im = im.convert("RGB")
    if not topo:
        im = im.transpose(Image.FLIP_TOP_BOTTOM)
    desc |= 0x20 if topo else 0
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, bpp, desc)
    return head + im.tobytes("raw", raw_mode)


def gravar(im, alvo, original_data):
    fmt = alvo["formato"]
    buf = io.BytesIO()
    if fmt == "jpg":
        im.convert("RGB").save(buf, "JPEG", quality=TEMA["jpg_qualidade"], optimize=True)
        return buf.getvalue()
    if fmt == "tga":
        return gravar_tga(im, original_data)
    if fmt == "png":
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue()
    if fmt == "dds":
        w, h = im.size
        head = bytearray(128)
        head[:4] = b"DDS "
        struct.pack_into("<IIIIIII", head, 4, 124, 0x100F, h, w, w * 4, 0, 1)
        struct.pack_into("<IIIIIIII", head, 76, 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
        struct.pack_into("<I", head, 108, 0x1000)
        return bytes(head) + im.convert("RGBA").tobytes("raw", "BGRA")
    raise ValueError(f"formato não suportado: {fmt}")


def montar_alvos(slot, arte, base):
    """{caminho_minúsculo: bytes} e {caminho: imagem RGBA} de todos os alvos do slot."""
    dados, imagens = {}, {}
    for alvo in slot["alvos"]:
        orig_data = base.read_name(alvo["caminho"])
        original = abrir_imagem(orig_data)
        im = ajustar(arte, slot, alvo, original, base)
        if slot.get("cupom"):
            im = aplicar_cupom(im)
        dados[alvo["caminho"].lower()] = gravar(im, alvo, orig_data)
        imagens[alvo["caminho"]] = im
    return dados, imagens


def arte_do_slot(s):
    """Caminho da arte aprovada usada pelo slot ('arte_de' permite repetir a arte de outro slot)."""
    return aprovada(s.get("arte_de", s["id"]))
