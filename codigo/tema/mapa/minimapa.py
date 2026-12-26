"""Minimapa: letras de direção, tamanhos das opções do instalador e o aviso de carta."""
import os
import re
import struct
from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from tema_config import SAIDA, TEMA, abrir_imagem, info_tga, pasta_versao
from imagem import _fonte_ttf, gravar_tga
from layouts_texto import ATRIBUTOS_AJUSTAVEIS, _abertura_controle, ajustar_controle, decodificar_xml

# ================================================================ letras de direção do minimapa

class ErroDirecoes(ValueError):
    pass


def _fonte_direcoes(cfg, px):
    for nome in cfg.get("fontes", []):
        try:
            return ImageFont.truetype(nome, px)
        except OSError:
            continue
    raise ErroDirecoes(f"nenhuma das fontes {cfg.get('fontes')} foi encontrada")


def _cor_valida(c):
    return isinstance(c, list) and len(c) == 3 and all(isinstance(v, int) and not isinstance(v, bool)
                                                      and 0 <= v <= 255 for v in c)


def desenhar_direcoes(cfg, variante=None):
    """Textura RGBA das letras de direção (fundo transparente), sempre igual para a mesma configuração.
    Aborta (ErroDirecoes) se a configuração for inválida ou se alguma letra não couber na textura."""
    nome = variante or cfg.get("variante_ativa")
    var = cfg.get("variantes", {}).get(nome)
    if not var:
        raise ErroDirecoes(f"variante '{nome}' não existe em direcoes_minimapa.variantes")
    erros = []
    for campo in ("largura", "altura", "raio", "fonte_px"):
        v = var.get(campo)
        if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
            erros.append(f"{campo}={v!r} precisa ser inteiro positivo")
    cp = var.get("contorno_px", 1)
    if isinstance(cp, bool) or not isinstance(cp, int) or cp < 0:
        erros.append(f"contorno_px={cp!r} precisa ser inteiro >= 0")
    for campo in ("cor", "contorno"):
        if not _cor_valida(cfg.get(campo)):
            erros.append(f"{campo}={cfg.get(campo)!r} precisa ser [r, g, b] de 0 a 255")
    letras = cfg.get("letras", {})
    if sorted(letras) != ["L", "N", "O", "S"]:
        erros.append(f"letras precisa ter N, S, L e O (tem {sorted(letras)})")
    if erros:
        raise ErroDirecoes(f"variante {nome}: " + "; ".join(erros))
    w, h = var["largura"], var["altura"]
    fonte = _fonte_direcoes(cfg, var["fonte_px"])
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2, h / 2
    for letra, (dx, dy) in sorted(letras.items()):
        pos = (cx + dx * var["raio"], cy + dy * var["raio"])
        x0, y0, x1, y1 = d.textbbox(pos, letra, font=fonte, anchor="mm", stroke_width=cp)
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            raise ErroDirecoes(f"variante {nome}: a letra {letra} não cabe na textura {w}x{h} "
                               f"(caixa {x0},{y0}-{x1},{y1}); reduza o raio ou a fonte")
        d.text(pos, letra, font=fonte, anchor="mm", fill=tuple(cfg["cor"]) + (255,),
               stroke_width=cp, stroke_fill=tuple(cfg["contorno"]) + (255,))
    return im


def montar_direcoes(base):
    """(caminho_minúsculo, bytes, imagem) da textura das direções, no formato do original; None sem configuração."""
    cfg = TEMA.get("direcoes_minimapa")
    if not cfg:
        return None
    caminho_arq = cfg["arquivo"].lower()
    orig = base.read_name(caminho_arq)
    _tipo, bpp, _topo = info_tga(orig)
    if bpp != 32:
        raise ErroDirecoes(f"{cfg['arquivo']}: o original tem {bpp} bits; esperado 32 (com alpha)")
    im = desenhar_direcoes(cfg)
    dados = gravar_tga(im, orig)
    relida = abrir_imagem(dados).convert("RGBA")
    if relida.size != im.size or relida.tobytes() != im.tobytes():
        raise ErroDirecoes(f"{cfg['arquivo']}: a textura gravada não relê igual")
    return caminho_arq, dados, im


# ================================================================ tamanhos do minimapa (instalador)

def _atributo(tag, nome):
    m = re.search(r'(?<![A-Za-z])' + nome + r'="(-?\d+)"', tag)
    return int(m.group(1)) if m else None


def _tag_controle(texto, controle, onde):
    achados = list(_abertura_controle(controle).finditer(texto))
    if len(achados) != 1:
        raise ErroDirecoes(f"{onde}: o controle {controle} "
                           f"{'não existe' if not achados else f'aparece {len(achados)} vezes'} no minimapa do tema")
    return achados[0].group(0)


def _centro(texto, controle, onde):
    tag = _tag_controle(texto, controle, onde)
    x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
    if None in (x, y, w, h):
        raise ErroDirecoes(f"{onde}: o controle {controle} não tem posição e tamanho")
    return x + w / 2, y + h / 2, w, h


def conferir_letras_no_circulo(im, letras, onde):
    """Cada letra inteira dentro do círculo inscrito na textura (o radar redondo)."""
    w, h = im.size
    alfa = np.asarray(im.convert("RGBA"))[:, :, 3]
    ys, xs = np.nonzero(alfa)
    dist = np.hypot(xs + 0.5 - w / 2, ys + 0.5 - h / 2)
    fora = dist > min(w, h) / 2
    for x, y in zip(xs[fora], ys[fora]):
        dx, dy = x + 0.5 - w / 2, y + 0.5 - h / 2
        letra = max(letras, key=lambda k: letras[k][0] * dx + letras[k][1] * dy)
        raise ErroDirecoes(f"{onde}: a letra {letra} sai do círculo do radar ({w}x{h}); reduza o raio ou a fonte")


def mapa_do_tamanho(dados, nome, cfg=None):
    """map.xml (bytes) do tamanho, derivado do map.xml do tema. Aborta (ErroDirecoes) sem gravar nada."""
    cfg = cfg or TEMA["minimapa_tamanhos"]
    tam = cfg["tamanhos"][nome]
    onde = f"minimapa {nome}"
    texto, enc, bom = decodificar_xml(dados)
    original = texto
    ajustes = {c: dict(a) for c, a in tam.get("ajustar_controles", {}).items()}
    for d in tam.get("deslocar_controles", []):
        for c in d["controles"]:
            if c in ajustes:
                raise ErroDirecoes(f"{onde}: o controle {c} está em mais de um ajuste")
            tag = _tag_controle(original, c, onde)
            x, y = _atributo(tag, "x") or 0, _atributo(tag, "y") or 0
            ajustes[c] = {k: v for k, v, muda in (("x", x + d["dx"], d["dx"]), ("y", y + d["dy"], d["dy"])) if muda}
    for c, attrs in ajustes.items():
        _tag_controle(texto, c, onde)
        for a, v in attrs.items():
            if a not in ATRIBUTOS_AJUSTAVEIS or isinstance(v, bool) or not isinstance(v, int):
                raise ErroDirecoes(f"{onde}: o controle {c} pede {a}={v!r}, que não é um ajuste válido")
        texto, _n = ajustar_controle(texto, c, attrs)
        tag = _tag_controle(texto, c, onde)
        for a, v in attrs.items():
            if _atributo(tag, a) != v:
                raise ErroDirecoes(f"{onde}: o controle {c} não ficou com {a}={v}")
    texto = _imagem_aviso_carta(texto, cfg, nome, onde)
    cx, cy, w, h = _centro(texto, cfg["radar"], onde)
    for c in cfg["centrados"]:
        x2, y2, _w, _h = _centro(texto, c, onde)
        if (x2, y2) != (cx, cy):
            raise ErroDirecoes(f"{onde}: o controle {c} tem o centro em {x2:g},{y2:g}, e o radar em {cx:g},{cy:g}")
    conferir_aviso_carta(texto, cfg, onde)
    var = TEMA["direcoes_minimapa"]["variantes"].get(tam["letras"])
    if not var or (var["largura"], var["altura"]) != (w, h):
        raise ErroDirecoes(f"{onde}: a textura das letras ({tam['letras']}) não tem o tamanho do radar ({w}x{h})")
    novo = bom + texto.encode(enc)
    if decodificar_xml(novo) != (texto, enc, bom):
        raise ErroDirecoes(f"{onde}: o XML ajustado não relê igual")
    return novo


def _imagem_aviso_carta(texto, cfg, nome, onde):
    """Põe no aviso de carta a imagem do tamanho (aviso_carta.imagens[nome]), se houver."""
    ac = cfg.get("aviso_carta") or {}
    arq = (ac.get("imagens") or {}).get(nome)
    if not arq:
        return texto
    pad = re.compile(r'(<(\w+)\s+Name="' + re.escape(ac["controle"]) + r'"[^>]*>.*?<CheckedImage\s+FileName=")'
                     r'[^"]*(".*?</\2\s*>)', re.S)
    if len(pad.findall(texto)) != 1:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) não tem exatamente uma CheckedImage")
    return pad.sub(lambda m: m.group(1) + arq + m.group(3), texto)


def retangulos_envelope(texto, cfg, onde):
    """[(modo, x, y, largura, altura)] do envelope em cada ponto em que o jogo põe o aviso de carta.

    O jogo ignora o x/y do layout e usa um ponto por modo do minimapa (aviso_carta.pontos_jogo; o primeiro é o do modo
    inicial). O envelope fica no canto inferior direito da imagem, que tem o tamanho do controle."""
    ac = cfg["aviso_carta"]
    tag = _tag_controle(texto, ac["controle"], onde)
    x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
    if None in (x, y, w, h) or not w or not h:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) precisa de x, y, Width e Height")
    pontos = ac["pontos_jogo"]
    if [x, y] != next(iter(pontos.values())):
        raise ErroDirecoes(f"{onde}: o aviso de carta está em {x},{y}, mas o jogo o desenha em "
                           f"{' ou '.join(f'{a},{b}' for a, b in pontos.values())} (ignora o x/y do layout); "
                           "mude Width/Height e a imagem, não a posição")
    ew, eh = ac["envelope"]
    if w < ew or h < eh:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({w}x{h}) é menor que o envelope ({ew}x{eh})")
    return [(modo, px + w - ew, py + h - eh, ew, eh) for modo, (px, py) in pontos.items()]


def pontos_do_aviso_no_exe(exe):
    """Os pontos em que o ElementClient.exe (bytes) põe o Chk_Mail, na ordem do código.

    Cada ponto é o par `push y; push x; call [eax+68h]` (SetPos) logo depois do uso do nome do controle."""
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    secoes, opcional = struct.unpack_from("<H", exe, pe + 6)[0], struct.unpack_from("<H", exe, pe + 20)[0]
    base, nome = struct.unpack_from("<I", exe, pe + 52)[0], exe.find(b"\0Chk_Mail\0") + 1
    va = None
    for s in range(secoes):
        _vt, rva, tam, ini = struct.unpack_from("<IIII", exe, pe + 24 + opcional + 40 * s + 8)
        if nome and ini <= nome < ini + tam:
            va = base + rva + nome - ini
    pontos = []
    if va is not None:
        for uso in re.finditer(re.escape(b"\xba" + struct.pack("<I", va)), exe):
            m = re.search(rb"\x68(....)\x68(....)\xff\x50\x68", exe[uso.end():uso.end() + 130], re.S)
            if m:
                pontos.append([struct.unpack("<i", m[2])[0], struct.unpack("<i", m[1])[0]])
    return pontos


def _retangulos_visiveis(texto):
    """{controle: (x, y, w, h)} dos controles com posição dentro do minimapa (440x440)."""
    r = {}
    for m in re.finditer(r'<(\w+)\s+Name="([^"]+)"[^>]*?/?>', texto):
        tag = m.group(0)
        x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
        if x is None or y is None or not (0 <= x < 440 and 0 <= y < 440):
            continue
        r[m.group(2)] = (x, y, w or 0, h or 0)
    return r


def conferir_aviso_carta(texto, cfg, onde):
    """O aviso de carta tem que ficar dentro do minimapa, fora do círculo do radar, da área dos textos (que crescem
    conforme o nome do lugar) e dos outros controles visíveis, nos dois modos do minimapa. Aborta (ErroDirecoes) dizendo tamanho e controle."""
    ac = cfg.get("aviso_carta")
    if not ac:
        return

    def cruza(a, b):
        return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]

    rets = _retangulos_visiveis(texto)
    lmax, alt = ac["largura_max_textos"], ac["altura_linha"]
    areas = {}
    for c in ac.get("textos_direita", []):
        if c in rets:
            tx, ty = rets[c][:2]
            areas[c + " (área do texto)"] = (tx - lmax, ty, lmax, alt)
    for c in ac.get("textos_esquerda", []):
        if c in rets:
            tx, ty = rets[c][:2]
            areas[c + " (área do texto)"] = (tx, ty, lmax, alt)
    for c, rr in rets.items():
        if c != ac["controle"] and c not in ac.get("ignorar", []) and rr[2] and rr[3]:
            areas[c] = rr
    cx, cy, rw, rh = _centro(texto, cfg["radar"], onde)
    for modo, x, y, w, h in retangulos_envelope(texto, cfg, onde):
        aviso = f"{onde}, modo {modo}: o aviso de carta ({x},{y} {w}x{h})"
        if x < 0 or y < 0 or x + w > 440 or y + h > 440:
            raise ErroDirecoes(f"{aviso} sai do minimapa (440x440)")
        for c, rr in areas.items():
            if cruza((x, y, w, h), rr):
                raise ErroDirecoes(f"{aviso} encosta em {c} {rr}")
        px, py = min(max(cx, x), x + w), min(max(cy, y), y + h)
        if (px - cx) ** 2 + (py - cy) ** 2 < (min(rw, rh) / 2) ** 2:
            raise ErroDirecoes(f"{aviso} fica sobre o círculo do radar")


def gerar_tamanhos_minimapa(interfaces, surfaces):
    """{tamanho: {"map.xml": bytes, "minimapdir.tga": bytes}} dos tamanhos que diferem do tema, para o instalador.

    interfaces/surfaces: Pck abertos da versão publicada (só leitura). Os pacotes do tema não mudam."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    base = interfaces.read_name(cfg["arquivo"])
    r = tamanhos_do_minimapa(base, surfaces.read_name(dcfg["arquivo"]))
    conferir_imagem_aviso(base, surfaces, cfg, "minimapa grande")
    for nome, arqs in r.items():
        conferir_imagem_aviso(arqs["map.xml"], surfaces, cfg, f"minimapa {nome}")
    return r


def conferir_imagem_aviso(dados, surfaces, cfg, onde):
    """A imagem do aviso de carta existe no surfaces.pck e tem o tamanho do controle (o jogo a estica)."""
    ac = cfg.get("aviso_carta") or {}
    if not ac:
        return
    texto = decodificar_xml(dados)[0] if isinstance(dados, bytes) else dados
    m = re.search(r'<(\w+)\s+Name="' + re.escape(ac["controle"]) + r'"[^>]*>.*?<CheckedImage\s+FileName="([^"]+)"'
                  r'.*?</\1\s*>', texto, re.S)
    if not m:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) não tem CheckedImage")
    chave = "surfaces\\" + m.group(2).lower()
    if surfaces.find(chave) is None:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta ({m.group(2)}) não está no surfaces.pck")
    tag = _tag_controle(texto, ac["controle"], onde)
    tam = (_atributo(tag, "Width"), _atributo(tag, "Height"))
    im = abrir_imagem(surfaces.read_name(chave))
    if im.size != tam:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta tem {im.width}x{im.height}, e o controle "
                           f"{tam[0]}x{tam[1]}; o jogo a esticaria e o envelope sairia do lugar")
    ew, eh = ac["envelope"]
    caixa = im.convert("RGBA").getchannel("A").getbbox()
    if caixa is None or caixa[0] < tam[0] - ew or caixa[1] < tam[1] - eh:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta tem desenho fora do canto inferior direito "
                           f"({ew}x{eh}): {caixa}")


def tamanhos_do_minimapa(base_map, base_tga):
    """Como gerar_tamanhos_minimapa, a partir do map.xml e das letras do grande (bytes)."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    r = {}
    conferir_aviso_carta(decodificar_xml(base_map)[0], cfg, "minimapa grande")
    for nome, tam in cfg["tamanhos"].items():
        mapa = mapa_do_tamanho(base_map, nome, cfg)
        im = desenhar_direcoes(dcfg, tam["letras"])
        conferir_letras_no_circulo(im, dcfg["letras"], f"minimapa {nome}")
        tga = gravar_tga(im, base_tga)
        relida = abrir_imagem(tga).convert("RGBA")
        if relida.size != im.size or relida.tobytes() != im.tobytes():
            raise ErroDirecoes(f"minimapa {nome}: a textura gravada não relê igual")
        r[nome] = {"map.xml": mapa, "minimapdir.tga": tga}
    return r


def _compor_minimapa(mapa, tga, surfaces, fundo, modo, cor=(58, 74, 62, 255)):
    """Simula o canto da tela: fundo, radar, letras, moldura e botões, nas posições do map.xml."""
    texto, _e, _b = decodificar_xml(mapa)
    tela = Image.new("RGBA", (440, 440), cor)
    cx, cy, w, h = _centro(texto, TEMA["minimapa_tamanhos"]["radar"], "prévia")
    radar = ImageOps.fit(fundo, (w, h)).convert("RGBA")
    if modo == "cover1":
        m = Image.new("L", (w * 4, h * 4), 0)
        ImageDraw.Draw(m).ellipse((0, 0, w * 4 - 1, h * 4 - 1), fill=255)
        radar.putalpha(m.resize((w, h), Image.LANCZOS))
    tela.alpha_composite(radar, (int(cx - w / 2), int(cy - h / 2)))
    letras = abrir_imagem(tga).convert("RGBA")
    tela.alpha_composite(letras, (int(cx - letras.width / 2), int(cy - letras.height / 2)))
    for m in re.finditer(r"<(\w+) Name=\"([^\"]+)\"[^>]*?(/?)>(.*?)(?=</\1>|<\w+ Name=|$)", texto, re.S):
        tag, nome, corpo = m.group(0)[:m.group(0).index(">") + 1], m.group(2), m.group(4)
        if nome in ("cover", "cover1") and nome != modo or nome in ("Hide_2", "Win_Map"):
            continue
        arq = re.search(r'FileName="([^"]+)"', corpo if not m.group(3) else "")
        x, y, w2, h2 = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
        if not arq or None in (x, y, w2, h2) or not (0 <= x < 440 and 0 <= y < 440) or not w2 or not h2:
            continue
        chave = "surfaces\\" + arq.group(1).lower()
        if surfaces.find(chave) is None:
            continue
        im = abrir_imagem(surfaces.read_name(chave)).convert("RGBA").resize((w2, h2), Image.LANCZOS)
        if not nome.startswith("cover") and "Frames" in corpo.split(">")[0]:
            continue
        tela.alpha_composite(im, (x, y))
    return tela


def cmd_minimapas(args):
    """Gera os tamanhos do minimapa e a prévia em saida\\, sem mudar os pacotes do tema."""
    pasta = pasta_versao(args.versao or TEMA["versao_atual"])
    with Pck(os.path.join(pasta, "interfaces.pck")) as i, Pck(os.path.join(pasta, "surfaces.pck")) as s:
        tams = gerar_tamanhos_minimapa(i, s)
        grande = {"map.xml": i.read_name(TEMA["minimapa_tamanhos"]["arquivo"]),
                  "minimapdir.tga": s.read_name(TEMA["direcoes_minimapa"]["arquivo"])}
        ordem = [("original", tams["original"]), ("compacto", tams["compacto"]), ("grande (de hoje)", grande)]
        fundo = Image.effect_noise((232, 232), 60).convert("L")
        fundo = ImageOps.colorize(fundo.filter(ImageFilter.GaussianBlur(3)), (46, 60, 40), (150, 140, 100))
        folha = Image.new("RGB", (460 * len(ordem) + 20, 2 * 350 + 60), (24, 24, 26))
        d = ImageDraw.Draw(folha)
        for col, (nome, arqs) in enumerate(ordem):
            for lin, modo in enumerate(("cover1", "cover")):
                im = _compor_minimapa(arqs["map.xml"], arqs["minimapdir.tga"], s, fundo, modo)
                folha.paste(im.crop((0, 0, 440, 330)).convert("RGB"), (20 + 460 * col, 40 + 350 * lin))
            d.text((24 + 460 * col, 10), nome, fill="white", font=_fonte_ttf("arialbd.ttf", 18))
    os.makedirs(SAIDA, exist_ok=True)
    destino = os.path.join(SAIDA, "previa_minimapas.png")
    folha.save(destino)
    print(f"Tamanhos gerados: {', '.join(tams)}\nPrévia: {destino}")
